"""Who stands a מכלול's own schedule: the soldiers of its organic teams (D57).

An organic team keeps its people. Its commander adds them, sets how they go
home, approves their leave and their duties. The מכלול keeps one schedule
they all stand, whose roster is never typed: it is written here from the
organic teams, again after every save in any of them, in that save's own
transaction. Leave and duties are not copied at all -- the repository reads
them through `complex_people` (`records.availability()`).

Two things belong to the schedule rather than the soldier's team, and
survive the rewrite: which of the מכלול's shifts each person may stand
(`eligible_shifts`), and everything that is not the roster (shifts, rules,
limits).

Each team rotates on its own anchors, so its `workplace` travels beside the
roster in `home_units`, and `bl/rotation` reads a person's cycle from there.
"""

import copy
from typing import Dict, List, Optional

from app.bl import compiled_sources
from app.bl.shared import dict_items, text
from app.common.errors import AgentError
from app.common.time_context import israel_today

# What the מכלול decides about a person; the rest is their own team's.
_POOL_FIELDS = ("eligible_shifts", "archived_eligible_shifts", "special_shifts")

REFUSE_SCHEDULE = (
    "זה צוות אורגני: החיילים שלו משובצים בסידור של מכלול %s, ולא בסידור נפרד"
)


def is_pool(profile: Optional[dict]) -> bool:
    """Whether this profile is a מכלול's own schedule."""
    return isinstance((profile or {}).get("home_units"), dict)


def organic_teams(profile: Optional[dict]) -> Optional[List[dict]]:
    """The organic teams standing this schedule, or None for an ordinary
    team: what a shift's `allowed_teams` is chosen from."""
    if not is_pool(profile):
        return None
    return sorted(
        ({"id": team_id, "name": text((unit or {}).get("name"))}
         for team_id, unit in profile["home_units"].items()),
        key=lambda row: row["name"],
    )


def pool_of(repository, team_id: str) -> Optional[dict]:
    """The schedule this organic team's soldiers stand, or None. Repositories
    without מכלולים (the unit tests' fakes) have none."""
    reader = getattr(repository, "team_pool", None)
    return reader(team_id) if reader is not None else None


def sync_complex(repository, complex_id: str) -> Optional[str]:
    """Bring the מכלול's schedule in line with its organic teams, opening it
    when the first one joins. Returns the schedule's team id, if it has one."""
    if not hasattr(repository, "complex_organic_teams"):
        return None
    pool_id = repository.complex_pool(complex_id)
    if pool_id is None:
        if not repository.complex_organic_teams(complex_id):
            return None
        name = repository.get_complex(complex_id)["name"]
        pool_id = repository.create_complex_pool(complex_id, "סידור %s" % name)
    _sync(repository, complex_id, pool_id)
    return pool_id


def rename_schedule(repository, complex_id: str, complex_name: str) -> None:
    """The מכלול was renamed: its schedule is called after it."""
    reader = getattr(repository, "complex_pool", None)
    pool_id = reader(complex_id) if reader is not None else None
    if pool_id:
        repository.update_team_admin(pool_id, {"name": "סידור %s" % complex_name})


def sync_team(
    repository, team_id: str, renamed: Optional[Dict[str, str]] = None,
    removed: Optional[List[str]] = None,
) -> None:
    """After an organic team's roster was saved: carry it to the schedule its
    soldiers stand. Nothing happens for any other team."""
    pool = pool_of(repository, team_id)
    if pool is not None:
        _sync(repository, pool["complex_id"], pool["team_id"],
              team_id, renamed or {}, removed or [])


def _sync(repository, complex_id, pool_id, team_id="", renamed=None, removed=None):
    current = repository.team_profile(pool_id)
    roster = _Roster(current, repository.complex_people(pool_id))
    if team_id:
        roster.rename(team_id, renamed)
        roster.remove(team_id, removed)
    for team in repository.complex_organic_teams(complex_id):
        roster.add_team(team, repository.team_profile(team["id"]) or {})
    profile = roster.profile(repository.get_complex(complex_id)["name"])
    # The names first: the rename below rewrites rows that point at them.
    if roster.people() != roster.known:
        repository.save_complex_people(pool_id, roster.people())
    if current is None:
        repository.create_team_profile(pool_id, profile)
    elif roster.renames or roster.removed:
        repository.update_team_profile_with_identity_changes(
            pool_id, profile, None, roster.renames, {}, roster.removed)
    elif profile != current:
        repository.update_team_profile(pool_id, profile)
    else:
        return
    compiled_sources.queue(repository, pool_id)


