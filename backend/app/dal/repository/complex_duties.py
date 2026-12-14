"""A מכלול's duties: the types its commander defines and who stands them.

Like `complexes.py`, these reads cross the teams of one מכלול and only
those. Every write names the מכלול and checks inside the SQL itself that
the duty type and the soldier's team both belong to it, so a commander
holding another מכלול's ids gets a `NotFoundError`, never a row.

A team's own reads (`team_complex_duties`) are scoped by `team_id` like
every other workplace read; the scheduling projection of these rows lives
beside the team's own duties in `records.availability()`.
"""

from typing import Any, Dict, List, Optional

from app.common.errors import ConflictError, NotFoundError
from app.dal.database import connect
from app.dal.repository.base import RepositoryBase, new_id

_TYPE_COLUMNS = "id, complex_id, name, seats, days, weight, allowed_statuses, active, created_at"

# Columns a commander may set on a duty type. Built from these names, never
# the caller's keys, so a patch cannot name a column into the SQL.
_TYPE_EDITABLE = ("name", "seats", "days", "weight", "allowed_statuses", "active")

_DUTY_COLUMNS = """
    d.id, d.complex_id, d.duty_type_id, dt.name AS duty_type, dt.weight,
    d.team_id, t.name AS team_name, d.employee, d.duty_date, d.note,
    d.blocks, d.status, d.decided_reason, d.created_at
"""

_DUTY_FROM = """
    FROM complex_duties d
    JOIN complex_duty_types dt ON dt.id = d.duty_type_id
    JOIN teams t ON t.id = d.team_id
"""


