#!/usr/bin/env python3
"""Generate MkDocs Markdown reports, Chart.js configs, Naver Map assets, and navigation.

All heavy rendering logic lives in `scripts/lib/`:
  - `lib/common.py`: shared constants, formatters, badges, CSV/YAML loaders
  - `lib/prices.py`: overview, weekly price reports, complex detail pages (incl. 6m trades)
  - `lib/auctions.py`: auctions overview, weekly auction reports, case detail cards
  - `lib/site_assets.py`: full-screen map page, Naver Map JS assets, mkdocs.yml nav
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

# Ensure sibling `lib/` package is importable regardless of working directory
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lib.auctions import build_auctions_page, build_sold_auctions_page, build_weekly_auction_report
from lib.common import (
    AUCTION_DOCS_DIR,
    COMPLEX_DOCS_DIR,
    DOCS_DIR,
    WEEKLY_DOCS_DIR,
    effective_sale_min,
    filter_display_trades,
    load_apt_trades,
    load_auction_cases,
    load_auction_events,
    load_auction_policy,
    load_auction_snapshots,
    load_complexes,
    load_trade_filter_config,
    load_weekly_data,
    sanitize_weekly_rows_for_pages,
    week_representative_date,
)
from lib.prices import build_complex_page, build_overview, build_weekly_report
from lib.site_assets import build_full_map_page, update_mkdocs_nav, write_map_assets


def main() -> int:
    complexes = load_complexes()
    weeks, by_week = load_weekly_data()
    if not weeks:
        raise RuntimeError("No weekly CSV files found in data/weekly/")

    trades_by_key = load_apt_trades()
    exclude_direct_outliers, outlier_threshold_pct = load_trade_filter_config()
    sold_comp_max_months = load_auction_policy()
    auction_cases = load_auction_cases()
    auction_events = load_auction_events()
    snap_weeks, snaps_by_week = load_auction_snapshots()

    WEEKLY_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    COMPLEX_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    AUCTION_DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # Unified single representative date per week (latest date within that week)
    week_date_map = {w: week_representative_date(by_week[w], w) for w in weeks}
    snap_date_map = {sw: week_representative_date(snaps_by_week[sw], sw) for sw in snap_weeks}

    raw_latest_map = {(r["complex_id"], r["area_type"]): r for r in by_week[weeks[-1]]}

    # Filter out direct-deal outliers for Pages display (raw CSV data stays untouched)
    display_trades_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    excluded_trades_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for key, tlist in trades_by_key.items():
        wrow = raw_latest_map.get(key, {})
        fallback_ref = wrow.get("kb_price") or effective_sale_min(wrow)
        disp, excl = filter_display_trades(
            tlist,
            fallback_ref_price=fallback_ref,
            exclude_outliers=exclude_direct_outliers,
            threshold_pct=outlier_threshold_pct,
        )
        display_trades_by_key[key] = disp
        excluded_trades_by_key[key] = excl

    by_week = sanitize_weekly_rows_for_pages(
        by_week,
        display_trades_by_key,
        excluded_trades_by_key,
        exclude_outliers=exclude_direct_outliers,
        threshold_pct=outlier_threshold_pct,
    )

    # Index history per (complex_id, area_type)
    history_by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for w in weeks:
        for r in by_week[w]:
            history_by_key[(r["complex_id"], r["area_type"])].append(r)

    latest_weekly_map = {(r["complex_id"], r["area_type"]): r for r in by_week[weeks[-1]]}

    # Index auctions & snapshots per complex_id
    auctions_by_complex: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ac in auction_cases:
        auctions_by_complex[ac["complex_id"]].append(ac)

    events_by_complex: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in auction_events:
        events_by_complex[ev["complex_id"]].append(ev)

    snaps_by_complex: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for sw in snap_weeks:
        for srow in snaps_by_week[sw]:
            snaps_by_complex[srow["complex_id"]].append((sw, srow))

    # 1. Overview (docs/overview.md)
    overview_md = build_overview(complexes, weeks, by_week, week_date_map, auction_cases)
    (DOCS_DIR / "overview.md").write_text(overview_md + "\n", encoding="utf-8")

    # 2. Weekly price summary archives (docs/weekly/*.md)
    for idx, w in enumerate(weeks):
        prev_w = weeks[idx - 1] if idx > 0 else None
        weekly_md = build_weekly_report(
            w,
            prev_w,
            complexes,
            by_week[w],
            by_week[prev_w] if prev_w else None,
            week_date_map,
        )
        (WEEKLY_DOCS_DIR / f"{w}.md").write_text(weekly_md + "\n", encoding="utf-8")

    # 3. Auctions dashboard (docs/auctions/index.md) + sold archive (docs/auctions/sold.md) + per-week auction reports
    latest_date = week_date_map[weeks[-1]]
    latest_auc_date = snap_date_map[snap_weeks[-1]] if snap_weeks else latest_date
    auctions_md = build_auctions_page(
        complexes,
        latest_weekly_map,
        auction_cases,
        auction_events,
        snap_weeks,
        snaps_by_week,
        sold_comp_max_months=sold_comp_max_months,
    )
    (AUCTION_DOCS_DIR / "index.md").write_text(auctions_md + "\n", encoding="utf-8")

    sold_md = build_sold_auctions_page(
        complexes,
        latest_weekly_map,
        auction_cases,
        latest_auc_date,
        sold_comp_max_months=sold_comp_max_months,
    )
    (AUCTION_DOCS_DIR / "sold.md").write_text(sold_md + "\n", encoding="utf-8")

    week_set = set(weeks)
    events_by_week: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in auction_events:
        if ev.get("week"):
            events_by_week[ev["week"]].append(ev)

    for idx, sw in enumerate(snap_weeks):
        prev_sw = snap_weeks[idx - 1] if idx > 0 else None
        sw_weekly_rows = by_week.get(sw, by_week[weeks[-1]])
        sw_weekly_map = {(r["complex_id"], r["area_type"]): r for r in sw_weekly_rows}
        wk_auc_md = build_weekly_auction_report(
            sw,
            prev_sw,
            complexes,
            snaps_by_week[sw],
            snaps_by_week[prev_sw] if prev_sw else None,
            events_by_week.get(sw, []),
            auction_cases,
            sw_weekly_map,
            sw in week_set,
            sold_comp_max_months=sold_comp_max_months,
        )
        (AUCTION_DOCS_DIR / f"{sw}.md").write_text(wk_auc_md + "\n", encoding="utf-8")

    # 4. Complex detail pages (docs/complexes/*.md)
    for c in complexes:
        area_hist: dict[str, list[dict[str, Any]]] = {}
        area_trades: dict[str, list[dict[str, Any]]] = {}
        area_excl_direct: dict[str, int] = {}
        for area_cfg in c.get("tracked_areas", []):
            area = str(area_cfg["area_type"])
            area_hist[area] = history_by_key.get((c["id"], area), [])
            area_trades[area] = display_trades_by_key.get((c["id"], area), [])
            area_excl_direct[area] = len(excluded_trades_by_key.get((c["id"], area), []))
        complex_md = build_complex_page(
            c,
            area_hist,
            area_trades,
            area_excl_direct,
            week_date_map,
            latest_weekly_map,
            auctions_by_complex.get(c["id"], []),
            events_by_complex.get(c["id"], []),
            snaps_by_complex.get(c["id"], []),
            latest_date=latest_auc_date,
            sold_comp_max_months=sold_comp_max_months,
        )
        (COMPLEX_DOCS_DIR / f"{c['id']}.md").write_text(complex_md + "\n", encoding="utf-8")

    # 5. Full-width Naver Map landing page (docs/index.md) + JS assets
    full_map_md = build_full_map_page(complexes, latest_date)
    (DOCS_DIR / "index.md").write_text(full_map_md + "\n", encoding="utf-8")
    write_map_assets(complexes, latest_weekly_map, auctions_by_complex)

    # 6. Update mkdocs.yml nav
    update_mkdocs_nav(complexes, weeks, week_date_map, snap_weeks, snap_date_map)

    print(
        f"Built docs successfully: 1 overview, 1 full map, {len(weeks)} weekly report(s), "
        f"1 auction overview + {len(snap_weeks)} weekly auction report(s), {len(complexes)} complex page(s)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
