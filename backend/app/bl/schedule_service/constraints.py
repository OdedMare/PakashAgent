"""Constraints the manager records, and the change history they join."""

import datetime
from typing import Any, List, Optional

from app.bl import complex_roster
from app.bl.audit import constraint_conflicts
from app.bl.change_plans.confirmed import apply_confirmed_change
from app.bl.schedule_service.constants import ACTION_CONSTRAINT, ACTION_REMOVED
from app.bl.schedule_service.rows import iso, text
from app.common.errors import AgentError
from app.dal.repository.schedules import SOURCE_MANAGER


class ConstraintService:
    def __init__(self, repository):
        self._repository = repository

    def set_constraint(
        self,
        team_id: str,
        employee: str,
        constraint_date: str,
        shift_name: str = "",
        available: bool = False,
        start_time: str = "",
        end_time: str = "",
        is_hard: bool = True,
        reason: str = "",
        source: str = SOURCE_MANAGER,
        constraint_type: str = "availability",
    ) -> dict:
        """Record a constraint for an employee.

        Written by the manager or by the agent during a conversation, so
        `source` records where the information came from rather than who
        typed it. `employee_reported` is the manager writing down what
        someone told them (D10/D13).
        """
        employee = (employee or "").strip()
        if not employee:
            raise AgentError("צריך לציין עובד")
        if not (constraint_date or "").strip():
            raise AgentError("צריך לציין תאריך")
        shift_name = (shift_name or "").strip()
        reason = (reason or "").strip()
        start_time, end_time = _constraint_time(start_time), _constraint_time(end_time)
        return apply_confirmed_change(
            self._repository,
            team_id,
            source="constraint",
            body={
                "kind": "constraint", "employee": employee,
                "date": constraint_date, "shift": shift_name,
                "available": available, "start_time": start_time,
                "end_time": end_time, "is_hard": is_hard,
                "reason": reason, "constraint_source": source,
                "constraint_type": constraint_type,
            },
            apply=lambda: self._set_constraint(
                team_id, employee, constraint_date, shift_name, available,
                start_time, end_time, is_hard, reason, source,
                constraint_type,
            ),
            message="האילוץ נשמר בהצלחה",
            reason=reason,
            agent_reason="אילוץ אושר ונשמר",
        )

    def _set_constraint(
        self, team_id, employee, constraint_date, shift_name, available,
        start_time, end_time, is_hard, reason, source, constraint_type,
    ):
        if constraint_type == "duty":
            if shift_name:
                raise AgentError("תורנות חוסמת לפי שעות ולא לפי שם משמרת")
            if not start_time or not end_time:
                raise AgentError("לתורנות חוסמת צריך לציין שעת התחלה ושעת סיום")
            row = self._repository.set_duty(
                team_id, employee, constraint_date, start_time, end_time,
                reason=reason, source=source,
            )
        else:
            row = self._repository.set_availability(
                team_id, employee, constraint_date,
                shift_name=shift_name,
                available=available,
                start_time=start_time,
                end_time=end_time,
                is_hard=is_hard, reason=reason, source=source,
            )
        row = dict(row, constraint_date=constraint_date, constraint_type=constraint_type)
        self._repository.append_change(
            team_id, ACTION_CONSTRAINT,
            employee=employee, slot_date=constraint_date,
            shift_name=shift_name, reason=reason,
            agent_reason="תורנות חוסמת נרשמה" if constraint_type == "duty"
            else _constraint_note(available, is_hard),
        )
        if row.get("is_hard", True) is not False:
            self._remove_conflicting_assignments(team_id, row)
        return row

    def _remove_conflicting_assignments(self, team_id: str, constraint: dict) -> None:
        """A hard constraint immediately vacates every conflicting stored row.

        An organic team's soldier stands the מכלול's schedule (D57). There a
        draft is vacated the same way, while a published week is the מכלול
        commander's to change: the shift stays, the audit flags it, and the
        schedule's history says whose leave it was."""
        self._vacate(team_id, constraint)
        pool = complex_roster.pool_of(self._repository, team_id)
        name = pool and self._repository.pool_name(
            pool["team_id"], team_id, constraint["employee"])
        if name:
            self._vacate(pool["team_id"], dict(constraint, employee=name), drafts_only=True)

    def _vacate(self, team_id: str, constraint: dict, drafts_only: bool = False) -> None:
        for period in self._repository.list_schedules(team_id):
            schedule = self._repository.get_schedule(period["id"], team_id)
            for row in schedule.get("assignments") or []:
                candidate = dict(row, date=iso(row.get("date")))
                if not constraint_conflicts(candidate, constraint):
                    continue
                if drafts_only and schedule.get("status") == "published":
                    self._repository.append_change(
                        team_id, ACTION_CONSTRAINT, schedule_id=schedule["id"],
                        employee=row["employee"], slot_date=iso(row.get("date")),
                        shift_name=row.get("shift") or "",
                        agent_reason="הצוות האורגני אישר היעדרות; המשמרת פורסמה וצריך מחליף/ה",
                    )
                    continue
                self._repository.remove_assignment(row["id"], team_id)
                self._repository.append_change(
                    team_id, ACTION_REMOVED, schedule_id=schedule["id"],
                    employee=row["employee"], slot_date=iso(row.get("date")),
                    shift_name=row.get("shift") or "", reason=constraint.get("reason") or "",
                    agent_reason="הוסר אוטומטית בגלל אי־זמינות קשיחה",
                )

    def constraints(
        self,
        team_id: str,
        starts_on: Optional[str] = None,
        ends_on: Optional[str] = None,
        employee: Optional[str] = None,
    ) -> List[dict]:
        return self._repository.availability(
            team_id, starts_on, ends_on, employee
        )

    def delete_constraint(self, row_id: str, team_id: str) -> None:
        return apply_confirmed_change(
            self._repository,
            team_id,
            source="constraint",
            body={"kind": "delete_constraint", "constraint_id": row_id},
            apply=lambda: self._repository.delete_availability(row_id, team_id),
            message="האילוץ נמחק בהצלחה",
            agent_reason="אילוץ נמחק על ידי המנהל",
        )

    def history(
        self, team_id: str, schedule_id: Optional[str] = None
    ) -> List[dict]:
        return self._repository.change_log(team_id, schedule_id)


def _constraint_note(available: bool, is_hard: bool) -> str:
    if not is_hard:
        return "העדפת זמינות נרשמה"
    return "זמין" if available else "אילוץ נרשם"


def _constraint_time(value: Any) -> str:
    """Validate an optional wall-clock bound at the service boundary."""
    stated = text(value)
    if not stated:
        return ""
    try:
        parsed = datetime.time.fromisoformat(stated)
    except ValueError:
        raise AgentError("שעת האילוץ אינה תקינה")
    return parsed.strftime("%H:%M")