class _Roster:
    """The schedule's roster being rewritten, and who each name on it is."""

    def __init__(self, current: Optional[dict], known: List[dict]):
        self._current = current or {}
        self.known = sorted(known, key=lambda row: row["name"])
        self._names = {(row["team_id"], row["employee"]): row["name"] for row in known}
        self._before = {text(row.get("name")): row
                        for row in dict_items(self._current.get("employees"))}
        self._rows: List[dict] = []
        self._units = dict(self._current.get("home_units") or {})
        self.renames: Dict[str, str] = {}
        self.removed: List[str] = []

    def rename(self, team_id: str, renamed: Dict[str, str]) -> None:
        for old, new in renamed.items():
            name = self._names.pop((team_id, old), None)
            if name is None:
                continue
            chosen = self._free(new, text((self._units.get(team_id) or {}).get("name")))
            self._names[(team_id, new)] = chosen
            self._before[chosen] = self._before.pop(name, {})
            self.renames[name] = chosen

    def remove(self, team_id: str, removed: List[str]) -> None:
        for employee in removed:
            name = self._names.pop((team_id, employee), None)
            if name is not None:
                self._before.pop(name, None)
                self.removed.append(name)

    def add_team(self, team: dict, profile: dict) -> None:
        self._units[team["id"]] = {
            "name": team["name"], "workplace": profile.get("workplace") or {},
        }
        people = [row for row in dict_items(profile.get("employees"))
                  if text(row.get("name"))]
        for person in people:
            key = (team["id"], text(person["name"]))
            if key not in self._names:
                self._names[key] = self._free(key[1], team["name"])
        for person in people:
            self._rows.append(self._person(team, person))

    def _person(self, team: dict, person: dict) -> dict:
        home = text(person["name"])
        name = self._names[(team["id"], home)]
        before = self._before.get(name) or {}
        row = copy.deepcopy(person)
        row.update(name=name, home_team=team["id"], home_name=home)
        for key in _POOL_FIELDS:
            row.pop(key, None)
            if before.get(key):
                row[key] = list(before[key])
        row.setdefault("eligible_shifts", [])
        if isinstance(row.get("trainers"), list):
            row["trainers"] = [self._names.get((team["id"], text(item)), item)
                               for item in row["trainers"]]
        return row

    def _free(self, name: str, team_name: str) -> str:
        """`name`, or the name with its team when somebody has it already."""
        taken = set(self._names.values())
        choice, number = name, 1
        while choice in taken:
            choice = "%s (%s)" % (name, team_name) if number == 1 \
                else "%s (%s %d)" % (name, team_name, number)
            number += 1
        return choice

    def people(self) -> List[dict]:
        return sorted(
            ({"name": name, "team_id": team_id, "employee": employee}
             for (team_id, employee), name in self._names.items()),
            key=lambda row: row["name"],
        )

    def profile(self, complex_name: str) -> dict:
        """The whole profile. Whoever no organic team lists any more -- their
        team left the מכלול -- stays on it as departed, so the weeks they
        stood keep their names."""
        updated = copy.deepcopy(self._current) or _first_profile(complex_name)
        present = {row["name"] for row in self._rows}
        today = israel_today().isoformat()
        gone = [
            dict(row, inactive_from=min(text(row.get("inactive_from")) or today, today))
            for name, row in self._before.items() if name not in present and row
        ]
        updated["employees"] = self._rows + gone
        updated["home_units"] = self._units
        return updated


def _first_profile(complex_name: str) -> dict:
    # Late: the profile package calls this module after a save.
    from app.bl.profile_service.workplace import workplace

    return {
        "workplace": workplace({"name": "סידור %s" % complex_name}),
        "shifts": [], "rules": [],
        "completeness": {"complete": True, "missing_topics": [], "open_points": []},
    }


# What an edit on the מכלול's schedule may not change about a soldier.
_OWN_FIELDS = (
    "role", "service_type", "rank_group", "exit_pattern", "rotation_group",
    "is_shift_manager", "can_train", "competence", "on_duty", "inactive_from",
    "notes", "recurring_constraints", "min_weekly_shifts", "max_weekly_shifts",
    "basic_training", "squad", "shift_qualification", "works_nights",
)


def _stated(row: dict, key: str):
    """A field's value, with "never said" read as its default."""
    return row.get(key) is not False if key in ("on_duty", "works_nights") else row.get(key) or None


def edited_roster(current: dict, offered: List[dict]) -> List[dict]:
    """The schedule's roster after a save there: only each person's allowed
    shifts are taken from it. Anything else is refused by name rather than
    dropped, since a save that says "נשמר" and changed nothing is worse."""
    sent = {text(row.get("name")): row for row in dict_items(offered)}
    saved = dict_items(current.get("employees"))
    extra = sorted(set(sent) - {text(row.get("name")) for row in saved})
    if extra:
        raise AgentError("את %s מוסיפים בצוות האורגני, ומשם הוא/היא מגיע/ה לסידור המכלול"
                         % (extra[0] or "החייל/ת"))
    result = []
    for row in saved:
        edit = sent.get(text(row.get("name")))
        if edit is None:
            result.append(row)
            continue
        if any(_stated(edit, key) != _stated(row, key)
               for key in _OWN_FIELDS if key in edit):
            raise AgentError("הפרטים של %s מנוהלים בצוות האורגני שלו/ה; "
                             "כאן אפשר לשנות רק את המשמרות המותרות" % text(row["name"]))
        result.append(dict(row, **{
            key: [text(item) for item in edit.get(key) or [] if text(item)]
            for key in ("eligible_shifts", "special_shifts")
            if key in edit or key == "eligible_shifts"}))
    return result


def refuse_own_schedule(repository, team_id: str) -> None:
    """An organic team builds no schedule: its soldiers would stand two."""
    pool = pool_of(repository, team_id)
    if pool is not None:
        raise AgentError(REFUSE_SCHEDULE % pool["complex_name"])


__all__ = [
    "edited_roster", "is_pool", "organic_teams", "pool_of", "refuse_own_schedule",
    "rename_schedule", "sync_complex", "sync_team",
]
