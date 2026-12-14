"use client";

/** A soldier's "אפשרויות מתקדמות": one closed drawer on their card (D58).
 *
 *  הכשרת יסוד and צוות are free text and steer nothing. The other three close
 *  shifts to the soldier, on the server (`bl/soldier_standing.py`): a
 *  standing of "לא רלוונטי/ת למשמרת" closes all of them, "לא" under night
 *  shifts closes the nights, and a special shift is closed to whoever is not
 *  ticked for it here.
 *
 *  "נחפף/ת" is a מעמד, not a fourth stored standing, so picking it here moves
 *  the מעמד (`onStatus`) and picking anything else leaves it. Closed, the
 *  drawer's own line says what is set in it. */

import { MultiSelect } from "@/components/MultiSelect";

export const QUALIFICATION_LABELS: Record<string, string> = {
  overlap: "נחפף/ת",
  qualified_overlap: "מוסמך/ת ונחפף/ת",
  qualified: "מוסמך/ת בלבד",
  not_relevant: "לא רלוונטי/ת למשמרת",
};

export type AdvancedField = "basic_training" | "squad" | "shift_qualification" | "works_nights" | "special_shifts";

const str = (value: unknown) => (typeof value === "string" ? value : "");
const list = (value: unknown) => (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []);

/** The options as a form starts from them, read off a roster row. */
export function advancedFields(person: Record<string, unknown> | undefined): Record<AdvancedField, unknown> {
  return {
    basic_training: str(person?.basic_training),
    squad: str(person?.squad),
    shift_qualification: str(person?.shift_qualification),
    works_nights: person?.works_nights !== false,
    special_shifts: list(person?.special_shifts),
  };
}

/** The shifts a soldier must be cleared for, by name. */
export function specialShiftNames(shifts: Record<string, unknown>[]): string[] {
  return shifts.filter((shift) => shift.requires_permission === true).map((shift) => str(shift.name).trim()).filter(Boolean);
}

/** "צוות 2 · מוסמך/ת בלבד · בלי לילות", or "" when nothing is set. */
export function advancedSummary(person: Record<string, unknown> | undefined): string {
  const special = list(person?.special_shifts);
  return [
    str(person?.basic_training).trim(),
    str(person?.squad).trim(),
    person?.service_type === "overlap" ? "" : QUALIFICATION_LABELS[str(person?.shift_qualification)] ?? "",
    person?.works_nights === false ? "בלי לילות" : "",
    special.length ? `הרשאה: ${special.join(", ")}` : "",
  ].filter(Boolean).join(" · ");
}

export function SoldierAdvanced({
  person,
  status,
  specialShifts,
  onStatus,
  onChange,
  children,
}: {
  person: Record<string, unknown>;
  /** The merged מעמד (`statusOf`). */
  status: string;
  specialShifts: string[];
  onStatus: (status: string) => void;
  onChange: (field: AdvancedField, value: string | boolean | string[]) => void;
  /** Fields that join the drawer, such as רמה מקצועית. */
  children?: React.ReactNode;
}) {
  const summary = advancedSummary({ ...person, service_type: status });
  const cleared = list(person.special_shifts).filter((name) => specialShifts.includes(name));
  return (
    <details className="soldier-advanced">
      <summary>
        <span>אפשרויות מתקדמות</span>
        {summary ? <small>{summary}</small> : null}
      </summary>
      <div className="soldier-grid">
        {children}
        <label className="soldier-field">
          <span>הכשרת יסוד</span>
          <input value={str(person.basic_training)} maxLength={120} onChange={(event) => onChange("basic_training", event.target.value)} />
        </label>
        <label className="soldier-field">
          <span>צוות</span>
          <input value={str(person.squad)} maxLength={120} onChange={(event) => onChange("squad", event.target.value)} />
        </label>
        <label className="soldier-field">
          <span>הסמכה למשמרת</span>
          <select
            value={status === "overlap" ? "overlap" : str(person.shift_qualification)}
            onChange={(event) => {
              const next = event.target.value;
              if (next === "overlap") return onStatus("overlap");
              if (status === "overlap") onStatus("standard");
              onChange("shift_qualification", next);
            }}
          >
            <option value="">לא צוין</option>
            {Object.entries(QUALIFICATION_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="soldier-field">
          <span>עושה משמרות לילה</span>
          <select value={person.works_nights === false ? "no" : "yes"} onChange={(event) => onChange("works_nights", event.target.value === "yes")}>
            <option value="yes">כן</option>
            <option value="no">לא</option>
          </select>
        </label>
        {specialShifts.length ? (
          <MultiSelect
            label="כוננות מיוחדת — מורשה ל"
            values={specialShifts}
            selected={cleared}
            onChange={(value) => onChange("special_shifts", value)}
            placeholder="אין הרשאה"
          />
        ) : null}
      </div>
      {specialShifts.length ? null : <small>כוננות מיוחדת: מסמנים ״משמרת מיוחדת״ בהגדרת המשמרת, ואז בוחרים כאן מי מורשה לה.</small>}
    </details>
  );
}
