"use client";

import { useCallback, useEffect, useState } from "react";

import { localToday } from "@/components/Board/dates";
import { rangeOf, showsToday, stepFocus, type BoardView } from "@/components/Board/views";
import { complexSoldiers, dutyRequests, managerEvents } from "@/services/api";
import type { DutyRequestRow, SoldiersBoard } from "@/types";

const POLL_MS = 30_000;

/** The organic team's board: its own soldiers over the span the view draws. */
export function useSoldiers() {
  return useSpan<SoldiersBoard>(complexSoldiers);
}

/** One read over the span the view draws. The anchor and the widths are the
 *  board's own (`Board/views.ts`). `read` must be a stable function. */
export function useSpan<T>(read: (start: string, end: string) => Promise<T>) {
  const [focus, setFocus] = useState(localToday);
  const [view, setView] = useState<BoardView>("week");
  const [board, setBoard] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloads, setReloads] = useState(0);
  const { start, end } = rangeOf(view, focus);

  useEffect(() => {
    let cancelled = false;
    read(start, end)
      .then((next) => {
        if (cancelled) return;
        setBoard(next);
        setError(null);
      })
      .catch((reason) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "שגיאה לא ידועה");
      });
    return () => {
      cancelled = true;
    };
  }, [read, start, end, reloads]);

  return {
    view, focus, start, end, board, error,
    isCurrent: showsToday(view, focus, localToday()),
    setView,
    clearError: useCallback(() => setError(null), []),
    reload: useCallback(() => setReloads((n) => n + 1), []),
    previous: () => setFocus((current) => stepFocus(view, current, -1)),
    next: () => setFocus((current) => stepFocus(view, current, 1)),
    goToToday: () => setFocus(localToday()),
  };
}

/** The duties the מכלול asks for. Read again on the live `commander` signal,
 *  which is what a new one raises, with a slow poll underneath. */
export function useDutyRequests() {
  const [rows, setRows] = useState<DutyRequestRow[]>([]);

  const reload = useCallback(() => {
    dutyRequests().then(setRows).catch(() => undefined);
  }, []);

  useEffect(() => {
    reload();
    const timer = window.setInterval(reload, POLL_MS);
    let source: EventSource | null = null;
    if (typeof EventSource !== "undefined") {
      source = managerEvents();
      source.addEventListener("commander", reload);
    }
    return () => {
      window.clearInterval(timer);
      source?.close();
    };
  }, [reload]);

  return { rows, reload };
}
