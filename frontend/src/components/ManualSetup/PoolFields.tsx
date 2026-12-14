"use client";

import { MultiSelect } from "@/components/MultiSelect";
import { specialShiftNames } from "@/components/Management/SoldierAdvanced";
import type { ComplexSummary } from "@/types";

/** What setup asks on a מכלול's own schedule and nowhere else (D57): which
 *  organic teams are qualified for a shift, and which shifts one of their
 *  soldiers may stand. Everything else about a soldier is their own team's. */

const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");
const strings = (value: unknown) =>
  (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []);

/** Stored as team ids, so renaming a team keeps its shifts. None picked
 *  means every team, and so does every one picked: a team that joins later
 *  is then in, instead of shut out by a list nobody remembers making. */
export function QualifiedTeams({
  teams, allowed, onChange,
}: {
  teams: ComplexSummary[];
  allowed: string[];
  onChange: (ids: string[]) => void;
}) {
  return (
    <MultiSelect
      className="manual-day-picks"
      label="צוותים מוסמכים"
      values={teams.map((team) => team.name)}
      selected={teams.filter((team) => allowed.includes(team.id)).map((team) => team.name)}
      onChange={(names) => {
        const picked = teams.filter((team) => names.includes(team.name)).map((team) => team.id);
        onChange(picked.length === teams.length ? [] : picked);
      }}
      placeholder="כל הצוותים"
    />
  );
}

export function PoolSoldier({
  person, teams, shifts, onChange,
}: {
  person: Record<string, unknown>;
  teams: ComplexSummary[];
  shifts: Record<string, unknown>[];
  onChange: (field: string, value: string[]) => void;
}) {
  const home = text(person.home_team);
  const team = teams.find((row) => row.id === home)?.name ?? "";
  // A shift kept to other teams is closed to this soldier whatever is ticked.
  const open = shifts.filter((shift) => {
    const allowed = strings(shift.allowed_teams);
    return text(shift.name) && (!allowed.length || allowed.includes(home));
  });
  const names = open.map((shift) => text(shift.name));
  const special = specialShiftNames(open);
  return (
    <article className="manual-row pool-soldier">
      <div>
        <strong>{text(person.name)}</strong>
        <span>{[team, text(person.role)].filter(Boolean).join(" · ")}</span>
      </div>
      {names.length ? (
        <MultiSelect label="משמרות מותרות" values={names}
          selected={strings(person.eligible_shifts).filter((name) => names.includes(name))}
          onChange={(value) => onChange("eligible_shifts", value)} placeholder="כל משמרות הצוות" />
      ) : <small>אין עדיין משמרת שהצוות מוסמך אליה</small>}
      {special.length ? (
        <MultiSelect label="כוננות מיוחדת — מורשה ל" values={special}
          selected={strings(person.special_shifts).filter((name) => special.includes(name))}
          onChange={(value) => onChange("special_shifts", value)} placeholder="אין הרשאה" />
      ) : null}
    </article>
  );
}
