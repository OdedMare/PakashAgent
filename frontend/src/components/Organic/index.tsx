"use client";

import { CalendarDays, Inbox, LayoutGrid, Moon, Network, Share2, SlidersHorizontal, Sun, Users } from "lucide-react";
import { useState } from "react";

import { datesBetween, localToday } from "@/components/Board/dates";
import { ViewSwitch } from "@/components/Board/ViewSwitch";
import { WeekNav } from "@/components/Board/WeekNav";
import { CommanderNotices } from "@/components/Complex/CommanderNotices";
import { CrewStage } from "@/components/Crew";
import { HelpButton, useGuideSurface } from "@/components/Guide";
import { AccountMenu } from "@/components/Management/AccountMenu";
import { ErrorToast } from "@/components/Management/ErrorToast";
import { RequestInbox } from "@/components/Management/RequestInbox";
import { RequestToast } from "@/components/Management/RequestToast";
import { TeamPanel } from "@/components/Management/TeamPanel";
import { useConstraintRequests } from "@/components/Management/useConstraintRequests";
import { useLiveInbox } from "@/components/Management/useLiveInbox";
import { useManagement } from "@/components/Management/useManagement";
import { ShareLink } from "@/components/Workspace/ShareLink";
import { useTheme } from "@/hooks/useTheme";
import { complexOtherTeams } from "@/services/api";
import type { TeamView } from "@/types";

import { DutyRequests } from "./DutyRequests";
import { SoldiersGrid } from "./SoldiersGrid";
import { TeamsBoard } from "./TeamsBoard";
import { useDutyRequests, useSoldiers } from "./useOrganic";

type View = "board" | "requests" | "team" | "others";

/** The organic team's commander (D57): their own soldiers, and only what is
 *  theirs to decide. Leave, tasks and the duties the מכלול asks for are
 *  ruled on here; the shifts are the מכלול commander's, shown and never
 *  edited. So this screen has no builder, no publish and no agent — there
 *  is no schedule in this team for them to act on. */
