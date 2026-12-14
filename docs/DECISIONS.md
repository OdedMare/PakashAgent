# Design decisions

Settled in a design interview with the boss (the product owner). Each entry
records the decision **and why**, because several are counterintuitive and one is
a deliberate tradeoff that looks like a bug if you find it cold.

Read this before changing architecture. If you disagree with one, the reasoning
is here to argue against — don't silently reverse it.

---

## D1 — Rules are hard or soft

Hard rules must hold. Soft rules are optimized toward. The intro interview tags
each rule as it collects it.

## D2 — Rules stay natural language

There is **no structured rule vocabulary**, no rule-type enum, no rule builder
UI. The boss's own sentences are kept and passed to the model as context.

*Why:* This was originally going to be a typed rule engine. D3 removed the need —
if code isn't enforcing rules, code doesn't need to represent them. Follows from
D3; don't reintroduce structured rules without revisiting that.

## D3 — The agent decides; code only audits ⚠️ *(amended by D31; assignment superseded by D34)*

**The most important decision here.**

The agent makes every scheduling decision and explains it in natural language.
A pure-Python checker (`bl/audit.py`) recomputes the *countable* facts — hours per
person, consecutive shifts, double-booking, availability conflicts, unfilled
slots — and returns **warnings**.

The audit **never blocks, never rewrites, never rejects**. It reports.

*Why:* The boss wanted a "pure agent" product, not a constraint solver wearing a
chat interface. The audit exists because arithmetic over a roster is the one
thing an LLM reliably gets subtly wrong, and a wrong answer there looks exactly
like a right one — a confident schedule with someone on their 6th shift. Nothing
throws; a person just doesn't show up. So code checks the arithmetic, and the
agent keeps the judgment.

**⚠️ Accepted tension with D1:** D1 calls hard rules inviolable, but the audit is
advisory. So "hard" means *a strong instruction to the model plus a loud warning
when broken* — **not a gate**. The boss was told this explicitly and chose it.
Do not "fix" it by making the audit blocking.

## D4 — Living schedule, not versioned

