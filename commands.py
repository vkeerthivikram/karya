"""Board reads and atomic command receipts."""

import hashlib
from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import (
    JSON,
    Integer,
    String,
    bindparam,
    case,
    func,
    literal,
    select,
    tuple_,
    event,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, aggregate_order_by
from sqlalchemy import BigInteger, column, table
from sqlalchemy.orm import Session as OrmSession, aliased
from models import Member, Project, Task, Event, CommandReceipt, now
from collaboration import ACTIVE_TASK, require, active_member, stages
from contracts import Activity, ContextRow, ScheduleRow, TaskView

SIZE = 32

# PostgreSQL maintains one row per project/stage in the task transaction.
# Owner-filtered reads and the SQLite test backend still count matching tasks.
_STAGES = table(
    "task_stage_totals",
    column("project", Integer),
    column("status", String),
    column("total", BigInteger),
)


def project_totals(*, project=None, projects=None):
    stage = _STAGES.c
    return select(
        func.coalesce(func.sum(stage.total), 0).cast(BigInteger).label("total"),
        func.coalesce(func.sum(stage.total).filter(stage.status == "Done"), 0)
        .cast(BigInteger)
        .label("done"),
    ).where(
        stage.project == project if projects is None else stage.project.in_(projects)
    )


_TASK_VIEW = TypeAdapter(TaskView)
_EVENT_VIEW = TypeAdapter(Activity)


def task_data(t):
    if isinstance(t, Task):
        t = {name: getattr(t, name) for name in TaskView.__annotations__}
    return _TASK_VIEW.validate_python(t)


def event_data(e):
    if isinstance(e, Event):
        e = {name: getattr(e, name) for name in Activity.__annotations__}
    return _EVENT_VIEW.validate_python(e)


def child_progress(rows, projects):
    # Count only this page's children. A subtask can have a different
    # assignee from its parent even on My tasks.
    return (
        select(
            Task.parent,
            func.count().label("subtasks"),
            func.count().filter(Task.status == "Done").label("completed"),
        )
        .where(projects, ACTIVE_TASK, Task.parent.in_(select(rows.c.id)))
        .group_by(Task.parent)
        .subquery()
    )


# Keep ordinary drawers instant, but defer long descriptions to the
# authorized focus read. A complete board still needs its template bodies.
_PREVIEW = [
    case(
        (func.length(Task.body) <= 1024, Task.body),
        (Task.details["template"].as_boolean(), Task.body),
    ).label("body")
    if name == "body"
    else getattr(Task, name)
    for name in TaskView.__annotations__
]


def _with_progress(query, projects):
    rows = query.cte()
    children = child_progress(rows, projects)
    return select(rows, children.c.subtasks, children.c.completed).outerjoin(
        children, children.c.parent == rows.c.id
    )


def _lane_page(query):
    return _with_progress(query, Task.project == bindparam("pid")).order_by(
        "rank", "id"
    )


def _lane_result(cards, total, cursor):
    result = {"total": total, "tasks": cards, "next": cursor}
    children = {
        row["id"]: (row["subtasks"], row["completed"])
        for row in cards
        if row["subtasks"]
    }
    if children:
        result["children"] = children
    return result


_IN_LANE = (
    Task.project == bindparam("pid"),
    Task.status == bindparam("stage"),
    ACTIVE_TASK,
)
_MOVING = Task.id == bindparam("moving")
# Sort the moved row at the anchor's exact (rank, id), breaking only that
# tie. Other ties keep their id order. Include all live rows when numbering
# but avoid writing unchanged ranks, even in a very large lane.
_POSITIONS = (
    select(
        Task.id,
        (
            func.row_number().over(
                order_by=(
                    case((_MOVING, bindparam("pivot_rank")), else_=Task.rank),
                    case((_MOVING, bindparam("pivot_id")), else_=Task.id),
                    case((_MOVING, bindparam("side")), else_=0),
                )
            )
            - 1
        ).label("place"),
    )
    .where(*_IN_LANE)
    .cte()
)
_REORDER = (
    update(Task.__table__)
    .where(Task.id == _POSITIONS.c.id, _MOVING | (Task.rank != _POSITIONS.c.place))
    .values(
        rank=_POSITIONS.c.place,
        version=case((_MOVING, Task.version + 1), else_=Task.version),
    )
)
_ORDERED = (
    select(*(getattr(Task, k) for k in TaskView.__annotations__))
    .where(*_IN_LANE)
    .order_by(Task.rank, Task.id)
)
_PREVIEW_LANE = select(*_PREVIEW).where(*_IN_LANE).order_by(Task.rank, Task.id)
_LANE_TOTAL = select(func.max(Task.rank) + 1).where(*_IN_LANE).scalar_subquery()
_FIRST_PAGE = _lane_page(
    _PREVIEW_LANE.add_columns(_LANE_TOTAL.label("total")).limit(SIZE)
)


def reorder(s, task, anchor, after, scoped):
    params = dict(
        pid=task.project,
        stage=task.status,
        moving=task.id,
        pivot_rank=anchor.rank,
        pivot_id=anchor.id,
        side=1 if after else -1,
    )
    s.execute(_REORDER, params)
    if not scoped:
        # Full-index clients have always received the entire reordered lane.
        rows = s.execute(_ORDERED, params).mappings()
        s.info["changes"]["tasks"].update((row["id"], row) for row in rows)
        return None
    rows = s.execute(_FIRST_PAGE, params).mappings().all()
    total = rows[0]["total"]
    last = rows[-1]
    cursor = f"{last['rank']}.{last['id']}" if total > SIZE else None
    return _lane_result(rows, total, cursor)


def row_group(query):
    # PostgreSQL can return independent result sets in one round trip without
    # multiplying rows in a join. Only the query shape is reused across calls.
    rows = query.subquery()
    return select(func.json_agg(rows.table_valued(), type_=JSON)).scalar_subquery()


_LANE_ACCESS = (
    select(Project.details)
    .join(Member, Member.project == Project.id)
    .where(
        Project.id == bindparam("pid"),
        Member.user == bindparam("uid"),
        Member.active.is_(True),
    )
)
_AFTER = _lane_page(
    _PREVIEW_LANE.where(
        tuple_(Task.rank, Task.id) > tuple_(bindparam("rank"), bindparam("tid"))
    ).limit(SIZE + 1)
)
_STAGE_COUNT = (
    select(_STAGES.c.total)
    .where(
        _STAGES.c.project == bindparam("pid"), _STAGES.c.status == bindparam("stage")
    )
    .scalar_subquery()
)
_NEXT_LANE = _LANE_ACCESS.add_columns(
    _STAGE_COUNT.label("total"), row_group(_AFTER).label("cards")
)
_COUNT_LANE = _LANE_ACCESS.add_columns(
    select(func.count())
    .select_from(Task)
    .where(*_IN_LANE)
    .scalar_subquery()
    .label("total")
)


def lane(s, pid, uid, status, after):
    # Keep access, cursor and count in the same PostgreSQL snapshot, even
    # if the cursor is past the last card. Read only one extra row for next.
    rank, tid = -(2**31), 0
    if after:
        try:
            rank, tid = map(int, after.split("."))
            if not (0 <= rank < 2**31 and 0 < tid < 2**31):
                raise ValueError
        except ValueError:
            require(active_member(s, pid, uid))
            raise HTTPException(422, "Invalid cursor") from None
    params = dict(pid=pid, uid=uid, stage=status, rank=rank, tid=tid)
    pg = s.bind.dialect.name == "postgresql"
    page = s.execute(_NEXT_LANE if pg else _COUNT_LANE, params).one_or_none()
    require(page and status in stages(page))
    cards = (page.cards or []) if pg else s.execute(_AFTER, params).mappings().all()
    cursor = None
    if len(cards) > SIZE:
        last = cards[SIZE - 1]
        cursor = f"{last['rank']}.{last['id']}"
    return _lane_result(cards[:SIZE], page.total or 0, cursor)


def _board_query(pid):
    # Read stage totals and use the project/stage/rank index for each page.
    counts = (
        select(_STAGES.c.status, _STAGES.c.total)
        .where(_STAGES.c.project == pid, _STAGES.c.total > 0)
        .subquery()
    )
    cards = (
        select(*_PREVIEW)
        .where(Task.project == pid, ACTIVE_TASK, Task.status == counts.c.status)
        .order_by(Task.rank, Task.id)
        .limit(SIZE)
        .lateral()
    )
    return (
        select(cards, counts.c.total)
        .select_from(counts.join(cards, true()))
        .order_by(cards.c.status, cards.c.rank, cards.c.id)
    )


def _ranked_board():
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
        .filter_by(project=bindparam("pid"), archived="")
        .subquery()
    )
    return (
        select(*_PREVIEW, ranked.c.total)
        .join(ranked, Task.id == ranked.c.id)
        .where(ranked.c.position <= SIZE)
        .order_by(Task.status, Task.rank, Task.id)
    )


