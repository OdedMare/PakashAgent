"""Checks about one person's week: bookings, availability, hours, rest."""

import datetime
from typing import Dict, List

from app.bl.roster_limits import monthly_officer_limit
from app.bl.audit.checks.base import AuditCheck, AuditInput
from app.bl.audit.codes import (
    CONSECUTIVE, DOUBLE_BOOKED, OVER_HOURS, SEVERITY_NOTICE, SEVERITY_WARNING,
    SHORT_REST, UNAVAILABLE, warning,
)
from app.bl.audit.constraints import constraint_conflicts, constraint_window
from app.bl.audit.roster import ends_at, iso_week, starts_at
from app.bl.audit.values import number, text


class DoubleBookedCheck(AuditCheck):
    """A repeated slot, or more assignments starting on one date than the
    workplace allows one person (`max_shifts_per_day`, one unless stated)."""

    def run(self, data: AuditInput) -> List[dict]:
        seen: Dict[tuple, int] = {}
        for row in data.rows:
            key = (row["employee"], row["date"], row["shift"])
            seen[key] = seen.get(key, 0) + 1
        warnings = [
            warning(
                DOUBLE_BOOKED, SEVERITY_WARNING,
                "%s משובץ %d פעמים למשמרת %s בתאריך %s."
                % (employee, count, shift, date),
                employee=employee, date=date, shift=shift,
            )
            for (employee, date, shift), count in seen.items() if count > 1
        ]

        cap = monthly_officer_limit(data.profile)
        a_day = data.policy["max_shifts_per_day"]
        shifts = {}
        for employee, date, shift in seen:
            shifts.setdefault((employee, date), []).append(shift)
        for (employee, date), names in shifts.items():
            if len(names) > a_day:
                most = "ממשמרת אחת" if a_day == 1 else "מ-%d משמרות" % a_day
                warnings.append(warning(DOUBLE_BOOKED, SEVERITY_WARNING,
                    "%s משובץ/ת ליותר %s ביום %s: %s" % (employee, most, date, ", ".join(names)),
                    employee=employee, date=date))
        if cap is not None:
            officers = {p.get("name") for p in data.employees if p.get("rank_group") == "officer"}
            months = {}
            for employee, date, shift in seen:
                if employee in officers:
                    key = employee, date[:7]
                    months[key] = months.get(key, 0) + 1
            for (employee, month), count in months.items():
                if count > cap:
                    warnings.append(warning("monthly_shifts", SEVERITY_WARNING,
                        "%s משובץ/ת ל-%d משמרות בחודש %s, מעל המכסה של %d" % (employee, count, month, cap),
                        employee=employee, details={"month": month, "count": count, "limit": cap}))
        return warnings


class StandingSequenceCheck(AuditCheck):
    def run(self, data: AuditInput) -> List[dict]:
        from app.bl.shift_sequences import forbidden_groups, rules_for
        rules = [rule for rule in rules_for(data.profile) if rule.kind != "availability"]
        if not rules:
            return []
        by_employee = {}
        for row in data.rows:
            slots = by_employee.setdefault(row["employee"], {})
            slots[row["date"], row["shift"]] = {"start_time": row["start"]}
        people = {person["name"]: person for person in data.employees if person.get("name")}
        findings = []
        for name, slots in by_employee.items():
            for rule in rules:
                for group in forbidden_groups(rule, slots, data.profile, people.get(name, {})):
                    date, shift = group[-1] if rule.kind != "run" else group[0]
                    findings.append(warning("shift_sequence", SEVERITY_WARNING if rule.hard else SEVERITY_NOTICE,
                                            "%s (%s): %s" % (name, date, rule.text),
                                            employee=name, date=date, shift=shift))
        return findings


class UnavailableCheck(AuditCheck):
    """Assignments that contradict hard or soft availability windows."""

    def run(self, data: AuditInput) -> List[dict]:
        # A constraint only ever matches its own person's rows, so each row
        # is checked against that person's constraints alone, in their
        # original order. Scanning the whole team's list per row was the
        # cost of every audit on a roster with a rotation's home days.
        by_person: Dict[str, List[dict]] = {}
        for item in data.availability:
            if isinstance(item, dict):
                by_person.setdefault(text(item.get("employee")), []).append(item)
        warnings = []
        for row in data.rows:
            item = next(
                (item for item in by_person.get(text(row.get("employee")), [])
                 if constraint_conflicts(row, item)),
                None,
            )
            if item is not None:
                warnings.append(self._warning(row, item))
        return warnings

    @staticmethod
    def _warning(row: dict, item: dict) -> dict:
        reason = text(item.get("reason"))
        hard = item.get("is_hard", True) is not False
        duty = item.get("constraint_type") == "duty"
        window = constraint_window(item)
        return warning(
            UNAVAILABLE,
            SEVERITY_WARNING if hard else SEVERITY_NOTICE,
            "%s משובץ ל%s בתאריך %s בזמן %s%s%s."
            % (row["employee"], row["shift"], row["date"],
               "תורנות חוסמת" if duty else "אילוץ" if hard else "העדפה",
               " (%s)" % window if window else "",
               " (%s)" % reason if reason else ""),
            employee=row["employee"], date=row["date"], shift=row["shift"],
            details={
                "is_hard": hard,
                "start_time": text(item.get("start_time")),
                "end_time": text(item.get("end_time")),
                "constraint_type": item.get("constraint_type") or "availability",
                "reason": reason,
            },
        )


