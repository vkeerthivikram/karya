import os, logging, httpx, secrets, json
from functools import cache
from models import MailJob, MailAttempt
from models import Config, User, Task, Event, Member, Project, Session, now
from fastapi import HTTPException


SENDER = "reminders@krya-mail.vkvikram.com"
smtp_transport = None


def resend_email(key, to, subject, text, token=None):
    """Keep provider responses, credentials and recipient data out of error logs."""
    headers = {"Authorization": "Bearer " + key}
    if token:
        headers["Idempotency-Key"] = token
    try:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers=headers,
            json={"from": SENDER, "to": [to], "subject": subject, "text": text},
            timeout=6,
            follow_redirects=False,
        )
        if response.status_code in (401, 403):
            raise HTTPException(
                503, "Check the Resend sending key and verified domain."
            )
        if response.status_code == 429:
            raise HTTPException(503, "Resend limit reached. Try again later.")
        response.raise_for_status()
        if not response.json().get("id"):
            raise ValueError()
        return str(response.json()["id"])
    except (httpx.HTTPError, ValueError, AttributeError):
        raise HTTPException(503, "Email delivery unavailable.") from None


def mark(s, job, stage, reason="", actor=None):
    job.updated = now()
    job.stage, job.reason = stage, reason
    s.add(
        MailAttempt(
            token=job.token, stage=stage, reason=reason, at=job.updated, actor=actor
        )
    )
    logging.getLogger("uvicorn.error").info(
        json.dumps(
            dict(
                event="reminder",
                task=job.task,
                stage=stage,
                attempt=job.attempts,
                at=job.updated,
            )
        )
    )


def cancel(s, job, reason):
    job.available = job.lease = None
    job.body = job.title = ""
    mark(s, job, "Cancelled", reason)


def cancel_jobs(s, ids, reason, keep_owner=None):
    if s.bind.dialect.name == "postgresql" and not reason.startswith(
        ("Project", "Reminder")
    ):
        # The migration installs an AFTER UPDATE trigger for task changes.
        return
    jobs = s.query(MailJob).filter(
        MailJob.task.in_(ids),
        MailJob.stage.in_(["Pending", "Retry scheduled", "Failed", "Sending"]),
    )
    if keep_owner is not None:
        jobs = jobs.filter(MailJob.owner != keep_owner)
    for job in jobs.order_by(MailJob.token).with_for_update():
        # An in-flight transport cannot be recalled. Revalidate on lease recovery.
        if not job.lease or job.available <= now():
            cancel(s, job, reason)


def send(s, t, uid, kind, token, body=""):
    u = s.get(User, uid)
    m = s.get(Member, (t.project, uid))
    if u.role in ("suspended", "pending") or not m or not m.active:
        return

    existing = s.get(MailJob, token)
    if existing:
        # Reopening an item may make a never-sent cancellation eligible again.
        if (
            existing.stage == "Cancelled"
            and existing.attempts == 0
            and token.startswith("overdue-")
        ):
            existing.title = t.title
            existing.available = now()
            mark(s, existing, "Pending", "Eligible again")
        return
    if s.query(Event.id).filter_by(token=token).first():
        return
    s.add(
        MailJob(
            token=token,
            task=t.id,
            recipient=uid,
            owner=t.owner,
            deadline=t.due,
            revision=t.deadline_revision,
            updated=now(),
            title=t.title,
            body=body,
            kind=kind,
            available=now(),
        )
    )


