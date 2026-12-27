# Building and defending DACI

The full source is in the ZIP. Work through each checkpoint with the project open in VS Code. The registrar decides who has graduated. The Solidity contract records which wallet issued a specific document and whether that credential has since been revoked.

## File map

All paths start at the extracted folder containing `manage.py`.

| Path | What to read here |
|---|---|
| `Start-DACI.cmd`, `scripts/start_demo.py` | Windows installer/launcher, local node readiness, initialization and browser startup |
| `manage.py` | Create or reuse a deployment, pin its identity, generate logins, load fictional records, serve Flask and recover a password |
| `daci/__init__.py` | Server factory, access checks on each route, admin/student pages and employer verification response |
| `daci/records.py` | SQLite schema, field validation, academic rules, student registration, updates and state transitions |
| `config/graduation.json` | Demo defaults for credits, minimum semesters, required course codes and final year project |
| `daci/security.py` | Password checking, role guards, CSRF validation and SQLite-backed request limits |
| `contracts/CredentialRegistry.sol` | Single university issuer, record mapping, issue, verify, revoke and events |
| `contracts/registry.json` | Compiled ABI, deployment bytecode and expected runtime bytecode |
| `hardhat.config.ts`, `package.json`, `package-lock.json`, `scripts/compile.mjs` | Local EVM and reproducible compiler setup |
| `daci/ledger.py` | Parse PDFs, calculate digests, save sealed files, read chain state, construct unsigned calls and confirm receipts |
| `daci/templates/base.html`, `ui.html`, `symbols.html` | Shared navigation, accessible controls, badges and original inline vector icons |
| `daci/templates/home.html`, `admin.html`, `form.html`, `record.html`, `verify.html`, `login.html`, `error.html` | Landing page, register, editor, role-aware academic record, public verification, sign-in and error views |
| `daci/static/style.css`, `network.js`, `app.js`, `mark.svg` | Visual system, isometric network, motion controls, browser hashing, form feedback, wallet prompts and logo |
| `samples/*.pdf` | Two original, valid PDFs for fictional degrees |
| `scripts/events.py`, `scripts/testnet_wallet.py` | Read events and deploy with a dedicated MetaMask testnet wallet |
| `tests/check.py`, `tests/ui_lab.py`, `tests/browser.html`, `tests/browser.js` | Isolated contract/app test suite and in-browser visual test bench |
| `instance/` | Generated only on the operator’s computer: private PDF folder, SQLite database and pinned deployment metadata |

## Walkthrough

### Phase 0 · Tools and first run

**A · Build** a common local setup on both laptops. **B · Purpose** is to run the same compiler and network.

**C · Files** are `Start-DACI.cmd`, `requirements.txt` and the npm manifest/lockfile. **D · Code** is already in those files. Open `scripts/start_demo.py` and locate the call to `init --demo`.

**E · Read this code as** “Start a local node if needed. Wait for JSON-RPC. Initialize the university registry and open the website.”

**F · Run** the launcher or follow the two-terminal PowerShell section in the README. **G · Test** that Employer → sample ID returns Valid. **H · Explain** why two processes must stay open during a local demo.

### Phase 1 · Academic records

**A · Build** a private register. **B · Purpose** is to let the university decide whether a person meets its configured requirements.

**C · Files** are `records.py`, `graduation.json`, `form.html` and the admin routes. **D · Code** to trace is `register → academic_fields → INSERT`, followed by `checks` and `set_standing`.

**E · Read this code as** “Validate the values, hash the password, save the student, then compare their record with the rule set.” SQL parameters carry the values independently of the SQL syntax.

**F · Run** the University portal, open Zain Malik and expand the final-year-project row. **G · Test** that his incomplete FYP prevents graduation. Complete the FYP and save to make him eligible. **H · Explain** what additional action turns an eligible student into a graduate.

### Phase 2 · Solidity registry

**A · Build** a registry that remembers issued and revoked IDs. **B · Purpose** is to let employers check a shared record of university actions.

**C · Files** are `CredentialRegistry.sol`, `compile.mjs` and `registry.json`. **D · Code** to trace is the constructor, then `onlyUniversity`, `issue`, `verify` and `revoke`.

**E · Read this code as** “The constructor records the deployer. A modifier checks the caller before a write. A struct groups one credential’s fields. A mapping looks up its struct by ID. An event leaves a searchable log.” A C++ struct is a good analogy for the Solidity struct. The mapping is roughly a key/value dictionary whose empty entries read as zeroes.

**F · Run** `npm.cmd run compile`, then `.\.venv\Scripts\python.exe tests\check.py`. **G · Test** that an unauthorized wallet and a duplicate ID both fail. **H · Explain** why hiding an Issue button cannot replace the contract’s caller check.

### Phase 3 · PDFs and transactions

**A · Build** a durable link between one PDF and its on-chain record. **B · Purpose** is to detect even small edits.

**C · Files** are `ledger.py`, `app.js`, `record.html` and `samples/`. **D · Code** to trace is `read_pdf → prepare → wallet_call → confirm_receipt`.

