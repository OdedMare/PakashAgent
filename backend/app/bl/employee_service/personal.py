"""One person's own view: hours, shifts, teammates, and what changed (D16)."""

import datetime
from typing import Any, Dict, List

from app.bl import complex_roster
from app.bl.audit import counts_toward_staffing, personal_summary
from app.bl.complex_soldiers import complex_for_soldier
from app.bl.solver.rows import eligible
from app.common.time_context import israel_today
from app.bl.employee_service.values import (
    employees, iso_date, shifts, text, window,
)

# How many of the newest change-log rows are searched, and how many naming
# this person are kept.
_LOG_SCAN = 200
_LOG_KEEP = 40


class PersonalView:
    def __init__(self, repository, schedules, swaps):
        self._repository = repository
        # The schedule service rather than the repository: the personal view
        # needs an *audited* schedule, and re-deriving the audit here would be
        # a second implementation of it.
        self._schedules = schedules
        self._swaps = swaps

    def me(self, team_id: str, employee: str) -> dict:
        """Everything the personal area opens with, in one call.

        `employee` comes from the signed cookie and never from the request,
        which is the whole access control of this screen. Only a *published*
        schedule is read: hours the manager is still moving around are not
        yet a commitment.
        """
        stands, name, complex_name = self._stands(team_id, employee)
        profile = self._repository.team_profile(stands) or {}
        schedule = self._schedules.current(stands, role="member")
        assignments = (schedule or {}).get("assignments") or []
        changes = self._changes(team_id, employee, stands, name)
        return {
            # The name the schedule calls them, which is what the screen
            # finds their shifts by.
            "employee": name,
            # Set for a soldier of an organic team (D57): their shifts are
            # the מכלול's, and a swap there is not offered.
            "organic_of": complex_name,
            "schedule": schedule,
            "summary": self._summary(stands, name, schedule, profile),
            # Who else is on each of their shifts, read off the same grid.
            "teammates": teammates(assignments, name),
            "requests": self._repository.list_requests(team_id, employee=employee),
            "swaps": self._swaps.my_swaps(team_id, employee),
            # "Somebody is waiting on you" is a different badge from
            # "something moved", and folding them would hide the deadline.
            "swaps_awaiting_me": len(self._swaps.incoming_swaps(team_id, employee)),
            # Only the log entries naming this person; the full log carries
            # other people's stated reasons.
            "changes": changes,
            "unseen": sum(1 for row in changes if row.get("is_new")),
            "shifts": shifts(profile),
            # The shift types they may stand, so they can read who is on
            # those without the rest of the board (D62).
            "my_shifts": relevant_shifts(profile, name),
            "duties": self._duties(team_id, employee),
        }

    def teams(self, team_id: str, employee: str, start: str, end: str) -> dict:
        """Every team of their מכלול, to read (D60)."""
        return complex_for_soldier(self._repository, team_id, employee, start, end)

    def _stands(self, team_id: str, employee: str) -> tuple:
        """Where this person's shifts are, and under what name: their own
        team, or the מכלול's schedule for an organic team's soldier."""
        pool = complex_roster.pool_of(self._repository, team_id)
        if pool is None:
            return team_id, employee, ""
        name = self._repository.pool_name(pool["team_id"], team_id, employee)
        return pool["team_id"], name or employee, pool["complex_name"]

    def _duties(self, team_id: str, employee: str) -> List[dict]:
        """Their own מכלול duties, from a week back to eight weeks ahead
        (D44). A duty is set by the מכלול commander for the whole day, so
        unlike a shift it is shown whether or not a week is published."""
        reader = getattr(self._repository, "team_complex_duties", None)
        if reader is None:
            return []
        today = israel_today()
        rows = reader(team_id, (today - datetime.timedelta(days=7)).isoformat(),
                      (today + datetime.timedelta(days=56)).isoformat(), employee=employee)
        return [{"duty_date": iso_date(row["duty_date"]), "duty_type": row["duty_type"],
                 "blocks": bool(row.get("blocks", True))} for row in rows]

    def acknowledge(self, team_id: str, employee: str) -> dict:
        """Mark what the employee was just shown as read (D16).

        Called by the personal area, not by a login: a login proves only that
        they arrived. Returns the new count so the badge settles at once.
        """
        self._repository.acknowledge(team_id, employee)
        return {"employee": employee, "unseen": 0}

    def _naming(self, team_id: str, employee: str) -> List[dict]:
        return [
            row for row in self._repository.change_log(team_id, limit=_LOG_SCAN)
            if employee in (text(row.get("employee")), text(row.get("replaced_employee")))
        ]

    def _summary(self, team_id: str, employee: str, schedule, profile: dict) -> dict:
        start, end = window(schedule)
        return personal_summary(
            employee,
            (schedule or {}).get("assignments") or [],
            shifts(profile),
            warnings=(schedule or {}).get("warnings") or [],
            availability=self._repository.availability(
                team_id, start, end, employee=employee
            ),
        )

    def _changes(self, team_id, employee, stands, name) -> List[dict]:
        identity = self._repository.find_identity(team_id, employee) or {}
        naming = self._naming(team_id, employee)
        if stands != team_id:
            naming = sorted(naming + self._naming(stands, name),
                            key=lambda row: row["created_at"], reverse=True)
        return mark_unseen(naming[:_LOG_KEEP], identity.get("acknowledged_at"))


def relevant_shifts(profile: dict, employee: str) -> List[str]:
    """The shift types this person may be placed on, as the solver reads it
    (`solver.rows.eligible`): their allowed shifts, their role and team, and
    what their advanced options close to them. Nobody's reasons, only names."""
    person = next((row for row in employees(profile)
                   if text(row.get("name")) == employee), None)
    if person is None:
        return []
    declared = shifts(profile)
    shadow = not counts_toward_staffing(person, profile)
    return [text(row.get("name")) for row in declared
            if text(row.get("name"))
            and eligible(person, text(row.get("name")), row, declared, shadow)]


def teammates(assignments: List[dict], employee: str) -> List[dict]:
    """Who else is on each shift this person works."""
    mine = {
        (iso_date(row.get("date")), text(row.get("shift")))
        for row in assignments or [] if text(row.get("employee")) == employee
    }
    grouped: Dict[tuple, List[str]] = {}
    for row in assignments or []:
        key = (iso_date(row.get("date")), text(row.get("shift")))
        name = text(row.get("employee"))
        if key in mine and name and name != employee:
            grouped.setdefault(key, []).append(name)
    return [
        {"date": key[0], "shift": key[1], "with": sorted(grouped[key])}
        for key in sorted(grouped)
    ]


def mark_unseen(rows: List[dict], acknowledged_at: Any) -> List[dict]:
    """Flag the log rows that landed after the employee last acknowledged.

    A NULL `acknowledged_at` marks **everything** new rather than nothing:
    the opposite default would swallow exactly the first notification worth
    sending. Compared as `datetime`s, never as text.
    """
    return [dict(row, is_new=_is_new(row.get("created_at"), acknowledged_at)) for row in rows]


def _is_new(created: Any, acknowledged_at: Any) -> bool:
    if acknowledged_at is None or created is None:
        return True
    try:
        return created > acknowledged_at
    except TypeError:
        # Mixed aware/naive timestamps: treat as new rather than dropping the
        # notification on an error nobody would see.
        return True
