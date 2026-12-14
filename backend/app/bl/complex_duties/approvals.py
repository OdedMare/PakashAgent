"""An organic team's commander rules on the duties asked of their soldiers (D57).

The מכלול commander asks (`service.assign`); nothing holds the soldier until
this approves. From then on it is an ordinary מכלול duty: it blocks the day
on the מכלול's schedule, counts as load, and a shift it collides with is
vacated or flagged exactly as `collisions.py` does for a direct one. A
refusal carries its reason back to the duty board.
"""

from typing import List

from app.bl.change_plans.confirmed import apply_confirmed_change
from app.common.errors import AgentError

ACTION_DUTY_APPROVED = "complex_duty_accepted"
ACTION_DUTY_REJECTED = "complex_duty_refused"
_REASON_LIMIT = 300


class DutyApprovals:
    def __init__(self, repository, duties):
        """`duties` is the `ComplexDutyService`, whose collision rules apply."""
        self._repository = repository
        self._duties = duties

    def waiting(self, team_id: str) -> List[dict]:
        """Each duty asked for, with the shifts it would take the soldier off."""
        return [
            dict(row, conflicts=self._duties.conflicts(row) if row.get("blocks", True) else [])
            for row in self._repository.waiting_complex_duties(team_id)
        ]

    def approve(self, team_id: str, duty_id: str) -> dict:
        return self._decide(team_id, duty_id, "approved", "", "התורנות אושרה")

    def reject(self, team_id: str, duty_id: str, reason: str) -> dict:
        stated = (reason or "").strip()[:_REASON_LIMIT]
        if not stated:
            raise AgentError("צריך לציין סיבה לדחייה")
        return self._decide(team_id, duty_id, "rejected", stated, "התורנות נדחתה")

    def _decide(self, team_id, duty_id, status, reason, message) -> dict:
        return apply_confirmed_change(
            self._repository, team_id,
            source="complex_duty_request",
            body={"kind": "complex_duty_decision", "duty_id": duty_id,
                  "decision": status, "reason": reason},
            apply=lambda: self._rule(team_id, duty_id, status, reason),
            message=message, reason=reason, agent_reason=message,
        )

    def _rule(self, team_id, duty_id, status, reason) -> dict:
        duty = self._repository.decide_complex_duty(team_id, duty_id, status, reason)
        approved = status == "approved"
        self._repository.append_change(
            team_id, ACTION_DUTY_APPROVED if approved else ACTION_DUTY_REJECTED,
            employee=duty["employee"], slot_date=str(duty["duty_date"])[:10],
            reason=reason or duty.get("note") or "",
            agent_reason="מפקד הצוות %s תורנות %s של המכלול" % (
                "אישר" if approved else "דחה", duty["duty_type"]),
        )
        conflicts = self._duties.conflicts(duty) if approved else []
        if conflicts:
            conflicts = self._duties.resolve(duty["complex_id"], conflicts, told=False)
        return {"duty": duty, "conflicts": conflicts}


__all__ = ["ACTION_DUTY_APPROVED", "ACTION_DUTY_REJECTED", "DutyApprovals"]
