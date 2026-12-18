"""Run the isolated PostgreSQL / Mailpit workspace. Never imported by the cloud image."""

import os, subprocess, sys, secrets, time, pathlib
from cryptography.fernet import Fernet

root = pathlib.Path(__file__).resolve().parent
os.chdir(root)
if any(os.getenv(n) for n in ("K_SERVICE", "DATABASE_URL")):
    raise RuntimeError("Use a clean local shell without database or cloud overrides.")
os.umask(0o077)
from dotenv import dotenv_values

# Read server keys only. Never source the file or import DB, shell or cloud overrides.
env_path = root / ".env"
if env_path.exists():
    if env_path.is_symlink() or env_path.stat().st_mode & 0o077:
        raise RuntimeError("Use a private .env file with chmod 600 .env")
    values = dotenv_values(env_path, interpolate=False)
    for key in (
        "RESEND_KEY",
        "RESEND_WEBHOOK_SECRET",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "ANTHROPIC_API_KEY",
        "COMPATIBLE_API_KEY",
        "APPROVED_AI_BASE",
    ):
        if values.get(key):
            os.environ.setdefault(key, values[key])
folder = root / ".local" / "workspace"
folder.mkdir(parents=True, exist_ok=True)


def private(name, value):
    path = folder / name
    if not path.exists():
        with path.open("x") as f:
            f.write(value)
    return path.read_text()


pw = private("postgres", secrets.token_hex(32))
private("vault", Fernet.generate_key().decode())


def run(*args, **kw):
    return subprocess.run(["docker", *args], check=True, **kw)


def service(name, *args):
    name = "karya-local-" + name
    known = subprocess.run(
        [
            "docker",
            "inspect",
            "--format",
            '{{index .Config.Labels "karya.local"}}',
            name,
        ],
        capture_output=True,
        text=True,
    )
    if known.returncode:
        run(
            "run",
            "--detach",
            "--label",
            "karya.local=workspace",
            "--restart",
            "no",
            "--name",
            name,
            *args,
            env=dict(os.environ, POSTGRES_PASSWORD=pw),
        )
    else:
        if known.stdout.strip() != "workspace":
            raise RuntimeError("Container name already in use")
        run("start", name)


service(
    "postgres",
    "-e",
    "POSTGRES_PASSWORD",
    "-p",
    "127.0.0.1:55498:5432",
    "-v",
    "karya-local-store:/var/lib/postgresql/data",
    "postgres:17-alpine",
)
for _ in range(60):
    if (
        subprocess.run(
            [
                "docker",
                "exec",
                "karya-local-postgres",
                "pg_isready",
                "-U",
                "postgres",
                "-h",
                "127.0.0.1",
            ],
            capture_output=True,
        ).returncode
        == 0
    ):
        break
    time.sleep(0.5)
os.environ.update(
    DATABASE_URL=f"postgresql+psycopg://postgres:{pw}@127.0.0.1:55498/postgres",
    KARYA_WORKSTATION="1",
)
from local_backup import before_upgrade

before_upgrade()
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
os.execv(
    sys.executable,
    [
        sys.executable,
        "-m",
        "uvicorn",
        "workstation:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8177",
        "--no-access-log",
    ],
)
