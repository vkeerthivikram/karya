"""Disposable Compose demo only. Never point the seed at a user workspace."""

from pathlib import Path
import json
import os
import secrets
import sys
from sqlalchemy.engine import make_url

url = make_url(os.environ["DATABASE_URL"])
if (
    (url.host, url.port, url.database) != ("127.0.0.1", 55571, "karya_sandbox")
    or os.getenv("K_SERVICE")
    or os.getenv("KARYA_SMTP_PORT") != "11071"
    or os.getenv("KARYA_EXTERNAL_WORKER") != "1"
):
    raise SystemExit("Use tools/demo.sh")


def seed():
    from workstation import Account, ph, vault
    from models import Config, Project, Member, User, Task, Session, now, Completion
    import pyotp

    with Session.begin() as s:
        if s.query(User).count():
            return
        if not s.get(Config, 1):
            s.add(Config(id=1))
        credentials = {}
        users = []
        for name, role in [
            ("Jess", "admin"),
            ("Asha", "manager"),
            ("Noor", "member"),
            ("Ravi", "member"),
        ]:
            email = name.lower() + "@example.invalid"
            password = secrets.token_urlsafe(24)
            secret = pyotp.random_base32()
            credentials[name] = dict(email=email, password=password, seed=secret)
            s.add(
                Account(
                    email=email,
                    password=ph.hash(password),
                    seed=vault.encrypt(secret.encode()).decode(),
                )
            )
            u = User(name=name, email=email, uid=secrets.token_hex(16), role=role)
            s.add(u)
            users.append(u)
        s.flush()
        admin, lead, researcher, designer = users
        project = Project(
            name="Defence briefing", manager=lead.id, details={"independent": True}
        )
        s.add(project)
        s.flush()
        for u in users[1:]:
            s.add(Member(project=project.id, user=u.id, active=True))

        def task(title, user, days, status="To do", parent=None):
            t = Task(
                title=title,
                owner=user.id,
                creator=lead.id,
                project=project.id,
                due=now() + days * 86400,
                status=status,
                parent=parent,
                wake=None if status == "Done" else now(),
            )
            s.add(t)
            s.flush()
            if status == "Done":
                s.add(Completion(task=t.id, owner=user.id, actor=user.id))
            return t.id

        parent = task("Create a presentation on the defence sector", lead, 6)
        task(
            "Research and collect relevant data", researcher, -1, "In progress", parent
        )
        task("Prepare the presentation", designer, 4, "In progress", parent)
        task("Agree on the audience", lead, 1, "Done")
        task("Confirm source credits", researcher, 2)
        Path(".local/workspace/people.json").write_text(json.dumps(credentials))


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1] == "web":
        import subprocess, uvicorn
        from cryptography.fernet import Fernet

        path = Path(".local/workspace/vault")
        if not path.exists():
            path.write_bytes(Fernet.generate_key())
        subprocess.run(["alembic", "upgrade", "head"], check=True)
        seed()
        uvicorn.run("workstation:app", host="127.0.0.1", port=8177, access_log=False)
    elif sys.argv[1] == "worker":
        import workstation

        workstation.worker()