**E · Read this code as** “Generate a random ID. Compute the document fingerprint. Ask MetaMask to sign the prepared call. Check the mined receipt and its event.” Sealing a PDF creates a draft. The wallet transaction creates the on-chain record. The contract retains the first record for that ID.

**F · Run** the Noor issuance walkthrough in the README. **G · Test** Noor’s ID first with her PDF, then with Amina’s PDF. **H · Explain** which value changes when one byte of a PDF changes and why the original credential can still be valid.

### Phase 4 · Three portals and the interface

**A · Build** separate views for the registrar, student and employer. **B · Purpose** is to match each action to its user.

**C · Files** are the templates, stylesheet, `network.js` and `app.js`. **D · Code** to trace is the shared base template, student record template, network `project` calculation inside `draw`, and the employer form.

**E · Read this code as** “Render the role’s permitted data in Flask. The diagram projects 3D vertices into SVG. Small pointer offsets change the viewing angle. At rest the scene floats, and Pause or reduced motion holds it still.” Native forms and links carry the underlying workflows.

**F · Run** `.\.venv\Scripts\python.exe tests\ui_lab.py` and select Run browser checks. **G · Test** the mobile navigation, private register, expandable progress rows, node selectors and pause control. **H · Explain** how a keyboard or touch user can explore the topology.

### Phase 5 · Integration and recovery

**A · Build** a consistent view after a signed transaction. **B · Purpose** is to handle a closed tab or a later revocation.

**C · Files** are `ledger.py`, `app.js`, `events.py` and the employer route. **D · Code** to trace is `onchain` and the receipt checks against address, signer, ID and event.

**E · Read this code as** “Read the pinned registry again. If it confirms our digest and issuer, display its current status. If the deployment disagrees, stop verification.” SQLite links a private student to a credential. The lookup relies on the chain for validity.

**F · Run** `.\.venv\Scripts\python.exe scripts\events.py`. **G · Test** issue → verify → revoke → verify again. **H · Explain** why the original PDF still matches a revoked credential.

### Phase 6 · Security and evaluation

**A · Build** repeatable checks with observed outcomes. **B · Purpose** is to know exactly which features the team can demonstrate.

**C · Files** are `check.py`, `browser.js`, `TESTING.md` and `test-results.json`. **D · Code** to inspect is the group of tests around incorrect wallets, other students’ documents and conflicting fingerprints.

**E · Read this code as** “Start a separate chain, submit real transactions, compare the actual results with the expected ones, then shut down the fixture.”

**F · Run** `.\.venv\Scripts\python.exe tests\check.py --report my-run.json`. **G · Test** the unauthorized cases and measure gas/verification time again. **H · Explain** why a local latency number cannot predict a public-network confirmation time.

### Phase 7 · Demonstration and submission

**A · Prepare** the report, slides, test evidence and live demo. **B · Purpose** is to demonstrate both an authentic record and a rejected document.

**C · Files** are the report, slides, README and testnet guide. **D · Code** for deployment is in `scripts/testnet_wallet.py` and `manage.py attach`.

**E · Read this code as** “Deploy the same bytecode through the chosen wallet, validate the deployment receipt, and pin this instance to that network.”

**F · Run** the first-run verification, then the Noor issuance and revocation walkthrough. Use `TESTNET.md` if a funded testnet account is available. **G · Test** from another browser tab after the revocation. **H · Explain** which steps prove who issued the degree, whether the document changed and whether the credential is valid today.

## Two-person ownership

| Owner | Responsibilities | Shared handoff |
|---|---|---|
| Member 1 | Flask, SQLite, validation, eligibility, contract, deployment and contract security tests | Publish the exact registry ABI, state names, lookup fields and sample inputs |
| Member 2 | Portal views, accessibility, animation, PDF forms, wallet interaction and browser tests | Verify behavior with the same inputs and report which states each screen displays |
| Both | Demo, report, public-testnet evidence and viva | Rehearse one valid PDF, one mismatched PDF and one revoked record on the same deployment |

## Viva questions

1. **Why is hashing alone insufficient?** Anyone can hash a file. DACI also checks that the configured university wallet issued the associated credential.
2. **What proves this wallet belongs to the university?** The prototype trusts the configured, pinned deployment and its issuing address. An operational university would publish and control that trust anchor through an authenticated channel.
3. **What happens if two people have the same name?** Lookup begins with a unique credential ID or an explicitly enabled student ID. A name can only narrow that lookup.
4. **Can the registrar change the academic status by revoking?** Revocation changes the credential’s on-chain status. A separate university action records graduation.
5. **Can an employer derive the PDF from its SHA-256 digest?** The digest is a comparison value. Someone who already holds a candidate PDF can hash it to check equality.
6. **Why are PDFs and names off-chain?** The employer needs limited verification evidence. SQLite and the authorized download route can enforce access to private records and files.
7. **What does the employer pay?** Verification uses a read-only RPC call. Deploying, issuing and revoking are transactions that consume gas.
8. **What if the PDF is re-saved with the same visible text?** Metadata or encoding can change the bytes. DACI then reports a mismatch. It compares exact files.
9. **What does the architecture still trust?** The university’s eligibility data, its wallet custody, the published registry identity and the RPC provider. A hash cannot check the correctness of the university’s academic decision.
