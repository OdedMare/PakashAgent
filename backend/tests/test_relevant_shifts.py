"""Which shift types a soldier's own page calls relevant to them (D62)."""

from app.bl.employee_service.personal import relevant_shifts
from app.dal.repository.complexes import _team_summary

SHIFTS = [
    {"name": "מאייש בוקר", "purpose": "מאייש"},
    {"name": "מאייש כונן לילה", "purpose": "מאייש"},
    {"name": "דלתא בוקר", "purpose": "דלתא", "allowed_roles": ["דלתא"]},
]


def _relevant(**person):
    return relevant_shifts({"shifts": SHIFTS, "employees": [dict(person, name="דנה")]}, "דנה")


def test_the_persons_own_list_decides():
    assert _relevant(eligible_shifts=["מאייש כונן לילה"]) == ["מאייש כונן לילה"]


def test_an_empty_list_means_every_shift_their_role_may_stand():
    assert _relevant(role="מאייש", eligible_shifts=[]) == ["מאייש בוקר", "מאייש כונן לילה"]
    assert _relevant(role="דלתא") == [row["name"] for row in SHIFTS]


def test_somebody_marked_not_relevant_to_shifts_has_none():
    assert _relevant(role="דלתא", shift_qualification="not_relevant") == []


def test_a_name_off_the_roster_has_none():
    assert relevant_shifts({"shifts": SHIFTS, "employees": []}, "דנה") == []


def test_the_combined_board_is_told_each_shifts_post():
    summary = _team_summary({
        "id": "t", "name": "סידור", "active": True, "pool": True,
        "profile": {"shifts": SHIFTS, "employees": []},
    })
    assert [row["purpose"] for row in summary["shifts"]] == ["מאייש", "מאייש", "דלתא"]
