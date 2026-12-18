"""Board reads and atomic command receipts."""

import hashlib
from fastapi import HTTPException
from sqlalchemy import case, func, select, tuple_, event, true
from sqlalchemy.orm import Session as OrmSession
from models import Task, Event, CommandReceipt, now
from collaboration import require, active_member, stages
from contracts import Activity, TaskView

SIZE = 32


def task_data(t):
    return TaskView.model_validate(t, from_attributes=True).model_dump()


def lane(s, pid, status, total, after=None):
    q = s.query(Task).filter_by(project=pid, status=status, archived="")
    if after:
        try:
            rank, tid = map(int, after.split("."))
            if not (0 <= rank < 2**31 and 0 < tid < 2**31):
                raise ValueError
        except ValueError:
            raise HTTPException(422, "Invalid cursor")
        q = q.filter(tuple_(Task.rank, Task.id) > tuple_(rank, tid))
    rows = q.order_by(Task.rank, Task.id).limit(SIZE + 1).all() if total else []
    data = [task_data(t) for t in rows[:SIZE]]
    return {
        "total": total,
        "tasks": data,
        "next": f"{rows[SIZE - 1].rank}.{rows[SIZE - 1].id}"
        if len(rows) > SIZE
        else None,
    }


def board(s, p):
    if s.bind.dialect.name == "postgresql":
        # Count once, then use the project/stage/rank index for each bounded page.
        counts = (
            select(Task.status, func.count().label("total"))
            .filter_by(project=p.id, archived="")
            .group_by(Task.status)
            .subquery()
        )
        cards = (
            select(*(getattr(Task, field) for field in TaskView.model_fields))
            .filter_by(project=p.id, archived="")
            .where(Task.status == counts.c.status)
            .order_by(Task.rank, Task.id)
            .limit(SIZE)
            .lateral()
        )
        query = (
            select(cards, counts.c.total)
            .select_from(counts.join(cards, true()))
            .order_by(cards.c.status, cards.c.rank, cards.c.id)
        )
    else:
        query = ranked_board(p)
    lanes = {name: {"total": 0, "tasks": [], "next": None} for name in stages(p)}
    for row in s.execute(query):
        total = row.total
        page = lanes[row.status]
        page["total"] = total
        page["tasks"].append(dict(zip(TaskView.model_fields, row)))
        if total > SIZE and len(page["tasks"]) == SIZE:
            page["next"] = f"{row.rank}.{row.id}"
    return lanes


def ranked_board(p):
    # Rank only the narrow index columns. Fetch details for the first page
    # of each stage, with totals and cursors from the same database snapshot.
    ranked = (
        select(
            Task.id,
            func.row_number()
            .over(partition_by=Task.status, order_by=(Task.rank, Task.id))
            .label("position"),
            func.count().over(partition_by=Task.status).label("total"),
        )
        .filter_by(project=p.id, archived="")
        .subquery()
    )
    return (
        select(
            *(getattr(Task, field) for field in TaskView.model_fields), ranked.c.total
        )
        .join(ranked, Task.id == ranked.c.id)
        .where(ranked.c.position <= SIZE)
        .order_by(Task.status, Task.rank, Task.id)
    )


def task_page(s, ids, after, compact=False, *, batch=False):
    size = (2000 if batch else 500) if compact else 150
    columns = {name: getattr(Task, name) for name in TaskView.model_fields}
    if compact:
        # Only templates need a description in the index.
        del columns["manual"], columns["wake"]
        columns["body"] = case(
            (Task.details["template"].as_boolean(), Task.body)
        ).label("body")
    query = (
        select(*columns.values())
        .where(Task.project.in_(ids), Task.id > after)
        .order_by(Task.id)
        .limit(size + 1)
    )
    # FastAPI validates plain dicts directly, avoiding per-field ORM lookups.
    rows = [dict(zip(columns, row)) for row in s.execute(query)]
    return {
        "tasks": rows[:size],
        "more": rows[size - 1]["id"] if len(rows) > size else None,
    }


@event.listens_for(OrmSession, "after_flush")
def capture_changes(s, ctx):
    changes = s.info.get("changes")
    if changes is None:
        return
    for row in s.new.union(s.dirty):
        if isinstance(row, Task):
            changes["tasks"][row.id] = row
        if isinstance(row, Event):
            changes["events"][row.id] = row


def begin_command(s, u, key, op, d, revision):
    if s.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        s.execute(text("SELECT pg_advisory_xact_lock(338,:uid)"), {"uid": u.id})
    if key and op not in ("ai", "test-provider", "settings"):
        fingerprint = hashlib.sha256(
            (op + "|" + d.model_dump_json()).encode()
        ).hexdigest()
        record = s.get(CommandReceipt, (u.id, key))
        if record:
            require(
                record.fingerprint == fingerprint,
                "This operation key was already used for a different request",
                409,
            )
            if d.project and op not in (
                "project",
                "profile",
                "read",
                "role",
                "handover",
                "approve",
            ):
                require(active_member(s, d.project, u.id))
            return {**record.result, "replayed": True}
        s.info["receipt"] = CommandReceipt(actor=u.id, key=key, fingerprint=fingerprint)
    if (
        s.query(Event.id).filter(Event.actor == u.id, Event.at > now() - 60).count()
        >= 60
    ):
        raise HTTPException(429, "Too many changes. Try again in a minute.")
    if op in (
        "create",
        "edit",
        "status",
        "archive",
        "restore",
        "trash",
        "duplicate",
        "manual",
        "plan",
        "comment",
        "bulk",
        "detach",
        "order",
    ):
        s.info["changes"] = {"base": revision(s, u), "tasks": {}, "events": {}}


def finish(s, result):
    record = s.info.pop("receipt", None)
    if record:
        record.result = dict(result)
        s.add(record)
    s.flush()
    changes = s.info.pop("changes", None)
    if changes:
        events = [
            Activity.model_validate(e, from_attributes=True).model_dump()
            for e in changes["events"].values()
        ]
        result = dict(
            result,
            base=changes["base"],
            revision=max([changes["base"], *changes["events"]]),
            events=events,
            changed=[task_data(t) for t in changes["tasks"].values()],
        )
    s.commit()
    return result


def child_totals(s, pid):
    rows = (
        s.query(Task.parent, func.count(), func.count().filter(Task.status == "Done"))
        .filter(Task.project == pid, Task.parent.isnot(None), Task.archived == "")
        .group_by(Task.parent)
    )
    return {parent: (total, done) for parent, total, done in rows}