def claim():
    # The lease survives a crash. No database connection stays open during I/O.
    with Session.begin() as s:
        job = (
            s.query(MailJob)
            .filter(MailJob.available <= now())
            .order_by(MailJob.available, MailJob.token)
            .with_for_update(skip_locked=True)
            .first()
        )
        if not job:
            return None
        t = s.get(Task, job.task)
        p = s.get(Project, t.project)
        m = s.get(Member, (t.project, job.recipient))
        user = s.get(User, job.recipient)
        recipient = p.manager if job.kind == "Escalation" else t.owner
        invalid = (
            t.archived
            or p.details.get("archived")
            or t.status == "Done"
            or t.owner != job.owner
            or job.deadline != t.due
            or (job.revision is not None and job.revision != t.deadline_revision)
            or (
                p.details.get("independent")
                and (t.due >= now() or job.kind not in ("Overdue", "Manual reminder"))
            )
            or recipient != job.recipient
            or not m
            or not m.active
            or user.role in ("pending", "suspended")
            or (job.kind == "Due soon" and t.due <= now())
        )
        if invalid:
            cancel(s, job, "Task, deadline or recipient no longer eligible")
            return False
        job.lease = secrets.token_hex(12)
        job.available = now() + 90
        job.attempts += 1
        mark(s, job, "Sending")
        return job, t.project, user.email


def dispatch(limit=50):
    for _ in range(limit):
        claimed = claim()
        if claimed is None:
            return
        if not claimed:
            continue
        job, pid, email = claimed
        base = (
            "http://127.0.0.1:8177" if smtp_transport else "https://karya.vkvikram.com"
        )
        message = f"{job.kind}\n{job.title}\n{job.body}\n{base}/tasks/{job.task}"
        subject = f"Karya · {job.kind} · #{job.task}"
        retry = None
        try:
            if smtp_transport:
                receipt = smtp_transport(email, subject, message, job.token)
            else:
                key = os.getenv("RESEND_KEY")
                if not key:
                    raise HTTPException(503)
                receipt = resend_email(key, email, subject, message, job.token)
            delivered = True
        except Exception as exc:
            if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
                failure = "Transport timed out. Check acceptance before retrying."
            elif isinstance(exc, ConnectionError):
                failure = "Connection to the mail transport failed."
            else:
                failure = "Transport did not confirm acceptance"
            delivered = False
            logging.warning("Reminder transport failed on attempt %d", job.attempts)
        with Session.begin() as s:
            row = s.get(MailJob, job.token, with_for_update=True)
            if row.lease != job.lease:
                continue
            row.lease = None
            if delivered:
                mark(s, row, "Sent")
                s.add(
                    Event(
                        project=pid,
                        task=job.task,
                        recipient=job.recipient,
                        action=job.kind,
                        state="Accepted",
                        provider_id=receipt if isinstance(receipt, str) else None,
                        token=job.token,
                    )
                )
            else:
                row.failures += 1
                if row.failures < 8:
                    retry = now() + min(3600, 300 * 2 ** (row.failures - 1))
                mark(
                    s,
                    row,
                    "Retry scheduled" if retry else "Failed",
                    failure,
                )
                s.add(
                    Event(
                        project=pid,
                        task=job.task,
                        action="Mail retry" if retry else "Mail abandoned",
                        state="Failed",
                    )
                )
            row.available = retry
            if delivered:
                row.body = row.title = ""
        if retry:
            enqueue(retry)
    enqueue(now())


@cache
def _queue_client():
    # Reuse the transport across requests in this worker. Local deliveries
    # never need Google credentials or a connection to the queue.
    from google.cloud import tasks_v2

    return tasks_v2.CloudTasksClient()


def enqueue(at):
    if smtp_transport is not None or not at:
        return
    at = min(at, now() + 27 * 86400)
    try:
        from google.protobuf.timestamp_pb2 import Timestamp

        url = os.environ["SERVICE_URL"]
        _queue_client().create_task(
            parent=os.environ["QUEUE"],
            task={
                "schedule_time": Timestamp(seconds=max(now() + 1, at)),
                "http_request": {
                    "http_method": "POST",
                    "url": url + "/internal/tick",
                    "oidc_token": {
                        "service_account_email": os.environ["WORKER"],
                        "audience": url,
                    },
                },
            },
            timeout=4,
        )
    except Exception:
        logging.error("Queue unavailable. Recovery scan required.")


