"""Bounded initial reads for deadlines, calendars and workload reports."""

from sqlalchemy import (
    BigInteger,
    Integer,
    bindparam,
    case,
    func,
    literal,
    select,
    true,
    union,
)
from sqlalchemy.dialects.postgresql import ARRAY

import collaboration as work
import commands
from contracts import ScheduleRow
from models import Member, Project, Task, now

SIZE = commands.WINDOW_SIZE
# Unlike a timeline, a calendar can have 42 visible windows at once.
# Keep the first 64 in each cell, enough for a full unvirtualized day.
DAY_SIZE = 64
_PROJECTS = bindparam("projects", expanding=True)
_VISIBLE = (Task.project.in_(_PROJECTS), work.ACTIVE_TASK)
_AT = bindparam("at", type_=BigInteger)


def boundaries(raw, days):
    # The browser supplies local midnights, including 23/25 hour days.
    # Only bound integers enter SQL. Missing or malformed ranges are errors.
    fields = raw.split(",")
    work.require(
        len(fields) == days + 1
        and all(
            len(item) <= 12
            and item.removeprefix("-").isascii()
            and item.removeprefix("-").isdigit()
            for item in fields
        ),
        "Invalid date range",
        422,
    )
    values = list(map(int, fields))
    work.require(
        all(a < b for a, b in zip(values, values[1:])), "Invalid date range", 422
    )
    return values


def _bucket(due, days, postgres):
    if postgres:
        return (
            func.width_bucket(
                due.cast(BigInteger), bindparam("bounds", type_=ARRAY(BigInteger))
            )
            - 1
        )
    return case(*((due < bindparam(f"end{i}"), i) for i in range(days)))


def _groups(groups):
    # Reuse the same CTEs and snapshot for the summary and its first pages.
    return select(*(commands.row_group(q).label(name) for name, q in groups.items()))


def _read(s, queries, params, bounds):
    params.update(bounds=bounds, low=bounds[0], high=bounds[-1])
    if s.bind.dialect.name == "postgresql":
        result = s.execute(queries[True], params).mappings().one()
        return {name: values or [] for name, values in result.items()}
    params.update({f"end{i}": v for i, v in enumerate(bounds[1:])})
    return {
        name: s.execute(query, params).mappings().all()
        for name, query in queries[False].items()
    }


def _progress(postgres):
    if postgres:
        return commands.project_totals(projects=_PROJECTS)
    return select(
        func.count().label("total"),
        func.count().filter(Task.status == "Done").label("done"),
    ).where(*_VISIBLE)


def _cards(wanted, projects=_PROJECTS):
    # A parent may have children on another day or outside this window.
    children = commands.child_progress(wanted, Task.project.in_(projects))
    return (
        commands.SCHEDULE_ROWS.order_by(None)
        .join(wanted, wanted.c.id == Task.id)
        .outerjoin(children, children.c.parent == Task.id)
        .add_columns(children.c.subtasks, children.c.completed)
    )


