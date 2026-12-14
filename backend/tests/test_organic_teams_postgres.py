"""An organic team in a מכלול (D57), over a real PostgreSQL.

Skipped without `CHAT_TEST_DSN`. Two organic teams lend their soldiers to the
מכלול's own schedule: the roster follows their saves, their leave holds
there, a shift kept for one team refuses the other, a duty waits for the
soldier's commander, and the soldier reads their מכלול shifts.
"""

import datetime

import pytest

from app.bl.admin_service import AdminService
from app.bl.complex_duties import ComplexDutyService
from app.bl.complex_service import ComplexService
from app.bl.employee_service import EmployeeService
from app.bl.profile_service import ProfileService
from app.bl.schedule_service import ScheduleService
from app.bl.shared import role_qualified
from app.bl.workspace_service import WorkspaceService
from app.common.errors import AgentError, ConflictError, ForbiddenError, NotFoundError

from tests.test_admin_postgres import pytestmark, repo  # noqa: F401  (fixture)

TODAY = datetime.date.today()
DAY = (TODAY + datetime.timedelta(days=7)).isoformat()
END = (TODAY + datetime.timedelta(days=13)).isoformat()


def person(name, **fields):
    return dict({"name": name, "role": "לוחם", "exit_pattern": "personal"}, **fields)


class Unit:
    """Two organic teams, שריון and חובשים, in one מכלול."""

    def __init__(self, repo):  # noqa: F811
        self.repo = repo
        self.workspace = WorkspaceService(repo)
        self.schedules = ScheduleService(repo, None)
        self.complexes = ComplexService(repo, self.workspace, self.schedules)
        self.profiles = ProfileService(repo)
        self.employees = EmployeeService(repo, self.schedules)
        self.duties = ComplexDutyService(
            repo, self.complexes, notify=lambda team, complex_id, words:
            self.complexes.record(team, complex_id, words), schedules=self.schedules)
        self.armor = self._team("שריון", "דנה", "יוסי")
        self.medics = self._team("חובשים", "דנה", "רון")
        self.complex_id = self.complexes.create(
            "צפון", "pw-commander", [self.armor, self.medics],
            organic_team_ids=[self.armor, self.medics])["id"]
        self.pool = repo.complex_pool(self.complex_id)

    def _team(self, name, *people):
        team = self.repo.create_team(name, "pw-team-1")
        self.repo.create_team_profile(team["id"], {
            "workplace": {"name": name}, "shifts": [], "rules": [],
            "employees": [person(item) for item in people]})
        return team["id"]

    def names(self):
        return [row["name"] for row in self.repo.team_profile(self.pool)["employees"]
                if not row.get("inactive_from")]

    def shifts(self, **fields):
        profile = self.profiles.update(self.pool, shifts=[
            dict({"name": "חפק", "start_time": "07:00", "end_time": "19:00",
                  "headcount": 1}, **fields)])
        return profile


@pytest.fixture
def unit(repo):  # noqa: F811
    return Unit(repo)


def test_the_schedule_opens_with_every_organic_soldier(unit):
    assert sorted(unit.names()) == ["דנה", "דנה (שריון)", "יוסי", "רון"] \
        or sorted(unit.names()) == ["דנה", "דנה (חובשים)", "יוסי", "רון"]
    # Hidden from every team picker; the commander enters it like a משמרת.
    assert unit.pool not in [row["id"] for row in unit.workspace.list_teams()]
    assert unit.pool not in [row["id"] for row in unit.repo.admin_teams()]
    assert unit.complexes.require_team(unit.complex_id, unit.pool)["pool"] is True
    with pytest.raises(ForbiddenError):
        unit.complexes.require_team(unit.complex_id, unit.armor)
    assert unit.workspace.describe(unit.armor, "boss")["organic_of"]["name"] == "צפון"
    assert len(unit.workspace.describe(unit.pool, "boss")["organic_teams"]) == 2


