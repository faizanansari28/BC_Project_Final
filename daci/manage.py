"""Run from the project folder. See README.md for the Windows walkthrough."""

import argparse
import getpass
import json
import os
import secrets
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from web3 import Web3
from werkzeug.security import generate_password_hash
from daci import create_app
from daci import ledger
from daci.records import ROOT, db, register, set_standing, student

DATA = Path(os.environ.get("DACI_DATA", str(ROOT / "instance"))).resolve()
RPC = os.environ.get("DACI_RPC", "http://127.0.0.1:8545")
DEMO_SID = "DEMO-2201"


def connect():
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 12}))
    if not w3.is_connected():
        raise SystemExit(
            "Node unavailable. Start npm run chain, or set DACI_RPC to your testnet RPC."
        )
    return w3


def local_only(w3):
    if (
        urlsplit(RPC).hostname not in ("127.0.0.1", "localhost", "::1")
        or w3.eth.chain_id != 31337
    ):
        raise SystemExit("Local demo tools require loopback RPC and chain ID 31337.")


def save_network(w3, receipt):
    address = receipt.contractAddress
    if (
        receipt.status != 1
        or not address
        or ledger.hex_value(w3.eth.get_code(address)) != ledger.ARTIFACT["runtime"]
    ):
        raise SystemExit("This transaction did not deploy the packaged DACI registry.")
    contract = w3.eth.contract(address=address, abi=ledger.ARTIFACT["abi"])
    config = dict(
        chain_id=w3.eth.chain_id,
        address=address,
        issuer=contract.functions.university().call(),
        block=receipt.blockNumber,
        block_hash=ledger.hex_value(receipt.blockHash),
        deployment_tx=ledger.hex_value(receipt.transactionHash),
    )
    temp = DATA / "network.tmp"
    temp.write_text(json.dumps(config, indent=2), encoding="utf8")
    temp.replace(DATA / "network.json")
    return contract


def provision_admin(password=None):
    with db():
        if db().execute("SELECT 1 FROM admins LIMIT 1").fetchone():
            return
        password = password or secrets.token_urlsafe(15)
        db().execute(
            "INSERT INTO admins VALUES (?,?)",
            ("registrar", generate_password_hash(password)),
        )
    print("Admin login: registrar   Password:", password)


def seed(w3, contract):
    password = secrets.token_urlsafe(13)
    samples = [
        (DEMO_SID, "Amina Rahman", 132, 8, True, True),
        ("DEMO-2202", "Zain Malik", 132, 8, False, False),
        ("DEMO-2203", "Noor Aziz", 132, 8, True, False),
        ("DEMO-2304", "Rayan Shah", 0, 0, False, False),
    ]
    for sid, name, credits, semesters, fyp, disclose in samples:
        existing = student(sid)
        if existing:
            if (
                existing["name"] != name
                or existing["email"] != sid.lower() + "@example.invalid"
            ):
                raise SystemExit(
                    "A demo ID belongs to another record. Use a fresh instance for sample data."
                )
            continue
        register(
            dict(
                id=sid,
                name=name,
                email=sid.lower() + "@example.invalid",
                password=password,
                department="Electrical and Computer Engineering",
                program="BS Computer Engineering",
                batch=2020,
                enrolled="2020-09-01",
                expected="2024-06-30",
                credits=credits,
                target=132,
                semesters=semesters,
                fyp="on" if fyp else "",
                disclose="on" if disclose else "",
                status_public="on" if disclose else "",
                courses="CE101, CE202, CE303, CE404" if credits else "",
            )
        )
    if student(DEMO_SID)["standing"] != "Graduated":
        set_standing(DEMO_SID, "graduate", "2024-06-28")
    row = ledger.prepare(DEMO_SID, (ROOT / "samples/amina-rahman.pdf").read_bytes())
    current = ledger.onchain(row["id"], row["digest"])
    if current["status"] == "Not issued":
        tx = contract.functions.issue(
            ledger.uuid_bytes(row["id"]), bytes.fromhex(row["digest"])
        ).transact({"from": contract.functions.university().call()})
        w3.eth.wait_for_transaction_receipt(tx)
        ledger.confirm_receipt(row, "issue", ledger.hex_value(tx))
    with db():
        db().execute(
            "INSERT OR REPLACE INTO settings VALUES ('example',?)", (row["id"],)
        )
    with db():
        for sid, *_ in samples:
            db().execute(
                "UPDATE students SET password_hash=? WHERE id=?",
                (generate_password_hash(password), sid),
            )
    print("Fictional student login:", DEMO_SID, "  Student password:", password)
    print("Demo credential ID:", row["id"])


