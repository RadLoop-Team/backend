"""Temporary PostgreSQL 16. Never accept a caller-supplied database URL for tests."""

import os
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager

import psycopg


def watch(container):
    # A closing pipe also signals abrupt termination of the owning test process.
    sys.stdin.buffer.read()
    subprocess.run(
        ["docker", "stop", "--timeout", "5", container],
        stdout=subprocess.DEVNULL,
        check=True,
    )


@contextmanager
def temporary_database():
    name = "radloop-p2-" + secrets.token_hex(8)
    password = secrets.token_urlsafe(32)
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--detach",
            "--name",
            name,
            "--label",
            "radloop.purpose=temporary",
            "--env",
            "POSTGRES_PASSWORD",
            "--env",
            "POSTGRES_DB=radloop_test",
            "--tmpfs",
            "/var/lib/postgresql/data:rw,size=512m",
            "--publish",
            "127.0.0.1::5432",
            "postgres:16-alpine",
        ],
        env={**os.environ, "POSTGRES_PASSWORD": password},
        text=True,
    ).strip()
    watcher = None
    try:
        watcher = subprocess.Popen(
            [sys.executable, "-B", "-m", "scripts.isolate", container],
            stdin=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            start_new_session=os.name != "nt",
        )
        result = subprocess.check_output(
            ["docker", "port", container, "5432/tcp"], text=True
        )
        port = int(result.strip().split(":")[-1])
        url = f"postgresql://postgres:{password}@127.0.0.1:{port}/radloop_test"
        for _ in range(100):
            try:
                with psycopg.connect(url, connect_timeout=2) as db:
                    assert (
                        db.execute("select current_database()").fetchone()[0]
                        == "radloop_test"
                    )
                break
            except psycopg.OperationalError:
                time.sleep(0.25)
        else:
            raise RuntimeError("isolated PostgreSQL not ready")
        yield container, url.replace("postgresql:", "postgresql+psycopg:")
    finally:
        if watcher:
            watcher.stdin.close()
            watcher.wait(timeout=30)
        if not watcher or watcher.returncode:
            subprocess.run(
                ["docker", "stop", "--timeout", "5", container],
                stdout=subprocess.DEVNULL,
                check=True,
            )


@contextmanager
def postgres():
    with temporary_database() as (_, url):
        yield url


if __name__ == "__main__":
    import re

    cid = sys.argv[1]
    if (
        not re.fullmatch("[0-9a-f]{64}", cid)
        or subprocess.check_output(
            [
                "docker",
                "inspect",
                "--format",
                '{{index .Config.Labels "radloop.purpose"}}',
                cid,
            ],
            text=True,
        ).strip()
        != "temporary"
    ):
        raise SystemExit("Not a RadLoop temporary container")
    watch(cid)
