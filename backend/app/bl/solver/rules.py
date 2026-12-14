"""The workplace's own rules: seats, the shift manager (role seats are
`staffing.py`'s), נחפפים,
rest, runs of days and weekly hours.

These are the audit's blocking checks (`bl/audit/`) stated as constraints,
read from the same `policy()` thresholds, so a solved schedule is clean by
the same arithmetic that grades it. A seat nobody can legally take is the
one thing that stays priced rather than forbidden: an unfilled shift is
reported, never refused.

`rest_pairs` and `day_windows` are shared with the structured requests
(`requests.py`), which narrow them by person and by shift.
"""

import datetime
import math
from typing import Callable, Iterator, List, Optional, Tuple

from app.bl.shift_sequences import ShiftRule, forbidden_groups, rules_for
from app.bl.schedule_requests import concerns, covers
from app.common.errors import AgentError
from app.bl.audit import counts_toward_staffing
from app.bl.audit.roster import iso_week
from app.bl.audit.values import number
from app.bl.solver.model import HOUR_SCALE, MISSING_ROLE, SHADOW, UNFILLED, WISH, Model
from app.bl.roster_limits import apply_calendar_limits
from app.bl.solver.staffing import apply_staffing

# Two shifts further apart than this cannot be short of any rest we model.
_REST_HORIZON = datetime.timedelta(hours=96)


def apply_rules(model: Model) -> None:
    problem = model.problem
    prices = _gap_prices(problem)
    for index in range(len(problem.slots)):
        _seats(model, index, prices[index])
        _roles(model, index)
    _standing_sequences(model)
    apply_calendar_limits(model)
    apply_staffing(model)
    _shadows(model)
    for name in problem.people:
        for first, second in rest_pairs(problem, model, name, problem.policy["min_rest_hours"]):
            _forbid_pair(model, first, second)
        for variables, fixed in day_windows(problem, model, name, problem.policy["max_consecutive_days"]):
            model.at_most(variables, problem.policy["max_consecutive_days"] - fixed)
        _weekly_hours(model, name)


def _lateness(problem) -> List[int]:
    """Each slot's place counted from the end of the plan: 1 for the last
    slot to begin, more for every earlier one. Slots that begin together
    share a place; a slot with no clock goes by its date and grid order."""
    def when(index):
        begins = problem.times[index]["begins"]
        return problem.slots[index]["slot_date"], begins.isoformat() if begins else "", index
    starts = sorted({when(index)[:2] for index in range(len(problem.slots))}, reverse=True)
    place = {start: number for number, start in enumerate(starts, 1)}
    return [place[when(index)[:2]] for index in range(len(problem.slots))]


def _gap_prices(problem) -> List[int]:
    """What one empty seat of each slot costs in the gaps phase: the cube of
    its lateness, and for a regular shift more than every on-call seat of the
    plan together, so a כוננות is what stays empty (D63). A plan with no
    on-call beside a regular shift is priced by lateness alone."""
    prices = [place ** 3 for place in _lateness(problem)]
    waits = [slot["shift_name"] in problem.on_call for slot in problem.slots]
    if all(waits) or not any(waits):
        return prices
    above = 1 + sum(price * max(0, int(slot.get("headcount") or 0))
                    for price, slot in zip(prices, problem.slots))
    return [price if on_call else price + above for price, on_call in zip(prices, waits)]


def _seats(model: Model, index: int, gap_price: int) -> None:
    problem, slot = model.problem, model.problem.slots[index]
    fixed = sum(counts_toward_staffing(problem.people.get(row["employee"]), problem.profile)
                for row in problem.fixed_on(index))
    open_seats = max(0, int(slot.get("headcount") or 0) - fixed)
    placed = model.on_slot(index, problem.staff)
    model.at_most(placed, open_seats)
    if open_seats:
        model.price(UNFILLED, open_seats - sum(placed),
                    "לא נמצא שיבוץ חוקי ל%s בתאריך %s; המשמרת נשארה בחוסר."
                    % (slot["shift_name"], slot["slot_date"]), kind="unfilled")
        model.gaps.append(gap_price * (open_seats - sum(placed)))


