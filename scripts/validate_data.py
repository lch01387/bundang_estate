#!/usr/bin/env python3
"""Validate weekly real-estate CSV files against config/complexes.yaml."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"
AUCTIONS_CASES_PATH = ROOT / "data" / "auctions" / "cases.csv"

AUCTION_CASE_COLUMNS = [
    "complex_id",
    "court",
    "dept",
    "case_no",
    "item_no",
    "case_type",
    "receipt_date",
    "claim_amount",
    "dividend_deadline",
    "stage",
    "dong_ho",
    "exclusive_m2",
    "land_right_m2",
    "floor_band",
    "matched_area_type",
    "appraisal_price",
    "min_bid_price",
    "min_bid_rate",
    "next_min_bid_price",
    "fail_count",
    "status",
    "auction_date",
    "comp_date",
    "comp_match_type",
    "comp_asking_price",
    "comp_source",
    "comp_asking_note",
    "occupancy_status",
    "special_rights",
    "case_detail_summary",
    "winning_price",
    "winning_rate",
    "note",
    "first_seen_week",
    "last_updated_date",
]

REQUIRED_COLUMNS = [
    "date",
    "week",
    "complex_id",
    "area_type",
    "sale_min_normal",
    "sale_min_normal_dong",
    "sale_min_normal_floor",
    "sale_min_normal_note",
    "sale_min_normal_move_in",
    "sale_min_normal_tenant",
    "sale_min_special",
    "sale_min_special_dong",
    "sale_min_special_floor",
    "sale_min_special_note",
    "sale_min_special_move_in",
    "sale_min_special_tenant",
    "sale_max",
    "sale_count",
    "jeonse_min_normal",
    "jeonse_min_normal_dong",
    "jeonse_min_normal_floor",
    "jeonse_min_normal_note",
    "jeonse_min_special",
    "jeonse_min_special_dong",
    "jeonse_min_special_floor",
    "jeonse_min_special_note",
    "jeonse_count",
    "kb_price",
    "kb_jeonse",
    "reb_price",
    "reb_jeonse",
    "last_trade_price",
    "last_trade_date",
    "last_trade_floor",
    "last_trade_type",
    "note",
]

PRICE_COLUMNS = [
    "sale_min_normal",
    "sale_min_special",
    "sale_max",
    "jeonse_min_normal",
    "jeonse_min_special",
    "kb_price",
    "kb_jeonse",
    "reb_price",
    "reb_jeonse",
    "last_trade_price",
]

COUNT_COLUMNS = ["sale_count", "jeonse_count"]


def parse_opt_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    return int(s)


def load_complex_registry() -> tuple[dict[str, set[str]], list[str]]:
    data = yaml.safe_load(COMPLEXES_PATH.read_text(encoding="utf-8")) or {}
    registry: dict[str, set[str]] = {}
    config_errors: list[str] = []
    for c in data.get("complexes", []):
        cid = c["id"]
        tracked = c.get("tracked_areas", [])
        areas = {str(a["area_type"]) for a in tracked}
        registry[cid] = areas
        primaries = [a for a in tracked if a.get("is_primary") is True]
        if len(primaries) != 1:
            config_errors.append(
                f"config/complexes.yaml: complex '{cid}' must have exactly 1 tracked_area with is_primary: true (found {len(primaries)})"
            )
    return registry, config_errors


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    if not COMPLEXES_PATH.exists():
        print(f"[ERROR] Missing {COMPLEXES_PATH}", file=sys.stderr)
        return 1

    registry, config_errors = load_complex_registry()
    errors.extend(config_errors)
    csv_files = sorted(WEEKLY_DIR.glob("*.csv"))
    if not csv_files:
        print(f"[ERROR] No weekly CSV files found in {WEEKLY_DIR}", file=sys.stderr)
        return 1

    prev_prices: dict[tuple[str, str], dict[str, int]] = {}

    for csv_path in csv_files:
        expected_week = csv_path.stem
        seen_keys: set[tuple[str, str]] = set()

        with csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            missing_cols = [col for col in REQUIRED_COLUMNS if col not in headers]
            if missing_cols:
                errors.append(f"{csv_path.name}: missing columns {missing_cols}")
                continue

            for idx, row in enumerate(reader, start=2):
                cid = (row.get("complex_id") or "").strip()
                area = (row.get("area_type") or "").strip()
                week = (row.get("week") or "").strip()

                if week != expected_week:
                    errors.append(
                        f"{csv_path.name}:{idx}: week '{week}' != filename '{expected_week}'"
                    )

                if cid not in registry:
                    errors.append(f"{csv_path.name}:{idx}: unknown complex_id '{cid}'")
                elif area not in registry[cid]:
                    warnings.append(
                        f"{csv_path.name}:{idx}: area_type '{area}' not listed in config/complexes.yaml for '{cid}'"
                    )

                key = (cid, area)
                if key in seen_keys:
                    errors.append(f"{csv_path.name}:{idx}: duplicate row for {key}")
                seen_keys.add(key)

                parsed: dict[str, int | None] = {}
                for col in PRICE_COLUMNS + COUNT_COLUMNS:
                    raw = row.get(col, "")
                    try:
                        val = parse_opt_int(raw)
                    except ValueError:
                        errors.append(
                            f"{csv_path.name}:{idx}: '{col}' must be an integer (got '{raw}')"
                        )
                        continue
                    parsed[col] = val
                    if val is not None and val < 0:
                        errors.append(f"{csv_path.name}:{idx}: '{col}' cannot be negative ({val})")

                # Sanity ranges for prices (unit: manwon)
                for col in ("sale_min_normal", "sale_min_special", "sale_max", "kb_price", "last_trade_price"):
                    v = parsed.get(col)
                    if v is not None and (v < 10000 or v > 1500000):
                        warnings.append(
                            f"{csv_path.name}:{idx}: '{col}'={v} looks unusual (expected manwon, e.g. 155000)"
                        )

                s_norm = parsed.get("sale_min_normal")
                s_spec = parsed.get("sale_min_special")
                s_max = parsed.get("sale_max")
                if s_norm is not None and s_max is not None and s_norm > s_max:
                    errors.append(
                        f"{csv_path.name}:{idx}: sale_min_normal ({s_norm}) > sale_max ({s_max})"
                    )
                if s_spec is not None and s_max is not None and s_spec > s_max:
                    errors.append(
                        f"{csv_path.name}:{idx}: sale_min_special ({s_spec}) > sale_max ({s_max})"
                    )

                # Week-over-week spike check (>25% single-week jump warning)
                prev = prev_prices.get(key, {})
                for col in ("sale_min_normal", "kb_price"):
                    curr_v = parsed.get(col)
                    prev_v = prev.get(col)
                    if curr_v is not None and prev_v is not None and prev_v > 0:
                        pct = abs(curr_v - prev_v) / prev_v
                        if pct > 0.25:
                            warnings.append(
                                f"{csv_path.name}:{idx}: {cid} {area} {col} jumped {pct*100:.1f}% ({prev_v} -> {curr_v})"
                            )
                prev_prices[key] = {
                    col: v for col in ("sale_min_normal", "kb_price") if (v := parsed.get(col)) is not None
                }

    # Validate data/auctions/cases.csv if present
    if AUCTIONS_CASES_PATH.exists():
        seen_cases: set[tuple[str, str, str]] = set()
        with AUCTIONS_CASES_PATH.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            missing_ac = [c for c in AUCTION_CASE_COLUMNS if c not in headers]
            if missing_ac:
                errors.append(f"auctions/cases.csv: missing columns {missing_ac}")
            else:
                for idx, row in enumerate(reader, start=2):
                    cid = (row.get("complex_id") or "").strip()
                    if cid not in registry:
                        errors.append(f"auctions/cases.csv:{idx}: unknown complex_id '{cid}'")
                    ckey = (
                        (row.get("court") or "").strip(),
                        (row.get("case_no") or "").strip(),
                        (row.get("item_no") or "").strip(),
                    )
                    if ckey in seen_cases:
                        errors.append(f"auctions/cases.csv:{idx}: duplicate case {ckey}")
                    seen_cases.add(ckey)
                    for col in ("claim_amount", "appraisal_price", "min_bid_price", "next_min_bid_price", "comp_asking_price", "winning_price", "fail_count"):
                        raw = row.get(col, "")
                        try:
                            val = parse_opt_int(raw)
                        except ValueError:
                            errors.append(f"auctions/cases.csv:{idx}: '{col}' must be integer (got '{raw}')")
                            continue
                        if val is not None and val < 0:
                            errors.append(f"auctions/cases.csv:{idx}: '{col}' cannot be negative ({val})")

    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)

    if errors:
        print(f"Validation FAILED with {len(errors)} error(s).", file=sys.stderr)
        return 1

    print(f"Validation OK ({len(csv_files)} weekly file(s), {len(warnings)} warning(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
