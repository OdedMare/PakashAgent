"""Where each soldier of an organic team is, day by day (D57, D60).

The shifts each stands on the מכלול's schedule, the leave and duties their
team recorded, and who is home on the cycle. Three readers, none of whom
edits here:

- the team's own commander (`soldiers_board`), who reads the other teams as
  their soldiers do (`other_teams`);
- the מכלול commander, one team at a time, with how each soldier goes home
  and the requests still waiting for that team's commander (`team_inside`);
- a soldier, every team at once (`complex_for_soldier`): published shifts
  only, and never a colleague's reason or wish.
"""

import datetime
from typing import Dict, List

from app.bl.complex_roster import pool_of
from app.bl.rotation.presence import closure_status, presence_status
from app.bl.shared import switched_off, text
from app.common.errors import AgentError, NotFoundError

_MAX_DAYS = 43


def soldiers_board(repository, team_id: str, start: str, end: str) -> dict:
    pool = _pool(repository, team_id)
    return {"complex": pool["complex_name"], "start": start, "end": end,
            "soldiers": _soldiers(repository, team_id, start, end)}


def team_inside(repository, team_id: str, start: str, end: str) -> dict:
    """One organic team, for the commander of its מכלול."""
    board = soldiers_board(repository, team_id, start, end)
    profile = repository.team_profile(team_id) or {}
    people = {text(row.get("name")): row for row in profile.get("employees") or []
              if isinstance(row, dict)}
    for soldier in board["soldiers"]:
        row = people[soldier["name"]]
        soldier.update(exit_pattern=text(row.get("exit_pattern")),
                       rotation_group=text(row.get("rotation_group")),
                       notes=text(row.get("notes")))
    board["day_cycles"] = (profile.get("workplace") or {}).get("day_cycles") or []
    board["requests"] = repository.list_requests(team_id, status="pending")
    return board


def complex_for_soldier(repository, team_id: str, employee: str, start: str, end: str) -> dict:
    """Every organic team of the מכלול, as any of its soldiers may read it.
    The reader's own row is marked: two teams may each have the same name."""
    pool = _pool(repository, team_id)
    _span(start, end)
    return {"complex": pool["complex_name"], "start": start, "end": end, "teams": [
        {"id": team["id"], "name": team["name"],
         "soldiers": [dict(_public(row), me=team["id"] == team_id and row["name"] == employee)
                      for row in _soldiers(repository, team["id"], start, end)]}
        for team in repository.complex_teams(pool["complex_id"])
        if team.get("access") == "organic" and team["active"]
    ]}


def other_teams(repository, team_id: str, start: str, end: str) -> dict:
    """The rest of the מכלול, for one organic team's commander: what its
    soldiers read. Their own team they read in full on their own board."""
    view = complex_for_soldier(repository, team_id, "", start, end)
    view["teams"] = [team for team in view["teams"] if team["id"] != team_id]
    return view


def _pool(repository, team_id: str) -> dict:
    pool = pool_of(repository, team_id)
    if pool is None:
        raise NotFoundError("הצוות אינו צוות אורגני במכלול")
    return pool


def _public(soldier: dict) -> dict:
    """A soldier as their colleagues see them: where they are, never why.
    A draft may still move, and a wish or an offer to work is between them
    and their commander. Only a מכלול duty keeps its name."""
    away = [
        dict(row, reason=row["reason"] if row["source"] == "complex" else "")
        for row in soldier["constraints"]
        if row["type"] == "duty" or (row["is_hard"] and not row["available"])
    ]
    return dict(soldier, constraints=away,
                shifts=[row for row in soldier["shifts"] if not row["draft"]])


def _soldiers(repository, team_id: str, start: str, end: str) -> List[dict]:
    days = _span(start, end)
    profile = repository.team_profile(team_id) or {}
    shifts = _by_soldier(repository.team_shift_rows(team_id, start, end), _shift)
    away = _by_soldier([
        row for row in repository.availability(team_id, start, end)
        if start <= _iso(row["constraint_date"]) <= end
    ], _constraint)
    people = []
    for person in profile.get("employees") or []:
        name = text(person.get("name")) if isinstance(person, dict) else ""
        if not name or _gone(person, start):
            continue
        people.append({
            "name": name, "role": text(person.get("role")),
            "on_duty": not switched_off(person),
            "shifts": shifts.get(name, []), "constraints": away.get(name, []),
            "home": [day.isoformat() for day in days if _home(profile, person, day)],
        })
    return people


def _span(start: str, end: str) -> List[datetime.date]:
    try:
        first, last = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
    except ValueError:
        raise AgentError("טווח התאריכים אינו תקין")
    if not 0 <= (last - first).days < _MAX_DAYS:
        raise AgentError("טווח התאריכים אינו תקין")
    return [first + datetime.timedelta(days=i) for i in range((last - first).days + 1)]


def _by_soldier(rows: List[dict], shape) -> Dict[str, List[dict]]:
    grouped: Dict[str, List[dict]] = {}
    for row in rows:
        grouped.setdefault(row["employee"], []).append(shape(row))
    for mine in grouped.values():
        mine.sort(key=lambda item: (item["date"], item["start_time"]))
    return grouped


def _shift(row: dict) -> dict:
    return {"date": _iso(row["slot_date"]), "shift": row["shift_name"],
            "start_time": text(row.get("start_time")), "end_time": text(row.get("end_time")),
            "draft": row.get("status") != "published"}


def _constraint(row: dict) -> dict:
    return {"id": row["id"], "date": _iso(row["constraint_date"]),
            "type": row["constraint_type"], "available": bool(row.get("available")),
            "is_hard": bool(row.get("is_hard")), "shift": text(row.get("shift_name")),
            "start_time": text(row.get("start_time")), "end_time": text(row.get("end_time")),
            "reason": text(row.get("reason")), "source": text(row.get("source"))}


def _home(profile: dict, person: dict, day: datetime.date) -> bool:
    """Home on the cycle for the working day itself (08:00-17:00)."""
    slot = {"slot_date": day.isoformat(), "shift_name": "",
            "start_time": "08:00", "end_time": "17:00"}
    try:
        status = presence_status(profile, person, slot)
        if status is None:
            status = closure_status(profile, person, slot)
    except (KeyError, TypeError, ValueError):
        return False
    return status is False


def _gone(person: dict, start: str) -> bool:
    leaves = text(person.get("inactive_from"))
    return bool(leaves) and leaves <= start


def _iso(value) -> str:
    return str(value or "")[:10]


__all__ = ["complex_for_soldier", "other_teams", "soldiers_board", "team_inside"]
