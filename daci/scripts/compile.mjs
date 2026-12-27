import fs from "node:fs";
import solc from "solc";

const source = fs.readFileSync("contracts/CredentialRegistry.sol", "utf8");
const input = {
  language: "Solidity",
  sources: { "CredentialRegistry.sol": { content: source } },
  settings: {
    optimizer: { enabled: true, runs: 200 },
    evmVersion: "paris",
    outputSelection: {
      "*": {
        "*": ["abi", "evm.bytecode.object", "evm.deployedBytecode.object"],
      },
    },
  },
};
const result = JSON.parse(solc.compile(JSON.stringify(input)));
for (const error of result.errors || []) {
  process.stderr.write(error.formattedMessage + "\n");
  if (error.severity === "error") process.exitCode = 1;
}
if (!process.exitCode) {
  const contract =
    result.contracts["CredentialRegistry.sol"].CredentialRegistry;
  const artifact = {
    compiler: solc.version(),
    abi: contract.abi,
    bytecode: "0x" + contract.evm.bytecode.object,
    runtime: "0x" + contract.evm.deployedBytecode.object,
  };
  fs.writeFileSync(
    "contracts/registry.json",
    JSON.stringify(artifact, null, 2) + "\n",
  );
  console.log("Compiled CredentialRegistry using " + artifact.compiler);
}