def test_the_roster_follows_its_teams_and_is_not_edited_there(unit):
    people = unit.repo.team_profile(unit.armor)["employees"]
    unit.profiles.update(unit.armor, employees=people + [person("גיל")])
    assert "גיל" in unit.names()
    unit.profiles.update(
        unit.armor, employees=[person("גילי") if p["name"] == "גיל" else p
                               for p in unit.repo.team_profile(unit.armor)["employees"]],
        renamed_employees={"גיל": "גילי"})
    assert "גילי" in unit.names() and "גיל" not in unit.names()

    unit.shifts()
    rows = unit.repo.team_profile(unit.pool)["employees"]
    unit.profiles.update(unit.pool, employees=[
        dict(row, eligible_shifts=["חפק"] if row["name"] == "יוסי" else []) for row in rows])
    unit.profiles.update(unit.armor, employees=unit.repo.team_profile(unit.armor)["employees"]
                         + [person("טל")])
    saved = {row["name"]: row for row in unit.repo.team_profile(unit.pool)["employees"]}
    assert saved["יוסי"]["eligible_shifts"] == ["חפק"] and "טל" in saved
    with pytest.raises(AgentError):
        unit.profiles.update(unit.pool, employees=rows + [person("זר")])
    with pytest.raises(AgentError):
        unit.profiles.update(unit.pool, employees=[dict(row, role="נהג") for row in rows])


def test_leave_recorded_in_the_team_holds_on_the_schedule(unit):
    unit.schedules.set_constraint(unit.armor, "יוסי", DAY, reason="חופש")
    [row] = unit.repo.availability(unit.pool, DAY, DAY)
    assert (row["employee"], row["source"], row["available"]) == ("יוסי", "organic", False)
    with pytest.raises(AgentError):
        unit.schedules.delete_constraint(row["id"], unit.pool)
    assert unit.repo.availability(unit.medics, DAY, DAY) == []


def test_a_shift_kept_for_one_team_refuses_the_other(unit):
    profile = unit.shifts(allowed_teams=[unit.armor])
    people = {row["name"]: row for row in profile["employees"]}
    [shift] = profile["shifts"]
    assert role_qualified(people["יוסי"], shift) and not role_qualified(people["רון"], shift)


def test_an_organic_team_builds_no_schedule_of_its_own(unit):
    with pytest.raises(AgentError):
        unit.schedules.create_blank(unit.armor, DAY, END)


def test_a_duty_waits_for_the_soldiers_commander(unit):
    kitchen = unit.duties.create_type(unit.complex_id, {"name": "מטבח"})
    duty = unit.duties.assign(unit.complex_id, kitchen["id"], unit.armor, "יוסי", DAY)["duty"]
    assert duty["status"] == "pending" and unit.repo.availability(unit.pool, DAY, DAY) == []
    with pytest.raises(ConflictError):  # its seat is held meanwhile
        unit.duties.assign(unit.complex_id, kitchen["id"], unit.medics, "רון", DAY)
    with pytest.raises(AgentError):
        unit.duties.reject_request(unit.armor, duty["id"], " ")
    with pytest.raises(ConflictError):  # another team's commander
        unit.duties.approve_request(unit.medics, duty["id"])

    unit.duties.reject_request(unit.armor, duty["id"], "בקורס")
    board = unit.duties.duties(unit.complex_id, DAY, DAY)["duties"]
    assert (board[0]["status"], board[0]["decided_reason"]) == ("rejected", "בקורס")

    again = unit.duties.assign(unit.complex_id, kitchen["id"], unit.armor, "יוסי", DAY)["duty"]
    [waiting] = unit.duties.waiting(unit.armor)
    assert waiting["id"] == again["id"] and waiting["complex_name"] == "צפון"
    unit.duties.approve_request(unit.armor, again["id"])
    [row] = unit.repo.availability(unit.pool, DAY, DAY)
    assert (row["employee"], row["source"], row["constraint_type"]) == ("יוסי", "complex", "duty")
    with pytest.raises(ConflictError):
        unit.duties.approve_request(unit.armor, again["id"])


