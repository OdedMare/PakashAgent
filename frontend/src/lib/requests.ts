import type { ConstraintRequestRow } from "@/types";

/** "מטלה · " before a request's dates, or nothing for ordinary time off. */
export function requestKindLabel(row: Pick<ConstraintRequestRow, "kind">): string {
  return row.kind === "duty" ? "מטלה · " : "";
}

/** What the request asks for, in the words its manager reads. `available`
 *  inverts the meaning: an offer to work, not a request to be left out. */
export function requestAsks(row: Pick<ConstraintRequestRow, "kind" | "available">): string {
  if (row.kind === "duty") return "מבקש/ת אישור למטלה";
  return row.available ? "מבקש/ת לעבוד" : "מבקש/ת לא לעבוד";
}
