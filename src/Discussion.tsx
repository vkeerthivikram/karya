import { useEffect, useMemo, useState } from "react";

import { Paperclip, MessageSquare, Archive, Copy, Trash2 } from "lucide-react";
function encode(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(Error("Cannot read file"));
    reader.readAsDataURL(file);
  });
}
export default function Discussion({
  api,
  t,
  s,
  act,
  user,
  edit,
  reference,
  busy,
}) {
  const [rows, set] = useState<any[]>(t.notes ?? []),
    [message, err] = useState(""),
    [reply, respond] = useState(0),
    [uploading, wait] = useState(false);
  const commentBodies = useMemo(() => {
    const bodies = new Map<number, string>();
    for (const row of rows) bodies.set(row.id, row.body);
    return bodies;
  }, [rows]);
  useEffect(() => {
    if (t.notes) {
      set(t.notes);
      return;
    }
    let live = true;
    api("notes/" + t.id)
      .then((x) => {
        if (live) set((prev) => (!prev.length && !x.length ? prev : x));
      })
      .catch((e) => {
        if (live) err(e.message);
      });
    return () => {
      live = false;
    };
  }, [t.id, t.notes, s.discussionRevision ?? s.revision]);
  async function submit(e) {
    e.preventDefault();
    const form = e.currentTarget,
      data = new FormData(form),
      file = data.get("attachment") as File;
    if (file.size > 1048576) {
      err("Choose a file under 1 MiB.");
      return;
    }
    wait(true);
    err("");
    try {
      const ok = await act(
        "comment",
        {
          ...reference,
          body: data.get("body"),
          user: Number(data.get("user")),
          reply,
          filename: file.name,
          file: file.size ? await encode(file) : "",
        },
        false,
      );
      if (ok) {
        form.reset();
        respond(0);
      }
    } catch (ex) {
      err(ex.message);
    } finally {
      wait(false);
    }
  }
  async function download(row) {
    try {
      const resp = await fetch("/api/files/" + row.id, {
        headers: { "X-Karya": "1" },
      });
      if (!resp.ok) throw Error("Attachment unavailable");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await resp.blob());
      a.download = row.filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    } catch (e) {
      err(e.message);
    }
  }
  return (
    <div className="discussion">
      <h3>
        <MessageSquare />
        Discussion · {rows.length}
      </h3>
      <form onSubmit={submit}>
        {reply > 0 && (
          <button type="button" onClick={() => respond(0)}>
            Replying to comment {reply} ×
          </button>
        )}
        <textarea
          aria-label="Comment"
          name="body"
          placeholder="Write a comment…"
          maxLength={4000}
        />
        <div className="inlineActions">
          <select aria-label="Mention teammate" name="user">
            <option value={0}>@ Mention</option>
            {s.members
              .filter((m) => m.active && m.project === t.project)
              .map((m) => (
                <option key={m.user} value={m.user}>
                  {user(m.user)}
                </option>
              ))}
          </select>
          <button className="primary" disabled={busy || uploading}>
            Post comment
          </button>
        </div>
        <label className="upload">
          <Paperclip />
          Attach up to 1 MiB
          <input
            type="file"
            name="attachment"
            accept=".pdf,.txt,.csv,.png,.jpg,.jpeg,.webp"
          />
        </label>
      </form>
      {message && <p role="alert">{message}</p>}
      {rows.map((row) => (
        <div className="note" key={row.id}>
          <b>{user(row.author)}</b>{" "}
          <small>{new Date(row.at * 1000).toLocaleString()}</small>
          {row.reply && (
            <blockquote>
              {commentBodies.get(row.reply) || "Comment " + row.reply}
            </blockquote>
          )}
          <p>{row.body}</p>
          {row.filename && (
            <button onClick={() => download(row)}>
              <Paperclip />
              {row.filename}
            </button>
          )}
          <button onClick={() => respond(row.id)}>Reply</button>
        </div>
      ))}
      <div className="inlineActions taskActions">
        <button onClick={() => act("duplicate", reference)} disabled={busy}>
          <Copy />
          Duplicate
        </button>
        {edit && (
          <>
            <button onClick={() => act("archive", reference)} disabled={busy}>
              <Archive />
              Archive
            </button>
            <button
              onClick={() =>
                confirm(
                  "Move this task to Trash? You can restore it in Archive.",
                ) && act("trash", reference)
              }
              disabled={busy}
            >
              <Trash2 />
              Delete
            </button>
          </>
        )}
      </div>
    </div>
  );
}
