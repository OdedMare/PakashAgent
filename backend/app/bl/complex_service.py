"""A מכלול: several workplaces under one commander (D43).

Each workplace stays a team; this owns what is new above them -- the
operator linking teams into a מכלול and setting its commander's password,
the commander signing in and entering a workplace, the combined board, and
the notices that tell a workplace's manager what the commander changed.

Entering a workplace is not a second set of manager routes. The commander
is handed an ordinary boss cookie for that team, marked with the מכלול, so
the board, the chat, statistics and setup all serve them unchanged; the
guards re-check the link on every request (`api/dependencies.py`).
"""

import re
from contextlib import nullcontext
from typing import Dict, List, Optional

from app.bl import complex_roster
from app.bl.complex_board import combined_board
from app.bl.complex_routing import route as route_sentence
from app.bl.complex_soldiers import other_teams, soldiers_board, team_inside
from app.common.errors import AgentError, ConflictError, ForbiddenError, NotFoundError
from app.common.time_context import israel_today

# What a commander's write did, in the words the manager reads (D43). The
# first pattern matching `METHOD path` names it; a write matching none is
# still recorded, as a general change. Reads, and writes that only check or
# preview, are left out -- they change nothing the manager needs to hear of.
_QUIET = re.compile(
    r"^POST /api/(schedule/(check|import/preview|departure/preview|propose)"
    r"|profile/rotation-preview|agent/chats(/[^/]+/(stop|messages/[^/]+/dismiss))?$)"
)
_ACTIONS = (
    (r"^POST /api/schedule/(assign|unassign|move|apply)$", "שינה שיבוץ בלוח"),
    (r"^POST /api/schedule/(generate|blank)", "בנה סידור"),
    (r"^POST /api/schedule/[^/]+/publish$", "פרסם סידור"),
    (r"^POST /api/schedule/[^/]+/unpublish$", "החזיר סידור לטיוטה"),
    (r"^(POST /api/schedule/[^/]+/clear|DELETE /api/schedule/[^/]+)$",
     "ניקה או מחק סידור"),
    (r"^POST /api/schedule/departure$", "רשם עזיבה של חייל"),
    (r"^POST /api/schedule/import/confirm$", "ייבא סידור מקובץ"),
    (r"^(POST|DELETE) /api/schedule/constraints", "עדכן אילוצים"),
    (r"^(POST|PATCH|DELETE) /api/schedule/preferences", "עדכן העדפות לסוכן"),
    (r"^POST /api/schedule/(requests|swaps)/", "טיפל בבקשות החיילים"),
    (r"^(PUT|DELETE) /api/profile", "שינה את הגדרות המשמרת"),
    (r"^POST /api/agent/chats/[^/]+/messages/[^/]+/apply$",
     "אישר שינוי מהשיחה עם הסוכן"),
    (r"^POST /api/agent/chats", "שוחח עם הסוכן"),
)
_GENERAL = "ביצע שינוי"


def describe_action(method: str, path: str) -> Optional[str]:
    """The manager-facing words for a commander's request, or None when
    there is nothing to tell (a read, a check, a preview)."""
    method = (method or "").upper()
    if method in ("GET", "HEAD", "OPTIONS"):
        return None
    line = "%s %s" % (method, path.rstrip("/"))
    if _QUIET.match(line):
        return None
    for pattern, words in _ACTIONS:
        if re.match(pattern, line):
            return words
    return _GENERAL


