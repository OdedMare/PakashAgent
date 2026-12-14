"""The fair fill (`complex_duties/fill.py`) and the balance, pure."""

import datetime

from app.bl.complex_duties.balance import balance
from app.bl.complex_duties.fill import suggest

D = datetime.date
MON, TUE, FRI = D(2026, 11, 16), D(2026, 11, 17), D(2026, 11, 20)
KITCHEN = {"id": "k", "name": "מטבח", "seats": 1, "days": [], "weight": 1, "active": True}


def _soldier(name, team="t1", team_name="משמרת א"):
    return {"team_id": team, "team_name": team_name, "name": name,
            "person": {"name": name}, "profile": {}}


def _duty(name, day, team="t1", weight=1, type_id="k", blocks=True):
    return {"team_id": team, "employee": name, "duty_date": day.isoformat(),
            "duty_type_id": type_id, "weight": weight, "blocks": blocks}


def _fill(soldiers, dates, duties=(), shifts=None, ruled=None, types=(KITCHEN,), busy=None):
    return suggest(list(types), list(dates), soldiers, list(duties), shifts or {},
                   ruled or (lambda soldier, day: ""), busy)


def _picks(result):
    return [(row["duty_date"], row["employee"]) for row in result["proposals"]]


def test_the_fewest_duties_first_and_the_count_moves_as_it_fills():
    soldiers = [_soldier("אבי"), _soldier("דנה"), _soldier("יוסי")]
    past = [_duty("אבי", D(2026, 11, 2)), _duty("דנה", D(2026, 11, 3)), _duty("דנה", D(2026, 11, 4))]

    result = _fill(soldiers, [MON, TUE, D(2026, 11, 18)], past)

    # יוסי had none, then אבי had one; on Wednesday both stood a duty a day
    # or two before, so דנה -- two duties, but two weeks clear -- stands it.
    assert _picks(result) == [("2026-11-16", "יוסי"), ("2026-11-17", "אבי"), ("2026-11-18", "דנה")]
    assert "בלי תורנויות" in result["proposals"][0]["reason"]


def test_a_heavier_weight_counts_more():
    soldiers = [_soldier("אבי"), _soldier("דנה")]
    past = [_duty("אבי", D(2026, 11, 2), weight=2), _duty("דנה", D(2026, 11, 3))]
    assert _picks(_fill(soldiers, [MON], past)) == [("2026-11-16", "דנה")]


def test_whoever_is_ruled_out_is_skipped_and_an_empty_seat_is_reported():
    soldiers = [_soldier("אבי"), _soldier("דנה")]
    result = _fill(soldiers, [MON], ruled=lambda soldier, day: "בבית" if soldier["name"] == "אבי" else "")
    assert _picks(result) == [("2026-11-16", "דנה")]

    nobody = _fill(soldiers, [MON], ruled=lambda soldier, day: "בבית")
    assert nobody["proposals"] == []
    assert nobody["unfilled"] == [{"duty_type_id": "k", "duty_type": "מטבח", "duty_date": "2026-11-16"}]


def test_seats_already_taken_are_not_filled_again_and_one_duty_a_day():
    two = dict(KITCHEN, seats=2)
    guard = {"id": "g", "name": "שמירה", "seats": 1, "days": [], "weight": 1, "active": True}
    soldiers = [_soldier("אבי"), _soldier("דנה"), _soldier("יוסי")]
    taken = [_duty("אבי", MON)]

    result = _fill(soldiers, [MON], taken, types=(two, guard))

    # One kitchen seat left and the guard seat: two different soldiers, not אבי.
    assert sorted(row["employee"] for row in result["proposals"]) == ["דנה", "יוסי"]


def test_fewer_shifts_and_no_shift_that_day_break_a_tie():
    soldiers = [_soldier("אבי"), _soldier("דנה")]
    shifts = {("t1", "אבי"): {D(2026, 11, 10), D(2026, 11, 11)}, ("t1", "דנה"): {D(2026, 11, 10)}}
    assert _picks(_fill(soldiers, [MON], shifts=shifts)) == [("2026-11-16", "דנה")]

    same = {("t1", "אבי"): {MON}, ("t1", "דנה"): {D(2026, 11, 10)}}
    assert _picks(_fill(soldiers, [MON], shifts=same)) == [("2026-11-16", "דנה")]


def test_weekends_are_shared_apart():
    soldiers = [_soldier("אבי"), _soldier("דנה")]
    past = [_duty("אבי", D(2026, 11, 3)), _duty("דנה", D(2026, 11, 7))]  # דנה's was a Saturday
    assert _picks(_fill(soldiers, [FRI], past)) == [("2026-11-20", "אבי")]


def test_a_kind_runs_only_on_its_days_and_a_retired_one_not_at_all():
    weekend = dict(KITCHEN, days=["שישי", "שבת"])
    retired = dict(KITCHEN, id="r", active=False)
    result = _fill([_soldier("אבי")], [MON, FRI], types=(weekend, retired))
    assert _picks(result) == [("2026-11-20", "אבי")]


def test_the_same_input_gives_the_same_answer():
    soldiers = [_soldier("דנה", "t2", "משמרת ב"), _soldier("אבי"), _soldier("יוסי", "t2", "משמרת ב")]
    first = _picks(_fill(soldiers, [MON, TUE]))
    assert first == _picks(_fill(list(reversed(soldiers)), [MON, TUE]))
    assert first[0] == ("2026-11-16", "אבי")  # משמרת א before משמרת ב


class _Ledger:
    def __init__(self, soldiers, duties, shift_days):
        self.soldiers, self.duties, self.shift_days = soldiers, duties, shift_days

    def serving(self, soldier):
        return not soldier["person"].get("inactive_from")


