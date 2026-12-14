"use client";

import { useMemo, useState } from "react";

import { datesBetween, localToday } from "@/components/Board/dates";
import { ViewSwitch } from "@/components/Board/ViewSwitch";
import { WeekNav } from "@/components/Board/WeekNav";
import { CrewStage } from "@/components/Crew";
import type { ComplexTeamsView } from "@/types";

import { SoldiersGrid } from "./SoldiersGrid";
import { useSpan } from "./useOrganic";

/** Several organic teams one under another, to look at (D60). What each
 *  reader may see is the server's answer; this only draws it. */
export function TeamsBoard({ read }: {
  /** A stable function: it is read again when the span moves. */
  read: (start: string, end: string) => Promise<ComplexTeamsView>;
}) {
  const state = useSpan(read);
  const [team, setTeam] = useState("");
  const days = useMemo(() => datesBetween(state.start, state.end), [state.start, state.end]);
  const teams = state.board?.teams ?? [];

  return (
    <div className="organic-flow">
      <div className="board-head">
        <div className="board-head-nav">
          <WeekNav view={state.view} focus={state.focus} rangeStart={state.start} rangeEnd={state.end}
            isCurrent={state.isCurrent} onPrevious={state.previous} onNext={state.next}
            onToday={state.goToToday} />
          <ViewSwitch view={state.view} onChange={state.setView} />
        </div>
        <select className="complex-teams-pick" value={team} aria-label="צוות"
          onChange={(event) => setTeam(event.target.value)}>
          <option value="">כל הצוותים</option>
          {teams.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
        </select>
      </div>
      {state.error ? (
        <p className="error" role="alert">{state.error}</p>
      ) : state.board === null ? (
        <CrewStage label="טוען את הצוותים…" />
      ) : teams.filter((row) => row.soldiers.length && (!team || row.id === team)).map((row) => (
        <div key={row.id}>
          <h3 className="complex-teams-name">{row.name}</h3>
          <SoldiersGrid board={row} days={days} today={localToday()} label={`חיילי ${row.name}`} />
        </div>
      ))}
    </div>
  );
}
