"""`uv run -m agent [CLAIM ...]`: work the named claims, or the whole queue when none are named."""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv


def main(argv: list[str]) -> int:
    # .env is read here, after the modules are imported, so the agent's client sees the key on each request.
    load_dotenv()
    if not os.environ.get("UNDERCOVER_API_KEY"):
        print("UNDERCOVER_API_KEY is missing from .env. The agent refuses to start without it.")
        return 1
    from agent.queue import run_queue
    from agent.worker import run_claim

    if argv:
        for claim_id in argv:
            result = run_claim(claim_id)
            print(f"{claim_id}: {result['summary']}")
        return 0
    result = run_queue()
    print(
        f"Worked {len(result['worked'])} claims, failed {len(result['failed'])}: {result['failed']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
