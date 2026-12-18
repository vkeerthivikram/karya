import React from "react";
import { QueryClient } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import * as z from "zod/mini";
import type { components } from "./api.generated";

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
const task = z.looseObject({
  id: z.number(),
  project: z.number(),
  version: z.number(),
  status: z.string(),
  rank: z.number(),
});
const lane = z.looseObject({
  tasks: z.array(task),
  next: z.nullable(z.string()),
  total: z.number(),
});
const workspace = z.looseObject({
  me: z.looseObject({ role: z.string() }),
  tasks: z.array(task),
  revision: z.number(),
  projects: z.array(z.unknown()),
  board: z.optional(z.record(z.string(), lane)),
});
const ack = z.looseObject({
  id: z.optional(z.nullable(z.number())),
  ok: z.optional(z.boolean()),
  count: z.optional(z.number()),
  changed: z.optional(z.array(task)),
  revision: z.optional(z.number()),
  base: z.optional(z.number()),
});
export function validate(path: string, x: any) {
  const schema =
    path === "state" && x?.me?.role !== "pending"
      ? workspace
      : path.startsWith("boards/")
        ? lane
        : path.startsWith("tasks?")
          ? z.object({ tasks: z.array(task) })
          : path.startsWith("tasks/")
            ? task
            : path.startsWith("do/")
              ? ack
              : null;
  if (path === "do/ai" || path === "do/test-provider") {
    if (typeof x?.answer !== "string")
      throw Error("Invalid provider response.");
  } else if (
    path.startsWith("do/") &&
    !(x && "id" in x) &&
    !Number.isInteger(x?.count) &&
    x?.ok !== true
  )
    throw Error("Unexpected save response. Retry to confirm.");
  if (schema && !schema.safeParse(x).success)
    throw Error("Unexpected response. Refresh to reconnect.");
}
export function scopeFor(loc: { pathname: string; search: string }) {
  if (loc.pathname === "/projects" || loc.pathname === "/settings")
    return "summary";
  const match = /^\/projects\/(\d+)\/([^/]+)$/.exec(loc.pathname);
  return match
    ? (match[2] === "board" && !loc.search ? "board:" : "index:") + match[1]
    : "index";
}
export const order = (a: Task, b: Task) => a.rank - b.rank || a.id - b.id;
export function merge(s: any, result: Result) {
  const tasks = new Map<number, Task>(s.tasks.map((t) => [t.id, t]));
  const board = s.board ? { ...s.board } : null;
  for (const next of result.changed) {
    const old = tasks.get(next.id);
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
    board,
    tasks: [...tasks.values()].sort(order),
    revision: result.revision,
    events,
  };
}
export function LaneCards({
  items,
  card,
  more,
  rows = false,
  height = "min(65vh, 900px)",
}) {
  const ref = React.useRef<HTMLDivElement>(null);
  const v = useVirtualizer({
    count: items.length,
    getScrollElement: () => ref.current,
    estimateSize: () => (rows ? 56 : 145),
    overscan: 3,
    getItemKey: (i) => items[i].id,
    enabled: items.length > (rows ? 50 : 12),
  });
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
        {items.map(card)}
        {button}
      </>
    );
  return (
    <div
      ref={ref}
      style={{
        height,
        overflowY: "auto",
        overflowAnchor: "none",
      }}
      onScroll={(e) => {
        const x = e.currentTarget;
        if (x.scrollHeight - x.scrollTop - x.clientHeight < 200) void load();
      }}
    >
      <div style={{ height: v.getTotalSize(), position: "relative" }}>
        {v.getVirtualItems().map((row) => (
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
            {card(items[row.index])}
          </div>
        ))}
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