def _child_totals(pid):
    return (
        select(
            Task.parent,
            func.count().label("total"),
            func.count().filter(Task.status == "Done").label("done"),
        )
        .where(Task.project == pid, Task.parent.isnot(None), ACTIVE_TASK)
        .group_by(Task.parent)
    )


def board_columns(pid, focus=None):
    cards = _board_query(pid).cte("board_cards")
    parents = select(cards.c.id)
    if focus is not None:
        parents = parents.union_all(select(focus))
    return (
        row_group(
            select(cards).order_by(cards.c.status, cards.c.rank, cards.c.id)
        ).label("cards"),
        row_group(_child_totals(pid).where(Task.parent.in_(parents))).label(
            "child_counts"
        ),
    )


_CHILD_TOTALS = _child_totals(bindparam("pid"))
_RANKED_BOARD = _ranked_board()


def board(s, p, focused=None, *, workspace):
    # Only the first cards and an optional deep link are visible. Later
    # pages (including a reordered lane) bring their own exact child counts.
    params = {"pid": p.id, "focus": focused.id if focused else 0}
    if "cards" in workspace:
        cards, counts = workspace["cards"], workspace["child_counts"]
    else:
        cards = [dict(row) for row in s.execute(_RANKED_BOARD, params).mappings()]
        ids = [params["focus"], *(card["id"] for card in cards)]
        counts = s.execute(_CHILD_TOTALS.where(Task.parent.in_(ids)), params).mappings()
    children = {r["parent"]: (r["total"], r["done"]) for r in counts or ()}
    lanes = {name: {"total": 0, "tasks": [], "next": None} for name in stages(p)}
    for card in cards or ():
        if focused and card["id"] == focused.id and card["body"] is None:
            card["body"] = focused.body
        page = lanes[card["status"]]
        page["total"] = card.pop("total")
        page["tasks"].append(card)
        if page["total"] > SIZE and len(page["tasks"]) == SIZE:
            page["next"] = f"{card['rank']}.{card['id']}"
    return lanes, children


