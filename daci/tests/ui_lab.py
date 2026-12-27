"""Browser layout checks served against disposable fictional records only."""

import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from flask import Flask, Response, send_from_directory
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from web3 import Web3
from daci import create_app


def instrument(app):
    """Package the same Flask-rendered documents into isolated viewport fixtures."""
    lab = Flask("daci-ui-lab", static_folder=None)

    def page(path, role=None):
        c = app.test_client()
        if role:
            with c.session_transaction() as s:
                s.update(
                    role=role, login="registrar" if role == "admin" else "DEMO-2201"
                )
        result = c.get(path)
        if result.status_code != 200:
            raise RuntimeError("Missing QA fixture: " + path)
        return result.get_data(as_text=True)

    pages = {
        "home": page("/"),
        "admin": page("/admin", "admin"),
        "register": page("/admin/register", "admin"),
        "student": page("/student", "student"),
        "verify": page("/verify"),
        "login": page("/student/login"),
        "wallet": page("/admin/records/DEMO-2201", "admin"),
    }
    pages["reduced"] = pages["home"].replace(
        "<head>", "<head><script src='/__qa/pref.js'></script>"
    )

    @lab.get("/")
    def index():
        return send_from_directory(ROOT / "tests", "browser.html")

    @lab.get("/checks.js")
    def checks():
        return send_from_directory(ROOT / "tests", "browser.js")

    @lab.get("/pref.js")
    def preference():
        return Response(
            """const realMatch=window.matchMedia.bind(window);
window.matchMedia=q=>{const m=realMatch(q);return q.includes('prefers-reduced-motion')?
{matches:true,media:q,addEventListener(){},removeEventListener(){}}:m;};""",
            mimetype="application/javascript",
        )

    @lab.get("/page/<name>")
    def fixture(name):
        return (pages[name], 200) if name in pages else ("Missing fixture", 404)

    app.wsgi_app = DispatcherMiddleware(app.wsgi_app, {"/__qa": lab})


def main():
    parse = argparse.ArgumentParser()
    parse.add_argument("--port", type=int, default=5012)
    args = parse.parse_args()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        rpcport = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as folder, open(os.devnull, "w") as quiet:
        os.environ.update(DACI_DATA=folder, DACI_RPC=f"http://127.0.0.1:{rpcport}")
        p = subprocess.Popen(
            [
                "node",
                str(ROOT / "node_modules/hardhat/dist/src/cli.js"),
                "node",
                "--hostname",
                "127.0.0.1",
                "--port",
                str(rpcport),
            ],
            cwd=ROOT,
            stdout=quiet,
            stderr=quiet,
        )
        try:
            w3 = Web3(Web3.HTTPProvider(os.environ["DACI_RPC"]))
            for _ in range(100):
                if w3.is_connected():
                    break
                time.sleep(0.15)
            subprocess.run(
                [sys.executable, "manage.py", "init", "--demo"],
                cwd=ROOT,
                check=True,
                stdout=quiet,
            )
            app = create_app()
            instrument(app)
            print(
                f"Open http://127.0.0.1:{args.port}/__qa/ and choose Run browser checks.",
                flush=True,
            )
            app.run(host="127.0.0.1", port=args.port, debug=False)
        finally:
            p.terminate()
            p.wait(timeout=10)


if __name__ == "__main__":
    main()
