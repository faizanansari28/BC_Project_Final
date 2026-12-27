"""A repeatable end-to-end test against a disposable, real Hardhat chain."""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from web3 import Web3
from werkzeug.security import generate_password_hash
from daci import create_app, ledger
from daci.records import credential, db, student

results = []


def check(name, inputs, expected, actual, reason):
    results.append(
        dict(
            case=name,
            input=inputs,
            expected=expected,
            actual=actual,
            explanation=reason,
        )
    )
    mark = "PASS" if expected == actual else "FAIL"
    print(f"{mark:4}  {name}: {actual}")
    if mark == "FAIL":
        raise AssertionError(f"{name}: expected {expected!r}, got {actual!r}")


def exercise(w3, folder):
    os.environ.update(DACI_DATA=str(folder), DACI_RPC=w3.provider.endpoint_uri)
    initialized = subprocess.run(
        [sys.executable, "manage.py", "init", "--demo"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if initialized.returncode:
        raise RuntimeError(initialized.stderr or "Local initialization failed")
    boot = initialized.stdout
    admin_pw = re.search(r"Admin login: registrar\s+Password: (\S+)", boot)[1]
    student_pw = re.search(r"student login: DEMO-2201\s+Student password: (\S+)", boot)[
        1
    ]
    sample = re.search(r"Demo credential ID: ([\da-f-]+)", boot)[1]
    app = create_app({"TESTING": True})
    admin, learner, public = app.test_client(), app.test_client(), app.test_client()
    pdf = (ROOT / "samples/amina-rahman.pdf").read_bytes()
    second = (ROOT / "samples/noor-aziz.pdf").read_bytes()

    def token(client):
        with client.session_transaction() as session:
            return session["csrf"]

    def post(client, path, data=None, **kw):
        return client.post(path, data={"_csrf": token(client), **(data or {})}, **kw)

    def body(response):
        return response.get_data(as_text=True)

    def fpdf(content):
        return (io.BytesIO(content), "degree.pdf")

    def rpc_post(path, payload=None):
        return admin.post(
            path, json=payload or {}, headers={"X-CSRF-Token": token(admin)}
        )

    def verify(query, file=None, **extra):
        data = {"mode": "credential", "query": query, **extra}
        if file is not None:
            data["pdf"] = fpdf(file)
        response = post(public, "/verify", data)
        return response.status_code, body(response).partition('id="result"')[2]

    def has(fragment, phrases):
        return all(p in fragment for p in phrases)

    def rejected(func, sender):
        try:
            tx = func.transact({"from": sender, "gas": 500000})
            return w3.eth.wait_for_transaction_receipt(tx).status == 0
        except Exception as e:
            if "revert" in str(e).lower():
                return True
            raise

    for client, path in [
        (admin, "/admin/login"),
        (learner, "/student/login"),
        (public, "/verify"),
    ]:
        assert client.get(path).status_code == 200
    check(
        "Admin route gate",
        "Anonymous GET /admin",
        "/admin/login",
        public.get("/admin").location,
        "The registrar workspace requires a session.",
    )
    check(
        "Wrong password",
        "registrar / wrong",
        401,
        post(
            admin, "/admin/login", {"login": "registrar", "password": "wrong"}
        ).status_code,
        "Credentials are checked against the stored hash.",
    )
    check(
        "Admin sign-in",
        "registrar / generated password",
        302,
        post(
            admin, "/admin/login", {"login": "registrar", "password": admin_pw}
        ).status_code,
        "Successful sign-in creates a role-scoped session.",
    )
    page = body(admin.get("/admin"))
    assert "Registrar’s workspace" in page
    check(
        "Student sign-in",
        "DEMO-2201 / generated password",
        302,
        post(
            learner, "/student/login", {"login": "DEMO-2201", "password": student_pw}
        ).status_code,
        "Student ID identifies the private record.",
    )
    check(
        "Student’s read-only workspace",
        "DEMO-2201 → /student",
        True,
        has(body(learner.get("/student")), ["Amina Rahman", "Graduated", "Valid"]),
        "The student sees their own academic and on-chain status.",
    )
    check(
        "FYP blocks graduation",
        "DEMO-2202, all courses and credits complete",
        True,
        has(
            body(admin.get("/admin/records/DEMO-2202")),
            ["Requirements Incomplete", "Final year project", "Incomplete"],
        ),
        "The missing FYP is visible independently of course completion.",
    )
    check(
        "Enrolled student",
        "Zero credits, zero terms",
        True,
        "Enrolled" in body(admin.get("/admin/records/DEMO-2304")),
        "A new student's record starts enrolled.",
    )
    check(
        "Eligible student",
        "All four configurable checks complete",
        True,
        "Eligible for Graduation" in body(admin.get("/admin/records/DEMO-2203")),
        "Eligibility still requires registrar confirmation.",
    )
    r = post(
        admin,
        "/admin/records/DEMO-2202/standing",
        dict(action="graduate", graduated="2024-06-28"),
        follow_redirects=True,
    )
    check(
        "Ineligible graduation rejected",
        "Attempt to graduate DEMO-2202",
        True,
        "Complete all graduation requirements" in body(r),
        "Academic transition is enforced on the server.",
    )
    check(
        "Student cannot issue",
        "Student POST to university wallet route",
        403,
        post(learner, "/admin/records/DEMO-2201/wallet/revoke/call").status_code,
        "A student login cannot authorize a registrar operation.",
    )
    check(
        "Cross-student download blocked",
        "DEMO-2201 requests DEMO-2203 PDF",
        403,
        learner.get("/documents/DEMO-2203").status_code,
        "Route ownership is checked before reading the file.",
    )
    check(
        "Public PDF blocked",
        "Employer opens a private PDF route",
        403,
        public.get("/documents/DEMO-2201").status_code,
        "Only the owner and the registrar may download a degree.",
    )
    check(
        "CSRF rejected",
        "Registrar posts without the session token",
        400,
        admin.post("/admin/records/DEMO-2201/standing").status_code,
        "An authenticated cookie alone cannot submit a change.",
    )
    check(
        "Authorized original download",
        "DEMO-2201 downloads their PDF",
        True,
        learner.get("/documents/DEMO-2201").data == pdf,
        "The privately stored original matches the fixture byte for byte.",
    )
    data = dict(
        id="DEMO-2405",
        name="Demo Example",
        email="demo@example.invalid",
        department="Computing",
        program="BS CE",
        enrolled="2020-01-10",
        expected="2024-01-10",
        batch="2020",
        credits="30",
        target="132",
        semesters="1",
        courses="CE101",
        password="test-password-120",
    )
    check(
        "Register a new student",
        "DEMO-2405, 30/132 credits",
        302,
        post(admin, "/admin/register", data).status_code,
        "The new student is persisted.",
    )
    check(
        "Duplicate registration blocked",
        "Register DEMO-2405 a second time",
        422,
        post(admin, "/admin/register", data).status_code,
        "Student IDs are unique.",
    )
    check(
        "Search by ID",
        "GET /admin?q=DEMO-2405",
        True,
        "Demo Example" in body(admin.get("/admin?q=DEMO-2405")),
        "Search returns the registered row.",
    )
    check(
        "Edit progress",
        "Set earned credits to 70",
        302,
        post(
            admin, "/admin/records/DEMO-2405/edit", dict(data, credits="70")
        ).status_code,
        "Registrar edits flow to SQLite.",
    )
    with app.app_context():
        assert student("DEMO-2405")["credits"] == 70
    post(admin, "/admin/records/DEMO-2405/standing", dict(action="withdraw"))
    check(
        "Withdraw and restore",
        "Withdraw the new student",
        True,
        "Withdrawn" in body(admin.get("/admin/records/DEMO-2405")),
        "Administrative standing remains separate from credential state.",
    )
    post(admin, "/admin/records/DEMO-2405/standing", dict(action="restore"))
    check(
        "Enrollment restored",
        "Restore withdrawn student",
        True,
        "Requirements Incomplete" in body(admin.get("/admin/records/DEMO-2405")),
        "Restored standing evaluates actual progress.",
    )
    check(
        "Prepare before graduation denied",
        "Upload PDF for incomplete student",
        True,
        "Confirm graduation before"
        in body(
            post(
                admin,
                "/admin/records/DEMO-2405/prepare",
                {"pdf": fpdf(pdf)},
                follow_redirects=True,
            )
        ),
        "Document sealing requires confirmed graduation.",
    )
    post(
        admin,
        "/admin/records/DEMO-2203/standing",
        {"action": "graduate", "graduated": "2024-06-28"},
    )
    check(
        "Graduate eligible student",
        "Confirm Noor's graduation",
        True,
        "Graduated" in body(admin.get("/admin/records/DEMO-2203")),
        "Registrar confirms and records an actual date.",
    )
    check(
        "Malformed PDF blocked",
        "Rename text as degree.pdf",
        True,
        "not a complete PDF"
        in body(
            post(
                admin,
                "/admin/records/DEMO-2203/prepare",
                {"pdf": fpdf(b"text")},
                follow_redirects=True,
            )
        ),
        "The upload validates the document contents.",
    )
    check(
        "Oversized upload blocked",
        "Submit a 7 MiB multipart file",
        413,
        post(
            admin,
            "/admin/records/DEMO-2203/prepare",
            {"pdf": fpdf(b"X" * 7 * 1024 * 1024)},
        ).status_code,
        "The request cap is independent of the browser.",
    )
    post(admin, "/admin/records/DEMO-2203/prepare", {"pdf": fpdf(second)})

    def prepare_again(_):
        with app.app_context():
            return ledger.prepare("DEMO-2203", second)["id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(prepare_again, range(2)))
    check(
        "Concurrent preparation is idempotent",
        "Two simultaneous retries with the same PDF",
        1,
        len(set(ids)),
        "The database transaction and uniqueness constraint preserve one ID.",
    )
    cid = ids[0]
    with app.app_context():
        cfg = json.loads((folder / "network.json").read_text())
        _, contract, _ = ledger.network()
        row = credential("DEMO-2203")
        check(
            "ID and digest are independent",
            "Prepared Noor's PDF",
            True,
            len(uuid.UUID(row["id"]).bytes) == 16
            and hashlib.sha256(second).hexdigest() == row["digest"],
            "The UUID locates the record. SHA-256 fingerprints the original bytes.",
        )
    check(
        "Sealed PDF cannot be silently replaced",
        "Upload a different PDF on retry",
        True,
        "different document"
        in body(
            post(
                admin,
                "/admin/records/DEMO-2203/prepare",
                {"pdf": fpdf(pdf)},
                follow_redirects=True,
            )
        ),
        "The wallet must sign the sealed file.",
    )
    key = uuid.UUID(cid).bytes
    signer = w3.eth.accounts[0]
    bad = w3.eth.accounts[1]
    fhash = hashlib.sha256(second).digest()
    check(
        "Unauthorized on-chain issue",
        "Account 1 calls issue",
        True,
        rejected(contract.functions.issue(key, fhash), bad),
        "The smart contract enforces msg.sender independently of Flask.",
    )
    check(
        "Unknown ID",
        "Random UUID",
        True,
        "No matching credential" in verify(str(uuid.uuid4()))[1],
        "The contract returns its unissued state.",
    )
    check(
        "Unmined draft remains unissued",
        "Look up Noor's sealed ID before sending",
        True,
        "No matching credential" in verify(cid)[1],
        "A database draft cannot create a valid result.",
    )
    prefix = "/admin/records/DEMO-2203/wallet/"

    def send(action):
        call = rpc_post(prefix + action + "/call")
        assert call.status_code == 200, call.data
        unsigned = call.get_json()
        tx = w3.eth.send_transaction(
            {"from": signer, "to": unsigned["to"], "data": unsigned["data"]}
        )
        return ledger.hex_value(tx), w3.eth.wait_for_transaction_receipt(tx)

    issue, ir = send("issue")
    check(
        "Recover after closed signing tab",
        "Read issued record without posting receipt",
        True,
        "Credential verified" in verify(cid, second)[1],
        "A verified contract read recovers the real status.",
    )
    check(
        "Wrong transaction cannot confirm issuance",
        "Supply deployment receipt",
        409,
        rpc_post(prefix + "issue/confirm", {"tx": cfg["deployment_tx"]}).status_code,
        "Contract, issuer, matching event and exact ID/hash are validated.",
    )
    check(
        "Issue receipt confirmed",
        "Submit the correct issuing transaction",
        "Valid",
        rpc_post(prefix + "issue/confirm", {"tx": issue}).get_json()["status"],
        "The validated receipt is recorded.",
    )
    check(
        "Duplicate issue rejected on-chain",
        "Repeat issue for Noor's ID",
        True,
        rejected(contract.functions.issue(key, fhash), signer),
        "The original record cannot be overwritten.",
    )
    check(
        "Zero values rejected",
        "Issue a zero ID or zero digest",
        True,
        rejected(contract.functions.issue(bytes(16), fhash), signer)
        and rejected(contract.functions.issue(uuid.uuid4().bytes, bytes(32)), signer),
        "The contract rejects both invalid inputs.",
    )
    _, matched = verify(sample, pdf)
    check(
        "Correct PDF matches",
        "Amina's credential ID and original PDF",
        True,
        has(matched, ["Credential verified", "Matches", "Graduated"]),
        "The public result agrees with the stored on-chain digest.",
    )
    # Alter the PDF's bytes without damaging its structure.
    changed = pdf + b"\n"
    check(
        "Changed PDF flagged",
        "Amina's ID + original PDF with one appended newline",
        True,
        has(
            verify(sample, changed)[1], ["Document mismatch", "Does not match", "Valid"]
        ),
        "The credential remains valid while the supplied bytes differ.",
    )
    check(
        "Disclosure by student ID",
        "DEMO-2201, lookup allowed",
        True,
        "Credential verified" in verify("DEMO-2201", mode="student")[1],
        "Only opted-in records resolve through a student ID.",
    )
    check(
        "Student-ID lookup opt-out",
        "DEMO-2203, disclosure off",
        True,
        "No matching credential" in verify("DEMO-2203", mode="student")[1],
        "A private student lookup returns the same unknown result.",
    )
    check(
        "Optional name mismatch",
        "Right ID, different name",
        True,
        "No matching credential" in verify(sample, name="Another Person")[1],
        "A supplied identity must match.",
    )
    check(
        "No public academic data leakage",
        "Employer lookup by known ID",
        True,
        all(
            v not in matched
            for v in [
                "@example.invalid",
                "Electrical and Computer",
                "CE101",
                "DEMO-2201",
                "Amina Rahman",
            ]
        ),
        "The response only contains permitted verification fields.",
    )
    check(
        "Unauthorized on-chain revoke",
        "Wrong wallet calls revoke",
        True,
        rejected(contract.functions.revoke(key), bad),
        "Only the university may revoke.",
    )
    revoke, rr = send("revoke")
    check(
        "Revoke receipt confirmed",
        "University sends revoke",
        "Revoked",
        rpc_post(prefix + "revoke/confirm", {"tx": revoke}).get_json()["status"],
        "The verified event marks revocation.",
    )
    check(
        "Revoked original still matches",
        "Noor's ID + original bytes",
        True,
        has(verify(cid, second)[1], ["Credential revoked", "Matches", "Revoked"]),
        "File integrity and current validity are different questions.",
    )
    check(
        "Revocation keeps graduation",
        "Read revoked graduate's academic file",
        True,
        has(body(admin.get("/admin/records/DEMO-2203")), ["Graduated", "Revoked"]),
        "The academic table is not rewritten by revocation.",
    )
    check(
        "Cannot revoke twice",
        "Repeat revoke for same credential",
        True,
        rejected(contract.functions.revoke(key), signer),
        "Only an active entry can transition to revoked.",
    )
    wrong_browser = post(
        public,
        "/verify",
        dict(mode="credential", query=sample, pdf=fpdf(pdf), browser_digest="0" * 64),
    )
    check(
        "Conflicting browser and server hashes",
        "Original PDF with false client digest",
        422,
        wrong_browser.status_code,
        "The server independently recomputes the digest and rejects a discrepancy.",
    )
    right_browser = post(
        public,
        "/verify",
        dict(
            mode="credential",
            query=sample,
            pdf=fpdf(pdf),
            browser_digest=hashlib.sha256(pdf).hexdigest(),
        ),
    )
    check(
        "Matching independent hashes",
        "Original PDF with correct client digest",
        True,
        "Matches" in body(right_browser),
        "The browser claim agrees with the server and the on-chain record.",
    )
    events = subprocess.run(
        [sys.executable, "scripts/events.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    check(
        "Public event history",
        "Read both events for Noor's UUID",
        True,
        all(v in events for v in [cid, issue, revoke, "Issued", "Revoked"]),
        "The log provides transaction references even if an admin leaves the webpage.",
    )
    original = create_app({"TESTING": True})
    with original.app_context():
        check(
            "Restart preserves student and credential",
            "Reopen database after issuance and revocation",
            cid,
            credential("DEMO-2203")["id"],
            "The SQLite record survives a Flask restart.",
        )
    repeat = subprocess.run(
        [sys.executable, "manage.py", "init", "--demo"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    check(
        "Repeated initialization preserves deployment",
        "Run init --demo a second time",
        True,
        repeat.returncode == 0 and "Existing registry verified" in repeat.stdout,
        "A repeat launch reuses the registry and the seeded records.",
    )
    durations = []
    for _ in range(25):
        start = time.perf_counter()
        code, fragment = verify(sample, pdf)
        elapsed = (time.perf_counter() - start) * 1000
        assert code == 200 and "Credential verified" in fragment
        durations.append(elapsed)
    path = folder / "network.json"
    backup = path.read_bytes()
    bad_config = dict(cfg, block_hash="0x" + "0" * 64)
    path.write_text(json.dumps(bad_config))
    unavailable = verify(sample)[0]
    path.write_bytes(backup)
    check(
        "Incorrect deployment fails closed",
        "Replace pinned deployment block hash",
        503,
        unavailable,
        "A mismatched network cannot return a false verification result.",
    )
    with app.app_context():
        with db():
            db().execute("DELETE FROM attempts")
    for _ in range(10):
        post(public, "/admin/login", dict(login="registrar", password="wrong"))
    check(
        "Login attempts rate-limited",
        "11 bad attempts to one account in five minutes",
        429,
        post(
            public, "/admin/login", dict(login="registrar", password="wrong")
        ).status_code,
        "The rate limit is stored in SQLite.",
    )
    check(
        "Fictional fixture persists",
        "Reopen application with same SQLite database",
        True,
        create_app({"TESTING": True}).test_client().get("/verify").status_code == 200,
        "The independently reopened application can read the same instance.",
    )
    deploy = w3.eth.get_transaction_receipt(cfg["deployment_tx"])
    return dict(
        network="Hardhat / chain 31337",
        python=sys.version.split()[0],
        compiler=ledger.ARTIFACT["compiler"],
        deploy_gas=deploy.gasUsed,
        issue_gas=ir.gasUsed,
        revoke_gas=rr.gasUsed,
        lookups=25,
        median_ms=round(statistics.median(durations), 2),
        p95_ms=round(sorted(durations)[23], 2),
        deploy_tx=cfg["deployment_tx"],
        issue_tx=issue,
        revoke_tx=revoke,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report",
        type=Path,
        help="Optional output JSON with per-test evidence and gas/latency",
    )
    args = parser.parse_args()
    node = shutil.which("node")
    cli = ROOT / "node_modules/hardhat/dist/src/cli.js"
    if not node or not cli.exists():
        sys.exit("Install Node 24 and run npm ci first.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp, open(os.devnull, "w") as quiet:
        process = subprocess.Popen(
            [node, str(cli), "node", "--hostname", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            stdout=quiet,
            stderr=quiet,
        )
        try:
            w3 = Web3(
                Web3.HTTPProvider(
                    f"http://127.0.0.1:{port}", request_kwargs={"timeout": 3}
                )
            )
            for _ in range(100):
                if w3.is_connected():
                    break
                if process.poll() is not None:
                    raise RuntimeError("Hardhat exited before startup.")
                time.sleep(0.15)
            else:
                raise RuntimeError("Hardhat did not become ready.")
            metrics = exercise(w3, Path(tmp) / "instance")
        finally:
            process.terminate()
            process.wait(timeout=10)
    if args.report:
        args.report.write_text(
            json.dumps(dict(cases=results, metrics=metrics), indent=2), encoding="utf8"
        )
    print(f"\n{len(results)} checks passed. Metrics: {metrics}")


if __name__ == "__main__":
    main()
