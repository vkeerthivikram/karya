import React from "react";
import { QueryClient, useQueries } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
export { validate } from "./validate";
import type { components } from "./api.generated";
import { workflowStages } from "./forms";

export type Schema = components["schemas"];
export type { Command } from "./api.generated";
export type Result = Schema["Ack"] & Partial<Schema["Answer"]>;
export type Task = Schema["TaskView"];
export const cache = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      gcTime: 30000,
      refetchOnWindowFocus: false,
      structuralSharing: false,
    },
  },
});
export const order = (a: Task, b: Task) => a.rank - b.rank || a.id - b.id;

// Rebuild the shared task shape in the same pass that checks the compact
// wire data. Body and editing fields are read through the normal task routes.
export function expandSchedule(page: Schema["Page"]) {
  if (page.schedule == null) return;
  const invalid = "Unexpected schedule. Refresh to reconnect.";
  if (!Array.isArray(page.schedule)) throw Error(invalid);
  for (const row of page.schedule) {
    if (!Array.isArray(row) || row.length !== 14) throw Error(invalid);
    const [
      id,
      project,
      version,
      rank,
      title,
      status,
      priority,
      due,
      owner,
      creator,
      parent,
      archived,
      start,
      blocked,
    ] = row;
    if (
      !Number.isInteger(id) ||
      !Number.isInteger(project) ||
      !Number.isInteger(version) ||
      !Number.isInteger(rank) ||
      (title !== null && typeof title !== "string") ||
      typeof status !== "string" ||
      typeof priority !== "string" ||
      !Number.isInteger(due) ||
      !Number.isInteger(owner) ||
      !Number.isInteger(creator) ||
      (parent !== null && !Number.isInteger(parent)) ||
      typeof archived !== "string" ||
      (start !== null && !Number.isInteger(start)) ||
      (blocked !== null && !Number.isInteger(blocked))
    )
      throw Error(invalid);
    page.tasks.push({
      id,
      project,
      version,
      rank,
      title,
      status,
      priority,
      due,
      owner,
      creator,
      parent,
      archived,
      manual: 0,
      details: { start, blocked },
    });
  }
  delete page.schedule;
}

// A drawer opened from a URL can add its task and prerequisite outside
// the board's cursors. Drop those extras when returning to the board.
export function returnToBoard(s: any, scope: string) {
  const { focusOnly, ...board } = s;
  return {
    ...board,
    scope,
    tasks: focusOnly.size
      ? s.tasks.filter((t) => !focusOnly.has(t.id))
      : s.tasks,
  };
}

// The list is ordered by rank and id. Editing an existing row or changing
// its status can keep that page, unless the task leaves My tasks, a parent
// needs new child counts, or a recurring task adds another row.
export function staysOnPage(s: any, result: Result) {
  if (
    !s.listing ||
    !/^(list|mine):/.test(s.scope) ||
    result.changed?.length !== 1
  )
    return false;
  const next = result.changed[0];
  const previous = s.tasks.find((t) => t.id === next.id);
  return (
    previous &&
    !previous.archived &&
    !next.archived &&
    previous.project === next.project &&
    previous.rank === next.rank &&
    !previous.parent &&
    !next.parent &&
    (!s.scope.startsWith("mine:") || next.owner === s.me.id)
  );
}

export function merge(s: any, result: Result) {
  const replaceTasks = result.changed.length > 0 || result.ordered;
  const tasks = new Map<number, Task>(
    replaceTasks ? s.tasks.map((t) => [t.id, t]) : [],
  );
  let board = s.board ? { ...s.board } : null;
  let listing = s.listing;
  let focusOnly = s.focusOnly;
  if (board && result.project) {
    // A confirmed Team edit can add an empty stage or remove an unused one.
    // Surviving lanes retain all downloaded cards and their cursors.
    const stages = result.project.details.stages;
    board = Object.fromEntries(
      workflowStages(Array.isArray(stages) ? stages : []).map((stage) => [
        stage,
        Object.hasOwn(board, stage) ? board[stage] : { total: 0, next: null },
      ]),
    );
  }
  if (board && result.ordered) {
    // Reordering invalidates every cursor in this lane. Keep other lanes
    // and their loaded pages intact, and resume here from the new cursor.
    const { tasks: rows, total, next } = result.ordered;
    const stage = rows[0].status;
    for (const [id, task] of tasks)
      if (!task.archived && task.status === stage) tasks.delete(id);
    for (const row of rows) tasks.set(row.id, row);
    board[stage] = { total, next };
  }
  for (const next of result.changed) {
    const old = tasks.get(next.id);
    // A deep-linked card may be beyond the first cursor in its old lane.
    // After a move it belongs in the destination just like any visible card.
    if (focusOnly?.has(next.id) && old?.status !== next.status) {
      if (focusOnly === s.focusOnly) focusOnly = new Set(focusOnly);
      focusOnly.delete(next.id);
    }
    if (listing && old && !result.refill) {
      const delta =
        Number(next.status === "Done") - Number(old.status === "Done");
      if (delta) listing = { ...listing, done: listing.done + delta };
    }
    if (board) {
      if (old && !old.archived)
        board[old.status] = {
          ...board[old.status],
          total: board[old.status].total - 1,
        };
      if (!next.archived)
        board[next.status] = {
          ...board[next.status],
          total: board[next.status].total + 1,
        };
    }
    tasks.set(next.id, next);
  }
  const events = [...(result.events || []), ...s.events]
    .sort((a, b) => b.id - a.id)
    .slice(0, 200);
  return {
    ...s,
    focusOnly,
    ...(result.ordered?.children && {
      children: { ...s.children, ...result.ordered.children },
    }),
    board,
    listing,
    ...(result.project && {
      projects: s.projects.map((p) =>
        p.id === result.project.id ? result.project : p,
      ),
    }),
    ...(result.membership && {
      members: [
        ...s.members.filter(
          (m) =>
            m.project !== result.membership.project ||
            m.user !== result.membership.user,
        ),
        result.membership,
      ],
    }),
    tasks:
      result.refill?.tasks ??
      (replaceTasks ? [...tasks.values()].sort(order) : s.tasks),
    ...(result.refill && {
      listing: result.refill.listing,
      children: result.refill.children,
    }),
    revision: result.revision,
    // Other local writes do not invalidate an open discussion. Full
    // snapshots from another client always use their own revision.
    discussionRevision: result.events?.some(
      (e) => e.action === "Comment" || e.action === "Mention",
    )
      ? result.revision
      : (s.discussionRevision ?? s.revision),
    events,
  };
}
export function LaneCards({
  items,
  card,
  more,
  rows = false,
  overscan = 3,
  height = { vh: 65, max: 900 },
  paging = null,
}) {
  const [loading, setLoading] = React.useState(false);
  const load = async () => {
    if (!more || loading) return;
    setLoading(true);
    try {
      await more();
    } finally {
      setLoading(false);
    }
  };
  const button = more && (
    <button disabled={loading} onClick={load}>
      {loading ? "Loading…" : "Load more"}
    </button>
  );
  if (items.length <= (rows ? 50 : 12))
    return (
      <>
        {items.map((item) => card(item))}
        {button}
      </>
    );
  return (
    <VirtualRows {...{ items, card, rows, height, load, button, paging, overscan }} />
  );
}

