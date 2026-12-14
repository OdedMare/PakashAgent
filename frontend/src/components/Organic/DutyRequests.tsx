"use client";

import { AlertTriangle, Check, Soup, X } from "lucide-react";
import { useState } from "react";

import { conflictLine } from "@/components/Complex/dutyText";
import { displayDate } from "@/components/DateInput";
import { hebrewWeekday } from "@/components/Management/Calendar";
import { approveDutyRequest, rejectDutyRequest } from "@/services/api";
import type { DutyRequestRow } from "@/types";

/** The duties the מכלול asked of this team's soldiers, for their own
 *  commander to rule on (D57). Until one is approved it blocks nothing. As
 *  in `RequestInbox`, approving is one click and refusing needs a reason,
 *  which the מכלול commander then reads on the duty. */
export function DutyRequests({
  rows,
  onDecided,
  onError,
}: {
  rows: DutyRequestRow[];
  onDecided: () => void;
  onError: (message: string) => void;
}) {
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");

  const decide = async (row: DutyRequestRow, approve: boolean) => {
    setBusy(row.id);
    try {
      if (approve) await approveDutyRequest(row.id);
      else await rejectDutyRequest(row.id, (reasons[row.id] ?? "").trim());
    } catch (reason) {
      onError(reason instanceof Error ? reason.message : "ההחלטה לא נשמרה");
    } finally {
      setBusy("");
      onDecided();
    }
  };

  if (rows.length === 0) return null;

  return (
    <section className="management-panel request-inbox" aria-busy={Boolean(busy)}>
      <h2>
        <Soup size={15} /> תורנויות שהמכלול מבקש
        <span className="inbox-count">{rows.length}</span>
      </h2>
      <ul className="request-list">
        {rows.map((row) => (
          <li key={row.id}>
            <div className="request-head">
              <strong>{row.employee}</strong>
              <span className="request-date">
                {row.duty_type} · יום {hebrewWeekday(row.duty_date)} {displayDate(row.duty_date)}
              </span>
            </div>
            <p className="request-reason">
              {row.complex_name} · כל היום{row.note ? ` — ${row.note}` : ""}
            </p>
            {row.conflicts.length ? (
              <div className="duty-request-conflicts">
                <AlertTriangle size={14} aria-hidden="true" />
                <ul>
                  {row.conflicts.map((conflict) => (
                    <li key={`${conflict.date}-${conflict.shift_name}`}>
                      כבר משובץ/ת: {conflictLine({ ...conflict, employee: "" })}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            <div className="request-actions">
              <input
                type="text"
                value={reasons[row.id] ?? ""}
                aria-label={`סיבת הדחייה של ${row.duty_type} ל${row.employee}`}
                placeholder="סיבה (חובה לדחייה)"
                maxLength={300}
                onChange={(event) =>
                  setReasons((current) => ({ ...current, [row.id]: event.target.value }))}
                disabled={Boolean(busy)}
              />
              <button type="button" className="approve" disabled={Boolean(busy)}
                onClick={() => void decide(row, true)}>
                <Check size={13} /> אישור
              </button>
              <button type="button" className="reject" onClick={() => void decide(row, false)}
                disabled={Boolean(busy) || !(reasons[row.id] ?? "").trim()}>
                <X size={13} /> דחייה
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
