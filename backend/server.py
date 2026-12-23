import argparse
import socket
import sys

import uvicorn

from .api import create_app

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    bind = parser.add_mutually_exclusive_group(required=True)
    bind.add_argument("--port", type=int)
    bind.add_argument("--listener", type=int)
    if sys.platform == "win32":
        bind.add_argument("--shared-listener", action="store_true")
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    config = uvicorn.Config(
        create_app(static=not args.api_only),
        host="127.0.0.1",
        port=args.port or 0,
        access_log=False,
    )
    server = uvicorn.Server(config)
    if args.port is None:
        listener = (
            socket.socket(fileno=args.listener)
            if args.listener is not None
            else socket.fromshare(sys.stdin.buffer.read())
        )
        with listener:
            if listener.getsockname()[0] != "127.0.0.1":
                parser.error("only loopback listeners are supported")
            server.run(sockets=[listener])
    else:
        server.run()
