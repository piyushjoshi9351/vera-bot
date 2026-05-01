#!/usr/bin/env python3
"""
Generate submission.jsonl — 30 test pair responses.
Run: python3 generate_submission.py --dataset ./expanded_dataset --out submission.jsonl
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

# Add parent to path to import bot
sys.path.insert(0, str(Path(__file__).parent))
from bot import compose


def load_json(path: Path) -> dict | list:
    with open(path) as f:
        return json.load(f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="./expanded_dataset")
    parser.add_argument("--out", default="submission.jsonl")
    args = parser.parse_args()

    ds = Path(args.dataset)

    required_paths = [
        ds / "test_pairs.json",
        ds / "categories",
        ds / "merchants",
        ds / "customers",
        ds / "triggers",
    ]
    missing_paths = [path for path in required_paths if not path.exists()]
    if missing_paths:
        missing_display = "\n  - ".join(str(path) for path in missing_paths)
        raise SystemExit(
            f"Dataset not found or incomplete at {ds}. Missing:\n  - {missing_display}\n"
            "Pass --dataset to a folder that contains the expanded challenge dataset."
        )

    # Load test pairs
    test_pairs_data = load_json(ds / "test_pairs.json")
    test_pairs = test_pairs_data["pairs"] if isinstance(test_pairs_data, dict) else test_pairs_data

    # Load all categories
    categories = {}
    for cat_file in (ds / "categories").glob("*.json"):
        cat = load_json(cat_file)
        categories[cat["slug"]] = cat

    # Load all merchants
    merchants = {}
    for m_file in (ds / "merchants").glob("*.json"):
        m = load_json(m_file)
        merchants[m["merchant_id"]] = m

    # Load all customers
    customers = {}
    for c_file in (ds / "customers").glob("*.json"):
        c = load_json(c_file)
        customers[c["customer_id"]] = c

    # Load all triggers
    triggers = {}
    for t_file in (ds / "triggers").glob("*.json"):
        t = load_json(t_file)
        triggers[t["id"]] = t

    print(f"Loaded: {len(categories)} categories, {len(merchants)} merchants, "
          f"{len(customers)} customers, {len(triggers)} triggers")
    print(f"Processing {len(test_pairs)} test pairs...\n")

    results = []
    for pair in test_pairs:
        test_id = pair["test_id"]
        trigger_id = pair["trigger_id"]
        merchant_id = pair["merchant_id"]
        customer_id = pair.get("customer_id")

        trigger = triggers.get(trigger_id)
        merchant = merchants.get(merchant_id)
        customer = customers.get(customer_id) if customer_id else None

        if not trigger or not merchant:
            print(f"  [{test_id}] SKIP — missing trigger={not trigger}, merchant={not merchant}")
            continue

        category_slug = merchant.get("category_slug")
        category = categories.get(category_slug)
        if not category:
            print(f"  [{test_id}] SKIP — missing category: {category_slug}")
            continue

        print(f"  [{test_id}] {merchant.get('identity',{}).get('name','?')} × {trigger.get('kind','?')}", end="")
        try:
            result = compose(category, merchant, trigger, customer)
            row = {
                "test_id": test_id,
                "body": result["body"],
                "cta": result.get("cta", "open_ended"),
                "send_as": result.get("send_as", "vera"),
                "suppression_key": result.get("suppression_key", trigger.get("suppression_key", "")),
                "rationale": result.get("rationale", ""),
            }
            results.append(row)
            print(f" ✓ ({len(result['body'])} chars)")
        except Exception as e:
            print(f" ERROR: {e}")
            results.append({
                "test_id": test_id,
                "body": f"[ERROR: {e}]",
                "cta": "none",
                "send_as": "vera",
                "suppression_key": "",
                "rationale": "Error during generation",
            })

    # Write JSONL
    out_path = Path(args.out)
    with open(out_path, "w", encoding="utf-8") as f:
        for row in results:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"\nWrote {len(results)} rows to {out_path}")


if __name__ == "__main__":
    main()
