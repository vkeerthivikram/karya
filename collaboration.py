"""Project-scoped collaboration and lifecycle rules."""

import base64, binascii, re
from fastapi import HTTPException
from sqlalchemy import select
from models import User, Member, Project, Task, Note, Event, now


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


def check_dependencies(s, t, blocked):
    if not blocked:
        return
    ancestors = set()
    parent = t.parent
    while parent:
        ancestors.add(parent)
        parent = s.get(Task, parent).parent
    seen = {t.id}
    todo = [blocked]
    links = None
    children = {}
    while todo:
        i = todo.pop()
        if i in seen:
            conflict(i != t.id, "Dependency cycle")
            continue
        # Keep short chains cheap. For longer walks load only the project edges once.
        if links is None and len(seen) > 4:
            links = {}
            edges = select(
                Task.id, Task.parent, Task.details["blocked"].as_integer()
            ).where(Task.project == t.project, Task.archived == "")
            for task_id, parent_id, dependency in s.execute(edges):
                links[task_id] = dependency
                if parent_id:
                    children.setdefault(parent_id, []).append(task_id)
        seen.add(i)
        if links is None:
            other = s.get(Task, i)
            active = other and other.project == t.project and not other.archived
        else:
            active = i in links
        require(
            active,
            "Select an active task in this project",
            422,
        )
        conflict(i not in ancestors, "A child cannot depend on its parent")
        dependency = other.details.get("blocked") if links is None else links[i]
        if dependency:
            todo.append(dependency)
        if links is None:
            todo.extend(x.id for x in s.query(Task.id).filter_by(parent=i, archived=""))
        else:
            todo.extend(children.get(i, ()))
    if t.status == "Done":
        conflict(s.get(Task, blocked).status == "Done", "Finish the prerequisite first")


def extra(s, t, d):
    check_dependencies(s, t, d.blocked)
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


def change_status(s, t, status, u, manager, allowed):
    require(status in allowed and (manager or t.creator == u.id or t.owner == u.id))
    if status == t.status:
        return
    if status == "Done":
        children = s.query(Task).filter_by(parent=t.id, archived="")
        conflict(
            not children.filter(Task.status != "Done").first(),
            "Finish or detach open subtasks first",
        )
        if children.first():
            require(t.owner == u.id, "Parent assignee must review")
        blocked = t.details.get("blocked")
        if blocked:
            conflict(
                s.get(Task, blocked).status == "Done", "Finish the prerequisite first"
            )
        period = t.details.get("recur")
        if period:
            conflict(
                active_member(s, t.project, t.owner),
                "Reassign before scheduling the next occurrence",
            )
            step = period * 86400
            next_due = t.due + max(1, (now() - t.due) // step + 1) * step
            follow = clone(t, t.creator, next_due)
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
    if t.parent:
        conflict(s.get(Task, t.parent).status != "Done", "Reopen parent first")
    if t.status == "Done":
        conflict(
            not any(
                x.details.get("blocked") == t.id
                for x in s.query(Task).filter_by(
                    project=t.project, status="Done", archived=""
                )
            ),
            "Reopen dependent tasks first",
        )
    t.status = status
    t.version += 1
    t.wake = None if status == "Done" else now()


def lifecycle(s, t, action):
    require(action in ("archive", "trash", "restore"))
    if action == "restore":
        conflict(t.archived, "Already active")
        if t.parent:
            parent = s.get(Task, t.parent)
            conflict(
                not parent.archived and parent.status != "Done",
                "Restore and reopen the parent first",
            )
        check_dependencies(s, t, t.details.get("blocked"))
        t.archived = ""
    else:
        conflict(
            not s.query(Task).filter_by(parent=t.id, archived="").first(),
            "Archive or detach subtasks first",
        )
        conflict(
            not any(
                x.details.get("blocked") == t.id
                for x in s.query(Task).filter_by(project=t.project, archived="")
            ),
            "Remove dependencies first",
        )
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


def bulk(s, u, p, d):
    require(
        1 <= len(d.items) <= 100 and len(set(i.id for i in d.items)) == len(d.items),
        "Select 1–100 distinct tasks",
        422,
    )
    manager = p.manager == u.id
    for item in d.items:
        t = s.get(Task, item.id, with_for_update=True)
        require(t and t.project == p.id)
        conflict(t.version == item.version, "Task changed. Refresh first.")
        edit = manager or t.creator == u.id
        if d.action == "status":
            conflict(not t.archived, "Restore this task first")
            change_status(s, t, d.status, u, manager, stages(p))
        else:
            require(edit)
            if d.action == "assign":
                require(active_member(s, p.id, d.owner))
                t.owner = d.owner
                t.version += 1
                t.last = t.manual = 0
                t.escalated = t.warned = False
                t.wake = None if t.archived or t.status == "Done" else now()
            elif d.action == "priority":
                require(d.priority in ("High", "Medium", "Low"))
                t.priority = d.priority
                t.version += 1
            else:
                lifecycle(s, t, d.action)
        s.add(
            Event(
                actor=u.id,
                project=p.id,
                task=t.id,
                action="Bulk " + d.action,
                recipient=t.owner if d.action == "assign" else None,
            )
        )
    s.flush()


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
    conflict(
        not s.query(Task)
        .filter(
            Task.project == p.id,
            Task.status.notin_(custom + ["To do", "In progress", "Done"]),
        )
        .first(),
        "Move existing tasks out of removed stages first",
    )
    p.name = d.title.strip()
    p.details = dict(
        body=d.body,
        due=d.due,
        milestones=d.milestones,
        stages=custom,
        archived=d.archived,
    )
    s.query(Task).filter(
        Task.project == p.id, Task.status != "Done", Task.archived == ""
    ).update({"wake": None if d.archived else now()})


def notes(s, u, tid):
    t = s.get(Task, tid)
    require(t)
    accessible(s, t.project, u.id)
    rows = s.execute(
        select(
            Note.id,
            Note.task,
            Note.author,
            Note.at,
            Note.reply,
            Note.body,
            Note.filename,
        )
        .where(Note.task == tid)
        .order_by(Note.id.desc())
        .limit(200)
    ).mappings()
    return [dict(x) for x in rows]
