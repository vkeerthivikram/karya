"""Provision a new, dedicated Neon database. No connection strings in Terraform state."""

import getpass, os, sys, subprocess, secrets
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def store(project, name, value):
    subprocess.run(
        [
            "gcloud",
            "secrets",
            "versions",
            "add",
            name,
            "--project",
            project,
            "--data-file=-",
        ],
        input=value.encode(),
        check=True,
    )


def main(project):
    ci = sys.argv[2:] == ["--github"]
    if ci:
        if (
            os.getenv("GITHUB_ACTIONS") != "true"
            or os.getenv("GITHUB_REPOSITORY_ID") != "1501934974"
            or os.getenv("GITHUB_ACTOR_ID") != "61373970"
            or os.getenv("GITHUB_REF") != "refs/heads/main"
        ):
            raise SystemExit("Unexpected release identity.")
        raw = os.environ.pop("NEON_MIGRATION_URL", "")
        key = (
            os.environ.pop("RESEND_KEY", "").strip()
            if os.environ.get("PUBLISH_MAIL") == "true"
            else ""
        )
        os.environ.pop("RESEND_KEY", None)
        if not raw or (
            os.environ.get("PUBLISH_MAIL") == "true" and not key.startswith("re_")
        ):
            raise SystemExit("Check production environment secrets.")
    elif not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal.")
    else:
        raw = getpass.getpass(
            "Direct Neon migration URL for a dedicated empty Karya database: "
        )
    url = make_url(raw).set(drivername="postgresql+psycopg")
    if (
        not url.host
        or not url.host.endswith(".neon.tech")
        or "-pooler." in url.host
        or not url.password
        or not url.database
    ):
        raise SystemExit("Use the direct Neon connection string, not the pooled URL.")
    url = url.update_query_dict({"sslmode": "verify-full", "sslrootcert": "system"})
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as conn:
        if conn.scalar(
            text(
                "select count(*) from information_schema.tables where table_schema='public' and table_name not in ('completions','mail_attempts','task_stage_totals','mail_jobs','command_receipts','notes','recovery','alembic_version','web_sessions','users','projects','members','tasks','events','config')"
            )
        ):
            raise SystemExit("Unexpected tables. Use a dedicated database.")
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
        capture_output=ci,
        env={
            k: v
            for k, v in dict(
                os.environ, DATABASE_URL=url.render_as_string(hide_password=False)
            ).items()
            if k != "KARYA_DEMO"
        },
    )
    with engine.begin() as con:
        if con.scalar(text("select 1 from pg_roles where rolname='karya_runtime'")):
            print(
                "Runtime role exists. Preserving credentials. Verify the existing karya-db secret before deploying."
            )
        else:
            pw = secrets.token_hex(32)
            con.exec_driver_sql("CREATE ROLE karya_runtime LOGIN PASSWORD '" + pw + "'")
            con.exec_driver_sql("GRANT USAGE ON SCHEMA public TO karya_runtime")
            con.exec_driver_sql(
                "GRANT SELECT, INSERT, UPDATE ON users, projects, members, tasks, config TO karya_runtime"
            )
            con.exec_driver_sql("GRANT SELECT, INSERT ON events TO karya_runtime")
            con.exec_driver_sql(
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO karya_runtime"
            )
            pool = url.set(
                username="karya_runtime",
                password=pw,
                host=url.host.replace(".", "-pooler.", 1),
            )
            store(project, "karya-db", pool.render_as_string(hide_password=False))
        con.exec_driver_sql("GRANT SELECT, INSERT ON notes, completions, mail_attempts TO karya_runtime")
        con.exec_driver_sql(
            "GRANT SELECT, INSERT, UPDATE ON task_stage_totals TO karya_runtime"
        )
        con.exec_driver_sql(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO karya_runtime"
        )
        con.exec_driver_sql(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON web_sessions, mail_jobs, command_receipts TO karya_runtime"
        )
    if not ci:
        key = getpass.getpass(
            "Resend sending key (blank preserves existing version): "
        ).strip()
    if key:
        store(project, "karya-mail", key)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as exc:
        raise SystemExit(
            f"Setup stopped ({type(exc).__name__}). Check database access and Secret Manager permissions."
        ) from None