// Jumping to the bottom of a long list should not download every
// intervening page. One query per visible window, including overscan.
function WindowedRows({ visible, range, paging, items, draw }) {
  const offset = (index: number) => index - (index % paging.size);
  const pages = Array.from(
    new Set<number>(visible.map((row) => offset(row.index))),
  );
  const queries = useQueries({
    queries: pages.filter(Boolean).map((start) => ({
      queryKey: [...paging.key, start],
      queryFn: ({ signal }): Promise<Schema["Page"]> =>
        paging.read(start, signal),
      staleTime: 30000,
    })),
  });
  const responses = new Map(
    pages.filter(Boolean).map((start, i) => [start, queries[i]]),
  );
  // Overscan includes rows outside the scroller. A retry there would
  // scroll the list away from the requested item when it receives focus.
  // Put a prompt in the visible portion of each unavailable page.
  if (!range) return null;
  const atEnd = range.endIndex === paging.total - 1;
  const target = atEnd
    ? range.endIndex
    : Math.floor((range.startIndex + range.endIndex) / 2);
  return visible.map((row) => {
    const start = offset(row.index);
    if (!start) return draw(row, items[row.index]);
    const result = responses.get(start);
    const t = result.data?.tasks[row.index - start];
    if (t && !result.isError) return draw(row, t);
    const firstMissing =
      start + (result.isError ? 0 : (result.data?.tasks.length ?? 0));
    const show =
      row.index >= range.startIndex &&
      row.index <= range.endIndex &&
      row.index ===
        Math.max(firstMissing, Math.min(target, start + paging.size - 1));
    return draw(
      row,
      null,
      <div style={{ height: 56 }}>
        {show &&
          (result.isError || result.data ? (
            <button
              style={{ display: "block", height: "100%", width: "100%" }}
              onClick={() =>
                result.isError && (result.error as any)?.status !== 409
                  ? result.refetch()
                  : paging.refresh()
              }
            >
              Retry loading {paging.label || "timeline"}
            </button>
          ) : (
            <span role="status">Loading {paging.label || "dates"}…</span>
          ))}
      </div>,
    );
  });
}

function VirtualRows({ items, card, rows, height, load, button, paging, overscan }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const getItemKey = React.useCallback((i: number) => items[i].id, [items]);
  // Render a first viewport without waiting for an empty scroller to mount.
  // The virtualizer measures the actual box on mount and on every resize.
  const [initialRect] = React.useState(() => ({
    width: 0,
    height: Math.min((window.innerHeight * height.vh) / 100, height.max),
  }));
  const v = useVirtualizer({
    initialRect,
    count: paging?.total ?? items.length,
    getScrollElement: () => ref.current,
    estimateSize: () => (rows ? 56 : 145),
    overscan,
    ...(paging ? { anchorTo: "end" as const } : { getItemKey }),
  });
  const visible = v.getVirtualItems();
  const draw = (row, item, fallback = null) => (
    <div
      key={String(row.key)}
      ref={v.measureElement}
      data-index={row.index}
      style={{
        position: "absolute",
        top: 0,
        width: "100%",
        paddingBottom: rows ? 0 : 10,
        transform: "translateY(" + row.start + "px)",
      }}
    >
      {item ? card(item) : fallback}
    </div>
  );
  return (
    <div
      ref={ref}
      style={{
        height: `min(${height.vh}vh, ${height.max}px)`,
        overflowY: "auto",
        overflowAnchor: "none",
      }}
      onScroll={(e) => {
        const x = e.currentTarget;
        if (x.scrollHeight - x.scrollTop - x.clientHeight < 200) void load();
      }}
    >
      <div style={{ height: v.getTotalSize(), position: "relative" }}>
        {paging && paging.total > paging.size ? (
          <WindowedRows range={v.range} {...{ visible, paging, items, draw }} />
        ) : (
          visible.map((row) => draw(row, items[row.index]))
        )}
      </div>
      {button}
    </div>
  );
}
export class Boundary extends React.Component<
  React.PropsWithChildren,
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <main role="alert">
        Karya couldn't display this view.{" "}
        <button onClick={() => location.reload()}>Reload</button>
      </main>
    ) : (
      this.props.children
    );
  }
}
