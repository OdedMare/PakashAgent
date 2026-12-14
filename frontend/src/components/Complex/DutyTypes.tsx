"use client";

import { Plus, Trash2, UserCheck } from "lucide-react";
import { useState } from "react";

import { STATUS_LABELS } from "@/components/Management/SoldierFields";
import type { DutyType } from "@/types";

import { allowedWords } from "./dutyText";
import { WEEKDAY_KEYS } from "./useDuties";

/** The מכלול's kinds of duty: name, soldiers a day, the weekdays it runs, who
 *  may stand it and how many shifts a day of it counts as. A kind with history is retired
 *  (`active: false`) rather than deleted -- deleting removes every
 *  assignment of it, past ones included, and says so before it does. */
export function DutyTypes({
  types,
  busy,
  onCreate,
  onUpdate,
  onDelete,
}: {
  types: DutyType[];
  busy: boolean;
  onCreate: (input: Omit<DutyType, "id" | "active">) => Promise<unknown>;
  onUpdate: (id: string, patch: Partial<Omit<DutyType, "id">>) => Promise<unknown>;
  onDelete: (id: string) => Promise<unknown>;
}) {
  const [name, setName] = useState("");
  const [seats, setSeats] = useState(1);
  const [weight, setWeight] = useState(1);
  const [days, setDays] = useState<string[]>([]);
  const [allowed, setAllowed] = useState<string[]>([]);
  // The kind whose "מי מוסמך" is open, and what is ticked there so far.
  const [editing, setEditing] = useState<{ id: string; allowed: string[] } | null>(null);

  const add = async () => {
    const created = await onCreate({ name: name.trim(), seats, weight, days, allowed_statuses: allowed });
    if (created) {
      setName("");
      setSeats(1);
      setWeight(1);
      setDays([]);
      setAllowed([]);
    }
  };

  const saveAllowed = async () => {
    if (editing && await onUpdate(editing.id, { allowed_statuses: editing.allowed })) setEditing(null);
  };

  return (
    <section className="duty-types" aria-label="סוגי התורנויות">
      <h3>סוגי התורנויות</h3>
      {types.length ? (
        <ul className="duty-type-list">
          {types.map((type) => (
            <li key={type.id} className={type.active ? "" : "is-retired"}>
              <span className="duty-type-name">{type.name}</span>
              <span className="duty-type-facts">
                {type.seats} ביום · {type.days.length ? type.days.join(", ") : "כל יום"}
                {" · "}{type.weight === 1 ? "נספרת כמשמרת" : `נספרת כ־${type.weight} משמרות`}
                {" · "}{type.allowed_statuses.length ? `מוסמכים: ${allowedWords(type)}` : "פתוחה לכל הדרגים"}
              </span>
              <button type="button" className="ghost-button" disabled={busy}
                aria-expanded={editing?.id === type.id}
                onClick={() => setEditing(editing?.id === type.id
                  ? null : { id: type.id, allowed: type.allowed_statuses })}>
                <UserCheck size={14} /> מי מוסמך
              </button>
              <button type="button" className="ghost-button" disabled={busy}
                onClick={() => void onUpdate(type.id, { active: !type.active })}>
                {type.active ? "השבתה" : "החזרה לפעילות"}
              </button>
              <button type="button" className="icon-button subtle" disabled={busy}
                aria-label={`מחיקת התורנות ${type.name}`}
                onClick={() => {
                  if (window.confirm(`למחוק את "${type.name}"? כל השיבוצים שלה יימחקו, גם בעבר. כדי לשמור את ההיסטוריה עדיף להשבית.`)) {
                    void onDelete(type.id);
                  }
                }}>
                <Trash2 size={14} />
              </button>
              {editing?.id === type.id ? (
                <div className="duty-type-edit">
                  <StatusPicker value={editing.allowed}
                    onChange={(next) => setEditing({ id: type.id, allowed: next })} />
                  <button type="button" className="primary-button" disabled={busy}
                    onClick={() => void saveAllowed()}>שמירה</button>
                  <p className="cmd-hint">תורנויות שכבר שובצו לא משתנות.</p>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="cmd-empty">עדיין אין תורנויות. הוסיפו את הראשונה כאן.</p>
      )}

      <form className="duty-type-form" onSubmit={(event) => { event.preventDefault(); void add(); }}>
        <label>
          <span>שם</span>
          <input value={name} onChange={(event) => setName(event.target.value)}
            placeholder="מטבח, שמירה, ש״ג…" maxLength={40} required />
        </label>
        <label>
          <span>חיילים ביום</span>
          <input type="number" min={1} max={50} value={seats}
            onChange={(event) => setSeats(Number(event.target.value) || 1)} />
        </label>
        <label>
          <span>נספרת כמה משמרות</span>
          <input type="number" min={0} max={5} value={weight}
            onChange={(event) => setWeight(Math.max(0, Number(event.target.value) || 0))} />
        </label>
        <fieldset className="duty-days">
          <legend>ימים (בלי סימון: כל יום)</legend>
          {WEEKDAY_KEYS.map((day) => (
            <label key={day} className="duty-day">
              <input type="checkbox" checked={days.includes(day)}
                onChange={(event) => setDays((current) => event.target.checked
                  ? [...current, day] : current.filter((item) => item !== day))} />
              <span>{day}</span>
            </label>
          ))}
        </fieldset>
        <StatusPicker value={allowed} onChange={setAllowed} />
        <button type="submit" className="primary-button" disabled={busy || !name.trim()}>
          <Plus size={15} /> הוספת תורנות
        </button>
      </form>
    </section>
  );
}

/** Who may stand a duty, by the same מעמד a soldier's card carries. */
function StatusPicker({ value, onChange }: { value: string[]; onChange: (next: string[]) => void }) {
  return (
    <fieldset className="duty-days">
      <legend>הדרגים המוסמכים (בלי סימון: כולם)</legend>
      {Object.entries(STATUS_LABELS).map(([status, label]) => (
        <label key={status} className="duty-day">
          <input type="checkbox" checked={value.includes(status)}
            onChange={(event) => onChange(event.target.checked
              ? [...value, status] : value.filter((item) => item !== status))} />
          <span>{label}</span>
        </label>
      ))}
    </fieldset>
  );
}
