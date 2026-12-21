import { WorkTabs, Insights as WorkReport, ReminderHistory } from "./Insights";
import { AdminDashboard } from "./AdminDashboard";
import { TeamDashboard, PersonalDashboard } from "./RoleDashboard";
import { DashboardDetail } from "./DashboardDetail";
import { dashboardLink, metricFor } from "./dashboard";
import { HomeStats } from "./HomeStats";
import {
  calendarMonth,
  catalogFilter,
  coversFilter,
  filterText,
  coveredDay,
  datesExpired,
  requestState,
  scopeFor,
} from "./start";
import {
  values,
  priorities,
  stages,
  workflowStages,
  opts,
  people,
} from "./forms";
import {
  cache,
  Boundary,
  LaneCards,
  expandSchedule,
  merge,
  order,
  returnToBoard,
  staysOnPage,
  validate,
  type Schema,
  type Command,
  type Result,
  type Task,
} from "./client";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { BrowserRouter, Link, Navigate } from "react-router-dom";
import { panels, pathFor, RouteError, useWorkspaceRoute } from "./routes";
import WorkspaceSettings from "./WorkspaceSettings";
import React, { useState as use, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import {
  ArrowRight,
  Archive,
  CalendarRange,
  Bookmark,
  GitBranch,
  Flag,
  Clock3,
  Pencil,
  ChevronRight,
  Bell,
  LayoutGrid,
  CircleCheck,
  Calendar,
  Inbox,
  Sparkles,
  Settings,
  Folder,
  Plus,
  Columns3,
  List,
  ChartNoAxesColumn,
  Search,
  Menu,
  X,
  Users,
  LogOut,
  CalendarDays,
} from "lucide-react";
import { LocalLogin } from "./LocalLogin";

const AssistantAnswer = React.lazy(() => import("./AssistantAnswer"));
const CloudLogin = React.lazy(() =>
  import("./login").then(({ Login }) => ({ default: Login })),
);
import { Metadata, Properties, TaskContext } from "./TaskFields";
import Discussion from "./Discussion";
import { Timeline, ProjectEdit, Insights, Batch, Plan } from "./Views";

import { MonthPreview } from "./MonthPreview";
import { QuickOpen } from "./QuickOpen";
import { Brand, AuthShell, ThemeButton } from "./AuthShell";
import {
  BoardDawn,
  PaperEmpty,
  Plane,
  ViewKicker,
  ViewNote,
} from "./Character";
import { date, weekday, deadlineTime } from "./dates";
const dayKey = (n: number) => new Date(n * 1000).toDateString();
const countLabel = (n: number, name: string) =>
  n + " " + name + (n === 1 ? "" : "s");
const local = (n) =>
  new Date(n * 1000 - new Date(n * 1000).getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
const now = () => Math.floor(Date.now() / 1000);
function focusClose(button: HTMLButtonElement | null) {
  button?.focus({ preventScroll: true });
}
let config: any;
let signedIn = false;
const sessionChannel =
  typeof BroadcastChannel !== "undefined"
    ? new BroadcastChannel("karya-session")
    : null;
sessionChannel?.addEventListener("message", () => location.reload());
type InitialRead = { response: Response; body: unknown };
type ReadOptions = { started?: InitialRead; signal?: AbortSignal };
async function api(
  path: "state",
  data?: undefined,
  retry?: boolean,
  key?: string,
  scope?: string,
  options?: ReadOptions,
): Promise<Schema["Workspace"] | Schema["Pending"]>;
async function api(path: "version"): Promise<{ revision: number }>;
async function api<T = unknown>(
  path: string,
  data?: unknown,
  retry?: boolean,
  key?: string,
  scope?: string,
  options?: ReadOptions,
): Promise<T>;
async function api<T>(
  path: string,
  data?: unknown,
  retry = true,
  key = "",
  scope = "index",
  options: ReadOptions = {},
): Promise<T> {
  const timeout = AbortSignal.timeout(60000);
  const signal = options.signal
    ? AbortSignal.any([options.signal, timeout])
    : timeout;
  const r = await (path === "state"
    ? (options.started?.response ?? requestState(scope, signal))
    : fetch("/api/" + path, {
        signal,
        method: data ? (path.startsWith("tasks/") ? "PATCH" : "POST") : "GET",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-Karya": "1",
          ...(path.startsWith("tasks?") && catalogFilter(scope)
            ? { "X-Karya-Filter": catalogFilter(scope) }
            : {}),
          ...((path === "do/bulk" && scope.startsWith("list:")) ||
          ((path === "do/project-edit" || path === "do/request") &&
            scope.startsWith("team:")) ||
          (path === "do/order" && scope.startsWith("board:"))
            ? { "X-Karya-View": scope }
            : {}),
          ...(key ? { "Idempotency-Key": key } : {}),
        },
        body: data ? JSON.stringify(data) : undefined,
      }));
  const x = options.started ? options.started.body : await r.json();
  if (r.status === 401 && signedIn) {
    signedIn = false;
    location.reload();
  }
  if (r.status === 428 && retry) {
    const confirmed = await new Promise<boolean>((resolve) =>
      window.dispatchEvent(
        new CustomEvent("karya-confirm", { detail: resolve }),
      ),
    );
    if (!confirmed) throw Error("Action cancelled.");
    return api<T>(path, data, false, key, scope, { signal: options.signal });
  }
  if (!r.ok)
    throw Object.assign(
      Error(typeof x.detail === "string" ? x.detail : "Check your inputs"),
      { status: r.status },
    );
  validate(data && path.startsWith("tasks/") ? "do/status" : path, x);
  if (
    path === "state" ||
    path.startsWith("tasks?") ||
    path.startsWith("projects/")
  )
    expandSchedule(x);
  if (path === "state" && x.tasks) {
    x.scope = scope;
    if (x.overview || x.calendar) x.receivedAt = now();
    if (x.board) {
      if (scope.startsWith("task:"))
        x.focusOnly = new Set(x.tasks.map((task) => task.id));
      for (const lane of Object.values(x.board) as Schema["Lane"][]) {
        x.tasks.push(...lane.tasks);
        delete lane.tasks;
      }
    }
    const pid = scope.split(":")[1] || (x.context && x.projects[0]?.id);
    while (x.more) {
      const next = await api<Schema["Page"]>(
        "tasks?compact=true&batch=true&after=" +
          x.more +
          (pid ? "&project=" + pid : "") +
          (x.context ? "&context=true" : "") +
          (scope.startsWith("archive:") ? "&archived_only=true" : "") +
          (scope.startsWith("schedule") ? "&schedule=true" : ""),
        undefined,
        true,
        "",
        scope,
        { signal: options.signal },
      );
      x.tasks.push(...next.tasks);
      if (next.children) Object.assign((x.children ??= {}), next.children);
      if (x.context) {
        if (!next.context) throw Error("Missing assistant context.");
        x.context.push(...next.context);
      }
      if (next.more != null && next.more <= x.more)
        throw Error("Invalid cursor.");
      x.more = next.more;
    }
    if (x.context) {
      x.context = x.context
        .map(([id, rank, title, owner, creator, parent, status]) => ({
          id,
          rank,
          title,
          owner,
          creator,
          parent,
          status,
          project: Number(pid),
        }))
        .sort(order);
    }
    x.tasks.sort(order);
  }
  return x;
}

function SignIn({ ready, confirming = false }) {
  return config.workstation ? (
    <LocalLogin ready={ready} confirming={confirming} />
  ) : (
    <React.Suspense fallback={<p role="status">Opening sign-in…</p>}>
      <CloudLogin config={config} ready={ready} confirming={confirming} />
    </React.Suspense>
  );
}

function Confirmation() {
  const dialog = React.useRef<HTMLDialogElement>(null);
  const resolve = React.useRef<((value: boolean) => void) | null>(null);
  const [open, setOpen] = use(false);
  useEffect(() => {
    function prompt(event: CustomEvent) {
      if (resolve.current) {
        event.detail(false);
        return;
      }
      resolve.current = event.detail;
      setOpen(true);
    }
    window.addEventListener("karya-confirm", prompt);
    return () => window.removeEventListener("karya-confirm", prompt);
  }, []);
  useEffect(() => {
    if (open) dialog.current?.showModal();
  }, [open]);
  function finish(ok: boolean) {
    dialog.current?.close();
    setOpen(false);
    resolve.current?.(ok);
    resolve.current = null;
  }
  return open ? (
    <dialog
      className="confirmLogin"
      ref={dialog}
      aria-label="Confirm your identity"
      onCancel={() => finish(false)}
    >
      <SignIn confirming ready={async () => finish(true)} />
      <button type="button" onClick={() => finish(false)}>
        Cancel action
      </button>
    </dialog>
  ) : null;
}
const pages: any[] = [
  ["Dashboard", LayoutGrid],
  ["My tasks", CircleCheck],
  ["All dates", Calendar],
  ["Inbox", Inbox],
  ["AI assistant", Sparkles],
  ["Settings", Settings],
];
function StatusSummary({ tasks, overview, params }) {
  const total = overview?.total ?? tasks.length;
  const counts = overview
    ? [overview.todo, total - overview.todo - overview.done, overview.done]
    : [0, 0, 0];
  if (!overview)
    for (const { status } of tasks)
      counts[status === "To do" ? 0 : status === "Done" ? 2 : 1]++;
  return (
    <div className="summaryLine">
      {stages.map((stage, i) => (
        <span key={stage}>
          <em className={"dot d" + i} />
          {params ? (
            <Link
              to={dashboardLink(
                params,
                (["todo", "underway", "done"] as const)[i],
              )}
            >
              {stage} <b>{counts[i]}</b>
            </Link>
          ) : (
            <>
              {stage} <b>{counts[i]}</b>
            </>
          )}
        </span>
      ))}
      {!!total && (
        <svg
          className="distribution"
          aria-hidden="true"
          viewBox={"0 0 " + total + " 1"}
          preserveAspectRatio="none"
        >
          <rect width={total} height="1" fill="currentColor" />
          <rect x={counts[0]} width={counts[1]} height="1" fill="#d68a0f" />
          <rect
            x={counts[0] + counts[1]}
            width={counts[2]}
            height="1"
            fill="#26996f"
          />
        </svg>
      )}
    </div>
  );
}

function DeadlineWeek({ tasks, selected, select, week }) {
  const counts = new Map<string, number>();
  if (!week)
    for (const t of tasks)
      if (t.status !== "Done") {
        const d = dayKey(t.due);
        counts.set(d, (counts.get(d) || 0) + 1);
      }
  const today = new Date();
  return (
    <div
      className="week"
      role="group"
      aria-label="Filter open tasks by deadline"
    >
      {Array.from({ length: 7 }, (_, i) => {
        const d = new Date(today);
        d.setDate(d.getDate() + i);
        const key = d.toDateString(),
          count = week?.[i] ?? counts.get(key) ?? 0;
        return (
          <button
            key={key}
            aria-pressed={selected === key}
            aria-label={key + ", " + countLabel(count, "open task")}
            onClick={() => select(selected === key ? "" : key)}
          >
            <span>{i ? weekday(d) : "Today"}</span>
            <b>{d.getDate()}</b>
            <small>{count ? count + " due" : "Free"}</small>
          </button>
        );
      })}
    </div>
  );
}
let tag = (t) => (
  <span className={"tag " + t.priority}>
    <span aria-hidden="true" className="priorityBars" />
    {t.priority}
  </span>
);
const BoardCard = React.memo(function BoardCard({
  t,
  childTasks,
  childTotal,
  wasMoved,
  canMove,
  saving,
  dragging,
  finishDrag,
  ownerName,
  today,
  late,
}: any) {
  const finished =
    childTotal?.[1] ?? childTasks?.filter((a) => a.status === "Done").length;

  return (
    <a
      href={"/tasks/" + t.id}
      key={t.id}
      className="card routeLink"
      data-task-id={t.id}
      data-moved={wasMoved || undefined}
      draggable={canMove}
      onDragStart={(e) => {
        if (saving.current) return e.preventDefault();
        dragging.current = t;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(t.id));
      }}
      onDragEnd={finishDrag}
    >
      <div className="cardTop">
        <small>
          {wasMoved && <Plane />}
          {t.parent ? "K-" + t.parent + " / " : ""}K-{t.id}
        </small>
        {tag(t)}
      </div>
      <strong>{t.title}</strong>
      {t.details?.labels && (
        <div className="cardLabels">
          {t.details.labels
            .split(",")
            .map((l) => l.trim())
            .filter(Boolean)
            .slice(0, 2)
            .map((label, i) => (
              <span key={i}>{label}</span>
            ))}
        </div>
      )}
      {(childTotal || childTasks) && (
        <div className="childProgress">
          <GitBranch />
          <progress
            aria-label="Subtasks complete"
            value={finished}
            max={childTotal?.[0] ?? childTasks.length}
          />
          {finished}/{childTotal?.[0] ?? childTasks.length}
        </div>
      )}
      <div>
        <span className={late ? "late" : ""}>
          <CalendarDays />
          {dayKey(t.due) === today ? "Today" : date(t.due)}
        </span>
        {person(t.owner, ownerName)}
      </div>
    </a>
  );
});
const person = (i, name) => (
  <span title={name} className={"avatar a" + (i % 4)}>
    {name
      .split(" ")
      .map((n) => n[0])
      .join("")
      .toUpperCase()
      .slice(0, 2)}
  </span>
);
// Keep large project menus intact during drawer edits, drags and saves.
const ProjectMenu = React.memo(function ProjectMenu({
  projects,
  selected,
  hide,
}: {
  projects: Schema["ProjectView"][];
  selected: number;
  hide: (show: boolean) => void;
}) {
  return projects.map((x) => (
    <Link
      to={pathFor("Board", x.id)}
      key={x.id}
      className={selected === x.id ? "routeLink sel" : "routeLink"}
      onClick={() => hide(false)}
    >
      <Folder />
      {x.name}
    </Link>
  ));
});

