import React from "react";
import { Link, matchRoutes, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import type { Schema } from "./client";

const workspace = {
  Dashboard: "/dashboard",
  "My tasks": "/my-tasks",
  Projects: "/projects",
  "All dates": "/calendar",
  Inbox: "/inbox",
  Settings: "/settings",
  "AI assistant": "/assistant",
};
export const panels = {
  Users: "/admin/users",
  Approvals: "/admin/approvals",
  Ownership: "/admin/ownership",
  "Reminders & AI": "/admin/ai",
  Email: "/admin/email",
  "Audit log": "/admin/audit",
};
const projectPages = [
  "Board",
  "List",
  "Calendar",
  "Timeline",
  "Archive",
  "Analytics",
  "Team",
  "AI assistant",
];
export function pathFor(page: string, id?: number | string) {
  if (page in workspace && !(page === "AI assistant" && id))
    return workspace[page];
  return (
    "/projects/" +
    id +
    "/" +
    (page === "AI assistant" ? "assistant" : page.toLowerCase())
  );
}
const routes = [
  ...Object.entries(workspace).map(([page, path]) => ({
    path,
    handle: { page },
  })),
  ...Object.entries(panels).map(([panel, path]) => ({
    path,
    handle: { page: "Settings", panel },
  })),
  ...projectPages.map((page) => ({
    path: pathFor(page, ":project"),
    handle: { page },
  })),
  { path: "/tasks/:task", handle: { page: "Task" } },
  ...["/", "/login", "/register"].map((path) => ({
    path,
    handle: { page: "Entry" },
  })),
];
function match(path: string) {
  const found = matchRoutes(routes, path)?.[0];
  return {
    page: found?.route.handle.page,
    panel: found?.route.handle["panel"],
    ...found?.params,
  } as {
    page?: string;
    panel?: string;
    task?: string;
    project?: string;
  };
}
const validId = (v: string) =>
  /^[1-9]\d*$/.test(v) && Number.isSafeInteger(Number(v));
export function useWorkspaceRoute(state: any, api) {
  const loc = useLocation(),
    navigate = useNavigate();
  const route = React.useMemo(() => match(loc.pathname), [loc.pathname]);
  const legacy =
    loc.pathname === "/" ? new URLSearchParams(loc.search).get("task") : null;
  const taskId = route.task ?? legacy;
  const row = taskId && state?.tasks?.find((t) => t.id === Number(taskId));
  // A search result or a Forward navigation can open a task outside the
  // current page. Never insert it into a lane or change its counts.
  const detached = !!(
    state?.tasks &&
    !row &&
    taskId &&
    validId(taskId) &&
    loc.state?.background &&
    state.scope !== "index" &&
    state.scope !== "task:" + taskId
  );
  const needsDetail =
    detached ||
    !!(
      row &&
      (row.body == null ||
        row.wake === undefined ||
        ((state.board || state.listing) &&
          (row.parent ||
            state.children?.[row.id] ||
            (row.details.blocked &&
              !state.tasks.some((t) => t.id === row.details.blocked)))))
    );
  const focus = useQuery<Schema["FocusedTask"]>({
    queryKey: ["focus", state?.me?.id, state?.revision, taskId],
    enabled: needsDetail,
    // Preserve the drawer during a background refresh of the same task.
    // Never carry it between accounts or after losing project access.
    placeholderData: (previous, source) =>
      previous &&
      previous.id === Number(taskId) &&
      source?.queryKey[1] === state?.me?.id &&
      state?.projects?.some(
        (p) => p.id === previous.project && !p.details.archived,
      ) &&
      (detached || previous.version === row?.version)
        ? previous
        : undefined,
    gcTime: 0,
    queryFn: ({ signal }) =>
      api("tasks/" + taskId + "/focus", undefined, true, "", "index", {
        signal,
      }),
  });
  const task = row || (detached && focus.data);
  const focused = needsDetail ? focus.data : task;
  const unavailable =
    focus.isError && [403, 404].includes((focus.error as any).status);
  // A related task reached directly may be outside the current board
  // cursor. Only the snapshot requested for that URL can establish a 404.
  const openingDirect = !!(
    route.task &&
    /^[1-9]\d{0,9}$/.test(route.task) &&
    !task &&
    !loc.state?.background &&
    state?.tasks &&
    state.scope !== "task:" + route.task
  );
  // Store only the underlying URL in history. Resolve all records from the current, authorised state.
  const origin = (task || detached) && loc.state?.background;
  const background = React.useMemo(
    () => (origin ? match(origin.pathname) : null),
    [origin?.pathname],
  );
  const base = background ?? route;
  const page = base.page === "Task" ? "Board" : base.page;
  const pid = base.project
    ? Number(base.project)
    : (task?.project ?? state?.projects?.[0]?.id);
  const forbidden = base.panel && state?.me?.role !== "admin";
  const missing =
    !page ||
    unavailable ||
    (taskId != null &&
      (!validId(taskId) || (!task && !detached && !openingDirect))) ||
    (base.project &&
      (!validId(base.project) || !state?.projects?.some((p) => p.id === pid)));
  const error = forbidden ? 403 : missing ? 404 : 0;
  const params = new URLSearchParams(origin?.search ?? loc.search);
  const filter = (changes: Record<string, string>) => {
    const query = new URLSearchParams(params);
    if (!changes.page) query.delete("page");
    for (const [name, value] of Object.entries(changes))
      value ? query.set(name, value) : query.delete(name);
    navigate({ search: query.toString() }, { replace: true });
  };
  function openTask(next) {
    if (next?.id) {
      const background =
        origin ||
        (!task ? { pathname: loc.pathname, search: loc.search } : null);
      navigate("/tasks/" + next.id, { state: { background }, replace: !!task });
    } else if (task) {
      if (origin) navigate(-1);
      else navigate(pathFor("Board", task.project), { replace: true });
    }
  }
  const home = pid ? pathFor("Board", pid) : "/dashboard";
  const destination = legacy && validId(legacy) ? "/tasks/" + legacy : home;
  const title = error
    ? String(error)
    : task
      ? "K-" + task.id + " · " + task.title
      : base.panel || page;
  React.useEffect(() => {
    document.title =
      (state?.me?.role === "pending"
        ? "Pending approval"
        : !state
          ? loc.pathname === "/register"
            ? "Register"
            : "Sign in"
          : title) + " · Karya";
  }, [title, state?.me?.role, loc.pathname]);
  return {
    page,
    panel: base.panel,
    pid,
    task,
    detached,
    openingDirect,
    focus,
    focused:
      focused &&
      row &&
      focused.version === row.version &&
      focused.status !== row.status
        ? { ...focused, status: row.status }
        : focused,
    loadingFocus: needsDetail && focus.isPending,
    error,
    params,
    filter,
    openTask,
    loc,
    navigate,
    destination,
  };
}
export function RouteError({ code }) {
  return (
    <div className="routeError" role="alert">
      <small>Karya / {code}</small>
      <h1>{code === 403 ? "Admin access required" : "Page unavailable"}</h1>
      <p>
        {code === 403
          ? "Only a workspace administrator can open this page."
          : "Check the address or ask your project manager whether you still have access."}
      </p>
      <Link to="/dashboard">Return to dashboard →</Link>
    </div>
  );
}