export function Organic({
  workspace, complexName, busy, onLogout, onRotateLink, onOpenManualSetup,
}: {
  workspace: TeamView;
  complexName: string;
  busy: boolean;
  onLogout: () => void;
  onRotateLink: () => void;
  onOpenManualSetup: () => void;
}) {
  const { theme, toggle } = useTheme();
  const dark = theme === "dark";
  const state = useManagement();
  const soldiers = useSoldiers();
  const duties = useDutyRequests();
  const [view, setView] = useState<View>("board");
  const [shareOpen, setShareOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requests = useConstraintRequests(view === "requests");
  useLiveInbox({ requests: requests.reload });
  useGuideSurface(null);

  const waiting = requests.rows.length + duties.rows.length;
  const days = datesBetween(soldiers.start, soldiers.end);
  const go = (next: View) => {
    // Leave recorded on another page moves this one; read it again.
    if (next === "board") soldiers.reload();
    if (next === "requests") requests.dismissArrivals();
    setView(next);
    window.scrollTo({ top: 0 });
  };
  const decided = () => {
    duties.reload();
    soldiers.reload();
    void state.refresh();
  };

  const navItem = (id: View, icon: React.ReactNode, label: string, count = 0) => (
    <button type="button" className={`management-nav-item${view === id ? " is-active" : ""}`}
      aria-current={view === id ? "page" : undefined} onClick={() => go(id)}>
      {icon} {label}
      {count ? <span className="manager-tab-badge">{count > 9 ? "9+" : count}</span> : null}
    </button>
  );

  return (
    <div className="management organic">
      <header className="workspace-sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><CalendarDays size={17} /></span>
          <span className="brand-text">
            <span className="brand-name">משמרות זהב</span>
            <span>{workspace.name}<span className="brand-sub"> · צוות אורגני</span></span>
          </span>
        </div>
        <nav className="management-nav" aria-label="ניווט ראשי">
          {navItem("board", <LayoutGrid size={15} />, "החיילים שלי")}
          {navItem("requests", <Inbox size={15} />, "בקשות ותורנויות", waiting)}
          {navItem("team", <Users size={15} />, "כוח אדם וחופשים")}
          {navItem("others", <Network size={15} />, "שאר הצוותים")}
        </nav>
      </header>

      <div className="management-topbar">
        <div className="header-actions">
          <button type="button" className="icon-button" onClick={onOpenManualSetup}
            aria-label="הגדרת הצוות והיציאות" title="הגדרת הצוות והיציאות">
            <SlidersHorizontal size={17} />
          </button>
          {workspace.member_token ? (
            <button type="button" className="icon-button" onClick={() => setShareOpen((open) => !open)}
              aria-label="קישור לצוות" title="קישור לצוות" aria-expanded={shareOpen}>
              <Share2 size={17} />
            </button>
          ) : null}
          <button type="button" className="icon-button" onClick={toggle} aria-label={dark ? "מצב בהיר" : "מצב כהה"}>
            {dark ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          <HelpButton />
          <AccountMenu name={workspace.name} role="מפקד/ת צוות אורגני" onLogout={onLogout} />
        </div>
      </div>

      {shareOpen && workspace.member_token ? (
        <ShareLink token={workspace.member_token} busy={busy} onRotate={onRotateLink} />
      ) : null}
      <ErrorToast message={error ?? state.error ?? soldiers.error}
        onClose={() => { setError(null); state.clearError(); soldiers.clearError(); }} />
      <CommanderNotices onSeen={soldiers.reload} place="בצוות שלך" />

      <main id="main-content" className="management-workspace is-page">
        <section className="manager-analytics" aria-labelledby="organic-title">
          <header className="manager-analytics-head">
            <div>
              <span className="manager-analytics-eyebrow">{complexName}</span>
              <h1 id="organic-title">{COPY[view].title}</h1>
              <p>{COPY[view].lede}</p>
            </div>
            {state.overview && view !== "others" ? (
              <span className="manager-analytics-status">{state.overview.employees.length} אנשי צוות</span>
            ) : null}
          </header>

          {view === "board" ? (
            <div className="organic-flow">
              <div className="board-head">
                <div className="board-head-nav">
                  <WeekNav view={soldiers.view} focus={soldiers.focus} rangeStart={soldiers.start}
                    rangeEnd={soldiers.end} isCurrent={soldiers.isCurrent} onPrevious={soldiers.previous}
                    onNext={soldiers.next} onToday={soldiers.goToToday} />
                  <ViewSwitch view={soldiers.view} onChange={soldiers.setView} />
                </div>
              </div>
              {waiting ? (
                <button type="button" className="organic-waiting" onClick={() => go("requests")}>
                  <Inbox size={16} aria-hidden="true" />
                  {waiting === 1 ? "בקשה אחת ממתינה להחלטה שלך" : `${waiting} בקשות ממתינות להחלטה שלך`}
                </button>
              ) : null}
              {soldiers.board === null ? (
                <CrewStage label="טוען את החיילים…" />
              ) : soldiers.board.soldiers.length === 0 ? (
                <p className="cmd-empty">עוד אין חיילים בצוות. מוסיפים אותם ב״כוח אדם וחופשים״.</p>
              ) : (
                <SoldiersGrid board={soldiers.board} days={days} today={localToday()} />
              )}
            </div>
          ) : view === "others" ? (
            <TeamsBoard read={complexOtherTeams} />
          ) : view === "requests" ? (
            <div className="organic-requests">
              <DutyRequests rows={duties.rows} onDecided={decided} onError={setError} />
              <RequestInbox rows={requests.rows} onSettled={requests.settle} onDecided={decided} />
              {waiting === 0 ? <p className="cmd-empty">אין בקשות שממתינות להחלטה.</p> : null}
            </div>
          ) : state.overview ? (
            <TeamPanel
              organic
              today={state.overview.today}
              employees={state.overview.employees}
              shifts={[]}
              constraints={state.overview.availability}
              dark={dark}
              rotationMode={state.overview.profile?.workplace?.rotation_mode}
              dayCycles={state.overview.profile?.workplace?.day_cycles}
              onAdd={state.addConstraint}
              onRemove={state.removeConstraint}
              onSaveProfile={state.saveProfile}
              onPreviewDeparture={state.previewDeparture}
              onDepart={state.depart}
            />
          ) : (
            <CrewStage label="טוען את פרטי הצוות…" />
          )}
        </section>
        <RequestToast arrivals={requests.arrivals} onOpen={() => go("requests")} onDismiss={requests.dismissArrivals} />
      </main>
    </div>
  );
}

const COPY: Record<View, { title: string; lede: string }> = {
  board: {
    title: "החיילים שלי",
    lede: "איפה כל חייל/ת בכל יום: המשמרות בסידור המכלול, ולידן החופשים והמטלות שאישרת.",
  },
  requests: {
    title: "בקשות ותורנויות",
    lede: "חופשים ומטלות שהחיילים ביקשו, ותורנויות שהמכלול מבקש מהם. מה שאושר חוסם מיד בסידור המכלול.",
  },
  team: {
    title: "כוח אדם וחופשים",
    lede: "אנשי הצוות, היציאות שלהם, ורישום חופש או מטלה ישירות.",
  },
  others: {
    title: "שאר הצוותים",
    lede: "לצפייה בלבד: משמרות שפורסמו, ומי בבית או לא זמין/ה בכל יום בצוותים האחרים במכלול.",
  },
};
