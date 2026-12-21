"""Calendar ranges and drill-down queries shared by cards and their lists."""

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import func
from collaboration import require
from models import (
    Completion,
    Config,
    MailAttempt,
    MailJob,
    Member,
    Project,
    Task,
    User,
    now,
)

ZONE = ZoneInfo(os.getenv("KARYA_TIMEZONE", "Asia/Kolkata"))
SIZE = 25


def windows(at, weekly):
    start = datetime.fromtimestamp(at, ZONE).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    if weekly:
        start -= timedelta(days=start.weekday())
    step = timedelta(days=7 if weekly else 1)
    for i in reversed(range(6 if weekly else 7)):
        low = start - step * i
        yield low.strftime("%d %b"), int(low.timestamp()), int((low + step).timestamp())


def report(s, u, scope, metric, start, end, page, owner, status, since="", until=""):
    require(u.role in ("admin", "member", "manager"))
    at = now()
    admin = scope == "operations"
    require(scope in ("mine", "managed") or (admin and u.role == "admin"))
    require(
        0 <= page < 100000
        and 0 <= owner < 2**31
        and 0 <= start < 2**34
        and 0 <= end < 2**34,
        "Invalid filters",
        422,
    )
    cards = []
    out = dict(zone=ZONE.key, cards=cards, rows=[], at=at, size=SIZE)

    def card(key, label, q, low=0, high=0, trend=False):
        if not metric:
            cards.append(
                dict(
                    key=key,
                    label=label,
                    count=q.count(),
                    start=low,
                    end=high,
                    trend=trend,
                )
            )
        elif key == metric and (not trend or (start, end) == (low, high)):
            out.update(total=q.count(), label=label)
            yield from q.limit(SIZE).offset(page * SIZE)

    if admin:
        config = s.get(Config, 1)
        out["heartbeat"] = config.heartbeat if config else None
        people = (
            s.query(User)
            .filter(User.role.in_(("manager", "member", "admin")))
            .order_by(User.name, User.id)
        )
        for person in card("active", "Active users", people):
            out["rows"].append(
                dict(title=person.name or person.email, detail=person.role)
            )
        for stage in (
            "Failed",
            "Retry scheduled",
            "Pending",
            "Sending",
            "Sent",
            "Cancelled",
            "Closed",
        ):
            jobs = (
                s.query(MailJob)
                .filter_by(stage=stage)
                .order_by(MailJob.available, MailJob.token)
            )
            batch = list(
                card(stage, "Legacy closed" if stage == "Closed" else stage, jobs)
            )
            if not batch:
                continue
            histories = {j.token: [] for j in batch}
            for attempt in (
                s.query(MailAttempt)
                .filter(MailAttempt.token.in_(histories.keys()))
                .order_by(MailAttempt.id.desc())
            ):
                histories[attempt.token].append(attempt)
            for j in batch:
                history = histories[j.token]
                out["rows"].append(
                    dict(
                        title=f"K-{j.task} · {j.kind}",
                        detail=f"{j.stage} · {j.attempts} attempts · user {j.recipient}",
                        next=j.available,
                        stamp=j.updated,
                        token=j.token,
                        history=[
                            dict(stage=h.stage, at=h.at, reason=h.reason, actor=h.actor)
                            for h in history
                        ],
                    )
                )
        for label, lo, hi in windows(at, False):
            q = (
                s.query(MailAttempt, MailJob)
                .join(MailJob, MailJob.token == MailAttempt.token)
                .filter(
                    MailAttempt.at >= lo,
                    MailAttempt.at < hi,
                    MailAttempt.stage.in_(("Sent", "Failed", "Retry scheduled")),
                )
                .order_by(MailAttempt.id.desc())
            )
            for h, j in card("results", label, q, lo, hi, True):
                out["rows"].append(
                    dict(title=f"K-{j.task} · {j.kind}", detail=h.stage, stamp=h.at)
                )
        if metric == "worker":
            out.update(
                label="Worker",
                total=1,
                rows=[
                    dict(
                        title="Last successful scan",
                        stamp=out["heartbeat"],
                        detail=f"{s.query(Task).filter(Task.wake < at - 300).count()} checks delayed over five minutes",
                    )
                ],
            )
    else:
        visible = (
            s.query(Member.project)
            .join(Project, Project.id == Member.project)
            .filter(
                Member.user == u.id,
                Member.active.is_(True),
                Project.details["archived"].as_boolean().is_not(True),
            )
        )
        tasks = s.query(Task).filter(Task.project.in_(visible), Task.archived == "")
        try:
            if since:
                tasks = tasks.filter(
                    Task.due
                    >= int(
                        datetime.strptime(since, "%Y-%m-%d")
                        .replace(tzinfo=ZONE)
                        .timestamp()
                    )
                )
            if until:
                tasks = tasks.filter(
                    Task.due
                    < int(
                        (
                            datetime.strptime(until, "%Y-%m-%d").replace(tzinfo=ZONE)
                            + timedelta(days=1)
                        ).timestamp()
                    )
                )
            require(
                not since or not until or since <= until,
                "Check the due date range",
                422,
            )
        except (ValueError, OverflowError):
            require(False, "Check the due dates", 422)
        if scope == "managed":
            tasks = tasks.filter(Task.creator == u.id)
        if status:
            tasks = tasks.filter(Task.status == status)
        if owner:
            tasks = tasks.filter(Task.owner == owner)
        current = tasks.filter(Task.owner == u.id) if scope == "mine" else tasks
        opened = Task.status != "Done"
        low, high = (
            (start, end)
            if metric == "upcoming" and end - start == 604800
            else (at, at + 604800)
        )

        def row(t, stamp=None):
            out["rows"].append(
                dict(
                    title=t.title,
                    id=t.id,
                    parent=t.parent,
                    owner=t.owner,
                    detail=t.status,
                    due=t.due,
                    stamp=stamp,
                )
            )

        for key, label, condition in [
            ("todo", "To do", Task.status == "To do"),
            ("doing", "In progress", Task.status == "In progress"),
            ("late", "Overdue", opened & (Task.due < at)),
            ("done", "Completed", Task.status == "Done"),
            ("upcoming", "Next 7 days", opened & (Task.due >= low) & (Task.due < high)),
        ]:
            for t in card(
                key,
                label,
                current.filter(condition).order_by(Task.due, Task.id),
                *((low, high) if key == "upcoming" else ()),
            ):
                row(t)
        for label, lo, hi in windows(at, True):
            if metric and (metric != "week" or (lo, hi) != (start, end)):
                continue
            q = tasks.join(Completion, Completion.task == Task.id).filter(
                Completion.at >= lo, Completion.at < hi
            )
            if scope == "mine":
                q = q.filter(Completion.owner == u.id)
            latest = func.max(Completion.at)
            q = q.add_columns(latest).group_by(Task.id).order_by(latest.desc(), Task.id)
            for t, stamp in card("week", label, q, lo, hi, True):
                row(t, stamp)
    require(
        not metric or "total" in out,
        "This filter has expired. Return to the dashboard.",
        422,
    )
    return out