def process(s, t):
    n = now()
    c = s.get(Config, 1)
    if (
        t.archived
        or s.get(Project, t.project).details.get("archived")
        or t.status == "Done"
    ):
        t.wake = None
        return
    if s.get(Project, t.project).details.get("independent"):
        if n <= t.due:
            t.wake = t.due + 1
        else:
            token = f"overdue-{t.id}-{t.owner}-{t.deadline_revision}"
            send(s, t, t.owner, "Overdue", token)
            t.wake = None
        return
    base = f"task-{t.id}-{t.version}-"
    if n < t.due:
        if n >= t.due - c.before * 60 and not t.warned:
            send(s, t, t.owner, "Due soon", base + "before")
            t.warned = True
        t.wake = t.due if t.warned else t.due - c.before * 60
    else:
        mgr = s.get(Project, t.project).manager
        esc = t.due + c.escalate * 60
        overdue = not t.last or t.last + c.repeat * 60 <= n
        escalate = not t.escalated and n >= esc
        if overdue:
            send(
                s,
                t,
                t.owner,
                "Overdue and escalated" if escalate and mgr == t.owner else "Overdue",
                base + "late-" + str(t.last),
            )
            t.last = n
        if escalate:
            if not overdue or mgr != t.owner:
                send(s, t, mgr, "Escalation", base + "escalate")
            t.escalated = True
        t.wake = t.last + c.repeat * 60
        if not t.escalated:
            t.wake = min(t.wake, esc)


def tick():
    with Session() as s:
        ids = [
            i
            for (i,) in s.query(Task.id)
            .filter(Task.wake <= now())
            .order_by(Task.wake)
            .limit(25)
        ]
    for i in ids:
        with Session.begin() as s:
            t = (
                s.query(Task)
                .filter(Task.id == i, Task.wake <= now())
                .with_for_update(skip_locked=True)
                .first()
            )
            if not t:
                continue
            try:
                process(s, t)
            except HTTPException:
                t.wake = now() + 300
                s.add(
                    Event(
                        project=t.project,
                        task=t.id,
                        action="Mail retry",
                        state="Failed",
                    )
                )
            if t.wake:
                t.wake = min(t.wake, now() + 27 * 86400)
            at = t.wake
        enqueue(at)
    dispatch()
    with Session.begin() as s:
        s.query(Config).filter_by(id=1).update({"heartbeat": now()})
    if len(ids) == 25:
        enqueue(now())


def manual(s, t, body):
    if (
        t.archived
        or s.get(Project, t.project).details.get("archived")
        or t.status == "Done"
    ):
        raise HTTPException(409, "Already complete")
    if s.get(Project, t.project).details.get("independent") and t.due >= now():
        raise HTTPException(409, "Wait until the deadline has passed")
    if t.manual + s.get(Config, 1).cooldown * 60 > now():
        raise HTTPException(429, "Reminder cooldown active")
    send(
        s,
        t,
        t.owner,
        "Manual reminder",
        f"manual-{t.id}-{t.owner}-{t.deadline_revision}-{t.version}-{t.manual}",
        body,
    )
    t.manual = now()


def record_receipt(payload):
    from sqlalchemy.exc import IntegrityError

    kinds = {
        "email.bounced": "Bounced",
        "email.complained": "Complaint",
        "email.delivered": "Delivered",
        "email.failed": "Failed",
    }
    if not isinstance(payload, dict) or payload.get("type") not in kinds:
        return {"ok": True}
    key = payload.get("data", {}).get("email_id")
    if not isinstance(key, str) or not key:
        raise HTTPException(422, "Missing message reference")
    state = kinds[payload["type"]]
    token = "receipt-" + key + "-" + state
    with Session() as s:
        source = s.query(Event).filter_by(provider_id=key).first()
        if not source:
            return {"ok": True}
        s.add(
            Event(
                token=token,
                task=source.task,
                project=source.project,
                recipient=source.recipient,
                action="Mail delivery",
                state=state,
            )
        )
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            if not s.query(Event).filter_by(token=token).first():
                raise
    return {"ok": True}
