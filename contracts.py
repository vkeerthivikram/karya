"""Stable public contracts. No credentials or private ORM fields are returned."""

from pydantic import BaseModel, ConfigDict, create_model


class TaskView(BaseModel):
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
    body: str | None = None
    manual: int = 0
    wake: int | None = None


class Activity(BaseModel):
    id: int
    at: int
    action: str
    actor: int | None
    recipient: int | None
    project: int | None
    task: int | None
    state: str


class Person(BaseModel):
    id: int
    name: str | None
    role: str
    capacity: int
    email: str | None = None


class ProjectView(BaseModel):
    id: int
    name: str | None
    manager: int
    details: dict


class Membership(BaseModel):
    user: int
    project: int
    active: bool
    pending: str


class Page(BaseModel):
    tasks: list[TaskView]
    more: int | None = None


class Lane(BaseModel):
    tasks: list[TaskView]
    total: int
    next: str | None


class Workspace(Page):
    me: Person
    preferences: dict
    revision: int
    members: list[Membership]
    users: list[Person]
    oversight: list[dict]
    projects: list[ProjectView]
    settings: dict | None
    events: list[Activity]
    children: dict[int, tuple[int,int]] | None = None
    board: dict[str, Lane] | None = None


class Pending(BaseModel):
    model_config = ConfigDict(extra="forbid")
    me: Person


class Ack(BaseModel):
    id: int | None = None
    ok: bool | None = None
    count: int | None = None
    replayed: bool = False
    changed: list[TaskView] | None = None
    events: list[Activity] | None = None
    revision: int | None = None
    base: int | None = None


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
    "project": "project title*",
    "project-edit": "project* title* due milestones body workflow archived",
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
