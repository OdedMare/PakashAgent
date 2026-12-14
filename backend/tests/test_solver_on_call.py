"""A short team leaves its on-calls empty before its regular shifts (D63)."""

import pytest

from app.bl.solver import chunks, generate_span
from app.bl.solver.problem import Problem
from app.bl.scheduler.slots import build_slots

DAYS = ("2026-11-08", "2026-11-10")


def _profile(people, on_call=True):
    """Both shifts overlap, so one person stands only one of them a day. The
    on-call begins first and is first by name: without the preference, both
    the order of the day and the order of the chunks give it the person."""
    shifts = [("אבטחה", "07:00", "15:00", on_call), ("בוקר", "08:00", "16:00", False)]
    return {
        "workplace": {"name": "יחידה"},
        "audit_policy": {"min_rest_hours": 0},
        "employees": [{"name": "חייל %02d" % number} for number in range(people)],
        "shifts": [{"name": name, "start_time": start, "end_time": end, "days": [],
                    "is_on_call": waits,
                    "staffing": [{"days": [], "headcount": people, "required_roles": []}]}
                   for name, start, end, waits in shifts],
    }


def _filled(result):
    counts = {}
    for row in result["assignments"]:
        counts[row["shift"]] = counts.get(row["shift"], 0) + 1
    return counts


@pytest.mark.parametrize("chunked", [False, True])
def test_the_on_call_is_what_stays_empty(chunked):
    options = {"chunk_people": 1, "chunk_shifts": 1} if chunked else {"chunk_people": 0}
    result = generate_span(_profile(2), *DAYS, **options)
    assert _filled(result) == {"בוקר": 6}


def test_without_an_on_call_the_earlier_shift_is_filled_as_before():
    assert _filled(generate_span(_profile(2, on_call=False), *DAYS, chunk_people=0)) == {"אבטחה": 6}


def test_on_calls_are_the_last_chunks():
    profile = _profile(2)
    profile["shifts"] += [dict(profile["shifts"][0], name="גיבוי"), dict(profile["shifts"][1], name="ערב")]
    plan = chunks.plan(Problem(profile, build_slots(profile, *DAYS)), min_people=1)
    assert plan == [["בוקר", "ערב"], ["אבטחה", "גיבוי"]]


def test_a_post_whose_people_stand_nothing_else_is_one_chunk():
    """Two posts sharing nobody: each is solved whole, its on-call beside its
    shifts, so neither is settled before the other can be weighed."""
    names = {"דלתא": ["דלתא בוקר", "דלתא כונן", "דלתא ערב"], "מאייש": ["מאייש בוקר", "מאייש כונן"]}
    profile = {
        "workplace": {"name": "יחידה"},
        "employees": [{"name": "%s %d" % (post, number), "eligible_shifts": shifts}
                      for post, shifts in names.items() for number in range(3)],
        "shifts": [{"name": name, "start_time": "08:00", "end_time": "16:00", "days": [],
                    "is_on_call": "כונן" in name}
                   for shifts in names.values() for name in shifts],
    }
    problem = Problem(profile, build_slots(profile, *DAYS))
    assert chunks.plan(problem, min_people=6) == [
        ["דלתא בוקר", "דלתא ערב", "דלתא כונן"], ["מאייש בוקר", "מאייש כונן"]]
