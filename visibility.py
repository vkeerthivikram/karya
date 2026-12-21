"""Expose a consistent task set to every read in a request, including SQL aggregates."""

from sqlalchemy import event, text


def _relations(pg):
    # Qualify the backing tables so these local CTEs also work in nested queries.
    # The visibility test runs in the same snapshot as the request's data.
    schema = "public" if pg else "main"
    private = (
        "(p.details->>'independent')::boolean"
        if pg
        else "json_extract(p.details,'$.independent')"
    )

    def relation(name, sql):
        statement = text(sql)
        result = statement.columns().cte(name)
        return result.prefix_with("NOT MATERIALIZED") if pg else result

    tasks = relation(
        "tasks",
        f"""SELECT t.* FROM {schema}.tasks t
        WHERE t.creator=:reader_id OR t.owner=:reader_id OR NOT EXISTS
        (SELECT 1 FROM {schema}.projects p WHERE p.id=t.project AND {private})""",
    )
    events = relation(
        "events",
        f"""SELECT e.* FROM {schema}.events e WHERE e.task IS NULL
        OR EXISTS (SELECT 1 FROM tasks visible WHERE visible.id=e.task)""",
    )
    totals = relation(
        "task_stage_totals",
        """SELECT project,status,count(*) AS total
        FROM tasks WHERE archived='' GROUP BY project,status""",
    )

    return tasks, events, totals


_RELATIONS = {pg: _relations(pg) for pg in (True, False)}


def scope_reads(session, uid):
    pg = session.bind.dialect.name == "postgresql"

    @event.listens_for(session.connection(), "before_execute", retval=True)
    def restrict(conn, statement, multi, params, options):
        if statement.is_select:
            # Only reuse statement shapes. Bind this reader on every execution.
            scoped = _SCOPED.get(statement) if pg else None
            statement = (
                scoped if scoped is not None else statement.add_cte(*_RELATIONS[pg])
            )
            params = {**params, "reader_id": uid}
        return statement, multi, params


# Fixed workspace queries only. Dynamic statements may contain request values.
_SCOPED = {}


def prepare_workspace(queries):
    for group in queries.values():
        for statement in group.values():
            _SCOPED[statement] = statement.add_cte(*_RELATIONS[True])
