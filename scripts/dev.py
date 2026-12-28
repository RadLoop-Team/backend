"""Personal development workspace. No external database URLs or shared volumes."""

import argparse
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from getpass import GetPassWarning, getpass
from warnings import catch_warnings, simplefilter

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from backend.api import create_app
from backend.bootstrap import initialize
from backend.db import ROOT, engine, ready
from scripts.isolate import temporary_database

HOME = ROOT / ".local" / "development"
WEB = ROOT.parent / "frontend"
COMPOSE = ROOT / "compose.dev.yaml"


def docker(*args, env=None):
    return subprocess.check_output(
        ["docker", *args], env=env, text=True, encoding="utf-8"
    ).strip()


def local_docker():
    endpoint = docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if os.getenv("DOCKER_HOST") or not endpoint.startswith(("npipe://", "unix://")):
        raise RuntimeError("请使用本机 Docker 上下文并取消 DOCKER_HOST")


@contextmanager
def exclusive():
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (HOME / "owner.lock").open("a+b") as fp:
        fp.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("开发环境正在运行或维护") from exc
        yield


def settings(create=False):
    path = HOME / "private.json"
    if (HOME / "initialized").exists() and not path.exists():
        raise RuntimeError("原开发库配置缺失，请恢复 private.json，未创建新库")
    if create and not path.exists():
        config = {
            "project": "radloopdev" + secrets.token_hex(8),
            "password": secrets.token_hex(32),
        }
        with path.open("x", encoding="utf-8") as fp:
            json.dump(config, fp)
    config = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(config, dict)
        or not isinstance(config.get("project"), str)
        or not isinstance(config.get("password"), str)
        or not re.fullmatch("radloopdev[a-f0-9]{16}", config["project"])
        or not re.fullmatch("[a-f0-9]{64}", config["password"])
    ):
        raise RuntimeError("本机配置无效")
    return config


