"""Encrypted local pre-upgrade snapshot and disposable restore drill."""

from pathlib import Path
from cryptography.fernet import Fernet
import os, secrets, subprocess, datetime


def pg(*args, data=None):
    return subprocess.run(
        ["docker", "exec", "-i", "karya-local-postgres", *args],
        input=data,
        capture_output=True,
        check=True,
    ).stdout


def snapshot(verify=False):
    os.umask(0o077)
    folder = Path(".local/workspace")
    vault = Fernet((folder / "vault").read_bytes())
    dest = folder / "backups"
    dest.mkdir(mode=0o700, exist_ok=True)
    name = (
        datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S")
        + "-"
        + secrets.token_hex(4)
    )
    path = dest / (name + ".dump.enc")
    dump = pg(
        "pg_dump",
        "-U",
        "postgres",
        "--no-owner",
        "--no-acl",
        "-Fc",
        "--exclude-table-data=web_sessions",
        "--exclude-table-data=local_sessions",
        "postgres",
    )
    with path.open("xb") as f:
        f.write(vault.encrypt(dump))
    print("Session-free encrypted snapshot", path)
    if verify:
        db = "restore_check_" + secrets.token_hex(8)
        pg("createdb", "-U", "postgres", db)
        try:
            pg(
                "pg_restore",
                "--exit-on-error",
                "--no-owner",
                "--no-acl",
                "-U",
                "postgres",
                "-d",
                db,
                data=vault.decrypt(path.read_bytes()),
            )
            check = "select count(*) from users union all select count(*) from projects union all select count(*) from tasks union all select count(*) from events"

            def counts(name):
                return pg("psql", "-U", "postgres", "-At", "-d", name, "-c", check)

            if counts(db) != counts("postgres"):
                raise RuntimeError(
                    "Snapshot differs from current counts. Retry while no changes are in progress."
                )
            print(
                "Restored temporary database and verified account, project, task and event counts."
            )
        finally:
            pg("dropdb", "-U", "postgres", db)


def before_upgrade():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()

    def scalar(query):
        return (
            pg("psql", "-U", "postgres", "-At", "-d", "postgres", "-c", query)
            .decode()
            .strip()
        )

    if (
        scalar("select to_regclass('public.alembic_version')")
        and scalar("select version_num from alembic_version") != head
    ):
        snapshot(True)


if __name__ == "__main__":
    snapshot(True)
