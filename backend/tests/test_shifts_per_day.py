"""More than one shift a day for one person, where the workplace allows it (D59)."""

import pytest

from app.bl.audit import audit
from app.bl.placement import check
from app.bl.profile_service.workplace import audit_policy
from app.bl.shift_sequences import compile_rule
from app.bl.solver import generate_span
from app.common.errors import AgentError

DAY = "2026-12-20"
LIMITS = {"max_weekly_hours": 3000, "max_consecutive_days": 12, "min_rest_hours": 0}


def shift(name, start, end):
    return {"name": name, "start_time": start, "end_time": end, "days": [],
            "staffing": [{"days": [], "headcount": 1, "required_roles": []}]}


SHIFTS = [shift("בוקר", "08:00", "16:00"), shift("הפסקה", "12:00", "13:00"),
          shift("צהריים", "16:00", "00:00")]


def profile(a_day, shifts=SHIFTS):
    return {"workplace": {"name": "יחידה"}, "employees": [{"name": "דנה"}], "shifts": shifts,
            "audit_policy": dict(LIMITS, max_shifts_per_day=a_day)}


def placed(a_day):
    result = generate_span(profile(a_day), DAY, DAY)
    return sorted(row["shift"] for row in result["assignments"])


def test_one_shift_a_day_unless_the_workplace_says_otherwise():
    assert len(placed(1)) == 1


def test_two_a_day_are_filled_and_overlapping_ones_stay_apart():
    """One person covers both halves of the day; the break inside the
    morning is never theirs as well."""
    for a_day in (2, 3):
        rows = placed(a_day)
        assert len(rows) == 2 and not {"בוקר", "הפסקה"} <= set(rows)


def warned(a_day, *names):
    rows = [{"employee": "דנה", "shift": name, "date": DAY} for name in names]
    return {row["code"] for row in audit(rows, SHIFTS, [{"name": "דנה"}], [], profile(a_day), None)}


def test_the_audit_counts_against_the_same_number():
    assert "double_booked" in warned(1, "בוקר", "צהריים")
    assert "double_booked" not in warned(2, "בוקר", "צהריים")


@pytest.mark.parametrize("a_day,name,blocking", [
    (1, "צהריים", True), (2, "צהריים", False), (2, "הפסקה", True)])
def test_a_second_shift_by_hand(a_day, name, blocking):
    schedule = {"id": "s", "starts_on": DAY, "ends_on": DAY, "slots": [],
                "assignments": [{"id": "a", "employee": "דנה", "shift": "בוקר", "date": DAY}]}
    assert check(schedule, profile(a_day), "דנה", name, DAY, availability=[])["blocking"] is blocking


def test_a_standing_rule_of_one_a_day_wins_over_the_number():
    unit = dict(profile(2), rules=[{"text": "אין לשבץ אדם פעמיים באותו יום", "priority": "hard"}])
    assert len(generate_span(unit, DAY, DAY)["assignments"]) == 1


@pytest.mark.parametrize("value", [0, 5, 1.5, True, "2"])
def test_the_number_is_checked(value):
    with pytest.raises(AgentError):
        audit_policy(dict(LIMITS, max_shifts_per_day=value))


def test_a_rule_about_going_home_skips_whoever_has_no_exits_or_no_shifts():
    cycle = {"id": "r", "name": "סבב", "kind": "weekends", "groups": ["א", "ב"], "anchor_date": "2026-12-10"}
    people = [{"name": "דנה", "exit_pattern": "cycle:r", "rotation_group": "א"},
              {"name": "רון", "exit_pattern": "none"},
              {"name": "גיל", "exit_pattern": "hamshushim", "shift_qualification": "not_relevant"}]
    unit = {"workplace": {"day_cycles": [cycle]}, "employees": people, "shifts": SHIFTS}
    rule = {"text": "אין לשבץ צהריים לפני יציאה הביתה", "priority": "hard"}
    assert compile_rule(rule, unit).kind == "departure"
    people[2].pop("shift_qualification")
    assert compile_rule(rule, unit) is None
