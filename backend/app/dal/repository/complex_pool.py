"""A מכלול's own schedule, and whose soldiers stand it (D57).

The schedule is a team row marked `pool_of`, so every scheduling table and
query serves it unchanged. `complex_people` says who each name on it is: a
soldier of an organic team, and the name that team knows them by. What the
organic team records about them -- leave, duties -- is read through that
table (`records.availability()`, `complex_duties.py`) and never copied.
"""

import secrets
from contextlib import contextmanager
from typing import List, Optional

from psycopg.errors import SerializationFailure

from app.common.errors import ConflictError
from app.dal.database import atomic
from app.dal.repository.base import RepositoryBase, new_id
from app.dal.repository.teams import hash_password, new_member_token


class ComplexPoolRepository(RepositoryBase):
    # Which team ids are a מכלול's own schedule. Set when the row is created
    # and never changed, so the answer is kept for the process's life.
    _pools: dict = {}

    @contextmanager
    def complex_change(self):
        """The operator's links and the schedule built from them, as one."""
        try:
            with atomic(self._store):
                yield
        except SerializationFailure as exc:
            raise ConflictError("המערכת השתנתה במקביל. יש לרענן ולנסות שוב") from exc

    def complex_pool(self, complex_id: str) -> Optional[str]:
        """The team holding this מכלול's own schedule, if it has one."""
        rows = self._all("SELECT id FROM teams WHERE pool_of=%s", (complex_id,))
        return rows[0]["id"] if rows else None

    def create_complex_pool(self, complex_id: str, name: str) -> str:
        """Open the מכלול's schedule and link it for editing, so its
        commander enters it as they enter any משמרת. Nobody signs in to it
        directly: the password is random and told to no one."""
        team_id = new_id()
        with atomic(self._store) as connection:
            connection.execute("""
                INSERT INTO teams (id, name, password_hash, member_token, pool_of)
                VALUES (%s,%s,%s,%s,%s)
            """, (team_id, name, hash_password(secrets.token_urlsafe(32)),
                  new_member_token(), complex_id))
            connection.execute("""
                INSERT INTO complex_teams (complex_id, team_id, access)
                VALUES (%s,%s,'edit')
            """, (complex_id, team_id))
        return team_id

    def is_complex_pool(self, team_id: str) -> bool:
        known = self._pools.get(team_id)
        if known is None:
            rows = self._all(
                "SELECT pool_of IS NOT NULL AS pool FROM teams WHERE id=%s",
                (team_id,),
            )
            if not rows:
                return False
            known = self._pools[team_id] = bool(rows[0]["pool"])
        return known

    def team_pool(self, team_id: str) -> Optional[dict]:
        """The schedule an organic team's soldiers stand, or None for a team
        that keeps its own."""
        rows = self._all("""
            SELECT p.id AS team_id, c.id AS complex_id, c.name AS complex_name
            FROM complex_teams ct
            JOIN complexes c ON c.id = ct.complex_id
            JOIN teams p ON p.pool_of = c.id
            WHERE ct.team_id=%s AND ct.access='organic'
        """, (team_id,))
        return rows[0] if rows else None

    def complex_organic_teams(self, complex_id: str) -> List[dict]:
        return self._all("""
            SELECT t.id, t.name FROM complex_teams ct
            JOIN teams t ON t.id = ct.team_id
            WHERE ct.complex_id=%s AND ct.access='organic' ORDER BY t.name
        """, (complex_id,))

    def complex_people(self, pool_team_id: str) -> List[dict]:
        return self._all("""
            SELECT name, team_id, employee FROM complex_people
            WHERE pool_team_id=%s ORDER BY name
        """, (pool_team_id,))

    def save_complex_people(self, pool_team_id: str, people: List[dict]) -> None:
        """Replace who each name is, as one change."""
        with atomic(self._store) as connection:
            connection.execute(
                "DELETE FROM complex_people WHERE pool_team_id=%s", (pool_team_id,))
            for row in people:
                connection.execute("""
                    INSERT INTO complex_people (pool_team_id, name, team_id, employee)
                    VALUES (%s,%s,%s,%s)
                """, (pool_team_id, row["name"], row["team_id"], row["employee"]))

    def pool_name(self, pool_team_id: str, team_id: str, employee: str) -> str:
        """What the מכלול's schedule calls this soldier, or ''."""
        rows = self._all("""
            SELECT name FROM complex_people
            WHERE pool_team_id=%s AND team_id=%s AND employee=%s
        """, (pool_team_id, team_id, employee))
        return rows[0]["name"] if rows else ""

    def own_schedule_after(self, team_id: str, day: str) -> bool:
        """Whether the team itself still has somebody placed from `day` on."""
        return bool(self._all("""
            SELECT 1 FROM assignments a JOIN shift_slots sl ON sl.id = a.slot_id
            WHERE a.team_id=%s AND sl.slot_date >= %s LIMIT 1
        """, (team_id, day)))


__all__ = ["ComplexPoolRepository"]
