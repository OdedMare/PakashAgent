"use client";

import { useMemo, useState } from "react";

import { PostGrid, type ReadPost } from "@/components/Board/PostGrid";
import { buildScheduleIndex } from "@/components/Board/scheduleIndex";
import { missingFrom } from "@/components/Management/Calendar";
import { buildPalette } from "@/components/Management/palette";
import { localToday } from "@/components/Board/dates";
import { filteredPost, passesShift, postFilter, postsOf, readPostShifts, sharedPosts } from "@/lib/posts";
import type { EmployeeView, Schedule } from "@/types";

const MINE = "mine";

/** "משמרות רלוונטיות" (D62): the published schedule narrowed to the shifts
 *  this person may be placed on, a row per post -- who is on now, who was
 *  before them, and which on-calls go with it. Which shifts those are is the
 *  server's answer (`my_shifts`), the same one the solver reads. Another post,
 *  or all of them, is one choice away: the full board is open to them anyway. */
export function RelevantShifts({ view, schedule, dark }: { view: EmployeeView; schedule: Schedule; dark: boolean }) {
  const mine = useMemo(() => view.my_shifts ?? [], [view.my_shifts]);
  const [choice, setChoice] = useState(mine.length ? MINE : "");
  const shifts = useMemo(() => {
    const declared = readPostShifts(view.shifts);
    // A shift the week holds that setup no longer declares is still drawn.
    const known = new Set(declared.map((row) => row.name));
    const extra = [...new Set(schedule.slots.map((slot) => slot.shift_name))].filter((name) => !known.has(name));
    return [...declared, ...extra.map((name) => ({ name }))];
  }, [view.shifts, schedule.slots]);
  const index = useMemo(() => buildScheduleIndex(schedule), [schedule]);
  const dates = useMemo(() => [...new Set(schedule.slots.map((slot) => slot.slot_date))].sort(), [schedule.slots]);
  const hueOf = useMemo(
    () => buildPalette([...new Set(schedule.assignments.map((row) => row.employee))].sort()),
    [schedule.assignments],
  );
  const posts = postsOf(shifts.filter((row) => (
    choice === MINE ? mine.includes(row.name) : passesShift(shifts, row.name, choice)
  )));
  const read: ReadPost = (shift, date) => (index.slot(shift, date) ? {
    missing: missingFrom(index.warnings(shift, date), shift, date),
    people: index.assignments(shift, date).map((row) => ({ name: row.employee })),
  } : undefined);

  return (
    <section className="employee-panel employee-board">
      <h2>{choice === MINE ? "המשמרות שרלוונטיות אליי" : filteredPost(choice) ? `כל משמרות ${filteredPost(choice)}` : "כל העמדות"}</h2>
      <p className="employee-note">
        {mine.length
          ? "מי נמצא בכל משמרת שאפשר לשבץ אותך אליה, כולל הכוננויות. השם שלך מודגש."
          : "לא הוגדרו לך משמרות בסידור. אפשר לראות כאן כל עמדה."}
      </p>
      <label className="board-filter-field relevant-choice">
        <span className="board-filter-label">להציג</span>
        <select className="board-filter-select" value={choice} onChange={(event) => setChoice(event.target.value)}>
          {mine.length ? <option value={MINE}>המשמרות שרלוונטיות אליי</option> : null}
          {sharedPosts(shifts).map((post) => (
            <option key={post} value={postFilter(post)}>{`כל משמרות ${post}`}</option>
          ))}
          <option value="">כל העמדות</option>
        </select>
      </label>
      <PostGrid posts={posts} dates={dates} today={localToday()} label="משמרות לפי עמדה"
        read={read} hueOf={hueOf} dark={dark} me={view.employee} />
    </section>
  );
}
