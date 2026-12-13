#!/usr/bin/env python3
"""Run the local data, isolated rebuild, and Chromium directory checks."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from validate_site_data import DATA_PATH, GEOCODES, ROOT, SNAPSHOTS, require, validate

LOCAL = ROOT / ".directory-checks"


def main():
    print(f"Python {sys.version.split()[0]}", flush=True)
    committed = validate()
    LOCAL.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="rebuild-", dir=LOCAL) as directory:
        copy = Path(directory)
        (copy / "data").mkdir()
        (copy / "scripts").mkdir()
        for name in (*SNAPSHOTS, GEOCODES):
            shutil.copyfile(ROOT / "data" / name, copy / "data" / name)
        builder = copy / "scripts" / "build_site_data.py"
        shutil.copyfile(ROOT / "scripts" / builder.name, builder)
        sys.stdout.flush()
        subprocess.run([sys.executable, str(builder)], cwd=copy, check=True)
        rebuilt = validate(copy / "data", copy / "site" / DATA_PATH.name)
        # Sorting keys ignores object order while preserving arrays and JSON scalar types.
        require(json.dumps(rebuilt, sort_keys=True) == json.dumps(committed, sort_keys=True),
                "site/facilities.json differs structurally from the isolated rebuild")
    print("PASS: isolated rebuild matches site/facilities.json.", flush=True)

    smoke = ROOT / "tests" / "directory_smoke.py"
    venv = LOCAL / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = venv if venv.is_file() else sys.executable
    env = os.environ.copy()
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(LOCAL / "browsers")
    (LOCAL / "tmp").mkdir(exist_ok=True)
    env.update(dict.fromkeys(("TMPDIR", "TMP", "TEMP"), str(LOCAL / "tmp")))
    subprocess.run([str(python), str(smoke)], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"FAIL: {error}") from error
