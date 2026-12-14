"""On a מכלול's own schedule each soldier turns on their own team's cycles (D57)."""

import copy

import pytest

from app.bl import rotation
from app.bl.audit import CROSS_ROTATION, audit
from app.bl.placement.values import is_eligible
from app.bl.solver import generate_span

from tests.test_rotation_presence import blocked, profile

DATES = ["2026-08-27", "2026-08-28", "2026-08-29", "2026-08-30", "2026-09-04", "2026-09-05"]


def units():
    """Two teams of the same four soldiers, a week apart."""
    north, south = profile(), copy.deepcopy(profile())
    south["workplace"].update(round_first_closure_date="2026-09-05",
                              triplet_first_closure_date="2026-09-05")
    return {"n": north, "s": south}


def pool(teams=None, **shift):
    teams = teams or units()
    return {
        "workplace": {"name": "סידור צפון"},
        "shifts": [dict(row, **shift) for row in profile()["shifts"]],
        "home_units": {key: {"name": key, "workplace": team["workplace"]}
                       for key, team in teams.items()},
        "employees": [
            dict(person, name="%s-%s" % (person["name"], key), home_team=key)
            for key, team in teams.items() for person in team["employees"]
        ],
    }


@pytest.mark.parametrize("date", DATES)
def test_a_soldier_is_away_exactly_as_in_their_own_team(date):
    teams = units()
    expected = {("%s-%s" % (name, key), shift)
                for key, team in teams.items() for name, shift in blocked(team, date)}
    assert blocked(pool(teams), date) == expected
    assert blocked(teams["n"], date) != blocked(teams["s"], date)


def test_a_cycle_missing_its_anchor_is_found_in_the_team_it_belongs_to():
    teams = units()
    assert rotation.configuration_errors(pool(teams)) == []
    del teams["s"]["workplace"]["round_first_closure_date"]
    assert rotation.configuration_errors(pool(teams))


def test_the_build_keeps_to_each_cycle_and_to_the_qualified_team():
    built = pool(headcount=1, allowed_teams=["s"])
    result = generate_span(built, "2026-08-27", "2026-09-02", [], time_limit=3)
    rows = result["assignments"]
    assert rows and all(row["employee"].endswith("-s") for row in rows)
    findings = audit(rows, built["shifts"], built["employees"], profile=built)
    assert CROSS_ROTATION not in {row["code"] for row in findings}

    assert is_eligible(built, "א-s", "בוקר") and not is_eligible(built, "א-n", "בוקר")
