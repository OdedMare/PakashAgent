"""What a מכלול commander changed inside a team, for that team's manager."""

from typing import List

from app.dal.database import connect
from app.dal.repository.base import RepositoryBase, new_id

# Repeats of the same action within this window fold into one notice.
_FOLD_MINUTES = 10


class CommanderNoticeRepository(RepositoryBase):
    def record_commander_notice(
        self, team_id: str, complex_name: str, action: str,
    ) -> None:
        with connect(self._store) as connection:
            folded = connection.execute("""
                UPDATE commander_notices SET count = count + 1, created_at = NOW()
                WHERE id = (
                    SELECT id FROM commander_notices
                    WHERE team_id=%s AND action=%s AND seen_at IS NULL
                      AND created_at > NOW() - make_interval(mins => %s)
                    ORDER BY created_at DESC LIMIT 1
                ) RETURNING id
            """, (team_id, action, _FOLD_MINUTES)).fetchone()
            if folded is None:
                connection.execute("""
                    INSERT INTO commander_notices
                        (id, team_id, complex_name, action)
                    VALUES (%s,%s,%s,%s)
                """, (new_id(), team_id, complex_name, action))
            connection.commit()

    def commander_notices(self, team_id: str, limit: int = 30) -> List[dict]:
        """Unseen notices, newest first."""
        return self._all("""
            SELECT id, complex_name, action, count, created_at
            FROM commander_notices WHERE team_id=%s AND seen_at IS NULL
            ORDER BY created_at DESC LIMIT %s
        """, (team_id, limit))

    def mark_commander_notices_seen(self, team_id: str) -> None:
        self._execute(
            "UPDATE commander_notices SET seen_at=NOW() "
            "WHERE team_id=%s AND seen_at IS NULL",
            (team_id,),
        )


__all__ = ["CommanderNoticeRepository"]