def page_children(rows):
    return {row.id: (row.subtasks, row.completed) for row in rows if row.subtasks}


def _list_query(mine, *, summarized=False):
    ids = bindparam("projects", expanding=True)
    requested = bindparam("requested", type_=BigInteger)
    filters = [Task.project.in_(ids), ACTIVE_TASK]
    if mine:
        filters.append(Task.owner == bindparam("owner"))
    totals = (
        project_totals(projects=ids).cte()
        if summarized
        else (
            select(
                func.count().label("total"),
                func.count().filter(Task.status == "Done").label("done"),
            )
            .where(*filters)
            .cte()
        )
    )
    size = 50
    page = case(
        (totals.c.total == 0, 1),
        (totals.c.total > (requested - 1) * size, requested),
        else_=(totals.c.total - 1) // size + 1,
    )
    rows = (
        select(*_PREVIEW)
        .where(*filters)
        .order_by(Task.rank, Task.id)
        .offset(select((page - 1) * size).scalar_subquery())
        .limit(size)
        .cte()
    )
    children = child_progress(rows, Task.project.in_(ids))
    return (
        select(
            totals, page.label("page"), rows, children.c.subtasks, children.c.completed
        )
        .select_from(
            totals.outerjoin(rows, true()).outerjoin(
                children, children.c.parent == rows.c.id
            )
        )
        .order_by(rows.c.rank, rows.c.id)
    )


_LIST = {mine: _list_query(mine) for mine in (False, True)}
_PROJECT_LIST = _list_query(False, summarized=True)


