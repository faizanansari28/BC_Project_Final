// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// The issuing university is the wallet that deploys this registry.
contract CredentialRegistry {
    enum Status { NotIssued, Valid, Revoked }
    struct Credential {
        bytes32 documentHash;
        address issuer;
        uint64 issuedAt;
        uint64 revokedAt;
        Status status;
    }

    address public university;
    mapping(bytes16 => Credential) private records;
    event Issued(bytes16 indexed id, bytes32 documentHash, address indexed issuer);
    event Revoked(bytes16 indexed id, address indexed issuer);

    constructor() { university = msg.sender; }

    modifier onlyUniversity() {
        require(msg.sender == university, "University wallet required");
        _;
    }

    function issue(bytes16 id, bytes32 documentHash) external onlyUniversity {
        require(id != bytes16(0) && documentHash != bytes32(0), "Empty ID or digest");
        require(records[id].status == Status.NotIssued, "ID already used");
        records[id] = Credential(documentHash, msg.sender, uint64(block.timestamp), 0, Status.Valid);
        emit Issued(id, documentHash, msg.sender);
    }

    function revoke(bytes16 id) external onlyUniversity {
        require(records[id].status == Status.Valid, "Credential must be valid");
        records[id].status = Status.Revoked;
        records[id].revokedAt = uint64(block.timestamp);
        emit Revoked(id, msg.sender);
    }

    function verify(bytes16 id) external view returns (Credential memory) {
        return records[id];
    }
}
