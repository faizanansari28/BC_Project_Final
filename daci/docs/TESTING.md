# Test evidence

The packaged application was evaluated against a real disposable Hardhat 3.0.16 chain (ID 31337), with Python 3.12.14 and Solidity 0.8.28. All 54 application and contract assertions passed. The suite exercises the ordinary HTTP routes through Flask's test client and sends real local EVM transactions. Local evidence is reproducible with the commands in README.md.

The browser lab reported **42 / 42 outcomes passed** in Chromium. The first 28 layout checks used seven production page templates at widths 320, 390, 768 and 1280. Additional checks exercised mobile navigation and tables, expandable student progress, SVG motion and pause, pointer effects, simulated reduced-motion preference, and a deterministic wallet adapter. One outcome verified that the HTTP preview selected the server-hashing fallback because Web Crypto was unavailable on that origin.

| Measurement | Value |
|---|---|
| Deployment gas | 433,191 |
| Issuance gas | 93,464 |
| Revocation gas | 30,762 |
| Verification sample | 25 sequential requests, including original PDF |
| Median request latency | 20.66 ms |
| 95th-percentile request latency | 26.42 ms |

These timings include Flask handling and local RPC reads. They exclude browser rendering and a public network's mining/confirmation time. The report file contains the actual transaction hashes and structured expected/actual values.

## Application and contract cases

