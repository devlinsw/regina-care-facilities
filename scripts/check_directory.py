#!/usr/bin/env python3
"""Run CareMap data, duplicate, unit, and browser release checks.

Use --data-only when the local browser runtime or pinned Leaflet test assets are
not available. A full run fails when browser prerequisites are missing.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(label: str, command: list[str], *, env: dict[str, str] | None = None) -> bool:
    print(f"\n== {label} ==", flush=True)
    result = subprocess.run(command, cwd=ROOT, env=env, check=False)
    print(f"RESULT: {'PASS' if result.returncode == 0 else 'FAIL'} ({result.returncode}): {' '.join(command)}",
          flush=True)
    return result.returncode == 0


def verify_browser_assets() -> bool:
    manifest = ROOT / "browser_tests/SHA256SUMS"
    missing = []
    mismatched = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, relative = line.split(maxsplit=1)
        path = ROOT / relative
        if not path.is_file():
            missing.append(relative)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            mismatched.append(relative)
    if missing:
        print("BLOCKED: browser assets missing: " + ", ".join(missing), flush=True)
    if mismatched:
        print("BLOCKED: browser asset digest mismatch: " + ", ".join(mismatched), flush=True)
    return not missing and not mismatched


def run_browser_smoke(env: dict[str, str]) -> bool:
    """Serve the actual site on an ephemeral loopback port for browser checks."""
    server_code = (
        "from functools import partial; from http.server import "
        "SimpleHTTPRequestHandler,ThreadingHTTPServer; "
        f"s=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory={str(ROOT / 'site')!r})); "
        "print(s.server_port,flush=True); s.serve_forever()"
    )
    server = subprocess.Popen([sys.executable, "-c", server_code], cwd=ROOT,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        assert server.stdout is not None
        port = server.stdout.readline().strip()
        if not port.isdigit():
            print("BLOCKED: could not start the loopback site server", flush=True)
            return False
        browser_env = env.copy()
        browser_env["CAREMAP_BROWSER_ORIGIN"] = f"http://127.0.0.1:{port}/"
        browser_env["CAREMAP_MAP_FALLBACK_ONLY"] = "1"
        return run("Chromium directory interaction smoke test (map fallback)",
                   ["node", "tests/browser.cjs"], env=browser_env)
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-only", action="store_true",
                        help="run data and offline checks; omit browser checks")
    args = parser.parse_args()

    checks = [
        ("site data validation", [sys.executable, "-B", "scripts/validate_site_data.py"]),
        ("duplicate report freshness", [sys.executable, "-B", "scripts/report_duplicates.py", "--check"]),
        ("Python regression suite", [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"]),
        ("card rendering regressions", ["node", "--test", "tests/test_card_rendering.cjs"]),
    ]
    success = True
    for label, command in checks:
        success = run(label, command) and success

    if not args.data_only:
        if not verify_browser_assets():
            success = False
        browser_env = os.environ.copy()
        chromium = browser_env.get("CHROMIUM_PATH")
        if chromium and not Path(chromium).is_file():
            print(f"BLOCKED: CHROMIUM_PATH does not exist: {chromium}", flush=True)
            success = False
        success = run("offline browser accessibility suite",
                      [sys.executable, "-B", "-m", "unittest", "discover", "-s", "browser_tests", "-v"]) and success
        success = run_browser_smoke(browser_env) and success
    print("\nRELEASE CHECKS: " + ("PASS" if success else "FAIL / BLOCKED"), flush=True)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