def test_a_soldier_asks_for_a_task_and_its_approval_blocks_the_hours(unit):
    with pytest.raises(Exception):
        unit.employees.submit(unit.armor, "יוסי", DAY, kind="duty", reason="קורס")
    request = unit.employees.submit(
        unit.armor, "יוסי", DAY, kind="duty", reason="קורס", start_time="08:00", end_time="12:00")
    assert request["kind"] == "duty" and unit.repo.availability(unit.pool, DAY, DAY) == []
    unit.employees.approve(unit.armor, request["id"])
    [row] = unit.repo.availability(unit.pool, DAY, DAY)
    assert (row["constraint_type"], row["start_time"], row["end_time"]) == ("duty", "08:00", "12:00")


def test_a_team_with_shifts_ahead_cannot_turn_organic(unit):
    team = unit.repo.create_team("הנדסה", "pw-team-1")["id"]
    unit.repo.create_team_profile(team, {
        "workplace": {"name": "הנדסה"}, "employees": [person("נועם")], "rules": [],
        "shifts": [{"name": "יום", "start_time": "07:00", "end_time": "19:00", "headcount": 1}]})
    schedule = unit.schedules.create_blank(team, DAY, END)
    unit.schedules.assign(team, "יום", DAY, "נועם", reason="", schedule_id=schedule["id"])
    with pytest.raises(ConflictError):
        unit.complexes.update(unit.complex_id, {
            "team_ids": [unit.armor, unit.medics, team],
            "organic_team_ids": [unit.armor, unit.medics, team]})
    other = unit.complexes.create("דרום", "pw-commander", [])["id"]
    with pytest.raises(ConflictError):  # one מכלול schedules a soldier
        unit.complexes.update(other, {"team_ids": [unit.armor], "organic_team_ids": [unit.armor]})


def test_the_soldier_and_their_commander_read_the_shift(unit):
    unit.shifts()
    schedule = unit.schedules.create_blank(unit.pool, DAY, END)
    unit.schedules.assign(unit.pool, "חפק", DAY, "יוסי", reason="", schedule_id=schedule["id"])
    board = unit.complexes.soldiers(unit.armor, DAY, END)
    mine = {row["name"]: row for row in board["soldiers"]}
    assert set(mine) == {"דנה", "יוסי"}
    assert [(row["shift"], row["draft"]) for row in mine["יוסי"]["shifts"]] == [("חפק", True)]
    assert unit.employees.me(unit.armor, "יוסי")["schedule"] is None

    unit.schedules.publish(schedule["id"], unit.pool)
    view = unit.employees.me(unit.armor, "יוסי")
    assert view["organic_of"] == "צפון" and len(view["summary"]["shifts"]) == 1
    assert unit.schedules.member_team(unit.armor) == unit.pool

    # Leave approved after publishing leaves the week as it is, flagged.
    unit.schedules.set_constraint(unit.armor, "יוסי", DAY, reason="חופש")
    kept = unit.repo.get_schedule(schedule["id"], unit.pool)
    assert [row["employee"] for row in kept["assignments"]] == ["יוסי"]


def test_the_complex_commander_reads_a_team_from_inside(unit):
    unit.schedules.set_constraint(unit.armor, "יוסי", DAY, reason="חתונה")
    unit.employees.submit(unit.armor, "דנה", DAY, reason="תור לרופא")
    inside = unit.complexes.organic_team(unit.complex_id, unit.armor, DAY, END)
    people = {row["name"]: row for row in inside["soldiers"]}
    assert inside["name"] == "שריון" and set(people) == {"דנה", "יוסי"}
    assert people["יוסי"]["exit_pattern"] == "personal"
    assert people["יוסי"]["constraints"][0]["reason"] == "חתונה"
    assert [row["reason"] for row in inside["requests"]] == ["תור לרופא"]
    # Only an organic team of this מכלול: not its schedule, not another's.
    other = unit.complexes.create("דרום", "pw-commander", [])["id"]
    for complex_id, team_id in ((unit.complex_id, unit.pool), (other, unit.armor)):
        with pytest.raises(NotFoundError):
            unit.complexes.organic_team(complex_id, team_id, DAY, END)


