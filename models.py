import os, time
from sqlalchemy import (
    Column as C,
    Integer as I,
    String as S,
    ForeignKey,
    create_engine,
    Boolean,
    JSON,
    LargeBinary,
)
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.dialects.postgresql import JSONB

Base = declarative_base()
engine = create_engine(
    os.environ["DATABASE_URL"],
    pool_pre_ping=True,
    hide_parameters=True,
)
Session = sessionmaker(engine, expire_on_commit=False)


def now():
    return int(time.time())


def ref(t, **kw):
    return C(I, ForeignKey(t + ".id"), **kw)


class User(Base):
    __tablename__ = "users"
    id = C(I, primary_key=True)
    uid = C(S, unique=True)
    email = C(S, unique=True)
    name = C(S)
    role = C(S, default="pending")
    prefs = C(JSON, default=dict)
    revoked = C(I, default=0)


class Project(Base):
    __tablename__ = "projects"
    id = C(I, primary_key=True)
    name = C(S)
    details = C(JSON, default=dict)
    manager = ref("users")


class Member(Base):
    __tablename__ = "members"
    project = ref("projects", primary_key=True)
    user = ref("users", primary_key=True)
    active = C(Boolean, default=False)
    pending = C(S, default="")


class Task(Base):
    __tablename__ = "tasks"
    id = C(I, primary_key=True)
    project = ref("projects")
    parent = ref("tasks")
    creator = ref("users")
    owner = ref("users")
    title = C(S)
    body = C(S, default="")
    priority = C(S, default="Medium")
    status = C(S, default="To do")
    due = C(I)
    version = C(I, default=1)
    details = C(JSON().with_variant(JSONB(), "postgresql"), default=dict)
    archived = C(S, default="", index=True)
    rank = C(I, default=0)
    deadline_revision = C(I, default=1, nullable=False, server_default="1")
    manual = C(I, default=0)
    wake = C(I)
    warned = C(Boolean, default=False)
    last = C(I, default=0)
    escalated = C(Boolean, default=False)


class Event(Base):
    __tablename__ = "events"
    id = C(I, primary_key=True)
    at = C(I, default=now)
    actor = ref("users")
    project = ref("projects")
    task = ref("tasks")
    recipient = ref("users")
    action = C(S)
    state = C(S, default="")
    token = C(S, unique=True)
    provider_id = C(S, unique=True)


class Config(Base):
    __tablename__ = "config"
    id = C(I, primary_key=True)
    heartbeat = C(I)
    before = C(I, default=1440)
    repeat = C(I, default=1440)
    escalate = C(I, default=4320)
    cooldown = C(I, default=60)
    provider = C(S, default="")
    model = C(S, default="")
    limit = C(I, default=100)
    month = C(S, default="")
    used = C(I, default=0)
    secret = C(S, default="")


class WebSession(Base):
    __tablename__ = "web_sessions"
    digest = C(S(64), primary_key=True)
    user_id = ref("users", nullable=False, index=True)
    authenticated = C(I, nullable=False)
    expires = C(I, nullable=False, index=True)
    local = C(Boolean, nullable=False)


class Recovery(Base):
    __tablename__ = "recovery"
    digest = C(S(64), primary_key=True)
    user_id = ref("users", nullable=False, index=True)


class Note(Base):
    __tablename__ = "notes"
    id = C(I, primary_key=True)
    task = ref("tasks", nullable=False, index=True)
    author = ref("users", nullable=False)
    at = C(I, default=now)
    reply = ref("notes")
    body = C(S, default="")
    filename = C(S, default="")
    payload = C(LargeBinary)


class CommandReceipt(Base):
    __tablename__ = "command_receipts"
    actor = ref("users", primary_key=True)
    key = C(S(64), primary_key=True)
    fingerprint = C(S(64), nullable=False)
    result = C(JSON, nullable=False)
    at = C(I, default=now, index=True)


class MailJob(Base):
    __tablename__ = "mail_jobs"
    token = C(S(180), primary_key=True)
    task = ref("tasks", nullable=False)
    recipient = ref("users", nullable=False)
    owner = ref("users", nullable=False)
    deadline = C(I, nullable=False)
    kind = C(S, nullable=False)
    body = C(S, nullable=False)
    title = C(S, nullable=False)
    attempts = C(I, default=0, nullable=False)
    available = C(I, index=True)
    lease = C(S)

    revision = C(I)
    stage = C(S, default="Pending", nullable=False, server_default="Pending")
    reason = C(S, default="")
    updated = C(I, default=now)
    failures = C(I, default=0, server_default="0", nullable=False)


class Completion(Base):
    __tablename__ = "completions"
    id = C(I, primary_key=True)
    task = ref("tasks", nullable=False, index=True)
    owner = ref("users", nullable=False)
    actor = ref("users")
    at = C(I, default=now, index=True, nullable=False)


class MailAttempt(Base):
    __tablename__ = "mail_attempts"
    id = C(I, primary_key=True)
    token = C(S, ForeignKey("mail_jobs.token"), index=True)
    at = C(I, default=now, nullable=False)
    stage = C(S, nullable=False)
    reason = C(S, default="")
    actor = ref("users")