def initialize(args):
    w3 = connect()
    if args.command == "init":
        local_only(w3)
    if args.command == "attach" and w3.eth.chain_id != 11155111:
        raise SystemExit("The testnet setup expects Sepolia, chain ID 11155111.")
    if args.fresh and DATA.exists():
        if (
            DATA == ROOT
            or ROOT.is_relative_to(DATA)
            or not (DATA / "registry.sqlite3").is_file()
        ):
            raise SystemExit(
                "Refusing to archive a directory that is not a DACI instance."
            )
        archived = DATA.with_name(
            DATA.name
            + "-archive-"
            + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        )
        DATA.rename(archived)
        print("Previous instance archived at", archived)
    app = create_app()
    with app.app_context():
        if (DATA / "network.json").exists():
            try:
                _, contract, existing = ledger.network()
                if (
                    args.command == "attach"
                    and existing["deployment_tx"].lower() != args.transaction.lower()
                ):
                    raise SystemExit(
                        "This data directory belongs to another deployment. Choose a separate DACI_DATA directory."
                    )
            except ledger.LedgerUnavailable as exc:
                raise SystemExit(
                    "The saved deployment is not on this node. Keep your old data or run init --fresh --demo for a new local demonstration."
                ) from exc
            provision_admin()
            if (
                getattr(args, "demo", False)
                and not db()
                .execute("SELECT 1 FROM settings WHERE key='example'")
                .fetchone()
            ):
                seed(w3, contract)
            print(
                "Existing registry verified. Records preserved. Use reset-password if needed."
            )
            return
        if args.command == "attach":
            receipt = w3.eth.get_transaction_receipt(args.transaction)
        else:
            factory = w3.eth.contract(
                abi=ledger.ARTIFACT["abi"], bytecode=ledger.ARTIFACT["bytecode"]
            )
            txn = factory.constructor().transact({"from": w3.eth.accounts[0]})
            receipt = w3.eth.wait_for_transaction_receipt(txn)
        contract = save_network(w3, receipt)
        provision_admin()
        if getattr(args, "demo", False):
            seed(w3, contract)
        print(
            "Chain",
            w3.eth.chain_id,
            "| Registry",
            contract.address,
            "| Issuer",
            contract.functions.university().call(),
        )


def main():
    parser = argparse.ArgumentParser(description="DACI university credential registry")
    sub = parser.add_subparsers(dest="command", required=True)
    local = sub.add_parser("init", help="Initialize a local Hardhat registry")
    local.add_argument(
        "--demo",
        action="store_true",
        help="Create four fictional records and one real on-chain sample",
    )
    local.add_argument(
        "--fresh",
        action="store_true",
        help="Archive the entire previous instance first",
    )
    remote = sub.add_parser(
        "attach", help="Attach to the packaged contract deployed on Sepolia"
    )
    remote.add_argument(
        "transaction",
        help="Deployment transaction hash, not an account or contract address",
    )
    remote.add_argument("--fresh", action="store_true")
    serve = sub.add_parser("serve", help="Start the Flask portal server")
    serve.add_argument("--port", type=int, default=int(os.environ.get("PORT", "5000")))
    reset = sub.add_parser("reset-password", help="Local operator recovery")
    reset.add_argument("role", choices=["admin", "student"])
    reset.add_argument("login")
    args = parser.parse_args()
    if args.command in ("init", "attach"):
        initialize(args)
    elif args.command == "serve":
        create_app().run(
            host=os.environ.get("DACI_BIND", "127.0.0.1"), port=args.port, debug=False
        )
    else:
        app = create_app()
        with app.app_context():
            password = getpass.getpass("New password (10–128 characters): ")
            if not 10 <= len(password) <= 128:
                raise SystemExit("Length must be 10–128.")
            table, key = (
                ("admins", "login") if args.role == "admin" else ("students", "id")
            )
            identity = (
                args.login.lower() if args.role == "admin" else args.login.upper()
            )
            with db():
                cursor = db().execute(
                    f"UPDATE {table} SET password_hash=? WHERE {key}=?",
                    (generate_password_hash(password), identity),
                )
                if cursor.rowcount != 1:
                    raise SystemExit("Account not found.")
            print("Password updated.")


if __name__ == "__main__":
    main()