def list_page(s, ids, requested, *, owner=None):
    """Read a clamped page, progress, and subtask counts from the same snapshot."""
    query = (
        _PROJECT_LIST
        if owner is None and s.bind.dialect.name == "postgresql"
        else _LIST[owner is not None]
    )
    rows = s.execute(
        query,
        {
            "projects": ids,
            "requested": requested,
            "owner": owner,
        },
    ).all()
    first = rows[0]
    data = {
        "listing": {"page": first.page, "total": first.total, "done": first.done},
        "tasks": [],
    }
    if first.total:
        data["tasks"] = [dict(zip(TaskView.__annotations__, row[3:-2])) for row in rows]
        data["children"] = page_children(rows)
    return data


SCHEDULE_ROWS = select(
    *(
        Task.details[field].as_integer().label(field)
        if field in ("start", "blocked")
        else getattr(Task, field)
        for field in ScheduleRow._fields
    )
).order_by(Task.id)


def schedule_page(s, ids, after):
    # Dates and analytics only use two details fields. Keep the keyset
    # pagination and authorization of the catalog without copying descriptions,
    # labels, or custom field text into the browser.
    size = 5000
    query = SCHEDULE_ROWS.where(Task.project.in_(ids), Task.id > after).limit(size + 1)
    rows = [tuple(row) for row in s.execute(query)]
    return {
        "tasks": [],
        "schedule": rows[:size],
        "more": rows[size - 1][0] if len(rows) > size else None,
    }


_CONTEXT_SIZE = 5000
_CONTEXT = (
    select(*(getattr(Task, key) for key in ContextRow._fields))
    .join(Project, Project.id == Task.project)
    .join(Member, Member.project == Task.project)
    .where(
        Task.project == bindparam("pid"),
        ACTIVE_TASK,
        Project.details["archived"].as_boolean().is_not(True),
        Member.user == bindparam("uid"),
        Member.active.is_(True),
        Task.id > bindparam("after"),
    )
    .order_by(Task.id)
    .limit(_CONTEXT_SIZE + 1)
)


def context_page(s, pid, uid, after=0):
    # Read scalar columns directly on the same connection. The visibility
    # listener still scopes the query, including every continuation page.
    s.flush()
    rows = [
        tuple(r)
        for r in s.connection().execute(
            _CONTEXT, {"pid": pid, "uid": uid, "after": after}
        )
    ]
    return {
        "tasks": [],
        "context": rows[:_CONTEXT_SIZE],
        "more": rows[_CONTEXT_SIZE - 1][0] if len(rows) > _CONTEXT_SIZE else None,
    }


WINDOW_SIZE = 128


def archive_query(access=None):
    archived = (
        Task.project == bindparam("pid"),
        Task.archived != literal("", literal_execute=True),
    )
    keys = (
        select(Task.id)
        .where(*archived)
        .order_by(Task.rank, Task.id)
        .limit(WINDOW_SIZE)
        .offset(bindparam("offset", type_=Integer))
        .cte()
    )
    rows = SCHEDULE_ROWS.order_by(None).join(keys, keys.c.id == Task.id).subquery()
    if access is None:
        access = (
            select(
                func.count().label("total"),
                func.count().filter(Task.status == "Done").label("done"),
            )
            .where(*archived)
            .subquery()
        )
    return (
        select(rows, access)
        .select_from(access.outerjoin(rows, true()))
        .order_by(rows.c.rank, rows.c.id)
    )


_ARCHIVE = archive_query()


def archive(s, pid, offset=0, *, continuation=None, uid=None, version=None):
    query = _ARCHIVE if continuation is None else continuation
    rows = s.execute(query, {"pid": pid, "offset": offset, "uid": uid}).all()
    require(rows)
    if continuation is not None:
        require(
            not rows[0].closed and (rows[0].current_revision or 0) == version,
            "Archive changed. Refresh to continue.",
            409,
        )
    data = {
        "tasks": [],
        "schedule": [
            tuple(row[: len(ScheduleRow._fields)]) for row in rows if row.id is not None
        ],
    }
    if not offset:
        data["archive"] = dict(total=rows[0].total, done=rows[0].done, size=WINDOW_SIZE)
    return data