class ComplexDutyRepository(RepositoryBase):
    # --- duty types ----------------------------------------------------------

    def complex_duty_types(self, complex_id: str) -> List[dict]:
        return self._all(
            "SELECT " + _TYPE_COLUMNS + " FROM complex_duty_types "
            "WHERE complex_id=%s ORDER BY active DESC, name",
            (complex_id,),
        )

    def create_complex_duty_type(
        self, complex_id: str, name: str, seats: int = 1,
        days: Optional[List[str]] = None, weight: int = 1,
        allowed_statuses: Optional[List[str]] = None,
    ) -> dict:
        type_id = new_id()
        with connect(self._store) as connection:
            created = connection.execute("""
                INSERT INTO complex_duty_types
                    (id, complex_id, name, seats, days, weight, allowed_statuses)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (complex_id, name) DO NOTHING RETURNING id
            """, (type_id, complex_id, name, seats, list(days or []), weight,
                  list(allowed_statuses or []))).fetchone()
            connection.commit()
        if created is None:
            raise ConflictError("כבר קיימת תורנות בשם הזה")
        return self.complex_duty_type(complex_id, type_id)

    def complex_duty_type(self, complex_id: str, type_id: str) -> dict:
        rows = self._all(
            "SELECT " + _TYPE_COLUMNS + " FROM complex_duty_types "
            "WHERE id=%s AND complex_id=%s",
            (type_id, complex_id),
        )
        if not rows:
            raise NotFoundError("סוג התורנות לא נמצא")
        return rows[0]

    def update_complex_duty_type(
        self, complex_id: str, type_id: str, fields: Dict[str, Any],
    ) -> dict:
        self.complex_duty_type(complex_id, type_id)
        columns = [name for name in _TYPE_EDITABLE if name in fields]
        if columns:
            assignments = ", ".join("%s=%%s" % name for name in columns)
            params = [fields[name] for name in columns] + [type_id, complex_id]
            with connect(self._store) as connection:
                try:
                    connection.execute(
                        "UPDATE complex_duty_types SET " + assignments
                        + " WHERE id=%s AND complex_id=%s",
                        tuple(params),
                    )
                    connection.commit()
                except Exception as error:  # a renamed type hit another's name
                    connection.rollback()
                    if getattr(error, "sqlstate", "") == "23505":
                        raise ConflictError("כבר קיימת תורנות בשם הזה")
                    raise
        return self.complex_duty_type(complex_id, type_id)

    def delete_complex_duty_type(self, complex_id: str, type_id: str) -> None:
        """Removes the type and every assignment of it, past ones included.
        Retiring a type that has history is `active=False`, not this."""
        self.complex_duty_type(complex_id, type_id)
        self._execute(
            "DELETE FROM complex_duty_types WHERE id=%s AND complex_id=%s",
            (type_id, complex_id),
        )

    # --- who stands which duty -----------------------------------------------

    def complex_duties(
        self, complex_id: str, starts_on: str, ends_on: str,
    ) -> List[dict]:
        return self._all(
            "SELECT " + _DUTY_COLUMNS + _DUTY_FROM
            + " WHERE d.complex_id=%s AND d.duty_date BETWEEN %s AND %s"
            " ORDER BY d.duty_date, dt.name, t.name, d.employee",
            (complex_id, starts_on, ends_on),
        )

    def set_complex_duty(
        self, complex_id: str, type_id: str, team_id: str, employee: str,
        duty_date: str, note: str = "", blocks: bool = True,
        status: str = "approved",
    ) -> dict:
        """Seat one soldier on one duty for one day. `blocks=False` records
        one that counts without blocking the day; `status='pending'` one
        waiting for the organic team's commander (D57).

        The INSERT selects its own guards: no row is written unless the
        type belongs to this מכלול and it may edit the team right now (D56).
        A soldier stands one duty a day whichever מכלול set it: the unique
        key is the team's, not the מכלול's."""
        duty_id = new_id()
        with connect(self._store) as connection:
            guard = connection.execute("""
                SELECT 1 FROM complex_duty_types dt, complex_teams ct
                WHERE dt.id=%s AND dt.complex_id=%s
                  AND ct.team_id=%s AND ct.complex_id=%s AND ct.access IN ('edit', 'organic')
            """, (type_id, complex_id, team_id, complex_id)).fetchone()
            if guard is None:
                raise NotFoundError("סוג התורנות או המשמרת לא נמצאו במכלול")
            # A refusal is kept to be read, not to hold the day: asking
            # again replaces it.
            connection.execute("""
                DELETE FROM complex_duties
                WHERE team_id=%s AND employee=%s AND duty_date=%s
                  AND status = 'rejected'
            """, (team_id, employee, duty_date))
            created = connection.execute("""
                INSERT INTO complex_duties
                    (id, complex_id, duty_type_id, team_id, employee,
                     duty_date, note, blocks, status)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (team_id, employee, duty_date) DO NOTHING
                RETURNING id
            """, (duty_id, complex_id, type_id, team_id, employee,
                  duty_date, note or "", bool(blocks), status)).fetchone()
            connection.commit()
        if created is None:
            raise ConflictError("%s כבר בתורנות בתאריך הזה" % employee)
        return self.complex_duty(complex_id, duty_id)

    def complex_duty(self, complex_id: str, duty_id: str) -> dict:
        rows = self._all(
            "SELECT " + _DUTY_COLUMNS + _DUTY_FROM
            + " WHERE d.id=%s AND d.complex_id=%s",
            (duty_id, complex_id),
        )
        if not rows:
            raise NotFoundError("התורנות לא נמצאה")
        return rows[0]

    def delete_complex_duty(self, complex_id: str, duty_id: str) -> dict:
        """Removes one assignment and returns it, for the change log."""
        row = self.complex_duty(complex_id, duty_id)
        self._execute(
            "DELETE FROM complex_duties WHERE id=%s AND complex_id=%s",
            (duty_id, complex_id),
        )
        return row

    def soldier_shifts(
        self, team_id: str, employee: str, starts_on: str, ends_on: str,
    ) -> List[dict]:
        """One soldier's stored shifts over a few dates, with each period's
        status -- what a duty on those dates would collide with. A soldier
        of an organic team stands them on the מכלול's schedule (D57), so
        each row names the team and the name it is stored under."""
        return self._all("""
            SELECT a.id, a.team_id, a.employee, a.schedule_id, s.status,
                   sl.shift_name, sl.slot_date, sl.start_time, sl.end_time
            FROM assignments a
            JOIN shift_slots sl ON sl.id = a.slot_id
            JOIN schedules s ON s.id = a.schedule_id
            WHERE (a.team_id, a.employee) IN (
                SELECT %s, %s UNION ALL
                SELECT pool_team_id, name FROM complex_people
                WHERE team_id=%s AND employee=%s)
              AND sl.slot_date BETWEEN %s AND %s
            ORDER BY sl.slot_date, sl.start_time
        """, (team_id, employee, team_id, employee, starts_on, ends_on))

    def team_shift_rows(self, team_id: str, starts_on: str, ends_on: str) -> List[dict]:
        """Who stood which shift on which date, over a span: what the duty
        fill and the balance count a soldier's shifts from. Drafts and
        published weeks alike -- the load is the same either way. An
        organic team's soldiers stand theirs on the מכלול's schedule."""
        return self._all("""
            SELECT a.employee, sl.shift_name, sl.slot_date, sl.start_time,
                   sl.end_time, s.status
            FROM assignments a
            JOIN shift_slots sl ON sl.id = a.slot_id
            JOIN schedules s ON s.id = a.schedule_id
            WHERE a.team_id=%s AND sl.slot_date BETWEEN %s AND %s
            UNION ALL
            SELECT m.employee, sl.shift_name, sl.slot_date, sl.start_time,
                   sl.end_time, s.status
            FROM complex_people m
            JOIN assignments a
              ON a.team_id = m.pool_team_id AND a.employee = m.name
            JOIN shift_slots sl ON sl.id = a.slot_id
            JOIN schedules s ON s.id = a.schedule_id
            WHERE m.team_id=%s AND sl.slot_date BETWEEN %s AND %s
        """, (team_id, starts_on, ends_on, team_id, starts_on, ends_on))

    def teams_complex_duties(
        self, team_ids: List[str], starts_on: str, ends_on: str,
    ) -> List[dict]:
        """These teams' soldiers on duty from *any* מכלול: a team shared by
        several (D56) carries every one of them, and the fill counts them
        all as the soldier's load."""
        if not team_ids:
            return []
        return self._all(
            "SELECT " + _DUTY_COLUMNS + _DUTY_FROM
            + " WHERE d.team_id = ANY(%s) AND d.duty_date BETWEEN %s AND %s"
            " AND d.status <> 'rejected'"
            " ORDER BY d.duty_date, d.employee",
            (list(team_ids), starts_on, ends_on),
        )

    def team_complex_duties(
        self, team_id: str, starts_on: str, ends_on: str,
        employee: Optional[str] = None, waiting: bool = False,
    ) -> List[dict]:
        """One team's soldiers on מכלול duty, for its own manager to read.

        A מכלול's own schedule reads the duties of the soldiers its organic
        teams lend it, under the names it knows them by. `waiting` adds the
        ones their commander has not ruled on; they are nobody's load yet.
        """
        query = (
            "SELECT " + _DUTY_COLUMNS.replace(
                "d.employee,", "COALESCE(m.name, d.employee) AS employee,")
            + _DUTY_FROM + """
            LEFT JOIN complex_people m ON m.pool_team_id=%s
                AND m.team_id = d.team_id AND m.employee = d.employee
            WHERE (d.team_id=%s OR d.team_id = ANY(ARRAY(
                      SELECT team_id FROM complex_people WHERE pool_team_id=%s)))
              AND d.duty_date BETWEEN %s AND %s
            """
            + (" AND d.status <> 'rejected'" if waiting
               else " AND d.status = 'approved'")
        )
        params: List[object] = [team_id, team_id, team_id, starts_on, ends_on]
        if employee:
            query += " AND COALESCE(m.name, d.employee)=%s"
            params.append(employee)
        return self._all(query + " ORDER BY d.duty_date, 8", tuple(params))

    # --- the organic commander's ruling (D57) -----------------------------------

    def waiting_complex_duties(self, team_id: str) -> List[dict]:
        """Duties asked of this team's soldiers, not yet ruled on."""
        return self._all(
            "SELECT " + _DUTY_COLUMNS + ", c.name AS complex_name" + _DUTY_FROM
            + " JOIN complexes c ON c.id = d.complex_id"
            " WHERE d.team_id=%s AND d.status = 'pending'"
            " ORDER BY d.duty_date, d.employee",
            (team_id,),
        )

    def decide_complex_duty(
        self, team_id: str, duty_id: str, status: str, reason: str = "",
    ) -> dict:
        """Rule once. The check is in the UPDATE, so two commanders' clicks
        cannot both land."""
        rows = self._all("""
            UPDATE complex_duties SET status=%s, decided_reason=%s
            WHERE id=%s AND team_id=%s AND status = 'pending'
            RETURNING complex_id
        """, (status, reason or "", duty_id, team_id))
        if not rows:
            raise ConflictError("הבקשה כבר טופלה או בוטלה")
        return self.complex_duty(rows[0]["complex_id"], duty_id)