One current schedule per period, edited in place, plus an **append-only change
log** (what changed, the boss's reason, when).

*Why:* The real questions are "who works tonight" and "why did Yossi get moved."
Neither needs snapshots. Full versioning — version tables, diff UI, rollback
semantics — is real work for a need that hasn't appeared. The change log answers
the second question and is where D8's reason is stored.

## D5 — Employees are read-only

The boss is the sole actor. Employees view the schedule; they do not sign, accept,
decline, or submit availability through the app.

*Why:* Considered and rejected: employee consent as a finalization gate. It lets
one unresponsive person hold a schedule hostage and needs deadlines, escalation,
and boss override — contradicting "only the boss confirms."

**⚠️ Superseded in part by [D14](#d14--employees-get-real-identities-and-may-submit-constraints-️-reverses-d5-amends-d10).**
Employees now have identities and may *submit constraint requests*. The
reasoning above still holds where it was actually about blocking — no
submission gates a schedule. Read D14 before acting on this entry.

## D6 — The boss can author *or* generate

Both. The boss may hand over a finished schedule (typically an import) or ask the
agent to build one. Both paths produce the same representation.

*Why:* This is why import is a first-class path rather than a convenience. The
agent must be able to reason about a schedule it did not author.

## D7 — Import infers layout, boss confirms

> **Revived by [D42](#d42--import-is-back-a-sheets-shape-is-data-found-by-code-the-model-or-the-manager-revives-d7).**
> Importing was removed for a while and is back, with the layout as data
> rather than a reader per shape. What is below still holds: no template,
> and nothing is stored before the manager confirms.

No fixed template. The agent reads whatever it's given, infers the structure, and
shows its interpretation for confirmation before committing anything.

*Why:* A template fails on the first file that predates the app — which is
exactly the "past shifts" case. See [`FILE_FORMATS.md`](FILE_FORMATS.md); the two
real samples are structurally different from each other, which settles it.

## D8 — Two reasons, both required

- **The boss's reason** — why the change is happening ("sick", "vacation"). The
  agent asks if it wasn't volunteered. Recorded in the change log against the
  employee.
- **The agent's reason** — why it chose this replacement. Shown at confirmation
  time.

*Why:* Different jobs. The boss's reason is a record that can't be reconstructed
later — it's what makes "how many sick days has Dana taken" answerable. The
agent's reason is a check *before* the change lands: under D3 the agent's judgment
is final, so seeing "I picked Yossi because he's at 22 hours and Ron is at 31" is
the boss's chance to catch a bad call cheaply.

## D9 — Shift vocabulary is per-workplace

Shift names are **not hardcoded**. The intro interview collects them: the names,
their times, and whether any are on-call.

*Why:* The two real sample files already disagree — one has 2 shifts
(בוקר/צהריים), the other has 3 (בוקר/צהריים/כונן לילה). Hardcoding would mean
shipping a guessed union. Matching sheet headers against a vocabulary the boss
declared is both more correct and easier than open-ended inference.

**Note:** `כונן לילה` is *on-call* night, not a regular night shift. The interview
must ask how on-call counts toward hours and fairness, because `audit.py` needs to
weight it.

---

## D10 — One workspace per team; the boss holds a password, members hold a link

Each team gets a separate workspace. Every row that belongs to a workplace
carries `team_id`, and every read filters on it.

The two sides authenticate differently, on purpose:

- **The boss** picks a password when the workspace is created. It is what
  authorizes authoring — the interview, the settings, and later the schedule.
  *(Amended by [D28](#d28--teams-are-opened-by-צוות-משמרות-זהב-not-by-whoever-reaches-the-login-page-️-amends-d10):
  the operator, צוות משמרות זהב, now opens the workspace and sets the first
  password; the boss can change it from then on.)*
- **Members** get an unguessable share link (`/team/<token>`) and no account at
  all. Following it grants a read-only session.

*Why the asymmetry:* it falls out of [D5](#d5--employees-are-read-only). Members
never write, so they never need an identity — only proof they were invited.
Giving them accounts would mean signup, password reset, and invitations by
email: a large amount of machinery in service of a side of the product that,
by decision, does nothing but read.

*Consequences worth knowing:*

- **A share link is a bearer credential.** Anyone holding it sees the roster.
  Rotation (`POST /api/workspace/member-link/rotate`) is the only revocation,
  and it revokes for *everyone* — that is what leaves the team.
- **There is no per-member identity**, so "who looked at the schedule" is not
  answerable and "Dana's personal view" is not expressible. If either is ever
  wanted, that is the point to revisit this and give members real accounts.
- **Settings stay process-wide**, not per-team: they hold the database
  credentials and the model key. They are guarded as boss-only, but one
  workspace's boss editing them still moves the ground under every other
  workspace. Per-team model settings would mean making the runtime store
  per-team, which has not been done.
- **`session_secret` must be set in a real deployment.** Unset, each worker
  generates its own and rejects the others' cookies.

## D11 — The audit was built before anything trusted it *(resolved)*

Workspaces were built ahead of [`BUILD_ORDER.md`](BUILD_ORDER.md) step 3 at the
boss's request. The ordering note held: `bl/audit.py` and its table-driven tests
landed **before** the scheduler and the changes loop, so nothing downstream was
built on top of an audit that did not exist.

*Kept as a record.* The reason it mattered is worth remembering — `audit.py` is
the one module whose correctness everything else assumes, and it is the easiest
thing in the codebase to get exactly right. The importer, still unbuilt, is the
last thing that will lean on it.

---

## D12 — Dragging a shift is a *proposal*, not an edit

The management calendar lets the manager drag an assignment to another slot.
The drop **does not write**. It opens a confirmation that collects the
manager's reason, and only that dialog applies the move.

*Why:* [D3](#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34) says changes happen by
talking, and [D8](#d8--two-reasons-both-required) requires two reasons on
every change. A drag that wrote directly would satisfy neither — the
`change_log` would gain a row nobody could account for, which is the one
thing the log exists to prevent. Routing the gesture through the same
propose-then-confirm path as a typed sentence keeps the direct-manipulation
feel without reversing either decision. The drag is a faster way to *say what
you want*, not a way around saying why.

The move is stored with the manager's reason and an agent reason that says
plainly that the manager moved it — rather than manufacturing a judgment the
agent did not make.

## D13 — Constraints are recorded by the manager, with their source marked

The management area lets the **manager and the agent** record availability
constraints. Employees still do not enter anything themselves.

`availability.source` is one of `manager`, `agent`, `employee_reported`, or
`interview`. It records **where the information came from, not who typed it**.
`employee_reported` means the manager wrote down what someone told them out
of band.

*Why:* the product wants "the agent can set constraints for employees, and
see the ones they raised themselves". The second half cannot mean employees
writing to the app: [D5](#d5--employees-are-read-only) makes them read-only
and [D10](#d10--one-workspace-per-team-the-boss-holds-a-password-members-hold-a-link)
gives them no identity at all, so there is nobody to attribute a submission
to and no way to authenticate one. Marking provenance answers the real need —
"Dana said she cannot do Thursdays" is preserved as a distinct fact from "the
manager decided Dana is off Thursdays" — without inventing employee accounts.

If per-employee submission is ever genuinely wanted, that is the point to
revisit D5 and D10 together and give members real identities. Do not bolt an
unauthenticated form onto the share link.

**That happened — see [D14](#d14--employees-get-real-identities-and-may-submit-constraints-️-reverses-d5-amends-d10).**
The condition holds: identities are real, and the submission path is
authenticated rather than bolted onto the share link. `source` keeps the
meaning defined here — an approved employee submission is written as
`employee_reported`.

---

## D14 — Employees get real identities and may submit constraints ⚠️ *(reverses D5, amends D10)*

**This reverses [D5](#d5--employees-are-read-only) and amends [D10](#d10--one-workspace-per-team-the-boss-holds-a-password-members-hold-a-link). Both were opened deliberately, together, at the boss's request.**

An employee now has an identity in their workspace and a personal area: their
own hours, their own shifts, their own warnings, and a form that **submits a
constraint for the manager's approval**. [D13](#d13--constraints-are-recorded-by-the-manager-with-their-source-marked)
anticipated exactly this and named the condition — *"if per-employee
submission is ever genuinely wanted, that is the point to revisit D5 and D10
together and give members real identities."* That is what this is. The
condition D13 attached still binds: this is a real identity, **not** an
unauthenticated form bolted onto the share link.

**What is now true:**

- **Employees have identities.** A member claims a name from the workplace
  profile and sets a personal passcode. `employee_identities` maps a claimed
  name to a credential within one team.
- **Employees write, in exactly one way.** They submit *constraint requests*.
  They still do not assign, move, accept, decline, or edit a schedule. The
  write surface is one table, `constraint_requests`, and nothing else.
- **A submission is a request, not a constraint.** It lands as `pending` and
  changes nothing. Only the manager's approval writes an `availability` row
  — with `source='employee_reported'`, which is the value D13 already
  defined for this exact fact.

**What is deliberately unchanged:**

- **The share link still works, still grants read-only.** Claiming a name is
  an *upgrade* on top of it, not a replacement. A team that does not want
  identities keeps the D10 behaviour untouched, and the roster view for an
  unclaimed visitor is what it was.
- **The audit stays advisory.** A pending request is not a constraint and is
  invisible to `audit.py` until approved. Approving one is what makes it
  countable — which keeps [D3](#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34)
  intact rather than letting a submission silently change the arithmetic.
- **The manager remains the sole decider.** Approval is a manager action, and
  a rejection carries the manager's reason.

*Why the reversal was accepted:* D5's stated cost was that employee consent
as a *finalization gate* lets one unresponsive person hold a schedule
hostage. That reasoning is about **blocking**, and it survives — nothing here
blocks. A pending request does not delay publishing, does not gate a change,
and expires into irrelevance if ignored. What D5 also cost, which was not
priced at the time, is that every constraint had to route through the
manager's memory: "Dana said she cannot do Thursdays" was only in the app if
the manager remembered to type it. That is the failure this fixes.

*Why identity could not be avoided:* "the hours **he** worked" is not
expressible under D10. The share link is one bearer token for the whole team,
so every visitor is indistinguishable from every other — there is no "he" to
filter on. A personal view requires knowing who is looking. This is the
consequence D10 flagged in its own text.

**⚠️ The share link remains a bearer credential.** Claiming a name requires
holding it, so anyone with the link can attempt to claim any *unclaimed*
name. A claimed name is protected by its passcode. Rotating the link does not
release claims — `POST /api/workspace/identity/release` is what a manager
uses when someone leaves.

---

## D15 — The agent speaks first, but still never writes

> **Removed.** The automatic briefings (`bl/briefing.py`,
> `Management/Briefing.tsx`) and the `/brief` route are gone; the agent
> speaks only in the manager chat, when spoken to. Kept as the record of
> what was decided at the time.

The agent no longer waits to be addressed. It reads the current state on its
own and **opens the conversation**: when the manager enters the management
area, after anything changes, before a period is published, and periodically
while the room is left open.

What it produces is a **briefing** — a headline, up to four observations, and
for each one a *suggestion*: the sentence the manager could send to act on it.

**A suggestion is text, not an action.** Clicking one types it into the
composer. The manager still sends it, the agent still proposes, and the
manager still confirms with their reason. There is no field in a briefing
that `apply` can read, and `bl/briefing.py` returns exactly three keys —
`headline`, `items`, `quiet` — so there is nothing an operation could hide in.

*Why this shape and not autonomy:* "be proactive" reads like a request for an
agent that acts. Acting would reverse three decisions at once —
[D3](#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34) (the manager decides what
lands), [D8](#d8--two-reasons-both-required) (every change carries the
manager's reason, which only they can supply), and
[D12](#d12--dragging-a-shift-is-a-proposal-not-an-edit) (even a *drag* is only
a proposal). The gap those protect is not friction, it is the product. What
was actually missing was different: the agent had nothing to say until spoken
to, so noticing anything required the manager to think to ask. Initiating the
conversation fixes that and costs none of it.

**The arithmetic does not move.** `warnings` and `fairness` are computed by
`bl/audit.py` and handed to the model as facts to reason about. It is asked
what the numbers *mean together* — the part code cannot do — and never to
count anything. Speaking first does not change which side of D3 does
arithmetic.

**Silence is a supported answer.** `quiet` is the common case by design, and
it is decided in code from whether there are items rather than taken from the
model's own label. An agent that finds something urgent every time gets tuned
out, and being tuned out is the only real failure mode for something that
speaks unprompted.

**A briefing never fails loudly.** It is decoration on a screen that must
render regardless, so a model that is down or slow returns quiet rather than
an error. `POST /api/schedule/brief` is boss-only, like every other agent
route: a briefing reads drafts, pending requests, and other people's stated
reasons.

---

## D16 — An employee is told what changed, and acknowledging is what marks it read

The personal area leads with **what moved since this person last looked**: a
count, a banner, and the affected rows marked in their own change list.

`employee_identities.acknowledged_at` is what "last looked" means, and it is
deliberately **not** `last_seen_at`. That column advances on every login, so
by the time the personal area renders it is already *now* and nothing could
ever be new against it. `acknowledged_at` moves only when the employee says
they have read what they were shown — `POST /api/employee/acknowledge`.

*Why this was the gap:* the change log already recorded every move and its
reason ([D4](#d4--living-schedule-not-versioned),
[D8](#d8--two-reasons-both-required)), and
[D14](#d14--employees-get-real-identities-and-may-submit-constraints-️-reverses-d5-amends-d10)
already gave each employee a personal view of it. What was missing was the
smallest part: nothing said *this is new*. A manager could move someone's
shift, record the reason, publish, and the person would find out by noticing
a difference in a grid — or not at all. The data was all there; only the mark
was missing.

**A NULL acknowledgement means everything is new, not nothing.** Somebody who
has never opened the screen has by definition not seen the moves that concern
them, and defaulting the other way would swallow precisely the first
notification worth sending.

**It is a mark, not a message.** Nothing is sent anywhere: no email, no push,
no employee contact details. That would need a delivery channel and addresses
the product does not hold, and it is a separate decision from this one. This
is the app telling someone what changed while they are looking at it.

**It changes nothing about who decides.** An acknowledgement is not consent,
not an acceptance, and gates nothing —
[D5](#d5--employees-are-read-only)'s real cost was blocking, and nothing here
blocks. The manager publishes whether or not anyone has read anything.

**It settles only the caller.** The employee comes off the signed session
cookie, exactly as every other personal read does, so one person clearing
their own badge can never clear a colleague's.

---

## D17 — A schedule leaves as a file; a message is something the agent writes

Two different things people meant by "share the schedule", answered
differently on purpose.

**The file is Excel, and its layout is not a preference.** `GET
/api/schedule/export/{id}` serves the period as `.xlsx` laid out shift-major
with dates across the top — the shape of Sample A in
[`FILE_FORMATS.md`](FILE_FORMATS.md). That is the layout
[the importer](BUILD_ORDER.md) is being built to read, so a week can leave,
be edited in Excel, and come back. Inventing a prettier layout would produce
a file this product cannot read, which is a strange thing for the product to
emit.

`bl/export.py` is pure functions over a stored schedule: no model call, no
repository, nothing decided. It re-presents what the manager already
confirmed, which is what makes it safe for this to be the one output nobody
reviews before it is sent.

**The message is the agent's job.** Posting the week to a group chat is
*writing*, and writing in this product is what the agent does — the manager
asks for it in the conversation they are already having, and can ask for a
different one ("רק הסופ״ש", "רק מה שהשתנה"). A fixed template in code would
be a second voice saying the same thing worse, and it would answer only the
one phrasing somebody anticipated.

The change agent returns it as `reply` with **no operations**, because
nothing is changing — and `needs_reason` stays false for the same reason,
since there is no change to explain the reason for.

**Nothing is sent anywhere.** The product has no channel to the team beyond
the share link, holds no employee contact details, and neither half of this
delivers anything. The manager copies the message wherever it goes. Adding a
real delivery channel is a separate decision with its own consequences —
addresses, consent, and a schedule that can reach people who have not opened
the app.

**Export is boss-only.** A member already reads the published roster through
the share link; a file is a copy that leaves the app entirely, and handing
that out is the manager's call. The unaudited schedule is exported
deliberately: warnings are advice to the manager about the roster, not part
of the roster people read.

---

---

## D18 — The boss can place a shift without the agent ⚠️ *(completes D6)*

[D6](#d6--the-boss-can-author-or-generate) has always said the boss may
**author or generate**. Only the generating half was ever built: every path
that put a person on a slot ran through the model, so "author" meant
importing a file that did not exist yet. This is the authoring half.

**What is now true:**

- **A period can be opened empty.** `POST /api/schedule/blank` builds the
  slot grid and stores it as a draft with nobody on it. It calls **no
  model**: `build_slots()` was always pure Python, because which dates fall
  in a period and which shifts run on them is arithmetic.
- **A cell can be filled by hand.** `POST /api/schedule/assign` writes one
  assignment immediately. `POST /api/schedule/unassign` clears one.
- **`assignments.source` records where a row came from** — `agent`,
  `manager`, or `imported`. This is `availability.source`
  ([D13](#d13--constraints-are-recorded-by-the-manager-with-their-source-marked))
  applied to the other table and means the same thing: **where the
  information came from, not who typed it**. It defaults to `agent`, so every
  row written before this decision keeps the meaning it was written with.

**⚠️ Assigning writes immediately; this does not reverse [D12](#d12--dragging-a-shift-is-a-proposal-not-an-edit).**
A drag *moves somebody who is already placed* — it takes a shift away from
one person and hands it to another, and that is a change somebody is owed an
account of, which is what the confirmation dialog collects. Filling an empty
cell takes nothing away from anybody. There is no one for a reason to be owed
to, and requiring one per cell would make authoring a week by hand cost a
dialog per shift — which is the same as not building this at all. Removing
somebody *is* a change in D12's sense, and the UI asks; it is recorded when
given rather than enforced, because a cell cleared seconds after being filled
by mistake is a correction, not a decision.

**D8 is answered, not relaxed.** `assignments.reason` stays `NOT NULL` and
all three enforcement points stay. A hand-placed row carries the manager's
own sentence, or — when they gave none — a plain statement that a person
placed it. That is the same honesty `_moved_from` already applies to a
dragged shift: say what happened rather than manufacture a judgment the agent
never made.

**The audit does not move.** `bl/audit.py` runs on a hand-built week exactly
as it runs on a generated one, and it still only warns
([D3](#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34)). This is the *cheap* half of
the product — pure arithmetic, no model — so a manually built schedule is
fully checked even though nothing about it was generated.

**The agent is not in this loop, and that is the point.** A model call per
placed cell would make building a week by hand the most expensive thing in
the product, on a deployment whose model is small and rate-limited. The
manual writes are deliberately *quiet*: they skip the briefing that normally
follows a write. The agent catches up on the next ordinary write, on
publish, or when the manager asks — and
[D15](#d15--the-agent-speaks-first-but-still-never-writes) is untouched,
since a briefing was never something a write was required to trigger.

**The interview is still required.** Skipping the agent is not skipping the
profile: without the declared shift vocabulary there is no grid to build, and
inventing one is exactly the hardcoding
[D9](#d9--shift-vocabulary-is-per-workplace) forbids.

**⚠️ Narrowed by [D22](#d22--the-interview-can-be-ended-early-and-the-profile-says-what-it-owes-️-amends-d18):**
the interview may now be *ended early*, and a partial profile is enough to
open the board. What survives unchanged is the sentence above it — a profile
with no shift vocabulary still yields no grid, by hand or otherwise, and D22
says so on screen rather than working around it.

## D19 — The agent answers with tools; asking and changing stay separate

Multi-step questions — *"מי יכול להחליף את יוסי בסופ״ש"*, *"מה חסר לפני
פרסום"* — are answered by the model **choosing named tools**, each of which
is answered in pure Python. `bl/tools.py` holds six read-only operations
(`read_period`, `employee_state`, `coverage_gaps`, `validate_placement`,
`find_replacements`, `publish_readiness`); `bl/planner.py` runs the loop.

**Asking is a different act from requesting a change**, and they are
different endpoints, different response types, and different cards on the
screen. `POST /api/schedule/ask` returns an *answer* and **carries no
operations at all** — the same property a briefing has
([D15](#d15--the-agent-speaks-first-but-still-never-writes)), so there is
nothing an `apply` could read out of one. A question whose answer implies a
change comes back with `needs_confirmation`, and the manager acts on it
through the unchanged propose-then-confirm path.

*Why tools rather than a bigger prompt:* `ChangeAgent` hands the model the
whole period and asks for operations, which works for a single absence and
stops working the moment a question needs four countable things resolved in
order. Each of those is what
[D3](#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34) already assigns to code —
arithmetic over a roster is what a model gets subtly wrong in a way that
reads exactly like getting it right. Naming the questions moves each one to
the side of the line D3 already drew, rather than drawing a new one.

**The agent may not claim a placement is valid unless a tool said so.** This
is the one genuinely new guarantee. `find_replacements` re-validates every
candidate through `bl/placement.py` and keeps only those that introduce no
warning, so an option offered as a way out of a problem has been checked
against the same arithmetic that would complain about it.

**⚠️ This does not make the audit a gate, and must not be read as one.**
`validate_placement` returns `blocking: False` like everything else, and
`publish_readiness` returns a `ready` flag that is *descriptive* — nothing
branches on it before a publish, and the publish button stays live over
every warning. What changed is that the agent can no longer *assert*
validity it did not check; the manager's authority to overrule the check is
exactly what it was (D1/D3).

## D20 — A simulation is not a proposal

`POST /api/schedule/simulate` answers *"מה יקרה אם…"* with an impact report:
the warnings a change would introduce and resolve, how coverage and hours
would move, and every person affected — including the one a change takes a
shift *away* from. It persists nothing, and `bl/simulate.py` is handed **no
repository**, so that is a property of the wiring rather than a rule
somebody has to remember — the same shape `bl/changes.py` and
`bl/importer.py` already have.

*Why not just use `propose()`:* proposing already audits a hypothetical, but
it does so as a footnote to a change the manager is being asked to accept. A
manager thinking out loud has not asked for a commitment, and answering them
with a confirm button answers a question they did not ask. The two are
deliberately different shapes in the API and visually distinct on screen —
a simulation renders dashed and in its own colour, because a simulation that
looked like a proposal would be one.

**Approving a simulation is an ordinary `apply()` with the manager's
reason.** There is no dedicated endpoint for it and there must not be: a
second write path is precisely how a confirmation step gets routed around
([D8](#d8--two-reasons-both-required),
[D12](#d12--dragging-a-shift-is-a-proposal-not-an-edit)).

## D21 — The agent remembers preferences, and every one of them is visible

`agent_preferences` stores standing operational context in the manager's own
words — *"עדיף לשאול את יוסי לפני רון לסופ״ש"*, *"מאיה מעדיפה בקרים"*.
Scoped to one team like everything else (D10), with `subject` narrowing it to
one employee or shift.

These are **not rules** — rules are the boss's sentences on the profile and
stay natural language ([D2](#d2--rules-stay-natural-language)) — and **not
constraints**, which are what `bl/audit.py` counts. A preference is context
the agent reads before it proposes, and it **never authorises a write**: it
reaches the model as reported speech, and the confirmation step is unchanged
by anything in the table.

**A single decision does not become a standing rule by having been made.** A
preference the agent proposes lands as `suggested` and is inert — `ask()`
reads only `active` rows — until the manager approves it. That is the line
[D14](#d14--employees-get-real-identities-and-may-submit-constraints-️-reverses-d5-amends-d10)
draws between a request and a constraint, applied here.

**Everything stored is listed, editable, and deletable.** There is no hidden
half of this memory, because a stored preference the manager cannot see is a
rule they never agreed to.

## D22 — The interview can be ended early, and the profile says what it owes ⚠️ *(amends D18)*

**This narrows [D18](#d18--the-boss-can-place-a-shift-without-the-agent-️-completes-d6)'s
closing line — "the interview is still required" — at the boss's request.**

The manager may close the intro interview at any point. Whatever has been
collected is written as the profile, and the management area opens on it. The
interview is no longer a room with one exit that only the agent can open.

*Why:* The interview is roughly twenty topics, and the manager who most needs
this product is the one who does not have an uninterrupted hour for it. The
old shape had `_is_ready` as the only door: the agent declared the profile
finished, or nobody left. On a first interview `onDone` was deliberately
withheld so nobody could reach the board with nothing to schedule against —
which meant a manager out of time had to abandon the *app*, not just the
conversation. That is a worse failure than an incomplete profile, and it was
the common one.

**The readiness gate is untouched.** `_is_ready` still governs what the
*model* may declare finished, and still refuses a profile owing a required
field. Ending is a separate door that only a person can open — an agent able
to reach it would be deciding it had asked enough, which is exactly the
judgement the confirmation turn exists to keep with the manager. Two doors,
one for each party, is the whole shape of this decision.

**Ending costs no model call.** It writes the draft already on the session.
An escape hatch from an interview that has become slow or expensive cannot
itself depend on the model that made it so.

**A partial profile records its own gaps.** `completeness` carries
`missing_topics` (what the scheduler cannot run without) and `open_points`
(what the agent flagged as unsettled). Its *absence* means the interview was
confirmed the ordinary way, so nothing had to be backfilled onto profiles
that already existed.

**The gaps are readable by the agent, through a tool.** `profile_gaps` is the
seventh entry in `bl/tools.py` — pure Python, read-only, in the menu beside
`publish_readiness`, which answers the same shape of question about a period
([D19](#d19--the-agent-answers-with-tools-asking-and-changing-stay-separate)).
So *"מה אתה עוד לא יודע"* is answered from the record rather than from the
model's impression of the conversation. **Naming a gap does not fill it:**
the interview remains the only thing that writes a profile, and the tool can
only point back at it.

**One gap genuinely blocks, and it is not a policy choice.** With no shift
vocabulary there is no grid — not even a hand-built one — because the rows of
the board *are* the workplace's shifts and inventing them is what
[D9](#d9--shift-vocabulary-is-per-workplace) forbids. The board says so
plainly instead of rendering empty. Every other gap degrades the result
rather than preventing it, which is why they are different sentences on
screen rather than one warning.

**D3 is untouched, and this is the reason the rest holds.** Nothing here
blocks: the board opens, the scheduler runs on a thin profile and returns a
thin schedule, and the audit warns exactly as it always did
([D3](#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34)). The gaps are *reported*.
A partial profile that refused to schedule would be the audit becoming a
gate, arriving through a side door.

**Where the refusal lives, and why it is not that gate.** The one blocking
gap is checked in `schedule_service._buildable_profile`, which both
`generate` and `create_blank` call. It refuses on *absent shift vocabulary
only* — never on missing rules, employees, or open points, which still
produce a thin schedule exactly as the paragraph above requires. This is not
the audit becoming a gate: the audit reports on a grid that exists, and this
says there is no grid to report on. The test is the one `build_slots` itself
applies, so the gate and the builder cannot disagree — when they did, the
profile passed a looser check, the builder returned no rows, and both
buttons answered `502` with nothing the manager could act on. That was the
board *not* saying so plainly, which is what this decision asked for.

The refusal is a `ProfileIncompleteError` carrying the `completeness` lines,
so the client can open the interview on exactly what is owed or take the
question to the agent first. **It still writes nothing and fills no gap**
(D19): the interview remains the only thing that writes a profile.

## D23 — The copilot is durable, permissioned, and reversible

> **Partly withdrawn.** The copilot itself — its scans, inbox, permissions
> and audit — was removed: its approve and rollback changed only a status,
> and everything it noticed the board and the chat already say. What stays
> is the durable queue below, which carries builds, chat turns and
> translations.

The proactive agent now runs in a separate backend process. PostgreSQL owns
its queue: jobs are deduplicated, claimed with row locking, retried, and
recovered when a worker dies. Closing the browser therefore stops neither the
observation loop nor its record of what happened.

**The inbox is the action boundary.** A scan may create an observation, a
proposal, or a failure. It cannot smuggle an operation into a briefing. The
manager sees every item, its evidence, its status and the verification result
in one place. Repeated findings have stable fingerprints, so an always-awake
agent does not become an always-nagging one.

**Permission is per action type:** `observe`, `suggest`, or `auto`. Automatic
follow-up may open a resumable interview, because opening a question answers
nothing and writes no workplace fact. Automatic schedule repair still stops
at a proposal: [D8](#d8--two-reasons-both-required) requires a manager's own
reason before any assignment changes, and a permission switch cannot invent
one.

**Follow-up interviews start from the current profile.** The copilot notices a
recorded gap or a profile older than ninety days and opens one focused
conversation. It never answers the question itself, and it does not make the
manager rebuild the workplace from an empty draft.

**Audit is append-only.** Creation, approval, dismissal, permission change,
verification and rollback each add an event. Rollback adds history; it never
deletes history. An untouched follow-up session can be removed safely. Once a
person has answered it, rollback is refused because deleting their answer
would be data loss. Schedule repair proposals remain on the ordinary
propose-confirm path and therefore never need rollback before confirmation.

## D24 — The agent asks when it would otherwise guess ⚠️ *(strengthens D8)*

A request the agent cannot carry out without guessing **which person, shift,
date, team, rotation or assignment** it refers to is answered with **one
focused question**, and nothing is proposed behind it.

**The threshold differs by what the request would do**, and that asymmetry is
the decision:

- **Reading** (`bl/planner.py`) may interpret. A question answered against a
  reasonable reading of a loose sentence costs a re-ask and moves nothing, so
  it asks only when a guess would change *what it reports*.
- **Writing** (`bl/changes.py`) may not. A change applied to the wrong
  person's shift has to be *found* before it can be undone, and the manager
  who would find it is the one who trusted the proposal.

**On the write path this is enforced in code, not by the prompt.**
`_unresolved_people` checks every name an operation carries against
`tools.resolve_employee`; a name matching nobody, or several people, empties
the proposal and turns it into a question — the same treatment
[D8](#d8--two-reasons-both-required)'s missing reason already gets, for the
same reason. A model that forgets the rule once must not be able to move
somebody. `resolve_employee` returns *several* matches rather than the first,
because picking the first is precisely the guess being refused.

**Two gates, one question at a time.** `needs_reason` is a missing *why*;
`needs_input` is a missing *what*. Either holds a proposal, and the target is
settled before the reason is collected: a reason recorded against the wrong
person is worse than a missing one, and a manager handed two questions
answers neither.

**A clarification continues the request rather than replacing it.**
`pending_request` travels out with the question and back with the answer, and
the two are read as one sentence — the manager answers *"ערב"*, never
*"תשבץ את דניאל במשמרת ערב"*. It is plain text, deliberately not a parsed
pending-intent record: the sentence is what the model already reads, and a
structured duplicate is a second thing to keep in sync. It is cleared the
moment the request is carried out, so an answered question cannot be reopened
by a stale echo, and both agents are shown what they already asked
(`asked_last_turn`) so the same question is never put twice.

*Why the client carries it:* the alternative is per-manager conversation
state on a stateless route. `pending_request` is content, not authority — it
reaches the model as part of the sentence, names no schedule and selects no
row, so `team_id` from the signed cookie remains the only thing that scopes a
write ([D10](#d10--one-workspace-per-team-the-boss-holds-a-password-members-hold-a-link)).

**⚠️ This is not the audit becoming a gate.** Nothing here refuses a change
the manager wants; it refuses one the *agent* would have aimed by guessing.
Once the target is named, the placement proceeds over every warning exactly
as before ([D3](#d3--the-agent-decides-code-only-audits-️-amended-by-d31-assignment-superseded-by-d34)).

**A tool failure is not an ambiguous request.** Nothing matching found, a
technical error, and "which of these did you mean" are three different
answers. The deterministic fallback still answers the question rather than
asking what the manager meant — an unreachable model is not the manager
having been unclear, and asking would repeat on every retry.

---

## D25 — The front door has a worker entrance, but it only signs in *(amends D14)*

The front page asks for the team first, then offers two doors: **מנהל**
(the team password, unchanged from D10) and **עובד/ת** (a claimed name and its
personal passcode, D14). Before this, a worker could only arrive through the
share link, even to sign in to a name they had claimed months ago.

**The worker door signs in; it does not claim.** `POST /api/employee/signin`
takes `team_id` in the body, because there is no session to take it from, and
reaches only a name that is already claimed. Claiming stays behind the
share-link session exactly as D14 set it.

*Why sign-in can drop the link and claiming cannot:* for an existing claim the
passcode is the credential, so the link proves nothing extra. For an
unclaimed name the link is the *only* proof of having been invited. The team
picker on the front page is public, so letting it reach `claim` would let
anyone who can see a team's name take any name its roster has not claimed yet.

*Why the name is typed, not picked:* a picker on a public page would publish
every team's roster to anyone who opens the site. The share-link
`IdentityGate` still lists names, because a visitor there has proven they
were invited.

> **Amended by [D55](#d55--the-worker-door-picks-from-claimed-names-amends-d25):**
> the worker now picks from the team's claimed names instead of typing one.

**Consequences worth knowing:**

- **`/signin` and `/login` share one throttle key**
  (`employee:<team>:<name>`), so two doors to one passcode do not double
  the guesses an attacker gets.
- **A wrong passcode and an unclaimed name answer identically**, as `/login`
  already did. Here that matters more, because this door needs no link.
- **Taking `team_id` from the body is a login's exception to the
  team-from-cookie rule**, the same one `/api/workspace/login` already
  makes: the route issues the cookie, so there is no cookie yet to read the
  team from. Every route *after* sign-in still scopes by the signed session.

## D26 — One manager conversation follows clear instructions *(amends D8 for manager chat)*

The manager chat is the single conversational entry point for scheduling,
employees, availability, recurring constraints, workplace rules and advice.
A clear instruction needs no separate justification. When the manager does not
provide a reason, the chat records their actual request as the audit reason;
the agent still explains its choices separately and must not invent a motive.
Legacy change routes and manual board actions keep their existing contracts.

Advice and “what if” questions produce answers, without a pending mutation.
The chat can run the existing pure-Python simulator over a complete combination
of changes and compare coverage, workload and warnings before recommending it.

Unknown targets, duplicate assignments and malformed operations are repaired
or clarified. Newly introduced rule conflicts are returned to the agent for
one advisory review; it can repair its own choices or describe a deliberate
exception. Existing unrelated gaps do not hold an otherwise valid change.
Recurring rules validate their weekday/shift lists and availability flag before
saving, so unknown fields cannot silently widen a Tuesday constraint to every
day. New employee rows explicitly carry role, eligibility, service and rotation;
omitted fields on existing roster/shift rows preserve their saved values.
Final previews retain explicit Apply approval, exception approval, private
manager history, stale-state checks and atomic writes. A message alone never
writes to the schedule.

## D27 — Employees ask about swaps; the charts are the manager's *(amends D14)*

> **Update:** the employee chat ("שאלו על החלפות", `POST /api/employee/assistant`)
> has since been removed. Employees offer swaps only through the swap form
> under "בקשות והחלפות". The rest of this decision — charts are the
> manager's, `fairness` stays off `/api/employee/me` — still holds.

The personal area's "הנתונים שלי" tab — hours, shift mix and a comparison
against every colleague — is gone. Hours per person is the manager's view
(the stats panel on the board), and `/api/employee/me` no longer carries
`fairness`, so colleagues' hours do not reach an employee's browser at all.
In its place is **"שאלו על החלפות"**: a small chat where an employee asks who
they could swap with, or how their week could work better.

**It suggests; it never writes.** `POST /api/employee/assistant` returns
`answer` and `suggestions` and nothing an `apply` could read — the D15/D19
shape. A suggestion carries a button that sends the **ordinary swap offer**
(`POST /api/employee/swaps`), which still needs the colleague's agreement and
then the manager's decision (D14). There is no new write path.

**Which swaps exist is decided in code.** `bl/employee_service/swap_options.py`
tries the employee's upcoming published shifts against colleagues' and keeps
only trades that introduce **no** audit warning anywhere in the period; ones
that clear a warning about the employee rank first. The model picks from that
list by id and phrases the answer; an unknown id is dropped. This is D19's
"never claim a placement is valid unless a tool said so", applied to the
employee side.

**What the model sees is what the employee's own screen shows** — their shifts,
who is on them with them, their hours, the team *average*, their own warnings —
plus the clean swaps. Colleagues' constraints are read in code to rule swaps
out and never leave it: an option is either offered or absent, with no reason.
Drafts, pending requests and the change log are not read at all.

*Why not reuse the manager chat:* that conversation reads drafts, other
people's stated reasons and pending requests, and prepares plans for approval.
None of that belongs in front of an employee, and a soldier asking "with whom
can I swap Tuesday" needs one answer and a button, not a planning surface.
The conversation lives in the browser only; nothing is stored server-side.

**It answers without a model**, listing the clean swaps (narrowed to a weekday
named in the question), and reports `used_model: false`.

## D28 — Teams are opened by צוות משמרות זהב, not by whoever reaches the login page ⚠️ *(amends D10)*

Before this, anyone who could load the front page could press "פתיחת צוות
חדש", pick a name and a password, and become the boss of a new workspace.
D10 said exactly that — *"the boss picks a password when the workspace is
created"* — and the settings router already admitted the cost in its own
docstring: *"anyone can open a workspace and become its boss."* The boss asked
for that door to close, and for one place to control the whole system.

**What is now true:**

- **The operator is צוות משמרות זהב**, with its own console at `/admin` and
  its own HttpOnly cookie (`pakash_admin`, 12 hours). Not a fourth role on the
  team cookie: an operator belongs to no team, and the two sessions must
  coexist in one browser. Each cookie's reader refuses the other's role.
- **Its password defaults to the settings password** (`010802` unless
  `PAKASH_SETTINGS_PASSWORD` says otherwise). The operator is the one person
  who already held that; `PAKASH_ADMIN_PASSWORD` gives the console a separate
  credential. Both empty keeps the console locked.
- **`POST /api/workspace` answers 403** unless `PAKASH_OPEN_SIGNUP=true`. The
  login page no longer offers to open a team; it says who does.
- **The operator opens a team with a name and a password, nothing more.**
  The first manager password is shown once on a hand-over card, then only its
  hash exists. Afterwards the operator can rename the team, keep a private
  note on it, reset the manager password, rotate the share link, release a
  claimed name, **suspend** and **delete** — and sees every team's numbers:
  employees, claimed identities, periods, pending requests, last activity.
- **How many employees a team has is the manager's decision.** The console
  reports the count (a departed employee is listed, not counted) and never
  limits it. A per-team seat cap was built and removed the same day at the
  boss's direction: the operator opens the door, the manager runs the room.
- **A suspended team is refused at every door and under every open session.**
  `Guards.visitor()` asks the database whether the team is active (cached ten
  seconds per process, cleared at once by the console), because a signed
  cookie outlives a suspension by up to thirty days otherwise. The same check
  makes a *deleted* team's cookies stop working instead of failing deeper.
  The team's data is untouched; resuming restores access exactly.
- **Deleting is `DELETE FROM teams`** and every team table cascades — the
  schedules, the change log, identities, requests, chats, the interview.
  It asks for the team's name typed back, and suspension is offered first as
  the reversible version.
- **The operator reaches `/api/settings` on its own session**, without the
  `X-Settings-Password` header. The console's "מערכת" tab is where the
  process-wide settings now live; a boss can still open them the old way.

**What is deliberately unchanged:**

- **The boss still holds the team password and can change it**
  (`/api/workspace/password`). The operator sets the first one and can reset a
  forgotten one, but does not keep knowing it.
- **Every team route still scopes by the team on the signed cookie.** The
  console's queries are the one deliberate exception — cross-team by design —
  and they live in one mixin, `dal/repository/admin.py`, so the exception is
  a single file to review. None returns a password or passcode hash.

*Why deleting may remove `change_log` rows when D4 says never to:* D4 is about
a living schedule's history while the team exists. Deleting the team is the
operator removing the tenant, not editing its history; there is nobody left
for that history to serve.

**⚠️ The default operator password is committed** (it is the settings
password's default). That was already true of the settings panel, which can
repoint the database; the console can now also delete teams. Set
`PAKASH_SETTINGS_PASSWORD` or `PAKASH_ADMIN_PASSWORD` in any real deployment.

## D29 — The manager hears a submission as it happens

> **Update:** the per-process limitation below is resolved by D35 — signals
> cross processes over PostgreSQL `LISTEN/NOTIFY` (`dal/notify.py`). The same
> SSE line now also carries a bare `chat` signal, so a streaming manager-chat
> reply is re-read at once.

When an employee submits or withdraws a constraint request, or answers or
withdraws a swap, the manager's open screen re-reads that inbox within a
second, and the existing pop-up announces it. Before this, the screen polled
every 15 seconds, so a request could sit unannounced for that long while
the manager was looking straight at the board.

**It is a Server-Sent Events stream, boss-only**
(`GET /api/schedule/requests/events`). An employee route publishes to it only
after its write succeeded. A refused submission wakes nobody.

**A signal carries no data.** It names an inbox (`requests` or `swaps`) and
nothing else. The browser re-reads through the routes it already used, behind
the same `guards.boss()`. So the stream adds *when* without adding a second
*what*, and there is no new read path that would need its own scoping or
could leak a colleague's stated reason.

**It does not cross [D16](#d16--an-employee-is-told-what-changed-and-acknowledging-is-what-marks-it-read)
or [D17](#d17--a-schedule-leaves-as-a-file-a-message-is-something-the-agent-writes).**
Those refuse a *delivery channel*: something that reaches a person who has
not opened the app, through an address the product does not hold. This
reaches only a manager's own open tab, which is the same "the app telling
someone while they are looking at it" that D16 already allows.

**The stream ends itself every five minutes** and `EventSource` reconnects.
The reconnect passes through the guard again, so a team suspended under
[D28](#d28--teams-are-opened-by-צוות-משמרות-זהב-not-by-whoever-reaches-the-login-page-️-amends-d10)
stops listening within minutes rather than holding an authorised stream
forever.

**⚠️ Per process, like `LoginThrottle`.** `common/events.py` is in-memory. A
submission handled by another worker does not reach this worker's streams.
The 15-second poll stays underneath as the backstop, so a dropped stream or
a second worker degrades to the old behaviour rather than to silence. If the
backend ever runs several workers, Postgres `LISTEN/NOTIFY` is the upgrade.

---

## D30 — Model calls are traced to Opik, prompts and replies included

> **Removed.** Opik tracing (`dal/llm/tracing.py`, the `opik` dependency, its
> settings and compose variables) was taken out: the deployment runs on an
> air-gapped network, and nothing but the model server may be called. The
> `pakash.llm` log line (counts and timings only) remains. The move to
> Python 3.11 stays.

With `OPIK_API_KEY` set, every `complete_json` is one trace in Opik, named by
its flow, with each HTTP completion under it as an LLM span: messages, reply,
model, tokens, duration, and the error when it failed
(`dal/llm/tracing.py`). Without the key nothing is sent and nothing changes.

**This is a deliberate exception to "never log full prompts".** Prompts carry
employee names, stated reasons for absence and the manager's own sentences
about their staff, and with the key set they leave the machine for the
configured Opik workspace (Comet's hosted Opik unless `OPIK_URL_OVERRIDE`
points at a self-hosted one). The boss chose this knowingly: a token count
can say a call was expensive but never *why the model answered that*, and
that is the question every prompt fix starts from.

The exception is narrow:

- **Opik only, and only behind the key.** The `pakash.llm` log line stays
  counts and timings (`telemetry.py`). No other log, error or response gains
  prompt text because tracing exists.
- **Env-only and read at start-up.** Not in the settings panel: a team
  manager must not be able to start shipping every team's prompts to an
  account of their choosing. Turning it on is the operator's act.
- **It never fails a call.** A tracing error is logged and the call runs
  untraced.

*Why Python moved to 3.11 in the same change:* Opik's SDK dropped 3.8 long
ago, and the 3.8.10 pin was already the costliest line in the build (EOL
Debian, compiling `backports.zoneinfo`). See BUILD_ORDER.md.

## D31 — Structured schedules may be assigned by code ⚠️ *(amends D3; superseded by D34)*

The manager can choose `AI`, deterministic `code`, or `auto` for schedule
generation. Code uses the existing availability, qualification, staffing,
rest, load and rotation arithmetic and spends zero model tokens.

**The boundary is representability, not roster size.** Code runs only when
all placement inputs are structured. Explicit code mode refuses semantic
input and never silently drops context. In auto mode, a small model call may
compile an exact instruction into one of two validated operations: a named
employee is unavailable, or a named employee is required, for one existing
shift on one existing date. Code then builds the roster. Every semantic
source must be accounted for, and the server rejects invented people, shifts,
dates and unsupported operations. Ambiguous rules, preferences, policy,
training judgment, incomplete translation and a deterministic result with
warnings fall back to the full scheduling model.

This is the narrow exception to D3. The translator is a compiler into existing
structured inputs, not a second rule engine and not an assignment agent. It
does not make warnings blocking for an AI answer. Hybrid results report their
translation token usage and carry a reason per assignment; every result remains
an ordinary draft the manager may inspect and edit. The selected engine is
stamped when the build opens; changing the setting affects the next build.

## D32 — A standing sentence is translated once, and the translation is kept *(amends D31, D21)*

D31's translator ran on every build: the same rule, policy and note were
sent to the model for every week and every span, and a policy code cannot
represent (`rest_policy`) was sent, failed and fell back to the full
scheduler every time. Now a **standing** source — a rule, a policy, an
employee's note, an active preference; everything but the build's own
instruction — is translated once and kept in `compiled_sources`.

**The sentence stays the source.** A kept translation is a derivative,
looked up by the words (`source_key`), the roster and shift names
(`vocab_key`) and the compiler (version + prompt). Editing the sentence,
changing the roster or the prompt simply stops matching. D2 holds: rules
stay the manager's sentences, and D21 holds: a preference still authorises
nothing. What changed is that D31 gave both a structured vocabulary to be
*read into* for code, and reading one is now done once.

**Setup is translated when it is saved.** The save stays zero-token and
synchronous; it queues one `compile_sources` job, and the worker translates
what is missing. No model, or a failed job, costs nothing: the next build
translates as it did before.

**A negative is kept too.** A binding source the model marked `unresolved`
sends later builds straight to the full scheduler without a translation
call. What *code* refused, or the model skipped, is not kept — it is tried
again.

**Time is anchored to when the sentence was written.** "עודד חולה 3 או 4
ימים" is read against `source_anchors.anchored_on`, the day the sentence
was first seen, which does not move when it is compiled again. The model
gives the certain range (hard), the uncertain day (soft, weight 3) and a
question for the manager; code checks a relative range lies within 90 days
of the anchor and an absolute one within the dates the sentence writes, and
refuses to keep a recurring sentence spread over one period's dates.

**Policies became translatable (step 2).** Four request kinds were added so
the policies that used to be kept as unresolved can be read into code:
`min_rest`, `max_consecutive`, `balance` and `requires_with`, the first
three allowed to name nobody (the whole team). A policy is translated clause
by clause and left unresolved whole if any clause has no kind — training,
rotation restated, "use judgement". `COMPILER_VERSION` moved to 2 so every
kept negative is read again. `balance` is a ranking, not a guarantee: it is
weighed like any soft wish, and is not reported as broken. Trainees are
still not placed by code, so a training policy still goes to the full
scheduler.

**Shown, not edited.** Setup lists what code made of each sentence:
translated, needs AI (with the reason), a wish code will not weigh,
translating, or expired. Correcting a reading means rewording the sentence.

---

## D33 — Redis shares process-local state, and is never required *(superseded by D35)*

Two things lived in each process's memory: the login throttle and the
manager's live "an inbox moved" signals (D29). With more than one process --
several API workers, or the API beside `app.worker` -- each kept its own
copy: N workers allowed N times the guesses, and a signal raised on one
worker never reached a manager streaming from another.

**With a Redis URL saved, both are shared** (`common/redis_hub.py`): the
throttle counts and locks in Redis keys, and signals go out on a per-team
pub/sub channel that one listener thread per process relays to its streams.

**The model queue moves to Redis too** (`dal/llm/redis_slots.py`), taking
over from `PostgresModelSlots` whenever Redis is reachable. It keeps that
contract -- one deployment-wide limit read live from `llm_max_concurrency`,
one call in flight per team -- and adds the one thing advisory locks polled
in a loop could not give: order. Tickets are served by priority, then
arrival, so a manager's chat goes ahead of a queued build day. Holders renew
a 30-second lease and waiters refresh their ticket, so a killed process
frees its place within a lease. The PostgreSQL slots stay as the fallback.

**Redis is an accelerator, not a dependency.** URL empty is the default.
Without Redis, or when it stops answering, the throttle and the signals
return to memory and the queue to PostgreSQL. A login must never fail
because a cache is down.

The URL, password and key prefix are runtime settings, editable in the panel
with a connection test that shows the server and what this app keeps in it:
active model calls, the queue, locked accounts. A save reaches the other
processes because the hub re-reads the settings file every few seconds.

## D34 — A constraint solver assigns every schedule; the model only translates ⚠️ *(supersedes D31, replaces D3 for assignment)*

The manager asked to rebuild the engine around what the field has settled
on for rostering: a language model for language, a solver for the
arithmetic. Who works which shift is a combinatorial optimisation, and a
model filling it day by day was the slowest and least reliable part of the
product — a prompt per day or week, repair calls, capacity splitting, and a
greedy fallback that could spend a person on Monday whom Tuesday needed.

**OR-Tools CP-SAT assigns a whole span in one solve** (`bl/solver/`): one
boolean per legal (person, slot) pair. A placement that breaks a hard
availability, the rotation or closure cycle, eligibility or a hard `avoid`
is never a variable. The audit's blocking checks — rest, runs of days,
weekly hours — and every hard structured request are constraints. The
objective is solved in two phases: coverage first (unfilled seats, missing
roles, the shift manager), then, without giving any of that back, soft
wishes and soft availability, closers on their own closure, an even share of
hours and nights, and a day off between shifts. Spans are up to four weeks;
a longer period is solved in such blocks, each seeing the ones before it.

**The model's only job in a build is translation.** The `DirectiveAgent`
(D32) turns instructions, rules, policies, notes and preferences into
validated absences, pins and structured requests. A sentence that does not
translate — binding or not — is never sent to a full AI scheduler; there is
none. The schedule is built without it and its `notes` name it, so the
manager can restate it or record it as a constraint. Structured input needs
no model call at all.

**What stays from D3.** The audit is still arithmetic, still advisory, and
still the one definition of every countable fact; the solver is built from
the same thresholds so a solved schedule is clean by the same measure that
grades it. The manager still decides: every result is an ordinary draft
with a reason per row (D8), every hand placement is a pin, and a seat
nobody can legally fill is reported rather than refused. The chat, the
change agent and the reason gates are unchanged.

**Operational-duty exception.** A separately recorded duty is occupied time,
not a preference the manager may knowingly override. The same interval
arithmetic is shown by the placement check, but assignment and move endpoints
also reject an overlap directly. This does not give the audit a veto: the
write precondition is enforced outside `bl/audit/`, while the audit continues
to report any older schedule that already contains the conflict.

**What changes.** "Hard" now means hard for generation: the solver will not
place a row that breaks a hard rule it can represent. Engines and call
widths (`ai`/`code`/`auto`, `day`/`week`) are gone; the panel holds the
solver's time limit and worker count instead. Among equally good schedules
the pick may differ between builds.

## D35 — PostgreSQL holds every piece of shared state *(supersedes D33)*

Redis held three things (D33). Each fits in the database every process
already shares, so the deployment has one stateful service, not two:

- **The login throttle** is a `login_attempts` table: a fixed window per
  account, a lock after the limit, swept as accounts recover.
- **Live inbox signals** are `LISTEN`/`NOTIFY` on a channel named after the
  schema, one listener connection per process (`dal/notify.py`).
- **The model queue** is the advisory-lock `PostgresModelSlots` that was
  already Redis's fallback: one deployment-wide limit, one call per team.

A database that stops answering drops the throttle and the signals back to
memory, as Redis being down did. A settings save made by another process is
picked up by the store itself within seconds, which the Redis hub used to
trigger. `llm_max_concurrency` now defaults to 4: the endpoints this runs
against are hosted or batching servers; a local Ollama should lower it to 1.

---

## D36 — An absence is read and planned in code, and the fairest cover is proposed *(amends the chat's "the manager chooses" rule)*

"עודד חולה בשני ושלישי", "עודד טס לחו״ל", "ירין לא יכולה לעבוד בשישי" are the
commonest things a manager types, and each cost three or four full model
rounds -- the whole prompt, profile, period and transcript re-sent each time
-- to reach what is a lookup and arithmetic: who, which dates, their shifts,
who is free (D3).

**`bl/absence/` answers these with no model.** It reads one roster name, an
absence phrase and every date the sentence names (lists, ranges, weekdays in
the week on screen, "השבוע"). What it cannot place with certainty -- two
names, a named shift, a hypothetical, a pairing wish -- goes to the model
unchanged. A missing date is one question ("באילו תאריכים?"); a bare weekday
on a "can't work" sentence is one question with two buttons (this Friday, or
every Friday as a standing constraint).

**The plan carries the fairest cover rather than waiting for a pick.** Each
affected shift's candidates come from `find_replacements` (clean only), are
ranked by hours, then shifts, then nights in the period, and the load is
recounted after every pick so one person does not absorb the whole absence;
each pick is re-audited beside the earlier ones. This reverses the chat
prompt's "wait for the manager to choose" for this path only, and is safe
for the same reason any plan is: nothing is written until the manager
approves, the alternatives are shown under the plan, and choosing one
rebuilds it in code. A manager's own pick wins over the fair one.

**Not a second write path.** The plan is built by handing
`ChatPlanBuilder.prepare` the turn the model would have returned, so it
passes every check and audit a model plan does. The replacement tab reads
only (`GET /api/agent/replacements`); its picks become a plan by being sent
to the conversation, where approval is the one write (D12/D19).

**Answered in the request.** `start_turn` runs the code paths inline, so a
code-answered turn comes back finished in the send response with no worker
pickup and no poll. The queued job still runs and finds the turn finished.

## D37 — A new soldier or a new shift is absorbed into the drafts already built *(amends "a saved change applies to the next build")*

A client asked that adding a person or a shift fit them into the board
already built while keeping almost everything where it was. Until now a
profile save applied only to the next build, and rebuilding a range
replaced every generated row on it: one new soldier reshuffled 21 of 28
rows in a test week.

**The solver keeps what stands** (`solver/stability.py`). A rebuild handed
`keep` rewards each existing row for staying where it is, priced at half
of what moving that shift from somebody above the even share to somebody
below it gains in evenness. So a shift moves from an overloaded person to
an underloaded one (the newcomer), and never from somebody already at
their share. In the same test week the newcomer took exactly four shifts,
one from each of the four people carrying five, and nothing else moved; a
new night shift on a roster able to staff it moved nothing at all.
Coverage is still settled first (D34), so a kept row never holds a seat
empty, and a kept row keeps the reason it was placed with (D8).

**Saving the profile starts it.** A save that adds an active person or a
shift opens a `keep_existing` range job on every draft from today (or its
first day) to its end; the shift's slots are added to the stored grid
first. A published week is never touched, only listed as skipped, since
changing what the team was shown needs the manager to unpublish it; a
draft with nothing on it is left alone. The same happens after a profile
plan is approved in the chat. A refit that cannot start never fails the
save. The build dialog offers the same refit by hand ("שמירה על השיבוץ
הקיים").

## D38 — A stuck model call fails, and a team may run several at once *(amends D35's one-call-per-team quota)*

Every chat message and build of a team sat on "ממתין למודל…" behind one
call the model server never answered. Three things combined: `llm_timeout_
seconds` defaulted to 0, meaning no read limit for chat; each team could hold
one model call at a time; and only one worker lane took chat turns.

- **0 is the built-in ceiling, not "forever".** 300s for chat and every
  other flow, 900s for a build's translation. A read timeout is not retried,
  and the SDK's own retries are off, so a stuck call fails once with a
  Hebrew error and releases its slot.
- **A team may use every global slot** (`llm_team_concurrency`, 0 by
  default). Set it on a deployment shared by several busy teams.
- **Three chat lanes of six worker threads**, so one slow turn does not hold
  every other manager's; the pool grows to 16 to carry them.

What this gives up: a model genuinely slower than five minutes per chat
answer now fails, and `llm_timeout_seconds` must be raised for it. A
server that serves one request at a time queues concurrent calls itself,
and a call waiting in its queue counts against the same ceiling.

## D39 — Replicas agree through PostgreSQL, not a shared disk or a variable *(completes D35)*

Running four API pods and three frontend pods showed what D35 left per
process. Two things broke without an error:

- **The session key.** Unset, each process generated its own, so a cookie
  issued by one pod was refused by the next and bosses were logged out at
  random. The start-up guard only counted workers inside one process
  (`WEB_CONCURRENCY`), so four pods of one worker each passed it.
- **Panel settings.** They were a JSON file on a volume. Pods rarely share a
  disk, so a save applied on the pod that took it and nowhere else.

Both now live in a `deployment_state` table. The session key, when
`PAKASH_SESSION_SECRET` is unset, is generated once and claimed with an
insert the first process wins; every other reads it back on first use, not
at import, so a pod may start before its database. A panel save is written
there with a version, and every process polls it on the file's existing
three-second cadence. The `database_*` fields stay in the file and the
environment: they are what the poll connects with. A file saved before
this seeds an empty table once.

`initialize()` also runs under an advisory lock now: replicas starting
together raced through the same `CREATE ... IF NOT EXISTS`, and Postgres
answers the loser with a unique violation.

What this gives up: the session key sits in the database in the clear, next
to everything it protects; an operator who wants it elsewhere sets the
variable. A process with no database still generates its own key, and is
refused with more than one worker.

## D40 — A seat a chat change vacates is filled by the solver *(amends the chat's "the manager chooses" rule, extends D34)*

A `changes` plan that takes somebody off a shift used to leave the seat
empty unless the model named a replacement, and the model was told to wait
for the manager's pick — so a constraint chat could loop asking "who will
replace her?" while the absence itself was never planned.

**The model names who leaves; the solver picks who comes in.** When a plan's
removals leave a slot with fewer people than it had, `bl/chat_vacancies.py`
hands the touched dates to the solver: every other row there is a pin, the
person who left (and anyone the plan marks unavailable) is a hard `avoid`,
and only the solver's picks on vacated slots join the plan as `assign`
operations, listed under the reply. A model-picked cover for a seat the
same plan vacates is dropped in favour of the solver's; a pick that replaces
nobody is still asked about. `leave_vacant` keeps a seat empty on request.
Chat builds use the saved solver settings, like the board's.

**Still one write path.** It is a plan like any other: shown, audited, and
applied only on the manager's approval (D8/D19). A seat nobody can legally
fill is reported in the reply, never filled against a rule.

## D41 — The system settings live only in the operator console *(amends D28)*

The settings gear and the account-menu entry are gone from the team screen;
the model, solver and database settings are edited only from the צוות
משמרות זהב console's "מערכת" tab, on the operator session. They are shared
by every team, and a team manager editing them moved the ground under
everyone else. `/api/settings` still admits a boss session that sends the
settings password, for scripts; no team UI uses it.

---

## D42 — Import is back: a sheet's shape is data, found by code, the model or the manager *(revives D7)*

Importing was removed (D7) because a reader per shape could not keep up:
every file that predated the app came in a shape of its own — dates down or
across, people or shifts as lanes, weekday names with no dates, weeks
stacked on one sheet — and each needed another class.

**The shape is now a `Layout`, not a class.** Which way time runs, the line
holding the dates, an optional shift line nested under them, what a lane is
(`shifts`, `people` or `none`), where data starts and ends, and the sheet's
own markers for "away" and "nothing". One reader (`bl/importer/reader.py`)
reads any sheet given one. Turning the sheet on its side is a transpose, so
"length or width" costs nothing.

**Three sources answer "what is the layout", and one scorer judges them.**

1. *The manager*, on the confirm screen: a few fields, or one click on an
   alternative reading. Read as given.
2. *Detection* (`detect.py`): every plausible layout, both orientations,
   read and scored by how much of the sheet resolves to **people on the
   roster and shifts the profile declares**. No model call.
3. *The model* (`mapper.py`, flow `import`), asked only when detection is
   below 75% sure, finds nothing, or the manager described the file in
   words. It sees the sheet's corner and returns a layout — **never rows**.
   Its layout is read and scored by the same code and used only if it
   explains the sheet at least as well.

So the model can make reading flexible without being able to place anybody:
who works when is still read by code, cell by cell, and checked against the
roster (D34's division, applied to files).

**Names are matched, never guessed** (`roster.py`): "שובל ק." is שובל קרמר,
"יוסי ב." is a roster that only says יוסי, "קרמר" alone with two Kramers is
a question. The screen maps any name or shift heading to someone, or leaves
it out, and the file is re-read with that mapping.

**Preview writes nothing; confirm stores what was shown** (D7 unchanged).
A confirm opens a new period, or — when the manager chose an overlapping
draft — rewrites only the imported shifts on the imported dates of that
draft. A published period is never written into. Rows carry
`source='imported'` and a reason naming the file; absences the sheet stated
become the manager's constraints.

**What a real unit's file added** (Sample C in `FILE_FORMATS.md`): a
header line decides for itself whether its dates are day or month first,
since one copy of the same sheet writes `13/10/2024` and another
`10/13/2024`; `בית` is an absence like `חופש`; a handover word
(`חפיפה`) is a note on the row, not part of a name; a sheet up to 1,500
columns wide is read, and one holding more than an import may store opens
on the month covering today, with any other run of dates a field away; a
workbook with a tab per month opens on the tab covering today. Unit 619's
own tab (Sample D) added dates as `01-מרץ` with the year chosen on screen,
a personal-number column that labels nobody, legend and banner rows, and
cells naming a place with the shift in brackets — read as headings the
manager maps to a declared shift, to an absence, or to nothing.

What this gives up: a layout is one shape per sheet. A sheet mixing two
unrelated tables needs its data range narrowed (`first_line`/`last_line`)
or splitting. Colours carry no meaning to the importer.

## D43 — A מכלול joins several משמרות under one מפקד מכלול *(amends D10, D28)*

Some units are not one shift but several independent ones that together make
one large shift — a **מכלול**. Each part is a **משמרת** with its own
commander, the **מפקד משמרת**; above them a **מפקד מכלול** sees and edits all
of them.

*Words.* In code a משמרת is a team (`teams`) and its commander is the boss
role; on screen they are **משמרת** and **מפקד/ת משמרת**, and the login door
says so. "סוג משמרת" stays the name of a shift type (בוקר, לילה) inside one.
(The roster badge "מפקד/ת" — someone qualified to command a shift on the
board — is older and unrelated.)

**The parts stay teams.** A משמרת in a מכלול is an ordinary team in every
respect: its own roster, shift types, rotations, rules, constraints,
requests, solver builds, agent chat, statistics and share link. Nothing in a
team changes by joining. A מכלול is a row above teams (`complexes`, linked
through `complex_teams`); it holds no schedule of its own. *(D56: a team may
be linked to several מכלולים, each with view or edit; it was at most one.)*

**Who does what:**

- **The operator** (צוות משמרות זהב, `/admin`, tab "מכלולים") opens a מכלול
  from **existing** teams, changes its membership, renames, suspends and
  deletes it (deleting removes the grouping only), and issues and resets the
  **מפקד מכלול password** — shown once on a hand-over card, kept only as a
  scrypt hash, like a team's.
- **A מפקד משמרת** signs in with the team password exactly as before, sees
  and edits only their own משמרת, and publishes their own schedule. The
  password stays theirs: a commander's session is refused at
  `/api/workspace/password` (`guards.own_manager()`).
- **A מפקד מכלול** signs in at the login page's third door ("מפקד מכלול",
  shown only when a מכלול exists) on a cookie of their own,
  `pakash_commander`. They land on the **combined board** — every משמרת's
  shifts side by side with every soldier, narrowed to one משמרת and then to
  one shift type, over a day, a week, two weeks or a month — and a
  "המשמרות" page with each משמרת's coverage, open seats and warnings.
  "כניסה לניהול" opens a משמרת with **every power its commander has**: the
  board, building, the agent, statistics, the roster, setup, constraints,
  requests and publishing. The **agent, statistics and changes** are also
  pages of the מכלול screen itself: a row on top picks the משמרת, and the
  page renders that משמרת's own `AgentChat`, `Stats` and `ChangesPanel` —
  not copies — after opening it on the commander's session exactly as
  "כניסה לניהול" does. Which of the two the commander is in ("entered" or
  "on the מכלול screen") is remembered per browser tab, since the cookie is
  the same in both.
- **A soldier** sees their own משמרת, as today. The מכלול is invisible to
  them.

**Entering is an ordinary boss cookie, marked.** `POST /api/complex/teams/
{id}/enter` issues `pakash_session` for that team with `commander` set to
the מכלול's id. Every manager route therefore serves the commander
unchanged; `Guards.visitor_session` re-checks on each request (cached ten
seconds, cleared by the console at once) that the team is still linked to
that מכלול and both are active, so unlinking or suspending ends access on
the next request. The commander's chats are their own (`manager_id`
`commander-<id>`), the same from any browser.

**Constraints and rules stay in the משמרת.** There are no מכלול-wide rules:
no site-wide minimum, no rest counted across משמרות. Each solver runs on its
own data. The combined board only reads — counting seats as each stored grid
states them — and is not a second audit.

**A soldier belongs to one משמרת.** Moving a soldier means moving them
inside their משמרת's schedule. Seating someone from one משמרת in another's
shift is deliberately left out: it would need a person known to two
rosters, a rule for whose constraints apply, and a guard against one person
being placed in both at once.

**A מפקד מכלול's edit reaches the מפקד משמרת.** Every write they make inside
a משמרת is recorded in its change log under `commander:<id>`, and — by the
middleware in `main.py`, after the write succeeded — as a row in
`commander_notices` named in the commander's words ("פרסם סידור", "שינה
שיבוץ בלוח", "שינה את הגדרות המשמרת"…; checks and previews are not told).
Repeats within ten minutes fold into one row with a count. A `commander`
signal wakes the משמרת commander's open screen, where a banner lists them
until "ראיתי". There is no locking: the last edit stands, and both sides see
who made it.

**Publishing stays per משמרת.** Each מפקד משמרת publishes their own; the מפקד
מכלול may publish any one from inside it. There is no "publish the whole
מכלול".

What this gives up: no cross-משמרת staffing, no shared soldiers, and no
single agent conversation about the whole מכלול — the agent always speaks
about one משמרת, because its tools, the solver and the constraints are
scoped to one. Each is an extension of
this model, not a change to it.

## D44 — A מכלול's duties block a whole day and count as load *(extends D43, D34)*

A מכלול commander asked to assign duties (תורנויות: מטבח, שמירה, ש״ג…) to
soldiers of every משמרת, so that a soldier on duty is out of that day's
shifts, the duties are shared fairly, and they show in the statistics.

**What is now true:**

- **The מכלול owns its duties.** `complex_duty_types` (name, seats a day,
  weekdays, `weight`, `active`) and `complex_duties` (one soldier -- a team
  and a roster name -- on one duty for one whole day, at most one a day).
  The commander sets them by hand on the "תורנויות" page; there are no
  מכלול-wide rules beyond that (D43 stands).
- **A duty blocks the whole day, midnight to midnight.** `records.
  availability()` projects it as a `duty` with no hours, and
  `audit/constraints.py` reads that as the day: every shift touching it is
  blocked, the night before that ends on its morning included, a shift
  ending exactly at midnight not. The solver, the manual and chat write
  guards and the audit read it through the same `constraint_conflicts`.
  Duty reads reach one day either side of a span for that reason.
- **The team's commander sees it and cannot remove it.** It lists among the
  constraints as "תורנות מכלול", the constraint delete refuses it, every
  set, cancel and record lands in the team's change log as
  `commander:<id>` and reaches its commander as a notice (D43).
- **A duty on a shift already placed is saved, and the shift follows the
  week it is in** (`complex_duties/collisions.py`). On a draft, from today
  on, the soldier is taken off (logged with the duty as the reason, as the
  commander) and one keep-existing range rebuild per week (D37) refills the
  seat around the board. A published week is never changed: its commander
  is told who to cover. The past is left. The commander sees each outcome.
- **"מלא בהוגנות" proposes; the commander approves** (D20). A pure greedy
  fill (`fill.py`), a day and a kind at a time: first, nobody within six
  days of another duty of theirs, before or after (D46); then the fewest
  weighted duty days over 8 weeks, then weekend duties, then the widest
  gap to their nearest duty, then whoever has no shift the duty would take
  (that day's, or a night from the evening before), then the whole load,
  then the names. Whoever has left, holds a hard whole-day constraint or a team
  duty, already stands a duty, or is home on the cycle (the solver's own
  `bl/rotation` gates) is not proposed. Approval seats each kept row
  through the ordinary assign, reports the ones it could not, and resolves
  the collisions once for the whole fill.
- **The balance** (`balance.py`) reports per soldier, per משמרת and per kind
  -- seats asked for counted from the day a kind was created -- and the
  spread. A report, never a quota.
- **The soldier sees their own duties** in the personal area, a week back
  to eight ahead, whether or not a week is published; the team's board
  marks each day's duties on its column head and paints those cells
  blocked (`lib/constraints.ts` mirrors the whole day).
- **A team leaving the מכלול** loses its duties from today on, in the same
  transaction; past ones stay as history.
- **A recorded duty counts without blocking.** `blocks = FALSE` is a duty
  stood before this system or outside it: not projected into availability,
  but counted like any other.
- **A duty day is a shift already carried.** The solver is handed the
  team's duties (`generate_span(duties=)`, read by `AssignmentHistory.
  duties` over the fairness lookback through the period's end) and adds
  `weight` shifts per day to that person's carried load before water-filling
  the targets. Nights are not charged. With no duties -- most soldiers, and
  every team outside a מכלול -- the spread is exactly what it was. The build
  notes say who was counted.
- **The statistics count it too.** `shift_stats(duties=)` adds per person
  duties, weekend duties, weighted load and `load` = shifts + duty load
  (which orders the list), and totals per kind; nothing is drawn for a team
  without duties.

**Deliberately not done:** a team's own timed duty (`duties`) still blocks
hours and is not counted as load; a published week a duty collides with is
not changed; a soldier cannot be on two duties a day; deleting a מכלול
removes its duties with it, history included (the grouping is what owned
them).

## D45 — Many teams at once: fewer round trips, more API processes, no PgBouncer *(extends D35, D39)*

With many teams signed in, pages stalled waiting on PostgreSQL. The cause
was not the data -- a hundred teams is a small database -- but the queue in
front of it: one API process, sixteen pooled connections, and every
repository call paying up to four round trips (the pool's health check,
`BEGIN`, the query, `COMMIT`) while holding a connection. `get_schedule`, read on
every page and after every write, was three such calls.

- **A single statement runs in autocommit** (`database.single_statement`,
  used by `RepositoryBase._all`/`_execute`). It was its own transaction
  already; Postgres now wraps it implicitly. Inside `atomic()` or a job's
  bound connection it joins that transaction as before.
- **The checkout check is skipped for a connection returned in the last two
  seconds** (`dal/pool_hooks.py`); one idle longer is still checked, so a
  database restart is noticed. The return hook puts `autocommit` back off.
- **`get_schedule` sends its three queries in one pipeline.**
- **`team_profile()` sends the document only when it changed**, keyed on
  `(revision, updated_at)` per process (`profile_cache.py`). The row is
  read every time, so another process's save is seen on the next read;
  nothing read inside `atomic()` is kept.
- **The API runs several processes** (`WEB_CONCURRENCY`, four in compose)
  beside the separate worker, and PostgreSQL gets sized settings, 200
  connections and `pg_stat_statements` (`docs/SCALING.md`).

Measured against the repository on one host with 0.5 ms added per network
hop: `get_schedule` 35 -> 6 ms, a single-row read 10 -> 3 ms, and a
three-read page under 64 threads on one pool of 16 from 98 to 219 per
second.

**PgBouncer in transaction mode was considered and refused.** The job
claim and the model slots hold *session* advisory locks, `LISTEN` needs a
session of its own, and `search_path` is set per connection -- each of
them breaks when consecutive transactions land on different server
connections. Sizing `max_connections` to the processes is enough at this
scale.

What this gives up: a request still borrows a connection per statement
rather than one per request -- a request may call the model between two
reads, and holding a connection across that would bring back the pool
exhaustion this decision is about.

---

## D46 — The מכלול commander's agent speaks to every משמרת, and duties are spread wide *(extends D43, D44)*

**Context.** The commander's screen looked like a separate product: a page
title over a small board, the agent on a page of its own that spoke to one
משמרת at a time (entering it swapped the browser's team cookie), and the
duties drawn as a table of their own. And "מלא בהוגנות" ranked by count
first and spacing fifth, backwards only, so equal counts put a soldier on
duty day after day.

**Decision.**

- **The commander's screen is the משמרת's control room, a level up**: the
  same sidebar, board head, tiles, filter bar (משמרת, shift type, soldier,
  "רק חוסרים"), cards, and the agent in the resizable drawer opened from
  the guard. The duties page is drawn on the same grid and cards.
- **One pane, one conversation per משמרת.** `/api/complex/teams/{id}/chats`
  serves the manager-chat routes to the commander on their own cookie,
  the team named by the path and checked against the מכלול
  (`guards.commander_in_team`) -- the one place a team id comes from a
  path outside the operator console, because the commander acts on every
  משמרת by design. The session is the one "כניסה לניהול" gives
  (`commander-<id>` chats), the middleware bills the team's model quota,
  logs the actor as `commander:<id>` and tells the team's commander, as
  for any commander write.
- **"כל המכלול" routes a sentence in code** (`bl/complex_routing.py`,
  `POST /api/complex/route`): a משמרת it names, else the משמרת of a
  soldier it names (full name, or a first name unique in the מכלול), else
  every משמרת -- or the משמרות the commander picked. Each agent answers in
  its own conversation; each plan is approved on its own and applies in
  its משמרת only. There is no cross-משמרת plan: each has its own rules
  and solver, and one approval spanning several would be a write no
  single audit answers to.
- **Duties are spread wide.** The fill keeps every soldier at least
  `MIN_GAP_DAYS` (6) from their other duties, stored future ones included,
  while anybody else is free; a closer pick says so in its reason. Among
  equals the widest gap wins.

**What this gives up.** A sentence about two soldiers in two משמרות goes to
both agents with the whole sentence, and each acts on its own soldier; a
sentence that names nobody reaches every משמרת and costs one turn each.

---


## Open

- *(none)* — the Python version is settled at **3.11** (D30).

## D47 — A reserve unit's staffing standard is structured, and its roster comes in from its own app *(extends D34)*

A reserve unit moving over from its own roster app (groups א–ח, each staffing
its own 12-hour day and night shifts) brought four rules this product could
not state, and a roster it should not have to retype.

**The standard lives in one profile block, `unit_policy`, and on each
person** (`bl/audit/unit_policy.py`, read by the solver and the audit alike):

- **Role counts.** A role listed N times in a shift's `required_roles`
  needs N holders, and one person fills one role seat (a maximum matching,
  `cover`). Before, a role was satisfied by any one holder, so "three
  radio operators" could not be said.
- **Fallback roles.** `role_fallbacks[role]` names roles whose holders may
  fill a seat first-hand holders cannot, priced above a soft wish
  (`solver/staffing.FALLBACK`) and reported as a notice.
- **The weak per shift.** `max_weak_per_shift` caps people of `competence`
  "weak" on one shift as a hard constraint, beside the competence balance
  that already pulls each shift toward the team's average. Competence never
  changes how many shifts someone gets.
- **Dated qualifications.** `qualifications: [{role, last_active}]` count as
  roles held. One older than `qualification_validity_days` (90) is a notice,
  never a bar: the unit renews it by training, not by being left off.
  Working a shift renews it too: the window runs from the later of
  `last_active` and the person's last shift worked (the setup screen reads
  every period, `bl/qualification.py`; the audit, the shifts earlier in the
  period it is auditing), so nobody retypes the date after every shift.
  The setup screen colours a person by it — only one with a dated row.
- **Shifts per week.** `weekly_shifts` (reservists, `service_type` reserve),
  `weekly_shifts_officers` and `weekly_shifts_ncos` (selected by each person's
  optional `rank_group`) are team-wide defaults beside the legacy
  `weekly_shifts_regular` fallback and each reservist's own
  `reserve_days_per_week`/`reserve_min_days`: the
  maximum is hard, the minimum priced and applied only to whole weeks of a
  span, Sunday to Saturday. `weekly_shifts_overflow` (team-wide, 0 unless
  set) lets the solver go that many shifts past a maximum, each one priced
  above everything but coverage so it is taken only for a seat nobody else
  could fill, and noted in the build; past it the seat stays empty. The
  audit's `weekly_shifts` warns on each shift over the maximum, dated on
  that shift so its card says so, and says when it is past the overflow too
  (a hand placement can be).
  Any soldier may carry their own `min_weekly_shifts` / `max_weekly_shifts`,
  which win over their service type's, each on its own (blank is the
  team's). Setup edits the סדיר (`weekly_shifts_regular`) and מילואים
  (`weekly_shifts`) numbers in "גבולות עומס ומנוחה", and each soldier's in
  their card; the rest of `unit_policy` still saves through untouched.

None of this is a structured *rule vocabulary* (D2): these are numbers on a
setup form, like `audit_policy`, not the manager's sentences.

**The roster import from the unit's own app was removed.** It read that
app's CSV export or paste format (`POST /api/profile/import-roster`) and
saved it as a profile. It is gone from the setup screen and the API; a
roster is typed in setup, or read from any sheet by the generic unit reader
(`importer/unit.py`). A unit with no weekend anchor leaves its people
ungrouped, which means no rotation, and first setup does not demand a
group it would have no cycle for.

---

## D48 — A replacement is searched in stages: role and post first *(refines D36)*

The manager's rule for replacing a soldier: first a holder of the same role
from the shift itself, who is free; then the same role from another place;
only then anyone else who fits. Ranking every clean cover by load alone
offered a lighter stranger ahead of the soldier's own crew-mate.

So `placement/tiers.py` puts every candidate in a stage before the load is
asked: **0** — shares a role with the leaving soldier and belongs to this
post; **1** — shares the role, from another post; **2** — everyone else the
placement checks pass. A *post* is the shift's `purpose` when it states one
(two shifts with one purpose are one place at different hours), else the
shift itself. Someone *belongs* to it when the period has them on it, or
their `eligible_shifts` names it — an empty list means "every shift" and
says nothing about where they belong. A leaving soldier with no role leaves
no role to match, and the stages are the post alone.

The stage sorts before the candidate cap, so a holder of the role is never
cut in favour of a lighter stranger; inside a stage the order is the fair
one it always was. The changes tab and the chat's candidate cards head each
stage, and the fair pick is the lightest of the earliest stage with a clean
cover. Stage 2 stays listed so the manager is never left with nothing.

---

## D49 — A soldier can be switched off without leaving *(beside the departure)*

Reservists come and go week by week, and a departure (`inactive_from`) was
the wrong tool for that: it reads as "left", archives the person, and
taking them back meant undoing it. Every roster card now carries an on/off
switch, stored as `on_duty` on the person. Only an explicit `false` is off;
a row that never had the field is on.

**Off means not taken into account at all.** The build marks the person
hard-unavailable on every date (`scheduler/availability.py`, reason
"כבוי/ה — לא משתתף/ת בשיבוץ"), so the solver never makes a variable for
them and fairness gives them no target. The placement check, a hand
placement, a chat plan and a role expanded to its holders refuse them
(`shared.out_of_service`).

**Switching is a profile save, absorbed like D37.** Switching off vacates
the person's rows in each draft from today on — hand-placed ones too, each
logged with the reason "החייל/ת כובה/תה ברשימת כוח האדם" — and refits the
draft around the gap with `keep_existing`. Switching on reads as a new
soldier and fits them in. A published week, or one with a build already
running, is left as it is and named, as for any absorbed save.

**Existing teams were migrated once.** Whoever was out of the roster on
the day of the upgrade (an `inactive_from` on or before today, or a Magen
Merkava soldier marked "לא זמין/ה:" from a call-up still ahead) came back
switched off, and the Magen Merkava builder now switches such soldiers off
instead of ending them; the migration records itself in `deployment_state`, so a
soldier departed afterwards is never brought back by a restart. The
departure itself stays, for someone who really left.

---

## D50 — Redis keeps the heavy board reads until the team writes *(amends D35)*

The operator asked to put Redis in front of the board's heavy reads and take
load off PostgreSQL. Those reads are several queries and a full audit each
— the management overview, the stats panel, a day, a week, a span of weeks,
a period by id — and they are read far more often than they change: every
tab switch, every poll after a write, every member opening the share link.

**PostgreSQL stays the only source of truth** (D35). Redis holds copies
only, and every key in it may be thrown away at any moment. The throttle,
the live signals and the model queue stay where D35 put them.

**What is cached** is wrapped at the routes (`api/routers/schedules/`):
`/overview`, `/current`, `/at`, `/between`, `/stats` and `GET /{id}`, keyed
by team, the arguments, the role (a member reads published periods only)
and today's date. The value is stored as the JSON the route returns, so a
hit and a miss answer the same shape. The commander's combined board
(`/api/complex/board`) reads each team's span through the same entry
(`CachedPeriods`), so it and the team's own month view share one copy per
team and are retired together.

**Invalidation is by version, and every write is noticed at the cursor.**
Finding every write by hand — a route, a job checkpoint, a commander's duty
written into another team — is how a cache comes to show a board that is no
longer true, so it is not done by hand:

- Every pooled connection uses `write_marks.TrackingCursor`, which marks a
  statement that writes (by its first word) with the team of the work in
  progress (`current_team()`, set per request by the middleware and per
  job by the worker). With no team in context — the operator console, a
  commander's route, start-up — the mark is `""`, which means every team.
  Tables no cached read looks at (the job queue, login attempts, the
  deployment's shared values, chat turns) are not marked.
- The marks are told **after the commit and before the response**: when the
  `connect()`/`single_statement()` block ends, or when a job's borrowed
  connection commits. Not from the pool's return, which psycopg_pool runs on
  its own thread a moment later — a screen re-reading right after its own
  write would otherwise get the old version.
- Telling touches Redis only. The hub reads the settings it holds
  (`store.peek()`), never `store.get()`, which polls the shared settings
  from the database: a read taken inside a write's invalidation is a second
  connection while the first is being told about, and it deadlocked the
  pool in testing. A listener's own statements are never told back to it.
- Each team has a generation counter, and the deployment one more. A cached
  read's key carries both, so a write retires everything its team cached
  with one `INCR`. A read that started before a write and finishes after it
  lands under the old generation, where nobody asks again. A counter Redis
  evicted starts again from the clock, so it cannot revive an old read.

**Never required, never wrong for long, never waited for.** With no Redis,
a TTL of 0, or a command that fails, the read goes to PostgreSQL exactly as
before. No request waits for a connection: the hub connects on a thread of
its own and answers "not connected" meanwhile, so a Redis that is down never
costs a read or a write its connect timeout. A write
that could not reach Redis leaves a debt that bumps the deployment's
counter before anything cached is trusted again; a fresh process starts
owing it, and the debt is paid the moment a connection is made — a worker
that only writes leaves nothing stale behind. `redis_cache_ttl_seconds` (default 300, at most a day) bounds what
that cannot cover, such as a process that cannot reach Redis while others
can.

**The connection is the one D33 had**, back in the runtime settings and the
operator console's "מערכת" tab: URL, host, port, username, password (masked),
and the key prefix. **Every key starts with the prefix** —
`<prefix>:cache:read:…` for reads, `<prefix>:cache:generation` and
`<prefix>:cache:team:<id>:generation` for the counters — so one Redis can
serve several deployments or other applications, and the panel counts this
deployment's keys by SCAN under it. A save reaches every replica through
the shared settings (D39).

**An empty saved connection means the env's.** Every save writes every
field, so a deployment that saved anything before `PAKASH_REDIS_URL` was set
held an empty URL in its file and its shared row, and the env value was
never read again. With no URL and no host saved, the connection fields come
from env (`redis_fields.env_when_unset`); one saved in the panel still wins.
To keep the env's Redis but stop caching, set the TTL to 0.

## D51 — Fairness remembers eight weeks *(extends D34; amends "the last two weeks")*

The manager asked that fairness look further back than the fortnight the
solver used to see. A soldier who carried the nights in weeks three to six
was asked for an even share again as soon as two weeks had passed, and the
history read stopped after 300 rows — about a month for a team of thirty —
so a wider window would not even have been read.

**The fixed rows stay as they were.** The last fourteen days still count
in every rule (rest, runs of days, the week) and in the load. **The
ledger** (`solver/ledger.py`) carries what is older, into the evenness only:
eight weeks by default (`audit_policy.fairness_lookback_weeks`, 0 turns it
off, at most 12), the four weeks before the span whole and the older ones at
half. It reaches the solver through `carried`, the same entry מכלול duties
use, so it is never a fixed row and never counted in demand twice.

**Weeks a soldier was not there are filled at the team's own rate.** A
newcomer, or someone back from a long absence, did not refuse the weeks
before their first row: for each of those weeks they are credited what the
team carried per person. Without it, a soldier who joined this week was
owed every night the others had carried over two months and was handed all
of them in one build (a test pins exactly that: 6 of 6 nights before, 2 of
6 after). A soldier with no row anywhere in the window is read the same way.

**The history is read by date.** `AssignmentHistory` reads every earlier
period back to the ledger's widest window (12 weeks); the row limit is now
only a guard against a runaway history. מכלול duties are read over the
same window, and the days older than the fixed rows join the ledger.

## D52 — A shift weighs what the manager says it weighs; a night 1.5 *(amends D34's "an even number of shifts")*

The manager said a night is worth more than a day shift. Load stays counted
in shifts, not hours (a soldier on base is not on the clock), but each shift
now counts by its `load_weight` (`audit.roster.load_weight`): 1.5 for a
night by default (`is_night`, but not an on-call night — a night someone is
only available is not a night worked), 1 for anything else, or one of
0.5–1.75 chosen on the shift in setup ("משקל עומס"). Nights are still evened
on their own as well, so whoever carried the nights both does fewer nights
next and fewer shifts in all.

**The list stops at 1.75 on purpose.** Moving one shift of the heaviest
weight from the most loaded soldier to the least loaded saves 975 in the
objective, nights included; a soft wish costs 1,000. At 2 a wish would be
broken to even out one night. A test holds the inequality.

The same weight is read wherever load is: the evenness and its capacity
estimate, the price of keeping a row in place (D37), the ledger (D51), and
the stats panel, whose `load` is now the weighted shifts plus מכלול duty
days (`weighted` per person beside the plain count).

## D53 — A new week keeps the shape of the last two, and a rebuild keeps what stands *(extends D37)*

The manager asked that a new schedule resemble the weeks before it rather
than change everything. Two cases, two answers:

- **Rebuilding days already built** now keeps the existing rows by default:
  "שמירה על השיבוץ הקיים" in the build dialog starts ticked (D37's held
  phase does the rest). Unticked, the days are built over as before.
- **A new week** rewards each placement that repeats the soldier's own
  pattern — the same shift on the same weekday in each of the last two
  weeks (`solver/continuity.py`). The reward is the smallest price in the
  model (30 a week, 60 on `audit_policy.continuity: "high"`, 0 on `"off"`):
  below one shift of evenness at the lightest weight and below any gap
  between shifts, so it only chooses among schedules that are otherwise as
  good. It does not keep whoever carried the nights on them; the evenness
  and the ledger move them far more strongly. A build reports
  `continuity_kept` of `continuity_rows` in its metrics.


## D54 — A team of thirty or more is solved in chunks of shifts *(extends D34)*

> Amended by D63: on-calls come after the regular shifts, and shifts whose
> people stand nothing else are one chunk.

The manager asked that a large משמרות — thirty people and up — be solved
in chunks rather than all at once: the shift types in alphabetical order,
in pairs or more, each chunk scheduled on its own.

One model over every shift of forty people and four weeks does not get far
inside the time limit; two smaller ones do. `solver/chunks.py` splits the
span's shift types alphabetically, two to a chunk (a shift left alone joins
the chunk before it, so no chunk is a single shift), and solves them in
order. A chunk sees every pin and everything the earlier chunks placed as
fixed rows — the mechanism a shift-narrowed build already used — so rest,
runs of days, weekly limits, request limits and the load each person
carries all cross chunks, and the last chunk evens what the first handed
out. The time limit is divided by placements to decide, so a chunked build
takes what a whole one did. The build is answered as one: one audit, one
set of coverage notes, `metrics.chunks` for each chunk's own numbers.

Measured on the benchmark's `large` team (40 people, 4 shifts, 4 weeks, 4
threads), whole → chunked:

| limit | shift spread | night spread | short rests | soft absences broken | prefers met |
|---|---|---|---|---|---|
| 10s | 20–25 → 11–14 | 19–20 → 5–9 | 36–39 → 15–23 | 14–16 → 5 | 71–77% → 41–71% |
| 30s | 9 → 4 | 13 → 4 | 8 → 3 | 0 → 1 | 77% → 71% |
| 60s | 3 → 6 | 6 → 4 | 2 → 0 | 0 → 1 | 77% → 71% |

So at the limits a build actually runs with, chunks are markedly more even
and better rested; given a minute the whole model catches up, and it stays
somewhat better at `prefer` wishes that reach across chunks. What a chunk
cannot see is what a later chunk will need: a soft request counted across
shifts of two chunks (`balance`, a soft `max_count`) is weighed by each
with the earlier rows as given, not jointly.

**The manager watches it happen.** A running build names the chunk it is
on in the banner ("משבצים את המשמרות בוקר, לילה (חלק 1 מתוך 2)…"), and
each solved chunk is written to the board before the next one starts, so
the grid fills shift pair by shift pair instead of all at once. The span's
checkpoint still writes the whole span at the end; a chunk already on the
board when a span fails or is stopped stays as ordinary draft rows and is
rebuilt when the span is run again.

The threshold and chunk size are constants (`chunks.MIN_PEOPLE`,
`chunks.SHIFTS`) and arguments of `generate_span`; zero solves whole.

---

## D55 — The worker door picks from claimed names *(amends D25)*

At the boss's request, a worker at the front door no longer types their name:
they pick it from a list. D25 typed it so the public page would not publish
every team's roster; this narrows what is published rather than ignoring that.

**The list is claimed names only.** `GET /api/employee/signin/names?team_id=`
returns the names that are both on the team's current roster and claimed —
exactly the ones `/signin` can reach. An unclaimed name would be a dead end at
this door (claiming still needs the share link, D14/D25), so it is not listed,
and the page never shows who on the roster has not registered. A claim left
behind by someone no longer on the roster is not listed either.

**What is now public.** Anyone who opens the site can see, for each team, the
names of its workers who have set a passcode. That is the price of the
picker, accepted deliberately. Passcodes, hashes and last-seen times are
never in the answer.

**What is unchanged.** `/signin` still answers a wrong passcode and an
unclaimed name identically, and still shares `/login`'s throttle key, so the
list makes guessing no faster per name. A suspended team lists no names, the
same answer as a team nobody has registered in, so the list does not reveal
suspension to someone who has not proven they belong.

## D56 — A משמרת may be shared by several מכלולים, each with view or edit *(amends D43)*

**Context.** D43 put a משמרת in at most one מכלול, and the console refused
to link one already taken. Units asked for one משמרת to show in more than
one מכלול, and for the operator to say what each of them may do there.

**Decision.**

- **Links are their own table.** `complex_teams (complex_id, team_id,
  access)` replaces `teams.complex_id`; a database from before is moved
  once, each old link becoming an editing one, and the column is dropped
  so nothing reads a second answer.
- **Each link is `edit` or `view`, set by the operator** in the console's
  מכלול dialog, per משמרת (עריכה / צפייה). A membership edit that sends no
  access keeps each kept link's access; a new one edits.
- **Edit is everything D43 gave.** Entering, the agent and its routing,
  statistics, changes, publishing and duties. Several מכלולים may each edit
  the same משמרת; every write is logged and noticed under that commander's
  own `commander:<id>`, and the משמרת commander's banner names each מכלול.
- **View is the combined board and "המשמרות" only.** The band shows "צפייה
  בלבד" in place of "סוכן" and "כניסה לניהול". The guards check edit, not
  membership: `team_in_complex` (entering, the commander's chat routes, an
  entered cookie re-checked per request) and the duty write's SQL guard both
  require `access = 'edit'`. Entering a viewed משמרת is a 403, since the
  commander already sees it. Turning a link to view ends an entered session
  on the next request, as unlinking does.
- **A soldier still stands one duty a day,** whichever מכלול set it: the
  unique key was always the team's. The fair fill counts and spaces a
  soldier by their duties from every מכלול (`teams_complex_duties`); the
  balance still reports this מכלול's own. A link turned to view, like one
  removed, drops that מכלול's duties from today on.

**What this gives up.** Two מכלולים editing one משמרת can overwrite each
other: there is no locking, as there was none between a מכלול and the
משמרת's own commander (D43). A viewing מכלול sees drafts as well as
published weeks, as the combined board always has.

## D57 — An organic team keeps its people; the מכלול schedules them *(amends D43, D44, D56)*

**Context.** Units have organic teams (צוותים אורגניים): a commander who
approves their soldiers' leave and tasks, while the shifts those soldiers
stand belong to the מכלול, some of them shifts only that team is cleared
for. Until now a team owned both its people and its board, and a link
(D56) gave the מכלול all of it or only a look.

**Decision.**

- **A third kind of link, `organic`,** set by the operator beside עריכה and
  צפייה. The team holds its roster, how each soldier goes home, leave and
  tasks, all under its own commander. It has no schedule of its own, and the
  מכלול commander cannot enter it. A team is organic in one מכלול at most.
- **The מכלול's own schedule is an ordinary team row** (`teams.pool_of`),
  "סידור <מכלול>", opened when the first organic team joins and hidden from
  every picker of teams. The board, the solver, the audit and the agent
  serve it unchanged; only the מכלול commander enters it.
- **Its roster is never typed.** `bl/complex_roster.py` writes it from the
  organic teams after every save in any of them, in the same transaction.
  `complex_people` says who each name is (two teams may each have a דנה).
  The schedule keeps only what is its own about a person: the shifts they
  may stand, and special-shift permissions. Each person goes home by their
  own team's rotation.
- **Leave and tasks are read live, never copied**, so an approval blocks on
  the next read. One approved over a draft shift vacates it; a published
  week is left alone and the audit flags it.
- **A shift may be limited to teams** (`allowed_teams`, empty is everyone).
  The solver never places against it. A hand placement is warned, not
  blocked, like any other ineligible one (D3).
- **A מכלול duty for an organic soldier waits for their commander**
  (`complex_duties.status`). While pending it holds its seat, so it is not
  offered twice, and blocks nothing. A rejection needs a reason, which the
  מכלול commander reads on the card; the seat is free again.
- **A soldier may submit a task** beside leave (`constraint_requests.kind =
  'duty'`, with hours). Approval writes one `duties` row per day. This is
  open to every team, not only organic ones.

**What this gives up.** Organic soldiers cannot offer swaps, since two teams'
commanders would each own half of one. A team with placements from today on
cannot be turned organic until they are cleared. An organic commander has no
agent and no builder: there is no board of theirs to act on.

## D58 — A soldier's advanced options, and special shifts that need a permission

**Context.** Units asked to record, per soldier, their הכשרת יסוד, their צוות,
a standing wider than "נחפף/ת", whether they do nights, and who may stand
the special on-call shifts — without making the soldier's card longer.

**Decision.**

- **One closed drawer per soldier**, "אפשרויות מתקדמות", in setup and in the
  roster's form. Closed, its line says what is set. רמה מקצועית moved into it
  for everyone who had it in a drawer before.
- **הכשרת יסוד and צוות are free text and steer nothing** (`basic_training`,
  `squad`).
- **One standing per soldier, not per shift** (`shift_qualification`):
  מוסמך/ת ונחפף/ת, מוסמך/ת בלבד, לא רלוונטי/ת למשמרת. Both qualified values
  stand alone and fill a seat; they differ only in what they record.
  נחפף/ת stays the מעמד it was (`service_type: overlap`, beside a trainer, no
  seat), and the drawer's list moves the מעמד when it is picked.
- **Three answers close shifts, in one place** (`bl/soldier_standing.py`, read
  by `shared.role_qualified`): not relevant closes all of them,
  `works_nights: false` closes nights by the clock but not an on-call, and a
  shift marked `requires_permission` is open only to soldiers whose
  `special_shifts` name it — an empty allowed-shifts list is not a
  permission. The solver never places against them and an empty seat's note
  names them. A hand placement is warned, not blocked, like any other
  ineligible one (D3).
- **Nothing changes for a roster saved before**: everyone works nights, no
  shift is special. A change applies to the next build.

## D59 — A workplace says how many shifts a day one person may stand

**Context.** The solver, the audit, a hand placement and publishing each
refused a second shift on one date. Units whose on-call sits beside a regular
shift (a morning and that day's כונן לילה) do it every day.

**Decision.**

- **`audit_policy.max_shifts_per_day`**, 1 to 4, beside the rest and hours
  limits in setup. Unstated is 1, so nothing changes for a saved workplace.
- **All four gates read the one number**: the solver's cap, the audit's
  `double_booked`, the placement check and `publish`.
- **Shifts that overlap stay apart whatever it says.** The solver forbids
  them through the rest rule, and a hand placement over one still blocks.
- **A rule about going home no longer needs everybody on a cycle.** "אין
  לשבץ X לפני יציאה הביתה" and its return twin skip whoever has no exits or
  stands no shift; anyone else without a computable cycle still leaves the
  rule uncompiled rather than half enforced.

## D60 — Everybody in a מכלול can look inside its organic teams *(amends D57)*

**Context.** With organic teams the מכלול commander saw only a name and a
count of soldiers, and a soldier saw the מכלול's board but not who is where.

**Decision.**

- **The מכלול commander opens any organic team to read**
  (`GET /api/complex/organic/{team_id}`): each soldier day by day — shifts,
  drafts included, leave and tasks with their reasons, home days, how they go
  home — and the requests still waiting for the team's commander. Entering
  the team, and deciding anything in it, stays refused as before.
- **A signed-in soldier of an organic team reads every organic team of the
  מכלול** (`GET /api/employee/teams`): published shifts, who is home and who
  is away. The server leaves out colleagues' reasons, what they only prefer,
  their requests, notes and rotation, and every draft (D14, D16). The team
  comes off the cookie.
- **An organic team's commander reads the other teams the same way**
  (`GET /api/complex/other-teams`, "שאר הצוותים"): published only and without
  reasons. Reasons and drafts stay with each team's own commander and the
  מכלול commander.
- **The share link alone does not show this.** It carries no identity (D10);
  it keeps showing the published board.

## D61 — A מכלול duty says which מעמד may stand it *(extends D44)*

**Context.** Officers may stand some duties and not others, and the reverse.
Every duty was open to every soldier, so "מלא בהוגנות" offered an officer for
the kitchen and a conscript for קצין תורן.

**Decision.**

- **`complex_duty_types.allowed_statuses`**, a list of the מעמד values a
  soldier's card already carries: קצין/ה, נגד/ת, סדיר, מילואים, נחפף/ת, אע״צ,
  הצ״ח. Empty is everyone, so nothing changes for a saved duty. No second
  notion of rank is kept: `values.status_of` reads `service_type` and
  `rank_group` exactly as the card does.
- **A seat against it is refused**, by hand, from a suggestion or for an
  organic team alike. A shift only warns (D3), but this rule is the מכלול
  commander's own, and they change it in the same screen.
- **The fair fill never proposes against it**, and within a day fills the
  duty open to the fewest soldiers first, so a duty anyone may stand does not
  use up the one officer another needs. A seat nobody may stand is reported.
- **Recording a duty already stood checks nothing**: it is a fact.
- **Narrowing a duty leaves the rows already seated.**

**What this gives up.** A soldier has one מעמד, so a reservist who is an
officer counts as מילואים. A duty for officers that such people also stand
has to be opened to all of מילואים.

## D62 — A whole עמדה is read at once, and a soldier reads the ones that concern them

**Context.** מכלול שקמה stands three posts (מובילט, מאייש, דלתא), each made of
several small shifts and on-calls. The board could be narrowed to one shift
type, never to "everything מאייש this week", and a soldier had either their
own shifts or the whole board.

**Decision.**

- **A post is the shift's `purpose`, else the shift itself** — the reading
  `placement/tiers.py` already uses for replacements, so no new field. In the
  browser it is `lib/posts.ts`. A workplace with no shared purpose sees no
  change at all.
- **The shift filter takes one shift or a whole post**, on-calls included, on
  the משמרת's board in every view and on the מכלול's.
- **"לפי עמדה" draws a row per post**, each day listing its shifts in the order
  of the day, with who is on them and what is missing. It only reads: placing
  and dragging stay on the ordinary board, which clicking a post's name opens
  filtered to it. It is drawn for a day and a week.
- **A signed-in soldier gets "רלוונטי לי"**: the published schedule for the
  shift types they may be placed on. The server names them (`my_shifts` on
  `GET /api/employee/me`) with the solver's own rule (`solver.rows.eligible`),
  so the page cannot call relevant a shift the solver would refuse. Nothing
  new is disclosed: the whole published board was already theirs to read, and
  no reason is shown (D14, D16).

**What this gives up.** "Relevant" is what they *may* stand, not what they
usually do: somebody with no list and no role limit sees every post.

## D63 — When people run out, the כוננות stays empty, not the shift *(amends D34, D54)*

**Context.** With כונן קוגנ added to שקמה, a build could leave "מאייש צהריים"
empty while both evening on-calls beside it were staffed. Every empty seat
cost the same, and a large team's chunks went by name, so "מאייש כונן…" took
its people before "מאייש צהריים" was weighed.

**Decision.**

- **An on-call is left empty before any regular shift.** The number of empty
  seats is settled first, as before; which seats they are is settled next:
  on-calls, then the latest in the plan. On-call is the shift type's own
  `is_on_call`. A team with no on-calls is priced exactly as it was.
- **In a chunked build the on-calls are the last chunks**, so there a regular
  shift may be filled at the cost of more than one on-call.
- **Shifts whose people stand nothing else are one chunk.** Only shifts that
  share people need splitting. A set that shares nobody with the rest and has
  fewer than `MIN_PEOPLE` people is a small team and is solved whole.

**Measured** on שקמה's setup, three weeks, three builds: 1–3 empty seats a
week of 98 before, none after. With two מאיישים fewer: six a week empty, all
of them night on-calls. On the 84-person radio team (no on-calls), without
its free-text rules: 65 → 61 and 72–73 → 69 short cells, the same range of
shifts per person, 4–5 → 7–8 seconds.