def timeline_query(first, *, summarized=False, access=None, pid=None):
    if pid is None:
        pid = bindparam("pid")
    project = Task.project == pid
    # Sort/skip narrow keys before looking up details. A jump to the bottom
    # must not extract JSON fields for every intervening row.
    wanted = (
        select(Task.id)
        .where(project, ACTIVE_TASK)
        .order_by(Task.due, Task.rank, Task.id)
        .limit(WINDOW_SIZE)
        .offset(bindparam("offset", type_=Integer))
        .cte()
    )
    rows = SCHEDULE_ROWS.order_by(None).join(wanted, wanted.c.id == Task.id).cte()
    children = child_progress(rows, project)
    source = rows.outerjoin(children, children.c.parent == rows.c.id)
    query = select(rows, children.c.subtasks, children.c.completed)
    if first:
        # Keep the two extremes independent so each can use its own index.
        start = Task.details[
            literal("start", type_=JSON.JSONStrIndexType(), literal_execute=True)
        ].as_integer()
        earliest = (
            select(func.min(start))
            .where(project, ACTIVE_TASK, start > literal(0, literal_execute=True))
            .correlate(None)
        )
        latest = select(func.max(Task.due)).where(project, ACTIVE_TASK).correlate(None)
        totals = (
            project_totals(project=pid)
            if summarized
            else select(
                func.count().label("total"),
                func.count().filter(Task.status == "Done").label("done"),
            ).where(project, ACTIVE_TASK)
        )
        bounds = totals.add_columns(
            earliest.scalar_subquery().label("earliest"),
            latest.scalar_subquery().label("latest"),
        ).subquery()
        query = query.add_columns(bounds)
        source = bounds.outerjoin(source, true())
    elif access is not None:
        # A continuation is only valid for a live, authorized project at
        # the original revision. Return that check even for an empty page.
        query = query.add_columns(access)
        source = access.outerjoin(source, true())
    return query.select_from(source).order_by(rows.c.due, rows.c.rank, rows.c.id)


_TIMELINE = {first: timeline_query(first) for first in (False, True)}


def timeline_window(pid):
    # Aggregate exactly the same ordered rows as a standalone Timeline page.
    # The outer join preserves the project totals for an empty project.
    page = timeline_query(True, summarized=True, pid=pid).order_by(None).subquery().c
    card = func.json_build_array(*(page[k] for k in ScheduleRow._fields))
    ordered = aggregate_order_by(card, page.due, page.rank, page.id)
    return select(
        func.json_agg(ordered, type_=JSON)
        .filter(page.id.is_not(None))
        .label("schedule"),
        func.json_object_agg(
            page.id, func.json_build_array(page.subtasks, page.completed), type_=JSON
        )
        .filter(page.subtasks > 0)
        .label("children"),
        func.max(page.total).label("total"),
        func.max(page.done).label("done"),
        func.least(func.min(page.due), func.min(page.earliest)).label("first_due"),
        func.max(page.latest).label("last_due"),
    ).subquery()


def timeline(
    s, pid, offset=0, *, continuation=None, uid=None, version=None, workspace=None
):
    if workspace is not None and "schedule" in workspace:
        return dict(
            tasks=[],
            schedule=workspace["schedule"] or [],
            children=workspace["children"] or {},
            timeline=dict(
                total=workspace["total"],
                done=workspace["done"],
                size=WINDOW_SIZE,
                first=workspace["first_due"],
                last=workspace["last_due"],
            ),
        )
    query = continuation if continuation is not None else _TIMELINE[offset == 0]
    rows = s.execute(query, {"pid": pid, "offset": offset, "uid": uid}).all()
    if continuation is not None:
        require(rows)
        require(
            not rows[0].closed and (rows[0].current_revision or 0) == version,
            "Timeline changed. Refresh to continue.",
            409,
        )
    data = {
        "tasks": [],
        "schedule": [
            tuple(row[: len(ScheduleRow._fields)]) for row in rows if row.id is not None
        ],
        "children": page_children(rows),
    }
    if not offset:
        first = rows[0]
        # A start cannot follow its deadline. The first row has the minimum
        # due date, including tasks without an explicit start.
        earliest = min(first.due, first.earliest) if first.earliest else first.due
        data["timeline"] = dict(
            total=first.total,
            done=first.done,
            first=earliest,
            last=first.latest,
            size=WINDOW_SIZE,
        )
    return data


