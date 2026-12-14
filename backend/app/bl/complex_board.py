"""The combined board of a מכלול: every schedule it may see, side by side."""

import datetime
from typing import Optional

from app.bl.audit import counts_toward_staffing
from app.common.errors import AgentError

# The combined board reads a month view at most (six weeks): it audits every period of
# every workplace it draws, and a month of six workplaces is a long answer.
_MAX_BOARD_DAYS = 43


def combined_board(repository, schedules, complex_id: str, start: str, end: str) -> dict:
    """Every workplace's schedule over `start`..`end`.

    Each workplace is read through the same `periods_between` its own
    board reads, as its boss: drafts included, since the commander holds
    a manager's powers in each. An organic team has no schedule of its own
    (D57): its soldiers are on the מכלול's, which is drawn first."""
    first, last = _date(start), _date(end)
    if first is None or last is None or first > last:
        raise AgentError("טווח התאריכים אינו תקין")
    if (last - first).days >= _MAX_BOARD_DAYS:
        raise AgentError("טווח התאריכים ארוך מדי")
    teams = []
    for team in repository.complex_teams(complex_id):
        if team.get("access") == "organic":
            continue
        periods, shadows = [], set()
        if team["active"] and schedules is not None:
            periods = schedules.periods_between(
                team["id"], start, end, role="boss"
            )
            shadows = _shadows(repository.team_profile(team["id"]))
        teams.append(dict(
            team, periods=[_compact(p, shadows) for p in periods],
        ))
    return {"start": start, "end": end, "teams": teams}


def _date(value: str) -> Optional[datetime.date]:
    try:
        return datetime.date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _shadows(profile: Optional[dict]) -> set:
    """Who on this roster stands on a shift without filling a seat — the
    audit's own definition (`counts_toward_staffing`), so the combined
    board counts seats exactly as the משמרת's own board does."""
    profile = profile if isinstance(profile, dict) else {}
    return {
        str(person.get("name"))
        for person in profile.get("employees") or []
        if isinstance(person, dict) and not counts_toward_staffing(person, profile)
    }


def _compact(period: dict, shadows: Optional[set] = None) -> dict:
    """What the combined board draws of a period: its slots and who is on
    them. Not the audit, the notes or the generation state."""
    shadows = shadows or set()
    return {
        "id": period["id"],
        "starts_on": period["starts_on"],
        "ends_on": period["ends_on"],
        "status": period["status"],
        "slots": [
            {
                "shift_name": slot["shift_name"],
                "slot_date": slot["slot_date"],
                "start_time": slot.get("start_time", ""),
                "end_time": slot.get("end_time", ""),
                "headcount": slot.get("headcount", 0),
            }
            for slot in period.get("slots", [])
        ],
        "assignments": [
            {
                "employee": row["employee"],
                "shift": row["shift"],
                "date": row["date"],
                "counts": row["employee"] not in shadows,
            }
            for row in period.get("assignments", [])
        ],
        "warnings": len(period.get("warnings", [])),
    }


__all__ = ["combined_board"]
