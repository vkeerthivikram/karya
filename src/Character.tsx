import type { CSSProperties, ReactNode } from "react";
import { Inbox, Layers3, Sparkles } from "lucide-react";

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

export function ViewKicker({ view }: { view: string }) {
  const copy = viewCopy[view];
  if (!copy) return null;
  return (
    <div className="viewKicker">
      {view === "AI assistant" ? (
        <Sparkles aria-hidden="true" />
      ) : (
        <i aria-hidden="true" />
      )}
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
  const Icon = inbox ? Inbox : Layers3;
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
    "--sun-altitude": `${35 - 73 * share}px`,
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
      <span className="dawnRidge" />
      <span className="dawnGlow" />
      <span className="dawnSky">
        <span className="dawnSun" />
      </span>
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
