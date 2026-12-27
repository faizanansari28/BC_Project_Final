"""Read the configured registry and construct unsigned calls for the admin wallet."""

import hashlib
import io
import json
import os
import re
import tempfile
import uuid
from pathlib import Path

from flask import current_app
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from web3 import Web3
from web3.exceptions import TransactionNotFound, Web3Exception
from requests.exceptions import RequestException

from .records import ROOT, credential, db, student

ARTIFACT = json.loads((ROOT / "contracts/registry.json").read_text(encoding="utf8"))
MAX_PDF = 5 * 1024 * 1024


class LedgerUnavailable(Exception):
    pass


def hex_value(value):
    return Web3.to_hex(value)


def read_pdf(file, browser_digest=None):
    if not file or not file.filename:
        raise ValueError("Choose a PDF document.")
    data = file.read(MAX_PDF + 1)
    if len(data) > MAX_PDF:
        raise ValueError("Choose a PDF no larger than 5 MiB.")
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
        raise ValueError("This file is not a complete PDF.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted or len(reader.pages) < 1:
            raise ValueError
    except (
        PyPdfError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        OSError,
    ):
        raise ValueError(
            "Choose a readable, unencrypted PDF with at least one page."
        ) from None
    if browser_digest and browser_digest != digest(data):
        raise ValueError(
            "The browser and server fingerprints differ. Select the PDF again."
        )
    return data


def digest(data):
    return hashlib.sha256(data).hexdigest()


def uuid_bytes(value):
    return uuid.UUID(str(value)).bytes


def pdf_path(file_hash):
    if not re.fullmatch("[a-f0-9]{64}", file_hash):
        raise ValueError("Invalid document digest.")
    return Path(current_app.config["DATA"]) / "pdfs" / (file_hash + ".pdf")


def prepare(sid, data):
    file_hash = digest(data)
    if file_hash == "0" * 64:
        raise ValueError("An empty document digest is not accepted.")
    with db():
        db().execute("BEGIN IMMEDIATE")
        if student(sid)["standing"] != "Graduated":
            raise ValueError("Confirm graduation before preparing a degree.")
        old = credential(sid)
        if old and old["digest"] != file_hash:
            raise ValueError("A different document is already sealed for this student.")
        path = pdf_path(file_hash)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temp.write(data)
        try:
            os.replace(temp.name, path)
        finally:
            Path(temp.name).unlink(missing_ok=True)
        if not old:
            db().execute(
                "INSERT INTO credentials (id,student_id,digest) VALUES (?,?,?)",
                (str(uuid.uuid4()), sid, file_hash),
            )
    return credential(sid)


def network():
    """Pin the chain ID, deployment block, runtime bytecode, and university wallet."""
    try:
        config_path = Path(current_app.config["DATA"]) / "network.json"
        config = json.loads(config_path.read_text(encoding="utf8"))
        w3 = current_app.config.get("WEB3") or Web3(
            Web3.HTTPProvider(current_app.config["RPC"], request_kwargs={"timeout": 4})
        )
        contract = w3.eth.contract(
            address=Web3.to_checksum_address(config["address"]), abi=ARTIFACT["abi"]
        )
        if (
            w3.eth.chain_id != config["chain_id"]
            or hex_value(w3.eth.get_block(config["block"])["hash"])
            != config["block_hash"]
            or hex_value(w3.eth.get_code(contract.address)) != ARTIFACT["runtime"]
            or contract.functions.university().call() != config["issuer"]
        ):
            raise LedgerUnavailable(
                "The configured registry does not match this chain."
            )
        return w3, contract, config
    except (OSError, ValueError, KeyError, RequestException, Web3Exception) as exc:
        raise LedgerUnavailable(
            "The registry is unavailable. Check the node and deployment configuration."
        ) from exc


def onchain(cid, expected=None, net=None):
    _w3, contract, config = net or network()
    try:
        file_hash, issuer, issued, revoked, status = contract.functions.verify(
            uuid_bytes(cid)
        ).call()
    except (Web3Exception, RequestException, OSError, ValueError) as exc:
        raise LedgerUnavailable(
            "The registry could not answer. Try again after the node is reachable."
        ) from exc
    if status and (
        issuer != config["issuer"] or (expected and file_hash.hex() != expected)
    ):
        raise LedgerUnavailable(
            "The chain and local credential disagree. Verification is paused."
        )
    return dict(
        status=["Not issued", "Valid", "Revoked"][status],
        issuer=issuer if status else None,
        digest=file_hash.hex() if status else None,
        issued=issued,
        revoked=revoked,
    )


def wallet_call(row, action):
    net = network()
    _w3, contract, config = net
    status = onchain(row["id"], row["digest"], net)["status"]
    key = uuid_bytes(row["id"])
    if action == "issue" and status == "Not issued":
        data = contract.encode_abi("issue", args=[key, bytes.fromhex(row["digest"])])
    elif action == "revoke" and status == "Valid":
        data = contract.encode_abi("revoke", args=[key])
    else:
        raise ValueError(
            "This change is unavailable for the current registry status. Refresh the record."
        )
    return dict(
        to=contract.address,
        data=data,
        issuer=config["issuer"],
        chainId=hex(config["chain_id"]),
    )


def confirm_receipt(row, action, tx_hash):
    if action not in ("issue", "revoke") or not re.fullmatch(
        r"0x[a-fA-F0-9]{64}", tx_hash or ""
    ):
        raise ValueError("Enter a valid transaction reference.")
    net = network()
    w3, contract, config = net
    try:
        receipt = w3.eth.get_transaction_receipt(tx_hash)
        if (
            receipt.status != 1
            or receipt.to != contract.address
            or receipt["from"] != config["issuer"]
        ):
            raise ValueError(
                "This transaction did not confirm the requested registry change."
            )
        event = (
            contract.events.Issued() if action == "issue" else contract.events.Revoked()
        )
        from web3.logs import DISCARD

        logs = event.process_receipt(receipt, errors=DISCARD)
        match = any(
            log.address == contract.address
            and log.args.id == uuid_bytes(row["id"])
            and log.args.issuer == config["issuer"]
            and (action != "issue" or log.args.documentHash.hex() == row["digest"])
            for log in logs
        )
        if not match:
            raise ValueError("The receipt does not match this credential and action.")
        status = onchain(row["id"], row["digest"], net)
    except TransactionNotFound:
        return None
    except (RequestException, Web3Exception, OSError) as exc:
        raise LedgerUnavailable(
            "Unable to check the receipt. You can safely retry."
        ) from exc
    column = "issue_tx" if action == "issue" else "revoke_tx"
    with db():
        db().execute(
            f"UPDATE credentials SET {column}=? WHERE id=?",
            (tx_hash.lower(), row["id"]),
        )
    return status
