"""Whose cycle a person turns on, when the roster spans several teams (D57).

A מכלול's own schedule is stood by soldiers of several organic teams, each
with its own anchors, hours and day cycles. The schedule's profile carries
every team's `workplace` in `home_units`, and a person names theirs in
`home_team`. Every function here that reads a cycle *for a person* asks
`home_profile` first; for an ordinary team it is the profile itself.
"""

from typing import List

from app.bl.shared import text


def home_profile(profile: dict, person: dict) -> dict:
    """`profile` with the cycles of this person's own team. The shifts stay
    the schedule's: they are what the person would stand."""
    units = (profile or {}).get("home_units")
    unit = units.get(text((person or {}).get("home_team"))) if isinstance(units, dict) else None
    if not isinstance(unit, dict):
        return profile
    return dict(profile, workplace=unit.get("workplace") or {}, home_units=None)


def by_home(profile: dict) -> List[dict]:
    """One profile per organic team, each with its own people and cycles; an
    ordinary team's profile is the only one."""
    units = (profile or {}).get("home_units")
    if not isinstance(units, dict):
        return [profile]
    groups: dict = {}
    for person in profile.get("employees") or []:
        if isinstance(person, dict):
            groups.setdefault(text(person.get("home_team")), []).append(person)
    return [dict(home_profile(profile, people[0]), employees=people, home_units=None)
            for people in groups.values()]
