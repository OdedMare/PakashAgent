"use client";

import { Home } from "lucide-react";
import type { CSSProperties } from "react";

import { shortDate } from "@/components/DateInput";
import { hebrewWeekday, isWeekend } from "@/components/Management/Calendar";
import type { SoldiersBoard } from "@/types";

type Soldier = SoldiersBoard["soldiers"][number];
type Away = Soldier["constraints"][number];

/** The organic team's week: one row per soldier, one column per day, each
 *  cell holding the shifts the מכלול placed and the leave and tasks their
 *  own commander approved. Read-only — a shift is the מכלול's to move. */
export function SoldiersGrid({
  board, days, today, subtitle, label = "חיילי הצוות בסידור המכלול",
}: {
  board: Pick<SoldiersBoard, "soldiers">;
  days: string[];
  today: string;
  /** What stands under a name; their role unless a reader needs more. */
  subtitle?: (soldier: Soldier) => string;
  label?: string;
}) {
  return (
    <div className="board-grid-wrap">
      <div className="board-grid-scroll">
        <div className="board-grid organic-board" role="table" aria-label={label}
          style={{ "--board-days": days.length } as CSSProperties}>
          <div className="cmd-row" role="row">
            <div className="board-corner" role="columnheader">חייל/ת</div>
            {days.map((date) => (
              <div key={date} role="columnheader" className={[
                "board-dayhead", date === today ? "is-today" : "", isWeekend(date) ? "is-weekend" : "",
              ].filter(Boolean).join(" ")}>
                <span className="board-dayhead-weekday">{hebrewWeekday(date)}</span>
                <span className="board-dayhead-date">{shortDate(date)}</span>
                {date === today ? <span className="board-dayhead-pill">היום</span> : null}
              </div>
            ))}
          </div>
          {board.soldiers.map((soldier) => (
            <div key={soldier.name} className={`cmd-row${soldier.me ? " is-me" : ""}`} role="row">
              <div className="board-rowhead" role="rowheader">
                <span className="board-rowhead-name">{soldier.name}</span>
                <span className="board-rowhead-hours">
                  {soldier.on_duty ? subtitle?.(soldier) ?? soldier.role : "כבוי/ה בשיבוץ"}
                </span>
              </div>
              {days.map((date) => (
                <DayCell key={date} soldier={soldier} date={date} today={today} />
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function DayCell({ soldier, date, today }: { soldier: Soldier; date: string; today: string }) {
  const shifts = soldier.shifts.filter((row) => row.date === date);
  const away = soldier.constraints.filter((row) => row.date === date);
  const home = soldier.home.includes(date);
  return (
    <div role="cell" className={[
      "board-cell organic-cell", isWeekend(date) ? "is-weekend" : "",
      date === today ? "is-today" : "", home ? "is-home" : "",
    ].filter(Boolean).join(" ")}>
      {shifts.map((row) => (
        <div key={row.shift} className={`organic-chip is-shift${row.draft ? " is-draft" : ""}`}
          title={row.draft ? "טיוטה: עוד לא פורסם ועשוי להשתנות" : "פורסם"}>
          <strong>{row.shift}</strong>
          {row.start_time ? <small dir="ltr">{row.start_time}–{row.end_time}</small> : null}
          {row.draft ? <small>טיוטה</small> : null}
        </div>
      ))}
      {away.map((row) => (
        <div key={row.id} className={`organic-chip ${row.type === "duty" ? "is-duty" : row.available ? "is-open" : "is-away"}`}
          title={row.reason || undefined}>
          <strong>{awayLabel(row)}</strong>
          {row.start_time || row.end_time
            ? <small dir="ltr">{row.start_time || "00:00"}–{row.end_time || "24:00"}</small>
            : row.shift ? <small>{row.shift}</small> : null}
          {row.type !== "duty" && row.reason ? <small>{row.reason}</small> : null}
        </div>
      ))}
      {home && !shifts.length && !away.length ? (
        <span className="organic-home"><Home size={12} aria-hidden="true" /> בבית</span>
      ) : null}
    </div>
  );
}

function awayLabel(row: Away): string {
  if (row.type === "duty") return row.reason || (row.source === "complex" ? "תורנות מכלול" : "מטלה");
  if (row.available) return "זמין/ה";
  return row.is_hard ? "לא זמין/ה" : "מעדיף/ה שלא";
}