def _narrow_catalog(query, filters, postgres):
    """Narrow a project read without changing the browser's literal matches."""
    from urllib.parse import parse_qs
    from sqlalchemy import LargeBinary, cast, or_

    require(len(filters) <= 2048, "Invalid project filter", 422)
    try:
        fields = parse_qs(
            filters, strict_parsing=True, max_num_fields=3, errors="strict"
        )
    except ValueError:
        raise HTTPException(422, "Invalid project filter") from None
    require(
        fields.keys() <= {"q", "owner", "priority"}
        and all(
            len(values) == 1 and "\x00" not in values[0] for values in fields.values()
        ),
        "Invalid project filter",
        422,
    )
    if "owner" in fields:
        uid = fields["owner"][0]
        require(
            uid.isascii()
            and uid.isdecimal()
            and len(uid) <= 10
            and 0 < int(uid) < 2**31,
            "Invalid owner",
            422,
        )
        query = query.where(Task.owner == int(uid))
    if "priority" in fields:
        query = query.where(Task.priority == fields["priority"][0])
    if "q" in fields:
        text = (
            func.coalesce(Task.title, "null")
            + " #"
            + cast(Task.id, String)
            + " "
            + func.coalesce(Task.details["labels"].as_string(), "")
            + " "
            + func.coalesce(Task.details["custom"].as_string(), "")
        )
        # SQL and JS case conversion differ for some Unicode characters.
        # Keep those candidates for the existing JS predicate. Never
        # interpret user input as a wildcard or regular expression.
        term = fields["q"][0]
        contains = func.strpos if postgres else func.instr
        # Literal #IDs are unchanged by lower(). Keep looking in the
        # title, labels and custom fields as well as the actual ID.
        if term.startswith("#") and term.isascii() and term[1:].isdigit():
            return query.where(contains(text, term) > 0)
        if postgres:
            match = contains(func.lower(text.collate("C")), term) > 0
            length = func.octet_length(text)
        else:
            match = contains(func.lower(text), term) > 0
            length = func.length(cast(text, LargeBinary))
        query = query.where(or_(match, length != func.length(text)))
    return query


FULL_PAGE_SIZE = 150


def full_window(ids):
    rows = (
        select(*(getattr(Task, k) for k in TaskView.__annotations__))
        .where(Task.project.in_(ids), Task.id > 0)
        .order_by(Task.id)
        .limit(FULL_PAGE_SIZE + 1)
    )
    return row_group(rows).label("full_rows")


def page_result(rows, size=FULL_PAGE_SIZE):
    return {
        "tasks": rows[:size],
        "more": rows[size - 1]["id"] if len(rows) > size else None,
    }


def task_page(
    s,
    ids,
    after,
    compact=False,
    *,
    batch=False,
    archived_only=False,
    linked=None,
    filters="",
):
    size = (2000 if batch else 500) if compact else FULL_PAGE_SIZE
    columns = {name: getattr(Task, name) for name in TaskView.__annotations__}
    if compact:
        # Only templates need a description in the index.
        del columns["manual"], columns["wake"]
        if filters:
            del columns["body"]
        else:
            columns["body"] = case(
                (Task.details["template"].as_boolean(), Task.body)
            ).label("body")
    query = (
        select(*columns.values())
        .where(Task.project.in_(ids), Task.id > after)
        .order_by(Task.id)
        .limit(size + 1)
    )
    if filters:
        query = _narrow_catalog(query, filters, s.bind.dialect.name == "postgresql")
        if not archived_only:
            query = query.where(ACTIVE_TASK)
    if archived_only:
        query = query.where(Task.archived != "")
    if linked is not None:
        query = query.where(Task.id.in_(linked), Task.archived == "")
    # FastAPI validates plain dicts directly, avoiding per-field ORM lookups.
    progress = {}
    if filters and not archived_only:
        # A matching parent may have children that don't match the search.
        query = _with_progress(query, Task.project.in_(ids)).order_by("id")
        values = s.execute(query).all()
        progress["children"] = page_children(values[:size])
    else:
        values = s.execute(query)
    rows = [dict(zip(columns, row)) for row in values]
    return {**progress, **page_result(rows, size)}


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