| Case | Input | Expected behavior | Observed |
|---|---|---|---|
| Admin route gate | Anonymous GET /admin | /admin/login | /admin/login |
| Wrong password | registrar / wrong | 401 | 401 |
| Admin sign-in | registrar / generated password | 302 | 302 |
| Student sign-in | DEMO-2201 / generated password | 302 | 302 |
| Student’s read-only workspace | DEMO-2201 → /student | The student sees their own academic and on-chain status. | Passed |
| FYP blocks graduation | DEMO-2202, all courses and credits complete | The missing FYP is visible independently of course completion. | Passed |
| Enrolled student | Zero credits, zero terms | A new student's record starts enrolled. | Passed |
| Eligible student | All four configurable checks complete | Eligibility still requires registrar confirmation. | Passed |
| Ineligible graduation rejected | Attempt to graduate DEMO-2202 | Academic transition is enforced on the server. | Passed |
| Student cannot issue | Student POST to university wallet route | 403 | 403 |
| Cross-student download blocked | DEMO-2201 requests DEMO-2203 PDF | 403 | 403 |
| Public PDF blocked | Employer opens a private PDF route | 403 | 403 |
| CSRF rejected | Registrar posts without the session token | 400 | 400 |
| Authorized original download | DEMO-2201 downloads their PDF | The privately stored original matches the fixture byte for byte. | Passed |
| Register a new student | DEMO-2405, 30/132 credits | 302 | 302 |
| Duplicate registration blocked | Register DEMO-2405 a second time | 422 | 422 |
| Search by ID | GET /admin?q=DEMO-2405 | Search returns the registered row. | Passed |
| Edit progress | Set earned credits to 70 | 302 | 302 |
| Withdraw and restore | Withdraw the new student | Administrative standing remains separate from credential state. | Passed |
| Enrollment restored | Restore withdrawn student | Restored standing evaluates actual progress. | Passed |
| Prepare before graduation denied | Upload PDF for incomplete student | Document sealing requires confirmed graduation. | Passed |
| Graduate eligible student | Confirm Noor's graduation | Registrar confirms and records an actual date. | Passed |
| Malformed PDF blocked | Rename text as degree.pdf | The upload validates the document contents. | Passed |
| Oversized upload blocked | Submit a 7 MiB multipart file | 413 | 413 |
| Concurrent preparation is idempotent | Two simultaneous retries with the same PDF | 1 | 1 |
| ID and digest are independent | Prepared Noor's PDF | The UUID locates the record. SHA-256 fingerprints the original bytes. | Passed |
| Sealed PDF cannot be silently replaced | Upload a different PDF on retry | The wallet must sign the sealed file. | Passed |
| Unauthorized on-chain issue | Account 1 calls issue | The smart contract enforces msg.sender independently of Flask. | Passed |
| Unknown ID | Random UUID | The contract returns its unissued state. | Passed |
| Unmined draft remains unissued | Look up Noor's sealed ID before sending | A database draft cannot create a valid result. | Passed |
| Recover after closed signing tab | Read issued record without posting receipt | A verified contract read recovers the real status. | Passed |
| Wrong transaction cannot confirm issuance | Supply deployment receipt | 409 | 409 |
| Issue receipt confirmed | Submit the correct issuing transaction | Valid | Valid |
| Duplicate issue rejected on-chain | Repeat issue for Noor's ID | The original record cannot be overwritten. | Passed |
| Zero values rejected | Issue a zero ID or zero digest | The contract rejects both invalid inputs. | Passed |
| Correct PDF matches | Amina's credential ID and original PDF | The public result agrees with the stored on-chain digest. | Passed |
| Changed PDF flagged | Amina's ID + original PDF with one appended newline | The credential remains valid while the supplied bytes differ. | Passed |
| Disclosure by student ID | DEMO-2201, lookup allowed | Only opted-in records resolve through a student ID. | Passed |
| Student-ID lookup opt-out | DEMO-2203, disclosure off | A private student lookup returns the same unknown result. | Passed |
| Optional name mismatch | Right ID, different name | A supplied identity must match. | Passed |
| No public academic data leakage | Employer lookup by known ID | The response only contains permitted verification fields. | Passed |
| Unauthorized on-chain revoke | Wrong wallet calls revoke | Only the university may revoke. | Passed |
| Revoke receipt confirmed | University sends revoke | Revoked | Revoked |
| Revoked original still matches | Noor's ID + original bytes | File integrity and current validity are different questions. | Passed |
| Revocation keeps graduation | Read revoked graduate's academic file | The academic table is not rewritten by revocation. | Passed |
| Cannot revoke twice | Repeat revoke for same credential | Only an active entry can transition to revoked. | Passed |
| Conflicting browser and server hashes | Original PDF with false client digest | 422 | 422 |
| Matching independent hashes | Original PDF with correct client digest | The browser claim agrees with the server and the on-chain record. | Passed |
| Public event history | Read both events for Noor's UUID | The log provides transaction references even if an admin leaves the webpage. | Passed |
| Restart preserves student and credential | Reopen database after issuance and revocation | a7260759-3048-441f-b4a5-4cc24995554a | a7260759-3048-441f-b4a5-4cc24995554a |
| Repeated initialization preserves deployment | Run init --demo a second time | A repeat launch reuses the registry and the seeded records. | Passed |
| Incorrect deployment fails closed | Replace pinned deployment block hash | 503 | 503 |
| Login attempts rate-limited | 11 bad attempts to one account in five minutes | 429 | 429 |
| Fictional fixture persists | Reopen application with same SQLite database | The independently reopened application can read the same instance. | Passed |

## Remaining verification

The Windows launcher and command paths were reviewed, with Python/Flask and the local node executed in Linux. The actual Windows installer, a full MetaMask extension prompt and a physical mobile touchscreen were unavailable here. Browser wallet behavior was tested with a deterministic EIP-1193 provider, while contract permissions and receipts were tested against Hardhat. The public Sepolia deployment requires the team's funded dedicated test wallet and RPC endpoint. It has no deployment claim in this release.

Reduced-motion JavaScript was tested with a simulated media-query response. The stylesheet also includes a reduced-motion branch that disables transitions and animations. The Web Crypto form path is present and the backend independently validates browser/server agreement. The live preview used ordinary HTTP and therefore used the server fallback. Run the same browser suite over localhost or HTTPS on the team's computer to exercise browser-native hashing.

The local development chain is intentionally ephemeral. The application fails closed if its saved registry is missing or has a different deployment identity. A deliberate fresh initialization archives the prior database and PDFs, then creates a new demonstration.

## Final package recheck

All 54 application and contract checks passed again against the final sample PDFs and startup code. This second run is retained under release_recheck in test-results.json. Gas was unchanged. Median verification was 43.67 ms and p95 was 98.3 ms over 25 sequential requests. The report and slides show the earlier recorded benchmark. Timing varies with host load.