class OverHoursCheck(AuditCheck):
    """Weekly hours past the ceiling, per person.

    Weeks are ISO weeks off the assignment date rather than the planning
    period: a person's rest does not reset because a new schedule started
    midweek.
    """

    def run(self, data: AuditInput) -> List[dict]:
        limits = self._limits(data.employees)
        totals: Dict[tuple, float] = {}
        for row in data.rows:
            if row["day"] is not None:
                key = (row["employee"],) + iso_week(row["day"])
                totals[key] = totals.get(key, 0.0) + row["hours"]
        warnings = []
        for (employee, year, week), hours in totals.items():
            limit = limits.get(employee, data.policy["max_weekly_hours"])
            if hours > limit:
                warnings.append(warning(
                    OVER_HOURS, SEVERITY_WARNING,
                    "ל%s יש %.1f שעות בשבוע %d/%d, מעל התקרה של %.1f."
                    % (employee, hours, week, year, limit),
                    employee=employee,
                    details={"hours": round(hours, 2), "limit": limit,
                             "week": week, "year": year},
                ))
        return warnings

    @staticmethod
    def _limits(employees: List[dict]) -> Dict[str, float]:
        limits = {}
        for employee in employees:
            if not isinstance(employee, dict) or not text(employee.get("name")):
                continue
            limit = number(employee.get("max_weekly_hours"), 0.0)
            if limit > 0:
                limits[text(employee.get("name"))] = limit
        return limits


class ConsecutiveDaysCheck(AuditCheck):
    """Runs of consecutive worked days past the ceiling.

    Counts distinct days: two shifts on one day are one day worked here, and
    the thing that makes them a problem is rest, reported separately.
    """

    def run(self, data: AuditInput) -> List[dict]:
        days: Dict[str, set] = {}
        for row in data.rows:
            if row["day"] is not None:
                days.setdefault(row["employee"], set()).add(row["day"])
        limit = data.policy["max_consecutive_days"]
        return [
            warning(
                CONSECUTIVE, SEVERITY_WARNING,
                "%s עובד %d ימים ברצף מ-%s, מעל המקסימום של %d."
                % (employee, length, start.isoformat(), limit),
                employee=employee, date=start.isoformat(),
                details={"days": length, "limit": limit},
            )
            for employee, worked in days.items()
            for start, length in runs(sorted(worked))
            if length > limit
        ]


def runs(days: List[datetime.date]) -> List[tuple]:
    """(first day, length) for each maximal run of consecutive dates."""
    found = []
    start = previous = None
    length = 0
    for day in days:
        if previous is not None and (day - previous).days == 1:
            length += 1
        else:
            if start is not None:
                found.append((start, length))
            start, length = day, 1
        previous = day
    if start is not None:
        found.append((start, length))
    return found


class ShortRestCheck(AuditCheck):
    """Too little time between the end of one shift and the next one's start.

    Also what catches two shifts that genuinely overlap: they come out as a
    negative gap, the same class of problem -- the person cannot be in both.
    """

    def run(self, data: AuditInput) -> List[dict]:
        minimum = data.policy["min_rest_hours"]
        by_employee: Dict[str, List[dict]] = {}
        for row in data.rows:
            if row["day"] is not None and row["start"] is not None \
                    and row["end"] is not None:
                by_employee.setdefault(row["employee"], []).append(row)
        warnings = []
        for employee, worked in by_employee.items():
            ordered = sorted(worked, key=starts_at)
            for earlier, later in zip(ordered, ordered[1:]):
                gap = (starts_at(later) - ends_at(earlier)).total_seconds() / 3600.0
                if gap < minimum:
                    warnings.append(_short_rest(employee, earlier, later, gap, minimum))
        return warnings


def _short_rest(employee, earlier, later, gap, minimum) -> dict:
    return warning(
        SHORT_REST, SEVERITY_WARNING,
        "ל%s יש %.1f שעות מנוחה בין %s ב-%s לבין %s ב-%s, פחות מ-%.1f."
        % (employee, gap, earlier["shift"], earlier["date"],
           later["shift"], later["date"], minimum),
        employee=employee, date=later["date"], shift=later["shift"],
        details={
            "rest_hours": round(gap, 2), "minimum": minimum,
            "earlier_date": earlier["date"], "earlier_shift": earlier["shift"],
            "later_date": later["date"], "later_shift": later["shift"],
        },
    )
