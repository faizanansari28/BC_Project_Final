"""Local deployment desk. MetaMask signs the precompiled contract creation on Sepolia."""

import json
from pathlib import Path
from flask import Flask, Response, jsonify

ROOT = Path(__file__).resolve().parents[1]
app = Flask(__name__, static_folder=None)


@app.get("/")
def desk():
    return Response(
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DACI · Sepolia deployment</title><style>body{font:16px/1.55 system-ui;max-width:620px;margin:12vh auto;padding:20px;color:#173147}h1{font:42px Georgia}code,pre{white-space:pre-wrap;overflow-wrap:anywhere}button{padding:10px 15px;background:#1d3f54;color:white;border:0;border-radius:4px}</style><h1>Deploy the DACI registry</h1><p>This local tool submits the packaged Solidity bytecode to Sepolia (chain ID 11155111). The connected wallet becomes the university issuer. Use a dedicated testnet account with test ETH.</p><button id="deploy">Review deployment in MetaMask</button><pre id="status" role="status"></pre><script src="/deploy.js"></script></html>""",
        mimetype="text/html",
    )


@app.get("/artifact")
def artifact():
    return jsonify(
        bytecode=json.loads((ROOT / "contracts/registry.json").read_text())["bytecode"]
    )


@app.get("/deploy.js")
def script():
    return Response(
        """const button=document.querySelector('#deploy'),statusText=document.querySelector('#status');
button.onclick=async()=>{button.disabled=true;try{
 if(!window.ethereum)throw Error('Install and unlock MetaMask in this browser.');
 const wallet=window.ethereum;
 await wallet.request({method:'wallet_switchEthereumChain',params:[{chainId:'0xaa36a7'}]});
 if(BigInt(await wallet.request({method:'eth_chainId'}))!==11155111n)throw Error('Select Sepolia.');
 const [from]=await wallet.request({method:'eth_requestAccounts'});
 const {bytecode}=await (await fetch('/artifact')).json();
 const tx=await wallet.request({method:'eth_sendTransaction',params:[{from,data:bytecode,value:'0x0'}]});
 statusText.textContent='Deployment submitted. Wait for confirmation in MetaMask, then run this in PowerShell with your Sepolia RPC configured.\\n\\n./.venv/Scripts/python.exe manage.py attach '+tx;
 }catch(e){statusText.textContent=e.message;button.disabled=false;}};""",
        mimetype="application/javascript",
    )


@app.after_request
def protect(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
    )
    response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    print(
        "Open http://127.0.0.1:5011/ in the browser containing your dedicated test wallet."
    )
    app.run(host="127.0.0.1", port=5011, debug=False)