function titleQuery(
  user: number,
  project: number,
  revision: number,
  create: boolean,
) {
  return {
    queryKey: ["choices", user, project, revision, create],
    staleTime: 30000,
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      const items: Schema["Choices"]["items"] = [];
      const templates: Schema["TaskTemplate"][] = [];
      let after = 0;
      do {
        const result = await api<Schema["Choices"]>(
          "choices/" +
            project +
            "?after=" +
            after +
            (create ? "&templates=true" : ""),
          undefined,
          true,
          "",
          "index",
          { signal },
        );
        if (result.more !== null && result.more <= after)
          throw Error("Invalid cursor.");
        items.push(...result.items);
        if (create) {
          if (!result.templates) throw Error("Missing templates.");
          templates.push(...result.templates);
        }
        after = result.more;
      } while (after);
      items.sort((a, b) => a[1] - b[1] || a[0] - b[0]);
      templates.sort((a, b) => a.rank - b.rank || a.id - b.id);
      return { items, templates };
    },
  };
}

function App({ initial }) {
  const [editor, setEditor] = use<{ task: Task; revision: number } | null>(
    null,
  );

  const [receipt, confirmSave] = use("");
  useEffect(() => {
    if (!receipt) return;
    const timer = window.setTimeout(() => confirmSave(""), 4200);
    return () => window.clearTimeout(timer);
  }, [receipt]);
  const dragging = React.useRef(null);
  const [targetLane, setTargetLane] = use("");
  const [moved, setMoved] = use<number | null>(null);
  useEffect(() => {
    if (moved === null) return;
    const timer = window.setTimeout(() => setMoved(null), 750);
    return () => window.clearTimeout(timer);
  }, [moved]);
  const finishDrag = React.useCallback(() => {
    dragging.current = null;
    setTargetLane("");
  }, []);
  const [quick, setQuick] = use(false);
  const [projectForm, setProjectForm] = use(false);
  const [s, S] = use<any>(initial),
    [draft, showTask] = use<any>(null),
    [err, E] = use(""),
    [menu, H] = use(false),
    [busy, B] = use(false),
    [answer, A] = use(""),
    [mode, M] = use("Plan"),
    [contextTask, chooseTask] = use(0);
  const directory = React.useMemo(
    () => new Map<number, string>((s?.users ?? []).map((u) => [u.id, u.name])),
    [s?.users],
  );
  const children = React.useMemo(() => {
    const map = new Map<number, any[]>();
    for (const task of s?.tasks ?? [])
      if (task.parent) {
        if (!map.has(task.parent)) map.set(task.parent, []);
        map.get(task.parent).push(task);
      }
    return map;
  }, [s?.tasks]);
  const {
    page,
    panel,
    pid,
    task,
    detached,
    openingDirect,
    focus,
    focused,
    loadingFocus,
    error,
    params,
    filter,
    openTask,
    loc,
    navigate,
    destination,
  } = useWorkspaceRoute(s, api);
  const editing = !!editor && editor.task.id === task?.id;
  const origin = loc.state?.background || loc;
  const background = React.useMemo(
    () => ({ pathname: origin.pathname, search: origin.search }),
    [origin.pathname, origin.search],
  );
  const currentKey = React.useRef(loc.key);
  const [closingKey, setClosingKey] = use<string | null>(null);
  React.useLayoutEffect(() => {
    currentKey.current = loc.key;
    setClosingKey(null);
  }, [loc.key]);
  // On sign-in, load the redirect target before resolving a deep link.
  const authPage = ["/login", "/register"].includes(loc.pathname);
  const from = authPage && loc.state?.from;
  const redirect =
    typeof from === "string" && /^\/(?!\/)[a-zA-Z0-9_/-]*(?:\?.*)?$/.test(from)
      ? from
      : null;
  let boardScope = scopeFor(
    redirect ? new URL(redirect, location.origin) : origin,
  );
  const selectedDay = coveredDay(s, boardScope);
  if (selectedDay) boardScope = "overview";
  if (s?.scope !== boardScope && coversFilter(s?.scope, boardScope))
    boardScope = s.scope;
  // Reload preserves the background URL. Its first page may omit the open
  // task, particularly for later lanes and cross-project Quick Open hits.
  if (
    task &&
    loc.state?.background &&
    s.scope?.startsWith("task:") &&
    boardScope === "board:" + task.project
  )
    boardScope = "task:" + task.id;
  const partial = !!s?.board && Object.values(s.board).some((l: any) => l.next);
  // A complete board already contains the title, labels, custom fields
  // and dates for every active task. Keep the unfiltered data when typing
  // or clearing a filter. A board with a cursor still needs the catalog.
  if (
    page === "Board" &&
    s?.board &&
    !partial &&
    s.scope === "board:" + pid &&
    (boardScope === "index:" + pid ||
      boardScope.startsWith("index:" + pid + ":"))
  )
    boardScope = s.scope;
  // Editors on a partial view need titles, plus template content for drafts.
  // Keep the current view and its cursors while those load separately.
  const editorProject = draft?.project ?? task?.project;
  function needsTitles(project: number) {
    return (
      s.scope !== "index" &&
      s.scope !== "index:" + project &&
      (!s.board || detached || partial)
    );
  }
  function requestTitles(project: number, create: boolean) {
    // Start at the click. The editor subscribes to this same request as it
    // mounts. Opening a read-only drawer still fetches no choices.
    if (needsTitles(project))
      void cache.prefetchQuery(
        titleQuery(s.me.id, project, s.revision, create),
      );
  }
  const choicesOnly = !!(
    editorProject &&
    (draft || editing) &&
    needsTitles(editorProject)
  );
  // Keep the choices and version that the user began editing. Refetching
  // and remounting the form on each activity event loses unsubmitted text.
  const choices = useQuery({
    ...titleQuery(
      s?.me?.id,
      editorProject,
      draft?.revision ?? editor?.revision,
      !!draft,
    ),
    enabled: choicesOnly,
  });
  // The dashboard includes active event links for the Inbox.
  // Keep a fuller catalog when leaving an editor or clearing a search.
  if (
    ["schedule", "overview"].includes(s?.scope) &&
    ["summary", "activity"].includes(boardScope)
  )
    boardScope = s.scope;
  if (s?.scope === "schedule" && boardScope === "overview")
    boardScope = "schedule";
  // These project views already have the same authorized roster and
  // project-wide progress as Team. Keep the active page (and its cursors)
  // for Back, and use the smaller Team scope if a new snapshot is needed.
  const teamScope = "team:" + pid;
  if (
    boardScope === teamScope &&
    !catalogFilter(s?.scope) &&
    s?.scope?.split(":")[1] === String(pid) &&
    /^(board|list|timeline|overview|dates|index|schedule):/.test(s.scope)
  )
    boardScope = s.scope;
  if (
    /^(schedule|context|timeline|overview|dates)/.test(boardScope) &&
    (s?.scope === "index" || s?.scope === "index:" + boardScope.split(":")[1])
  )
    boardScope = s.scope;
  const scope =
    s?.scope === "index" &&
    (task ||
      boardScope === "summary" ||
      boardScope === "activity" ||
      boardScope.startsWith("index:"))
      ? "index"
      : boardScope;
  // Opening an already loaded card needs no read. Keep it in the next
  // snapshot if another tab changes the board while the drawer is open.
  const refreshScope =
    !detached && task && scope === "board:" + task.project
      ? "task:" + task.id
      : page === "Team" && !task && !draft && !quick
        ? teamScope
        : scope;
  const modal =
    closingKey === loc.key ? null : draft || (editing ? editor.task : focused);
  const saving = React.useRef(false);
  const attempt = React.useRef<{ payload: string; key: string } | null>(null);
  const assistantView = React.useRef(0);
  function workspaceQuery(next: string) {
    return {
      queryKey: ["workspace", s.me.id, next],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        api("state", undefined, true, "", next, { signal }),
    };
  }
  function searchTasks(value: string) {
    // A paged List cannot answer even a single match locally. Start its
    // catalog read on input so route rendering can overlap the request.
    // The effect below owns cancellation, errors and applying the result.
    if (page === "List" && s.listing && s.scope === scope && !busy && value) {
      const query = new URLSearchParams(params);
      query.delete("page");
      query.set("q", value);
      const next = scopeFor({
        pathname: loc.pathname,
        search: query.toString(),
      });
      if (catalogFilter(next)) void cache.prefetchQuery(workspaceQuery(next));
    }
    filter({ q: value });
  }
  const epoch = React.useRef(0);
  useEffect(() => {
    if (!s?.scope || s.scope === scope || busy || page === "Entry") return;
    // A deep-link snapshot already has the complete first board page.
    // Remove only the additional drawer records on return to that board.
    // A stale or replayed save goes through refresh() before busy clears.
    if (!task && s.focusOnly && scope === "board:" + s.tasks[0]?.project) {
      S(returnToBoard(s, scope));
      return;
    }
    const seq = ++epoch.current;
    const query = workspaceQuery(scope);
    cache
      .fetchQuery(query)
      .then((x) => {
        if (seq === epoch.current) {
          S(x);
          offline(false);
        }
      })
      .catch(() => {
        if (seq === epoch.current) offline(true);
      });
    return () => {
      epoch.current++;
      void cache.cancelQueries({ queryKey: query.queryKey, exact: true });
    };
  }, [scope, s?.scope, busy, page]);
  async function more(stage: string) {
    const after = s.board[stage].next;
    try {
      const lane = await api<Schema["Lane"]>(
        "boards/" +
          pid +
          "/lane?" +
          new URLSearchParams({ status: stage, after }),
      );
      S((prev) => {
        if (
          prev.scope !== scope ||
          prev.revision !== s.revision ||
          prev.board?.[stage]?.next !== after ||
          saving.current
        )
          return prev;
        const tasks = new Map(prev.tasks.map((t) => [t.id, t] as const));
        for (const t of lane.tasks) tasks.set(t.id, t);
        return {
          ...prev,
          tasks: Array.from(tasks.values()).sort(order),
          children: lane.children
            ? { ...prev.children, ...lane.children }
            : prev.children,
          board: {
            ...prev.board,
            [stage]: { total: lane.total, next: lane.next },
          },
        };
      });
    } catch (e) {
      E(e.message);
    }
  }
  const reportView = page === "Dashboard" && !!params.get("scope");
  const metric = page === "Dashboard" && !reportView ? metricFor(params) : null;
  const q = params.get("q") || "",
    owner = params.get("owner") || "",
    pr = params.get("priority") || "",
    due = params.get("due") || "",
    day = params.get("day") || "";
  // Stable lane arrays let the virtualizer retain measurements across a
  // drawer open/close. Rebuild on edits, paging, reordering or a new board.
  const boardRows = React.useMemo(() => {
    if (
      !s?.board ||
      s.scope !== scope ||
      page !== "Board" ||
      q ||
      owner ||
      pr ||
      due
    )
      return null;
    const rows = new Map<string, Task[]>();
    for (const t of s.tasks) {
      if (t.archived || t.project !== pid) continue;
      if (!rows.has(t.status)) rows.set(t.status, []);
      rows.get(t.status)!.push(t);
    }
    return rows;
  }, [s?.board, s?.scope, s?.tasks, scope, page, pid, q, owner, pr, due]);
  const monthKey = calendarMonth(params.get("month"));
  const month = monthKey ? new Date(monthKey + "-01T00:00") : new Date();
  const L = (d: Date) =>
    filter({ month: local(d.getTime() / 1000).slice(0, 7) });
  function T(next) {
    // Later pages and search results use the same authorized focus read.
    // Opening them must leave the original window and ordering intact.
    setEditor(null);
    if (next && !next.id) requestTitles(next.project, true);
    showTask(next && !next.id ? { ...next, revision: s.revision } : null);
    if (!next || next.id) openTask(next);
  }
  // One router subscription for the whole collection. Keep real links for
  // copy, new-tab and modified clicks. Commit the dialog and its autofocus
  // before the next keyboard action can target the underlying board.
  function followTask(e: React.MouseEvent<HTMLElement>) {
    if (
      e.defaultPrevented ||
      e.button !== 0 ||
      e.metaKey ||
      e.ctrlKey ||
      e.shiftKey ||
      e.altKey ||
      !(e.target instanceof Element)
    )
      return;
    const link = e.target.closest<HTMLAnchorElement>("a[data-task-id]");
    if (!link || link.target || !e.currentTarget.contains(link)) return;
    e.preventDefault();
    flushSync(() => navigate(link.pathname, { state: { background } }));
  }
  useEffect(() => {
    setEditor(null);
    showTask(null);
    setProjectForm(false);
    H(false);
    setQuick(false);
    E("");
  }, [loc.pathname]);
  useEffect(() => {
    assistantView.current++;
    chooseTask(0);
    A("");
    window.scrollTo(0, 0);
  }, [page, pid, panel, metric]);
  async function refresh() {
    const seq = ++epoch.current;
    let x = await api("state", undefined, true, "", refreshScope);
    if (seq === epoch.current) {
      S(x);
      offline(false);
    }
    return x;
  }
  useEffect(() => {
    let listen = (e) => {
      if (quick || document.querySelector(".confirmLogin[open]")) return;
      if (e.isComposing || e.defaultPrevented) return;
      if (
        e.key === "/" &&
        !modal &&
        !projectForm &&
        !e.altKey &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.target.closest?.("input, textarea, select, [contenteditable]")
      ) {
        const field = document.querySelector<HTMLInputElement>("#search");
        if (field) {
          e.preventDefault();
          field.focus();
          field.select();
        }
      }
      if (e.key === "Escape") {
        T(null);
        setProjectForm(false);
        H(false);
      }
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !modal &&
        !projectForm
      ) {
        e.preventDefault();
        H(false);
        setQuick(true);
      }
    };
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, [quick, modal, projectForm, loc.key]);
  function nav(n, id = pid) {
    navigate(pathFor(n, id));
  }
  async function act(op: Command, d: any = {}, close = true) {
    if (busy || saving.current) return;
    confirmSave("");
    saving.current = true;
    epoch.current++;
    B(true);
    E("");
    let committed = false;
    let body = { project: pid, ...d };
    if (op === "create") {
      delete body.id;
      delete body.version;
    }
    if (op === "status") {
      const patch: Schema["StatusPatch"] = {
        project: body.project,
        version: body.version,
        status: body.status,
      };
      body = patch;
    }
    const path = op === "status" ? "tasks/" + d.id : "do/" + op;
    const payload =
      op === "settings" || op === "ai"
        ? crypto.randomUUID()
        : JSON.stringify([path, body]);
    if (attempt.current?.payload !== payload)
      attempt.current = { payload, key: crypto.randomUUID() };
    if (op === "status")
      S({
        ...s,
        tasks: s.tasks.map((t) =>
          t.id === d.id ? { ...t, status: d.status } : t,
        ),
      });
    try {
      const view = assistantView.current;
      const result = await api<Result>(
        path,
        body,
        true,
        attempt.current.key,
        page === "Team" ? teamScope : s.scope,
      );
      committed = true;
      attempt.current = null;
      if (op === "test-provider" || op === "ai") {
        if (op === "test-provider") E("Provider check succeeded");
        else if (view === assistantView.current) A(result.answer);
        // Usage is counted by the server, including requests from other users.
        if (s.settings) await refresh();
        return;
      }
      if (op === "settings") E("Settings saved");
      const closing = close && currentKey.current === loc.key;
      if (closing) {
        // Both history traversal and router replacement can commit later.
        // Don't render a fresh read-only drawer on the way out of an edit.
        if (task) setClosingKey(loc.key);
        T(null);
      }
      if (op === "project") setProjectForm(false);
      const teamEdit =
        page === "Team" &&
        ((op === "project-edit" && result.project?.id === pid) ||
          (op === "request" &&
            result.membership?.project === pid &&
            result.membership.user === d.user));
      if (
        !detached &&
        result.changed &&
        (teamEdit ||
          ((op === "edit" || op === "status") && staysOnPage(s, result)) ||
          (op === "comment" && !result.changed.length) ||
          (!catalogFilter(s.scope) &&
            !s.context &&
            !s.timeline &&
            !s.archive &&
            !s.overview &&
            !s.calendar &&
            (!s.listing || result.refill))) &&
        result.base === s.revision &&
        !(
          s.board &&
          ((op === "order" && !result.ordered) ||
            result.changed.some(
              (t) => t.parent || s.children?.[t.id] || op === "detach",
            ))
        )
      ) {
        const updated = merge(s, result);
        // An edit can rename exactly one item without affecting the order.
        // Carry the title list across that confirmed revision only. Preserve
        // the original expiry, even across a series of edits.
        if (
          op === "edit" &&
          choicesOnly &&
          choices.data &&
          editing &&
          editor.revision === result.base &&
          result.changed.length === 1
        ) {
          const next = result.changed[0];
          const { items } = choices.data;
          const i = items.findIndex(([id]) => id === next.id);
          if (
            next.id === editor.task.id &&
            next.project === editorProject &&
            !next.archived &&
            items[i]?.[1] === next.rank
          ) {
            let titles = items;
            if (items[i][2] !== next.title) {
              titles = items.slice();
              titles[i] = [next.id, next.rank, next.title];
            }
            cache.setQueryData(
              ["choices", s.me.id, editorProject, result.revision, false],
              { items: titles, templates: [] },
              { updatedAt: choices.dataUpdatedAt },
            );
          }
        }
        S(
          closing && task && !loc.state?.background && updated.focusOnly
            ? returnToBoard(updated, "board:" + task.project)
            : updated,
        );
      } else await refresh();
      // A receipt describes an acknowledged write, never the optimistic row.
      if (op === "status" && !result.replayed) setMoved(d.id);
      if (
        !result.replayed &&
        result.id &&
        (op === "create" || op === "edit" || op === "status")
      ) {
        const row = result.changed?.find((x) => x.id === result.id);
        const before = s.tasks.find((x) => x.id === result.id);
        const handoff =
          row &&
          (op === "create" || (editor?.task ?? before)?.owner !== row.owner);
        confirmSave(
          "K-" +
            result.id +
            " · " +
            (op === "status"
              ? d.status
              : handoff
                ? "Assigned to " + user(row.owner)
                : op === "create"
                  ? "Created"
                  : "Saved"),
        );
      }
      if (op === "bulk" && !result.replayed) confirmSave("Bulk changes saved");
      if (op === "restore" && !result.replayed)
        confirmSave("K-" + d.id + " restored");
      if (op === "project") {
        setProjectForm(false);
        nav("Board", result.id);
      }
      if (op === "manual") E("Reminder queued");
      if (op === "plan") {
        A("");
        E(result.count + " tasks created");
      }
      if (op === "profile") E("Preferences saved");
      if (op === "project-edit") E("Project saved");
      return true;
    } catch (e: any) {
      if (committed) {
        offline(true);
        E("Saved. Refresh to see the latest changes.");
        return true;
      }
      if (op === "status") S(s);
      if (e.status && e.status < 500) attempt.current = null;
      E(e.message);
    } finally {
      saving.current = false;
      B(false);
    }
  }
  const [saved, save] = use<string[]>([]);
  const [syncError, offline] = use(false);
  useEffect(() => {
    const disconnect = () => offline(true);
    window.addEventListener("offline", disconnect);
    if (!navigator.onLine) disconnect();
    return () => window.removeEventListener("offline", disconnect);
  }, []);
  const active = !!s;
  useEffect(() => {
    if (!s?.me) return;
    const key = "karya-views-" + s.me.id;
    try {
      const next = JSON.parse(localStorage.getItem(key) || "[]").filter((x) =>
        /^\/(dashboard|projects|my-tasks|calendar|inbox|tasks)(\/|\?|$)/.test(
          x,
        ),
      );
      save((prev) => (prev.length || next.length ? next : prev));
    } catch {
      save((prev) => (prev.length ? [] : prev));
    }
  }, [s?.me?.id]);
  // A pending read always uses the currently visible route, so a change of
  // page within the same revision doesn't need a new long poll.
  const currentScope = React.useEffectEvent(() => refreshScope);
  const refreshDates = React.useEffectEvent(
    () =>
      !modal &&
      ["Dashboard", "Analytics", "Calendar", "All dates"].includes(page) &&
      s.scope === refreshScope &&
      datesExpired(s),
  );
  useEffect(() => {
    if (!s?.me || s.me.role === "pending" || busy) return;
    let live = true,
      watching = false,
      inflight = false;
    async function sync(revision?: number) {
      if (document.hidden || (inflight && revision == null)) return;
      inflight = true;
      try {
        const latest = revision ?? (await api("version")).revision;
        while (
          live &&
          !saving.current &&
          (latest !== s.revision || refreshDates())
        ) {
          const seq = epoch.current;
          const requested = currentScope();
          const fresh = await api("state", undefined, true, "", requested, {
            signal: controller.signal,
          });
          if (!live || saving.current) return;
          if (seq !== epoch.current) continue;
          // The same board can gain or lose a focused card during a read.
          // Fetch the correct snapshot before retiring the current watcher.
          if (currentScope() !== requested) continue;
          S(fresh);
          offline(false);
          return;
        }
      } catch {
        if (live) offline(true);
      } finally {
        inflight = false;
      }
    }
    const controller = new AbortController();
    async function watch() {
      if (watching) return;
      watching = true;
      try {
        while (live && config.workstation && !document.hidden) {
          try {
            const r = await fetch("/api/local/updates?since=" + s.revision, {
              headers: { "X-Karya": "1" },
              signal: controller.signal,
            });
            if (r.status === 401) {
              if (live) location.reload();
              return;
            }
            if (!r.ok) break;
            const next = await r.json();
            if (live && next.revision !== s.revision) {
              await sync(next.revision);
              return;
            }
          } catch {
            break;
          }
        }
      } finally {
        watching = false;
      }
    }
    watch();
    const poll = () => void sync();
    const resume = () => {
      if (!document.hidden) {
        if (config.workstation) void watch();
        if (!config.workstation || refreshDates()) poll();
      }
    };
    const timer = setInterval(poll, config.workstation ? 30000 : 60000);
    window.addEventListener("focus", poll);
    document.addEventListener("visibilitychange", resume);
    return () => {
      live = false;
      clearInterval(timer);
      controller.abort();
      window.removeEventListener("focus", poll);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [s?.me?.id, s?.me?.role, s?.revision, busy]);

  useEffect(() => {
    if (!active) return;
    let last = Date.now();
    function renew() {
      if (document.hidden || Date.now() - last < 3600000) return;
      last = Date.now();
      api("renew", {}).catch(() => {
        last = 0;
      });
    }
    window.addEventListener("pointerdown", renew);
    window.addEventListener("keydown", renew);
    window.addEventListener("scroll", renew, { passive: true });
    return () => {
      window.removeEventListener("pointerdown", renew);
      window.removeEventListener("keydown", renew);
      window.removeEventListener("scroll", renew);
    };
  }, [active]);
  if (!s && !authPage)
    return (
      <Navigate
        replace
        to="/login"
        state={{
          from:
            loc.pathname === "/" && !loc.search
              ? null
              : loc.pathname + loc.search,
        }}
      />
    );
  if (!s)
    return (
      <SignIn
        ready={async () => {
          await refresh();
          signedIn = true;
          sessionChannel?.postMessage("signed-in");
        }}
      />
    );
  const me = s.me,
    admin = me.role === "admin",
    logout = async () => {
      try {
        await api("logout", {});
        signedIn = false;
        sessionChannel?.postMessage("signed-out");
        location.replace("/login");
      } catch {
        E("Sign out failed. Check your connection and retry.");
      }
    };
  if (me.role === "pending")
    return (
      <AuthShell
        title="Waiting for admin approval"
        hint="Your account is verified. Check again after an administrator approves access."
      >
        <button onClick={() => refresh().catch((e) => E(e.message))}>
          Check access
        </button>
        <button onClick={logout}>Sign out</button>
        {err}
      </AuthShell>
    );
  if (page === "Entry" && !error)
    return <Navigate replace to={redirect ?? destination} />;
  if (openingDirect && closingKey !== loc.key)
    return syncError ? (
      <button
        className="toast"
        onClick={() => refresh().catch(() => offline(true))}
      >
        Retry opening task
      </button>
    ) : (
      <p role="status">Opening task…</p>
    );
  if (
    error ||
    task?.archived ||
    s.projects.some((p) => p.id === task?.project && p.details.archived)
  )
    return (
      <div className="app">
        <RouteError code={error || 404} />
      </div>
    );
  let project = s.projects.find((x) => x.id === pid);
  let id = project?.id || 0;
  const manager = project?.manager === me.id;
  const managesTasks = manager && !project?.details.independent;
  const custom = project?.details?.stages || [];
  const workflow = workflowStages(custom);
  const closedProjects = new Set(
    s.projects.filter((p) => p.details.archived).map((p) => p.id),
  );
  const notifications = s.events.filter(
    (e) =>
      e.recipient === me.id &&
      s.preferences.notify !== "none" &&
      (s.preferences.notify !== "mentions" || e.action === "Mention"),
  );
  const unread = notifications.filter(
    (e) => e.id > (s.preferences.read || 0),
  ).length;
  const here = loc.pathname + loc.search;
  function savedName(href: string) {
    const [path, query] = href.split("?");
    const [, area, id, tab] = path.split("/");
    const projectName =
      area === "projects" && s.projects.find((p) => String(p.id) === id)?.name;
    const label = projectName
      ? projectName + " · " + (tab || "board")
      : path.slice(1).replaceAll("/", " · ");
    return [label, ...new URLSearchParams(query).values()].join(" · ");
  }
  function favorite() {
    const next = saved.includes(here)
      ? saved.filter((x) => x !== here)
      : [...saved, here].slice(-15);
    localStorage.setItem("karya-views-" + me.id, JSON.stringify(next));
    save(next);
  }

  const membership = new Map<number, Schema["Membership"]>();
  const activeUsers = new Set<number>();
  for (const m of s.members) {
    if (m.project === id) membership.set(m.user, m);
    if (m.active) activeUsers.add(m.user);
  }
  const members = s.users.filter((u) => membership.get(u.id)?.active);
  const user = (i, fallback = "Former member") =>
    directory.get(Number(i)) || fallback;
  const avatar = (i) => person(i, user(i));
  let tabs: any[] = [
    ["Board", Columns3],
    ["List", List],
    ["Calendar", Calendar],
    ["Timeline", CalendarRange],
    ["Analytics", ChartNoAxesColumn],
    ["Archive", Archive],
    ["Team", Users],
  ];
  let personal = [
    "Dashboard",
    "My tasks",
    "Projects",
    "All dates",
    "Inbox",
    "Settings",
  ].includes(page);
  const term = filterText(q);
  const today = dayKey(now());
  const startScreen = !project && (page === "Board" || page === "Dashboard");
  const dashboard = page === "Dashboard" && !startScreen;
  const projectView = project && !personal && page !== "AI assistant";
  const matchesFields = (t) =>
    (!owner || owner == t.owner) &&
    (!pr || pr === t.priority) &&
    (!term ||
      (
        t.title +
        " #" +
        t.id +
        " " +
        (t.details.labels || "") +
        " " +
        (t.details.custom || "")
      )
        .toLowerCase()
        .includes(term));
  const baseTasks = s.tasks.filter(
    (t) =>
      !closedProjects.has(t.project) &&
      (page === "Archive" ? !!t.archived : !t.archived) &&
      (personal || t.project === id) &&
      (page !== "My tasks" || t.owner === me.id) &&
      matchesFields(t) &&
      (!due ||
        (due === "Overdue"
          ? t.due < now() && t.status !== "Done"
          : dayKey(t.due) === today)),
  );
  const tasks =
    dashboard && day
      ? baseTasks.filter((t) => dayKey(t.due) === day && t.status !== "Done")
      : baseTasks;
  const contexts = s.context && s.scope === scope ? s.context : tasks;
  const selectedContext = contextTask
    ? contexts.find((x) => x.id === contextTask)
    : null;
  const assigned = new Map<number, number>();
  if (page === "AI assistant" && mode === "Assign")
    for (const t of contexts)
      if (t.status !== "Done")
        assigned.set(t.owner, (assigned.get(t.owner) ?? 0) + 1);
  const canEditContext =
    selectedContext && (managesTasks || selectedContext.creator === me.id);
  const canApplyPlan =
    !contextTask ||
    (canEditContext &&
      !selectedContext.parent &&
      selectedContext.status !== "Done");
  const citedIds = new Set(
    Array.from(answer.matchAll(/#(\d+)\b/g), (match) => Number(match[1])),
  );
  const loadingList = s.scope !== scope && !task && !draft && !quick;
  const listing = loadingList ? null : s.listing;
  const timeline = page === "Timeline" && !loadingList ? s.timeline : null;
  const archive = page === "Archive" && !loadingList ? s.archive : null;
  const overview =
    (dashboard || page === "Analytics") && !loadingList
      ? selectedDay
        ? selectedDay.overview
        : s.overview
      : null;
  const weekSummary =
    dashboard && (selectedDay || loadingList) ? s.overview : overview;
  const dates =
    ["Calendar", "All dates"].includes(page) && !loadingList
      ? s.calendar
      : null;
  const asOf = overview?.at ?? now();
  const dashboardOverdue =
    dashboard && !metric && !loadingList && me.role === "manager"
      ? (overview?.overdue ??
        tasks.filter((t) => t.status !== "Done" && t.due < asOf).length)
      : 0;
  const [firstDue, endDue] = overview?.day ?? [-2147483648, 2147483648];
  const listTotal = listing?.total ?? tasks.length;
  const listPage =
    listing?.page ??
    Math.min(
      Math.max(1, Math.floor(Number(params.get("page"))) || 1),
      Math.max(1, Math.ceil(tasks.length / 50)),
    );
  const windowTasks = listing
    ? tasks
    : tasks.slice((listPage - 1) * 50, listPage * 50);
  const activeFilters = q || owner || pr || due || day;
  const laneCounts =
    s.scope === scope && !q && !owner && !pr && !due ? s.board : null;
  const progress =
    page === "Team" && !loadingList
      ? (s.timeline ?? s.calendar ?? s.overview)
      : (timeline ?? overview ?? dates ?? archive);
  const taskCount =
    progress?.total ??
    listing?.total ??
    (laneCounts
      ? (Object.values(laneCounts).reduce(
          (n: number, l: any) => n + l.total,
          0,
        ) as number)
      : tasks.length);
  const complete =
    progress?.done ??
    listing?.done ??
    laneCounts?.Done?.total ??
    (projectView ? tasks.filter((t) => t.status === "Done").length : 0);
  const isDawnBoard =
    projectView && page === "Board" && !project.details.archived;
  const showDawnProgress = !!(
    isDawnBoard &&
    !activeFilters &&
    !syncError &&
    s.scope === scope &&
    (laneCounts || (!partial && (scope === "index" || scope === "index:" + id)))
  );
  const todayLabel =
    (dashboard || startScreen) &&
    new Date().toLocaleDateString("en-GB", {
      weekday: "long",
      month: "long",
      day: "numeric",
    });
  let create = (parent = null, title = "") =>
    T({
      project: id,
      parent,
      title,
      owner: me.id,
      priority: "Medium",
      due: now() + 86400,
    });
  function card(t) {
    return (
      <BoardCard
        key={t.id}
        t={t}
        childTasks={children.get(t.id)}
        childTotal={s.children?.[t.id]}
        wasMoved={moved === t.id}
        canMove={managesTasks || t.creator === me.id || t.owner === me.id}
        saving={saving}
        dragging={dragging}
        finishDrag={finishDrag}
        ownerName={user(t.owner)}
        today={today}
        late={t.due < now() && t.status !== "Done"}
      />
    );
  }
  function projectPaging(
    view: "timeline" | "archive",
    window: Schema["Window"],
  ) {
    return (
      window && {
        ...window,
        label: view === "archive" ? "archived tasks" : "timeline",
        key: [view, me.id, id, s.revision],
        read: (offset: number, signal: AbortSignal) =>
          api<Schema["Page"]>(
            `projects/${id}/${view}?offset=${offset}&version=${s.revision}`,
            undefined,
            true,
            "",
            scope,
            { signal },
          ),
        refresh: () => refresh().catch(() => offline(true)),
      }
    );
  }
  function datePaging(
    total: number,
    low: number,
    high: number,
    calendar: boolean,
  ) {
    const projectId = personal ? 0 : id;
    return {
      total,
      size: (calendar ? dates : overview).size,
      key: ["dates", me.id, projectId, calendar, low, high, s.revision],
      label: "dates",
      read: (offset: number, signal: AbortSignal) =>
        api<Schema["Page"]>(
          `projects/${projectId}/dates?calendar=${calendar}&offset=${offset}&version=${s.revision}&low=${low}&high=${high}`,
          undefined,
          true,
          "",
          scope,
          { signal },
        ),
      refresh: () => refresh().catch(() => offline(true)),
    };
  }
  function list(ts, emptyText = "No tasks here yet.", paging = null) {
    return ts.length ? (
      <LaneCards
        paging={paging}
        items={paging ? ts.slice(0, paging.size) : ts}
        rows
        more={null}
        card={(t) => (
          <a
            href={"/tasks/" + t.id}
            data-task-id={t.id}
            key={t.id}
            className="row taskRow routeLink"
            data-moved={moved === t.id || undefined}
          >
            <small>K-{t.id}</small>
            <strong>{t.title}</strong>
            {tag(t)}
            <span className="taskStatus">
              <em className={"dot d" + stages.indexOf(t.status)} />
              {t.status}
            </span>
            <span
              className={t.due < now() && t.status !== "Done" ? "late" : ""}
            >
              {date(t.due)}
            </span>
            {avatar(t.owner)}
          </a>
        )}
      />
    ) : (
      <PaperEmpty
        detail={
          activeFilters && !day
            ? "Try clearing a filter to widen the view."
            : undefined
        }
      >
        {syncError
          ? "Refresh to check tasks."
          : q || owner || pr || due
            ? "No tasks match these filters."
            : page === "My tasks"
              ? "You have no assigned tasks."
              : emptyText}
      </PaperEmpty>
    );
  }
  const activityLabels = new Map([
    ["create", "Created"],
    ["edit", "Edited"],
    ["restore", "Restored"],
    ["duplicate", "Duplicated"],
    ["comment", "Commented"],
    ["manual", "Reminder queued"],
    ["request", "Membership change requested"],
    ["approve accept", "Membership change approved"],
    ["approve reject", "Membership change rejected"],
  ]);
  function events(es) {
    if (!es.length) return null;
    const activeTasks = new Map<number, string>(
      s.tasks.filter((t) => !t.archived).map((t) => [t.id, t.title]),
    );
    return es.map((e) => (
      <div
        className="row trail"
        key={e.id}
        data-new={
          (e.recipient === me.id && e.id > (s.preferences.read || 0)) ||
          undefined
        }
      >
        <small>
          {e.recipient === me.id && e.id > (s.preferences.read || 0) && (
            <b>Unread · </b>
          )}
          {new Date(e.at * 1000).toLocaleString()}
        </small>
        <strong>
          {e.task && activeTasks.has(e.task) ? (
            <Link to={"/tasks/" + e.task} state={{ background }}>
              {e.action.startsWith("status ")
                ? "Moved to " + e.action.slice(7)
                : (activityLabels.get(e.action) ?? e.action)}{" "}
              · K-{e.task}
              {activeTasks.get(e.task) && " · " + activeTasks.get(e.task)}
            </Link>
          ) : (
            (activityLabels.get(e.action) ?? e.action)
          )}
        </strong>
        <span>
          {e.actor &&
            user(
              e.actor,
              e.action.startsWith("approve ") ? "Administrator" : undefined,
            )}{" "}
          {e.recipient && " → " + user(e.recipient)} {e.state}
        </span>
      </div>
    ));
  }
  let t =
      modal && !modal.archived && !closedProjects.has(modal.project)
        ? modal
        : null,
    p = t && s.projects.find((x) => x.id === t.project),
    edit =
      t &&
      (!t.id ||
        t.creator === me.id ||
        (p?.manager === me.id && !p?.details.independent)),
    ref = t && { project: t.project, id: t.id, version: t.version };
  const family = t?.id
    ? t.related
      ? t.related.filter((a) => a.parent === t.id || a.id === t.parent)
      : t.parent
        ? s.tasks.filter((a) => a.id === t.parent)
        : (children.get(t.id) ?? [])
    : [];
  const openChildren = family.filter((child) => child.status !== "Done").length;
  const sortByDue = params.get("sort") === "due";
  const displayRows =
    sortByDue && (page === "List" || page === "My tasks")
      ? [...windowTasks].sort((a, b) => a.due - b.due)
      : windowTasks;
  const templates = !draft
    ? []
    : choicesOnly
      ? (choices.data?.templates ?? [])
      : s.tasks.filter(
          (x) =>
            x.project === draft.project && x.details.template && !x.archived,
        );
  let calendar = () => {
    let start = new Date(month.getFullYear(), month.getMonth(), 1);
    const byDate = new Map<string, any[]>();
    for (const task of tasks) {
      const key = dayKey(task.due);
      if (!byDate.has(key)) byDate.set(key, []);
      byDate.get(key).push(task);
    }
    return (
      <>
        <section>
          <button
            aria-label="Previous month"
            onClick={() =>
              L(new Date(start.getFullYear(), start.getMonth() - 1, 1))
            }
          >
            ‹
          </button>
          <h2>
            {start.toLocaleString("en", { month: "long", year: "numeric" })}
          </h2>
          <button
            aria-label="Next month"
            onClick={() =>
              L(new Date(start.getFullYear(), start.getMonth() + 1, 1))
            }
          >
            ›
          </button>
        </section>
        {monthKey && monthKey !== local(Date.now() / 1000).slice(0, 7) && (
          <button className="thisMonth" onClick={() => filter({ month: "" })}>
            Back to this month
          </button>
        )}
        <div className="calendar">
          {"Sun Mon Tue Wed Thu Fri Sat".split(" ").map((d) => (
            <b key={d}>{d}</b>
          ))}
          {Array.from({ length: 42 }, (_, i) => {
            let day = new Date(+start);
            day.setDate(i + 1 - start.getDay());
            return (
              <div
                key={i}
                data-today={day.toDateString() === today || undefined}
                data-muted={day.getMonth() !== start.getMonth() || undefined}
              >
                {day.getDate()}
                <CalendarTasks
                  items={byDate.get(day.toDateString())}
                  open={T}
                  paging={
                    dates &&
                    datePaging(
                      dates.days[i],
                      dates.bounds[i],
                      dates.bounds[i + 1],
                      true,
                    )
                  }
                />
              </div>
            );
          })}
        </div>
      </>
    );
  };

  return (
    <div className="app">
      {quick && (
        <QuickOpen
          pages={pages}
          projects={s.projects}
          api={api}
          userId={me.id}
          revision={s.revision}
          tasks={
            s.scope === "index" ||
            s.scope === "schedule" ||
            (s.board && !partial && s.projects.length === 1)
              ? s.tasks
              : null
          }
          closedProjects={closedProjects}
          nav={nav}
          openTask={openTask}
          close={() => setQuick(false)}
        />
      )}
      {loadingFocus && (
        <p className="toast" role="status">
          Opening task…
        </p>
      )}
      <aside inert={!!modal || projectForm} className={menu ? "show" : ""}>
        <Brand />
        <button
          className="find"
          onClick={() => {
            H(false);
            setQuick(true);
          }}
        >
          <Search />
          Quick open
          <kbd>{/Mac/.test(navigator.platform) ? "⌘ K" : "Ctrl K"}</kbd>
        </button>
        <div className="navTitle">Workspace</div>
        {pages.map(([x, I]) => (
          <Link
            to={pathFor(x, id)}
            key={x}
            aria-current={
              page === x || (startScreen && x === "Dashboard")
                ? "page"
                : undefined
            }
            className={
              page === x || (startScreen && x === "Dashboard")
                ? "routeLink sel"
                : "routeLink"
            }
            onClick={() => H(false)}
          >
            <I />
            {x === "All dates" ? "Calendar" : x}
            {x === "Inbox" && unread > 0 && (
              <small className="unread">{unread}</small>
            )}
          </Link>
        ))}
        <hr />
        <section>
          <Link to="/projects" onClick={() => H(false)}>
            <b>Projects</b>
          </Link>
          {me.role === "manager" && (
            <button
              aria-label="New project"
              onClick={() => {
                H(false);
                setProjectForm(true);
              }}
            >
              <Plus />
            </button>
          )}
        </section>
        <ProjectMenu
          projects={s.projects}
          selected={!personal && page !== "AI assistant" ? id : 0}
          hide={H}
        />
        {saved.length > 0 && (
          <details className="saved">
            <summary>Favourites</summary>
            {saved.map((x) => (
              <Link
                className="routeLink"
                key={x}
                to={x}
                onClick={() => H(false)}
              >
                {savedName(x)}
              </Link>
            ))}
          </details>
        )}
        <footer>
          {avatar(me.id)}
          <div>
            {me.name}
            <small>{me.role}</small>
          </div>
        </footer>{" "}
      </aside>
      <main inert={!!modal || projectForm} onClick={followTask}>
        <header>
          <button
            aria-label="Navigation"
            aria-expanded={menu}
            className="mobile"
            onClick={() => H(!menu)}
          >
            <Menu />
          </button>
          <span>{personal || !project ? "Workspace" : "Projects"}</span>
          <ChevronRight className="crumb" />
          <b>
            {personal
              ? page === "All dates"
                ? "Calendar"
                : page
              : project?.name || (startScreen ? "Dashboard" : "Overview")}
          </b>
          <button
            className="mobile"
            aria-label="Quick open"
            onClick={() => {
              H(false);
              setQuick(true);
            }}
          >
            <Search />
          </button>
          {page !== "Settings" && page !== "AI assistant" && (
            <button
              aria-label="Save current view"
              aria-pressed={saved.includes(here)}
              onClick={favorite}
            >
              <Bookmark fill={saved.includes(here) ? "currentColor" : "none"} />
            </button>
          )}
          <ThemeButton />
          {avatar(me.id)}
          <button aria-label="Sign out" onClick={logout}>
            <LogOut />
          </button>
        </header>
        <article data-view={page} key={page + ":" + pid + ":" + (panel || "")}>
          <React.Suspense fallback={<p role="status">Opening view…</p>}>
            {page === "Dashboard" && !metric && (
              <WorkTabs admin={admin} params={params} />
            )}
            {reportView ? (
              <WorkReport
                key={params.toString()}
                {...{ s, api, user, params }}
              />
            ) : dashboard && metric ? (
              <DashboardDetail
                {...{
                  metric,
                  params,
                  s,
                  tasks,
                  asOf,
                  list,
                  events,
                  filter,
                  loadingList,
                  syncError,
                  user,
                }}
              />
            ) : startScreen || dashboard ? (
              <>
                {admin ? (
                  <AdminDashboard {...{ s, user, events }} />
                ) : (
                  <div className={"glance horizon " + me.role}>
                    <div className="homeTitle">
                      <div>
                        {me.role === "manager" && (
                          <div className="viewKicker dashboardKicker">
                            <Plane />
                            Workspace briefing
                          </div>
                        )}
                        <h1>
                          {startScreen
                            ? "Welcome to Karya"
                            : me.role === "manager"
                              ? "Team overview"
                              : "My day"}
                        </h1>
                        <p>
                          {me.name} · {todayLabel}
                        </p>
                      </div>
                      {startScreen ? (
                        me.role === "manager" ? (
                          <button
                            className="primary"
                            onClick={() => setProjectForm(true)}
                          >
                            <Plus /> Create project
                          </button>
                        ) : (
                          <button
                            className="primary"
                            onClick={() => refresh().catch((e) => E(e.message))}
                          >
                            Check membership
                          </button>
                        )
                      ) : (
                        <div className="briefActions">
                          <button
                            className="primary"
                            onClick={() => nav("My tasks")}
                          >
                            <CircleCheck /> My tasks{" "}
                            {me.role === "manager" &&
                              !syncError &&
                              !loadingList &&
                              !activeFilters && (
                                <b>
                                  {weekSummary
                                    ? (weekSummary.mine ??
                                      weekSummary.assigned[me.id] ??
                                      0)
                                    : s.tasks.filter(
                                        (a) =>
                                          !a.archived &&
                                          !closedProjects.has(a.project) &&
                                          a.owner === me.id &&
                                          a.status !== "Done",
                                      ).length}
                                </b>
                              )}
                          </button>
                          {!syncError && dashboardOverdue > 0 && (
                            <button
                              onClick={() =>
                                document.getElementById("overdue")?.focus()
                              }
                            >
                              <Clock3 />
                              {dashboardOverdue} overdue
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                    <HomeStats
                      dashboardOverdue={dashboardOverdue}
                      params={params}
                      s={s}
                      tasks={tasks}
                      overview={overview}
                      asOf={asOf}
                      busy={!!syncError || loadingList}
                    />
                  </div>
                )}
                {startScreen ? (
                  admin ? null : (
                    <div className="startGrid">
                      <div className="onboarding">
                        <h2>
                          {me.role === "manager"
                            ? "Your first project"
                            : "Waiting for a project"}
                        </h2>
                        <p>
                          {me.role === "manager"
                            ? "Create a project, request members and assign your first task."
                            : "Your projects appear here once an administrator approves your membership."}
                        </p>
                      </div>
                      <MonthPreview />
                    </div>
                  )
                ) : me.role === "member" ? (
                  !loadingList && (
                    <PersonalDashboard
                      {...{
                        s,
                        tasks,
                        overview,
                        params,
                        asOf,
                        busy,
                        act,
                        moved,
                      }}
                    />
                  )
                ) : (
                  <>
                    {!loadingList && me.role === "manager" && (
                      <TeamDashboard
                        {...{ s, tasks, overview, params, asOf, busy, act }}
                        members={s.users.filter((x) => activeUsers.has(x.id))}
                      />
                    )}
                    <section className="weekTitle">
                      <h2>Next seven days</h2>
                      <button onClick={() => nav("All dates")}>
                        <CalendarDays /> Calendar <ChevronRight />
                      </button>
                    </section>
                    <DeadlineWeek
                      week={weekSummary?.week}
                      tasks={
                        due
                          ? s.tasks.filter(
                              (t) =>
                                !t.archived &&
                                !closedProjects.has(t.project) &&
                                matchesFields(t),
                            )
                          : baseTasks
                      }
                      selected={day}
                      select={(value) => {
                        filter({ due: "", day: value });
                      }}
                    />
                    {day && (
                      <Link
                        className="deadlineDetail"
                        to={dashboardLink(params, "open")}
                      >
                        View all tasks due {day} →
                      </Link>
                    )}
                  </>
                )}
              </>
            ) : (
              <section
                className={
                  isDawnBoard
                    ? "projectHeading dawnHeading"
                    : projectView
                      ? "projectHeading"
                      : "characterHeading"
                }
              >
                {isDawnBoard ? (
                  <BoardDawn
                    complete={complete}
                    total={taskCount}
                    show={showDawnProgress && taskCount > 0}
                  />
                ) : (
                  projectView && (
                    <div className="postmark" aria-hidden="true">
                      <i className="dawnRidge" />
                    </div>
                  )
                )}
                <div className="characterTitle">
                  {isDawnBoard ? (
                    <div className="viewKicker">
                      <Plane />
                      The project horizon
                    </div>
                  ) : (
                    <ViewKicker view={page} />
                  )}
                  <h1>
                    {personal || page === "AI assistant"
                      ? page === "All dates"
                        ? "Calendar"
                        : page
                      : project?.name}
                  </h1>
                  {isDawnBoard ? (
                    <p className="viewNote">
                      {syncError
                        ? "Refresh to check project progress."
                        : !showDawnProgress
                          ? "The sunrise follows the full board."
                          : taskCount === 0
                            ? "Add the first task to set this project in motion."
                            : complete === taskCount
                              ? "Every task is done. You brought the sun up."
                              : complete === 0
                                ? "Each finished task brings the sun a little higher."
                                : "The sun rises as your team closes tasks."}
                    </p>
                  ) : (
                    <ViewNote view={page} />
                  )}
                  {projectView && (
                    <div className="projectStats">
                      <span className="faces">
                        {members.slice(0, 4).map((u) => (
                          <React.Fragment key={u.id}>
                            {avatar(u.id)}
                          </React.Fragment>
                        ))}
                      </span>
                      {countLabel(members.length, "member")}
                      {((!isDawnBoard &&
                        !syncError &&
                        !loadingList &&
                        !activeFilters &&
                        taskCount > 0 &&
                        page !== "Archive") ||
                        (showDawnProgress && taskCount > 0)) && (
                        <>
                          <span className="miniTrack">
                            <progress
                              value={complete}
                              max={taskCount || 1}
                              aria-label="Tasks complete"
                            />
                          </span>
                          <span>
                            {complete} of {taskCount} done
                          </span>
                        </>
                      )}
                    </div>
                  )}
                </div>
                {project && !personal && !project.details.archived && (
                  <button className="primary" onClick={() => create()}>
                    <Plus />
                    New task
                  </button>
                )}
              </section>
            )}
            {page === "Projects" && (
              <>
                {me.role === "manager" && (
                  <button
                    className="primary"
                    onClick={() => setProjectForm(true)}
                  >
                    <Plus />
                    New project
                  </button>
                )}
                {!s.projects.length && (
                  <PaperEmpty detail="Projects bring related tasks and teammates together.">
                    You don’t have any projects yet.
                  </PaperEmpty>
                )}
                {s.projects.map((p) => (
                  <Link
                    key={p.id}
                    className="row projectLink"
                    to={pathFor("Board", p.id)}
                  >
                    <Folder />
                    <strong>
                      {p.name}
                      {p.details.archived ? " · Archived" : ""}
                    </strong>
                    <span>
                      {p.manager === me.id ? "You manage" : user(p.manager)}
                    </span>
                    <ChevronRight />
                  </Link>
                ))}
              </>
            )}
            {!project && page === "AI assistant" && (
              <p>Join a project to use its AI assistant.</p>
            )}
            {project && !personal && page !== "AI assistant" && (
              <nav>
                {tabs.map(([x, I]) => (
                  <Link
                    key={x}
                    className={page === x ? "routeLink active" : "routeLink"}
                    aria-current={page === x ? "page" : undefined}
                    to={pathFor(x, id) + (loc.search || "")}
                  >
                    <I />
                    {x}
                  </Link>
                ))}
              </nav>
            )}
            {projectView && project.details.archived && (
              <p>
                This project is archived. Its manager can restore it from Team.
              </p>
            )}
            {!metric &&
              !reportView &&
              !startScreen &&
              (project || personal) &&
              ![
                "Projects",
                "Inbox",
                "AI assistant",
                "Settings",
                "Team",
              ].includes(page) && (
                <section className="filters">
                  <label>
                    <Search />
                    <input
                      id="search"
                      aria-label="Filter tasks"
                      aria-keyshortcuts="/"
                      title="Press / to filter by task title, ID, labels or custom fields"
                      placeholder="Filter by title or ID…  /"
                      value={q}
                      onChange={(e) => searchTasks(e.target.value)}
                    />
                  </label>
                  {(!dashboard || me.role !== "member") && (
                    <select
                      aria-label="Assignee"
                      value={owner}
                      onChange={(e) => filter({ owner: e.target.value })}
                    >
                      <option value="">Assignee</option>
                      {people(personal ? s.users : members)}
                    </select>
                  )}
                  <select
                    aria-label="Priority"
                    value={pr}
                    onChange={(e) => filter({ priority: e.target.value })}
                  >
                    <option value="">Priority</option>
                    {opts(priorities)}
                  </select>
                  <select
                    aria-label="Due date"
                    value={due}
                    onChange={(e) => {
                      filter({ day: "", due: e.target.value });
                    }}
                  >
                    <option value="">Due date</option>
                    {opts(["Overdue", "Today"])}
                  </select>
                  {projectView && membership.get(me.id)?.active && (
                    <button
                      className="mineOnly"
                      aria-pressed={owner === String(me.id)}
                      onClick={() =>
                        filter({
                          owner: owner === String(me.id) ? "" : String(me.id),
                        })
                      }
                    >
                      Mine
                    </button>
                  )}
                  {activeFilters && (
                    <button
                      className="resetFilters"
                      onClick={() => {
                        filter({
                          day: "",
                          q: "",
                          owner: "",
                          priority: "",
                          due: "",
                        });
                      }}
                    >
                      <X />
                      Clear filters
                    </button>
                  )}
                </section>
              )}
            {page === "Team" && manager && (
              <ProjectEdit {...{ project, act, local }} />
            )}
            {page === "Timeline" &&
              (loadingList ? (
                <p role="status">
                  {syncError ? "Refresh workspace to retry." : "Loading dates…"}
                </p>
              ) : (
                <Timeline
                  {...{ tasks, project, date, T }}
                  paging={projectPaging("timeline", timeline)}
                />
              ))}
            {page === "Archive" && loadingList && (
              <p role="status">
                {syncError
                  ? "Refresh workspace to retry."
                  : "Loading archived tasks…"}
              </p>
            )}
            {page === "Archive" && !loadingList && (
              <>
                <h2>Archive and trash</h2>
                {!tasks.length && (
                  <PaperEmpty>
                    {syncError
                      ? "Refresh to check the archive."
                      : activeFilters
                        ? "No archived tasks match these filters."
                        : "No archived tasks."}
                  </PaperEmpty>
                )}
                <LaneCards
                  paging={projectPaging("archive", archive)}
                  items={tasks}
                  rows
                  more={null}
                  card={(x) => (
                    <div className="row" key={x.id}>
                      <strong>{x.title}</strong>
                      <span className="archiveState">
                        {x.archived === "trash" ? "Trash" : "Archived"}
                      </span>
                      {(managesTasks || x.creator === me.id) && (
                        <button onClick={() => act("restore", pick(x))}>
                          Restore
                        </button>
                      )}
                    </div>
                  )}
                />
              </>
            )}
            {page === "List" && !loadingList && tasks.length > 0 && (
              <Batch tasks={displayRows} {...{ members, act, busy }} />
            )}
            {page === "Board" && project && (
              <div
                className="board"
                style={
                  custom.length
                    ? {
                        gridTemplateColumns:
                          "repeat(" + workflow.length + ",minmax(232px,1fr))",
                        overflowX: "auto",
                      }
                    : {}
                }
              >
                {workflow.map((x, i) => {
                  const ts = boardRows
                    ? (boardRows.get(x) ?? [])
                    : tasks.filter((t) => t.status === x);
                  return (
                    <div
                      key={x}
                      className="lane"
                      data-stage={i}
                      data-status={x}
                      data-target={targetLane === x || undefined}
                      onDragOver={(e) => {
                        const task = dragging.current;
                        if (!task) return;
                        e.preventDefault();
                        e.dataTransfer.dropEffect = "move";
                        if (targetLane !== x) setTargetLane(x);
                      }}
                      onDragLeave={(e) => {
                        if (!e.currentTarget.contains(e.relatedTarget as Node))
                          setTargetLane("");
                      }}
                      onDrop={(e) => {
                        e.preventDefault();
                        const task = dragging.current;
                        finishDrag();
                        if (task && task.status === x) {
                          const card = (e.target as Element).closest(".card");
                          const anchor =
                            card &&
                            ts.find(
                              (t) =>
                                t.id ===
                                Number(card.getAttribute("data-task-id")),
                            );
                          if (anchor && anchor.id !== task.id)
                            act("order", {
                              ...pick(task),
                              user: anchor.id,
                              action:
                                e.clientY >
                                card.getBoundingClientRect().top +
                                  card.getBoundingClientRect().height / 2
                                  ? "after"
                                  : "before",
                            });
                        }
                        if (task && task.status !== x)
                          act("status", { ...pick(task), status: x });
                      }}
                    >
                      <h3>
                        <em
                          className={
                            "dot d" + (x === "Done" ? 2 : i > 1 ? 3 : i)
                          }
                        />
                        {x}
                        <small>{laneCounts?.[x]?.total ?? ts.length}</small>
                        {i === 0 && ts.length > 0 && (
                          <button
                            className="addCard"
                            aria-label="Add to To do"
                            onClick={() => create()}
                          >
                            <Plus />
                          </button>
                        )}
                      </h3>
                      <LaneCards
                        items={ts}
                        card={card}
                        // A direct drawer covers the board. Keep its viewport
                        // mounted and restore the scroll buffer when it closes.
                        overscan={task && s.scope?.startsWith("task:") ? 0 : 3}
                        more={laneCounts?.[x]?.next ? () => more(x) : null}
                      />
                      {!ts.length && (
                        <div className="laneEmpty">
                          {syncError ? (
                            "Refresh to check tasks"
                          ) : loadingList ? (
                            "Loading tasks…"
                          ) : activeFilters ? (
                            "No matching tasks"
                          ) : i === 0 ? (
                            <button onClick={() => create()}>
                              <Plus />
                              New task
                            </button>
                          ) : i === 1 ? (
                            <span className="laneHint">
                              <Plane />
                              {showDawnProgress &&
                              taskCount > complete &&
                              x === "In progress"
                                ? "Move a task here when you start."
                                : "No work in progress"}
                            </span>
                          ) : x === "Done" ? (
                            "No completed tasks"
                          ) : (
                            "No tasks in " + x
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
            {["List", "My tasks"].includes(page) &&
              (loadingList ? (
                <p role="status">
                  {syncError
                    ? "Could not load tasks. Refresh workspace to retry."
                    : "Loading tasks…"}
                </p>
              ) : (
                <>
                  <div className="ledgerTools">
                    <small role="status">
                      {listTotal
                        ? (listPage - 1) * 50 +
                          1 +
                          "–" +
                          Math.min(listPage * 50, listTotal) +
                          " of " +
                          listTotal
                        : "0 tasks"}
                    </small>
                    <button
                      aria-pressed={sortByDue}
                      onClick={() =>
                        filter({
                          sort: sortByDue ? "" : "due",
                          page: String(listPage),
                        })
                      }
                    >
                      <CalendarDays />{" "}
                      {listTotal > 50 ? "Due first on page" : "Due first"}
                    </button>
                  </div>
                  {list(displayRows)}
                  {listTotal > 50 && (
                    <section className="inlineActions">
                      <button
                        disabled={busy || listPage <= 1}
                        onClick={() => filter({ page: String(listPage - 1) })}
                      >
                        Previous
                      </button>
                      <small>
                        {listPage} of {Math.ceil(listTotal / 50)}
                      </small>
                      <button
                        disabled={busy || listPage * 50 >= listTotal}
                        onClick={() => filter({ page: String(listPage + 1) })}
                      >
                        Next
                      </button>
                    </section>
                  )}
                </>
              ))}
            {!metric &&
              !reportView &&
              loadingList &&
              !startScreen &&
              ["Calendar", "All dates", "Analytics", "Dashboard"].includes(
                page,
              ) && (
                <p role="status">
                  {syncError ? "Refresh workspace to retry." : "Loading dates…"}
                </p>
              )}
            {!loadingList &&
              ["Calendar", "All dates"].includes(page) &&
              calendar()}
            {!metric &&
              !reportView &&
              !loadingList &&
              !startScreen &&
              (page === "Analytics" || (dashboard && me.role !== "member")) && (
                <>
                  <StatusSummary
                    tasks={tasks}
                    overview={overview}
                    params={dashboard ? params : null}
                  />
                  {(!dashboard || admin) && (
                    <Insights
                      params={dashboard ? params : null}
                      overview={overview}
                      {...{
                        s,
                        tasks,
                        members: dashboard
                          ? s.users.filter((x) => activeUsers.has(x.id))
                          : members,
                        project: dashboard ? null : project,
                      }}
                    />
                  )}
                  {day && <h2>{day}</h2>}
                  <h2
                    className="deadlineHeading late"
                    id="overdue"
                    tabIndex={-1}
                  >
                    <Clock3 /> Overdue
                  </h2>
                  {list(
                    tasks
                      .filter((t) => t.status !== "Done" && t.due < asOf)
                      .sort((a, b) => a.due - b.due || order(a, b)),
                    "No overdue tasks.",
                    overview &&
                      datePaging(
                        overview.overdue,
                        firstDue,
                        Math.min(asOf, endDue),
                        false,
                      ),
                  )}
                  <h2 className="deadlineHeading">
                    <CalendarDays /> Upcoming
                  </h2>
                  {list(
                    tasks
                      .filter((t) => t.status !== "Done" && t.due >= asOf)
                      .sort((a, b) => a.due - b.due || order(a, b)),
                    "No upcoming deadlines.",
                    overview &&
                      datePaging(
                        overview.total - overview.done - overview.overdue,
                        Math.max(asOf, firstDue),
                        endDue,
                        false,
                      ),
                  )}
                </>
              )}
            {page === "Inbox" && (
              <>
                <h2>For you{unread > 0 && " · " + unread + " unread"}</h2>
                {unread > 0 && (
                  <button onClick={() => act("read", { id: s.revision })}>
                    Mark all read
                  </button>
                )}
                {!notifications.length && (
                  <PaperEmpty
                    inbox
                    detail="Assignments, mentions and reminders will appear here."
                  >
                    No notifications yet.
                  </PaperEmpty>
                )}
                {events(notifications)}
                <h2>Recent activity</h2>
                {events(s.events.slice(0, 25))}
              </>
            )}
            {page === "Team" && (
              <LaneCards
                rows
                more={null}
                items={(manager ? s.users : members).filter(
                  (u) => !["pending", "suspended"].includes(u.role),
                )}
                card={(u) => {
                  const m = membership.get(u.id);
                  return (
                    <div key={u.id} className="row">
                      {avatar(u.id)}
                      <strong>{u.name}</strong>
                      {u.id === me.id && <small>You</small>}
                      {project.manager === u.id
                        ? "Manager"
                        : m?.active
                          ? "Member"
                          : "Outside project"}
                      {manager && u.id !== me.id && u.role !== "admin" && (
                        <button
                          disabled={!!m?.pending}
                          onClick={() =>
                            act("request", { project: id, user: u.id })
                          }
                        >
                          {m?.pending
                            ? "Pending approval"
                            : m?.active
                              ? "Request removal"
                              : "Request access"}
                        </button>
                      )}
                    </div>
                  );
                }}
              />
            )}
            {page === "AI assistant" && project && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  act("ai", {
                    project: id,
                    mode,
                    id: contextTask,
                    body: values(e).body,
                  });
                }}
              >
                <h2>{project.name}</h2>
                <p>
                  AI uses up to 250 active project tasks. Review suggestions
                  before applying changes.
                </p>

                <select
                  disabled={busy}
                  aria-label="AI action"
                  value={mode}
                  onChange={(e) => {
                    M(e.target.value);
                    chooseTask(0);
                    A("");
                  }}
                >
                  {opts([
                    "Plan",
                    "Assign",
                    "Summary",
                    "Daily briefing",
                    "Balance workload",
                    "Search",
                    "Risks",
                    "Ask",
                    "Draft",
                    ...(admin ? ["Test"] : []),
                  ])}
                </select>
                <TaskContext
                  tasks={
                    activeFilters || project.details.archived
                      ? tasks
                      : (s.context ?? s.tasks)
                  }
                  project={id}
                  plan={mode === "Plan"}
                  value={contextTask}
                  disabled={busy}
                  choose={(value) => {
                    chooseTask(value);
                    A("");
                  }}
                />
                <textarea
                  aria-label="Prompt"
                  name="body"
                  placeholder="Describe the work or ask about this project"
                />
                <button className="primary" disabled={busy}>
                  Generate
                </button>
                {answer && (
                  <div className="assistantAnswer">
                    <React.Suspense fallback={<p>Formatting answer…</p>}>
                      <AssistantAnswer answer={answer} />
                    </React.Suspense>
                  </div>
                )}
                {answer && mode === "Plan" && !canApplyPlan && (
                  <small>
                    Only the task creator or project manager can add these
                    subtasks.
                  </small>
                )}
                {answer &&
                  mode === "Draft" &&
                  selectedContext &&
                  !canEditContext && (
                    <small>
                      Only the task creator or project manager can send this
                      reminder.
                    </small>
                  )}
                {mode === "Assign" &&
                  members.map((v) => (
                    <small key={v.id}>
                      Member {v.id} · {v.name} · {assigned.get(v.id) ?? 0} open
                    </small>
                  ))}
                {mode === "Draft" &&
                  answer &&
                  canEditContext &&
                  selectedContext.status !== "Done" && (
                    <button type="button" onClick={() => T(selectedContext)}>
                      Review reminder
                    </button>
                  )}
                {mode === "Plan" &&
                  canApplyPlan &&
                  answer
                    .split("\n")
                    .filter(Boolean)
                    .map((x, i) => (
                      <button
                        type="button"
                        key={i}
                        onClick={() =>
                          create(contextTask || null, x.slice(0, 180))
                        }
                      >
                        Review · {x}
                      </button>
                    ))}
                {citedIds.size > 0 &&
                  contexts
                    .filter((t) => citedIds.has(t.id))
                    .map((t) => (
                      <button type="button" key={t.id} onClick={() => T(t)}>
                        #{t.id} {t.title}
                      </button>
                    ))}
              </form>
            )}
            {page === "AI assistant" &&
              mode === "Plan" &&
              answer &&
              canApplyPlan && (
                <Plan
                  key={answer}
                  {...{ answer, act, busy, members, contextTask }}
                />
              )}
            {page === "Settings" && (
              <React.Suspense fallback={<p role="status">Loading settings…</p>}>
                <WorkspaceSettings
                  {...{
                    s,
                    admin,
                    me,
                    panel,
                    act,
                    user,
                    avatar,
                    events,
                    busy,
                    api,
                    config,
                  }}
                />
              </React.Suspense>
            )}
          </React.Suspense>
        </article>
      </main>
      {projectForm && (
        <div className="shade projectShade">
          <div role="dialog" aria-modal="true" aria-label="Create project">
            <section>
              <h2>Create project</h2>
              <button aria-label="Close" onClick={() => setProjectForm(false)}>
                <X />
              </button>
            </section>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                act("project", values(e));
              }}
            >
              <label>
                Project name
                <input name="title" autoFocus required maxLength={180} />
              </label>
              <label>
                Workflow
                <select name="independent" defaultValue="false">
                  <option value="false">
                    Team review · recurring reminders
                  </option>
                  <option value="true">
                    Independent tasks · one overdue email
                  </option>
                </select>
              </label>
              <button disabled={busy} className="primary">
                Create project
              </button>
            </form>
          </div>
        </div>
      )}
      {t && (
        <div
          className="shade"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) T(null);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Task details"
            className="taskPanel"
            key={t.id || "new"}
          >
            <section className="panelHead">
              <Folder />
              <span>{p?.name}</span>
              <ChevronRight />
              <b>
                {t.id ? "K-" + t.id : t.parent ? "New subtask" : "New task"}
              </b>
              {edit && t.id && (
                <button
                  disabled={busy}
                  onClick={() => {
                    if (!editing) requestTitles(t.project, false);
                    setEditor(
                      editing ? null : { task: t, revision: s.revision },
                    );
                  }}
                >
                  {editing ? (
                    "Cancel"
                  ) : (
                    <>
                      <Pencil /> Edit
                    </>
                  )}
                </button>
              )}
              <button
                ref={t.id ? focusClose : undefined}
                aria-label="Close task"
                onClick={() => T(null)}
              >
                <X />
              </button>
            </section>
            {t.id && !editing ? (
              <div className="taskRead">
                <h2>{t.title}</h2>
                {t.body && (
                  <p>
                    {t.body
                      .split(/(\*\*[^*]+\*\*|\x60[^\x60]+\x60)/g)
                      .map((x, i) =>
                        x.startsWith("**") ? (
                          <strong key={i}>{x.slice(2, -2)}</strong>
                        ) : x.startsWith("\x60") ? (
                          <code key={i}>{x.slice(1, -1)}</code>
                        ) : (
                          x
                        ),
                      )}
                  </p>
                )}
                <Metadata {...{ t, s }} />
                {!t.parent &&
                  family.length > 0 &&
                  !syncError &&
                  !busy &&
                  (p.details.independent || t.status !== "Done") && (
                    <div className="reviewSlip">
                      <Plane />
                      <div>
                        <strong>
                          {family.length - openChildren} of {family.length}{" "}
                          {family.length === 1 ? "subtask" : "subtasks"} done
                        </strong>
                        <small>
                          {p.details.independent
                            ? "Each item closes independently."
                            : openChildren
                              ? "Finish or detach open subtasks before closing."
                              : t.owner === me.id
                                ? "Ready for your review. Set status to Done to close."
                                : user(t.owner) +
                                  " reviews and closes this task."}
                        </small>
                      </div>
                    </div>
                  )}
                <div className="properties">
                  <label>
                    <span>
                      <CircleCheck />
                      Status
                    </span>
                    {edit || me.id === t.owner ? (
                      <select
                        disabled={busy}
                        value={t.status}
                        onChange={(e) =>
                          act("status", { ...ref, status: e.target.value })
                        }
                      >
                        {opts(workflowStages(p.details.stages || []))}
                      </select>
                    ) : (
                      <b>{t.status}</b>
                    )}
                  </label>
                  <div>
                    <span>
                      <Users />
                      Assignee
                    </span>
                    <b>
                      {avatar(t.owner)} {user(t.owner)}
                    </b>
                  </div>
                  <div>
                    <span>
                      <Clock3 />
                      Deadline
                    </span>
                    <b
                      className={
                        t.status !== "Done" && t.due < now() ? "late" : ""
                      }
                    >
                      {date(t.due)} · {deadlineTime(t.due * 1000)}
                    </b>
                  </div>
                  <div>
                    <span>
                      <Flag />
                      Priority
                    </span>
                    {tag(t)}
                  </div>
                </div>
              </div>
            ) : choicesOnly && choices.isError ? (
              <button onClick={() => choices.refetch()}>
                Retry loading task options
              </button>
            ) : s.scope !== scope || (choicesOnly && !choices.data) ? (
              <p role="status">Loading task options…</p>
            ) : (
              <form
                className="taskEdit"
                onKeyDown={(event) => {
                  if (
                    (event.metaKey || event.ctrlKey) &&
                    event.key === "Enter" &&
                    !event.nativeEvent.isComposing &&
                    !busy &&
                    edit
                  ) {
                    event.preventDefault();
                    event.currentTarget.requestSubmit();
                  }
                }}
                key={t.id || "new"}
                onSubmit={(e) => {
                  e.preventDefault();
                  let v = values(e);
                  act(t.id ? "edit" : "create", {
                    ...ref,
                    parent: t.parent,
                    ...v,
                    version: t.id ? editor.task.version : 0,
                    start: v.start ? Date.parse(String(v.start)) / 1000 : 0,
                    template: !!v.template,
                    due: Date.parse(String(v.due)) / 1000,
                  });
                }}
              >
                <fieldset disabled={!edit}>
                  {!t.id && templates.length > 0 && (
                    <select
                      aria-label="Use template"
                      defaultValue=""
                      onChange={(e) => {
                        const x = templates.find(
                          (y) => y.id === Number(e.target.value),
                        );
                        if (x) {
                          const f = e.target.form.elements;
                          for (const k of ["title", "body", "priority"])
                            (f.namedItem(k) as HTMLInputElement).value = x[k];
                          for (const k of ["labels", "custom"])
                            (f.namedItem(k) as HTMLInputElement).value =
                              x.details[k] || "";
                        }
                      }}
                    >
                      <option value="">Use template…</option>
                      {templates.map((x) => (
                        <option key={x.id} value={x.id}>
                          {x.title}
                        </option>
                      ))}
                    </select>
                  )}
                  <input
                    required
                    name="title"
                    aria-label="Task title"
                    autoFocus
                    placeholder="Task title"
                    defaultValue={t.title}
                  />
                  <textarea
                    name="body"
                    aria-label="Description"
                    placeholder="Description · **bold** or inline code with backticks"
                    defaultValue={t.body}
                  />
                  <label>
                    Assignee
                    <select name="owner" defaultValue={t.owner}>
                      {s.members
                        .filter((m) => m.active && m.project === t.project)
                        .map((m) => (
                          <option key={m.user} value={m.user}>
                            {user(m.user)}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Deadline
                    <input
                      required
                      type="datetime-local"
                      name="due"
                      defaultValue={local(t.due)}
                    />
                  </label>
                  <label>
                    Priority
                    <select name="priority" defaultValue={t.priority}>
                      {opts(priorities)}
                    </select>
                  </label>
                  <Properties
                    {...{ t, s, local }}
                    choices={choicesOnly ? choices.data.items : undefined}
                  />
                  {edit && (
                    <div className="saveStrip">
                      <button
                        className="primary"
                        disabled={busy}
                        aria-keyshortcuts="Control+Enter Meta+Enter"
                      >
                        <Plane /> {busy ? "Saving…" : "Save task"}
                      </button>
                      <kbd>
                        {/Mac/.test(navigator.platform) ? "⌘" : "Ctrl"} + Enter
                      </kbd>
                    </div>
                  )}
                </fieldset>
              </form>
            )}
            {t.id && !editing && (
              <>
                <h3>
                  <GitBranch />
                  {t.parent ? "Parent task · K-" + t.parent : "Subtasks"}
                  {!t.parent && <small>{family.length}</small>}
                </h3>
                {family.map((a) => (
                  <button
                    className="related"
                    key={a.id}
                    onClick={() => openTask(a)}
                  >
                    <em className={"dot d" + stages.indexOf(a.status)} />
                    <span>{a.title}</span>
                    <small>{a.status}</small>
                    <ChevronRight />
                  </button>
                ))}
                {edit &&
                  !t.parent &&
                  (p.details.independent || t.status !== "Done") && (
                    <button
                      onClick={() =>
                        T({
                          parent: t.id,
                          owner: me.id,
                          project: t.project,
                          due: t.due,
                          priority: t.priority,
                        })
                      }
                    >
                      <Plus /> Add subtask
                    </button>
                  )}
                {t.parent &&
                  ((p.manager === me.id && !p.details.independent) ||
                    family.find((a) => a.id === t.parent)?.creator ===
                      me.id) && (
                    <button onClick={() => act("detach", ref)}>
                      Convert to standalone task
                    </button>
                  )}
                <details
                  className="reminder"
                  open={
                    !!t.wake ||
                    (mode === "Draft" && contextTask === t.id && !!answer)
                  }
                >
                  <summary>
                    <Bell />
                    Reminders
                  </summary>
                  {!t.wake && (
                    <small>
                      {t.status === "Done"
                        ? "Completed tasks have no reminders."
                        : "No reminder scheduled."}
                    </small>
                  )}
                  {!!t.wake && (
                    <small>
                      Next check · {new Date(t.wake * 1000).toLocaleString()}
                    </small>
                  )}
                  {edit &&
                    t.status !== "Done" &&
                    (!p.details.independent || t.due < now()) && (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          act("manual", { ...ref, ...values(e) });
                        }}
                      >
                        <textarea
                          name="body"
                          defaultValue={
                            mode === "Draft" && contextTask === t.id
                              ? answer
                              : ""
                          }
                          aria-label="Reminder message"
                          placeholder="Optional message"
                        />
                        <button disabled={busy}>Send reminder</button>
                      </form>
                    )}
                </details>
                {(edit || me.id === t.owner) && (
                  <ReminderHistory
                    key={t.id}
                    api={api}
                    task={t.id}
                    revision={s.revision}
                    uid={me.id}
                  />
                )}
                <Discussion
                  key={t.id}
                  {...{ api, t, s, act, user, edit, reference: ref, busy }}
                />
                <details className="history">
                  <summary>
                    Activity · {s.events.filter((e) => e.task === t.id).length}{" "}
                    recent
                  </summary>
                  {!s.events.some((e) => e.task === t.id) && (
                    <small>No recent changes in this view.</small>
                  )}
                  {events(s.events.filter((e) => e.task === t.id))}
                </details>
              </>
            )}
          </div>
        </div>
      )}
      <div role="status" aria-atomic="true" className="receipt">
        {receipt && !busy && !err && !syncError && !modal && !quick && (
          <span>
            <Plane />
            {receipt}
          </span>
        )}
      </div>
      {focus.isError && (
        <button className="toast" onClick={() => focus.refetch()}>
          Could not load task. Retry
        </button>
      )}
      {syncError && (
        <button
          className="toast"
          onClick={() => refresh().catch(() => offline(true))}
        >
          Refresh workspace
        </button>
      )}
      {err && (
        <button className="toast" role="alert" onClick={() => E("")}>
          {err} ×
        </button>
      )}
    </div>
  );
}
function pick(t) {
  return { id: t.id, version: t.version, project: t.project };
}
function CalendarTasks({ items, open, paging }) {
  if (!items?.length) return null;
  const card = (t) => (
    <button key={t.id} onClick={() => open(t)}>
      {t.title}
    </button>
  );
  return items.length > 50 ? (
    <LaneCards
      rows
      paging={paging}
      items={paging ? items.slice(0, paging.size) : items}
      card={card}
      more={null}
      height={{ vh: 40, max: 360 }}
    />
  ) : (
    items.map((t) => card(t))
  );
}

export async function mount(
  settings,
  initialScope: string,
  response: InitialRead,
) {
  const initial = await api("state", undefined, true, "", initialScope, {
    started: response,
  }).catch((err) => {
    if (err.status === 401) return null;
    throw err;
  });
  config = settings;
  signedIn = !!initial;
  createRoot(document.getElementById("root")!).render(
    <Boundary>
      <QueryClientProvider client={cache}>
        <BrowserRouter useTransitions={false}>
          <App initial={initial} />
          <Confirmation />
        </BrowserRouter>
      </QueryClientProvider>
    </Boundary>,
  );
}
