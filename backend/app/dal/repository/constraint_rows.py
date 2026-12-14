"""The one SELECT behind `availability()`: every kind of constraint row."""

# Every row that says when somebody can or cannot work, whoever wrote it.
_CONSTRAINT_ROWS = """
    SELECT id, team_id, employee, constraint_date, shift_name,
           available, start_time, end_time, is_hard, reason,
           source, created_at, 'availability' AS constraint_type
    FROM availability
    UNION ALL
    SELECT id, team_id, employee, duty_date AS constraint_date,
           '' AS shift_name, FALSE AS available,
           start_time, end_time, TRUE AS is_hard, reason,
           source, created_at, 'duty' AS constraint_type
    FROM duties
    UNION ALL
    -- A מכלול duty holds the soldier for the whole day: no hours, which
    -- `audit/constraints.py` reads as the day from midnight to midnight.
    -- One still waiting for the organic team's commander holds nobody.
    SELECT cd.id, cd.team_id, cd.employee,
           cd.duty_date AS constraint_date, '' AS shift_name,
           FALSE AS available, '' AS start_time, '' AS end_time,
           TRUE AS is_hard, dt.name AS reason,
           'complex' AS source, cd.created_at,
           'duty' AS constraint_type
    FROM complex_duties cd
    JOIN complex_duty_types dt ON dt.id = cd.duty_type_id
    WHERE cd.blocks AND cd.status = 'approved'
"""

# A team's own rows, and -- for a מכלול's own schedule -- the rows its
# soldiers' organic teams recorded. The ARRAY subselect is read once and is
# empty for an ordinary team, so that half costs it an index probe.
# Takes the team three times.
SCHEDULING_CONSTRAINTS = """
    SELECT * FROM (
        SELECT * FROM (""" + _CONSTRAINT_ROWS + """) AS own WHERE team_id=%s
        UNION ALL
        SELECT home.id, m.pool_team_id AS team_id, m.name AS employee,
               home.constraint_date, home.shift_name, home.available,
               home.start_time, home.end_time, home.is_hard, home.reason,
               CASE WHEN home.source = 'complex' THEN 'complex'
                    ELSE 'organic' END AS source,
               home.created_at, home.constraint_type
        FROM (""" + _CONSTRAINT_ROWS + """) AS home
        JOIN complex_people m
          ON m.team_id = home.team_id AND m.employee = home.employee
        WHERE home.team_id = ANY(ARRAY(
                  SELECT team_id FROM complex_people WHERE pool_team_id=%s))
          AND m.pool_team_id=%s
    ) AS scheduling_constraints
    WHERE TRUE
"""

__all__ = ["SCHEDULING_CONSTRAINTS"]
