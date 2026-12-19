import type { CSSProperties, ReactNode } from "react";
import { Inbox, Sparkles } from "lucide-react";

const viewCopy: Record<string, [string, string]> = {
  "My tasks": [
    "Personal planner",
    "See what needs your attention and what can wait.",
  ],
  Projects: [
    "Workspace map",
    "Find the work you share, or start something new.",
  ],
  "All dates": [
    "Workspace calendar",
    "See deadlines from all your projects in one place.",
  ],
  Inbox: ["Dispatches", "Updates that need you, followed by recent activity."],
  Settings: [
    "Workspace preferences",
    "Manage your account and how Karya works for you.",
  ],
  "AI assistant": [
    "Astra",
    "Ask for help making sense of the work in your project.",
  ],
  List: ["Task ledger", "Scan the project in rows and edit tasks in batches."],
  Calendar: ["Project calendar", "See what’s due and where deadlines cluster."],
  Timeline: [
    "Project sequence",
    "See what needs to happen first and how work connects.",
  ],
  Analytics: [
    "Project pulse",
    "See what’s moving, what’s late and how work is distributed.",
  ],
  Team: ["Project crew", "See who’s doing the work and manage project access."],
  Archive: [
    "Project records",
    "Find archived and trashed tasks and restore what you need.",
  ],
};

export function Plane() {
  return (
    <svg
      className="plane"
      viewBox="0 0 36 30"
      aria-hidden="true"
      fill="currentColor"
    >
      <path d="M1 10 35 1 12 15Z M15 18 35 1 25 28Z" />
      <path opacity=".55" d="M12 15 35 1 15 18 12 25Z" />
      <path d="m12 25 3-7 4 4Z" />
    </svg>
  );
}

export function ViewKicker({ view }: { view: string }) {
  const copy = viewCopy[view];
  if (!copy) return null;
  return (
    <div className="viewKicker">
      {view === "AI assistant" ? <Sparkles aria-hidden="true" /> : <Plane />}
      {copy[0]}
    </div>
  );
}

export function ViewNote({ view }: { view: string }) {
  const copy = viewCopy[view];
  return copy ? <p className="viewNote">{copy[1]}</p> : null;
}

export function PaperEmpty({
  children,
  detail,
  inbox = false,
}: {
  children: ReactNode;
  detail?: string;
  inbox?: boolean;
}) {
  const Icon = inbox ? Inbox : Plane;
  return (
    <div className="paperEmpty">
      <span className="paperSeal" aria-hidden="true">
        <Icon />
      </span>
      <div>
        <p className="noTasks">{children}</p>
        {detail && <small>{detail}</small>}
      </div>
    </div>
  );
}

export function BoardDawn({
  complete,
  total,
  show,
}: {
  complete: number;
  total: number;
  show: boolean;
}) {
  const share =
    show && total > 0 ? Math.max(0, Math.min(1, complete / total)) : 0;
  const finish = show && total > 0 && complete === total;
  const style = {
    "--sun-altitude": `${17 - 79 * share}px`,
    "--morning-light": 0.26 + 0.68 * share,
  } as CSSProperties;
  return (
    <div
      className="dawnArt"
      data-finish={finish || undefined}
      data-progress-known={show || undefined}
      style={style}
      aria-hidden="true"
    >
      <span className="dawnGlow" />
      <span className="dawnSky">
        <span className="dawnSun" />
      </span>
      <span className="dawnRidge" />
      <div className="flight">
        <svg viewBox="0 0 200 74" fill="none">
          <path
            d="M1 69C59 63 111 16 81 13S66 99 198 2"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeDasharray="4 6"
            strokeLinecap="round"
          />
        </svg>
        <Plane />
      </div>
      {finish && (
        <svg
          className="dawnBirds"
          width="84"
          height="39"
          viewBox="0 0 84 39"
          fill="none"
        >
          <path d="M2 27q5-4 9 1 3-7 9-6M20 16q5-4 9 1 3-7 9-6M41 11q5-4 9 1 3-7 9-6M62 17q4-3 7 1 2-5 7-5" />
        </svg>
      )}
    </div>
  );
}
