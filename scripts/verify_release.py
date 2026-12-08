"""Run the repeatable release checks against isolated SQLite databases."""

import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def run(command: list[str], *, env: dict[str, str]) -> None:
    print(f"\n> {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def smoke_test(env: dict[str, str], temporary_dir: Path) -> None:
    database_path = temporary_dir / "smoke.sqlite3"
    database_url = f"sqlite:///{database_path.as_posix()}"
    database_env = {**env, "DATABASE_URL": database_url, "DJANGO_USE_SQLITE": "false"}
    run([PYTHON, "manage.py", "migrate", "--noinput"], env=database_env)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    server = subprocess.Popen(
        [PYTHON, "manage.py", "runserver", f"127.0.0.1:{port}", "--noreload"],
        cwd=ROOT,
        env=database_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    smoke_passed = False
    try:
        url = f"http://127.0.0.1:{port}/"
        deadline = time.monotonic() + 30
        while True:
            if server.poll() is not None:
                raise RuntimeError(f"runserver exited with code {server.returncode}")
            try:
                with urllib.request.urlopen(url, timeout=2) as response:
                    if response.status != 200:
                        raise RuntimeError(f"Smoke request returned HTTP {response.status}")
                    print(f"\n> GET {url}: HTTP {response.status}", flush=True)
                    smoke_passed = True
                    break
            except urllib.error.HTTPError as error:
                raise RuntimeError(f"Smoke request returned HTTP {error.code}") from error
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if time.monotonic() >= deadline:
                    raise RuntimeError("runserver did not become ready within 30 seconds")
                time.sleep(0.25)
    finally:
        if server.poll() is None:
            server.terminate()
        try:
            output, _ = server.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            output, _ = server.communicate()
        if not smoke_passed:
            print(output, file=sys.stderr)


def main() -> None:
    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": "",
            "TEST_DATABASE_URL": "",
            "DJANGO_USE_SQLITE": "true",
        }
    )

    run([PYTHON, "manage.py", "check"], env=env)
    run([PYTHON, "manage.py", "makemigrations", "--check", "--dry-run"], env=env)
    run([PYTHON, "manage.py", "test"], env=env)

    with tempfile.TemporaryDirectory(prefix="ors-release-smoke-") as directory:
        smoke_test(env, Path(directory))

    print("\nRelease verification passed.", flush=True)


if __name__ == "__main__":
    main()
