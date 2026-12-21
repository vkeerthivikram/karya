// Check responses in place. Parsing into another object would copy each
// task and lane just to discard the copy before rendering.
type Fields = Record<string, unknown>;
function object(value: unknown): value is Fields {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
const number = Number.isSafeInteger;

function task(row: unknown) {
  return (
    object(row) &&
    number(row.id) &&
    number(row.project) &&
    number(row.version) &&
    typeof row.status === "string" &&
    number(row.rank)
  );
}

function tasks(rows: unknown) {
  return Array.isArray(rows) && rows.every(task);
}

function reminderPage(x: unknown) {
  if (!object(x) || typeof x.zone !== "string" || typeof x.more !== "boolean")
    return false;
  try {
    new Intl.DateTimeFormat(undefined, { timeZone: x.zone });
  } catch {
    return false;
  }
  return (
    Array.isArray(x.rows) &&
    x.rows.length <= 25 &&
    x.rows.every(
      (row) =>
        object(row) &&
        typeof row.kind === "string" &&
        typeof row.stage === "string" &&
        (row.reason === null || typeof row.reason === "string") &&
        (row.at === null || number(row.at)) &&
        typeof row.attempts === "number" &&
        number(row.attempts) &&
        row.attempts >= 0,
    )
  );
}

function taskContext(rows: unknown) {
  return (
    rows === undefined ||
    (Array.isArray(rows) &&
      rows.every(
        (row) =>
          Array.isArray(row) &&
          row.length === 7 &&
          number(row[0]) &&
          number(row[1]) &&
          (row[2] === null || typeof row[2] === "string") &&
          number(row[3]) &&
          number(row[4]) &&
          (row[5] === null || number(row[5])) &&
          typeof row[6] === "string",
      ))
  );
}

function template(row: unknown) {
  return (
    object(row) &&
    number(row.id) &&
    number(row.rank) &&
    (row.title === null || typeof row.title === "string") &&
    (row.body === null || typeof row.body === "string") &&
    typeof row.priority === "string" &&
    object(row.details) &&
    typeof row.details.labels === "string" &&
    typeof row.details.custom === "string"
  );
}

function childCounts(value: unknown) {
  return (
    object(value) &&
    Object.values(value).every(
      (pair) =>
        Array.isArray(pair) &&
        pair.length === 2 &&
        count(pair[0]) &&
        count(pair[1]) &&
        pair[1] <= pair[0],
    )
  );
}

function lane(value: unknown): value is { tasks: unknown[] } {
  return (
    object(value) &&
    tasks(value.tasks) &&
    (value.children === undefined || childCounts(value.children)) &&
    (value.next === null || typeof value.next === "string") &&
    number(value.total)
  );
}

function listing(value: unknown) {
  return (
    object(value) &&
    number(value.page) &&
    number(value.total) &&
    number(value.done)
  );
}

const count = (value: unknown): value is number =>
  typeof value === "number" && number(value) && value >= 0;
function windowInfo(value: unknown): value is Fields {
  return (
    object(value) &&
    count(value.total) &&
    count(value.done) &&
    value.done <= value.total &&
    count(value.size) &&
    value.size > 0
  );
}
function calendar(value: unknown) {
  return (
    windowInfo(value) &&
    Array.isArray(value.bounds) &&
    value.bounds.length === 43 &&
    value.bounds.every(
      (item, i, items) => number(item) && (!i || items[i - 1] < item),
    ) &&
    Array.isArray(value.days) &&
    value.days.length === 42 &&
    value.days.every(count)
  );
}
function overview(value: unknown) {
  return (
    windowInfo(value) &&
    count(value.my_done) &&
    count(value.my_todo) &&
    count(value.my_overdue) &&
    count(value.waiting_count) &&
    Array.isArray(value.waiting) &&
    value.waiting.every(number) &&
    object(value.deadlines) &&
    Object.values(value.deadlines).every(
      (days) => Array.isArray(days) && days.length === 7 && days.every(count),
    ) &&
    object(value.project_progress) &&
    Object.values(value.project_progress).every(
      (pair) =>
        Array.isArray(pair) &&
        pair.length === 2 &&
        pair.every(count) &&
        pair[0] >= pair[1],
    ) &&
    count(value.overdue) &&
    count(value.todo) &&
    number(value.at) &&
    (value.next_change == null ||
      (number(value.next_change) && value.next_change > value.at)) &&
    count(value.risk_count) &&
    (value.day === undefined ||
      (Array.isArray(value.day) &&
        value.day.length === 2 &&
        value.day.every(number) &&
        value.day[0] < value.day[1] &&
        count(value.mine))) &&
    Array.isArray(value.risks) &&
    value.risks.every(number) &&
    object(value.assigned) &&
    Object.values(value.assigned).every(count) &&
    Array.isArray(value.week) &&
    value.week.length === 7 &&
    value.week.every(count)
  );
}

function workspace(value: Fields) {
  return (
    object(value.me) &&
    typeof value.me.role === "string" &&
    (value.me.role === "pending" ||
      (tasks(value.tasks) &&
        taskContext(value.context) &&
        (value.children === undefined || childCounts(value.children)) &&
        number(value.revision) &&
        Array.isArray(value.projects) &&
        (value.board === undefined ||
          (object(value.board) && Object.values(value.board).every(lane))) &&
        (value.listing === undefined || listing(value.listing)) &&
        (value.archive === undefined || windowInfo(value.archive)) &&
        (value.timeline === undefined ||
          (windowInfo(value.timeline) &&
            (value.timeline.first === null || number(value.timeline.first)) &&
            (value.timeline.last === null || number(value.timeline.last)))) &&
        (value.overview === undefined || overview(value.overview)) &&
        (value.calendar === undefined || calendar(value.calendar))))
  );
}

function ack(value: Fields) {
  const refill = value.refill;
  const project = value.project;
  const member = value.membership;
  return (
    (member === undefined ||
      (object(member) &&
        member.project === value.id &&
        number(member.project) &&
        number(member.user) &&
        typeof member.active === "boolean" &&
        member.pending === (member.active ? "remove" : "add"))) &&
    (project === undefined ||
      (object(project) &&
        number(project.id) &&
        project.id === value.id &&
        number(project.manager) &&
        typeof project.name === "string" &&
        object(project.details) &&
        Array.isArray(project.details.stages) &&
        project.details.stages.every((stage) => typeof stage === "string"))) &&
    (value.ordered === undefined ||
      (lane(value.ordered) && value.ordered.tasks.length > 0)) &&
    (refill === undefined ||
      (object(refill) &&
        listing(refill.listing) &&
        tasks(refill.tasks) &&
        childCounts(refill.children))) &&
    (value.id == null || number(value.id)) &&
    (value.ok === undefined || typeof value.ok === "boolean") &&
    (value.count === undefined || number(value.count)) &&
    (value.changed === undefined || tasks(value.changed)) &&
    (value.revision === undefined || number(value.revision)) &&
    (value.base === undefined || number(value.base))
  );
}

export function validate(path: string, x: unknown) {
  if (path === "do/ai" || path === "do/test-provider") {
    if (!object(x) || typeof x.answer !== "string")
      throw Error("Invalid provider response.");
    return;
  }
  let valid = true;
  if (path === "state") valid = object(x) && workspace(x);
  else if (path === "quick")
    valid =
      Array.isArray(x) &&
      x.length <= 60 &&
      x.every(
        (row) =>
          object(row) &&
          number(row.id) &&
          number(row.project) &&
          (row.title === null || typeof row.title === "string"),
      );
  else if (path.startsWith("tasks/") && path.endsWith("/focus"))
    valid =
      object(x) &&
      task(x) &&
      Array.isArray(x.related) &&
      x.related.every(
        (r) =>
          object(r) &&
          number(r.id) &&
          number(r.creator) &&
          (r.parent === null || number(r.parent)) &&
          typeof r.status === "string" &&
          (r.title === null || typeof r.title === "string"),
      ) &&
      Array.isArray(x.notes) &&
      x.notes.every(
        (note) =>
          object(note) &&
          note.task === x.id &&
          number(note.id) &&
          number(note.author) &&
          number(note.at) &&
          (note.reply === null || number(note.reply)) &&
          typeof note.body === "string" &&
          typeof note.filename === "string",
      );
  else if (path.startsWith("choices/"))
    valid =
      object(x) &&
      (x.more === null || number(x.more)) &&
      (x.templates === undefined ||
        (Array.isArray(x.templates) && x.templates.every(template))) &&
      Array.isArray(x.items) &&
      x.items.every(
        (row) =>
          Array.isArray(row) &&
          row.length === 3 &&
          number(row[0]) &&
          number(row[1]) &&
          (row[2] === null || typeof row[2] === "string"),
      );
  else if (path.startsWith("boards/")) valid = lane(x);
  else if (path.startsWith("tasks?") || path.startsWith("projects/"))
    valid =
      object(x) &&
      tasks(x.tasks) &&
      taskContext(x.context) &&
      (x.children === undefined || childCounts(x.children));
  else if (/^tasks\/\d+\/reminders(?:\?page=\d+)?$/.test(path))
    valid = reminderPage(x);
  else if (path.startsWith("tasks/")) valid = task(x);
  else if (path.startsWith("do/")) {
    if (!object(x) || (!("id" in x) && !number(x.count) && x.ok !== true))
      throw Error("Unexpected save response. Retry to confirm.");
    valid = ack(x);
  }
  if (!valid) throw Error("Unexpected response. Refresh to reconnect.");
}