# Bind each column once rather than compiling hundreds of value placeholders.
# An explicit ordinal preserves the activity sequence, independent of lock order.
_ACTIVITY_ROWS = (
    func.unnest(
        bindparam("tids", type_=ARRAY(Integer)),
        bindparam("recipients", type_=ARRAY(Integer)),
        bindparam("actions", type_=ARRAY(String)),
    )
    .table_valued("task", "recipient", "action", with_ordinality="ordinal")
    .render_derived()
)
_ACTIVITY = Event.__table__.insert().returning(
    *(getattr(Event, k) for k in Activity.__annotations__)
)
# SQLAlchemy's client defaults are not populated reliably for two INSERTs
# in a single statement. Bind the event time and initial state explicitly.
_LOGGED = bindparam("logged", type_=Integer)
_BATCH_ACTIVITY = _ACTIVITY.from_select(
    ["project", "actor", "task", "recipient", "action", "at", "state"],
    select(
        bindparam("pid", type_=Integer),
        bindparam("uid", type_=Integer),
        _ACTIVITY_ROWS.c.task,
        _ACTIVITY_ROWS.c.recipient,
        _ACTIVITY_ROWS.c.action,
        _LOGGED,
        literal(""),
    ).order_by(_ACTIVITY_ROWS.c.ordinal),
    include_defaults=False,
)


_ONE_ACTIVITY = _ACTIVITY.values(
    project=bindparam("pid"),
    actor=bindparam("uid"),
    task=bindparam("tid"),
    recipient=bindparam("notify"),
    action=bindparam("activity"),
    at=_LOGGED,
    state="",
)
# A retry receipt and the final event(s) have no ordering dependency. Use
# one PostgreSQL command, after task IDs and any preceding events are known.
# Receipts only contain the minimal result, never a project or task snapshot.
_RECEIPT = (
    CommandReceipt.__table__.insert()
    .values(
        actor=bindparam("uid"),
        key=bindparam("operation_key"),
        fingerprint=bindparam("request_hash"),
        result=bindparam("outcome"),
        at=_LOGGED,
    )
    .cte()
)
_WITH_RECEIPT = {
    stmt: stmt.add_cte(_RECEIPT) for stmt in (_ONE_ACTIVITY, _BATCH_ACTIVITY)
}


# A single status change already holds the row lock. Tie its activity to
# UPDATE RETURNING so a missing row cannot produce a successful receipt.
_MOVED = (
    Task.__table__.update()
    .where(
        Task.id == bindparam("tid"),
        Task.project == bindparam("pid"),
        Task.version == bindparam("previous_version"),
    )
    .values(
        status=bindparam("new_status"),
        version=bindparam("new_version"),
        wake=bindparam("new_wake"),
    )
    .returning(Task.id)
    .cte()
)
_MOVE_AND_LOG = _WITH_RECEIPT[_ONE_ACTIVITY].values(
    task=select(_MOVED.c.id).scalar_subquery()
)


def _record_activity(s, pid, uid, entries, receipt, outcome, move=None):
    params = {"pid": pid, "uid": uid, "logged": now()}
    if len(entries) == 1:
        statement = _ONE_ACTIVITY
        tid, notify, action = entries[0]
        params.update(tid=tid, notify=notify, activity=action)
    elif s.bind.dialect.name == "postgresql":
        statement = _BATCH_ACTIVITY
        tids, recipients, actions = zip(*entries)
        params.update(
            tids=list(tids), recipients=list(recipients), actions=list(actions)
        )
    else:
        statement = _ACTIVITY
        params = [
            dict(project=pid, actor=uid, task=tid, recipient=recipient, action=action)
            for tid, recipient, action in entries
        ]
    if receipt:
        statement = _WITH_RECEIPT[statement]
        params.update(
            operation_key=receipt.key, request_hash=receipt.fingerprint, outcome=outcome
        )
    if move is not None:
        from sqlalchemy.orm.attributes import set_committed_value

        params.update(
            new_status=move.status,
            previous_version=move.version - 1,
            new_version=move.version,
            new_wake=move.wake,
        )
        # Use the session's current transaction without an ORM autoflush.
        row = s.connection().execute(_MOVE_AND_LOG, params).mappings().one()
        require(row["task"] == move.id, "Task changed. Refresh first.", 409)
        for field in ("status", "version", "wake"):
            set_committed_value(move, field, getattr(move, field))
        changes = s.info["changes"]
        changes["tasks"][move.id] = move
        changes["events"][row["id"]] = row
        return
    rows = s.execute(statement, params)
    if changes := s.info.get("changes"):
        for row in sorted(rows.mappings(), key=lambda item: item["id"]):
            changes["events"][row["id"]] = row
    else:
        rows.close()


