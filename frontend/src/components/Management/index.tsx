"use client";

import {
  ArrowLeftRight,
  BarChart3,
  CalendarDays,
  Inbox,
  LayoutGrid,
  Moon,
  MessagesSquare,
  SlidersHorizontal,
  Share2,
  Sparkles,
  Sun,
  Users,
  X,
  Plus,
  Search,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";

import { Board } from "@/components/Board";
import { AgentGuard, CrewStage, randomGuard } from "@/components/Crew";
import type { Who } from "@/components/Crew";
import { HelpButton, useGuideSurface } from "@/components/Guide";
import type { ChecklistItem } from "@/components/Guide";
import { useTheme } from "@/hooks/useTheme";
import { rosterDayCycles } from "@/lib/dayCycles";
import { CommanderNotices } from "@/components/Complex/CommanderNotices";
import { ShareLink } from "@/components/Workspace/ShareLink";
import type { ChatPlan, ManagementOverview, Proposal, Simulation, TeamView } from "@/types";

import { AccountMenu } from "./AccountMenu";
import { AgentChat } from "./AgentChat";
import { useManagerChat } from "./useManagerChat";
import { chatStarters } from "./chatStarters";
import { useChatSplit } from "./useChatSplit";
import { ProfileGapsNotice } from "./ProfileGapsNotice";
import { LearnedFromChanges } from "./LearnedFromChanges";
import { ImportSchedule } from "./ImportSchedule";
import { Preferences } from "./Preferences";
import { RequestInbox } from "./RequestInbox";
import { ChangesPanel } from "./ChangesPanel";
import { RequestToast } from "./RequestToast";
import { ErrorToast } from "./ErrorToast";
import { RuleBlockDialog } from "@/components/Board/RuleBlockDialog";
import { SwapInbox } from "./SwapInbox";
import { Stats } from "./Stats";
import { TeamPanel } from "./TeamPanel";
import { useConstraintRequests } from "./useConstraintRequests";
import { useLiveInbox } from "./useLiveInbox";
import { useManagement } from "./useManagement";
import { displayDate } from "@/components/DateInput";

/** The manager's board-first workspace, opened once setup is complete.
 *
 *  The week remains visible while the agent and management tools open in a
 *  contextual drawer. Both render from the same `useManagement` state, so a
 *  shift moved directly or through the agent lands in one refetched world.
 *
 *  The decisions shaping every interaction are unchanged on both:
 *
 *  - **Changes are proposed, then confirmed.** Whether the manager drags a
 *    shift or types a sentence, the same two steps run and the same two
 *    reasons get recorded (D8). The drag is a nicer way to say what you want,
 *    not a way around saying why.
 *  - **Warnings inform, never block** (D3). The publish button is live
 *    regardless of what the audit found. */
export function Management({
  workspace,
  busy: workspaceBusy = false,
  onLogout,
  onRotateLink,
  onOpenManualSetup,
  autoGenerate = false,
  onAutoGenerateStarted,
}: {
  workspace: TeamView;
  busy?: boolean;
  onLogout?: () => void;
  onRotateLink?: () => void;
  onOpenManualSetup?: () => void;
  autoGenerate?: boolean;
  onAutoGenerateStarted?: () => void;
}) {
  // The manager chat is the only agent surface; there are no automatic briefings.
  const state = useManagement();
  const generate = state.generate;
  const { theme, toggle } = useTheme();
  // The board stays put. Management tools open beside it, so the manager
  // never has to remember which cell they were discussing with the agent.
  const [view, setView] = useState<ManagerView>("board");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const { workspace: workspaceRef, share: chatShare, resizing, handle: resizeHandle } = useChatSplit();
  const [chatSearch, setChatSearch] = useState("");
  const [chatPreview, setChatPreview] = useState<Proposal | null>(null);
  const [chatSimulation, setChatSimulation] = useState<Simulation | null>(null);
  const [chatWeek, setChatWeek] = useState<{ date: string; n: number }>();
  // The day the board opened the agent on, if any. Counted like `suggested`
  // so opening the same day twice still focuses the composer.
  const [focusDay, setFocusDay] = useState<{ date: string; n: number }>({ date: "", n: 0 });
  const refresh = state.refresh;
  const boardRefresh = useRef<((date?: string) => Promise<void>) | null>(null);
  const registerBoardRefresh = useCallback((reload: ((date?: string) => Promise<void>) | null) => {
    boardRefresh.current = reload;
  }, []);
  const onChatApplied = useCallback(async (plan?: ChatPlan) => {
    const date = plan?.operations[0]?.date || plan?.starts_on || plan?.constraints[0]?.date;
    await boardRefresh.current?.(date);
    await refresh(true);
  }, [refresh]);
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      // Below 1100px the drawer is a sheet over the board, so it waits to be opened.
      if (window.matchMedia("(min-width: 1100px)").matches) setDrawerOpen(true);
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  const [section, setSection] = useState<ManagerSection>("agent");
  const openAgent = useCallback((date?: string) => {
    if (date !== undefined) setFocusDay((previous) => ({ date, n: previous.n + 1 }));
    setView("board");
    setSection("agent");
    setDrawerOpen(true);
  }, []);
  // A focus day belongs to the week it was opened from. Paging to another
  // week drops it, so the agent is never told about a day off screen.
  const focusDate = focusDay.date && inWeek(focusDay.date, state.focusedWeek) ? focusDay.date : "";
  const agent = useManagerChat(workspace.id, state.focusedScheduleId, state.focusedWeek, focusDate, onChatApplied);
  // The agent is one of the two guards, rolled again for every conversation
  // and every time it steps back into the corner — never while it is open,
  // so the chat shows the guard that was pressed.
  const agentOpen = drawerOpen && section === "agent";
  const [agentWho, setAgentWho] = useState<Who>("him");
  const rollAgent = useCallback(() => setAgentWho(randomGuard()), []);
  const chatId = agent.chat?.id;
  useEffect(() => {
    if (agentOpen) return;
    const frame = requestAnimationFrame(rollAgent);
    return () => cancelAnimationFrame(frame);
  }, [agentOpen, rollAgent]);
  useEffect(() => {
    if (chatId === undefined) return;
    const frame = requestAnimationFrame(rollAgent);
    return () => cancelAnimationFrame(frame);
  }, [chatId, rollAgent]);
  // Pending constraint requests, polled here rather than inside the inbox so
  // the tab can count them and a new one pops up wherever the manager is.
  const requests = useConstraintRequests(section === "requests" && drawerOpen);
  const { dismissArrivals } = requests;
  // Bumped when an employee answers or withdraws a swap, so the swap inbox
  // re-reads without waiting for the manager to reopen it.
  const [swapsVersion, setSwapsVersion] = useState(0);
  useLiveInbox({
    requests: requests.reload,
    swaps: () => setSwapsVersion((version) => version + 1),
  });
  const openRequests = useCallback(() => {
    setView("board");
    setSection("requests");
    setDrawerOpen(true);
    dismissArrivals();
  }, [dismissArrivals]);
  const [shareOpen, setShareOpen] = useState(false);
  // The import flow. Opening it writes nothing; its own confirm is what
  // persists (D7).
  const [importOpen, setImportOpen] = useState(false);
  const [autoGenerating, setAutoGenerating] = useState(false);
  const autoGenerationStarted = useRef(false);
  // A sentence the briefing offered, on its way to the composer. Held as a
  // counter alongside the text so clicking the same suggestion again re-seeds
  // the box after the manager has edited it.
  const [suggested, setSuggested] = useState<{ text: string; n: number }>({
    text: "",
    n: 0,
  });

  const overview = state.overview;
  // Which of the three banner states a build is in, or none. Read from the
  // stored job rather than from whether this browser happens to be polling:
  // a period left half-built by a closed tab is still a job, and the manager
  // needs to be told so on the next visit.
  const buildState =
    state.generation &&
    state.generation.status !== "complete" &&
    !state.generation.dismissed
      ? state.generation.status
      : "";
  const buildId = overview?.schedule?.id ?? "";
  // Why the build stopped, in the manager's own language. The per-day error
  // was recorded from the first version of this feature and never rendered,
  // so a build that failed for a fixable reason — a model timeout that only
  // a setting can widen — read as an unexplained "היצירה נעצרה" and left the
  // manager with nothing to do but press retry and watch it fail again.
  const buildError =
    state.generation?.days?.find((day) => day.status === "failed")?.error ?? "";
  // Legacy profiles may carry unresolved setup topics. Keep the checklist
  // useful until the manager saves them through the profile editor.
  const completeness = overview?.profile?.completeness;
  const openTopics =
    completeness && !completeness.complete
      ? completeness.missing_topics.length + completeness.open_points.length
      : 0;
  const schedule = overview?.schedule ?? null;

  // Whether this manager has opened the team link from this browser. Nothing
  // on the server records a link being *handed out*, so the first-steps list
  // can only know it was looked at — which is the step it is nudging toward.
  const sharedKey = `pakash-link-opened:${workspace.id}`;
  const [linkOpened, setLinkOpened] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      try {
        if (localStorage.getItem(sharedKey)) setLinkOpened(true);
      } catch {
        /* Storage blocked: the step simply stays open. */
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [sharedKey]);
  const openShare = useCallback(() => {
    setShareOpen(true);
    setLinkOpened(true);
    try {
      localStorage.setItem(sharedKey, "1");
    } catch {
      /* A convenience only. */
    }
  }, [sharedKey]);

  const showBoard = useCallback(() => {
    setView("board");
    // Below 1100px the drawer covers the board rather than sitting beside it.
    if (!window.matchMedia("(min-width: 1100px)").matches) setDrawerOpen(false);
    window.scrollTo({ top: 0 });
  }, []);

  // The first steps, read off the overview. Each one is ticked by the
  // workplace actually being in that state — never by the list itself — and
  // each action only navigates to where the step is done.
  const periods = overview?.periods ?? [];
  const coverage = overview?.stats?.coverage;
  const checklist: ChecklistItem[] = overview
    ? [
        {
          id: "teach",
          label: "ללמד את משמרות זהב על היחידה",
          done: openTopics === 0,
          detail: openTopics ? `${openTopics} נושאים עוד חסרים בפרופיל` : "הגדרת היחידה הושלמה",
          actionLabel: "להשלמה",
          onAction: onOpenManualSetup,
        },
        {
          id: "week",
          label: "לפתוח סידור לשבוע",
          done: periods.length > 0 || Boolean(schedule),
          detail: "עם הסוכן או ידנית",
          actionLabel: "ללוח",
          onAction: showBoard,
        },
        {
          id: "fill",
          label: "לאייש את כל המשמרות",
          done: Boolean(schedule && coverage && coverage.required > 0 && coverage.unfilled_slots === 0),
          detail: schedule && coverage
            ? coverage.unfilled_slots
              ? `${coverage.unfilled_slots} משמרות עוד פתוחות השבוע`
              : "כל המשמרות מאוישות"
            : "אחרי שנפתח שבוע",
          actionLabel: "ללוח",
          onAction: showBoard,
        },
        {
          id: "ask",
          label: "לשאול את הסוכן שאלה ראשונה",
          done: agent.chats.length > 0,
          detail: "למשל: ‘מה חסר לפני פרסום?’ — שאלה לא משנה דבר",
          actionLabel: "לנסות",
          onAction: () => {
            setSuggested((previous) => ({ text: "מה חסר לפני פרסום השבוע?", n: previous.n + 1 }));
            openAgent();
          },
        },
        {
          id: "share",
          label: "לשתף את קישור הצוות",
          done: linkOpened,
          detail: "הצוות רואה רק מה שפורסם",
          actionLabel: "לקישור",
          onAction: workspace.member_token && !workspace.organic_teams ? openShare : undefined,
        },
        {
          id: "publish",
          label: "לפרסם את השבוע לצוות",
          done: periods.some((period) => period.status === "published") || schedule?.status === "published",
          detail: "אזהרות לא חוסמות פרסום",
          actionLabel: "ללוח",
          onAction: showBoard,
        },
      ].filter((item) => item.id !== "share" || !workspace.organic_teams)
    : [];
  useGuideSurface("manager", {
    checklist,
    actions: { board: showBoard, agent: () => openAgent() },
  });

  useEffect(() => {
    if (!autoGenerate || autoGenerationStarted.current) return;
    autoGenerationStarted.current = true;
    onAutoGenerateStarted?.();
    setAutoGenerating(true);
    void generate({}).finally(() => setAutoGenerating(false));
  }, [autoGenerate, generate, onAutoGenerateStarted]);

  return (
    <div className="management">
      <header className="workspace-sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <CalendarDays size={17} />
          </span>
          <span className="brand-text">
            <span className="brand-name">משמרות זהב</span>
            <span>
              {workspace.name}
              <span className="brand-sub">
                {workspace.commander ? " · מפקד מכלול" : " · איזור ניהול"}
              </span>
            </span>
          </span>
        </div>
        {/* The board is the workspace; management opens beside it. */}
        <nav className="management-nav" aria-label="ניווט ראשי" data-tour="nav">
          <button
            type="button"
            className={`management-nav-item${drawerOpen ? " is-active" : ""}`}
            onClick={() => openAgent()}
            aria-expanded={drawerOpen}
          >
            <MessagesSquare size={15} />
            סוכן הסידור
          </button>
          <button
            type="button"
            className={`management-nav-item${view === "board" && !drawerOpen ? " is-active" : ""}`}
            onClick={() => {
              setView("board");
              setDrawerOpen(false);
              window.scrollTo({ top: 0 });
            }}
            aria-current={view === "board" && !drawerOpen ? "page" : undefined}
          >
            <LayoutGrid size={15} />
            לוח המשמרות
          </button>
          <button
            type="button"
            className={`management-nav-item${view === "team" ? " is-active" : ""}`}
            onClick={() => {
              setView("team");
              setDrawerOpen(false);
              window.scrollTo({ top: 0 });
            }}
            aria-current={view === "team" ? "page" : undefined}
          >
            <Users size={15} />
            כוח אדם
          </button>
          <button
            type="button"
            className={`management-nav-item${view === "overview" ? " is-active" : ""}`}
            onClick={() => {
              setView("overview");
              setDrawerOpen(false);
              window.scrollTo({ top: 0 });
            }}
            aria-current={view === "overview" ? "page" : undefined}
          >
            <BarChart3 size={15} />
            <span>סקירה</span>
          </button>

        </nav>

        <section className="workspace-conversations" aria-label="השיחות שלך">
          <button type="button" className="sidebar-new-chat" disabled={agent.busy || agent.working || agent.loading}
            onClick={() => { void agent.newChat(); openAgent(); }}><Plus size={18} />שיחה חדשה</button>
          <label className="sidebar-search"><Search size={15} aria-hidden="true" />
            <input type="search" aria-label="חיפוש שיחות" placeholder="חיפוש שיחות" value={chatSearch}
              onChange={(event) => setChatSearch(event.target.value)} /></label>
          <span className="sidebar-section-label">השיחות שלך</span>
          <div className="sidebar-chat-list">
            {agent.chats.filter((chat) => chat.title.includes(chatSearch)).map((chat) =>
              <button type="button" key={chat.id} title={chat.title} disabled={agent.busy || agent.working}
                className={agent.chat?.id === chat.id ? "is-active" : ""}
                aria-current={agent.chat?.id === chat.id ? "true" : undefined}
                onClick={() => { void agent.select(chat.id); openAgent(); }}><MessagesSquare size={15} /><span>{chat.title}</span></button>)}
            {chatSearch && !agent.chats.some((chat) => chat.title.includes(chatSearch)) ? <p>לא נמצאו שיחות</p> : null}
          </div>
        </section>
      </header>

      {/* The bar over the workspace: setup, sharing, theme, and
          the account menu that signs out. Kept out of the sidebar so it sits
          where the manager looks first rather than under the chat list. */}
      <div className="management-topbar">
        <div className="header-actions" data-tour="header-actions">
          {onOpenManualSetup ? (
            <button
              type="button"
              className="icon-button"
              onClick={onOpenManualSetup}
              aria-label="הגדרת היחידה, הסבבים והתלתונים"
              title="הגדרת היחידה, הסבבים והתלתונים"
            >
              <SlidersHorizontal size={17} />
            </button>
          ) : null}
          {/* A מכלול's schedule has no link of its own (D57): its soldiers
              come in through their organic team's. */}
          {workspace.member_token && !workspace.organic_teams ? (
            <button
              type="button"
              className="icon-button"
              onClick={() => (shareOpen ? setShareOpen(false) : openShare())}
              aria-label="קישור לצוות"
              title="קישור לצוות"
              aria-expanded={shareOpen}
            >
              <Share2 size={17} />
            </button>
          ) : null}
          <button
            type="button"
            className="icon-button"
            onClick={toggle}
            aria-label={theme === "dark" ? "מצב בהיר" : "מצב כהה"}
          >
            {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          <HelpButton />
          <AccountMenu
            name={workspace.name}
            role={workspace.commander
              ? "מפקד/ת מכלול"
              : workspace.complexes?.length ? "מפקד/ת משמרת" : undefined}
            onLogout={onLogout}
          />
        </div>
      </div>

      {shareOpen && workspace.member_token ? (
        <ShareLink
          token={workspace.member_token}
          busy={workspaceBusy}
          onRotate={() => onRotateLink?.()}
        />
      ) : null}

      {/* What a build is doing, and the way out of one.
          The banner is the *only* thing a build occupies: the board below it
          stays writable throughout (D18), so a manager can keep placing
          shifts by hand while the solver works — and can stop it. Stopping
          keeps every day already built; the period is an ordinary draft the
          moment it returns, and "המשך" picks the rest up from the first day
          that is not finished. */}
      {autoGenerating || buildState ? (
        <div className="schedule-generation" role="status" aria-live="polite">
          {buildState !== "failed" && buildState !== "cancelled" ? <CrewStage size="sm" /> : null}
          <div className="schedule-generation-copy">
            <strong>
              {buildState === "failed"
                ? `היצירה נעצרה בתאריך ${state.generation?.current_date ?? ""}`
                : buildState === "cancelled"
                ? `היצירה הופסקה — ${state.generation?.completed_days ?? 0} מתוך ${state.generation?.total_days ?? 7} ימים נשמרו`
                : `${state.generation?.activity || "בונים את הסידור"} — ${state.generation?.completed_days ?? 0} מתוך ${state.generation?.total_days ?? 7} ימים נשמרו`}
            </strong>
            {buildState === "failed" && buildError ? (
              <span className="schedule-generation-why">{buildError}</span>
            ) : null}
            <span className="schedule-generation-actions">
              {buildId && (buildState === "failed" || buildState === "cancelled") ? (
                <button
                  type="button"
                  className="ghost-button"
                  disabled={state.generating}
                  onClick={() => void state.resumeGeneration(buildId)}
                >
                  {buildState === "failed"
                    ? "ניסיון חוזר מהיום שנכשל"
                    : "המשך יצירה מהיום הבא"}
                </button>
              ) : null}
              {buildId && (buildState === "failed" || buildState === "cancelled") ? (
                <button
                  type="button"
                  className="ghost-button"
                  disabled={state.generating}
                  onClick={() => void state.dismissGeneration(buildId)}
                >
                  הסתרה
                </button>
              ) : null}
              {buildId && buildState === "running" && state.generating ? (
                <button
                  type="button"
                  className="ghost-button"
                  onClick={() => void state.cancelGeneration()}
                >
                  עצירת היצירה
                </button>
              ) : null}
              {/* A job the database still calls running that nobody in this
                  browser is watching — left behind by a closed tab or a
                  restarted backend. Picking it up is one click. */}
              {buildId && buildState === "running" && !state.generating ? (
                <button
                  type="button"
                  className="ghost-button"
                  onClick={() => void state.resumeGeneration(buildId)}
                >
                  הצגת התקדמות היצירה
                </button>
              ) : null}
              <span className="schedule-generation-note">
                ההתקדמות נשמרת אוטומטית. אפשר לשבץ ידנית או לחזור מאוחר יותר.
              </span>
            </span>
          </div>
          <div
            className="schedule-generation-track"
            role="progressbar"
            aria-label="בניית סידור המשמרות"
            aria-valuemin={0}
            aria-valuemax={state.generation?.total_days || 7}
            aria-valuenow={state.generation?.completed_days || 0}
            aria-valuetext={`${state.generation?.completed_days || 0} מתוך ${state.generation?.total_days || 7}`}
          >
            <span
              className={buildState === "failed" ? "is-failed" : ""}
              style={state.generation?.total_days ? {
                width: `${Math.max(4, state.generation.completed_days / state.generation.total_days * 100)}%`,
                animation: "none",
              } : undefined}
            />
          </div>
        </div>
      ) : null}

      {/* Refusals float over the board rather than pushing it down. A hard
          rule's refusal is a question instead: place anyway, or leave it. */}
      <ErrorToast message={state.error} onClose={state.clearError} />
      {state.ruleBlock ? (
        <RuleBlockDialog
          message={state.ruleBlock.message}
          busy={state.busy}
          onConfirm={() => void state.confirmRuleBlock()}
          onCancel={state.dismissRuleBlock}
        />
      ) : null}

      {/* What the מכלול commander changed here, for this workplace's own
          manager (D43). The commander, inside, is not shown their own. */}
      {(workspace.complexes?.length ?? 0) > 0 && !workspace.commander ? (
        <CommanderNotices onSeen={() => void state.refresh()} />
      ) : null}

      {/* A build refused for a reason the manager can close. Above the board
          because it is about the board they are looking at not existing, and
          beside the error rather than inside it: nothing here is a fault. */}
      {state.gaps ? (
        <ProfileGapsNotice
          gaps={state.gaps}
          onOpenSetup={onOpenManualSetup}
          onDiscuss={() => {
            // Seed the composer and move to the room. The question is
            // written for the manager rather than sent for them — the agent
            // answers questions and writes nothing (D15), so the point of
            // arriving here is to work out what setup is missing before
            // opening the profile editor.
            setSuggested((previous) => ({
              text: "אני רוצה לבנות סידור לשבוע הקרוב. מה חסר לך כדי לבנות אותו, ואיך נשלים את זה?",
              n: previous.n + 1,
            }));
            setSection("agent");
            setDrawerOpen(true);
          }}
          onDismiss={state.dismissGaps}
        />
      ) : null}

      <main
        id="main-content"
        ref={workspaceRef}
        className={`management-workspace${drawerOpen ? " has-drawer" : ""}${view !== "board" ? " is-page" : ""}${resizing ? " is-resizing" : ""}`}
        style={{ "--chat-share": `${(chatShare * 100).toFixed(2)}%` } as CSSProperties}
      >
        <ManagerOverview
          hidden={view !== "overview"}
          overview={overview}
        />
        {view === "overview" ? null : view === "team" ? (
          <section className="manager-analytics" aria-labelledby="manager-team-title">
            <header className="manager-analytics-head">
              <div>
                <span className="manager-analytics-eyebrow">היחידה שלך</span>
                <h1 id="manager-team-title">כוח אדם ותקינה</h1>
                <p>אנשי צוות, מעמד, סבב או תלתון, סוגי משמרות ואילוצים במקום אחד.</p>
              </div>
              {overview ? (
                <span className="manager-analytics-status">
                  {overview.employees.length} אנשי צוות
                </span>
              ) : null}
            </header>
            {overview ? (
              <>
              <TeamPanel
                today={overview.today}
                employees={overview.employees}
                shifts={overview.shifts}
                constraints={overview.availability}
                stats={overview.stats}
                dark={theme === "dark"}
                rotationMode={overview.profile?.workplace?.rotation_mode}
                dayCycles={rosterDayCycles(overview.profile)}
                pool={Boolean(workspace.organic_teams)}
                onAdd={state.addConstraint}
                onRemove={state.removeConstraint}
                onSaveProfile={state.saveProfile}
                onDeleteShift={state.deleteShift}
                onPreviewDeparture={state.previewDeparture}
                onDepart={state.depart}
              />
              <Preferences busy={state.busy} />
              </>
            ) : (
              <div className="manager-analytics-loading" aria-busy="true">
                <CrewStage label="טוען את פרטי הצוות…" />
              </div>
            )}
          </section>
        ) : (
          <Board
            key={workspace.id}
            overview={overview}
            busy={state.busy}
            generating={state.generating}
            dark={theme === "dark"}
            onGenerate={state.generate}
            onOpenDay={openAgent}
            onOpenBlank={state.openBlank}
            onAssign={state.assign}
            onUnassign={state.unassign}
            onMove={state.move}
            onClear={state.clearShifts}
            onDelete={state.removeSchedule}
            onPublish={state.publish}
            onExport={state.exportSchedule}
            onPeriodChange={state.focusPeriod}
            navigateToWeek={chatWeek}
            onRefreshReady={registerBoardRefresh}
            onOpenAgent={() => openAgent()}
            onImport={() => setImportOpen(true)}
            // What the agent is currently saying, so the board can show
            // *where* on the week it applies. The same state the cards in the
            // control room render — one source, so the two screens can never
            // point at different cells. Read-only: the board produces no
            // operations and there is no path from a highlight to a write.
            agent={{
              simulation: chatSimulation,
              proposal: chatPreview,
              answer: null,
            }}
          />
        )}
        {agentOpen ? null : (
          <AgentGuard who={agentWho} onOpen={() => openAgent()} onSwap={rollAgent} />
        )}
        <button
          type="button"
          className="manager-drawer-backdrop"
          hidden={!drawerOpen}
          onClick={() => setDrawerOpen(false)}
          aria-label="סגירת אזור הניהול"
        />
        <aside
          className={`manager-drawer${drawerOpen ? " is-open" : ""}`}
          aria-label="אזור ניהול"
          hidden={!drawerOpen}
        >
          <div
            className="manager-chat-resizer"
            role="separator"
            tabIndex={0}
            aria-label="גודל הסוכן מול הלוח — גרירה או חיצים, לחיצה כפולה לאיפוס"
            title="גרירה לשינוי הגודל · לחיצה כפולה לאיפוס"
            aria-orientation="vertical"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(chatShare * 100)}
            {...resizeHandle}
          />
          <div className="manager-drawer-head">
            <div>
              <strong>ניהול הסידור</strong>
              <span>{schedule?.status === "published" ? "הסידור מפורסם" : "מרחב עבודה"}</span>
            </div>
            <button type="button" className="icon-button" onClick={() => setDrawerOpen(false)} aria-label="סגירה">
              <X size={17} />
            </button>
          </div>
          <div className="manager-tabs" data-tour="drawer-tabs">
            <div className="manager-tabs-track" role="group" aria-label="כלי ניהול">
            <ManagerTab
              active={section === "agent"}
              icon={<Sparkles size={15} />}
              label="סוכן"
              onClick={() => setSection("agent")}
            />
            <ManagerTab
              active={section === "replace"}
              icon={<ArrowLeftRight size={15} />}
              label="שינויים"
              onClick={() => setSection("replace")}
            />
            <ManagerTab
              active={section === "requests"}
              icon={<Inbox size={15} />}
              label="בקשות"
              count={requests.rows.length}
              onClick={openRequests}
            />
            </div>
            {/* Desktop hides the drawer head, so the way out lives here.
                Closing hands the whole width back to the board. */}
            <button
              type="button"
              className="icon-button manager-tabs-close"
              onClick={() => setDrawerOpen(false)}
              aria-label="סגירת הסוכן"
              title="סגירת הסוכן — הלוח יתרחב"
            >
              <X size={16} />
            </button>
          </div>

          <div className={`manager-drawer-content${section === "agent" ? " is-conversation" : ""}`}>
          {section === "agent" ? <>
          {schedule?.status === "published" ? (
            <PublishedNotice
              onUnlock={() => state.publish(schedule.id, false)}
              busy={state.busy}
            />
          ) : null}
          </> : null}
          <AgentChat
            who={agentWho}
            hidden={section !== "agent"}
            agent={agent}
            visibleWeek={state.focusedWeek}
            focusDate={focusDate}
            focusKey={focusDay.n}
            onClearFocus={() => setFocusDay((previous) => ({ date: "", n: previous.n }))}
            employees={overview?.employees.map((person) => String(person.name ?? "")).filter(Boolean) ?? []}
            starters={chatStarters({ warnings: schedule?.warnings ?? [], requests: requests.rows, focusDate })}
            boardBusy={state.busy}
            draft={suggested.text}
            draftKey={suggested.n}
            onPreview={setChatPreview}
            onSimulation={setChatSimulation}
            onOpenReceipt={(date) => setChatWeek((previous) => ({ date, n: (previous?.n ?? 0) + 1 }))}
            onImport={() => setImportOpen(true)}
          />

          {section === "replace" ? <>
          {schedule?.status === "published" ? (
            <PublishedNotice
              onUnlock={() => state.publish(schedule.id, false)}
              busy={state.busy}
            />
          ) : null}
          <ChangesPanel
            employees={overview?.employees ?? []}
            activeEmployees={activeEmployees(overview?.employees ?? [], overview?.today ?? "")}
            shifts={overview?.shifts ?? []}
            today={overview?.today ?? ""}
            rotationMode={overview?.profile?.workplace?.rotation_mode}
            dayCycles={rosterDayCycles(overview?.profile)}
            pool={Boolean(workspace.organic_teams)}
            disabled={agent.busy || agent.working}
            onSaveProfile={state.saveProfile}
            onPreviewDeparture={state.previewDeparture}
            onDepart={state.depart}
            onPrepare={(message) => {
              // The picks become a plan in the conversation, where approving
              // it is the one write path (D12); the server reads this wording
              // back in code, so the plan arrives without a model round.
              setSection("agent");
              void agent.send(message);
            }}
          />
          </> : null}

          {section === "requests" ? <>
          {schedule?.status === "published" ? (
            <PublishedNotice
              onUnlock={() => state.publish(schedule.id, false)}
              busy={state.busy}
            />
          ) : null}
          <RequestInbox
            rows={requests.rows}
            onSettled={requests.settle}
            onDecided={state.refresh}
          />
          <SwapInbox
            version={swapsVersion}
            onDecided={state.refresh}
            writeLocked={schedule?.status === "published"}
          />
          </> : null}


          </div>
        </aside>
        <RequestToast
          arrivals={requests.arrivals}
          onOpen={openRequests}
          onDismiss={dismissArrivals}
        />
      </main>

      {importOpen ? (
        <ImportSchedule
          employees={(overview?.employees ?? []).map((person) => String(person.name ?? "")).filter(Boolean)}
          shiftNames={(overview?.shifts ?? [])
            .map((shift) => String((shift as { name?: unknown }).name ?? ""))
            .filter(Boolean)}
          onClose={() => setImportOpen(false)}
          onImported={(imported) => {
            setImportOpen(false);
            // Land on the imported week, the same way a chat receipt does.
            setChatWeek((previous) => ({ date: imported.starts_on, n: (previous?.n ?? 0) + 1 }));
            void state.refresh();
          }}
        />
      ) : null}
    </div>
  );
}

type ManagerView = "board" | "team" | "overview";

/** Whether `date` falls in the seven days starting `weekStart`. An unknown
 *  week keeps the day: nothing on screen contradicts it yet. */
function inWeek(date: string, weekStart: string): boolean {
  if (!weekStart) return true;
  const offset = (new Date(`${date}T00:00:00`).getTime() - new Date(`${weekStart}T00:00:00`).getTime()) / 86_400_000;
  return offset >= 0 && offset < 7;
}
type ManagerSection = "agent" | "replace" | "requests";

/** Roster names still on the active roster on `today`. */
export function activeEmployees(employees: Record<string, unknown>[], today: string): string[] {
  return employees
    .filter((person) => !person.inactive_from || !today || String(person.inactive_from) > today)
    .map((person) => String(person.name ?? ""))
    .filter(Boolean);
}

function ManagerOverview({
  hidden,
  overview,
}: {
  hidden: boolean;
  overview: ManagementOverview | undefined;
}) {
  const schedule = overview?.schedule;

  return (
    <section
      className="manager-analytics manager-overview"
      aria-labelledby="manager-overview-title"
      hidden={hidden}
    >
      <header className="manager-analytics-head">
        <div>
          <span className="manager-analytics-eyebrow">סקירה</span>
          <h1 id="manager-overview-title">כל מה שדורש מבט, במקום אחד</h1>
          <p>
            {schedule
              ? `${displayDate(schedule.starts_on)}–${displayDate(schedule.ends_on)} · נתוני הסידור`
              : "כשתיפתח תקופת שיבוץ, הנתונים שלה יופיעו כאן."}
          </p>
        </div>
        {schedule ? (
          <span className={`manager-analytics-status ${schedule.status}`}>
            {schedule.status === "published" ? "מפורסם" : "טיוטה"}
          </span>
        ) : null}
      </header>

      <div className="manager-overview-flow">
        {overview ? <Stats overview={overview} expanded /> : (
          <div className="manager-analytics-loading" aria-busy="true">
            <CrewStage label="טוען את נתוני התקופה…" />
          </div>
        )}

        <LearnedFromChanges />
      </div>
    </section>
  );
}

function ManagerTab({
  active,
  icon,
  label,
  count,
  onClick,
}: {
  active: boolean;
  icon: React.ReactNode;
  label: string;
  count?: number;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      className={`manager-tab${active ? " is-active" : ""}`}
      onClick={onClick}
    >
      {icon}
      <span>{label}</span>
      {count ? <span className="manager-tab-badge">{count > 9 ? "9+" : count}</span> : null}
    </button>
  );
}

function PublishedNotice({
  onUnlock,
  busy,
}: {
  onUnlock: () => void;
  busy: boolean;
}) {
  return (
    <div className="manager-published-notice">
      <span>
        הסידור מפורסם. אפשר לקרוא ולשאול, אבל שינוי דורש החזרה לטיוטה.
      </span>
      <button
        type="button"
        className="ghost-button"
        onClick={onUnlock}
        disabled={busy}
      >
        החזרה לטיוטה
      </button>
    </div>
  );
}
