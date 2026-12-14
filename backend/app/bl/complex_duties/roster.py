"""The duty picker's list: every soldier a duty may be given to."""

from typing import List

from app.bl.complex_duties import values
from app.bl.shared import switched_off, text


def duty_roster(repository, teams: List[dict]) -> List[dict]:
    """Name, role, מעמד and the day they left, if they did. A משמרת the מכלול only
    views is not offered (D56); an organic team's soldiers are, marked,
    since their commander rules on each duty (D57)."""
    rows = []
    for team in teams:
        if not values.takes_duties(team):
            continue
        profile = repository.team_profile(team["id"]) or {}
        soldiers = [
            {"name": text(person.get("name")), "role": text(person.get("role")),
             "inactive_from": text(person.get("inactive_from")),
             "on_duty": not switched_off(person),
             "status": values.status_of(person)}
            for person in profile.get("employees") or []
            if isinstance(person, dict) and text(person.get("name"))
        ]
        rows.append({"id": team["id"], "name": team["name"],
                     "active": team["active"], "soldiers": soldiers,
                     "organic": team.get("access") == "organic"})
    return rows
