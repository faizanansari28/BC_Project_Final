"""Read actual Issued and Revoked events, including transactions signed before a tab closed."""

import argparse
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from daci import create_app
from daci.ledger import hex_value, network


def events(start=None):
    w3, contract, config = network()
    end = w3.eth.block_number
    first = max(config["block"], start if start is not None else end - 1999)
    print(
        "Chain",
        config["chain_id"],
        "| Registry",
        contract.address,
        "| Issuer",
        config["issuer"],
    )
    for low in range(first, end + 1, 500):
        high = min(low + 499, end)
        entries = []
        for event in (contract.events.Issued(), contract.events.Revoked()):
            entries.extend(event.get_logs(from_block=low, to_block=high))
        for e in sorted(entries, key=lambda row: (row.blockNumber, row.logIndex)):
            print(
                e.blockNumber,
                e.event,
                uuid.UUID(bytes=e.args.id),
                hex_value(e.transactionHash),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Read registry activity. Default: most recent 2,000 blocks."
    )
    parser.add_argument("--from-block", type=int)
    with create_app().app_context():
        events(parser.parse_args().from_block)
