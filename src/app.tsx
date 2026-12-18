import {
  cache,
  Boundary,
  LaneCards,
  merge,
  scopeFor,
  order,
  validate,
  type Schema,
  type Command,
  type Result,
  type Task,
} from "./client";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { BrowserRouter, Link, Navigate } from "react-router-dom";
import { panels, pathFor, RouteError, useWorkspaceRoute } from "./routes";
const WorkspaceSettings = React.lazy(() => import("./WorkspaceSettings"));
import React, { useState as use, useEffect } from "react";
import { createRoot } from "react-dom/client";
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

let cloud: typeof import("./login");
import "./style.css";
import "./features.css";
import { Metadata, Properties } from "./TaskFields";
const Discussion = React.lazy(() => import("./Discussion"));
const loadView = (name) =>
  React.lazy(() => import("./Views").then((m) => ({ default: m[name] })));
const Timeline = loadView("Timeline"),
  ProjectEdit = loadView("ProjectEdit"),
  Insights = loadView("Insights"),
  Batch = loadView("Batch"),
  Plan = loadView("Plan");

import "./entrance.css";
import "./workspace.css";
import "./interior.css";
import "./rose.css";
import { MonthPreview } from "./MonthPreview";
import { QuickOpen } from "./QuickOpen";
import { Brand, AuthShell, ThemeButton } from "./AuthShell";
const stages = ["To do", "In progress", "Done"],
  priorities = ["High", "Medium", "Low"];
const dateFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});
const weekday = new Intl.DateTimeFormat("en-GB", { weekday: "short" });
const date = (n: number) => dateFormat.format(n * 1000);
const dayKey = (n: number) => new Date(n * 1000).toDateString();
const countLabel = (n: number, name: string) =>
  n + " " + name + (n === 1 ? "" : "s");
