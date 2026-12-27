#!/usr/bin/env python3
"""Validate config/complexes.yaml, weekly price CSVs, and court auction CSVs."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"
AUCTIONS_DIR = ROOT / "data" / "auctions"
AUCTIONS_CASES_PATH = AUCTIONS_DIR / "cases.csv"
AUCTIONS_EVENTS_PATH = AUCTIONS_DIR / "events.csv"
AUCTIONS_SNAPSHOTS_DIR = AUCTIONS_DIR / "snapshots"

KNOWN_REGIONS = {"구성남", "분당", "수지", "송파", "잠실"}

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

AUCTION_EVENT_COLUMNS = [
    "date",
    "week",
    "court",
    "case_no",
    "item_no",
    "complex_id",
    "status",
    "fail_count",
    "min_bid_price",
    "min_bid_rate",
    "comp_asking_price",
    "winning_price",
    "note",
]

AUCTION_SNAPSHOT_COLUMNS = [
    "date",
    "week",
    "complex_id",
    "window_scope",
    "active_count",
    "pending_count",
    "delta_active",
    "delta_pending",
    "new_count",
    "failed_count",
    "week_new_cases",
    "week_failed_events",
    "week_sold_events",
    "week_withdrawn_events",
    "appraisal_low",
    "appraisal_high",
    "min_bid_low",
    "min_bid_high",
    "avg_min_bid_rate",
    "best_discount_amount",
    "best_discount_pct",
    "avg_discount_pct",
    "sold_count",
    "avg_winning_rate",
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


def parse_opt_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    return float(s)


def load_complex_registry() -> tuple[dict[str, set[str]], list[str], list[str]]:
    data = yaml.safe_load(COMPLEXES_PATH.read_text(encoding="utf-8")) or {}
    registry: dict[str, set[str]] = {}
    config_errors: list[str] = []
    config_warnings: list[str] = []

    for c in data.get("complexes", []):
        cid = c.get("id")
        if not cid:
            config_errors.append("config/complexes.yaml: complex entry missing 'id'")
            continue
        if cid in registry:
            config_errors.append(f"config/complexes.yaml: duplicate complex id '{cid}'")

        tracked = c.get("tracked_areas", [])
        areas = {str(a["area_type"]) for a in tracked}
        registry[cid] = areas

        primaries = [a for a in tracked if a.get("is_primary") is True]
        if len(primaries) != 1:
            config_errors.append(
                f"config/complexes.yaml: complex '{cid}' must have exactly 1 tracked_area with is_primary: true (found {len(primaries)})"
            )

        # Region check
        region = (c.get("region") or "").strip()
        if not region:
            config_errors.append(f"config/complexes.yaml: complex '{cid}' missing 'region'")
        elif region not in KNOWN_REGIONS:
            config_warnings.append(
                f"config/complexes.yaml: complex '{cid}' has custom region '{region}' (known: {sorted(KNOWN_REGIONS)})"
            )

        # Coordinates (lat / lng) validation for Naver Map integration
        lat = c.get("lat")
        lng = c.get("lng")
        if lat is None or lng is None:
            config_errors.append(
                f"config/complexes.yaml: complex '{cid}' missing 'lat'/'lng' coordinates for Naver Map"
            )
        else:
            try:
                lat_f = float(lat)
                lng_f = float(lng)
                if not (33.0 <= lat_f <= 39.0 and 124.0 <= lng_f <= 132.0):
                    config_errors.append(
                        f"config/complexes.yaml: complex '{cid}' lat/lng ({lat_f}, {lng_f}) out of South Korea bounds"
                    )
            except (TypeError, ValueError):
                config_errors.append(
                    f"config/complexes.yaml: complex '{cid}' lat/lng must be numeric (got {lat!r}, {lng!r})"
                )

    return registry, config_errors, config_warnings


def validate_weekly_files(
    registry: dict[str, set[str]],
    errors: list[str],
    warnings: list[str],
) -> int:
    csv_files = sorted(WEEKLY_DIR.glob("*.csv"))
    if not csv_files:
        errors.append(f"No weekly CSV files found in {WEEKLY_DIR}")
        return 0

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

    return len(csv_files)


def validate_auction_files(
    registry: dict[str, set[str]],
    errors: list[str],
    warnings: list[str],
) -> tuple[int, int]:
    # 1. cases.csv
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
                    for col in (
                        "claim_amount",
                        "appraisal_price",
                        "min_bid_price",
                        "min_bid_rate",
                        "next_min_bid_price",
                        "comp_asking_price",
                        "winning_price",
                        "winning_rate",
                        "fail_count",
                    ):
                        raw = row.get(col, "")
                        try:
                            val = parse_opt_int(raw)
                        except ValueError:
                            errors.append(f"auctions/cases.csv:{idx}: '{col}' must be integer (got '{raw}')")
                            continue
                        if val is not None and val < 0:
                            errors.append(f"auctions/cases.csv:{idx}: '{col}' cannot be negative ({val})")
                    for col in ("exclusive_m2", "land_right_m2"):
                        raw = row.get(col, "")
                        try:
                            fval = parse_opt_float(raw)
                        except ValueError:
                            errors.append(f"auctions/cases.csv:{idx}: '{col}' must be numeric (got '{raw}')")
                            continue
                        if fval is not None and fval < 0:
                            errors.append(f"auctions/cases.csv:{idx}: '{col}' cannot be negative ({fval})")

    # 2. events.csv
    event_count = 0
    if AUCTIONS_EVENTS_PATH.exists():
        with AUCTIONS_EVENTS_PATH.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            missing_ev = [c for c in AUCTION_EVENT_COLUMNS if c not in headers]
            if missing_ev:
                errors.append(f"auctions/events.csv: missing columns {missing_ev}")
            else:
                for idx, row in enumerate(reader, start=2):
                    event_count += 1
                    cid = (row.get("complex_id") or "").strip()
                    if cid not in registry:
                        errors.append(f"auctions/events.csv:{idx}: unknown complex_id '{cid}'")
                    if not (row.get("case_no") or "").strip():
                        errors.append(f"auctions/events.csv:{idx}: missing 'case_no'")
                    for col in ("fail_count", "min_bid_price", "min_bid_rate", "comp_asking_price", "winning_price"):
                        raw = row.get(col, "")
                        try:
                            val = parse_opt_int(raw)
                        except ValueError:
                            errors.append(f"auctions/events.csv:{idx}: '{col}' must be integer (got '{raw}')")
                            continue
                        if val is not None and val < 0:
                            errors.append(f"auctions/events.csv:{idx}: '{col}' cannot be negative ({val})")

    # 3. snapshots/YYYY-Www.csv
    snap_files = sorted(AUCTIONS_SNAPSHOTS_DIR.glob("*.csv")) if AUCTIONS_SNAPSHOTS_DIR.exists() else []
    non_neg_int_cols = (
        "active_count",
        "pending_count",
        "new_count",
        "failed_count",
        "week_new_cases",
        "week_failed_events",
        "week_sold_events",
        "week_withdrawn_events",
        "appraisal_low",
        "appraisal_high",
        "min_bid_low",
        "min_bid_high",
        "sold_count",
    )
    signed_int_cols = ("delta_active", "delta_pending", "best_discount_amount")
    float_cols = ("avg_min_bid_rate", "best_discount_pct", "avg_discount_pct", "avg_winning_rate")

    for snap_path in snap_files:
        expected_week = snap_path.stem
        seen_snap: set[tuple[str, str]] = set()
        with snap_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            missing_sn = [c for c in AUCTION_SNAPSHOT_COLUMNS if c not in headers]
            if missing_sn:
                errors.append(f"auctions/snapshots/{snap_path.name}: missing columns {missing_sn}")
                continue
            for idx, row in enumerate(reader, start=2):
                cid = (row.get("complex_id") or "").strip()
                wk = (row.get("week") or "").strip()
                if wk != expected_week:
                    errors.append(
                        f"auctions/snapshots/{snap_path.name}:{idx}: week '{wk}' != filename '{expected_week}'"
                    )
                if cid not in registry:
                    errors.append(f"auctions/snapshots/{snap_path.name}:{idx}: unknown complex_id '{cid}'")
                skey = (wk, cid)
                if skey in seen_snap:
                    errors.append(f"auctions/snapshots/{snap_path.name}:{idx}: duplicate row for {skey}")
                seen_snap.add(skey)

                for col in non_neg_int_cols:
                    raw = row.get(col, "")
                    try:
                        val = parse_opt_int(raw)
                    except ValueError:
                        errors.append(
                            f"auctions/snapshots/{snap_path.name}:{idx}: '{col}' must be integer (got '{raw}')"
                        )
                        continue
                    if val is not None and val < 0:
                        errors.append(
                            f"auctions/snapshots/{snap_path.name}:{idx}: '{col}' cannot be negative ({val})"
                        )
                for col in signed_int_cols:
                    raw = row.get(col, "")
                    try:
                        parse_opt_int(raw)
                    except ValueError:
                        errors.append(
                            f"auctions/snapshots/{snap_path.name}:{idx}: '{col}' must be integer (got '{raw}')"
                        )
                for col in float_cols:
                    raw = row.get(col, "")
                    try:
                        parse_opt_float(raw)
                    except ValueError:
                        errors.append(
                            f"auctions/snapshots/{snap_path.name}:{idx}: '{col}' must be numeric (got '{raw}')"
                        )

    return event_count, len(snap_files)


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    if not COMPLEXES_PATH.exists():
        print(f"[ERROR] Missing {COMPLEXES_PATH}", file=sys.stderr)
        return 1

    registry, config_errors, config_warnings = load_complex_registry()
    errors.extend(config_errors)
    warnings.extend(config_warnings)

    weekly_count = validate_weekly_files(registry, errors, warnings)
    event_count, snap_count = validate_auction_files(registry, errors, warnings)

    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)

    if errors:
        print(f"Validation FAILED with {len(errors)} error(s).", file=sys.stderr)
        return 1

    print(
        f"Validation OK ({len(registry)} complex(es), {weekly_count} weekly file(s), "
        f"{event_count} auction event(s), {snap_count} auction snapshot(s), {len(warnings)} warning(s))."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
