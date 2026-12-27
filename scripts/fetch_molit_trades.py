#!/usr/bin/env python3
"""Fetch apartment sale transactions from the official MOLIT Open API (data.go.kr).

Reads `MOLIT_API_KEY` from the environment or repo-root `.env` (gitignored).
Endpoint: https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade

Usage:
  python3 scripts/fetch_molit_trades.py --months 6
  python3 scripts/fetch_molit_trades.py --months 6 --update-week 2026-W51
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import statistics
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
TRADES_OUT_PATH = ROOT / "data" / "transactions" / "apt_trades.csv"
WEEKLY_DIR = ROOT / "data" / "weekly"

API_ENDPOINT = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"

TRADE_CSV_COLUMNS = [
    "deal_date",
    "complex_id",
    "complex_name",
    "area_type",
    "exclu_use_ar",
    "floor",
    "deal_amount",
    "dealing_gbn",
    "umd_nm",
    "lawd_cd",
    "deal_ymd",
]


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, val = s.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def recent_ymds(months: int, ref_date: dt.date) -> list[str]:
    result: list[str] = []
    year, month = ref_date.year, ref_date.month
    for _ in range(months):
        result.append(f"{year}{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return result


def fetch_month(service_key: str, lawd_cd: str, deal_ymd: str) -> list[dict[str, str]]:
    """Fetch all pages of apartment trades for a (lawd_cd, deal_ymd) pair."""
    all_items: list[dict[str, str]] = []
    page_no = 1
    num_of_rows = 1000

    while True:
        params = urllib.parse.urlencode(
            {
                "serviceKey": service_key,
                "LAWD_CD": lawd_cd,
                "DEAL_YMD": deal_ymd,
                "pageNo": page_no,
                "numOfRows": num_of_rows,
            }
        )
        url = f"{API_ENDPOINT}?{params}"
        req = urllib.request.Request(url, headers={"Accept": "application/xml"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()

        root = ET.fromstring(raw)
        code = (root.findtext("./header/resultCode") or "").strip()
        msg = (root.findtext("./header/resultMsg") or "").strip()
        if code not in ("00", "000"):
            raise RuntimeError(f"MOLIT API error ({lawd_cd}/{deal_ymd}): [{code}] {msg}")

        items = root.findall("./body/items/item")
        for item in items:
            row = {child.tag: (child.text or "").strip() for child in item}
            all_items.append(row)

        total_count = int((root.findtext("./body/totalCount") or "0").strip() or "0")
        if page_no * num_of_rows >= total_count or not items:
            break
        page_no += 1

    return all_items


def normalize_name(s: str) -> str:
    return "".join(s.split()).lower()


def match_area_type(complex_cfg: dict[str, Any], exclu_ar: float) -> str | None:
    """Match a transaction's exclusive area (㎡) to the closest tracked area within ±0.05㎡."""
    best_type: str | None = None
    best_diff = 0.05
    for area in complex_cfg.get("tracked_areas", []):
        target_ar = area.get("exclusive_m2")
        if target_ar is None:
            continue
        diff = abs(exclu_ar - float(target_ar))
        if diff <= best_diff:
            best_diff = diff
            best_type = str(area["area_type"])
    return best_type


