import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { Schema } from "./client";
import { Search, Folder, List, CornerDownLeft } from "lucide-react";

const searchTerm = (query: string) =>
  query
    .trim()
    .toLowerCase()
    .replace(/^#(?=\d)/, "k-");

export function QuickOpen({
  pages,
  projects,
  tasks,
  api,
  userId,
  revision,
  closedProjects,
  nav,
  openTask,
  close,
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const term = searchTerm(query);
  const [requested, request] = useState<string | null>(null);
  const [enter, setEnter] = useState(false);
  const remote = !tasks;
  useEffect(() => {
    if (!remote || requested === term) return;
    const timer = setTimeout(() => request(term), 80);
    return () => clearTimeout(timer);
  }, [remote, term, requested]);
  const matches = useQuery<Schema["QuickHit"][]>({
    queryKey: ["quick", userId, revision, term],
    enabled: remote && requested === term,
    staleTime: 30000,
    queryFn: ({ signal }) =>
      api("quick", { query: term }, true, "", "index", { signal }),
  });
  const waiting = remote && matches.isPending;
  const items = useMemo(() => {
    const includes = (title, info) =>
      !term || (title + " " + info).toLowerCase().includes(term);
    const results = [];
    const limit = 60;
    for (const [name, Icon] of pages) {
      const title = name === "All dates" ? "Calendar" : name;
      if (includes(title, "Workspace"))
        results.push({ Icon, title, info: "Workspace", run: () => nav(name) });
      if (results.length === limit) return results;
    }
    const names = new Map();
    for (const p of projects) {
      names.set(p.id, p.name);
      if (includes(p.name, "Project"))
        results.push({
          Icon: Folder,
          title: p.name,
          info: "Project",
          run: () => nav("Board", p.id),
        });
      if (results.length === limit) return results;
    }
    for (const t of tasks ?? matches.data ?? []) {
      if (t.archived || !names.has(t.project) || closedProjects.has(t.project))
        continue;
      const info = "K-" + t.id + " · " + names.get(t.project);
      if (includes(t.title, info))
        results.push({
          Icon: List,
          title: t.title,
          info,
          run: () => openTask(t),
        });
      if (results.length === limit) break;
    }
    return results;
  }, [
    term,
    pages,
    projects,
    tasks,
    matches.data,
    closedProjects,
    nav,
    openTask,
  ]);
  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    el.querySelector("input").focus();
    return () => el.close();
  }, []);
  useEffect(() => {
    dialog.current
      .querySelector("[aria-selected=true]")
      ?.scrollIntoView({ block: "nearest" });
  }, [index, query]);
  function choose(item) {
    if (item) {
      close();
      item.run();
    }
  }
  // A fast Enter should work even when the matching row isn't on this
  // page. A later keystroke or closing the dialog cancels that intent.
  useEffect(() => {
    if (enter && !waiting) {
      setEnter(false);
      choose(items[index]);
    }
  }, [enter, waiting, items, index]);
  return (
    <dialog
      ref={dialog}
      className="quick"
      aria-label="Quick open"
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close();
      }}
    >
      <div>
        <div className="quickSearch">
          <Search />
          <input
            role="combobox"
            aria-label="Search workspace"
            aria-expanded="true"
            aria-controls="results"
            aria-activedescendant={items[index] ? "hit-" + index : undefined}
            placeholder="Title, K-123, project or page…"
            value={query}
            onChange={(e) => {
              setEnter(false);
              // Pasted titles and IDs are already complete queries.
              if (Math.abs(e.target.value.length - query.length) > 1)
                request(searchTerm(e.target.value));
              setQuery(e.target.value);
              setIndex(0);
            }}
            onKeyDown={(e) => {
              if (e.nativeEvent.isComposing) return;
              if (e.key === "Enter") {
                e.preventDefault();
                if (!items[index] && waiting) {
                  request(term);
                  setEnter(true);
                } else choose(items[index]);
              }
              if (items.length && ["ArrowUp", "ArrowDown"].includes(e.key)) {
                e.preventDefault();
                setIndex(
                  (index + (e.key === "ArrowDown" ? 1 : -1) + items.length) %
                    items.length,
                );
              }
            }}
          />
          <button onClick={close}>Esc</button>
        </div>
        <div role="listbox" id="results" aria-label="Matches">
          {items.map(({ Icon, title, info }, i) => (
            <button
              key={i}
              tabIndex={-1}
              id={"hit-" + i}
              role="option"
              aria-selected={i === index}
              onClick={() => choose(items[i])}
            >
              <Icon />
              <span>{title}</span>
              <small>{info}</small>
              {i === index && <CornerDownLeft />}
            </button>
          ))}
        </div>
        {waiting && <p role="status">Searching tasks…</p>}
        {remote && matches.isError && (
          <button onClick={() => matches.refetch()}>Retry task search</button>
        )}
        {!items.length && !waiting && !(remote && matches.isError) && (
          <p role="status">No matches. Try a task ID or a shorter name.</p>
        )}
        <div className="quickHint">
          <span role="status">{waiting ? "" : items.length + " shown"}</span>
          <span>
            <kbd>↑</kbd> <kbd>↓</kbd> Move · <kbd>Enter</kbd> Open
          </span>
        </div>
      </div>
    </dialog>
  );
}
