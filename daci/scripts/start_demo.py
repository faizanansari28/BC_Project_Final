"""Windows launcher. The blockchain stays in its own window when Flask stops."""

import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from web3 import Web3

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
node = Web3(Web3.HTTPProvider("http://127.0.0.1:8545", request_kwargs={"timeout": 1}))
if os.environ.get("DACI_RPC", "http://127.0.0.1:8545") != "http://127.0.0.1:8545":
    sys.exit(
        "Start-DACI is for the local demonstration. Follow README.md for a testnet."
    )
if not node.is_connected():
    subprocess.Popen(
        ["cmd.exe", "/k", "npm.cmd", "run", "chain"],
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
    for _ in range(45):
        if node.is_connected():
            break
        time.sleep(1)
if not node.is_connected():
    sys.exit("Hardhat did not start. Check the node window.")
subprocess.run([sys.executable, "manage.py", "init", "--demo"], check=True)
print("Open http://127.0.0.1:5000  |  Keep both windows open.", flush=True)
from threading import Timer

Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
subprocess.run([sys.executable, "manage.py", "serve"], check=True)
