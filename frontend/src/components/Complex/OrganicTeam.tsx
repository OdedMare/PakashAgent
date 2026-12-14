"use client";

import { Inbox } from "lucide-react";
import { useEffect, useState } from "react";

import { rotationLabel } from "@/components/Board/person";
import { CrewStage } from "@/components/Crew";
import { displayDate } from "@/components/DateInput";
import { SoldiersGrid } from "@/components/Organic/SoldiersGrid";
import { requestAsks, requestKindLabel } from "@/lib/requests";
import { complexOrganicTeam } from "@/services/api";
import type { ComplexTeam, OrganicTeamView } from "@/types";

/** An organic team from inside, for the מכלול commander (D60): its soldiers
 *  day by day with how each goes home, and what they asked of their own
 *  commander. Read-only — people, leave and tasks stay that commander's. */
export function OrganicTeam({
  team, start, end, days, today, refresh,
}: {
  team: ComplexTeam;
  start: string;
  end: string;
  days: string[];
  today: string;
  /** The combined board as last read: when it is read again, so is this. */
  refresh: unknown;
}) {
  const [inside, setInside] = useState<OrganicTeamView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    complexOrganicTeam(team.id, start, end)
      .then((next) => {
        if (cancelled) return;
        setInside(next);
        setError(null);
      })
      .catch((reason) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "לא ניתן לטעון את הצוות");
      });
    return () => { cancelled = true; };
  }, [team.id, start, end, refresh]);

  if (error) return <p className="error" role="alert">{error}</p>;
  if (inside === null) return <CrewStage label="טוען את הצוות…" />;

  return (
    <div className="organic-flow">
      {inside.soldiers.length === 0 ? (
        <p className="cmd-empty">מפקד הצוות עוד לא הזין חיילים.</p>
      ) : (
        <SoldiersGrid
          board={inside}
          days={days}
          today={today}
          subtitle={(soldier) => [
            soldier.role,
            rotationLabel(soldier.exit_pattern, soldier.rotation_group, inside.day_cycles),
            soldier.notes,
          ].filter(Boolean).join(" · ")}
        />
      )}
      {inside.requests.length ? (
        <section className="cmd-organic" aria-labelledby="organic-requests-title">
          <h2 id="organic-requests-title"><Inbox size={16} aria-hidden="true" /> ממתין להחלטת מפקד הצוות</h2>
          <ul>
            {inside.requests.map((row) => (
              <li key={row.id}>
                <strong>{row.employee}</strong>
                <span>
                  {requestKindLabel(row)}{displayDate(row.constraint_date)}
                  {row.end_date && row.end_date !== row.constraint_date ? ` עד ${displayDate(row.end_date)}` : ""}
                  {" · "}{requestAsks(row)}
                  {row.reason ? ` · ${row.reason}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
