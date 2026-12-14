"""Validating what a commander types about a duty, in Hebrew."""

import datetime
from typing import Any, Dict, List, Optional

from app.bl.shared import HEBREW_WEEKDAYS, hebrew_weekday, text, weekday_key
from app.common.errors import AgentError

NAME_LIMIT = 40
NOTE_LIMIT = 200
MAX_SEATS = 50
MAX_WEIGHT = 5
# The widest span one read of the duty board returns: a month drawn as whole
# weeks, like the team's own board (`MAX_SPAN_DAYS`).
MAX_SPAN_DAYS = 62

# A soldier's one מעמד, as their card shows it (`SoldierFields.tsx`): the
# service type, or the rank of a standard-service officer or NCO.
STATUS_LABELS = {
    "officer": "קצינים", "nco": "נגדים", "standard": "סדיר",
    "reserve": "מילואים", "overlap": "נחפפים", "civilian": "אע״צ",
    "hatzach": "הצ״ח",
}
_RANKS = ("officer", "nco")

_WEEKDAYS = {weekday_key(day) for day in HEBREW_WEEKDAYS}


def type_fields(payload: Dict[str, Any], partial: bool = False) -> Dict[str, Any]:
    """The columns a duty type's payload sets, checked. `partial` is a
    patch: only the keys present are read."""
    fields: Dict[str, Any] = {}
    if not partial or "name" in payload:
        name = text(payload.get("name"))
        if not name:
            raise AgentError("צריך לתת שם לתורנות")
        if len(name) > NAME_LIMIT:
            raise AgentError("שם התורנות ארוך מדי")
        fields["name"] = name
    if not partial or "seats" in payload:
        fields["seats"] = _integer(payload.get("seats", 1), 1, MAX_SEATS,
                                   "מספר החיילים בתורנות צריך להיות בין 1 ל־%d" % MAX_SEATS)
    if not partial or "weight" in payload:
        fields["weight"] = _integer(payload.get("weight", 1), 0, MAX_WEIGHT,
                                    "משקל התורנות צריך להיות בין 0 ל־%d" % MAX_WEIGHT)
    if not partial or "days" in payload:
        fields["days"] = _days(payload.get("days") or [])
    if not partial or "allowed_statuses" in payload:
        fields["allowed_statuses"] = _statuses(payload.get("allowed_statuses") or [])
    if "active" in payload:
        if not isinstance(payload["active"], bool):
            raise AgentError("מצב התורנות אינו תקין")
        fields["active"] = payload["active"]
    return fields


def _integer(value: Any, low: int, high: int, message: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise AgentError(message)
    return value


def _days(days: Any) -> List[str]:
    if not isinstance(days, list):
        raise AgentError("ימי התורנות צריכים להיות רשימה")
    keys = []
    for day in days:
        key = weekday_key(day)
        if key not in _WEEKDAYS:
            raise AgentError("יום לא מוכר: %s" % (text(day) or "?"))
        if key not in keys:
            keys.append(key)
    return keys


def _statuses(statuses: Any) -> List[str]:
    """In the labels' order, once each. Every status is the same as none:
    stored empty, so a status added later is not shut out by it."""
    if not isinstance(statuses, list):
        raise AgentError("הדרגים המוסמכים לתורנות צריכים להיות רשימה")
    for status in statuses:
        if status not in STATUS_LABELS:
            raise AgentError("דרג לא מוכר: %s" % (text(status) or "?"))
    chosen = [status for status in STATUS_LABELS if status in statuses]
    return [] if len(chosen) == len(STATUS_LABELS) else chosen


def status_of(person: Optional[dict]) -> str:
    person = person or {}
    service = text(person.get("service_type")) or "standard"
    rank = text(person.get("rank_group"))
    return rank if service == "standard" and rank in _RANKS else service


def may_stand(duty_type: dict, person: Optional[dict]) -> bool:
    """Whether this soldier's מעמד is one the duty is open to (D61)."""
    allowed = duty_type.get("allowed_statuses") or []
    return not allowed or status_of(person) in allowed


def allowed_words(duty_type: dict) -> str:
    return ", ".join(STATUS_LABELS.get(status, status)
                     for status in duty_type.get("allowed_statuses") or [])


def parse_day(value: Any) -> datetime.date:
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(text(value)[:10])
    except ValueError:
        raise AgentError("התאריך אינו תקין")


def span(start: Any, end: Any) -> tuple:
    first, last = parse_day(start), parse_day(end)
    if first > last:
        raise AgentError("טווח התאריכים אינו תקין")
    if (last - first).days >= MAX_SPAN_DAYS:
        raise AgentError("טווח התאריכים ארוך מדי")
    return first, last


def runs_on(duty_type: dict, day: datetime.date) -> bool:
    days = duty_type.get("days") or []
    return not days or weekday_key(hebrew_weekday(day)) in days


def takes_duties(team: dict) -> bool:
    """Whether the מכלול may give duties to this team's soldiers: one it
    edits or an organic one, never its own schedule (D57)."""
    return team.get("access", "edit") in ("edit", "organic") and not team.get("pool")


def refused(duty: dict) -> bool:
    """A duty the organic team's commander turned down: kept to be read."""
    return duty.get("status") == "rejected"


def waiting(duty: dict) -> bool:
    return duty.get("status") == "pending"


def note(value: Any) -> str:
    clean = text(value)
    if len(clean) > NOTE_LIMIT:
        raise AgentError("ההערה ארוכה מדי")
    return clean


def roster_person(profile: Optional[dict], employee: str) -> Optional[dict]:
    for person in (profile or {}).get("employees") or []:
        if isinstance(person, dict) and text(person.get("name")) == employee:
            return person
    return None
