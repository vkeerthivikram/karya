import React from "react";
import { Link, matchRoutes, useLocation, useNavigate } from "react-router-dom";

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
export function useWorkspaceRoute(state: any) {
  const loc = useLocation(),
    navigate = useNavigate();
  const route = React.useMemo(() => match(loc.pathname), [loc.pathname]);
  const legacy =
    loc.pathname === "/" ? new URLSearchParams(loc.search).get("task") : null;
  const taskId = route.task ?? legacy;
  const task = taskId && state?.tasks?.find((t) => t.id === Number(taskId));
  // Store only the underlying URL in history. Resolve all records from the current, authorised state.
  const origin = task && loc.state?.background;
  const base = origin ? match(origin.pathname) : route;
  const page = base.page === "Task" ? "Board" : base.page;
  const pid = base.project
    ? Number(base.project)
    : (task?.project ?? state?.projects?.[0]?.id);
  const forbidden = base.panel && state?.me?.role !== "admin";
  const missing =
    !page ||
    (taskId != null && (!validId(taskId) || !task)) ||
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
