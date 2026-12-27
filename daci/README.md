# DACI · Academic Credential Registry

A Python, Flask and SQLite application for issuing and checking academic degrees on an Ethereum-compatible registry. The University, Student and Employer portals share one working Solidity contract. The original PDFs and student records stay on the university computer.

## Start on Windows

1. Install **64-bit Python 3.12** with its Windows launcher and **Node.js 24 LTS**. Close and reopen any existing terminals. MetaMask is only needed to approve new registry transactions. [Python for Windows](https://www.python.org/downloads/windows/) · [Node.js 24 installers](https://nodejs.org/dist/latest-v24.x/) · [MetaMask](https://metamask.io/download/)
2. Extract the **whole ZIP** to a normal folder such as `Documents\DACI`. Open the inner project folder containing `Start-DACI.cmd`. Running inside the ZIP will not work.
3. Double-click **Start-DACI.cmd**. The first launch needs internet to install the pinned Python packages and Node dependencies. It opens Hardhat in a separate console, deploys the contract, creates fictional data, and starts Flask. Keep both windows open.
4. Open **http://127.0.0.1:5000**. The setup console prints the registrar and fictional student passwords on first initialization. The registrar username is `registrar`. A sample student ID is `DEMO-2201`. Credentials are generated on your machine. If you lose a password, use the recovery command below.
5. To see a real verification immediately, open **Employer → Use a fictional sample ID → Verify credential**. Choose `samples/amina-rahman.pdf` to see **Valid**, **Matches**, and **Graduated** together. The seed has already submitted a local transaction.

The local demonstration is complete with the Hardhat process running. A Flask restart preserves records. Stopping **Hardhat** discards its development chain. DACI detects that reset and refuses to validate against a different deployment. See “Restart and recovery” below.

### Manual PowerShell setup

Run from the project folder. Use two terminals with the same working directory.

**Terminal 1** creates the environments and starts the chain.

```powershell
py -3.12 --version
node --version
npm.cmd --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run compile
npm.cmd run chain
```

**Terminal 2** creates and serves the application.

```powershell
.\.venv\Scripts\python.exe manage.py init --demo
.\.venv\Scripts\python.exe manage.py serve
```

On macOS/Linux use `python3.12 -m venv .venv`, `.venv/bin/python` and `npm`. The bundled artifact was compiled with Solidity 0.8.28, the Paris EVM target and 200 optimizer runs. The compile command uses the npm-pinned local compiler and does not download a compiler at build time. For a fresh database with an admin and no sample students, use `manage.py init` instead of `init --demo`.

## Issue and revoke through MetaMask

1. Use a **separate browser profile** and an empty development wallet. The local node prints accounts and their test keys. Import **Account #0 from that local console** into MetaMask. The public university address is shown by the initialization command. Use these publicly known development accounts only on the local chain.
2. Add the network in MetaMask if prompted. Use name **DACI Local**, RPC **http://127.0.0.1:8545**, chain ID **31337**, currency **ETH**. Select Account #0. The wallet lives on the same computer as the node.
3. Sign in to **University** as `registrar`. Open **Noor Aziz / DEMO-2203**. Expand progress rows to see the completed rules. Check the actual graduation date and select **Confirm graduation**.
4. Choose `samples/noor-aziz.pdf` and select **Seal document**. A UUID and fingerprint appear. Select **Issue with MetaMask** and review the account, network and contract before signing. After a successful receipt the status reads **Valid**. Copy the credential ID.
5. Open **Employer** in another tab. Enter Noor’s ID and upload Noor’s PDF. Look for **Valid / Matches**. Choose Amina’s PDF instead to get **Valid / Does not match**. By default Noor has not opted into student-ID lookup or academic-status sharing.
6. Back in Noor’s admin record, expand **Revoke this credential**, select **Revoke with MetaMask** and sign. Recheck the same ID and original PDF. The result reads **Revoked / Matches**. Noor’s student portal still reads **Graduated**.

If a wallet prompt is cancelled, the page explains what happened. If a transaction has been submitted but is pending, use **Check submitted transaction**. Returning later always rereads the chain. The event reader recovers historical transaction references independently of the browser.

| Fictional student | First-run state | Suggested demonstration |
|---|---|---|
| Amina Rahman · DEMO-2201 | Graduated, issued, both disclosure settings enabled | Fast employer lookup by ID with and without her original PDF |
| Zain Malik · DEMO-2202 | Completed credits, semesters and required courses; FYP incomplete | Show the missing condition, edit FYP, then confirm eligibility |
| Noor Aziz · DEMO-2203 | Eligible, no credential, disclosure settings off | Demonstrate the issue, verify and revoke lifecycle |
| Rayan Shah · DEMO-2304 | Enrolled, no progress | Show the untouched record and empty academic progress |

## Rules and disclosure

`config/graduation.json` contains illustrative rules, **not official FAST-NUCES policy**. The defaults are 132 credits, eight semesters, the four listed course codes and a completed FYP. Each record stores its own required credit total. Editing the default affects new registrations, while semester, course and FYP rules are read on each eligibility check. A registrar separately records graduation and its actual date. After graduation the identity and academic details are sealed. Contact and disclosure settings remain editable.

A random UUID identifies a credential. SHA-256 fingerprints the PDF bytes. The contract records the identifier, digest, issuing wallet, status and timestamps. Possession of an ID permits a registry lookup. An opt-in separately permits a student-ID lookup, and a second opt-in controls disclosure of academic status. A supplied student name must match, and the optional organization name is discarded. Employers never receive private records or the archived PDF. An unavailable chain produces an explicit unavailable response.

## Restart and recovery

- **Restart only Flask** with `.\.venv\Scripts\python.exe manage.py serve`. Leave the Hardhat console open while continuing a demo.
- **A new local chain** needs a new deployment. To start over deliberately, start an empty Hardhat node, stop Flask, then run `.\.venv\Scripts\python.exe manage.py init --fresh --demo`. This moves the previous instance into a timestamped sibling folder before creating a new one. Old PDFs and SQLite data remain in the archive. They cannot recreate the lost blockchain.
- **Lost login**. From the project folder run `.\.venv\Scripts\python.exe manage.py reset-password admin registrar` or `.\.venv\Scripts\python.exe manage.py reset-password student DEMO-2201`. The local terminal prompts for the new password without echoing it.
- **Wrong wallet/network**. Select the issuer printed by initialization. A stale MetaMask pending nonce after a Hardhat reset can require clearing activity for the disposable local account. Keep separate accounts for public networks.
- **Port in use**. The launcher expects the blockchain at port 8545. For Flask, use `manage.py serve --port 5001` and visit that port. If the registrar sees “registry unavailable”, run `scripts/events.py` in the same configured environment.
- **PowerShell policy**. Use `npm.cmd` and the virtual environment’s Python executable directly as shown. No PowerShell execution-policy change is needed.
- **Browser motion**. A pause button freezes the topology. The operating system’s reduced-motion setting disables continuous movement. Touch users can use the labeled nodes.

## Automated tests and course materials

```powershell
.\.venv\Scripts\python.exe tests\check.py
.\.venv\Scripts\python.exe tests\ui_lab.py
```

The Python suite starts a separate real Hardhat process on an available port and deletes its disposable test database on exit. Add `--report my-run.json` for structured evidence. The second command serves a private browser test lab. Open the localhost URL it prints and select **Run browser checks**. Stop it with Ctrl+C. Neither test touches your running demo.

| File | Purpose |
|---|---|
| `docs/DACI-Project-Report.pdf` | Problem, literature, architecture, use cases, workflow, security, performance and limitations |
| `docs/DACI-Demo-Slides.pptx` | Editable presentation with speaker notes |
| `docs/BUILD-AND-VIVA.md` | File map, A–H learning checkpoints, two-member split, demo and viva questions |
| `docs/TESTING.md`, `docs/test-results.json` | Tested cases, observed results, gas and latency |
| `docs/TESTNET.md` | MetaMask deployment and attachment of the same compiled registry to Sepolia |
| `scripts/events.py` | Read confirmed Issued and Revoked events, IDs, block heights and transaction hashes |

For the event viewer run `.\.venv\Scripts\python.exe scripts\events.py`. To read an earlier range, add `--from-block NUMBER`.

## Operating scope

The packaged run is a single-university coursework prototype with fictional data. Each laptop has its own independent registry and credentials unless the team points both at a deliberately shared deployment. The public-testnet procedure is supplied separately. Real institution identity checks, multi-party issuer rotation, managed hosting, malware scanning, durable node backups and a retention policy are future work.