const local = (n) =>
  new Date(n * 1000 - new Date(n * 1000).getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
const now = () => Math.floor(Date.now() / 1000);
const val = (e) => e.target.value;
const values = (e) => Object.fromEntries(new FormData(e.currentTarget));
let config: any;
let signedIn = false;
const sessionChannel =
  typeof BroadcastChannel !== "undefined"
    ? new BroadcastChannel("karya-session")
    : null;
sessionChannel?.addEventListener("message", () => location.reload());
async function api(
  path: "state",
  data?: undefined,
  retry?: boolean,
  key?: string,
  scope?: string,
): Promise<Schema["Workspace"] | Schema["Pending"]>;
async function api(path: "version"): Promise<{ revision: number }>;
async function api<T = unknown>(
  path: string,
  data?: unknown,
  retry?: boolean,
  key?: string,
  scope?: string,
): Promise<T>;
async function api<T>(
  path: string,
  data?: unknown,
  retry = true,
  key = "",
  scope = "index",
): Promise<T> {
  const r = await fetch("/api/" + path, {
    signal: AbortSignal.timeout(60000),
    method: data ? (path.startsWith("tasks/") ? "PATCH" : "POST") : "GET",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-Karya": "1",
      ...(key ? { "Idempotency-Key": key } : {}),
      ...(path === "state" ? { "X-Karya-View": scope } : {}),
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  const x = await r.json();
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
    return api<T>(path, data, false, key, scope);
  }
  if (!r.ok)
    throw Object.assign(
      Error(typeof x.detail === "string" ? x.detail : "Check your inputs"),
      { status: r.status },
    );
  validate(data && path.startsWith("tasks/") ? "do/status" : path, x);
  if (path === "state" && x.tasks) {
    x.scope = scope;
    if (x.board)
      x.tasks = Object.values(x.board).flatMap((lane: any) => {
        const tasks = lane.tasks;
        delete lane.tasks;
        return tasks;
      });
    const pid = scope.split(":")[1];
    while (x.more) {
      const next = await api<Schema["Page"]>(
        "tasks?compact=true&after=" + x.more + (pid ? "&project=" + pid : ""),
      );
      x.tasks.push(...next.tasks);
      x.more = next.more;
    }
    x.tasks.sort((a, b) => a.rank - b.rank || a.id - b.id);
  }
  return x;
}

function SignIn({ ready, confirming = false }) {
  return config.workstation ? (
    <LocalLogin ready={ready} confirming={confirming} />
  ) : (
    <cloud.Login config={config} ready={ready} confirming={confirming} />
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
function StatusSummary({ tasks }) {
  const counts = stages.map(
    (stage) =>
      tasks.filter(
        (t) => (stages.includes(t.status) ? t.status : "In progress") === stage,
      ).length,
  );
  return (
    <div className="summaryLine">
      {stages.map((stage, i) => (
        <span key={stage}>
          <em className={"dot d" + i} />
          {stage} <b>{counts[i]}</b>
        </span>
      ))}
      {!!tasks.length && (
        <svg
          className="distribution"
          aria-hidden="true"
          viewBox={"0 0 " + tasks.length + " 1"}
          preserveAspectRatio="none"
        >
          <rect width={tasks.length} height="1" fill="currentColor" />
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

function DeadlineWeek({ tasks, selected, select }) {
  const counts = new Map<string, number>();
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
          count = counts.get(key) || 0;
        return (
          <button
            key={key}
            aria-pressed={selected === key}
            aria-label={key + ", " + countLabel(count, "open task")}
            onClick={() => select(selected === key ? "" : key)}
          >
            <span>{i ? weekday.format(d) : "Today"}</span>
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
  dragging,
  finishDrag,
  background,
  ownerName,
  when,
  late,
}: any) {
  const finished =
    childTotal?.[1] ?? childTasks?.filter((a) => a.status === "Done").length;

  return (
    <Link
      to={"/tasks/" + t.id}
      state={{ background }}
      key={t.id}
      className="card routeLink"
      data-task-id={t.id}
      data-moved={wasMoved || undefined}
      draggable={canMove}
      onDragStart={(e) => {
        dragging.current = t;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(t.id));
      }}
      onDragEnd={finishDrag}
    >
      <div className="cardTop">
        <small>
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
          {when}
        </span>
        {person(t.owner, ownerName)}
      </div>
    </Link>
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
function App({ initial }) {
  const [editing, setEditing] = use(false);
  const editVersion = React.useRef(0);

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
    [s],
  );
  const children = React.useMemo(() => {
    const map = new Map<number, any[]>();
    for (const task of s?.tasks ?? [])
      if (task.parent) {
        if (!map.has(task.parent)) map.set(task.parent, []);
        map.get(task.parent).push(task);
      }
    return map;
  }, [s]);
  const {
    page,
    panel,
    pid,
    task,
    error,
    params,
    filter,
    openTask,
    loc,
    navigate,
    destination,
  } = useWorkspaceRoute(s);
  const background = React.useMemo(
    () => ({ pathname: loc.pathname, search: loc.search }),
    [loc.pathname, loc.search],
  );
  const origin = loc.state?.background || loc;
  const boardScope = scopeFor(origin);
  const partial = !!s?.board && Object.values(s.board).some((l: any) => l.next);
  const needIndex =
    draft ||
    editing ||
    (task &&
      (task.parent ||
        task.details.blocked ||
        s?.children?.[task.id] ||
        s.scope?.startsWith("index:")));
  const scope =
    quick || (task && s.scope === "index")
      ? "index"
      : boardScope.startsWith("board:") && needIndex && (partial || !s?.board)
        ? boardScope.replace("board:", "index:")
        : boardScope;
  const detail = useQuery<Task>({
    queryKey: ["task", s?.me?.id, task?.id, task?.version],
    enabled: !!task && task.body == null,
    queryFn: () => api<Task>("tasks/" + task.id),
    staleTime: 30000,
  });
  const modal =
    draft ||
    (task && task.body == null
      ? detail.data && { ...detail.data, status: task.status }
      : task);
  const saving = React.useRef(false);
  const attempt = React.useRef<{ payload: string; key: string } | null>(null);
  const assistantView = React.useRef(0);
  const epoch = React.useRef(0);
  useEffect(() => {
    if (!s?.scope || s.scope === scope || busy) return;
    const seq = ++epoch.current;
    cache
      .fetchQuery({
        queryKey: ["workspace", s.me.id, scope],
        queryFn: () => api("state", undefined, true, "", scope),
      })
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
    };
  }, [scope, s?.scope, busy]);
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
  const q = params.get("q") || "",
    owner = params.get("owner") || "",
    pr = params.get("priority") || "",
    due = params.get("due") || "",
    day = params.get("day") || "";
  const monthKey = params.get("month");
  const month = /^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(monthKey || "")
    ? new Date(monthKey + "-01T00:00")
    : new Date();
  const L = (d: Date) =>
    filter({ month: local(d.getTime() / 1000).slice(0, 7) });
  function T(next) {
    setEditing(false);
    showTask(next?.id ? null : next);
    if (!next || next.id) openTask(next);
  }
  useEffect(() => {
    setEditing(false);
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
  }, [page, pid, panel]);
  async function refresh() {
    const seq = ++epoch.current;
    let x = await api("state", undefined, true, "", scope);
    if (seq === epoch.current) {
      S(x);
      offline(false);
    }
    return x;
  }
  useEffect(() => {
    let listen = (e) => {
      if (quick || document.querySelector(".confirmLogin[open]")) return;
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
      const result = await api<Result>(path, body, true, attempt.current.key);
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
      if (close) T(null);
      if (op === "project") setProjectForm(false);
      if (
        result.changed &&
        result.base === s.revision &&
        !(
          s.board &&
          (op === "order" ||
            result.changed.some(
              (t) => t.parent || s.children?.[t.id] || op === "detach",
            ))
        )
      ) {
        S(merge(s, result));
      } else await refresh();
      if (op === "status") setMoved(d.id);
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
  const active = !!s;
  useEffect(() => {
    if (!s?.me) return;
    const key = "karya-views-" + s.me.id;
    try {
      save(
        JSON.parse(localStorage.getItem(key) || "[]").filter((x) =>
          /^\/(dashboard|projects|my-tasks|calendar|inbox|tasks)(\/|\?|$)/.test(
            x,
          ),
        ),
      );
    } catch {
      save([]);
    }
  }, [s?.me?.id]);
  useEffect(() => {
    if (!s?.me || s.me.role === "pending" || busy) return;
    let live = true,
      inflight = false;
    async function sync() {
      if (document.hidden || inflight) return;
      inflight = true;
      try {
        const latest = await api("version");
        if (live && latest.revision !== s.revision) {
          const seq = epoch.current;
          const fresh = await api("state", undefined, true, "", scope);
          if (live && seq === epoch.current && !saving.current) S(fresh);
        }
        if (live && s.scope === scope && latest.revision !== s.revision)
          offline(false);
      } catch {
        if (live) offline(true);
      } finally {
        inflight = false;
      }
    }
    const controller = new AbortController();
    async function watch() {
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
            await sync();
            return;
          }
        } catch {
          break;
        }
      }
    }
    watch();
    const timer = setInterval(sync, config.workstation ? 30000 : 60000);
    window.addEventListener("focus", sync);
    return () => {
      live = false;
      clearInterval(timer);
      controller.abort();
      window.removeEventListener("focus", sync);
    };
  }, [s, busy]);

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
  const authPage = ["/login", "/register"].includes(loc.pathname);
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
  if (page === "Entry" && !error) {
    const from = authPage && loc.state?.from;
    return (
      <Navigate
        replace
        to={
          typeof from === "string" &&
          /^\/(?!\/)[a-zA-Z0-9_/-]*(?:\?.*)?$/.test(from) &&
          !from.startsWith("//")
            ? from
            : destination
        }
      />
    );
  }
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
  const custom = project?.details?.stages || [];
  const workflow = ["To do", "In progress", ...custom, "Done"];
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
  function favorite() {
    const next = saved.includes(here)
      ? saved.filter((x) => x !== here)
      : [...saved, here].slice(-15);
    localStorage.setItem("karya-views-" + me.id, JSON.stringify(next));
    save(next);
  }

  const memberIds = new Set(
    s.members.filter((m) => m.active && m.project === id).map((m) => m.user),
  );
  const members = s.users.filter((u) => memberIds.has(u.id));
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
  const term = q
    .trim()
    .toLowerCase()
    .replace(/^k-(?=\d)/, "#");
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
  const selectedContext = contextTask
    ? tasks.find((x) => x.id === contextTask)
    : null;
  const canEditContext =
    selectedContext && (manager || selectedContext.creator === me.id);
  const canApplyPlan =
    !contextTask ||
    (canEditContext &&
      !selectedContext.parent &&
      selectedContext.status !== "Done");
  const citedIds = new Set(
    Array.from(answer.matchAll(/#(\d+)\b/g), (match) => Number(match[1])),
  );
  const listPage = Math.min(
    Math.max(1, Math.floor(Number(params.get("page"))) || 1),
    Math.max(1, Math.ceil(tasks.length / 50)),
  );
  const windowTasks = tasks.slice((listPage - 1) * 50, listPage * 50);
  const activeFilters = q || owner || pr || due || day;
  const laneCounts = s.scope === scope ? s.board : null;
  const taskCount = laneCounts
    ? (Object.values(laneCounts).reduce(
        (n: number, l: any) => n + l.total,
        0,
      ) as number)
    : tasks.length;
  const complete =
    laneCounts?.Done?.total ??
    (projectView ? tasks.filter((t) => t.status === "Done").length : 0);
  const pending = admin
    ? s.users.filter((u) => u.role === "pending").length +
      s.members.filter((m) => m.pending).length
    : 0;
  const todayLabel = new Date().toLocaleDateString("en-GB", {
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
        canMove={!busy && (manager || t.creator === me.id || t.owner === me.id)}
        dragging={dragging}
        finishDrag={finishDrag}
        background={background}
        ownerName={user(t.owner)}
        when={dayKey(t.due) === today ? "Today" : date(t.due)}
        late={t.due < now() && t.status !== "Done"}
      />
    );
  }
  function list(ts, emptyText = "No tasks here yet.") {
    return ts.length ? (
      <LaneCards
        items={ts}
        rows
        more={null}
        card={(t) => (
          <Link
            to={"/tasks/" + t.id}
            state={{ background }}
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
          </Link>
        )}
      />
    ) : (
      <p className="noTasks">
        {q || owner || pr || due
          ? "No tasks match these filters."
          : page === "My tasks"
            ? "You have no assigned tasks."
            : emptyText}
      </p>
    );
  }
  let opts = (a) => a.map((x) => <option key={x}>{x}</option>);
  const membershipLabels = new Map([
    ["request", "Membership change requested"],
    ["approve accept", "Membership change approved"],
    ["approve reject", "Membership change rejected"],
  ]);
  let events = (es) =>
    es.map((e) => (
      <div className="row" key={e.id}>
        <small>{new Date(e.at * 1000).toLocaleString()}</small>
        <strong>
          {e.task && s.tasks.some((x) => x.id === e.task && !x.archived) ? (
            <Link to={"/tasks/" + e.task} state={{ background }}>
              {e.action} · K-{e.task}
            </Link>
          ) : (
            (membershipLabels.get(e.action) ?? e.action)
          )}
        </strong>
        {e.actor &&
          user(
            e.actor,
            e.action.startsWith("approve ") ? "Administrator" : undefined,
          )}{" "}
        {e.recipient && " → " + user(e.recipient)} {e.state}
      </div>
    ));
  let t =
      modal && !modal.archived && !closedProjects.has(modal.project)
        ? modal
        : null,
    p = t && s.projects.find((x) => x.id === t.project),
    edit = t && (!t.id || t.creator === me.id || p?.manager === me.id),
    ref = t && { project: t.project, id: t.id, version: t.version };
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
                {(byDate.get(day.toDateString()) || []).map((t) => (
                  <button key={t.id} onClick={() => T(t)}>
                    {t.title}
                  </button>
                ))}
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
          tasks={s.tasks.filter(
            (x) => !x.archived && !closedProjects.has(x.project),
          )}
          nav={nav}
          openTask={T}
          close={() => setQuick(false)}
        />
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
        {s.projects.map((x) => (
          <Link
            to={pathFor("Board", x.id)}
            key={x.id}
            className={
              id === x.id && !personal && page !== "AI assistant"
                ? "routeLink sel"
                : "routeLink"
            }
            onClick={() => H(false)}
          >
            <Folder />
            {x.name}
          </Link>
        ))}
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
                {x.slice(1).replaceAll("/", " · ")}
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
      <main inert={!!modal || projectForm}>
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
            {startScreen || dashboard ? (
              <>
                <div className="glance horizon">
                  <div>
                    <h1>
                      {startScreen ? "Welcome to Karya" : "Welcome, " + me.name}
                    </h1>
                    <p>
                      <CalendarDays />
                      {todayLabel}
                    </p>
                    {startScreen ? (
                      admin ? (
                        <button
                          className="primary"
                          onClick={() => {
                            navigate(panels.Approvals);
                          }}
                        >
                          Manage access <ArrowRight />
                        </button>
                      ) : me.role === "manager" ? (
                        <button
                          className="primary"
                          onClick={() => setProjectForm(true)}
                        >
                          <Plus /> Create project
                        </button>
                      ) : (
                        <button
                          onClick={() => refresh().catch((e) => E(e.message))}
                        >
                          Check membership
                        </button>
                      )
                    ) : (
                      <button
                        className="primary"
                        onClick={() => nav("My tasks")}
                      >
                        <CircleCheck /> My tasks{" "}
                        <b>
                          {
                            s.tasks.filter(
                              (a) => a.owner === me.id && a.status !== "Done",
                            ).length
                          }
                        </b>
                      </button>
                    )}
                  </div>
                  <div className="valley" aria-hidden="true" />
                </div>
                {startScreen ? (
                  <div className="startGrid">
                    <div className="onboarding">
                      <h2>
                        {admin
                          ? "Set up your workspace"
                          : me.role === "manager"
                            ? "Your first project"
                            : "Waiting for a project"}
                      </h2>
                      {admin ? (
                        <>
                          <p>
                            Employees can register from the sign-in page.
                            Approve each account before adding it to a project.
                          </p>
                          {[
                            [
                              Users,
                              "Approvals",
                              "Review access",
                              pending
                                ? countLabel(pending, "pending request")
                                : "No pending requests",
                            ],
                            [
                              Folder,
                              "Ownership",
                              "Project ownership",
                              countLabel(s.oversight.length, "project"),
                            ],
                            [
                              Bell,
                              "Reminders & AI",
                              "Reminders and AI",
                              s.settings.connected
                                ? "AI provider connected"
                                : "Set reminder intervals and connect a provider",
                            ],
                          ].map(([Icon, key, title, description]: any) => (
                            <button
                              key={key}
                              onClick={() => {
                                navigate(panels[key]);
                              }}
                            >
                              <Icon />
                              <span>
                                <b>{title}</b>
                                <small>{description}</small>
                              </span>
                              <ChevronRight />
                            </button>
                          ))}
                        </>
                      ) : (
                        <p>
                          {me.role === "manager"
                            ? "Create a project, request members and assign your first task."
                            : "Your projects appear here once an administrator approves your membership."}
                        </p>
                      )}
                    </div>
                    <MonthPreview />
                  </div>
                ) : (
                  <>
                    <section className="weekTitle">
                      <h2>Next seven days</h2>
                      <button onClick={() => nav("All dates")}>
                        <CalendarDays /> Calendar <ChevronRight />
                      </button>
                    </section>
                    <DeadlineWeek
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
                  </>
                )}
              </>
            ) : (
              <section className={projectView ? "projectHeading" : ""}>
                {projectView && (
                  <div className="projectArt valley" aria-hidden="true" />
                )}
                <div>
                  <h1>
                    {personal || page === "AI assistant"
                      ? page === "All dates"
                        ? "Calendar"
                        : page
                      : project?.name}
                  </h1>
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
                  <p className="noTasks">You don’t have any projects yet.</p>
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
                    <span>{user(p.manager)}</span>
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
            {!startScreen &&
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
                      placeholder="Filter tasks by title or ID…"
                      value={q}
                      onChange={(e) => filter({ q: val(e) })}
                    />
                  </label>
                  <select
                    aria-label="Assignee"
                    value={owner}
                    onChange={(e) => filter({ owner: val(e) })}
                  >
                    <option value="">Assignee</option>
                    {(personal ? s.users : members).map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.name}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Priority"
                    value={pr}
                    onChange={(e) => filter({ priority: val(e) })}
                  >
                    <option value="">Priority</option>
                    {opts(priorities)}
                  </select>
                  <select
                    aria-label="Due date"
                    value={due}
                    onChange={(e) => {
                      filter({ day: "", due: val(e) });
                    }}
                  >
                    <option value="">Due date</option>
                    {opts(["Overdue", "Today"])}
                  </select>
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
            {page === "Timeline" && (
              <Timeline {...{ tasks, project, date, T }} />
            )}
            {page === "Archive" && (
              <>
                <h2>Archive and trash</h2>
                {!tasks.length && <p>No archived tasks.</p>}
                {tasks.map((x) => (
                  <div className="row" key={x.id}>
                    <strong>{x.title}</strong>
                    <span className="archiveState">
                      {x.archived === "trash" ? "Trash" : "Archived"}
                    </span>
                    {(manager || x.creator === me.id) && (
                      <button onClick={() => act("restore", pick(x))}>
                        Restore
                      </button>
                    )}
                  </div>
                ))}
              </>
            )}
            {page === "List" && tasks.length > 0 && (
              <Batch tasks={windowTasks} {...{ members, act, busy }} />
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
                  let ts = tasks.filter((t) => t.status === x);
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
                        more={laneCounts?.[x]?.next ? () => more(x) : null}
                      />
                      {!ts.length && (
                        <div className="laneEmpty">
                          {i === 0 ? (
                            <button onClick={() => create()}>
                              <Plus />
                              New task
                            </button>
                          ) : i === 1 ? (
                            "No work in progress"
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
            {["List", "My tasks"].includes(page) && (
              <>
                {list(windowTasks)}
                {tasks.length > 50 && (
                  <section className="inlineActions">
                    <button
                      disabled={listPage <= 1}
                      onClick={() => filter({ page: String(listPage - 1) })}
                    >
                      Previous
                    </button>
                    <small>
                      {listPage} of {Math.ceil(tasks.length / 50)}
                    </small>
                    <button
                      disabled={listPage * 50 >= tasks.length}
                      onClick={() => filter({ page: String(listPage + 1) })}
                    >
                      Next
                    </button>
                  </section>
                )}
              </>
            )}
            {["Calendar", "All dates"].includes(page) && calendar()}
            {!startScreen && ["Dashboard", "Analytics"].includes(page) && (
              <>
                <StatusSummary tasks={tasks} />
                <Insights
                  {...{
                    s,
                    tasks,
                    members: dashboard
                      ? s.users.filter((x) =>
                          s.members.some((m) => m.active && m.user === x.id),
                        )
                      : members,
                    project: dashboard ? null : project,
                  }}
                />
                {day && <h2>{day}</h2>}
                <h2 className="deadlineHeading late">
                  <Clock3 /> Overdue
                </h2>
                {list(
                  tasks
                    .filter((t) => t.status !== "Done" && t.due < now())
                    .sort((a, b) => a.due - b.due),
                  "No overdue tasks.",
                )}
                <h2 className="deadlineHeading">
                  <CalendarDays /> Upcoming
                </h2>
                {list(
                  tasks
                    .filter((t) => t.status !== "Done" && t.due >= now())
                    .sort((a, b) => a.due - b.due),
                  "No upcoming deadlines.",
                )}
              </>
            )}
            {page === "Inbox" && (
              <>
                <h2>For you</h2>
                {unread > 0 && (
                  <button onClick={() => act("read", { id: s.revision })}>
                    Mark all read
                  </button>
                )}
                {!notifications.length && (
                  <p className="noTasks">No notifications yet.</p>
                )}
                {events(notifications)}
                <h2>Recent activity</h2>
                {events(s.events.slice(0, 25))}
              </>
            )}
            {page === "Team" && (
              <>
                {(manager ? s.users : members)
                  .filter((u) => !["pending", "suspended"].includes(u.role))
                  .map((u) => {
                    let m = s.members.find(
                      (m) => m.user === u.id && m.project === id,
                    );
                    return (
                      <div key={u.id} className="row">
                        {avatar(u.id)}
                        <strong>{u.name}</strong>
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
                  })}
              </>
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
                    M(val(e));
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
                <select
                  disabled={busy}
                  aria-label="Task context"
                  value={contextTask}
                  onChange={(e) => {
                    chooseTask(Number(val(e)));
                    A("");
                  }}
                >
                  <option value={0}>Whole project</option>
                  {tasks
                    .filter(
                      (x) =>
                        mode !== "Plan" || (!x.parent && x.status !== "Done"),
                    )
                    .map((x) => (
                      <option key={x.id} value={x.id}>
                        #{x.id} {x.title}
                      </option>
                    ))}
                </select>
                <textarea
                  aria-label="Prompt"
                  name="body"
                  placeholder="Describe the work or ask about this project"
                />
                <button className="primary" disabled={busy}>
                  Generate
                </button>
                <p className="whitespace-pre-wrap">{answer}</p>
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
                      Member {v.id} · {v.name} ·{" "}
                      {
                        tasks.filter(
                          (t) => t.owner === v.id && t.status !== "Done",
                        ).length
                      }{" "}
                      open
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
                {tasks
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
                    opts,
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
                    editVersion.current = t.version;
                    setEditing(!editing);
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
                autoFocus={!!t.id}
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
                          act("status", { ...ref, status: val(e) })
                        }
                      >
                        {opts([
                          "To do",
                          "In progress",
                          ...(p.details.stages || []),
                          "Done",
                        ])}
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
                      {date(t.due)} ·{" "}
                      {new Date(t.due * 1000).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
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
            ) : (
              <form
                className="taskEdit"
                key={t.id || "new"}
                onSubmit={(e) => {
                  e.preventDefault();
                  let v = values(e);
                  act(t.id ? "edit" : "create", {
                    ...ref,
                    parent: t.parent,
                    ...v,
                    version: t.id ? editVersion.current : 0,
                    start: v.start ? Date.parse(String(v.start)) / 1000 : 0,
                    template: !!v.template,
                    due: Date.parse(String(v.due)) / 1000,
                  });
                }}
              >
                <fieldset disabled={!edit}>
                  {!t.id &&
                    s.tasks.some(
                      (x) =>
                        x.project === t.project &&
                        x.details.template &&
                        !x.archived,
                    ) && (
                      <select
                        aria-label="Use template"
                        defaultValue=""
                        onChange={(e) => {
                          const x = s.tasks.find(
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
                        {s.tasks
                          .filter(
                            (x) =>
                              x.project === t.project &&
                              x.details.template &&
                              !x.archived,
                          )
                          .map((x) => (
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
                  <Properties {...{ t, s, local }} />
                  {edit && (
                    <button className="primary" disabled={busy}>
                      Save task
                    </button>
                  )}
                </fieldset>
              </form>
            )}
            {t.id && !editing && (
              <>
                <h3>
                  <GitBranch />
                  {t.parent ? "Parent task" : "Subtasks"}
                  {!t.parent && (
                    <small>{children.get(t.id)?.length || 0}</small>
                  )}
                </h3>
                {s.tasks
                  .filter((a) => a.parent === t.id || t.parent === a.id)
                  .map((a) => (
                    <button className="related" key={a.id} onClick={() => T(a)}>
                      <em className={"dot d" + stages.indexOf(a.status)} />
                      <span>{a.title}</span>
                      <small>{a.status}</small>
                      <ChevronRight />
                    </button>
                  ))}
                {edit && !t.parent && t.status !== "Done" && (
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
                  (p.manager === me.id ||
                    s.tasks.find((a) => a.id === t.parent)?.creator ===
                      me.id) && (
                    <button onClick={() => act("detach", ref)}>
                      Convert to standalone task
                    </button>
                  )}
                <h3>
                  <Bell />
                  Reminders
                </h3>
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
                {edit && t.status !== "Done" && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      act("manual", { ...ref, ...values(e) });
                    }}
                  >
                    <textarea
                      name="body"
                      defaultValue={
                        mode === "Draft" && contextTask === t.id ? answer : ""
                      }
                      aria-label="Reminder message"
                      placeholder="Optional message"
                    />
                    <button disabled={busy}>Send reminder</button>
                  </form>
                )}
                <React.Suspense fallback={null}>
                  <Discussion
                    {...{ api, t, s, act, user, edit, reference: ref, busy }}
                  />
                </React.Suspense>
                <details className="history">
                  <summary>Activity</summary>
                  {events(s.events.filter((e) => e.task === t.id))}
                </details>
              </>
            )}
          </div>
        </div>
      )}
      {detail.isError && task && (
        <button className="toast" onClick={() => detail.refetch()}>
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
fetch("/api/config")
  .then((r) => r.json())
  .then(async (c) => {
    config = c;
    if (!c.workstation) cloud = await import("./login");
    const initial = await api(
      "state",
      undefined,
      true,
      "",
      scopeFor(location),
    ).catch((err) => {
      if (err.status === 401) return null;
      throw err;
    });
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
  })
  .catch(() => {
    document.getElementById("root")!.textContent =
      "Could not load Karya. Check your connection and reload.";
  });
