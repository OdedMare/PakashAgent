# Frontend (`frontend/`)

Next.js App Router, TypeScript, plain CSS. Deps and conventions ported from
AiSummryIO.

**The look is native-inspired and restrained, following Apple's productivity apps.**
Tokens live in `src/styles/tokens.css`; the shared finish lives in
`src/styles/aurora.css`, imported last. Use Apple grays, the system face
(SF Pro / SF Hebrew on Apple devices, Inter and Noto Sans Hebrew elsewhere),
opaque working surfaces and thin separators. Translucent `--glass` is reserved
for navigation and toolbars, with an opaque fallback for reduced transparency.
System blue `--primary` identifies actions and selection; filled controls use
`--primary-fill` so white labels stay readable in both themes. Avoid decorative
colour cycling, canvas washes, gradient text and glowing shadows. Gold is
reserved for the product mark and favicon. Person colours identify employees;
warning, danger and success retain their scheduling meaning. The legacy
`--brand-gradient` and `--aurora` tokens are neutral compatibility surfaces,
not invitations to add decoration. Keep keyboard focus visible, touch controls
at least 44px, and motion short with reduced-motion support.

**The two guards are the product's characters** (`components/Crew/`, pure
SVG + CSS in `styles/crew.css`; the drawing itself is the stateless
`Crew/Guard.tsx` so the server-rendered guide page can use it). They wave on
the entrance card, patrol whatever the app waits on (`CrewStage`: a build,
the agent's working line, a screen still loading), narrate the help panel,
the first-visit tour and the `/tutorial` guide, and one of them *is* the
agent: it stands in the board's corner and opens the chat when pressed.
Which one is rolled per conversation (`randomGuard`), again whenever it
returns to the corner and every 25 seconds there, never while the chat is
open, and the chat uses that guard as its avatar, greeting and working
indicator. All motion stops under `prefers-reduced-motion`.

**One field, everywhere.** Every text input, select and textarea gets one
box from `styles/tokens.css` — 44px, the strong border, `--radius-sm`, the
surface behind it, the blue focus ring — through a `:where()` rule with no
specificity, sized by the `--control-*` tokens (16px text on a phone, so iOS
does not zoom). Do not restate it on a screen: a form's class sets layout
only (width, flex, grid). Override it only for something that is not a
field — a search inside a bar, the chat composer, a toolbar filter chip. A
label above a field is a `<span>` inside `.manual-field`, `.soldier-field`
or a `.constraint-form` label, or `.field-label`: one muted 0.74rem/650.

**Every date and time field can be picked as well as typed.** `DateInput`
adds a calendar button over the browser's own picker; `TimeInput` is typed
24-hour `HH:MM` plus a clock button with an hour/minute list (`pickers.ts`,
`styles/pickers.css`), because native time inputs have no picker in some
browsers and show AM/PM in others. Use them rather than a bare `<input
type="date|time">`.

**Shift types are picked from a scrolling multi-select** (`MultiSelect.tsx`,
styles in `styles/pickers.css`): a field that reads back the choice and a
list that keeps its own height, rather than a checkbox per shift — a unit
with many shifts made that wall longer than the form around it.

`next.config.ts` proxies `/api/*` to FastAPI, so the browser sees one origin
and there is no CORS setup.

## Shape

Chat-first. The boss talks to the agent in a conversation pane; the schedule
renders beside it as a grid.

The calendar is editable, but its gestures behave differently on purpose —
and the third of them is not an edit at all:

- **Dragging an assignment writes nothing.** The drop opens a confirmation
  that collects the manager's reason, and that dialog is what applies the move
  ([D12](../docs/DECISIONS.md#d12--dragging-a-shift-is-a-proposal-not-an-edit)).
  Dragging is a faster way to say what you want, not a way around saying why
  ([D3](../docs/DECISIONS.md#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34),
  [D8](../docs/DECISIONS.md#d8--two-reasons-both-required)).
- **Filling an empty cell writes immediately** — the `+` on a cell opens an
  employee picker and the choice is saved
  ([D18](../docs/DECISIONS.md#d18--the-boss-can-place-a-shift-without-the-agent-️-completes-d6)).
  A drag moves somebody who is already placed; filling a gap takes nothing
  away from anybody, so nothing is owed an explanation. This is what lets the
  boss build a week without the agent at all.
- **Dragging a shift *row* writes nothing at all** — it is not a third
  gesture on the schedule but a change to the order the board is read in
  (`Board/shiftOrder.ts`). The rows default to **א-ב** (Hebrew collation), so the shifts of
  one post sit together — אלחוט יום directly above אלחוט לילה — instead of
  being split between the top (day) and bottom (night) of the board. The
  shift filter and the מכלול view use the same order. Sharper than the name:
  shifts sharing a `purpose` are one **post** (`lib/posts.ts`, D62), which the
  shift filter takes whole (`ShiftFilter`) and "לפי עמדה" draws as one
  read-only row (`PostBoard`, `PostGrid`). The manager can drag or nudge the rows into any other
  order, remembered per browser, and put them back with one click. Because
  nothing is written, this works on a published board too, where every write
  is refused.

**The board has four widths, and they are two kinds of screen.** The switch
beside the arrows (`Board/ViewSwitch.tsx`, arithmetic in `Board/views.ts`)
chooses יום, שבוע, שבועיים or חודש, and the arrows step by whichever is
showing.

- **Day and week are the working board.** Both sit inside one stored period,
  so every gesture above is there, aimed at it. A day is `BoardGrid` handed
  one date instead of seven — the week with six columns put away, not a
  second screen — and the rail above it keeps the other six in sight and
  moves between them.
- **Two weeks and a month are for reading** (`Board/RangeGrid.tsx`). They
  cross periods, and every write the board makes names the one period it
  lands on, so nothing there writes: a day is a button that opens that day,
  a week's label opens that week, and the period's own actions — publish,
  clear, delete, export — are withheld because there is no one period for
  them to mean. Do not add a drag here. It would be a move between two
  periods with no dialog able to say which audit it answers to
  ([D12](../docs/DECISIONS.md#d12--dragging-a-shift-is-a-proposal-not-an-edit)).
- **A span is one read.** `GET /api/schedule/between` returns every period
  touching the dates; `Board/span.ts` clips and joins them into an ordinary
  `Schedule`, which is what lets the index, the tiles and the filters count a
  day or a month exactly as they count a week. That joined span has no id on
  purpose — it is not something a write could be aimed at.
- **The anchor is a day, remembered per session; the view is a habit,
  remembered per browser.** Switching views never moves the anchor, so a
  month narrows to the week the manager was already in. Under the two wide
  views the anchor's week is still the period reported upward
  (`onPeriodChange`), so the agent's conversation stays about a real week.
- **A day with no period says "לא תוכנן".** That and an empty day inside a
  built week are different facts, and only the first is an invitation to
  build something.

**A day column says whose closure it is.** `schedule.closures` arrives with
the period, computed by `bl/rotation/`, and the board renders it on the
column head and in the placement dialog. It is not derived here on purpose:
which group closes on 12/09 is arithmetic, and a browser-side cycle would be
a second answer to a question that must have exactly one. The Sunday a
closure hands over on reads dimmer and says `חילוף` — the group is in for
that morning and out for the rest of the day.

**The rotation section is a handful of closed lists** (`ManualSetup/ExitKinds.tsx`): a
closed multi-select of every kind of exit the unit has — none, daily, weekend
groups (סבבים), every day cycle by name (11/3, 12/2, 10/4, שבוע־שבוע,
14/7, 21/7, 5/2, 4/3), a manual days on base / at home, and a unit's own
סגירה 1 ל־X (2–8 groups, `kind: "weekends"`) — ticking one creates that
cycle, unticking removes it unless somebody is on it — חמשושים,
שושים, a personal 1 ל־N, reservists — and, when weekend groups are chosen, the round type (a closed
list of every type the screen offered before: 11/3, 12/2, 10/4, שבוע־שבוע or
other days and times, from `closureShapes.ts`), which fills in when the
closure starts and ends (day + time, both editable; an edit that matches no
type reads as "other"), and how many groups take turns (2 סבב, 3 תלתון,
4 רבעון, 5 חמישון). There is no calendar, no exception weekends and no
"which date does which group close": an anchor already stored is kept, and a
cycle without one is saved with group א closing the coming Saturday. The
closure is group א's one undated window row, which the server applies to every
group in turn. What is ticked is saved as `enabled_exit_patterns`; a pattern
somebody is on stays on. Stored exception rows and presence rules are kept and
saved unchanged but are no longer shown. A soldier's own questions (daily days
and hours, a personal 1 ל־N and its first weekend) render under their pattern
(`Management/ExitPatternFields.tsx`). A
reservist's coming week is set from the team list (`Management/ReserveWeek.tsx`):
each day cycles רגיל → עדיף שלא → לא יכול/ה, stored as whole-day
availability rows, and the solver picks the days. A reservist is not asked
how many days a week they come: any day they are not blocked, and both forms
save `reserve_days_per_week` empty for one (`daysCapOf`; an officer or NCO
still has the number). Weekdays they can never
come ("דוד לא יכול להגיע ברביעי") are seven checkboxes in the same card
(`SoldierFields`, in setup and in the roster's form): each is a
hard whole-day rule in the person's `recurring_constraints`
(`lib/blockedDays.ts`), not a field of its own, so one recorded through the
constraint form or the chat shows ticked there too.

**A cycle is typed once, in the team setup screen** (`ManualSetup/`, the
sliders icon). The server-wide model, solver and database settings are not
on the team screen at all: they live in the operator console's "מערכת" tab.
`ManualSetup/RotationSetup.tsx` holds only the lettered cycles and how an
anchor stored for another group is read as א's next turn; the other groups'
turns and hours are derived by the server. The older fixed א/ב unavailability
block shows only to a unit that still has rows in it. The day cycles ticked in that list each get
a card in `ManualSetup/DayCycleSetup.tsx` that edits and deletes it (the bin
is off while somebody is on it): its name, the days on base and at home (or
the X of a 1 ל־X), the anchor, how many groups, and departure and return.
Buttons under the cards add more manual ones than the list's one each. When
each other group starts, a group's own hours and dated changes are folded
under "התאמות לפי קבוצה ותאריך". There is no preview strip: who is home on a
date is answered by the server. The whole screen
saves in one `updateProfile`. A saved soldier's or shift's name can be
corrected there: each row remembers the name it was loaded under (`_saved`,
never sent), and an edited one goes out as `renamed_employees` /
`renamed_shifts` (`{old: new}`), which the server carries through every
stored row — the board, constraints, requests, swaps, identities — in the
same transaction, logging a `renamed` entry. A renamed shift's references on
the form (soldiers' shift picks, rotation rules) follow as it is typed, but
only to a name no other shift has. The bin on a saved soldier is for one
added by mistake: `removed_employees` deletes them with their draft rows
(each logged as `removed`), and is refused for anyone on a published week,
where "הוצאה מהסגל" is the tool. A save that
adds a soldier or a shift refits every draft ahead of today, keeping its
rows (D37); anything else applies to the next build. Setup no longer
sets a shift's `allowed_roles` or its role composition (`required_roles`):
both fields are gone from the card and a save clears any stored. A shift's
days, like every day choice on the screen (a daily soldier's days, the old
א/ב block), are a closed multi-select. A shift's "משקל עומס" (`load_weight`, a closed list 0.5–1.75; empty is
1.5 for a night and 1 otherwise) is how much one of it counts when the load
is evened (D52). A shift can also ask for a different
headcount on the weekend, and "weekend" means the round's closure — the days
one group is home, until the Sunday handover — not a fixed Friday and
Saturday. The closure start chosen in the rotation section sets its first day; no
row means the server's Thursday. It is saved as a staffing group
marked `closure: true` whose days are worked out per shift at save time
(the first day only for a shift still running when the closure opens, the
Sunday only for one starting before the handover).

**Shifts come before the roster in setup**, because a soldier's allowed
shifts are picked from them. "סימון כל המשמרות לכל החיילים" on the roster's
toolbar marks every shift for everyone, filtered out or not; it asks first
only when it would erase somebody's chosen limit, and writes nothing until
the screen is saved.

**The setup screen folds, and the roster can be read in groups.** Every
section folds from its header, and "כיווץ הכל" / "פתיחת הכל" in the screen's
header folds or opens them all at once; a folded section shows a one-line
summary (the unit's name, the exit kinds, the shift names…) in place of its
hint, and which sections are folded is remembered per browser
(`ManualSetup/useCollapsed.ts`). The roster
(`ManualSetup/RosterView.tsx`, arithmetic in `rosterGroups.ts`) groups by
מעמד, נספר בתקן, משמרת (someone allowed on two shifts is under both) or
מבנה יציאות, each group folds, and the status chips narrow it to, say, only
מילואים. A search box above them finds a soldier by name, role,
competence, status, rotation, shift, qualification or note — every word
typed, in any order, ignoring niqqud and geresh — and is not remembered.
A soldier's card folds to one line, and so does a shift's card (hours,
headcount, purpose), each list with its own fold-all button. All of this only hides: hidden
rows stay in the form and save with the rest, and a soldier added while one
status is shown takes that status. The grouping and filter are a habit,
remembered per browser; nothing is written to the server.

**A soldier's rarer facts sit in one closed drawer**, "אפשרויות מתקדמות"
(`Management/SoldierAdvanced.tsx`, D58), in setup and in the roster's form:
רמה מקצועית, הכשרת יסוד, צוות, הסמכה למשמרת, night shifts yes/no, and which
special shifts they are cleared for (offered once a shift is marked "משמרת
מיוחדת"). Closed, its line says what is set. Put a new optional soldier field
there rather than on the card.

**A soldier card is coloured by their dated qualifications (כשירות).** Only
a person with a dated row ("פעילות אחרונה") is coloured — green while every
qualification holds, orange in its last seven days, red once one has lapsed —
and each row carries a badge saying until when. The date is never retyped
after a shift: `POST /api/profile/qualification-preview`
(`ManualSetup/useQualification.ts`, debounced like the rotation strip) counts
the unit's `qualification_validity_days` from the later of the typed date and
the person's last shift already worked on the board (`bl/qualification.py`).
It colours; it does not restrict who the solver may place.

**Taking a week back is two different acts.** *ניקוי* empties the
assignments and keeps the shift rows, so the week can be filled in again
immediately; *מחיקה* removes the period and returns the week to the state
where it offers to be built. Both go through one confirmation that counts
what is going and says which of the two it is, and the reason on it is
offered rather than required — clearing a day the agent just built takes
nothing from any one person, so there is nobody for a reason to be owed to
(D8/D18). Both are withheld on a published board and while a build is
running on the period.

**Every person has a colour**, assigned from the roster's own order and
computed in `Management/palette.ts`. It is a rendering of a name, not a stored
fact: nothing persists it, and there is no colour picker. Hues come from
position in the roster rather than a hash of the name, because ten names
hashed into ten buckets collide about two thirds of the time — a better hash
does not fix that, a different index does. A name the roster no longer carries
falls back to a hashed hue so a departed employee's past shifts stay coloured.
Every hue clears 4.5:1 in both themes and avoids the warning and danger
colours, which mean something specific on this grid.

**A board card says who is standing there, not why** (`Board/ShiftCard.tsx`).
Name, role, rotation — `exit_pattern` and `rotation_group` rendered as one
phrase by `Board/person.ts`, since a group is what makes somebody rotate at
all — plus badges for **מפקד/ת** and **נחפף/ת**. A soldier with a roster note carries a ringed
**!** whose hover is the note; setup's "הערות לחייל/ת לתצוגה בלבד"
(`workplace.notes_visual_only`) keeps notes on the board only — the build is
then not told about them (`scheduler/directives.semantic_sources` skips them). An overlap (נחפף/ת) card drops
the per-name hue for one shared violet with a thick inline-start bar,
diagonal stripes and a solid badge, so a trainee never reads as a filled
seat; alarm styling still wins. The command badge reads off
the *person*, not `slot.requires_shift_manager`: whether anyone in a cell can
run the shift is the question, and gating it on the slot hid the answer on
exactly the shifts nobody had declared it needed. `assignment.reason` used to
hold the card's last line; it is still written on every path and still
[D8](../docs/DECISIONS.md#d8--two-reasons-both-required)'s record, and it is
one hover away — but a justification is read once, when the placement is made,
and the grid is read every day.
A flagged card says *why* on its face: a red last line names the rule and
the number that broke it ("אילוץ 12:00–20:00 · מילואים", "רק 6 ש׳ מנוחה
(נדרש 8)", "רמה חלשה · המשמרת דורשת גבוהה ומעלה" on a strong shift),
worded from the warning's `details` by `lib/warningSummary.ts`,
with `+N` for further findings and every audit sentence on the hover. A
constraint the board finds itself (`blockingConstraint`) stands in until the
audit reports the same one.

**The placement dialog ranks people, not just lists them**
(`Board/ShiftEditor.tsx`, fed by `POST /api/schedule/check`). Each
candidate shows availability, rotation and an overlap badge, and the list
filters (`Board/CandidateFilters.tsx`) by name, exit pattern, rotation group,
the shift types a person may work (`eligible_shifts`, from the roster), role,
and free / same-role-from-another-post / closing / commander / trainer /
no-overlap. The filters narrow what the check returned; they never re-check
anything. **A short shift can borrow.** Somebody the roster keeps to another
post, who holds a role this shift's own people hold and has no reason
against them except "not this post", arrives `borrowable` with the posts
they come from (`borrow_from`) and the role in common (`shared_roles`). They
sort right after the free, read in teal with a "מ־א · נהג" badge — neither
the green of this post's free people nor the amber of a real conflict — and
are placed like anyone else (the eligibility warning still shows). Moving without a mouse (touch, keyboard) is
`useMoveMode` / `useBoardKeys` — the same drop, the same confirmation.
`FilterBar` hides rows and never changes them; `CoverageBar` keeps reporting
the whole week from the overview's own audit figures, never a browser count.

Built: the workspace gate, unit setup, the management area, the operator
console and the employee areas. There is no intro interview any more; the
profile comes from the setup form.

| Surface | Purpose |
|---|---|
| Workspace gate | Pick the team, then the manager or worker door — `src/components/Workspace/`. No team creation here (D28) |
| Operator console | `/admin` — צוות משמרות זהב: every team with its counts, open (name + password)/rename/suspend/delete, the מכלולים tab (link existing teams — each with עריכה, צפייה or אורגני, a team may be in several, D56/D57 — issue the מפקד מכלול password, D43), and the system settings ("מערכת", the only place they are edited) — `src/components/Admin/` |
| Commander area | The מפקד מכלול's control room (D43, D46), built as the משמרת's own: the same sidebar, `WeekNav`/`ViewSwitch` head, tiles, `board-filters` bar (`CommanderFilters`: משמרת, shift type or whole post, soldier, "רק חוסרים" — hides, never recounts — and "לפי עמדה", a row per post, D62) and `board-card`s, every משמרת as a band with its own "סוכן" and "כניסה לניהול" — or "צפייה בלבד" for one this מכלול was given to view (D56), which is left out of the agent, the tools and the duties. The agent is the resizable drawer beside the board, opened from the guard (`CommanderChat`): a tab per משמרת, each a full `AgentChat` over `commanderChatRoutes(id)` (`useManagerChat` takes the routes), and "כל המכלול", whose sentence is routed by `POST /api/complex/route` (or to the משמרות picked under "שליחה אל") and sent to each one's agent at once; their answers and plans show as cards, each approved on its own. "סטטיסטיקות"/"שינויים" are the משמרת's own `Stats`/`ChangesPanel` (`UnitTools`, after `enterComplexTeam`); a changes pick goes to that משמרת's chat tab. "תורנויות" (`DutiesView`, `DutyForm`, `DutyTypes`, `useDuties`) is drawn on the board's grid: tiles, a filter bar (kind, משמרת, soldier, "רק פנויים"), a row per kind, each soldier a card in their מכלול colour; a kind names the מעמד values that may stand it ("מי מוסמך" in `DutyTypes`, D61), and `DutyForm` disables everyone else; "רישום תורנות שכבר נעשתה" records one that counts without blocking; "מלא בהוגנות" draws the server's proposal (dashed blue, each removable) until "אישור" (`DutySuggestionBar`); "מאזן" is `DutyBalancePanel` (D44). `CommanderNotices` tells the משמרת's own commander what changed. Inside a משמרת the board's day heads name who is on duty, and `lib/constraints.ts` paints a duty with no hours as the whole day — `src/components/Complex/` |
| Organic team | What the commander of a צוות אורגני lands on (`workspace.organic_of`, D57) in place of the management area: "החיילים שלי" (soldier × day: shifts from the מכלול's schedule, draft or published, beside leave, tasks and home days), "בקשות ותורנויות" (soldiers' requests and the duties the מכלול asks for, each approved or rejected with a reason) and "כוח אדם וחופשים" (`TeamPanel` with `organic`). No board of its own, no agent — `src/components/Organic/`. The same `SoldiersGrid` is read-only for two others (D60): the מכלול commander opens a team from the sidebar or "המשמרות" (`Complex/OrganicTeam.tsx`), and a signed-in soldier has a "הצוותים" tab (`Employee/ComplexTeams.tsx`). The team's own commander sees the rest under "שאר הצוותים"; both draw `Organic/TeamsBoard.tsx` |
| Member area | The employee's read-only surface — `MemberArea.tsx` |
| Unit setup | The structured profile form — roster, shift vocabulary, staffing, rotations, rules — and what code made of each sentence (`CompiledSources.tsx`, D32) — shown where it is written: a soldier's notes and constraints on their card, a rule's status beside the rule, and only the unit-wide policies in their own section — `src/components/ManualSetup/` |
| A מכלול's own schedule | The management area and setup over "סידור <מכלול>" (`workspace.organic_teams`, D57). People come from the organic teams, so adding, removing, importing a roster and the rotation section are gone; setup offers each soldier's shifts and each shift's "צוותים מוסמכים" — `ManualSetup/PoolFields.tsx`, `pool` on `TeamPanel`/`ChangesPanel` |
| Guide | The first-run tour, the help panel and the `/tutorial` page, narrated by the two guards — `src/components/Guide/`, `src/app/tutorial/` |
| Guards | The animated pair: entrance, waits, guide, and the agent's own face — `src/components/Crew/` |
| Management | The manager's control room — `src/components/Management/` |
| Schedule | The living grid for a period, RTL — `Management/Calendar.tsx` |
| Manager chat | **The** agent: every instruction, question and plan, optionally focused on one day; opened from the guard in the board's corner — `Management/AgentChat.tsx` |
| Change confirm | The agent's reasoning plus resulting warnings — `Management/AgentChat.tsx`, `Board/ConfirmDrop.tsx` |
| Changes tab | "שינויים" — `Management/ChangesPanel.tsx`, three actions. **החלפת משמרת**: who is out and when → covers offered in stages, each under its own heading: the same role from that shift, then the same role from another place (a shift's `purpose` when set, else the shift), then anyone else who fits; inside a stage the load spreads evenly (`placement/tiers.py`). If nobody fits cleanly, warned alternatives remain visible with the exact rest/constraint warning; the picks go to the chat as a plan (D36). The search runs only on "חיפוש מחליפים", never on its own, so two optional filters are set before it runs — "מחליף/ה מאיזו משמרת" (a shift type) and "בעל/ת תפקיד" (a role) — are sent with it (`from_shifts`, `roles`), and the server checks only those people (`placement/tiers.pool`), so a narrowed search is shorter and faster — `ReplacementPanel.tsx`, reads only; its wording is shared with the chat cards in `lib/replacement.ts` and read back by the server. **הוספת חייל** / **הוספת משמרת**: the roster's own `EmployeeForm`/`ShiftForm`, saved through `saveProfile`, after which the server fits the newcomer into every draft from today on, keeping the board (D37) |
| Import | A file in, in any shape (D42) — `Management/ImportSchedule.tsx`, opened from the board toolbar, an empty week, or the paperclip in the chat composer. Every correction (layout fields, an alternative reading, a name or shift mapping, a description for the agent) re-sends the file to be re-read; only its confirm stores |
| Preferences | What the agent remembers, all of it visible — `Management/Preferences.tsx` |
| Employee view | **Read-only** schedule — `MemberArea` renders the same `Calendar` with `readOnly` |
| Personal area | One employee's own shifts, constraint requests and swaps, and "רלוונטי לי": the published week for the shift types they may stand (`view.my_shifts`), a row per post (`RelevantShifts`, D62) — `src/components/Employee/` |
| Request inbox | The manager ruling on submissions, leave or a task with hours (`lib/requests.ts` words both) — `Management/RequestInbox.tsx`; a new one pops up live (`RequestToast.tsx`, pushed via `useLiveInbox.ts`, D29) |

## The management area

`Management/index.tsx` is where the manager lands once unit setup has saved
a profile — `workspace.profile` is the switch, since it is exactly the thing
the area needs to run on. A profile may still owe something (an older
partial one, D22), and the area says so rather than hiding it:
`ProfileGapsNotice` lists the gaps and points back to setup. The manager can
ask the agent directly — `profile_gaps` is a tool like any other, so
*"מה עוד חסר לך"* is answered from the record rather than the model's
impression.

- **One gap stops the board, and it is not a policy choice.** With no shift
  vocabulary there are no rows to build from, by hand or otherwise, because
  inventing shift names is what D9 forbids. `EmptyWeek` says that instead of
  rendering an empty grid with a disabled button.

- **Drag proposes; the dialog writes.** `Calendar` reports a drop upward and
  changes nothing itself. `ConfirmDrop` collects the manager's reason and its
  confirm button stays disabled until there is one, so the requirement is
  visible rather than enforced by a server error afterwards.
- **The manual writes call no model.** `assign` and `unassign` write one
  cell each and re-read the overview; `{ quiet: true }` still marks them, a
  leftover from the automatic briefings that are gone (the agent speaks only
  in the manager chat). The audit runs on every one of those writes, because
  it is pure arithmetic and costs nothing, so the warnings under the calendar
  stay live throughout.
- **One saved conversation, followed by a separate approval.** `AgentChat`
  and `useManagerChat` use `/api/agent/chats` for questions, changes, profile edits
  and actual generated previews. Follow-up questions and chosen replacements
  use saved transcript context. A question has no Apply button; a pending plan
  shows concrete changes, reasoning and all warnings. Displayed exceptions
  require an explicit checkbox before approval. Superseded plans cannot apply.
- **History is private to the signed manager browser identity.** The existing
  team-password login remains. New chat, history, deletion, polling and Stop are
  built into the conversation. Histories do not sync across devices without
  individual manager accounts. See [Manager chat](../docs/MANAGER_CHAT.md).
- **The conversation has its own available height.** Its transcript scrolls
  independently and its composer stays visible.
- **The manager owns the split between the agent and the board.** On desktop
  a visible grip on the divider drags it (arrows nudge, Home/End go to the
  limits, double-click or Enter resets). `Management/useChatSplit.ts` keeps it
  as a *share* of the workspace rather than pixels, so a split chosen on a
  wide monitor still means the same thing on a laptop, and keeps each side
  above a pixel floor (agent 340, board 320). Remembered per browser, like
  the shift-row order; nothing is written to the server. The X at the end
  of the drawer's tab row closes the agent outright, and the board takes the
  full width back — full-size cards, roles and the week rail return.
- **Export downloads; it does not navigate.** `downloadSchedule` fetches the
  binary with the session cookie and triggers the browser's own download from
  an object URL, so a failure surfaces as a Hebrew error rather than a blank
  tab ([D17](../docs/DECISIONS.md#d17--a-schedule-leaves-as-a-file-a-message-is-something-the-agent-writes)).
  It is the one management action that does *not* go through `run()` — a
  download changes nothing for a refetch to react to.
- **A build can start on any day and end on any day.** "בנייה מכאן" on a
  day's column head, and "בנייה מיום … עד שבת" on the card of an unbuilt
  week, open the one build dialog (`Board/GenerateDialog.tsx`) on that day
  through Saturday; both ends stay editable and "עד שבת" is a shortcut, not
  a limit. Inside a draft that exists it is `generateScheduleRange`: only
  those days are solved, what was generated on them is replaced, and
  what the manager placed is kept and filled around (D18) — the dialog counts
  both before the click, and takes no list of required shifts because the
  board behind it already is one. "שמירה על השיבוץ הקיים" sends
  `keep_existing`: the built rows stay where they fit and only what a new
  soldier or shift needs moves (D37). It starts ticked (D53): a rebuild
  keeps the week's shape unless the manager unticks it. The run is bounded by the period: a build
  is one job on one period. On a week with nothing stored, the period is
  still opened as **whole weeks** (`inWholeWeeks`) with the run sent beside
  it as `build_from`/`build_through`. The board finds a week by its Sunday,
  so a period beginning on a Wednesday would be stored and never drawn; the
  days outside the run open empty instead.
  The dialog also narrows a build by shift type: "כל המשמרות" or one or
  more "רק <משמרת>" buttons, named from setup. Only the chosen shifts are
  built (`shifts` on both calls); the others on those days stay as they are.
- **Building a period does not lock the area.** `generate` and its two
  siblings report through `state.generating`, never through `state.busy`:
  a build is a background job — seconds per four-week span for the solver
  (D34), longer when its sentences are translated by a slow model — and
  routing it through the helper the board's own controls wait on left the
  manager unable to place a shift, or reach the stop button, until it
  finished. While a build runs the board is fully writable (D18), and a cell
  filled in by hand becomes a pin the solver fills around.
- **The poll ends, and says why.** `resumeScheduleGeneration` reads
  `/{id}/progress` rather than the whole period, backs off while a span is
  in flight, and re-fetches the grid only when one lands. It watches the
  job's `heartbeat`: one that stops means the job lost its worker, and the
  poller re-POSTs `/run` to adopt it. Everything else is the manager's call —
  "עצירת היצירה" stops the wait *and* the job, keeping every finished span:
  the browser is the only participant that knows whether anyone is still
  waiting.
- **Every hand-write names the period it happened on.** `assign`, `unassign`
  and `move` all send `schedule_id`, taken from the week the board is
  actually rendering. Without it the server resolves "the period covering
  today", so the moment the manager paged to another week every placement,
  drag and removal was refused — while `check`, the one call that always sent
  the id, had just told them the cell was fine. `focusPeriod` reports the
  same period upward so the agent's proposals, answers and simulations are
  about the week on screen rather than about today's.
- **The banner counts days and says what the build is doing.** The counter
  is in dates however many spans the job has, and `generation.activity` is
  the worker's current step. What a build could not honour — a seat nobody
  could legally fill, a sentence that did not translate — arrives in its
  notes, not as an error (D34).
- **A failed build says why.** The span's `error` is rendered in the banner.
  It is usually the one thing the manager can act on — a pin that breaks a
  hard constraint, or the database being unreachable — not something retry
  fixes.
- **Everything re-reads after a write.** `useManagement` refetches the overview
  rather than patching locally: the schedule, its warnings, the constraints and
  the log all move together, and a locally patched grid beside a stale audit is
  worse than a brief spinner.
- **One agent surface.** The manager chat is the only place the agent takes
  instructions. The board's per-day "סוכן ליום" button opens the chat focused
  on that date (sent as `focus_date`) rather than a separate dialog; a plan
  for that day rebuilds only that day. There are no automatic briefings,
  answer cards or simulation panels beside it.
- **Questions and actions share one composer.** Message requests prepare answers
  or plans and never perform domain writes. Only the separate Apply endpoint
  commits the stored plan, with snapshot checks and an atomic transaction.
  The legacy `POST /api/schedule/propose` and `/apply` remain for other
  callers; `/ask`, `/simulate`, `/tool` and `/brief` are gone.
- **Deleting an employee is a departure, not an erasure.** The roster card's
  "הוצאה מהסגל" opens `ConfirmDeparture`, which counts first
  (`/api/schedule/departure/preview`, writes nothing): how many shifts from
  the chosen date on will be vacated, and which published weeks return to
  draft. Confirming sets `inactive_from` and vacates those shifts, each one
  logged — the chat's `retire` plan without the model. The name stays in the
  profile because it is the key history, identity and colour hang on
  (`keep_existing_names` refuses a removal outright). The person moves to
  "עובדים שסיימו", where "החזרה לסגל" clears the date; vacated shifts stay
  vacated.
- **Switching a soldier off is not a departure** (D49). The switch on each
  roster card (and "דולק/ת בשיבוץ" in setup) saves `on_duty` through
  `saveProfile`. Off keeps the person listed — dimmed, not draggable, out of
  the replacement tab — and out of every build; the server vacates their
  draft shifts from today and refits. On again fits them in like a new
  soldier.
- **Every stored preference is on screen.** `Preferences` lists suggested,
  active and archived rows and lets the manager reword, approve, archive or
  delete any of them — a preference they cannot see is a rule they never
  agreed to (D21).
- **The stats panel counts shifts, and its filter asks the server.**
  `Stats` reports load per person in shifts — how many, how many of them
  nights, and the person's rotation in the words a board card uses — plus
  the number of conflicts (audit findings at `warning` severity, the board
  tile's own cut). Hours are weighted, so they stay in the hover and are no
  longer what the chart is drawn in. `StatsFilter` narrows all of it to a
  day, a week, a calendar month, a chosen range, or one person; unfiltered
  it renders the overview's own `stats`, and any other choice is
  `GET /api/schedule/stats` (`useStats`). Never a `.filter()` over the rows
  on screen: those are one period, a month is several, and a second count
  in the browser is how a tile comes to disagree with the warning under it.
  Coverage is hidden for one person — a seat belongs to the slot.
- **Constraints show their source.** `source` says whether the manager decided
  it, the agent recorded it, or it came from the employee — an approved
  submission is stored as `employee_reported`, keeping "Dana said she cannot
  do Thursdays" distinct from "the manager decided Dana is off Thursdays"
  (D13/D14).
- **Approving is one click; rejecting requires a reason.** `RequestInbox`
  keeps the reject button disabled until there is one, mirroring `ConfirmDrop`
  — the requirement is visible rather than arriving as a server error.

## Workspaces

`src/components/Workspace/index.tsx` picks the surface from the role the
server reported: no session → the login gate, `member` → `MemberArea` (with a
door into the personal area), `employee` → the personal area, `boss` → unit
setup (`ManualSetup`) until the workplace has a profile, then the management
area. `workspace.profile` is what switches those last two; the sliders icon
reopens setup over an existing profile, and a save there applies to the next
build — except a new soldier or shift, which is absorbed into the drafts
ahead of today with as few moves as possible (D37). The management area
picks the refit up as a running build on mount; `saveProfile` watches the
one on screen and names any published week it left alone.

- **A lost session returns to the gate, once.** A GET refused with 401
  calls `onSessionLost` (`services/api.ts`); `useWorkspace` re-asks `/me`
  and only on its own 401 drops to the login gate, which unmounts every
  poller — otherwise they kept asking every few seconds after the cookie
  died (a restart without a fixed session secret, a suspended team).
- **The session is an HttpOnly cookie**, so this code cannot read it. "Am I
  logged in?" is answered by `GET /api/workspace/me`, never by local state
  that could disagree with the cookie the browser actually holds.
- **`undefined` and `null` are different workspace states.** `undefined` is
  "not asked yet" and `null` is "no session" — rendering the login screen
  during the first check would flash it at a boss who is already signed in.
- **Every request sends `credentials: "same-origin"`.** Without it the browser
  withholds the cookie and every guarded route answers 401 while the user is
  plainly logged in.
- **The front door asks for the team, then manager or worker**
  (`Login.tsx`, [D25](../docs/DECISIONS.md)). The worker door takes a
  *typed* name and a passcode and only signs in to a name already claimed;
  claiming still goes through the share link's `IdentityGate`. Do not put a
  roster picker here: this page is public, and a picker would publish every
  team's names.
- **Teams are opened at `/admin`, not here** ([D28](../docs/DECISIONS.md)).
  The gate says so and links to the console. The console has its own
  HttpOnly cookie, so an operator can also be signed in to a team in the same
  browser; `useAdmin` asks `/api/admin/me` for the same reason `useWorkspace`
  asks `/me`. Its "מערכת" tab renders `SystemSettings`, which unlocks on the
  operator session with no settings password. Opening a team asks for a name
  and a password only — headcount is the manager's — and that password is
  shown once on the hand-over card and never again.
- **The member share link is `/team/<token>`.** `MemberEntry` exchanges the
  token for a cookie and then `replaceState`s it out of the URL, so the
  credential stops travelling in the address bar and the back stack.
- **A מכלול commander has a cookie of their own** (`pakash_commander`, D43).
  `useWorkspace` asks `/api/complex/me` beside `/api/workspace/me`: with no
  team session and a commander session the gate renders `CommanderArea`;
  entering a משמרת hands back an ordinary boss session marked `commander`,
  so `BossSurface` renders as for its own commander, under `CommanderBar`.
  On screen a team inside a מכלול is a **משמרת** and its manager a **מפקד/ת
  משמרת**; the login door says so.
- **This routing is not the access control.** The backend guards every route
  independently; a visitor who forced past the component still gets a 401.

## RTL is not a theme

`dir="rtl"`, Hebrew copy, and a grid that reads right-to-left like the source
files. Hebrew is also *data* — shift names, weekdays, and availability markers all
arrive in Hebrew from the backend ([FILE_FORMATS.md](../docs/FILE_FORMATS.md)).
Never assume a Latin-script fallback.

## Audit warnings

Warnings render as **non-blocking inline banners** on the schedule. They never
gate a save, never block confirmation, and never present as errors. A schedule
with warnings is a valid schedule the boss may knowingly accept
([D3](../docs/DECISIONS.md#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34)).
A hard rule on a hand placement (hard unavailability, a hard sequence rule,
the same day booked twice, a monthly cap) is not a gate either: the check
marks it `blocking` and says so, the confirm button stays live, and the
server's refusal arrives as `RuleBlockedError` (409, `overridable`), which
opens `Board/RuleBlockDialog` instead of an error. "לשבץ בכל זאת" resends
with `override: true`; the change log records the overruled rule and the
audit keeps the warning on the card. An overlapping operational duty is
different: it is occupied time, and the server refuses it with or without
`override`.

Refusals and failures are never a line above the board. `ErrorToast` floats
them at the bottom of the screen (`.system-toast`), leaves on its own and
holds while hovered or focused.

## Rules

- **`MemberArea` exposes no mutation.** The share link carries no identity
  (D10), so there is nothing to scope a personal view by and nobody to
  attribute a submission to — that is the decision, not an unfinished screen.
- **The personal area leads with what changed.** `ChangeAlert` renders only
  when something moved since this person last acknowledged, and pressing
  "ראיתי" is what marks it read
  ([D16](../docs/DECISIONS.md#d16--an-employee-is-told-what-changed-and-acknowledging-is-what-marks-it-read)).
  `is_new` is computed server-side against their own acknowledgement — local
  state could disagree with the server and would reset on every device. A
  failed acknowledge leaves the badge standing, which is the safe direction:
  an unread change shown twice costs nothing, one silently cleared costs the
  feature.
- **The personal area (`Employee/`) mutates nothing but its own requests**
  ([D14](../docs/DECISIONS.md)). It renders the same `readOnly` `Calendar`
  with no `onDrop`. Submitting a constraint creates a **pending request** and
  the copy says so — an employee who believes a submitted constraint is
  already in force is the failure mode this feature would otherwise create.
- **The employee sees no team charts** (D27). Hours per colleague are the
  manager's stats. The employee assistant chat is gone; a swap is offered
  only through the swap form ("בקשות והחלפות", `proposeSwap`), and its card
  says the colleague and the manager still have to agree. The full-board
  tab there widens to the whole window.
- A change is two-step: proposal, then confirmation. Never auto-confirm it.
- The agent's reasoning is shown before the boss confirms — it is the point, not a
  detail to hide behind a disclosure triangle ([D8](../docs/DECISIONS.md#d8--two-reasons-both-required)).
- Shift names come from the API. No hardcoded Hebrew shift labels.