def _overview(postgres, selected=False):
    pending = (
        select(Task.id, Task.project, Task.rank, Task.owner, Task.due, Task.status)
        .where(*_VISIBLE, Task.status != "Done")
        .cte()
    )
    # Selecting a day scopes progress, risks and workloads. The seven-day
    # selector and the signed-in user's total still cover all open tasks.
    all_open = pending.c
    day = _bucket(all_open.due, 7, postgres).label("day")
    week = (
        select(day, all_open.owner, func.count().label("n"))
        .where(
            all_open.due >= bindparam("low", type_=BigInteger),
            all_open.due < bindparam("high", type_=BigInteger),
        )
        .group_by(day, all_open.owner)
    )
    if selected:
        pending = (
            select(pending)
            .where(
                all_open.due >= bindparam("day_low", type_=BigInteger),
                all_open.due < bindparam("day_high", type_=BigInteger),
            )
            .cte()
        )
    p = pending.c
    overdue = p.due < _AT
    owners = (
        select(p.owner, func.count().label("n"))
        .where(p.owner.is_not(None))
        .group_by(p.owner)
    )
    blockers = select(Task.id).where(
        *_VISIBLE, work.HAS_BLOCKER, work.BLOCKED.in_(select(p.id))
    )
    # The risk list, waiting count and personal window share the same ids.
    if postgres:
        blockers = select(blockers.cte("blocked_tasks").c.id)
    risks = select(p.id, p.rank).where((p.due < _AT + 86400) | p.id.in_(blockers)).cte()
    risk_ids = select(risks.c.id).order_by(risks.c.rank, risks.c.id).limit(8).cte()
    mine = p.owner == bindparam("uid")
    waiting = mine & p.id.in_(blockers)
    # Include personal deadlines even when an earlier team deadline fills
    # the shared window. The drill-down reads the rest on demand.
    totals = select(
        func.count().filter(waiting).label("waiting_count"),
        func.count().filter(mine & (p.status == "To do")).label("my_todo"),
        func.count().filter(mine & overdue).label("my_overdue"),
        func.count().filter(p.status == "To do").label("todo"),
        func.count().filter(overdue).label("overdue"),
        # Counts change even if nobody edits a task. Cover the next risk
        # or overdue boundary, including tasks beyond the first window.
        (
            func.min(
                case(
                    (p.due >= _AT + 86400, p.due - 86400),
                    (p.due >= _AT, p.due),
                )
            ).cast(BigInteger)
            + 1
        ).label("next_change"),
        select(func.count()).select_from(risks).scalar_subquery().label("risk_count"),
    )

    def first(condition, size=SIZE):
        page = (
            select(p.id)
            .where(condition)
            .order_by(p.due, p.rank, p.id)
            .limit(size)
            .subquery()
        )
        return select(page.c.id)

    # Include recent event links so Dashboard -> Inbox still needs no read.
    linked = select(Task.id).where(
        *_VISIBLE, Task.id.in_(bindparam("linked", expanding=True))
    )
    waiting_ids = first(waiting, 4).cte()
    wanted = union(
        first(overdue), first(~overdue), select(risk_ids), linked,
        first(mine, 6), first(mine & ~overdue, 4), select(waiting_ids),
    ).cte()
    if selected:
        projects = select(
            p.project, func.count().label("total"), literal(0).label("done"),
            literal(0).label("my_done"),
        ).group_by(p.project)
    else:
        projects = select(
            Task.project, func.count().label("total"),
            func.count().filter(Task.status == "Done").label("done"),
            func.count().filter(
                (Task.status == "Done") & (Task.owner == bindparam("uid"))
            ).label("my_done"),
        ).where(*_VISIBLE).group_by(Task.project)
    progress = (
        select(
            func.count(p.id).label("total"),
            literal(0).label("done"),
            select(func.count())
            .where(all_open.owner == bindparam("uid"))
            .scalar_subquery()
            .label("mine"),
        )
        if selected
        else _progress(postgres)
    )
    groups = dict(
        progress=progress,
        counts=totals,
        owners=owners,
        projects=projects,
        waiting=select(waiting_ids),
        week=week,
        risks=select(risk_ids),
        cards=_cards(wanted),
    )
    return _groups(groups) if postgres else groups


def _calendar(postgres):
    # Rank the narrow keys first. The large text fields are read only for
    # the visible prefix of each of the 42 days in the calendar grid.
    day = _bucket(Task.due, 42, postgres).label("day")
    ranked = (
        select(
            Task.id,
            day,
            func.row_number()
            .over(partition_by=day, order_by=(Task.rank, Task.id))
            .label("position"),
        )
        .where(
            *_VISIBLE,
            Task.due >= bindparam("low", type_=BigInteger),
            Task.due < bindparam("high", type_=BigInteger),
        )
        .cte()
    )
    counts = select(ranked.c.day, func.count().label("n")).group_by(ranked.c.day)
    wanted = select(ranked.c.id).where(ranked.c.position <= DAY_SIZE).cte()
    groups = dict(progress=_progress(postgres), days=counts, cards=_cards(wanted))
    return _groups(groups) if postgres else groups