def test_a_soldier_sees_every_team_but_no_reason_and_no_draft(unit):
    unit.shifts()
    schedule = unit.schedules.create_blank(unit.pool, DAY, END)
    unit.schedules.assign(unit.pool, "חפק", DAY, "רון", reason="", schedule_id=schedule["id"])
    unit.schedules.set_constraint(unit.armor, "יוסי", DAY, reason="חתונה")
    unit.schedules.set_constraint(unit.armor, "דנה", DAY, reason="מעדיפה שלא", is_hard=False)

    def seen():
        view = unit.employees.teams(unit.armor, "דנה", DAY, END)
        return view, {(team["name"], row["name"]): row
                      for team in view["teams"] for row in team["soldiers"]}

    view, people = seen()
    assert view["complex"] == "צפון" and len(people) == 4
    assert [key for key, row in people.items() if row["me"]] == [("שריון", "דנה")]
    assert people["חובשים", "רון"]["shifts"] == []
    assert [row["reason"] for row in people["שריון", "יוסי"]["constraints"]] == [""]
    assert people["שריון", "דנה"]["constraints"] == []
    assert "חתונה" not in str(view) and "requests" not in str(view)

    unit.schedules.publish(schedule["id"], unit.pool)
    assert [row["shift"] for row in seen()[1]["חובשים", "רון"]["shifts"]] == ["חפק"]


def test_an_organic_commander_reads_the_other_teams_without_reasons(unit):
    unit.schedules.set_constraint(unit.medics, "רון", DAY, reason="חתונה")
    view = unit.complexes.other_teams(unit.armor, DAY, END)
    assert [team["name"] for team in view["teams"]] == ["חובשים"]
    people = {row["name"]: row for row in view["teams"][0]["soldiers"]}
    assert len(people["רון"]["constraints"]) == 1 and "חתונה" not in str(view)
    assert not any(row["me"] for row in people.values())


def test_a_team_outside_a_complex_has_no_teams_to_show(unit):
    alone = unit._team("לבד", "נועה")
    with pytest.raises(NotFoundError):
        unit.complexes.other_teams(alone, DAY, END)
    with pytest.raises(NotFoundError):
        unit.employees.teams(alone, "נועה", DAY, END)


def test_leave_takes_the_soldier_off_a_draft(unit):
    unit.shifts()
    schedule = unit.schedules.create_blank(unit.pool, DAY, END)
    unit.schedules.assign(unit.pool, "חפק", DAY, "יוסי", reason="", schedule_id=schedule["id"])
    unit.schedules.set_constraint(unit.armor, "יוסי", DAY, reason="חופש")
    assert unit.repo.get_schedule(schedule["id"], unit.pool)["assignments"] == []


def test_leaving_the_complex_or_being_deleted_keeps_the_names(unit):
    unit.complexes.update(unit.complex_id, {
        "team_ids": [unit.medics], "organic_team_ids": [unit.medics]})
    assert "יוסי" not in unit.names() and unit.repo.team_pool(unit.armor) is None
    assert "יוסי" in [row["name"] for row in unit.repo.team_profile(unit.pool)["employees"]]
    AdminService(unit.repo, unit.workspace, "pw").delete(unit.medics, "חובשים")
    assert unit.names() == []
    unit.complexes.delete(unit.complex_id, "צפון")
    assert unit.repo.team_profile(unit.pool) is None
