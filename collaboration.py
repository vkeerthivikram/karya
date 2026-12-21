"""Project-scoped collaboration and lifecycle rules."""

import base64, binascii, re
from fastapi import HTTPException
from sqlalchemy import (
    JSON,
    Integer,
    any_,
    bindparam,
    func,
    literal,
    select,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, array
from models import Completion, User, Member, Project, Task, Note, Event, now
from contracts import TaskView


def require(test, message="Access denied", status=403):
    if not test:
        raise HTTPException(status, message)


def conflict(test, message):
    require(test, message, 409)


def active_member(s, pid, uid):
    m = s.get(Member, (pid, uid))
    return m and m.active and s.get(User, uid).role in ("member", "manager", "admin")


def accessible(s, pid, uid):
    require(active_member(s, pid, uid))
    return s.get(Project, pid)


# Keep the fixed predicates visible to PostgreSQL even on a prepared plan.
# Only task/project identifiers are parameters. SQLite needs a JSON path for
# the same lookup, which JSONStrIndexType renders for that dialect.
ACTIVE_TASK = Task.archived == literal("", literal_execute=True)
BLOCKED = Task.details[
    literal("blocked", type_=JSON.JSONStrIndexType(), literal_execute=True)
].as_integer()
_LIVE_PROJECT = (Task.project == bindparam("pid"), ACTIVE_TASK)
_HAS_CHILDREN = (
    select(Task.id)
    .where(*_LIVE_PROJECT, Task.parent == bindparam("root_id"))
    .correlate(None)
    .exists()
)
HAS_BLOCKER = BLOCKED != literal(0, literal_execute=True)
_EDGES = (
    select(
        Task.id.label("source"), BLOCKED.label("target"), literal(False).label("child")
    )
    .where(*_LIVE_PROJECT, HAS_BLOCKER)
    .union_all(
        select(Task.parent, Task.id, literal(True)).where(
            *_LIVE_PROJECT, Task.parent.is_not(None)
        )
    )
).subquery()
_ROOT = (
    select(
        Task.id.label("dependency"),
        Task.status,
        (HAS_BLOCKER | _HAS_CHILDREN).label("linked"),
    )
    .where(*_LIVE_PROJECT, Task.id == bindparam("root_id"))
    .cte()
)
_LINKS = select(_EDGES).where(select(1).where(_ROOT.c.linked).exists()).cte()
_PREREQUISITE = select(_LINKS, _ROOT.c.status, _ROOT.c.linked).select_from(
    _ROOT.outerjoin(_LINKS, true())
)


def _packed_links(with_root):
    # Keep each pair together. Two integer arrays avoid a SQLAlchemy row
    # and a copy of the prerequisite's status for every edge in a chain.
    def edges(source, target, predicate):
        query = select(func.array_agg(array([source, target]))).where(
            *_LIVE_PROJECT, predicate
        )
        if with_root:
            # A one-time filter skips both scans for a leaf prerequisite.
            query = query.where(select(_ROOT.c.linked).scalar_subquery())
        return query.scalar_subquery()

    links = select(
        edges(Task.id, BLOCKED, HAS_BLOCKER).label("blockers"),
        edges(Task.parent, Task.id, Task.parent.is_not(None)).label("children"),
    )
    return links.add_columns(_ROOT) if with_root else links


_PACKED = {root: _packed_links(root) for root in (False, True)}
PREREQUISITE = _PACKED[True].subquery()


def dependency_edges(s, pid, tid=None):
    params = {"pid": pid, "root_id": tid}
    if s.bind.dialect.name == "postgresql":
        row = s.execute(_PACKED[tid is not None], params).one_or_none()
        return (row, row.blockers or (), row.children or ()) if row else (None, (), ())
    rows = s.execute(_PREREQUISITE if tid is not None else select(_EDGES), params).all()
    blockers, children = [], []
    for source, target, child, *_ in rows:
        if source is not None:
            (children if child else blockers).append((source, target))
    return rows[0] if rows else None, blockers, children


_ACTIVE_LEAVES = select(Task.id).where(
    *_LIVE_PROJECT,
    Task.id == any_(bindparam("ids", type_=ARRAY(Integer))),
)


class DependencyGraph:
    def __init__(self, blockers, children):
        # A task has at most one blocker. Keep a separate collection for
        # parents, which can have many children. Only unknown leaves need
        # another lookup to prove they're live and in the same project.
        self.blockers = dict(blockers)
        self.children = {}
        self.unknown = set(self.blockers.values()).difference(self.blockers)
        for parent, child in children:
            self.children.setdefault(parent, []).append(child)
            self.unknown.discard(child)

    def resolve_leaves(self, s, pid, seen=None):
        # An edit only depends on its reachable leaves. A batch restore
        # shares a single check across all branches, then validates each
        # task against the preceding restores in request order.
        if seen is not None:
            self.unknown.intersection_update(seen)
        if not self.unknown:
            return
        unresolved = list(self.unknown)
        if s.bind.dialect.name == "postgresql":
            self.unknown.difference_update(
                s.scalars(_ACTIVE_LEAVES, {"pid": pid, "ids": unresolved})
            )
            return
        for pos in range(0, len(unresolved), 1000):
            self.unknown.difference_update(
                s.scalars(
                    select(Task.id).where(
                        Task.project == pid,
                        ACTIVE_TASK,
                        Task.id.in_(unresolved[pos : pos + 1000]),
                    )
                )
            )

    def restored(self, t):
        self.unknown.discard(t.id)
        if t.parent:
            self.children.setdefault(t.parent, []).append(t.id)
        if blocked := t.details.get("blocked"):
            self.blockers[t.id] = blocked


def check_dependencies(s, t, blocked, restoring=None, *, prerequisite=None):
    if not blocked:
        return
    conflict(blocked != t.id, "Dependency cycle")
    # The common case is a leaf. Read only its status and outgoing edges.
    if restoring:
        root = restoring.active.get(blocked)
    elif prerequisite is not None:
        root = prerequisite if prerequisite.dependency == blocked else None
        links, children = prerequisite.blockers or (), prerequisite.children or ()
    else:
        root, links, children = dependency_edges(s, t.project, blocked)
    invalid = "Select an active task in this project"
    require(root, invalid, 422)
    ancestors = set()
    parent = t.parent
    while parent and parent not in ancestors:
        ancestors.add(parent)
        if restoring and parent in restoring.active:
            parent = restoring.active[parent].parent
        else:
            parent = s.scalar(select(Task.parent).where(Task.id == parent))
    conflict(blocked not in ancestors, "A child cannot depend on its parent")
    if not restoring and not root.linked:
        if t.status == "Done":
            conflict(root.status == "Done", "Finish the prerequisite first")
        return

    # The project lock prevents relationships changing between reads.
    graph = restoring.graph if restoring else DependencyGraph(links, children)
    seen = {t.id}
    todo = [blocked]
    while todo:
        i = todo.pop()
        if i in seen:
            conflict(i != t.id, "Dependency cycle")
            continue
        seen.add(i)
        if restoring:
            require(i not in graph.unknown, invalid, 422)
        conflict(i not in ancestors, "A child cannot depend on its parent")
        if i in graph.blockers:
            todo.append(graph.blockers[i])
        todo.extend(graph.children.get(i, ()))
    if not restoring:
        seen.remove(t.id)
        graph.resolve_leaves(s, t.project, seen)
        require(not graph.unknown, invalid, 422)
    if t.status == "Done":
        conflict(root.status == "Done", "Finish the prerequisite first")


def extra(s, t, d, prerequisite=None):
    check_dependencies(s, t, d.blocked, prerequisite=prerequisite)
    require(d.recur in (0, 1, 7, 14, 30), "Choose a valid repeat interval", 422)
    conflict(not d.recur or not t.parent, "Only standalone tasks can repeat")
    return dict(
        labels=d.labels.strip(),
        custom=d.custom.strip(),
        blocked=d.blocked,
        recur=d.recur,
        template=d.template,
        start=d.start,
    )


def clone(t, creator, due):
    require(0 < due <= 2147483647, "Choose an earlier deadline", 422)
    return Task(
        project=t.project,
        creator=creator,
        title=t.title,
        body=t.body,
        priority=t.priority,
        owner=t.owner,
        due=due,
        wake=now(),
        details={**t.details, "blocked": 0, "template": False, "start": 0},
    )


_IDS = bindparam("ids", expanding=True)
_CHILD_LINKS = select(Task.id, Task.parent, literal(True)).where(
    *_LIVE_PROJECT, Task.parent.in_(_IDS)
)
_BLOCKER_LINKS = select(Task.id, BLOCKED, literal(False)).where(
    *_LIVE_PROJECT, HAS_BLOCKER, BLOCKED.in_(_IDS)
)
# An OR across these two columns can scan and parse every task's JSON.
# Keep both index lookups independent, including rows with both kinds of link.
_REMOVALS = _CHILD_LINKS.union_all(_BLOCKER_LINKS)
_REOPEN = _BLOCKER_LINKS.where(Task.status == "Done")


def removal_conflicts(s, pid, ids, *, reopening=False):
    """Find links that will still exist when each task is archived or reopened.

    The command holds the project lock. An earlier item has already left the
    active (or Done) set when a later item is checked. Outside tasks stay put.
    """
    position = {tid: i for i, tid in enumerate(ids)}
    links = _REOPEN if reopening else _REMOVALS
    parents, prerequisites = set(), set()
    for source, target, child in s.execute(links, {"pid": pid, "ids": ids}):
        removed_at = position.get(source, len(position))
        if removed_at >= position[target]:
            (parents if child else prerequisites).add(target)
    return parents, prerequisites


_OPEN_CHILDREN = (
    select(Task.parent, func.count().filter(Task.status != "Done"))
    .where(*_LIVE_PROJECT, Task.parent.in_(_IDS))
    .group_by(Task.parent)
)


class StatusChecks:
    """Read relationships once under the project lock and apply transitions in order."""

    def __init__(self, s, pid, tasks, status):
        self.done = {t.id for t in tasks if t.status == "Done"}
        self.dependents = set()
        self.follow = {}
        related = {t.parent for t in tasks if t.parent}
        ids = [t.id for t in tasks]
        if status == "Done":
            related.update(
                t.details.get("blocked") for t in tasks if t.details.get("blocked")
            )
            self.open_children = dict(
                s.execute(_OPEN_CHILDREN, {"pid": pid, "ids": ids}).all()
            )
            recurring = {
                t.owner for t in tasks if t.status != "Done" and t.details.get("recur")
            }
            if recurring:
                self.active = set(
                    s.scalars(
                        select(Member.user)
                        .join(User, User.id == Member.user)
                        .where(
                            Member.project == pid,
                            Member.active.is_(True),
                            Member.user.in_(recurring),
                            User.role.in_(("member", "manager", "admin")),
                        )
                    )
                )
        elif self.done:
            _, self.dependents = removal_conflicts(s, pid, ids, reopening=True)
        related.difference_update(ids)
        if related:
            self.done.update(
                s.scalars(
                    select(Task.id).where(
                        Task.id.in_(related), Task.project == pid, Task.status == "Done"
                    )
                )
            )


def check_status(t, status, u, manager, allowed, checks, independent=False):
    require(status in allowed and (manager or t.creator == u.id or t.owner == u.id))
    if status == t.status:
        return False
    if status == "Done":
        conflict(
            independent or not checks.open_children.get(t.id),
            "Finish or detach open subtasks first",
        )
        if not independent and t.id in checks.open_children:
            require(t.owner == u.id, "Parent assignee must review")
        blocked = t.details.get("blocked")
        if blocked:
            conflict(blocked in checks.done, "Finish the prerequisite first")
        period = t.details.get("recur")
        if period:
            conflict(
                t.owner in checks.active,
                "Reassign before scheduling the next occurrence",
            )
            step = period * 86400
            next_due = t.due + max(1, (now() - t.due) // step + 1) * step
            checks.follow[t.id] = clone(t, t.creator, next_due)
    if t.parent and not independent:
        conflict(t.parent not in checks.done, "Reopen parent first")
    if t.status == "Done":
        conflict(t.id not in checks.dependents, "Reopen dependent tasks first")
        checks.done.discard(t.id)
    if status == "Done":
        checks.done.add(t.id)
        if t.parent in checks.open_children:
            checks.open_children[t.parent] -= 1
    return True


def change_status(s, t, status, u, manager, allowed, independent=False):
    checks = StatusChecks(s, t.project, [t], status)
    if check_status(t, status, u, manager, allowed, checks, independent):
        if status == "Done":
            s.add(Completion(task=t.id, owner=t.owner, actor=u.id))
        if follow := checks.follow.get(t.id):
            s.add(follow)
            s.flush()
            s.add(
                Event(
                    project=t.project,
                    task=follow.id,
                    actor=u.id,
                    recipient=t.owner,
                    action="Recurring task created",
                )
            )
        t.status = status
        t.version += 1
        t.wake = None if status == "Done" else now()


def check_removal(t, conflicts):
    parents, prerequisites = conflicts
    conflict(t.id not in parents, "Archive or detach subtasks first")
    conflict(t.id not in prerequisites, "Remove dependencies first")


class RestoreChecks:
    """Expose earlier restores to later items before the batched UPDATE."""

    def __init__(self, s, pid, tasks):
        blockers = {t.details.get("blocked") for t in tasks if t.details.get("blocked")}
        related = blockers | {t.parent for t in tasks if t.parent}
        self.active = (
            {
                row.id: row
                for row in s.execute(
                    select(Task.id, Task.status, Task.parent).where(
                        Task.project == pid, ACTIVE_TASK, Task.id.in_(related)
                    )
                )
            }
            if related
            else {}
        )
        self.graph = None
        if blockers:
            _, links, children = dependency_edges(s, pid)
            self.graph = DependencyGraph(links, children)
            self.graph.resolve_leaves(s, pid)


def check_restore(s, t, restoring=None):
    conflict(t.archived, "Already active")
    if t.parent:
        parent = restoring.active.get(t.parent) if restoring else s.get(Task, t.parent)
        conflict(
            parent
            and (restoring or (not parent.archived and parent.project == t.project))
            and (
                parent.status != "Done"
                or s.get(Project, t.project).details.get("independent")
            ),
            "Restore and reopen the parent first",
        )
    check_dependencies(s, t, t.details.get("blocked"), restoring)
    if restoring:
        restoring.active[t.id] = t
        if restoring.graph:
            restoring.graph.restored(t)


def lifecycle(s, t, action):
    require(action in ("archive", "trash", "restore"))
    if action == "restore":
        check_restore(s, t)
        t.archived = ""
    else:
        check_removal(t, removal_conflicts(s, t.project, [t.id]))
        t.archived = action
    t.version += 1
    t.wake = None if t.archived or t.status == "Done" else now()


def comment(s, u, t, d):
    conflict(not t.archived, "Restore this task first")
    if d.reply:
        parent = s.get(Note, d.reply)
        require(parent and parent.task == t.id)
    recipient = d.user or (t.owner if t.owner != u.id else t.creator)
    if d.user:
        require(active_member(s, t.project, d.user))
    if not active_member(s, t.project, recipient):
        recipient = None
    payload = None
    if d.filename:
        require(
            re.fullmatch(
                r"[\w .()-]{1,120}\.(pdf|txt|csv|png|jpg|jpeg|webp)", d.filename, re.I
            ),
            "Choose a supported document or image",
            422,
        )
        try:
            payload = base64.b64decode(d.file, validate=True)
        except (ValueError, binascii.Error):
            raise HTTPException(422, "Invalid attachment")
        require(0 < len(payload) <= 1024 * 1024, "File must be under 1 MiB", 413)
        require(
            s.query(Note.id).filter(Note.task == t.id, Note.filename != "").count()
            < 10,
            "File limit reached",
            409,
        )
    require(d.body.strip() or payload, "Write a comment or attach a file", 422)
    s.add(
        Note(
            task=t.id,
            author=u.id,
            reply=d.reply or None,
            body=d.body.strip(),
            filename=d.filename,
            payload=payload,
        )
    )
    s.add(
        Event(
            project=t.project,
            task=t.id,
            actor=u.id,
            recipient=recipient,
            action="Mention" if d.user else "Comment",
        )
    )
    s.flush()
    return {"id": t.id}


def update_selected(s, pid, tasks, **values):
    """Update a validated, locked group and keep it current for the response."""
    if not tasks:
        return
    by_id = {t.id: t for t in tasks}
    s.execute(
        update(Task)
        .where(Task.project == pid, Task.id.in_(by_id))
        .values(**values, version=Task.version + 1)
        .execution_options(synchronize_session="evaluate", autoflush=False)
    )
    # Set-based writes do not go through the ORM's after_flush listener.
    s.info["changes"]["tasks"].update(by_id)


_BULK_TARGET = (
    Task.project == bindparam("pid"),
    Task.id == any_(bindparam("ids", type_=ARRAY(Integer))),
)
_BULK_REMOVAL_LOCK = (
    select(Task.id, Task.creator, Task.version)
    .where(*_BULK_TARGET)
    .order_by(Task.id)
    .with_for_update()
)
_BULK_REMOVE = (
    update(Task.__table__)
    .where(*_BULK_TARGET)
    .values(archived=bindparam("action"), wake=None, version=Task.version + 1)
    .returning(*(getattr(Task, name) for name in TaskView.__annotations__))
)


def bulk_remove(s, u, pid, d, ids, manager):
    # Lock and validate narrow rows. Read wide task bodies and details only
    # once, when returning the updated task to the client.
    params = dict(pid=pid, ids=ids, action=d.action)
    locked = {row.id: row for row in s.execute(_BULK_REMOVAL_LOCK, params)}
    require(len(locked) == len(ids))
    conflicts = removal_conflicts(s, pid, ids)
    for item in d.items:
        task = locked[item.id]
        conflict(task.version == item.version, "Task changed. Refresh first.")
        require(manager or task.creator == u.id)
        check_removal(task, conflicts)
    changed = {row["id"]: row for row in s.execute(_BULK_REMOVE, params).mappings()}
    # UPDATE RETURNING does not guarantee order. Keep the request order for
    # both the change response and the activity log.
    s.info["changes"]["tasks"].update((tid, changed[tid]) for tid in ids)
    return [(tid, None, "Bulk " + d.action) for tid in ids]


def bulk(s, u, p, d):
    ids = [item.id for item in d.items]
    require(
        1 <= len(ids) <= 100 and len(set(ids)) == len(ids),
        "Select 1–100 distinct tasks",
        422,
    )
    independent = p.details.get("independent", False)
    manager = p.manager == u.id and not independent
    if s.bind.dialect.name == "postgresql" and d.action in ("archive", "trash"):
        return bulk_remove(s, u, p.id, d, ids, manager)
    # Take the locks in a stable order, but apply the user's changes in order.
    rows = s.scalars(
        select(Task)
        .where(Task.project == p.id, Task.id.in_(ids))
        .order_by(Task.id)
        .with_for_update()
    )
    selected = {task.id: task for task in rows}
    require(len(selected) == len(ids))
    tasks = [selected[i] for i in ids]
    changes = []
    follow = {}
    if d.action in ("archive", "trash"):
        conflicts = removal_conflicts(s, p.id, ids)
    elif d.action == "restore":
        restoring = RestoreChecks(s, p.id, tasks)
    elif d.action == "status":
        checks = StatusChecks(s, p.id, tasks, d.status)
        follow = checks.follow
        allowed = stages(p)
    elif d.action == "assign":
        require(active_member(s, p.id, d.owner))
    for item, t in zip(d.items, tasks):
        conflict(t.version == item.version, "Task changed. Refresh first.")
        if d.action == "status":
            conflict(not t.archived, "Restore this task first")
            if check_status(t, d.status, u, manager, allowed, checks, independent):
                if d.status == "Done":
                    s.add(Completion(task=t.id, owner=t.owner, actor=u.id))
                changes.append(t)
        else:
            require(manager or t.creator == u.id)
            if d.action == "priority":
                require(d.priority in ("High", "Medium", "Low"))
            elif d.action in ("archive", "trash"):
                check_removal(t, conflicts)
            elif d.action == "restore":
                check_restore(s, t, restoring)
            else:
                require(d.action == "assign")

    if d.action in ("archive", "trash"):
        update_selected(s, p.id, tasks, archived=d.action, wake=None)
    elif d.action == "restore":
        update_selected(
            s, p.id, [t for t in tasks if t.status != "Done"], archived="", wake=now()
        )
        update_selected(
            s, p.id, [t for t in tasks if t.status == "Done"], archived="", wake=None
        )
    elif d.action == "status":
        update_selected(
            s,
            p.id,
            changes,
            status=d.status,
            wake=None if d.status == "Done" else now(),
        )
        s.add_all(follow.values())
    elif d.action == "priority":
        update_selected(s, p.id, tasks, priority=d.priority)
    elif d.action == "assign":
        fields = dict(owner=d.owner, last=0, manual=0, warned=False, escalated=False)
        active, inactive = [], []
        for t in tasks:
            (inactive if t.archived or t.status == "Done" else active).append(t)
        update_selected(s, p.id, active, wake=now(), **fields)
        update_selected(s, p.id, inactive, wake=None, **fields)
    s.flush()
    # Preserve the activity stream in request order, including no-op status
    # selections and recurring tasks created immediately before their source.
    events = []
    for t in tasks:
        if t.id in follow:
            events.append((follow[t.id].id, t.owner, "Recurring task created"))
        events.append(
            (t.id, t.owner if d.action == "assign" else None, "Bulk " + d.action)
        )
    return events


def stages(p):
    return ["To do", "In progress", *p.details.get("stages", []), "Done"]


def edit_project(s, p, d):
    require(d.title.strip(), "Enter a project name", 422)
    custom = [x.strip() for x in d.workflow.split(",") if x.strip()]
    require(
        len(custom) <= 4
        and all(len(x) <= 30 for x in custom)
        and len(set(custom + ["To do", "In progress", "Done"])) == 3 + len(custom),
        "Use up to four distinct extra stages",
        422,
    )
    removed = set(p.details.get("stages", ())).difference(custom)
    if removed:
        conflict(
            not s.scalar(
                select(
                    select(Task.id)
                    .where(Task.project == p.id, Task.status.in_(removed))
                    .exists()
                )
            ),
            "Move existing tasks out of removed stages first",
        )
    was_archived = bool(p.details.get("archived"))
    independent = (
        p.details.get("independent", False) if d.independent is None else d.independent
    )
    switched = independent != p.details.get("independent", False)
    if switched or (d.archived and not was_archived):
        from delivery import cancel_jobs

        cancel_jobs(
            s,
            select(Task.id).where(Task.project == p.id),
            "Project archived" if d.archived else "Reminder policy changed",
        )
    p.name = d.title.strip()
    p.details = dict(
        body=d.body,
        due=d.due,
        milestones=d.milestones,
        stages=custom,
        archived=d.archived,
    )
    # Deadlines and notification schedules belong to the task. Project
    # metadata changes do not require waking every task or starting a scan.
    if independent:
        p.details["independent"] = True
    if switched or d.archived != was_archived:
        s.query(Task).filter(
            Task.project == p.id, Task.status != "Done", ACTIVE_TASK
        ).update({"wake": None if d.archived else now()})
    return (switched or was_archived) and not d.archived


def notes(s, u, tid):
    require(u.role in ("member", "manager", "admin"))
    # Preserve the difference between an empty discussion and a forbidden task.
    rows = (
        s.execute(
            select(
                Note.id,
                Note.task,
                Note.author,
                Note.at,
                Note.reply,
                Note.body,
                Note.filename,
            )
            .select_from(Task)
            .join(Member, Member.project == Task.project)
            .outerjoin(Note, Note.task == Task.id)
            .where(Task.id == tid, Member.user == u.id, Member.active.is_(True))
            .order_by(Note.id.desc())
            .limit(200)
        )
        .mappings()
        .all()
    )
    require(rows)
    return [dict(x) for x in rows if x["id"] is not None]
