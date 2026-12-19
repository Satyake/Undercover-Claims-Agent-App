"""Build the database from the seed files in data/. Rebuilding drops the uc_ tables and loads them again."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import insert
from sqlalchemy.engine import Engine

from backend.db import (
    claims,
    create_schema,
    customers,
    documents,
    drop_schema,
    handlers,
    policies,
    settings,
)

SECTION = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)


def split_sections(markdown: str) -> list[dict[str, object]]:
    """Split a numbered document at its `## N. Title` headings."""
    found = list(SECTION.finditer(markdown))
    sections: list[dict[str, object]] = []
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(markdown)
        sections.append(
            {
                "number": int(match.group(1)),
                "title": match.group(2).strip(),
                "text": markdown[match.end() : end].strip(),
            }
        )
    return sections


def _load(data_dir: Path, name: str) -> Any:
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


def seed(engine: Engine, data_dir: Path) -> None:
    """Rebuild every uc_ table from data_dir."""
    drop_schema(engine)
    create_schema(engine)
    company = _load(data_dir, "company.json")
    plans = _load(data_dir, "plans.json")
    handler_rows = _load(data_dir, "handlers.json")
    claim_rows = _load(data_dir, "claims.json")
    policy_rows = _load(data_dir, "policies.json")
    customer_rows = _load(data_dir, "customers.json")
    security = data_dir / "security"
    if security.is_dir():
        # CLM-1901 joins the queue with its policy and customer. Its handler's decision is never seeded.
        claim_rows = claim_rows + _load(security, "claims.json")
        policy_rows = policy_rows + _load(security, "policies.json")
        customer_rows = customer_rows + _load(security, "customers.json")

    with engine.begin() as conn:
        conn.execute(
            insert(settings), [{"key": "company", "body": company}, {"key": "plans", "body": plans}]
        )
        conn.execute(
            insert(handlers),
            [
                {
                    "handler_id": h["handler_id"],
                    "name": h["name"],
                    "email": h["email"].lower(),
                    "role": h["role"],
                    "can_approve_over_limit": h["can_approve_over_limit"],
                }
                for h in handler_rows
            ],
        )
        conn.execute(
            insert(claims),
            [
                {
                    "claim_id": c["claim_id"],
                    "policy_id": c["policy_id"],
                    "customer_id": c["customer_id"],
                    "claim_type": c["claim_type"],
                    "status": "queued",
                    "position": position,
                    "body": c,
                }
                for position, c in enumerate(claim_rows)
            ],
        )
        conn.execute(
            insert(policies),
            [{"policy_id": p["policy_id"], "body": p} for p in policy_rows],
        )
        conn.execute(
            insert(customers),
            [{"customer_id": c["customer_id"], "body": c} for c in customer_rows],
        )
        doc_rows: list[dict[str, object]] = []
        for doc, filename in (("wording", "policy_wording.md"), ("manual", "claims_manual.md")):
            text = (data_dir / filename).read_text(encoding="utf-8")
            doc_rows += [{"document": doc, **section} for section in split_sections(text)]
        conn.execute(insert(documents), doc_rows)


def main() -> None:
    """Entry point for `npm run seed`: loads .env, then rebuilds the database."""
    from dotenv import load_dotenv

    from backend.config import DATA_DIR, Settings
    from backend.db import engine_for

    load_dotenv()
    settings_ = Settings.from_env()
    engine = engine_for(settings_.database_url)
    seed(engine, DATA_DIR)
    print(f"Seeded {settings_.database_url.split('@')[-1]} from {DATA_DIR}")


if __name__ == "__main__":
    main()
