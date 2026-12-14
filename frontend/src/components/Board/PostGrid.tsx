"use client";

import { AlertTriangle } from "lucide-react";
import { useEffect, useRef } from "react";
import type { CSSProperties } from "react";

import { shortDate } from "@/components/DateInput";
import { hebrewWeekday, isWeekend } from "@/components/Management/Calendar";
import { colorStyle } from "@/components/Management/palette";
import { shortName, type Post } from "@/lib/posts";

/** Who stands one shift on one day, as whichever screen is reading knows it.
 *  `missing` comes from the caller, since each screen already has its own one
 *  answer to "how many seats are open". */
export interface PostReading {
  missing: number;
  people: { name: string; shadow?: boolean }[];
}

/** `undefined`: the shift does not run that day. `null`: no schedule covers it. */
export type ReadPost = (shift: string, date: string) => PostReading | null | undefined;

interface RowProps {
  post: Post;
  dates: string[];
  today: string;
  read: ReadPost;
  hueOf: (name: string) => number;
  dark: boolean;
  /** The reader's own name: their chips stand out. */
  me?: string;
  /** Draw only this person's chips. */
  only?: string;
  /** Open this post alone, shift by shift. */
  onPick?: (post: string) => void;
}

/** One post as one row: each day's cell lists every shift of it, in the order
 *  of the day, with who is on it -- the on-calls beside the shifts they
 *  belong to, instead of rows apart (D62). It reads; it never writes. */
export function PostRow({ post, dates, today, read, hueOf, dark, me, only, onPick }: RowProps) {
  return (
    <div className="cmd-row" role="row">
      <div className="board-rowhead" role="rowheader">
        {onPick ? (
          <button type="button" className="cmd-shift-name board-rowhead-name"
            onClick={() => onPick(post.name)} title="הצגת העמדה הזו לבד, שורה לכל משמרת">
            {post.name}
          </button>
        ) : <span className="board-rowhead-name">{post.name}</span>}
        {post.shifts.map((shift) => (shift.start_time ? (
          <span key={shift.name} className="post-hours">
            {shift.name === post.name ? null : <span>{shortName(post.name, shift.name)}</span>}
            <span dir="ltr">{shift.start_time}–{shift.end_time}</span>
          </span>
        ) : null))}
      </div>
      {dates.map((date) => (
        <PostCell key={date} post={post} date={date} today={today} read={read}
          hueOf={hueOf} dark={dark} me={me} only={only} />
      ))}
    </div>
  );
}

function PostCell({ post, date, today, read, hueOf, dark, me, only }: Omit<RowProps, "dates" | "onPick"> & { date: string }) {
  const base = ["board-cell post-cell", isWeekend(date) ? "is-weekend" : "", date === today ? "is-today" : ""];
  const lines = post.shifts.map((shift) => ({ shift, reading: read(shift.name, date) }));
  if (lines.every(({ reading }) => reading === null)) {
    return <div role="cell" className={[...base, "cmd-cell-unplanned"].filter(Boolean).join(" ")}>לא תוכנן</div>;
  }
  return (
    <div role="cell" className={base.filter(Boolean).join(" ")}>
      {lines.map(({ shift, reading }) => {
        if (!reading) return null;
        const people = reading.people.filter((person) => !only || person.name === only);
        if (only && !people.length) return null;
        return (
          <div key={shift.name} className={`post-line${me && people.some((person) => person.name === me) ? " is-mine" : ""}`}>
            {shift.name === post.name ? null : (
              <span className="post-line-kind">{shortName(post.name, shift.name)}</span>
            )}
            {people.map((person) => (
              <span key={person.name}
                className={["post-person", person.shadow ? "is-overlap" : "", person.name === me ? "is-me" : ""].filter(Boolean).join(" ")}
                style={person.shadow ? undefined : colorStyle(hueOf(person.name), dark)}
                title={person.shadow ? "נחפף/ת — לא נספר/ת בתקן" : undefined}>
                {person.name}
              </span>
            ))}
            {reading.missing > 0 ? (
              <span className="board-gap"><AlertTriangle size={11} /> חסרים {reading.missing}</span>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

/** A whole schedule post by post: the day heads and a `PostRow` each. */
export function PostGrid({ posts, dates, today, label, ...row }: Omit<RowProps, "post"> & { posts: Post[]; label: string }) {
  const scroller = useRef<HTMLDivElement | null>(null);
  const todayColumn = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const box = scroller.current;
    // A narrow screen opens on today, as the board itself does.
    if (box && todayColumn.current && box.scrollWidth > box.clientWidth) {
      todayColumn.current.scrollIntoView({ inline: "start", block: "nearest" });
    }
  }, [dates]);
  if (!posts.length) return <p className="cmd-empty">אין משמרות שמתאימות לבחירה הזו.</p>;
  return (
    <div className="board-grid-wrap">
      <div className="board-grid-scroll" ref={scroller}>
        <div className={`board-grid is-posts${dates.length === 1 ? " is-day" : ""}`} dir="rtl" role="table" aria-label={label}
          style={{ "--board-days": dates.length } as CSSProperties}>
          <div className="board-corner" role="columnheader">עמדה</div>
          {dates.map((date) => (
            <div key={date} role="columnheader" ref={date === today ? todayColumn : undefined}
              className={["board-dayhead", date === today ? "is-today" : "", isWeekend(date) ? "is-weekend" : ""].filter(Boolean).join(" ")}>
              <span className="board-dayhead-weekday">{hebrewWeekday(date)}</span>
              <span className="board-dayhead-date">{shortDate(date)}</span>
              {date === today ? <span className="board-dayhead-pill">היום</span> : null}
            </div>
          ))}
          {posts.map((post) => <PostRow key={post.name} post={post} dates={dates} today={today} {...row} />)}
        </div>
      </div>
    </div>
  );
}
