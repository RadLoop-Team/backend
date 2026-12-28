"""Only for a freshly migrated, explicitly isolated demonstration database."""

import os
import sys
from getpass import GetPassWarning, getpass
from warnings import catch_warnings, simplefilter

from sqlalchemy.orm import Session

from .contracts import schema
from .db import engine, ready
from .models.identity import Account, Department, Policy, Settings
from .services.auth import isolated, passwords
from .services.core import insert, one

DEVELOPMENT_PASSWORD = "123456"
STAFF = (
    ("admin", "虚构管理员", "ADMIN", ""),
    ("doc", "虚构甲医生", "DOCTOR", "manager"),
    ("docb", "虚构乙医生", "DOCTOR", "manager"),
    ("nurse", "虚构甲护士", "NURSE", "duty"),
    ("nurseb", "虚构乙护士", "NURSE", "duty"),
)


def initial_password(*, context=""):
    """Only dedicated local launchers supply a fallback context."""
    environment = os.environ.get("RADLOOP_ENV", context).strip().lower()
    if environment in {"local", "development", "test"}:
        return DEVELOPMENT_PASSWORD
    if not sys.stdin.isatty():
        raise RuntimeError("请在交互终端设置员工口令")
    with catch_warnings():
        simplefilter("error", GetPassWarning)
        try:
            value = getpass("首次设置员工口令（12–64 字符，不回显） ")
        except (GetPassWarning, EOFError) as exc:
            raise RuntimeError("无法安全读取口令") from exc
    if not 12 <= len(value) <= 64:
        raise ValueError("口令长度不符")
    return value


def initialize_staff(password):
    initialize(
        [(login, name, role, password, duty) for login, name, role, duty in STAFF]
    )


def initialize(users):
    if not (isolated() and engine().url.database == "radloop_test" and ready()):
        raise RuntimeError("Only for isolated, migrated databases")
    with Session(engine()) as db, db.begin():
        if one(db, Settings):
            raise RuntimeError("Already initialized")
        for role, grants in schema()["x-role-ceilings"].items():
            scope = {
                "DOCTOR": "PATIENTS",
                "NURSE": "TASKS",
                "PATIENT": "SELF",
                "ADMIN": "ORGANIZATION",
            }[role]
            insert(db, Policy, id=role, role=role, permissions=grants, scope=scope)
        dep = insert(db, Department, name="虚构影像科", code="DEMO")
        for login, name, role, password, designation in users:
            u = insert(
                db,
                Account,
                account=login,
                name=name,
                roles=[role],
                department_id=dep.id,
                password_hash=passwords.hash(password),
            )
            if designation == "manager":
                dep.manager_ids = dep.manager_ids + [u.id]
            if designation == "duty":
                dep.duty_ids = dep.duty_ids + [u.id]
        insert(
            db,
            Settings,
            id="site",
            data={
                "hospital": "影迹虚构医院",
                "contact": "科室值守队列",
                "sessionMinutes": 60,
                "reminderDays": 3,
                "notifications": True,
                "maxFileMB": 5,
                "aiEnabled": True,
                "model": "服务端配置",
            },
        )