_OVERVIEW = {pg: _overview(pg) for pg in (False, True)}
_DAY = {pg: _overview(pg, True) for pg in (False, True)}
_CALENDAR = {pg: _calendar(pg) for pg in (False, True)}


def _days(rows, size):
    counts = [0] * size
    for row in rows:
        counts[row["day"]] += row["n"]
    return counts


def initial(s, projects, dates, periods, events, *, day=None, uid=None):
    bounds = boundaries(periods, 42 if dates else 7)
    at = now()
    params = dict(
        projects=projects, uid=uid, at=at, linked={e["task"] for e in events if e["task"]}
    )
    if day:
        params.update(day_low=day[0], day_high=day[1])
    data = _read(s, _CALENDAR if dates else _DAY if day else _OVERVIEW, params, bounds)
    result = {
        "tasks": [],
        "schedule": [
            tuple(row[name] for name in ScheduleRow._fields) for row in data["cards"]
        ],
        "children": {
            row["id"]: (row["subtasks"], row["completed"])
            for row in data["cards"]
            if row["subtasks"]
        },
    }
    progress = dict(size=DAY_SIZE if dates else SIZE, **data["progress"][0])
    if dates:
        result["calendar"] = dict(
            **progress, bounds=bounds, days=_days(data["days"], 42)
        )
    else:
        if day:
            progress["day"] = day
        deadlines = {}
        for row in data["week"]:
            deadlines.setdefault(row["owner"], [0] * 7)[row["day"]] = row["n"]
        result["overview"] = dict(
            deadlines=deadlines,
            project_progress={r["project"]: (r["total"], r["done"]) for r in data["projects"]},
            my_done=sum(r["my_done"] for r in data["projects"]),
            waiting=[r["id"] for r in data["waiting"]],
            **progress,
            **data["counts"][0],
            at=at,
            assigned={r["owner"]: r["n"] for r in data["owners"]},
            risks=[r["id"] for r in data["risks"]],
            week=_days(data["week"], 7),
        )
    return result


def continuation_query(revision, dates):
    pid = bindparam("pid", type_=Integer)
    projects = (
        select(Member.project)
        .join(Project, Member.project == Project.id)
        .where(
            Member.user == bindparam("uid"),
            Member.active.is_(True),
            (pid == 0) | (Project.id == pid),
            Project.details["archived"].as_boolean().is_not(True),
        )
        .cte()
    )
    access = (
        select(revision.scalar_subquery().label("current_revision"))
        .where((pid == 0) | select(projects).exists())
        .subquery()
    )
    wanted = select(Task.id).where(
        Task.project.in_(select(projects)),
        work.ACTIVE_TASK,
        Task.due >= bindparam("low", type_=BigInteger),
        Task.due < bindparam("high", type_=BigInteger),
    )
    if not dates:
        wanted = wanted.where(Task.status != "Done").order_by(Task.due)
    keys = (
        wanted.order_by(Task.rank, Task.id)
        .offset(bindparam("offset"))
        .limit(DAY_SIZE if dates else SIZE)
        .cte()
    )
    rows = _cards(keys, select(projects)).subquery()
    query = select(rows, access).select_from(access.outerjoin(rows, true()))
    if not dates:
        query = query.order_by(rows.c.due)
    return query.order_by(rows.c.rank, rows.c.id)


def continuation(s, query, uid, pid, offset, version, low, high, *, dates):
    size = DAY_SIZE if dates else SIZE
    work.require(
        0 <= pid < 2**31
        and 0 < offset < 2**31
        and offset % size == 0
        and -(10**12) <= low < high <= 10**12,
        "Invalid date window",
        422,
    )
    rows = s.execute(
        query, dict(uid=uid, pid=pid, offset=offset, low=low, high=high)
    ).all()
    work.require(rows)
    work.require(
        (rows[0].current_revision or 0) == version,
        "Dates changed. Refresh to continue.",
        409,
    )
    return {
        "tasks": [],
        "schedule": [
            tuple(row[: len(ScheduleRow._fields)]) for row in rows if row.id is not None
        ],
        "children": commands.page_children(rows),
    }