def _roles(model: Model, index: int) -> None:
    problem, slot = model.problem, model.problem.slots[index]
    fixed = [problem.people.get(row["employee"], {}) for row in problem.fixed_on(index)]
    # Role seats (counts, fallbacks) are `staffing.py`'s.
    if slot.get("requires_shift_manager") and not any(p.get("is_shift_manager") for p in fixed):
        managers = model.on_slot(index, problem.holders(index, lambda p: bool(p.get("is_shift_manager"))))
        covered = model.bool_or(managers, "manager_%d" % index)
        model.price(MISSING_ROLE, 1 - covered, "אין מפקד/ת משמרת ב%s בתאריך %s."
                    % (slot["shift_name"], slot["slot_date"]), kind="manager")


# -- נחפפים ----------------------------------------------------------------


def _shadows(model: Model) -> None:
    """A נחפף/ת fills no seat, so only a reward places them: always beside
    one of their trainers, never more of them than counted people on the
    shift, and up to a regular share of the shifts (or the training
    policy's `shadow_shifts_per_week`)."""
    problem = model.problem
    if not problem.shadows:
        return
    for index in range(len(problem.slots)):
        shadows = model.on_slot(index, problem.shadows)
        if not shadows:
            continue
        fixed = problem.fixed_on(index)
        counted = sum(counts_toward_staffing(problem.people.get(row["employee"]), problem.profile)
                      for row in fixed)
        on_shift = {row["employee"] for row in fixed}
        model.cp.Add(sum(shadows) + sum(1 for row in fixed if row["employee"] in problem.shadows)
                     <= sum(model.on_slot(index, problem.staff)) + counted)
        for name in problem.shadows:
            var = model.placed(name, index)
            trainers = problem.trainers_of(name)
            if var is not None and not on_shift.intersection(trainers):
                model.cp.Add(var <= sum(model.on_slot(index, trainers)))
    training = problem.profile.get("training_policy")
    weekly = number(training.get("shadow_shifts_per_week"), 0.0) if isinstance(training, dict) else 0.0
    seats = sum(max(0, int(slot.get("headcount") or 0)) for slot in problem.slots)
    share = math.ceil(seats / len(problem.staff)) if problem.staff else 0
    for name in problem.shadows:
        placed = model.of_person(name)
        for var in placed.values():
            model.price(-SHADOW, var, kind="shadow")
        if weekly:
            weeks = {}
            for index, var in placed.items():
                week = iso_week(datetime.date.fromisoformat(problem.slots[index]["slot_date"]))
                weeks.setdefault(week, []).append(var)
            for week, variables in weeks.items():
                fixed = sum(1 for row in problem.fixed if row["employee"] == name and not row["past"]
                            and iso_week(datetime.date.fromisoformat(row["date"])) == week)
                model.at_most(variables, int(weekly) - fixed)
        else:
            fixed = sum(1 for row in problem.fixed if row["employee"] == name and not row["past"]
                        and row["date"] in problem.dates)
            model.at_most(list(placed.values()), share - fixed)


# -- rest ------------------------------------------------------------------


def rest_pairs(problem, model: Model, name: str, minimum: float,
               test: Optional[Callable[[dict, dict], bool]] = None) -> Iterator[Tuple]:
    """Pairs of this person's shifts closer than `minimum` hours. Each side
    is a placement variable or None for a fixed row; two fixed rows are
    already history and are skipped."""
    for earlier, first, later, second, gap in timed_pairs(problem, model, name):
        if gap < minimum and (test is None or test(earlier, later)):
            yield first, second


def timed_pairs(problem, model: Model, name: str,
                horizon: datetime.timedelta = _REST_HORIZON) -> Iterator[Tuple]:
    """Every pair of this person's clocked shifts starting within `horizon`
    of each other, with the hours of rest between them: (earlier row, its
    variable, later row, its variable, gap). A fixed row's variable is None;
    two fixed rows are history and are skipped."""
    items = _timed(problem, model, name)
    for position, (earlier, first) in enumerate(items):
        for later, second in items[position + 1:]:
            if later["begins"] - earlier["begins"] > horizon:
                break
            if first is None and second is None:
                continue
            gap = (later["begins"] - earlier["ends"]).total_seconds() / 3600.0
            yield earlier, first, later, second, gap


def _timed(problem, model: Model, name: str) -> List[Tuple[dict, object]]:
    items = [(row, None) for row in problem.fixed
             if row["employee"] == name and row["begins"] is not None]
    for index, var in model.of_person(name).items():
        times = problem.times[index]
        if times["begins"] is not None:
            slot = problem.slots[index]
            items.append((dict(times, shift=slot["shift_name"], date=slot["slot_date"]), var))
    return sorted(items, key=lambda item: (item[0]["begins"], item[0]["ends"]))