class ComplexService:
    def __init__(self, repository, workspace, schedules=None):
        self._repository = repository
        self._workspace = workspace
        self._schedules = schedules

    # --- the operator --------------------------------------------------------

    def list_for_admin(self) -> List[dict]:
        return self._repository.admin_complexes()

    def create(
        self, name: str, password: str, team_ids: List[str],
        view_team_ids: Optional[List[str]] = None,
        organic_team_ids: Optional[List[str]] = None,
    ) -> dict:
        """`view_team_ids` are the teams joined for viewing only (D56),
        `organic_team_ids` those whose soldiers stand the מכלול's own
        schedule (D57)."""
        clean = self._name(name)
        self._workspace.validate_password(password)
        with self._one_change():
            created = self._repository.create_complex(clean, password)
            if team_ids:
                self._link(created["id"], list(team_ids), list(view_team_ids or []),
                           list(organic_team_ids or []) or None)
        return self._admin_row(created["id"])

    def _one_change(self):
        """Links and the schedule built from them, together or not at all."""
        change = getattr(self._repository, "complex_change", None)
        return change() if change is not None else nullcontext()

    def _link(self, complex_id, team_ids, views, organic) -> None:
        if organic is None:
            self._repository.set_complex_teams(complex_id, team_ids, views)
        else:
            self._refuse_scheduled(complex_id, set(organic) & set(team_ids))
            self._repository.set_complex_teams(complex_id, team_ids, views, organic)
        complex_roster.sync_complex(self._repository, complex_id)

    def _refuse_scheduled(self, complex_id: str, organic: set) -> None:
        """A team turned organic stops keeping a schedule; one still holding
        shifts ahead would have its soldiers on two."""
        if not organic:
            return
        already = {team["id"] for team in self._repository.complex_teams(complex_id)
                   if team.get("access") == "organic"}
        today = israel_today().isoformat()
        for team_id in sorted(organic - already):
            if self._repository.own_schedule_after(team_id, today):
                raise ConflictError(
                    "ל%s יש שיבוצים מהיום והלאה בסידור שלו. צריך לנקות אותם "
                    "לפני שהופכים אותו לצוות אורגני"
                    % self._repository.get_team(team_id)["name"])

    def update(self, complex_id: str, patch: Dict) -> dict:
        fields = {}
        if "name" in patch:
            fields["name"] = self._name(patch["name"])
        if "notes" in patch:
            notes = (patch["notes"] or "").strip()
            if len(notes) > 500:
                raise AgentError("ההערה ארוכה מדי")
            fields["notes"] = notes
        if "active" in patch:
            if not isinstance(patch["active"], bool):
                raise AgentError("מצב המכלול אינו תקין")
            fields["active"] = patch["active"]
        with self._one_change():
            self._repository.update_complex(complex_id, fields)
            if "name" in fields:
                complex_roster.rename_schedule(self._repository, complex_id, fields["name"])
            if patch.get("team_ids") is not None:
                # A list not sent: every team kept keeps that access.
                views, organic = patch.get("view_team_ids"), patch.get("organic_team_ids")
                self._link(complex_id, list(patch["team_ids"]),
                           None if views is None else list(views),
                           None if organic is None else list(organic))
        return self._admin_row(complex_id)

    def reset_password(self, complex_id: str, password: str) -> None:
        self._workspace.validate_password(password)
        self._repository.set_complex_password(complex_id, password)

    def delete(self, complex_id: str, confirm_name: str) -> None:
        """Removes the grouping and the מכלול's own schedule with it (D57);
        every workplace stays as it was."""
        row = self._repository.get_complex(complex_id)
        if (confirm_name or "").strip() != row["name"].strip():
            raise AgentError("כדי למחוק יש להקליד את שם המכלול בדיוק")
        self._repository.delete_complex(complex_id)

    def _admin_row(self, complex_id: str) -> dict:
        for row in self._repository.admin_complexes():
            if row["id"] == complex_id:
                return row
        raise NotFoundError("המכלול לא נמצא")

    @staticmethod
    def _name(name: str) -> str:
        clean = (name or "").strip()
        if not clean:
            raise AgentError("שם המכלול אינו יכול להיות ריק")
        if len(clean) > 80:
            raise AgentError("שם המכלול ארוך מדי")
        return clean

    # --- the commander ---------------------------------------------------------

    def list_public(self) -> List[dict]:
        return [
            {"id": row["id"], "name": row["name"]}
            for row in self._repository.list_complexes()
        ]

    def login(self, complex_id: str, password: str) -> dict:
        row = self._repository.authenticate_commander(complex_id, password)
        if not row.get("active", True):
            raise AgentError("המכלול הושבת על ידי צוות משמרות זהב")
        return {"id": row["id"], "name": row["name"]}

    def describe(self, complex_id: str) -> dict:
        row = self._repository.get_complex(complex_id)
        return {
            "id": row["id"], "name": row["name"],
            "teams": self._repository.complex_teams(complex_id),
        }

    def require_team(self, complex_id: str, team_id: str, for_duty: bool = False) -> dict:
        """The team, if this commander may edit it and it is on. A team
        outside the מכלול is a 404, never a distinct refusal; one it only
        views (D56) is told so, since the commander already sees it.

        `for_duty` asks instead whether a duty may be set there: also in an
        organic team, whose commander rules on it, and never on the
        מכלול's own schedule, whose soldiers have a team (D57)."""
        for team in self._repository.complex_teams(complex_id):
            if team["id"] == team_id:
                if not team["active"]:
                    raise AgentError("המשמרת הושבתה על ידי צוות משמרות זהב")
                if for_duty and team.get("pool"):
                    raise AgentError("תורנות נקבעת בצוות האורגני של החייל/ת")
                if team.get("access") == "organic":
                    if for_duty:
                        return team
                    raise ForbiddenError(
                        "%s הוא צוות אורגני: את החיילים, החופשים והמטלות שלו מנהל "
                        "המפקד שלו, והמשמרות שלהם בסידור המכלול" % team["name"])
                if team.get("access", "edit") != "edit":
                    raise ForbiddenError(
                        "למכלול יש הרשאת צפייה בלבד במשמרת %s" % team["name"])
                return team
        raise NotFoundError("המשמרת לא נמצאה")

    def board(self, complex_id: str, start: str, end: str) -> dict:
        """Every workplace's schedule, side by side (`complex_board.py`)."""
        return combined_board(
            self._repository, self._schedules, complex_id, start, end)

    def route(self, complex_id: str, content: str) -> dict:
        """Which of the commander's משמרות a chat sentence is about
        (`bl/complex_routing.py`): named ones, else a named soldier's,
        else all. Reads only."""
        teams = []
        for team in self._repository.complex_teams(complex_id):
            # A משמרת this מכלול only views has no agent of theirs (D56).
            if not team["active"] or team.get("access", "edit") != "edit":
                continue
            profile = self._repository.team_profile(team["id"]) or {}
            teams.append({
                "id": team["id"], "name": team["name"],
                "employees": [str(person.get("name") or "")
                              for person in profile.get("employees") or []
                              if isinstance(person, dict)],
            })
        return route_sentence(content, teams)

    # --- what the manager is told -------------------------------------------------

    def record(self, team_id: str, complex_id: str, action: str) -> None:
        try:
            name = self._repository.get_complex(complex_id)["name"]
        except NotFoundError:
            name = ""
        self._repository.record_commander_notice(team_id, name, action)

    def notices(self, team_id: str) -> dict:
        return {
            "complexes": self._repository.team_complexes(team_id),
            "notices": self._repository.commander_notices(team_id),
        }

    def soldiers(self, team_id: str, start: str, end: str) -> dict:
        """An organic commander's own soldiers on the מכלול's schedule."""
        return soldiers_board(self._repository, team_id, start, end)

    def other_teams(self, team_id: str, start: str, end: str) -> dict:
        """The other organic teams, for an organic commander (D60)."""
        return other_teams(self._repository, team_id, start, end)

    def organic_team(self, complex_id: str, team_id: str, start: str, end: str) -> dict:
        """One organic team from inside, for the מכלול commander to read
        (D60). Entering it stays refused (`require_team`)."""
        for team in self._repository.complex_teams(complex_id):
            if team["id"] == team_id and team.get("access") == "organic":
                return dict(team_inside(self._repository, team_id, start, end),
                            id=team_id, name=team["name"])
        raise NotFoundError("הצוות לא נמצא")

    def mark_seen(self, team_id: str) -> None:
        self._repository.mark_commander_notices_seen(team_id)


__all__ = ["ComplexService", "describe_action"]
