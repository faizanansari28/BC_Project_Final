# Sepolia deployment

The local release was deployed and tested on Hardhat. The steps below use the same compiled bytecode on a public EVM testnet. No public contract address or transaction is claimed for this release.

1. Install the dependencies in the README. In a separate browser profile, create or select a dedicated Sepolia test wallet. Fund it with **test ETH** from an appropriate faucet. Never import the local Hardhat development account into the public deployment. [Ethereum test networks](https://ethereum.org/developers/docs/networks/)
2. Set up an HTTPS Sepolia RPC endpoint that supports standard Ethereum JSON-RPC calls. Keep the provider URL local if it contains a key. Enable Sepolia in MetaMask.
3. Open PowerShell in the DACI project. Start the local deployment tool.

```powershell
.\.venv\Scripts\python.exe scripts\testnet_wallet.py
```

4. Open **http://127.0.0.1:5011/** in the browser with MetaMask. Select **Review deployment in MetaMask**. Confirm the network is Sepolia and the value is zero. The contract creation consumes test gas. The account signing the deployment becomes the sole university issuer. Wait until MetaMask reports a mined, successful transaction. Keep its transaction hash.
5. In another terminal, substitute your actual RPC URL and deployment hash below. Use a separate data directory so the local demonstration remains available.

```powershell
$env:DACI_RPC = "https://YOUR-SEPOLIA-RPC"
$env:DACI_DATA = "$PWD\instance-sepolia"
.\.venv\Scripts\python.exe manage.py attach 0xYOUR_DEPLOYMENT_TRANSACTION
.\.venv\Scripts\python.exe manage.py serve
```

The attach command verifies chain ID **11155111**, the deployment receipt and the bytecode against the packaged artifact. It pins the deployment block hash, contract address and on-chain issuer. It then prints the new registrar login. No seed accounts or automatic writes are enabled on a public testnet.

6. Register a fictional student, complete their graduation requirements, confirm graduation, and issue a sample PDF through the normal admin portal. Use the same university wallet. Check the ID in the Employer portal, revoke and verify again.
7. Record the network, address, deployment block, deployment/issue/revoke transaction links, confirmation times and the status of the original PDF after revocation. The event viewer can retrieve the transaction references. Preserve this evidence for the course submission. Use [Sepolia Etherscan](https://sepolia.etherscan.io/) to inspect the transactions.

For another shell session, set the same two environment variables before starting Flask. The website and PDFs still run locally. Only the contract and its limited credential data are public.

**IPFS decision.** The project catalogue lists IPFS, while the blueprint’s MVP section calls it optional. The implementation keeps PDFs in a private local folder. If IPFS becomes a grading requirement, a permissioned or encrypted storage design should be reviewed before uploading student documents.
