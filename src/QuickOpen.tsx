import { useEffect, useRef, useState } from "react";
import { Search, Folder, CircleCheck, CornerDownLeft } from "lucide-react";

export function QuickOpen({ pages, projects, tasks, nav, openTask, close }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const names = new Map(projects.map((p) => [p.id, p.name]));
  const term = query.trim().toLowerCase();
  const items = [
    ...pages.map(([name, Icon]) => ({
      Icon,
      title: name === "All dates" ? "Calendar" : name,
      info: "Workspace",
      run: () => nav(name),
    })),
    ...projects.map((p) => ({
      Icon: Folder,
      title: p.name,
      info: "Project",
      run: () => nav("Board", p.id),
    })),
    ...tasks.map((t) => ({
      Icon: CircleCheck,
      title: t.title,
      info: "K-" + t.id + " · " + names.get(t.project),
      run: () => openTask(t),
    })),
  ]
    .filter((item) =>
      (item.title + " " + item.info)
        .toLowerCase()
        .includes(term.replace(/^#(?=\d)/, "k-")),
    )
    .slice(0, 60);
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