def test_the_balance_counts_per_soldier_team_and_kind():
    soldiers = [_soldier("אבי"), _soldier("דנה"), _soldier("נועה", "t2", "משמרת ב"),
                dict(_soldier("רון"), person={"name": "רון", "inactive_from": "2026-11-01"})]
    duties = [_duty("אבי", MON), _duty("אבי", FRI, weight=2, type_id="g"),
              _duty("נועה", TUE, team="t2", blocks=False), _duty("דנה", D(2026, 11, 1))]
    guard = {"id": "g", "name": "שמירה", "seats": 1, "days": ["שישי"], "weight": 2, "active": True}
    ledger = _Ledger(soldiers, duties, {("t1", "דנה"): {MON, TUE}})

    result = balance(ledger, [KITCHEN, guard], MON, FRI)

    people = {row["employee"]: row for row in result["people"]}
    assert "רון" not in people
    assert (people["אבי"]["duties"], people["אבי"]["duty_load"], people["אבי"]["weekend_duties"]) == (2, 3, 1)
    assert (people["נועה"]["recorded"], people["דנה"]["duties"], people["דנה"]["load"]) == (1, 0, 2)
    assert [row["employee"] for row in result["people"]][0] == "אבי"
    assert result["spread"] == {"most": 3, "least": 0, "gap": 3}
    kinds = {row["duty"]: (row["filled"], row["required"]) for row in result["types"]}
    assert kinds == {"מטבח": (1, 5), "שמירה": (1, 1)}  # a recorded duty fills no seat
    assert [(team["team_name"], team["average"]) for team in result["teams"]] == [
        ("משמרת א", 1.5), ("משמרת ב", 1.0)]


def test_a_free_soldier_wins_over_a_lighter_one_on_a_shift_the_duty_would_take():
    soldiers = [_soldier("אבי"), _soldier("דנה")]
    # דנה carries more shifts, but אבי's night on Sunday ends on Monday morning.
    shifts = {("t1", "אבי"): {D(2026, 11, 15)}, ("t1", "דנה"): {D(2026, 11, 10), D(2026, 11, 11)}}
    busy = {("t1", "אבי"): {D(2026, 11, 15), MON}, ("t1", "דנה"): {D(2026, 11, 10), D(2026, 11, 11)}}
    result = _fill(soldiers, [MON], shifts=shifts, busy=busy)
    assert _picks(result) == [("2026-11-16", "דנה")]
    # Fewer duties still comes first: a free soldier does not jump that.
    assert _picks(_fill(soldiers, [MON], [_duty("דנה", D(2026, 11, 2))], shifts, busy=busy)) == [
        ("2026-11-16", "אבי")]


def test_duties_are_spread_wide_never_day_after_day():
    soldiers = [_soldier(name) for name in ("אבי", "דנה", "יוסי", "נועה", "רון", "שירה", "תמר", "גיל")]
    days = [MON + datetime.timedelta(days=n) for n in range(14)]

    result = _fill(soldiers, days)

    by_soldier = {}
    for day, name in _picks(result):
        by_soldier.setdefault(name, []).append(D.fromisoformat(day))
    gaps = [(b - a).days for dates in by_soldier.values() for a, b in zip(dates, dates[1:])]
    # Eight soldiers, one seat a day: about every eighth day, and never
    # closer than six even where the fewest-duties rule picks first.
    assert gaps and min(gaps) >= 6 and gaps.count(8) >= 4


def test_a_stored_duty_ahead_keeps_its_soldier_off_the_days_before_it():
    soldiers = [_soldier("אבי"), _soldier("דנה")]
    ahead = [_duty("אבי", D(2026, 11, 18)), _duty("דנה", D(2026, 11, 2))]
    # One duty each, but אבי's is two days ahead of Monday.
    assert _picks(_fill(soldiers, [MON], ahead)) == [("2026-11-16", "דנה")]


def test_too_close_is_taken_only_when_nobody_else_is_free():
    soldiers = [_soldier("אבי"), _soldier("דנה")]
    result = _fill(soldiers, [MON, TUE, D(2026, 11, 18)])
    # Two soldiers and three days in a row: the third day must go to
    # whoever is furthest, and the reason says it is close.
    assert _picks(result) == [("2026-11-16", "אבי"), ("2026-11-17", "דנה"), ("2026-11-18", "אבי")]
    assert "קרוב לתורנות אחרת" in result["proposals"][2]["reason"]


def test_a_kind_asks_for_seats_only_from_the_day_it_was_created():
    kitchen = dict(KITCHEN, created_at=datetime.datetime(2026, 11, 19, 8, 30))
    result = balance(_Ledger([], [], {}), [kitchen], MON, FRI)
    assert result["types"][0]["required"] == 2  # Thursday and Friday


def test_a_duty_is_offered_only_to_whom_it_is_open_and_the_narrow_one_first():
    officer = _soldier("אבי")
    officer["person"] = {"name": "אבי", "service_type": "standard", "rank_group": "officer"}
    soldiers = [officer, _soldier("דנה")]
    duty_officer = dict(KITCHEN, id="o", name="קצין תורן", allowed_statuses=["officer"])

    # The kitchen comes first and אבי would win it by name: he is kept for
    # the duty only he may stand.
    result = _fill(soldiers, [MON], types=(KITCHEN, duty_officer))
    assert {row["duty_type_id"]: row["employee"] for row in result["proposals"]} == {
        "o": "אבי", "k": "דנה"}

    # With no officer free the seat is reported, never given to another.
    nobody = _fill([_soldier("דנה")], [MON], types=(duty_officer,))
    assert nobody["proposals"] == []
    assert [row["duty_type_id"] for row in nobody["unfilled"]] == ["o"]