def compose(config, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
    env.update(RADLOOP_DEV_DB_SECRET=config["password"], COMPOSE_DISABLE_ENV_FILE="1")
    return docker(
        "compose", "-p", config["project"], "-f", str(COMPOSE), *args, env=env
    )


def first_password():
    if not sys.stdin.isatty():
        raise RuntimeError("首次启动需要交互终端设置员工口令")
    with catch_warnings():
        simplefilter("error", GetPassWarning)
        value = getpass("首次设置五名虚构员工的共用口令（12–64 字符，不回显） ")
    if not 12 <= len(value) <= 64:
        raise ValueError("口令长度不符")
    return value


def prepare():
    if not inspect(engine()).get_table_names():
        if (HOME / "initialized").exists():
            raise RuntimeError("原开发库意外为空，拒绝重新初始化")
        password = first_password()
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
        initialize(
            [
                ("manager", "虚构管理员", "ADMIN", password, ""),
                ("doc", "虚构甲医生", "DOCTOR", password, "manager"),
                ("docb", "虚构乙医生", "DOCTOR", password, "manager"),
                ("nurse", "虚构甲护士", "NURSE", password, "duty"),
                ("nurseb", "虚构乙护士", "NURSE", password, "duty"),
            ]
        )
    if not ready():
        raise RuntimeError("迁移版本不一致，请先备份并核对迁移说明")
    with engine().connect() as db:
        if not db.scalar(text("SELECT count(*) FROM settings WHERE id='site'")):
            raise RuntimeError("已有库未完成初始化，未覆盖原有数据")


@contextmanager
def database(config):
    marker = HOME / "initialized"
    project = config["project"]
    if marker.exists():
        volume = project + "_data"
        purpose = docker(
            "volume", "inspect", "-f", '{{index .Labels "radloop.purpose"}}', volume
        )
        if purpose != "dev-persistent" or marker.read_text() != project:
            raise RuntimeError("数据卷与工作区不匹配")
    previous = {k: v for k, v in os.environ.items() if k.startswith(("PG", "RADLOOP_"))}
    try:
        compose(
            config, "up", "-d", "--no-recreate", "--wait", "--wait-timeout", "60", "db"
        )
        address = compose(config, "port", "db", "5432")
        if not re.fullmatch(r"127\.0\.0\.1:\d+", address):
            raise RuntimeError("数据库端口未限制在本机")
        for key in list(os.environ):
            if key.startswith(("PG", "RADLOOP_")):
                os.environ.pop(key)
        os.environ.update(
            PGPASSWORD=config["password"],
            RADLOOP_ISOLATED="1",
            RADLOOP_DATABASE_URL=f"postgresql+psycopg://postgres@{address}/radloop_test",
        )
        engine.cache_clear()
        yield compose(config, "ps", "-q", "db")
    finally:
        if engine.cache_info().currsize:
            engine().dispose()
        engine.cache_clear()
        for key in list(os.environ):
            if key.startswith(("PG", "RADLOOP_")):
                os.environ.pop(key)
        os.environ.update(previous)
        compose(config, "stop", "db")


def snapshot(cid):
    sql = "SELECT version_num FROM alembic_version; SELECT count(*) FROM account; SELECT count(*) FROM settings;"
    return docker(
        "exec",
        cid,
        "psql",
        "-U",
        "postgres",
        "-d",
        "radloop_test",
        "-At",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        sql,
    )


def backup(cid):
    before = snapshot(cid)
    directory = HOME / "backups"
    directory.mkdir(exist_ok=True)
    path = directory / (
        time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(4) + ".dump"
    )
    with path.open("xb") as fp:
        subprocess.run(
            ["docker", "exec", cid, "pg_dump", "-U", "postgres", "-Fc", "radloop_test"],
            stdout=fp,
            check=True,
        )
    with path.open("rb") as fp:
        checksum = hashlib.file_digest(fp, "sha256").hexdigest()
    with temporary_database() as (scratch, _):
        with path.open("rb") as fp:
            if hashlib.file_digest(fp, "sha256").hexdigest() != checksum:
                raise RuntimeError("备份摘要不一致")
            fp.seek(0)
            subprocess.run(
                [
                    "docker",
                    "exec",
                    "-i",
                    scratch,
                    "pg_restore",
                    "--exit-on-error",
                    "-U",
                    "postgres",
                    "-d",
                    "radloop_test",
                ],
                stdin=fp,
                check=True,
            )
        if snapshot(scratch) != before:
            raise RuntimeError("恢复核验失败，源库未改变")
    path.with_suffix(".sha256").write_text(
        checksum + "  " + path.name + "\n", encoding="ascii"
    )
    print("备份及隔离恢复核验通过", path)


def serve(port, api_only):
    with socket.socket() as listener:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", port))
        config = settings(create=True)
        with database(config):
            prepare()
            if not (HOME / "initialized").exists():
                (HOME / "initialized").write_text(config["project"])
            server = uvicorn.Server(
                uvicorn.Config(create_app(static=not api_only), access_log=False)
            )
            state = HOME / "active"
            token = secrets.token_hex(12)
            stop = HOME / ("stop-" + token)
            state.write_text(f"{token} {port}")
            done = threading.Event()

            def monitor():
                while not done.wait(0.4):
                    if stop.exists():
                        server.should_exit = True
                        return

            threading.Thread(target=monitor, daemon=True).start()
            try:
                print(
                    f"本机开发 http://127.0.0.1:{port}  Ctrl+C 停止并保留数据",
                    flush=True,
                )
                server.run(sockets=[listener])
            finally:
                done.set()
                state.unlink(missing_ok=True)
                stop.unlink(missing_ok=True)


def stop_service():
    state = HOME / "active"
    if state.exists():
        token = state.read_text().partition(" ")[0]
        if not re.fullmatch("[a-f0-9]{24}", token):
            raise RuntimeError("运行标记异常")
        (HOME / ("stop-" + token)).touch()
    for _ in range(60):
        try:
            with exclusive():
                if (HOME / "private.json").exists():
                    compose(settings(), "stop", "db")
                state.unlink(missing_ok=True)
                print("开发服务已停止，数据卷保留")
                return
        except RuntimeError:
            time.sleep(0.5)
    raise RuntimeError("服务仍在运行或维护，请检查启动窗口")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["check", "status", "start", "stop", "backup"]
    )
    parser.add_argument("--port", type=int, default=18182)
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("端口超出范围")
    local_docker()
    if args.action == "status":
        state = HOME / "active"
        if state.exists():
            print(
                "上次登记的 API 端口",
                state.read_text().partition(" ")[2],
                "请访问 /ready 核实",
            )
        if (HOME / "private.json").exists():
            print(compose(settings(), "ps", "-a", "db"))
        else:
            print("尚未建立个人开发库")
        print("临时演练容器（仅列出）")
        print(
            docker(
                "ps",
                "--filter",
                "name=radloop-p2-",
                "--format",
                "{{.Names}} {{.Status}}",
            )
        )
    elif args.action == "stop":
        stop_service()
    elif args.action == "backup":
        if not (HOME / "initialized").exists():
            parser.error("尚无已初始化的个人开发库")
        with exclusive(), database(settings()) as cid:
            backup(cid)
    else:
        if not (WEB / "contracts/openapi.yaml").is_file():
            parser.error("缺少平级前端契约")
        if not args.api_only and not (WEB / "dist/index.html").is_file():
            parser.error(
                "请在 frontend 执行 npm ci 和 npm run build，或指定 --api-only"
            )
        if args.action == "check":
            print(docker("compose", "version"))
            print(docker("version", "--format", "{{.Server.Version}}"))
            subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
        else:
            with exclusive():
                serve(args.port, args.api_only)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from None
