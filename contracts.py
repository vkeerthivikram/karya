"""Stable public contracts. No credentials or private ORM fields are returned."""

from typing import Annotated, NamedTuple, NotRequired, TypedDict
from pydantic import BaseModel, ConfigDict, Field, create_model


# High-volume responses already contain mappings projected by SQL.
# Validate those keys directly and keep compact pages free of defaults.
class TaskView(TypedDict):
    id: int
    project: int
    owner: int
    creator: int
    version: int
    title: str | None
    status: str
    priority: str
    due: int
    parent: int | None
    archived: str
    rank: int
    details: dict
    body: NotRequired[str | None]
    manual: NotRequired[Annotated[int, Field(json_schema_extra={"default": 0})]]
    wake: NotRequired[int | None]


class RelatedTask(BaseModel):
    id: int
    title: str | None
    status: str
    parent: int | None
    creator: int


class NoteView(BaseModel):
    id: int
    task: int
    author: int
    at: int
    reply: int | None
    body: str
    filename: str


class FocusedTask(TaskView):
    related: list[RelatedTask]
    notes: list[NoteView]


class QuickHit(BaseModel):
    id: int
    project: int
    title: str | None


class Activity(TypedDict):
    id: int
    at: int
    action: str
    actor: int | None
    recipient: int | None
    project: int | None
    task: int | None
    state: str


class Person(TypedDict):
    id: int
    name: str | None
    role: str
    capacity: int
    email: NotRequired[str | None]


class ProjectView(TypedDict):
    id: int
    name: str | None
    manager: int
    details: dict


class Membership(TypedDict):
    user: int
    project: int
    active: bool
    pending: str


class ScheduleRow(NamedTuple):
    """Fields shared by the date views, workload and progress reports."""

    id: int
    project: int
    version: int
    rank: int
    title: str | None
    status: str
    priority: str
    due: int
    owner: int
    creator: int
    parent: int | None
    archived: str
    start: int | None
    blocked: int | None


class ContextRow(NamedTuple):
    """Only fields needed to choose tasks and evaluate assistant actions."""

    id: int
    rank: int
    title: str | None
    owner: int
    creator: int
    parent: int | None
    status: str


class Page(BaseModel):
    tasks: list[TaskView]
    more: int | None = None
    schedule: list[ScheduleRow] | None = None
    context: list[ContextRow] | None = None
    children: dict[int, tuple[int, int]] | None = None


class TaskTemplate(BaseModel):
    id: int
    title: str | None
    rank: int
    body: str | None
    priority: str
    details: dict


class Choices(BaseModel):
    items: list[tuple[int, int, str | None]]
    more: int | None
    templates: list[TaskTemplate] | None = None


class Window(BaseModel):
    total: int
    done: int
    size: int


class Timeline(Window):
    first: int | None
    last: int | None


class Calendar(Window):
    bounds: list[int]
    days: list[int]


class Overview(Window):
    project_progress: dict[int, tuple[int, int]]
    deadlines: dict[int, list[int]]
    my_done: int
    waiting_count: int
    waiting: list[int]
    my_todo: int
    my_overdue: int
    todo: int
    at: int
    next_change: int | None
    assigned: dict[int, int]
    week: list[int]
    overdue: int
    risks: list[int]
    risk_count: int
    mine: int | None = None
    day: tuple[int, int] | None = None


class Lane(BaseModel):
    tasks: list[TaskView]
    total: int
    next: str | None
    children: dict[int, tuple[int, int]] | None = None


class Listing(BaseModel):
    page: int
    total: int
    done: int


class Refill(BaseModel):
    tasks: list[TaskView]
    listing: Listing
    children: dict[int, tuple[int, int]]


class WebConfig(BaseModel):
    workstation: bool
    apiKey: str | None
    authDomain: str | None
    projectId: str | None


class Workspace(Page):
    bootstrap: WebConfig | None = None
    me: Person
    preferences: dict
    revision: int
    members: list[Membership]
    users: list[Person]
    oversight: list[dict]
    projects: list[ProjectView]
    settings: dict | None
    events: list[Activity]
    timeline: Timeline | None = None
    archive: Window | None = None
    overview: Overview | None = None
    calendar: Calendar | None = None
    board: dict[str, Lane] | None = None
    listing: Listing | None = None


class Pending(BaseModel):
    model_config = ConfigDict(extra="forbid")
    me: Person
    bootstrap: WebConfig | None = None


class Ack(BaseModel):
    id: int | None = None
    ok: bool | None = None
    count: int | None = None
    replayed: bool = False
    changed: list[TaskView] | None = None
    events: list[Activity] | None = None
    revision: int | None = None
    base: int | None = None
    refill: Refill | None = None
    ordered: Lane | None = None
    project: ProjectView | None = None
    membership: Membership | None = None


class Answer(BaseModel):
    answer: str


# Generate separate operations from the shared field constraints. An asterisk
# denotes a field required by this particular command.
COMMON = "project* id* version*"
WRITE = (
    "title* owner* due* body priority parent start labels custom blocked recur template"
)
COMMANDS = {
    "create": "project* " + WRITE,
    "edit": COMMON + " " + WRITE,
    "status": COMMON + " status*",
    "comment": COMMON + " body reply user filename file",
    "manual": COMMON + " body",
    "order": COMMON + " user* action",
    **{x: COMMON for x in ("trash", "restore", "archive", "detach")},
    "duplicate": COMMON + " due",
    "bulk": "project* action* items* priority owner status",
    "plan": "project* titles* parent owner* due*",
    "project": "project title* independent",
    "project-edit": "project* title* due milestones body workflow archived independent",
    "request": "project* user*",
    "approve": "project* user* action*",
    "handover": "project* user*",
    "role": "project user* role* action",
    "settings": "project before repeat escalate cooldown model key provider limit",
    "profile": "project title* action* limit",
    "read": "project id*",
    "ai": "project* body mode* id",
    "test-provider": "project",
}


def command_model(form, op):
    from copy import copy

    fields = {}
    for word in COMMANDS[op].split():
        name = word.rstrip("*")
        field = copy(form.model_fields[name])
        if word.endswith("*"):
            from pydantic_core import PydanticUndefined

            field.default = PydanticUndefined
            field.default_factory = None
        fields[name] = (field.annotation, field)
    return create_model(
        op.title().replace("-", "") + "Input",
        __config__=ConfigDict(extra="forbid", str_max_length=4000),
        **fields,
    )


class StatusPatch(BaseModel, extra="forbid"):
    project: int
    status: str
    version: int
