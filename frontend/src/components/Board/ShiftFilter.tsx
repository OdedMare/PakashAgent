"use client";

import { Rows3 } from "lucide-react";

import { postFilter } from "@/lib/posts";

/** The shift filter of every board: one shift, or a whole post with all of
 *  its shifts and on-calls (D62). With no shared posts it is a plain list. */
export function ShiftFilter({ label, allLabel, value, posts, shifts, onChange }: {
  label: string;
  allLabel: string;
  value: string;
  posts: string[];
  shifts: string[];
  onChange: (value: string) => void;
}) {
  const single = shifts.map((name) => <option key={name} value={name}>{name}</option>);
  return (
    <label className="board-filter-field">
      <span className="board-filter-label">{label}</span>
      <select className="board-filter-select" value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">{allLabel}</option>
        {posts.length ? (
          <>
            <optgroup label="עמדה שלמה, כולל כוננויות">
              {posts.map((post) => <option key={post} value={postFilter(post)}>{`כל משמרות ${post}`}</option>)}
            </optgroup>
            <optgroup label="משמרת אחת">{single}</optgroup>
          </>
        ) : single}
      </select>
    </label>
  );
}

/** Switches the board between a row per shift and a row per post. */
export function PostToggle({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  return (
    <button type="button" className={`board-toggle${on ? " is-on" : ""}`} aria-pressed={on}
      onClick={() => onChange(!on)} title="שורה אחת לכל עמדה, עם כל המשמרות והכוננויות שלה">
      <span aria-hidden="true"><Rows3 size={13} /></span>
      לפי עמדה
    </button>
  );
}