# A sixtieth event is enough to reject a new write. A large bulk operation
# can put many more events than that in the one-minute window.
_RATE = select(
    select(Event.id)
    .where(Event.actor == bindparam("uid"), Event.at > bindparam("since"))
    .limit(1)
    .offset(59)
    .exists()
    .label("limited")
).subquery()
_CHECK = select(_RATE)
_KEYED_CHECK = select(_RATE, CommandReceipt).outerjoin_from(
    _RATE,
    CommandReceipt,
    (CommandReceipt.actor == bindparam("uid"))
    & (CommandReceipt.key == bindparam("key")),
)


# Once the actor lock has been acquired, rate checking and the receipt
# lookup share a snapshot with the project row lock. A replay or rejected
# request never waits for the project. The merge base is still read AFTER
# this statement, so it sees any writer we waited for.
_LOCKED_PROJECT = aliased(
    Project,
    (
        select(Project)
        .where(
            Project.id == bindparam("pid"),
            CommandReceipt.actor.is_(None),
            _RATE.c.limited.is_(False),
        )
        .correlate(CommandReceipt, _RATE)
        .with_for_update(key_share=True, of=Project)
        .lateral()
    ),
)
_KEYED_PROJECT = _KEYED_CHECK.add_columns(_LOCKED_PROJECT).outerjoin_from(
    _RATE, _LOCKED_PROJECT, true()
)


def begin_command(s, u, key, op, d):
    postgres = s.bind.dialect.name == "postgresql"
    if postgres:
        from sqlalchemy import text

        # Acquire separately so the receipt query gets a fresh snapshot after
        # any concurrent request for the same actor commits.
        s.execute(text("SELECT pg_advisory_xact_lock(338,:uid)"), {"uid": u.id})
    keyed = key and op not in ("ai", "test-provider", "settings")
    query = _KEYED_CHECK if keyed else _CHECK
    locked = (
        postgres
        and keyed
        and d.project
        and op not in ("project", "profile", "read", "role")
    )
    if locked:
        query = _KEYED_PROJECT
    row = s.execute(
        query, {"uid": u.id, "key": key, "since": now() - 60, "pid": d.project}
    ).one()
    if keyed:
        fingerprint = hashlib.sha256(
            (op + "|" + d.model_dump_json()).encode()
        ).hexdigest()
        record = row.CommandReceipt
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
            return {**record.result, "replayed": True}, None
        s.info["receipt"] = CommandReceipt(actor=u.id, key=key, fingerprint=fingerprint)
    if row.limited:
        raise HTTPException(429, "Too many changes. Try again in a minute.")
    project = row[-1] if locked else None
    require(not locked or project)
    return None, project


def finish(s, result, *, activity=None, status_task=None):
    record = s.info.pop("receipt", None)
    if record and (not activity or s.bind.dialect.name != "postgresql"):
        record.result = dict(result)
        s.add(record)
        record = None
    # A recurring completion also inserts an occurrence and an event.
    # Keep their flush order, and preserve the event-only no-op case.
    if record and status_task is not None and status_task in s.dirty and not s.new:
        _record_activity(s, *activity, record, result, status_task)
    else:
        s.flush()
        if activity:
            _record_activity(s, *activity, record, result)
    changes = s.info.pop("changes", None)
    if changes:
        events = [event_data(e) for e in changes["events"].values()]
        result = dict(
            result,
            base=changes["base"],
            revision=max([changes["base"], *changes["events"]]),
            events=events,
            changed=[task_data(t) for t in changes["tasks"].values()],
        )
    s.commit()
    return result
