"""A מכלול: its teams, its duties, its notices and its own schedule.

Applied after the workspace tables, which every table here references.
"""

COMPLEX_DDL = """
-- A מכלול (D43): several workplaces joined under one commander. Each linked
-- team stays a team in every respect; this row only names the group and
-- holds the commander's password, hashed like a team's.
CREATE TABLE IF NOT EXISTS complexes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;

-- Which teams a מכלול holds (D56). A team may be in several, and each link
-- says what that מכלול may do there: `edit` (every power its commander
-- has, D43) or `view` (on the combined board, nothing more). Deleting a
-- מכלול or a team removes the link only.
CREATE TABLE IF NOT EXISTS complex_teams (
    complex_id TEXT NOT NULL REFERENCES complexes(id) ON DELETE CASCADE,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    access TEXT NOT NULL DEFAULT 'edit' CHECK (access IN ('edit', 'view')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (complex_id, team_id)
);

COMMIT;

CREATE INDEX IF NOT EXISTS complex_teams_team_idx ON complex_teams (team_id);

COMMIT;

-- Once: the single `teams.complex_id` link of D43 becomes an editing link,
-- and the column goes, so nothing can read a second answer to "whose".
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = 'teams' AND column_name = 'complex_id'
    ) THEN
        INSERT INTO complex_teams (complex_id, team_id, access)
        SELECT complex_id, id, 'edit' FROM teams WHERE complex_id IS NOT NULL
        ON CONFLICT DO NOTHING;
        ALTER TABLE teams DROP COLUMN complex_id;
    END IF;
END $$;

COMMIT;

-- What the commander changed inside a workplace, for that workplace's
-- manager to read (D43). Repeats of one action within a few minutes fold
-- into one row with a count, so a chat turn by turn is one notice.
CREATE TABLE IF NOT EXISTS commander_notices (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    complex_name TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    seen_at TIMESTAMPTZ
);

COMMIT;

CREATE INDEX IF NOT EXISTS commander_notices_unseen
    ON commander_notices (team_id, created_at DESC) WHERE seen_at IS NULL;

COMMIT;

-- A מכלול's duties (תורנויות: מטבח, שמירה…), set by its commander for
-- soldiers of every linked משמרת. `weight` is how many shifts one duty day
-- counts as in the load fairness and statistics read. `days` empty means
-- every day.
CREATE TABLE IF NOT EXISTS complex_duty_types (
    id TEXT PRIMARY KEY,
    complex_id TEXT NOT NULL REFERENCES complexes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    seats INTEGER NOT NULL DEFAULT 1 CHECK (seats >= 1),
    days TEXT[] NOT NULL DEFAULT '{}',
    weight INTEGER NOT NULL DEFAULT 1 CHECK (weight >= 0),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (complex_id, name)
);

COMMIT;

-- One soldier on one duty for one whole day. The soldier is named as their
-- own משמרת's roster names them. Owned by the מכלול, not the team: the
-- team's manager sees the row (it blocks the day in their schedule) but its
-- constraint routes never delete it.
CREATE TABLE IF NOT EXISTS complex_duties (
    id TEXT PRIMARY KEY,
    complex_id TEXT NOT NULL REFERENCES complexes(id) ON DELETE CASCADE,
    duty_type_id TEXT NOT NULL REFERENCES complex_duty_types(id) ON DELETE CASCADE,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    employee TEXT NOT NULL,
    duty_date DATE NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (team_id, employee, duty_date)
);

COMMIT;

CREATE INDEX IF NOT EXISTS complex_duties_team_date_idx
    ON complex_duties (team_id, duty_date);

COMMIT;

CREATE INDEX IF NOT EXISTS complex_duties_complex_date_idx
    ON complex_duties (complex_id, duty_date);

COMMIT;

-- A duty recorded after the fact, or stood outside this system, counts in
-- fairness and statistics like any other but blocks nothing: it is not
-- projected into the team's availability (`records.availability()`).
ALTER TABLE complex_duties
    ADD COLUMN IF NOT EXISTS blocks BOOLEAN NOT NULL DEFAULT TRUE;

COMMIT;

-- A third kind of link (D57): `organic`. The team holds its people, their
-- leave and their duties under its own commander; its soldiers stand the
-- shifts of the מכלול's own schedule.
ALTER TABLE complex_teams DROP CONSTRAINT IF EXISTS complex_teams_access_check;
ALTER TABLE complex_teams ADD CONSTRAINT complex_teams_access_check
    CHECK (access IN ('edit', 'view', 'organic'));

COMMIT;

-- One מכלול schedules an organic team's soldiers: two would each place the
-- same person with neither seeing the other.
CREATE UNIQUE INDEX IF NOT EXISTS complex_teams_one_organic
    ON complex_teams (team_id) WHERE access = 'organic';

COMMIT;

-- The מכלול's own schedule is a team too, so the board, the solver, the
-- audit and the agent serve it unchanged. `pool_of` names its מכלול and
-- goes with it; every picker of teams leaves such a row out.
ALTER TABLE teams ADD COLUMN IF NOT EXISTS pool_of TEXT
    REFERENCES complexes(id) ON DELETE CASCADE;

COMMIT;

CREATE UNIQUE INDEX IF NOT EXISTS teams_one_pool
    ON teams (pool_of) WHERE pool_of IS NOT NULL;

COMMIT;

-- Who each name on a מכלול's schedule is: the soldier's own team and the
-- name that team knows them by. The two names differ only when two organic
-- teams each have a דנה.
CREATE TABLE IF NOT EXISTS complex_people (
    pool_team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    employee TEXT NOT NULL,
    PRIMARY KEY (pool_team_id, name),
    UNIQUE (pool_team_id, team_id, employee)
);

COMMIT;

CREATE INDEX IF NOT EXISTS complex_people_team_idx
    ON complex_people (team_id, employee);

COMMIT;

-- A duty given to an organic team's soldier waits for that team's
-- commander. Until approved it blocks nothing and counts as nobody's load;
-- it does hold its seat, so the same seat is not offered twice.
ALTER TABLE complex_duties
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'approved'
        CHECK (status IN ('pending', 'approved', 'rejected')),
    ADD COLUMN IF NOT EXISTS decided_reason TEXT NOT NULL DEFAULT '';

COMMIT;

-- Who may stand a duty (D61): the מעמד values it is open to. Empty is
-- everyone, which is what every duty from before reads as.
ALTER TABLE complex_duty_types
    ADD COLUMN IF NOT EXISTS allowed_statuses TEXT[] NOT NULL DEFAULT '{}';

COMMIT;
"""
