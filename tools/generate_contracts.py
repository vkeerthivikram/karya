"""Generate the web client's wire types without connecting to a database."""

import os, sys, subprocess, json, tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0, str(root))
os.environ["DATABASE_URL"] = "sqlite://"
from main import app

with tempfile.TemporaryDirectory() as directory:
    spec = Path(directory) / "api.json"
    spec.write_text(json.dumps(app.openapi()))
    subprocess.run(
        [
            "tools/contracts/node_modules/.bin/openapi-typescript",
            str(spec),
            "-o",
            "src/api.generated.ts",
        ],
        check=True,
    )
