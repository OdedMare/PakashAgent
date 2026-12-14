import { displayDate } from "@/components/DateInput";
import { STATUS_LABELS } from "@/components/Management/SoldierFields";
import type { DutyConflict, DutyType } from "@/types";

/** Whether a soldier of this מעמד may stand the duty; an empty list is
 *  everyone. The server checks the same on every seat (D61). */
export function mayStand(type: DutyType | undefined, status: string): boolean {
  return !type?.allowed_statuses.length || type.allowed_statuses.includes(status);
}

/** Who a duty is open to, in words, or "" when it is everyone. */
export function allowedWords(type: DutyType): string {
  return type.allowed_statuses.map((status) => STATUS_LABELS[status] ?? status).join(", ");
}

/** What became of a shift a new duty collided with, in one line. */
export function conflictLine(row: DutyConflict): string {
  const shift = `${displayDate(row.date)} · ${row.shift_name}${row.start_time ? ` ${row.start_time}–${row.end_time}` : ""}`;
  const who = row.employee ? `${row.employee} · ` : "";
  switch (row.outcome) {
    case "vacated":
      return `${who}${shift}: הוסר/ה מהמשמרת, והמשבצת מושלמת מחדש בטיוטה`;
    case "vacated_only":
      return `${who}${shift}: הוסר/ה מהמשמרת. בנייה אחרת רצה על השבוע, ולכן המשבצת נשארה פתוחה`;
    case "published":
      return `${who}${shift}: שבוע שפורסם — לא שונה. מפקד המשמרת קיבל הודעה למצוא מחליף`;
    case "past":
      return `${who}${shift}: תאריך שעבר — לא שונה`;
    default:
      return `${who}${shift}${row.status === "published" ? " · שבוע שפורסם" : " · טיוטה"}`;
  }
}
