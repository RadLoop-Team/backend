"""Integration checks on a new disposable Compose project, never the user's volume."""

import os
import secrets
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from scripts import dev


class Development(unittest.TestCase):
    def test_missing_credentials_never_creates_another_project(self):
        with TemporaryDirectory() as tmp, patch.object(dev, "HOME", Path(tmp)):
            (dev.HOME / "initialized").write_text("previous")
            with self.assertRaises(RuntimeError):
                dev.settings(create=True)
            self.assertFalse((dev.HOME / "private.json").exists())

    def test_wrong_revision_does_not_migrate(self):
        with (
            patch.object(dev, "engine"),
            patch.object(dev, "inspect") as inspector,
            patch.object(dev, "ready", return_value=False),
            patch.object(dev.command, "upgrade") as upgrade,
        ):
            inspector.return_value.get_table_names.return_value = ["alembic_version"]
            with self.assertRaisesRegex(RuntimeError, "迁移版本"):
                dev.prepare()
            upgrade.assert_not_called()

    def test_restart(self):
        dev.local_docker()
        with (
            TemporaryDirectory() as tmp,
            patch.object(dev, "HOME", Path(tmp)),
            patch.dict(os.environ),
        ):
            config = dev.settings(create=True)
            password = "123456"
            os.environ["RADLOOP_ENV"] = "test"
            os.environ["RADLOOP_DATABASE_URL"] = "invalid://unused"
            with socket.socket() as reserved:
                reserved.bind(("127.0.0.1", 0))
                port = reserved.getsockname()[1]
                with self.assertRaises(OSError):
                    dev.serve(port, True)
            try:
                for index in range(2):
                    code = """from scripts import dev
import sys
from pathlib import Path
dev.HOME=Path(sys.argv[1])
with dev.exclusive():
    dev.serve(int(sys.argv[2]),sys.argv[3]=='0' or not (dev.WEB/'dist/index.html').is_file())
"""
                    proc = subprocess.Popen(
                        [sys.executable, "-B", "-c", code, tmp, str(port), str(index)],
                        stdin=subprocess.DEVNULL,
                        text=True,
                    )
                    try:
                        with httpx.Client(
                            base_url=f"http://127.0.0.1:{port}",
                            trust_env=False,
                            timeout=10,
                        ) as client:
                            for _ in range(120):
                                self.assertIsNone(proc.poll())
                                if (dev.HOME / "active").exists():
                                    try:
                                        if client.get("/ready").status_code == 200:
                                            break
                                    except httpx.TransportError:
                                        pass
                                time.sleep(0.5)
                            else:
                                self.fail("API timeout")
                            if index and (dev.WEB / "dist/index.html").is_file():
                                self.assertEqual(client.get("/").status_code, 200)
                            login = client.post(
                                "/api/v1/auth/login",
                                json={
                                    "method": "PASSWORD",
                                    "account": "admin",
                                    "password": password,
                                },
                                headers={"Idempotency-Key": secrets.token_hex(16)},
                            )
                            self.assertEqual(login.status_code, 200)
                            if index == 0:
                                token = login.json()["data"]["token"]
                                headers = {"Authorization": "Bearer " + token}
                                me = client.get("/api/v1/auth/me", headers=headers)
                                updated = secrets.token_urlsafe(16)
                                changed = client.post(
                                    "/api/v1/auth/change-password",
                                    json={
                                        "expectedVersion": me.json()["data"]["version"],
                                        "currentPassword": password,
                                        "newPassword": updated,
                                    },
                                    headers={
                                        **headers,
                                        "Idempotency-Key": secrets.token_hex(16),
                                    },
                                )
                                self.assertEqual(changed.status_code, 200)
                                password = updated
                            with self.assertRaises(RuntimeError), dev.exclusive():
                                self.fail("second owner")
                        dev.stop_service()
                        self.assertEqual(proc.wait(15), 0)
                    finally:
                        if proc.poll() is None:
                            proc.terminate()
                            proc.wait(15)
                with dev.database(config) as cid:
                    self.assertEqual(dev.snapshot(cid).splitlines()[1:], ["5", "1"])
                    dev.backup(cid)
                    self.assertEqual(
                        len(list((dev.HOME / "backups").glob("*.sha256"))), 1
                    )
            finally:
                dev.compose(config, "down", "--volumes")

    def test_owner_crash(self):
        dev.local_docker()
        code = """from scripts.isolate import temporary_database
import os
with temporary_database() as (cid,_):
    print(cid,flush=True)
    os._exit(0)
"""
        # The monitor inherits stdout, so only wait for the first line.
        with subprocess.Popen(
            [sys.executable, "-B", "-c", code], stdout=subprocess.PIPE, text=True
        ) as child:
            cid = child.stdout.readline().strip()
            self.assertRegex(cid, "^[a-f0-9]{64}$")
        for _ in range(40):
            if not dev.docker("ps", "-aq", "--filter", "id=" + cid):
                return
            time.sleep(0.5)
        self.fail("temporary database survived owner exit")
