"""What a soldier's advanced options say about the shifts they may stand.

Three answers a manager gives once per soldier (D58), read by every gate
that asks whether somebody may take a shift (`shared.role_qualified`):

- `shift_qualification: "not_relevant"` -- no shift at all. The soldier
  stays on the roster, and can still take a מכלול's duty.
- `works_nights: false` -- no night shift. An on-call is not one: a night a
  person is only available is not a night worked, as in `roster.load_weight`.
- `special_shifts` -- the special shifts (`requires_permission` on the shift)
  this soldier was cleared for. A special shift is closed to everyone else,
  including somebody whose allowed shifts are "all".
"""

from typing import Optional

from app.bl.audit.roster import is_night

NOT_RELEVANT = "not_relevant"
# מוסמך/ת ונחפף/ת, מוסמך/ת בלבד, לא רלוונטי/ת למשמרת. Both qualified values
# stand alone and fill a seat; a נחפף/ת still learning is `service_type`
# overlap, which carries none of these.
QUALIFICATIONS = ("qualified_overlap", "qualified", NOT_RELEVANT)

MESSAGES = {
    "not_relevant": "%s מסומן/ת כלא רלוונטי/ת למשמרות, ולכן לא ל%s.",
    "no_nights": "%s לא עושה משמרות לילה, ו%s היא משמרת לילה.",
    "no_permission": "ל%s אין הרשאה למשמרת המיוחדת %s.",
}


def barred(person: Optional[dict], shift: Optional[dict]) -> str:
    """Why this person may not stand this shift, as a key of `MESSAGES`, or ""."""
    person = person if isinstance(person, dict) else {}
    shift = shift if isinstance(shift, dict) else {}
    if person.get("shift_qualification") == NOT_RELEVANT:
        return "not_relevant"
    if person.get("works_nights") is False and not shift.get("is_on_call") and is_night(shift):
        return "no_nights"
    cleared = person.get("special_shifts")
    if shift.get("requires_permission") is True \
            and shift.get("name") not in (cleared if isinstance(cleared, list) else []):
        return "no_permission"
    return ""


__all__ = ["MESSAGES", "NOT_RELEVANT", "QUALIFICATIONS", "barred"]
