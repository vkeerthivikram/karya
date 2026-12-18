import { useEffect, useMemo, useRef, useState } from "react";
import { Search, Folder, CircleCheck, CornerDownLeft } from "lucide-react";

export function QuickOpen({
  pages,
  projects,
  tasks,
  closedProjects,
  nav,
  openTask,
  close,
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const items = useMemo(() => {
    const term = query
      .trim()
      .toLowerCase()
      .replace(/^#(?=\d)/, "k-");
    const matches = (title, info) =>
      !term || (title + " " + info).toLowerCase().includes(term);
    const results = [];
    const limit = 60;
    for (const [name, Icon] of pages) {
      const title = name === "All dates" ? "Calendar" : name;
      if (matches(title, "Workspace"))
        results.push({ Icon, title, info: "Workspace", run: () => nav(name) });
      if (results.length === limit) return results;
    }
    const names = new Map();
    for (const p of projects) {
      names.set(p.id, p.name);
      if (matches(p.name, "Project"))
        results.push({
          Icon: Folder,
          title: p.name,
          info: "Project",
          run: () => nav("Board", p.id),
        });
      if (results.length === limit) return results;
    }
    for (const t of tasks) {
      if (t.archived || closedProjects.has(t.project)) continue;
      const info = "K-" + t.id + " · " + names.get(t.project);
      if (matches(t.title, info))
        results.push({
          Icon: CircleCheck,
          title: t.title,
          info,
          run: () => openTask(t),
        });
      if (results.length === limit) break;
    }
    return results;
  }, [query, pages, projects, tasks, closedProjects, nav, openTask]);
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
            placeholder="Find tasks, projects or pages…"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setIndex(0);
            }}
            onKeyDown={(e) => {
              if (e.nativeEvent.isComposing) return;
              if (e.key === "Enter") {
                e.preventDefault();
                choose(items[index]);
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
        {!items.length && (
          <p role="status">No matches. Try a task ID or a shorter name.</p>
        )}
        <div className="quickHint">
          Use the arrow keys to move and Enter to open.
        </div>
      </div>
    </dialog>
  );
}
