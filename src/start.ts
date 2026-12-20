// Imported first so the initial read overlaps React and route initialization.
export function calendarMonth(value: string) {
  return /^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(value || "") ? value : "";
}

// Local midnight is not always 24 hours from the next local midnight.
// Send epoch boundaries so the database and the visible grid agree.
export function periods(scope: string) {
  const [mode, , month] = scope.split(":");
  const grid = mode === "dates";
  if (!grid && mode !== "overview") return "";
  const start = grid && month ? new Date(month + "-01T00:00") : new Date();
  if (grid) start.setDate(1);
  const day = grid ? 1 - start.getDay() : start.getDate();
  return Array.from(
    { length: grid ? 43 : 8 },
    (_, i) =>
      new Date(start.getFullYear(), start.getMonth(), day + i).getTime() / 1000,
  ).join(",");
}

// No workspace event is written at midnight or when a task becomes overdue.
// Compare elapsed time with the server interval to tolerate clock skew.
export function datesExpired(state, now = Math.floor(Date.now() / 1000)) {
  const { receivedAt, overview, calendar } = state;
  if (!receivedAt || (!overview && !calendar)) return false;
  if (
    new Date(receivedAt * 1000).toDateString() !==
    new Date(now * 1000).toDateString()
  )
    return true;
  return (
    overview?.next_change != null &&
    now - receivedAt >= overview.next_change - overview.at
  );
}

// The overview knows how many open tasks are due each day. If we already
// have every one of them, the ordinary client-side filter is exact. When
// the entire open workload falls on one day the counts and windows also match.
export function coveredDay(state, scope: string) {
  if (state?.scope !== "overview" || !scope.startsWith("overview::")) return;
  const o = state.overview;
  if (!o || new Date(o.at * 1000).toDateString() !== new Date().toDateString())
    return;
  const [low, high] = scope.split(":")[2].split(",").map(Number);
  const days = periods("overview").split(",").map(Number);
  const index = days.indexOf(low);
  if (index === -1 || days[index + 1] !== high) return;
  const total = o.week[index];
  if (total === o.total - o.done)
    return {
      overview: {
        ...o,
        total,
        done: 0,
        day: [low, high],
        ...(o.project_progress && {
          my_done: 0,
          project_progress: Object.fromEntries(
            Object.entries(o.project_progress).map(
              ([id, pair]: [string, number[]]) => [id, [pair[0] - pair[1], 0]],
            ),
          ),
        }),
      },
    };
  const available = state.tasks.filter(
    (t) => t.status !== "Done" && t.due >= low && t.due < high,
  ).length;
  if (available === total) return { overview: null };
}

export function filterText(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/^k-(?=\d)/, "#");
}

// Keep the scope in the query key so an older or cancelled request cannot
// populate a different filter. Decoding and the final match stay in the UI.
function projectCatalog(id: string, view: string, params: URLSearchParams) {
  const base = (view === "archive" ? "archive:" : "index:") + id;
  const query = new URLSearchParams();
  const term = filterText(params.get("q") || "");
  if (term && !term.includes("\0")) query.set("q", term);
  const owner = Number(params.get("owner"));
  if (Number.isInteger(owner) && owner > 0 && owner < 2 ** 31)
    query.set("owner", String(owner));
  const priority = params.get("priority");
  if (priority && !priority.includes("\0")) query.set("priority", priority);
  const key = query.toString();
  return key && key.length <= 2048 ? base + ":" + key : base;
}

export function catalogFilter(scope?: string) {
  if (!scope || !/^(index|archive):/.test(scope)) return "";
  return scope.split(":")[2] || "";
}

// Narrowing a result that's already here needs no additional request.
export function coversFilter(previous: string, next: string) {
  const key = catalogFilter(next);
  if (!key || !previous) return false;
  const base = next.slice(0, -key.length - 1);
  if (previous === base) return true;
  if (!previous.startsWith(base + ":")) return false;
  const requested = new URLSearchParams(key);
  const loaded = new URLSearchParams(catalogFilter(previous));
  return [...loaded].every(([k, v]) =>
    k === "q" ? requested.get(k)?.includes(v) : requested.get(k) === v,
  );
}

export function scopeFor(loc: { pathname: string; search: string }) {
  const { pathname, search } = loc;
  const task =
    pathname === "/"
      ? new URLSearchParams(search).get("task")
      : /^\/tasks\/(\d+)$/.exec(pathname)?.[1];
  if (task && /^[1-9]\d{0,9}$/.test(task)) return "task:" + task;
  if (["/", "/login", "/register"].includes(pathname)) return "overview";
  if (pathname === "/inbox" || pathname === "/admin/audit") return "activity";
  if (
    pathname === "/projects" ||
    pathname === "/settings" ||
    /^\/admin\/(users|approvals|ownership|ai|email)$/.test(pathname)
  )
    return "summary";
  const match = /^\/projects\/(\d+)\/([^/]+)$/.exec(pathname);
  // Project tabs preserve the query string. Only filters applied to the
  // tasks themselves require a full catalog, not a calendar month or page.
  const params = new URLSearchParams(search);
  const filtered = ["q", "owner", "priority", "due"].some((k) => params.get(k));
  const page = params.get("page") || "1";
  const paged = !filtered && /^\d{1,8}$/.test(page);
  if (paged && pathname === "/my-tasks") return "mine::" + page;
  // Detail lists need every matching row, including completed tasks and
  // risks beyond the eight-item overview. Text searches need label fields.
  if (pathname === "/dashboard" && params.has("metric"))
    return params.get("q") ? "index" : "schedule";
  if (!filtered && pathname === "/dashboard") {
    const selected = params.get("day");
    if (!selected) return "overview";
    const start = new Date(selected);
    if (!Number.isFinite(start.getTime()) || start.toDateString() !== selected)
      return "schedule";
    const low = start.getTime() / 1000;
    const high = start.setDate(start.getDate() + 1) / 1000;
    return "overview::" + low + "," + high;
  }
  if (!filtered && pathname === "/calendar")
    return "dates::" + calendarMonth(params.get("month"));
  if (!filtered && pathname === "/assistant") return "context";
  if (!match) return "index";
  const [, id, view] = match;
  if (filtered) return projectCatalog(id, view, params);
  if (paged && view === "list") return "list:" + id + ":" + page;
  if (!filtered && view === "archive") return "archive-page:" + id;
  if (["board", "team", "timeline"].includes(view)) return view + ":" + id;
  if (!filtered && view === "calendar")
    return "dates:" + id + ":" + calendarMonth(params.get("month"));
  if (!filtered && view === "analytics") return "overview:" + id;
  if (!filtered && view === "assistant") return "context:" + id;
  return "index:" + id;
}

export function requestState(
  scope: string,
  signal = AbortSignal.timeout(60000),
  boot = false,
) {
  const bounds = periods(scope);
  const filter = catalogFilter(scope);
  const view = filter ? scope.slice(0, -filter.length - 1) : scope;
  return fetch("/api/state", {
    signal,
    headers: {
      "X-Karya": "1",
      ...(boot ? { "X-Karya-Boot": "1" } : {}),
      ...(bounds ? { "X-Karya-Periods": bounds } : {}),
      ...(filter ? { "X-Karya-Filter": filter } : {}),
      "X-Karya-View": view.replace(/^index(?=:|$)/, "catalog"),
    },
  });
}