def update_weekly_csv(week: str, latest_by_key: dict[tuple[str, str], dict[str, Any]]) -> int:
    csv_path = WEEKLY_DIR / f"{week}.csv"
    if not csv_path.exists():
        print(f"[WARN] Weekly CSV not found: {csv_path}", file=sys.stderr)
        return 0

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    updated = 0
    for row in rows:
        key = (row["complex_id"], row["area_type"])
        trade = latest_by_key.get(key)
        if not trade:
            continue
        existing_date = (row.get("last_trade_date") or "").strip()
        # Update if empty or if API has a newer/equal transaction
        if not existing_date or trade["deal_date"] >= existing_date:
            row["last_trade_price"] = str(trade["deal_amount"])
            row["last_trade_date"] = trade["deal_date"]
            row["last_trade_floor"] = str(trade["floor"])
            row["last_trade_type"] = "매매"
            updated += 1

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch apartment trades via MOLIT Open API.")
    parser.add_argument("--months", type=int, default=6, help="Number of recent months to query (default: 6)")
    parser.add_argument("--ref-date", type=str, default=None, help="Reference date YYYY-MM-DD (default: today)")
    parser.add_argument("--update-week", type=str, default=None, help="Also update last_trade_* in data/weekly/<week>.csv")
    args = parser.parse_args()

    load_dotenv(ENV_PATH)
    service_key = (os.environ.get("MOLIT_API_KEY") or "").strip()
    if not service_key:
        print("[ERROR] MOLIT_API_KEY not found in environment or .env", file=sys.stderr)
        return 1

    cfg = yaml.safe_load(COMPLEXES_PATH.read_text(encoding="utf-8")) or {}
    complexes = cfg.get("complexes", [])

    # Only completed apartment complexes are served by RTMSDataSvcAptTrade (분양권 uses separate API)
    apt_complexes = [
        c for c in complexes if c.get("lawd_cd") and c.get("complex_type", "아파트") == "아파트"
    ]
    if not apt_complexes:
        print("[WARN] No completed apartment complexes with lawd_cd configured.")
        return 0

    ref_date = dt.date.fromisoformat(args.ref_date) if args.ref_date else dt.date.today()
    ymds = recent_ymds(args.months, ref_date)

    # Deduplicate (lawd_cd, ymd) calls across all complexes
    lawd_codes = sorted({str(c["lawd_cd"]) for c in apt_complexes})
    print(f"Querying MOLIT API: {len(lawd_codes)} district(s) x {len(ymds)} month(s) ({ymds[-1]}..{ymds[0]})...")

    raw_by_lawd_ymd: dict[tuple[str, str], list[dict[str, str]]] = {}
    for code in lawd_codes:
        for ymd in ymds:
            items = fetch_month(service_key, code, ymd)
            raw_by_lawd_ymd[(code, ymd)] = items

    matched_rows: list[dict[str, Any]] = []
    seen_dedup: set[tuple[str, str, str, str, int]] = set()

    for c in apt_complexes:
        cid = c["id"]
        target_lawd = str(c["lawd_cd"])
        target_name = normalize_name(c.get("molit_apt_name") or c["name"])
        target_umd = normalize_name(c.get("molit_umd_nm") or "")

        for ymd in ymds:
            for item in raw_by_lawd_ymd.get((target_lawd, ymd), []):
                # Skip cancelled deals
                if item.get("cdealType") == "O":
                    continue
                apt_nm = item.get("aptNm") or ""
                if normalize_name(apt_nm) != target_name:
                    continue
                umd_nm = item.get("umdNm") or ""
                if target_umd and normalize_name(umd_nm) != target_umd:
                    continue

                try:
                    exclu_ar = float(item.get("excluUseAr") or "0")
                    amount = int((item.get("dealAmount") or "0").replace(",", ""))
                    year = int(item.get("dealYear") or "0")
                    month = int(item.get("dealMonth") or "0")
                    day = int(item.get("dealDay") or "0")
                except ValueError:
                    continue

                area_type = match_area_type(c, exclu_ar)
                if not area_type:
                    continue

                deal_date = f"{year:04d}-{month:02d}-{day:02d}"
                floor = item.get("floor") or ""
                dedup_key = (cid, area_type, deal_date, floor, amount)
                if dedup_key in seen_dedup:
                    continue
                seen_dedup.add(dedup_key)

                matched_rows.append(
                    {
                        "deal_date": deal_date,
                        "complex_id": cid,
                        "complex_name": c["name"],
                        "area_type": area_type,
                        "exclu_use_ar": f"{exclu_ar:.2f}",
                        "floor": floor,
                        "deal_amount": amount,
                        "dealing_gbn": item.get("dealingGbn") or "",
                        "umd_nm": umd_nm,
                        "lawd_cd": target_lawd,
                        "deal_ymd": ymd,
                    }
                )

    matched_rows.sort(key=lambda r: (r["deal_date"], r["complex_id"], r["area_type"], r["deal_amount"]), reverse=True)

    TRADES_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TRADES_OUT_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TRADE_CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(matched_rows)

    print(f"Saved {len(matched_rows)} matched transaction(s) -> {TRADES_OUT_PATH.relative_to(ROOT)}")

    # Compute latest trade per (complex_id, area_type), skipping direct-deal outliers (>=20% vs broker median)
    # Note: all raw trades including direct-deal outliers remain stored in data/transactions/apt_trades.csv.
    broker_prices_by_key: dict[tuple[str, str], list[int]] = {}
    for r in matched_rows:
        if (r.get("dealing_gbn") or "").strip() != "직거래":
            broker_prices_by_key.setdefault((r["complex_id"], r["area_type"]), []).append(r["deal_amount"])

    latest_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for r in matched_rows:
        key = (r["complex_id"], r["area_type"])
        if key in latest_by_key:
            continue
        if (r.get("dealing_gbn") or "").strip() == "직거래":
            b_prices = broker_prices_by_key.get(key) or []
            if b_prices:
                med = statistics.median(b_prices)
                if med > 0 and abs(r["deal_amount"] / med - 1.0) * 100.0 >= 20.0:
                    continue
        latest_by_key[key] = r

    print("\nLatest matched trades per tracked area:")
    for (cid, area), r in sorted(latest_by_key.items()):
        print(
            f"  - {r['complex_name']} {area}: {r['deal_amount']:,}만원 ({r['deal_date']}, {r['floor']}층, 전용 {r['exclu_use_ar']}㎡)"
        )

    if args.update_week:
        cnt = update_weekly_csv(args.update_week, latest_by_key)
        print(f"\nUpdated {cnt} row(s) in data/weekly/{args.update_week}.csv")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
