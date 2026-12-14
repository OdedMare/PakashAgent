"use client";

import { useMemo } from "react";

import { buildPalette } from "@/components/Management/palette";
import { passesShift, postsOf, type PostShift } from "@/lib/posts";
import type { CardPerson, Schedule } from "@/types";

import { PostGrid, type ReadPost } from "./PostGrid";
import { buildScheduleIndex } from "./scheduleIndex";
import { useShiftOrder } from "./shiftOrder";
import type { BoardFilters } from "./useBoard";

/** The משמרת's own week, a row per post (D62). For reading: a card is placed
 *  and dragged on the ordinary board, one click on a post's name away. */
export function PostBoard({ schedule, dates, today, shifts, employees, roles, people, filters, dark, onPick }: {
  schedule: Schedule;
  dates: string[];
  today: string;
  shifts: PostShift[];
  employees: string[];
  roles: Record<string, string>;
  people: Record<string, CardPerson>;
  filters: BoardFilters;
  dark: boolean;
  onPick: (post: string) => void;
}) {
  const index = useMemo(() => buildScheduleIndex(schedule, people), [schedule, people]);
  const hueOf = useMemo(() => buildPalette(employees), [employees]);
  const order = useShiftOrder({ shifts: index.shifts });
  const read: ReadPost = (shift, date) => {
    if (date < schedule.starts_on || date > schedule.ends_on) return null;
    const slot = index.slot(shift, date);
    if (!slot) return undefined;
    return {
      missing: Math.max(0, slot.headcount - index.filledSeats(shift, date)),
      people: index.assignments(shift, date)
        .filter((row) => (!filters.employee || row.employee === filters.employee)
          && (!filters.role || (roles[row.employee] ?? "") === filters.role))
        .map((row) => ({ name: row.employee, shadow: people[row.employee]?.counts_toward_staffing === false })),
    };
  };
  // The filters hide whole posts here and never a shift inside one: a post
  // missing half its day would read as a day that asks for less.
  const posts = postsOf(
    order.shifts.filter((name) => passesShift(shifts, name, filters.shift))
      .map((name) => shifts.find((row) => row.name === name) ?? { name }),
  ).filter((post) => {
    const cells = post.shifts.flatMap((shift) => dates.map((date) => ({ shift: shift.name, date, cell: read(shift.name, date) })));
    if ((filters.employee || filters.role) && !cells.some(({ cell }) => cell?.people.length)) return false;
    if (filters.unassignedOnly && !cells.some(({ cell }) => cell && cell.missing > 0)) return false;
    return !filters.conflictsOnly || cells.some(({ shift, date }) => index.warnings(shift, date).length > 0);
  });
  return (
    <PostGrid posts={posts} dates={dates} today={today} label="הלוח לפי עמדה"
      read={read} hueOf={hueOf} dark={dark} onPick={onPick} />
  );
}
