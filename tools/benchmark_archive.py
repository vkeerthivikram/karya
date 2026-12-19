"""Paired, in-process timing of the bulk archive endpoint on a fresh local DB.

Run migrations first in a disposable database named perf_archive.
The fixture writes 30,000 synthetic tasks. Drop the database afterwards.
"""

import argparse
import hashlib
import json
import os
import random
import secrets
import statistics
import subprocess
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import insert, text
from sqlalchemy.engine import make_url

db = make_url(os.environ["DATABASE_URL"])
if (
    db.get_backend_name() != "postgresql"
    or db.host != "127.0.0.1"
    or db.database != "perf_archive"
    or os.getenv("K_SERVICE")
    or os.getenv("KARYA_DEMO")
):
    raise RuntimeError("Use a fresh migrated loopback database named perf_archive")

import main
from models import Project, User, Task, Member, Session, WebSession

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--baseline", default="920a2bd482b1a76f5bf9307e3d83e403cc3d0b3c")
parser.add_argument("--pairs", type=int, default=12)
args = parser.parse_args()
if not 4 <= args.pairs <= 40:
    parser.error("--pairs must be from 4 to 40")

# Use the reference bulk implementation at the given local Git commit.
# Everything else, including server objects and database schema, is shared.
ref = subprocess.check_output(
    ["git", "rev-parse", "--verify", "--end-of-options", args.baseline + "^{commit}"],
    text=True,
).strip()
source = subprocess.check_output(["git", "show", ref + ":collaboration.py"])
old = ModuleType("archive_baseline")
exec(compile(source, ref + ":collaboration.py", "exec"), old.__dict__)
new = main.work.bulk
fixtures = [(50, 200), (100, 200), (50, 3840), (100, 3840)]
rng = random.Random(117)
alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -."
sizes = [("before", old.bulk), ("after", new)]
samples = {(size, width, side): [] for size, width in fixtures for side, _ in sizes}
stamp = int(time.time())
npairs = args.pairs
with Session.begin() as s:
    for table in ("users", "projects", "tasks", "events", "command_receipts"):
        if s.scalar(text(f"select exists(select 1 from {table})")):
            raise RuntimeError("Expected an empty benchmark database")
    me = User(
        name="Bench",
        uid="bench-archive",
        email="bench-archive@karya.test",
        role="manager",
    )
    s.add(me)
    s.flush()
    uid = me.id
    ps = [Project(name=f"Fixture {width}", manager=uid) for width in (200, 3840)]
    s.add_all(ps)
    s.flush()
    pid_for_width = dict(zip((200, 3840), (p.id for p in ps)))
    s.add_all([Member(project=p.id, user=uid, active=True) for p in ps])
    for width, pid in pid_for_width.items():
        entries = []
        for i in range(15000):
            # Vary the longer bodies to avoid tiny compressed test rows.
            body = "".join(rng.choices(alphabet, k=width))
            entries.append(
                dict(
                    project=pid,
                    creator=uid,
                    owner=uid,
                    rank=i,
                    title=f"Review report {i}",
                    body=body,
                    due=stamp + 360000,
                    status=["To do", "In progress", "Done"][i % 3],
                    details={"label": "Data", "custom": "Sample"},
                )
            )
        s.execute(insert(Task), entries)
    tokens = secrets.token_urlsafe(40)
    s.add(
        WebSession(
            digest=hashlib.sha256(tokens.encode()).hexdigest(),
            user_id=uid,
            authenticated=stamp,
            expires=stamp + main.LIFETIME,
            local=False,
        )
    )
    s.execute(text("ANALYZE tasks"))
email = "bench-archive@karya.test"
with (
    TestClient(
        main.app,
        base_url="https://testserver",
        headers={"x-karya": "1"},
        cookies={"__session": tokens},
    ) as c,
    patch.object(
        main.auth,
        "get_user",
        return_value=SimpleNamespace(
            disabled=False,
            email_verified=True,
            email=email,
            tokens_valid_after_timestamp=0,
        ),
    ),
    patch.object(main, "enqueue"),
    patch.object(main.commands, "now", side_effect=lambda: stamp + seq * 61),
):
    seq = 0
    for pair in range(npairs + 2):
        for size, width in fixtures[:: 1 if pair % 2 else -1]:
            pid = pid_for_width[width]
            with Session() as s:
                active = s.execute(
                    text(
                        "select id, version, body from tasks where project=:pid and archived='' order by rank, id limit :n"
                    ),
                    dict(pid=pid, n=size),
                ).all()
            # Validate arbitrary user order, not database lock order.
            active.reverse()
            body = dict(
                project=pid,
                action="archive",
                items=[{"id": r.id, "version": r.version} for r in active],
            )
            for side, func in sizes[:: 1 if pair % 2 else -1]:
                main.work.bulk = func
                seq += 1
                h = {"Idempotency-Key": f"paired-run-{seq}"}
                if size == 50:
                    h["X-Karya-View"] = f"list:{pid}:1"
                start = time.perf_counter_ns()
                res = c.post("/api/do/bulk", json=body, headers=h)
                elapsed = (time.perf_counter_ns() - start) / 1e6
                out = res.raise_for_status().json()
                assert [row["id"] for row in out["changed"]] == [r.id for r in active]
                assert [row["task"] for row in out["events"]] == [r.id for r in active]
                assert all(
                    row["archived"] == "archive"
                    and row["body"] == r.body
                    and row["version"] == r.version + 1
                    and row["wake"] is None
                    for row, r in zip(out["changed"], active)
                )
                assert len(out.get("refill", {}).get("tasks", [])) == (
                    50 if size == 50 else 0
                )
                if pair >= 2:
                    samples[size, width, side].append(elapsed)
                # Restore the exact synthetic batch; keep append-only events.
                # The harness advances the receipt rate-window clock between writes.
                with Session.begin() as s:
                    s.execute(
                        text(
                            "UPDATE tasks SET archived='', version=version-1 WHERE project=:pid AND id=ANY(:ids)"
                        ),
                        dict(pid=pid, ids=[r.id for r in active]),
                    )
for size, width in fixtures:
    a, b = (samples[size, width, side] for side, _ in sizes)
    print(
        json.dumps(
            dict(
                batch=size,
                width=width,
                baseline=[round(x, 2) for x in a],
                candidate=[round(x, 2) for x in b],
                medians=[round(statistics.median(x), 2) for x in (a, b)],
                wins=sum(y < x for x, y in zip(a, b)),
            )
        )
    )
