"""A soldier's advanced options, and what they close to them (D58)."""

import pytest

from app.bl.placement.values import ineligible_message, is_eligible
from app.bl.profile_service.identity import IdentityChanges
from app.bl.profile_service.roster import employees as validate_employees
from app.bl.profile_service.shifts import shifts as validate_shifts
from app.bl.shared import role_qualified
from app.bl.soldier_standing import barred
from app.bl.solver import generate_day
from app.common.errors import AgentError

DAY, NIGHT, ON_CALL = "יום", "משמרת 22", "כונן"


def _shift(name, start, end, **extra):
    return dict({"name": name, "start_time": start, "end_time": end, "headcount": 1}, **extra)


def _profile(people, *shifts):
    return {"workplace": {"name": "יחידה"}, "employees": validate_employees(people),
            "shifts": validate_shifts([dict(row) for row in shifts])}


def test_a_roster_from_before_the_options_bars_nobody():
    for shift in (_shift(DAY, "07:00", "15:00"), _shift(NIGHT, "22:00", "06:00")):
        assert barred({"name": "דנה"}, shift) == ""
    assert barred(None, None) == ""


def test_the_save_keeps_the_options_and_their_defaults():
    plain, full = validate_employees([
        {"name": "דנה"},
        {"name": "יוסי", "basic_training": " רובאי ", "squad": "צוות 2", "works_nights": False,
         "shift_qualification": "qualified", "special_shifts": [ON_CALL, ON_CALL]},
    ])
    assert (plain["basic_training"], plain["squad"], plain["shift_qualification"],
            plain["works_nights"], plain["special_shifts"]) == ("", "", "", True, [])
    assert (full["basic_training"], full["squad"], full["shift_qualification"],
            full["works_nights"], full["special_shifts"]) == ("רובאי", "צוות 2", "qualified", False, [ON_CALL])


def test_an_unknown_qualification_is_refused_and_a_trainee_holds_none():
    with pytest.raises(AgentError):
        validate_employees([{"name": "דנה", "shift_qualification": "expert"}])
    [trainee] = validate_employees([
        {"name": "דנה", "service_type": "overlap", "shift_qualification": "qualified"}])
    assert trainee["shift_qualification"] == ""


@pytest.mark.parametrize("standing", ["qualified", "qualified_overlap"])
def test_both_qualified_values_fill_a_seat(standing):
    profile = _profile([{"name": "דנה", "shift_qualification": standing}], _shift(DAY, "07:00", "15:00"))
    result = generate_day(profile, "2026-09-01")
    assert [row["employee"] for row in result["assignments"]] == ["דנה"]


def test_not_relevant_is_never_placed_and_the_note_says_why():
    profile = _profile([{"name": "דנה", "shift_qualification": "not_relevant"}], _shift(DAY, "07:00", "15:00"))
    result = generate_day(profile, "2026-09-01")
    assert result["assignments"] == []
    assert any("לא רלוונטיים" in note for note in result["notes"])


def test_no_nights_closes_nights_and_leaves_days_and_on_call():
    person = {"name": "דנה", "works_nights": False}
    profile = _profile([person], _shift(DAY, "07:00", "15:00"), _shift(NIGHT, "22:00", "06:00"),
                       _shift(ON_CALL, "20:00", "08:00", shift_type="on_call"))
    assert is_eligible(profile, "דנה", DAY)
    assert not is_eligible(profile, "דנה", NIGHT)
    assert is_eligible(profile, "דנה", ON_CALL)
    assert "לילה" in ineligible_message(profile, "דנה", NIGHT)


def test_a_special_shift_is_closed_until_the_soldier_is_cleared():
    special = _shift(ON_CALL, "08:00", "16:00", shift_type="on_call", requires_permission=True)
    profile = _profile([{"name": "דנה"}, {"name": "יוסי", "special_shifts": [ON_CALL]}], special)
    result = generate_day(profile, "2026-09-01")
    assert [row["employee"] for row in result["assignments"]] == ["יוסי"]
    assert "הרשאה" in ineligible_message(profile, "דנה", ON_CALL)


def test_a_trainee_needs_the_permission_too():
    shift = dict(_shift(ON_CALL, "08:00", "16:00"), requires_permission=True)
    assert not role_qualified({"name": "דנה", "role": "נחפף"}, shift, [shift], shadow=True)


def test_renaming_a_special_shift_carries_the_permission():
    current = {"employees": [{"name": "דנה", "special_shifts": [ON_CALL]}], "shifts": [{"name": ON_CALL}]}
    changes = IdentityChanges.read(current, shifts={ON_CALL: "כונן קרב"})
    assert changes.apply(current)["employees"][0]["special_shifts"] == ["כונן קרב"]