def _forbid_pair(model: Model, first, second) -> None:
    if first is None:
        model.cp.Add(second == 0)
    elif second is None:
        model.cp.Add(first == 0)
    else:
        model.cp.Add(first + second <= 1)


# -- runs of days ----------------------------------------------------------


def day_windows(problem, model: Model, name: str, limit: int,
                test: Optional[Callable[[str, str], bool]] = None) -> Iterator[Tuple[list, int]]:
    """Every `limit + 1`-day window touching the period: the worked-day
    flags inside it and how many of its days are already fixed as worked."""
    if limit <= 0 or not problem.dates:
        return
    fixed_days = {row["date"] for row in problem.fixed if row["employee"] == name
                  and (test is None or test(row["shift"], row["date"]))}
    flags = {}
    for day in problem.dates:
        if day in fixed_days:
            continue
        if test is None:
            flag = model.worked(name, day)
        else:
            placed = [var for index, var in model.of_person(name).items()
                      if problem.slots[index]["slot_date"] == day
                      and test(problem.slots[index]["shift_name"], day)]
            flag = model.bool_or(placed, "day") if placed else None
        if flag is not None:
            flags[day] = flag
    first = datetime.date.fromisoformat(problem.dates[0])
    last = datetime.date.fromisoformat(problem.dates[-1])
    start = first - datetime.timedelta(days=limit)
    while start <= last:
        days = [(start + datetime.timedelta(days=step)).isoformat() for step in range(limit + 1)]
        variables = [flags[day] for day in days if day in flags]
        if variables:
            yield variables, sum(day in fixed_days for day in days)
        start += datetime.timedelta(days=1)


# -- hours -----------------------------------------------------------------


def _weekly_hours(model: Model, name: str) -> None:
    problem = model.problem
    limit = number(problem.people[name].get("max_weekly_hours"), 0.0) \
        or problem.policy["max_weekly_hours"]
    weeks = {}
    for index, var in model.of_person(name).items():
        day = datetime.date.fromisoformat(problem.slots[index]["slot_date"])
        weeks.setdefault(iso_week(day), []).append((_tenths(problem.times[index]["hours"]), var))
    for week, placed in weeks.items():
        fixed = sum(_tenths(row["hours"]) for row in problem.fixed if row["employee"] == name
                    and iso_week(datetime.date.fromisoformat(row["date"])) == week)
        model.at_most([var for _, var in placed], _tenths(limit) - fixed,
                      scale=[hours for hours, _ in placed])


def _tenths(hours: float) -> int:
    return int(round(float(hours or 0.0) * HOUR_SCALE))


__all__ = ["apply_rules", "day_windows", "rest_pairs", "timed_pairs"]


def _standing_sequences(model):
    problem = model.problem
    rules = [rule for rule in rules_for(problem.profile) if rule.kind != "availability"]
    transitions = [(ShiftRule("after", r["shifts"][1], r["reason"], r["is_hard"], previous=r["shifts"][0]), r)
                   for r in problem.requests if r["kind"] == "avoid_transition"]
    if not rules and not transitions:
        return
    pins = {(r["employee"], r["date"], r["shift"]) for r in problem.pins}
    for name, person in problem.people.items():
        slots, variables = {}, {}
        for r in problem.fixed + problem.next_assignments:
            if r["employee"] == name:
                slots[r["date"], r["shift"]] = problem.shifts.get(r["shift"], {})
        for index, var in model.of_person(name).items():
            slot = problem.slots[index]
            key = slot["slot_date"], slot["shift_name"]
            slots[key], variables[key] = slot, var
        scoped = [(rule, None) for rule in rules]
        scoped.extend((rule, request) for rule, request in transitions if concerns(request, name))
        for rule, request in scoped:
            for group in forbidden_groups(rule, slots, problem.profile, person):
                if request and not covers(request, rule.shift, group[-1][0]):
                    continue
                free = [variables[key] for key in group if key in variables]
                if not free:
                    if rule.hard and any((name, *key) in pins for key in group):
                        raise AgentError("שיבוץ חובה של %s מפר את הכלל: %s" % (name, rule.text))
                    continue
                if rule.hard:
                    model.at_most(free, len(free) - 1)
                else:
                    weight = round(WISH * request["weight"]) if request else WISH
                    model.price_excess(free, len(free) - 1, weight,
                                       "העדפה שלא כובדה עבור %s: %s" % (name, rule.text), "wish")
