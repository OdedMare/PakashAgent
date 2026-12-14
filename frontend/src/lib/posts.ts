/** A post (עמדה) and its shifts.
 *
 *  A post is the shift's `purpose` ("ייעוד") when it states one, else the
 *  shift itself -- the same reading the server's replacement search uses
 *  (`bl/placement/tiers.py`). מאייש בוקר, מאייש צהריים and every מאייש on-call
 *  are one post, and a reader who wants "what is happening with מאייש this
 *  week" asks about all of them at once (D62).
 *
 *  Nothing here is per-workplace vocabulary: a workplace whose shifts name
 *  no shared purpose has no posts, and every control built on this hides. */

/** A shift type as any of the screens holds it. */
export interface PostShift {
  name: string;
  purpose?: string;
  start_time?: string;
  end_time?: string;
}

export interface Post {
  name: string;
  /** Its shifts, in the order of the day. */
  shifts: PostShift[];
}

/** How a whole post is written where a shift filter holds one shift's name. */
const PREFIX = "post:";

export const postFilter = (post: string) => `${PREFIX}${post}`;

/** The post a filter value names, or "" when it names one shift or nothing. */
export const filteredPost = (filter: string | null | undefined) =>
  filter?.startsWith(PREFIX) ? filter.slice(PREFIX.length) : "";

/** Reads a profile's shift rows defensively: they are stored JSON. */
export function readPostShifts(rows: unknown): PostShift[] {
  if (!Array.isArray(rows)) return [];
  const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");
  return rows.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object")
    .map((row) => ({
      name: text(row.name), purpose: text(row.purpose),
      start_time: text(row.start_time), end_time: text(row.end_time),
    }))
    .filter((row) => row.name);
}

export function postOf(shifts: PostShift[], name: string): string {
  return shifts.find((row) => row.name === name)?.purpose || name;
}

/** Every post, in the order its first shift comes in; each one's shifts run
 *  in the order of the day. */
export function postsOf(shifts: PostShift[]): Post[] {
  const posts = new Map<string, PostShift[]>();
  for (const row of shifts) {
    const post = row.purpose || row.name;
    posts.set(post, [...(posts.get(post) ?? []), row]);
  }
  return [...posts].map(([name, rows]) => ({
    name,
    shifts: rows.map((row, at) => ({ row, at }))
      .sort((a, b) => (a.row.start_time || "~").localeCompare(b.row.start_time || "~") || a.at - b.at)
      .map(({ row }) => row),
  }));
}

/** The posts that gather two shifts or more: the ones worth choosing. */
export function sharedPosts(shifts: PostShift[]): string[] {
  return postsOf(shifts).filter((post) => post.shifts.length > 1).map((post) => post.name);
}

/** Whether a shift passes a filter holding one shift, a whole post, or "". */
export function passesShift(shifts: PostShift[], name: string, filter: string | null | undefined): boolean {
  if (!filter) return true;
  const post = filteredPost(filter);
  return post ? postOf(shifts, name) === post : name === filter;
}

/** A shift's name under its post's heading: "כונן לילה" under מאייש. */
export function shortName(post: string, name: string): string {
  const rest = name.startsWith(`${post} `) ? name.slice(post.length + 1).trim() : "";
  return rest || name;
}
