"""What an organic team's commander sees of the מכלול's schedule (D57).

Their own soldiers, day by day: the shifts each stands there, the leave and
duties this team recorded, and who is home on the cycle. Nobody else's
soldiers, and nothing to edit -- placing is the מכלול commander's. A draft
shift is marked, since it may still move.
"""

import datetime
from typing import Dict, List

from app.bl.complex_roster import pool_of
from app.bl.rotation.presence import closure_status, presence_status
from app.bl.shared import switched_off, text
from app.common.errors import AgentError, NotFoundError

_MAX_DAYS = 43


def soldiers_board(repository, team_id: str, start: str, end: str) -> dict:
    pool = pool_of(repository, team_id)
    if pool is None:
        raise NotFoundError("הצוות אינו צוות אורגני במכלול")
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
    return {"complex": pool["complex_name"], "start": start, "end": end, "soldiers": people}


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


__all__ = ["soldiers_board"]
