#!/usr/bin/env python3
"""Generate MkDocs Markdown reports, Chart.js configs, and navigation from config/ and data/."""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]


def fmt_date_ko(date_str: str | None) -> str:
    """Format 'YYYY-MM-DD' as '2026년 12월 26일 (토)'."""
    if not date_str or date_str == "-":
        return "-"
    try:
        d = dt.date.fromisoformat(date_str.strip()[:10])
        return f"{d.year}년 {d.month}월 {d.day}일 ({WEEKDAY_KO[d.weekday()]})"
    except ValueError:
        return date_str


def fmt_date_short(date_str: str | None) -> str:
    """Format 'YYYY-MM-DD' for compact chart axes as '2026.12.26 (토)'."""
    if not date_str or date_str == "-":
        return "-"
    try:
        d = dt.date.fromisoformat(date_str.strip()[:10])
        return f"{d.year}.{d.month:02d}.{d.day:02d} ({WEEKDAY_KO[d.weekday()]})"
    except ValueError:
        return date_str

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"
AUCTIONS_DIR = ROOT / "data" / "auctions"
AUCTION_CASES_PATH = AUCTIONS_DIR / "cases.csv"
AUCTION_EVENTS_PATH = AUCTIONS_DIR / "events.csv"
AUCTION_SNAPSHOTS_DIR = AUCTIONS_DIR / "snapshots"
NOTES_DIR = ROOT / "notes"
WEEKLY_NOTES_DIR = NOTES_DIR / "weekly"
AUCTION_NOTES_DIR = NOTES_DIR / "auctions"
DOCS_DIR = ROOT / "docs"
JS_ASSETS_DIR = DOCS_DIR / "assets" / "javascripts"
WEEKLY_DOCS_DIR = DOCS_DIR / "weekly"
COMPLEX_DOCS_DIR = DOCS_DIR / "complexes"
AUCTION_DOCS_DIR = DOCS_DIR / "auctions"
MKDOCS_PATH = ROOT / "mkdocs.yml"

AUCTION_ACTIVE_STATUSES = {"신건", "유찰", "재매각", "변경", "매각예정", "예정"}
AUCTION_PENDING_STATUSES = {"진행대기"}
AUCTION_SOLD_STATUSES = {"매각", "낙찰"}

NAV_START = "# === AUTO-GENERATED NAV START ==="
NAV_END = "# === AUTO-GENERATED NAV END ==="

INT_FIELDS = [
    "sale_min_normal",
    "sale_min_special",
    "sale_max",
    "sale_count",
    "jeonse_min_normal",
    "jeonse_min_special",
    "jeonse_count",
    "kb_price",
    "kb_jeonse",
    "reb_price",
    "reb_jeonse",
    "last_trade_price",
]

PALETTE = [
    "#0f766e",  # teal
    "#2563eb",  # blue
    "#dc2626",  # red
    "#d97706",  # amber
    "#7c3aed",  # violet
    "#059669",  # emerald
    "#db2777",  # pink
    "#475569",  # slate
]


REGION_META: dict[str, tuple[str, str]] = {
    "구성남": ("guseongnam", "#0d9488"),
    "분당": ("bundang", "#2563eb"),
    "수지": ("suji", "#db2777"),
    "송파": ("songpa", "#7c3aed"),
    "잠실": ("jamsil", "#ea580c"),
}


def region_slug(region: str) -> str:
    return REGION_META.get(region, ("default", "#475569"))[0]


def region_color(region: str, fallback_idx: int) -> str:
    if region in REGION_META:
        return REGION_META[region][1]
    return PALETTE[fallback_idx % len(PALETTE)]


def region_badge(region: str, sub_region: str | None = None) -> str:
    slug = region_slug(region)
    label = f"{region} · {sub_region}" if sub_region else region
    return f'<span class="tag-region tag-region--{slug}">{label}</span>'


def parse_opt_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    s = raw.strip()
    return int(s) if s else None


def parse_opt_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    s = raw.strip()
    return float(s) if s else None


def fmt_eok_compact(manwon: int | None) -> str:
    """Format manwon as compact sortable '16.15억'."""
    if manwon is None:
        return "-"
    return f"{manwon / 10000:.2f}억"


def fmt_eok_korean(manwon: int | None) -> str:
    """Format manwon as exact Korean '16억 1,500'."""
    if manwon is None:
        return "-"
    eok = manwon // 10000
    rem = manwon % 10000
    if eok > 0 and rem > 0:
        return f"{eok}억 {rem:,}"
    if eok > 0:
        return f"{eok}억"
    return f"{rem:,}만"


def fmt_delta_amount(diff: int) -> str:
    sign = "+" if diff > 0 else "-"
    abs_val = abs(diff)
    if abs_val >= 10000:
        eok = abs_val // 10000
        rem = abs_val % 10000
        if rem > 0:
            return f"{sign}{eok}억 {rem:,}"
        return f"{sign}{eok}억"
    return f"{sign}{abs_val:,}만"


def delta_badge(curr: int | None, prev: int | None) -> str:
    if curr is None or prev is None:
        return '<span class="delta-flat">-</span>'
    diff = curr - prev
    if diff > 0:
        return f'<span class="delta-up">▲ {fmt_delta_amount(diff)}</span>'
    if diff < 0:
        return f'<span class="delta-down">▼ {fmt_delta_amount(diff)}</span>'
    return '<span class="delta-flat">보합</span>'


def count_delta_badge(delta: int | None) -> str:
    if delta is None:
        return ""
    if delta > 0:
        return f' <span class="delta-up">+{delta}</span>'
    if delta < 0:
        return f' <span class="delta-down">{delta}</span>'
    return ' <span class="delta-flat">(0)</span>'


def calc_discount(price: int | None, comp_price: int | None) -> tuple[int | None, float | None]:
    """Return (diff_manwon, pct) comparing auction price vs comparable asking price."""
    if price is None or comp_price is None or comp_price <= 0:
        return None, None
    diff = price - comp_price
    pct = round((price / comp_price - 1.0) * 100.0, 1)
    return diff, pct


def discount_badge(
    price: int | None,
    comp_price: int | None,
    compact: bool = False,
) -> str:
    diff, pct = calc_discount(price, comp_price)
    if diff is None or pct is None:
        return '<span class="delta-flat">-</span>'
    if pct <= -10.0:
        cls = "discount-strong"
    elif pct < 0.0:
        cls = "discount-mild"
    elif pct > 0.0:
        cls = "discount-premium"
    else:
        return '<span class="delta-flat">동일 (0.0%)</span>'

    if diff < 0:
        text = f"▼ {pct:.1f}%" if compact else f"▼ {fmt_delta_amount(diff)} ({pct:.1f}%)"
    else:
        text = f"▲ +{pct:.1f}%" if compact else f"▲ {fmt_delta_amount(diff)} (+{pct:.1f}%)"
    return f'<span class="{cls}">{text}</span>'


def auction_status_badge(status: str | None, fail_count: int | None = None) -> str:
    st = (status or "").strip()
    fc = 0 if fail_count is None else fail_count
    if st in AUCTION_PENDING_STATUSES:
        return '<span class="auction-status auction-status--pending">진행대기 (감정중)</span>'
    if st in AUCTION_SOLD_STATUSES:
        label = f"매각 (유찰 {fc}회)" if fail_count is not None else "매각"
        return f'<span class="auction-status auction-status--sold">{label}</span>'
    if fc > 0 or st == "유찰":
        label = f"유찰 {fc}회" if fc > 0 else "유찰"
        return f'<span class="auction-status auction-status--failed">{label}</span>'
    if st in ("신건", ""):
        return '<span class="auction-status auction-status--new">신건 (유찰 0회)</span>'
    return f'<span class="auction-status auction-status--new">{st} (유찰 {fc}회)</span>'


def is_active_case(case: dict[str, Any]) -> bool:
    return (case.get("status") or "").strip() in AUCTION_ACTIVE_STATUSES


def is_pending_case(case: dict[str, Any]) -> bool:
    return (case.get("status") or "").strip() in AUCTION_PENDING_STATUSES


def is_sold_case(case: dict[str, Any]) -> bool:
    return (case.get("status") or "").strip() in AUCTION_SOLD_STATUSES


def render_case_detail_card(
    case: dict[str, Any],
    complex_name: str,
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
) -> str:
    """Render a collapsible HTML <details> card with pure HTML content (no md_in_html dependency)."""
    comp_p, comp_src = resolve_comp_price(case, latest_weekly_map)
    fc = case.get("fail_count")
    fc_txt = f"유찰 {fc}회" if fc is not None else "-"
    stage_txt = case.get("stage") or case.get("status") or "-"
    case_type = case.get("case_type") or "-"
    dept = case.get("dept") or "-"
    excl_txt = f"전용 {case['exclusive_m2']:.2f}㎡" if case.get("exclusive_m2") is not None else "전용면적 미공개(감정중)"
    land_txt = f" · 대지권 {case['land_right_m2']:.2f}㎡" if case.get("land_right_m2") is not None else ""
    claim_txt = fmt_eok_korean(case.get("claim_amount")) if case.get("claim_amount") is not None else "-"
    comp_date = case.get("comp_date") or case.get("last_updated_date") or "-"
    match_type = case.get("comp_match_type") or "동일조건"

    next_bid = case.get("next_min_bid_price")
    if next_bid is not None:
        next_disc = discount_badge(next_bid, comp_p) if comp_p is not None else ""
        next_bid_html = f"<code>{fmt_eok_korean(next_bid)}</code> ({fmt_eok_compact(next_bid)}) {next_disc}".strip()
    else:
        next_bid_html = "-"

    summary_title = (
        f"사건 상세 · <code>{case['case_no']}</code> ({complex_name} {case.get('dong_ho') or '-'}) — "
        f"{stage_txt}"
    )

    items: list[str] = [
        f"<li><strong>관할 / 구분 / 진행단계</strong>: {case.get('court') or '-'} {dept} · {case_type} · <strong>{stage_txt}</strong> (<code>{fc_txt}</code>)</li>",
        f"<li><strong>접수일 / 배당요구종기 / 매각기일</strong>: 접수 <code>{case.get('receipt_date') or '-'}</code> · 배당요구종기 <code>{case.get('dividend_deadline') or '-'}</code> · 매각기일 <code>{case.get('auction_date') or '미지정'}</code></li>",
        f"<li><strong>물건 정보 / 청구금액</strong>: {case.get('dong_ho') or '-'} ({excl_txt}{land_txt} · {case.get('floor_band') or '-'}) · 청구금액 <code>{claim_txt}</code></li>",
    ]
    if case.get("appraisal_price") is not None or case.get("min_bid_price") is not None:
        rate_s = f" ({case['min_bid_rate']}%)" if case.get("min_bid_rate") is not None else ""
        items.append(
            f"<li><strong>경매가 / 다음 유찰 예상가(80%)</strong>: 감정가 <code>{fmt_eok_korean(case.get('appraisal_price'))}</code> · "
            f"최저매각가 <strong><code>{fmt_eok_korean(case.get('min_bid_price'))}</code></strong>{rate_s} · "
            f"다음 유찰 시 {next_bid_html}</li>"
        )
    if comp_p is not None:
        note_suffix = f" — {case['comp_asking_note']}" if case.get("comp_asking_note") else ""
        items.append(
            f"<li><strong>동기간 {match_type} 호가 비교 ({comp_date})</strong>: <code>{fmt_eok_korean(comp_p)}</code> [{comp_src}] 대비 "
            f"{discount_badge(case.get('min_bid_price'), comp_p)}{note_suffix}</li>"
        )
    if case.get("occupancy_status"):
        items.append(f"<li><strong>점유·임차 / 당사자 현황</strong>: {case['occupancy_status']}</li>")
    if case.get("special_rights"):
        items.append(f"<li><strong>특이권리·매각조건</strong>: {case['special_rights']}</li>")
    if case.get("case_detail_summary"):
        items.append(f"<li><strong>사건 상세 메모</strong>: {case['case_detail_summary']}</li>")

    items_html = "\n".join(f"    {li}" for li in items)
    return (
        f'<details class="auction-detail">\n'
        f"<summary>{summary_title}</summary>\n"
        f'<div class="auction-detail-body">\n'
        f'  <ul class="auction-detail-list">\n'
        f"{items_html}\n"
        f"  </ul>\n"
        f'  <p class="auction-detail-hint">※ 매각물건명세서·현황조사서·감정평가서 세부 내역 등 추가 확인이 필요하면 사건번호로 질의 시 법원 경매정보(courtauction.go.kr)에서 실시간 조회할 수 있습니다.</p>\n'
        f"</div>\n"
        f"</details>\n"
    )


def resolve_comp_price(
    case: dict[str, Any],
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
) -> tuple[int | None, str]:
    """Resolve comparable lowest asking price for an auction case."""
    if case.get("comp_asking_price") is not None:
        return case["comp_asking_price"], (case.get("comp_source") or "직접조회")

    area_type = (case.get("matched_area_type") or "").strip()
    if area_type:
        wrow = latest_weekly_map.get((case["complex_id"], area_type))
        if wrow:
            if (case.get("floor_band") or "").startswith("저층") and wrow.get("sale_min_special") is not None:
                return wrow["sale_min_special"], "주간CSV(저층·특수)"
            if wrow.get("sale_min_normal") is not None:
                return wrow["sale_min_normal"], "주간CSV(일반)"
            if wrow.get("sale_min_special") is not None:
                return wrow["sale_min_special"], "주간CSV(보조)"
    return None, "-"


def load_auction_cases() -> list[dict[str, Any]]:
    if not AUCTION_CASES_PATH.exists():
        return []
    int_cols = [
        "claim_amount",
        "appraisal_price",
        "min_bid_price",
        "min_bid_rate",
        "next_min_bid_price",
        "fail_count",
        "comp_asking_price",
        "winning_price",
        "winning_rate",
    ]
    rows: list[dict[str, Any]] = []
    with AUCTION_CASES_PATH.open("r", encoding="utf-8", newline="") as f:
        for raw in csv.DictReader(f):
            row: dict[str, Any] = {k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
            for col in int_cols:
                row[col] = parse_opt_int(row.get(col))
            row["exclusive_m2"] = parse_opt_float(row.get("exclusive_m2"))
            row["land_right_m2"] = parse_opt_float(row.get("land_right_m2"))
            rows.append(row)
    return rows


def load_auction_events() -> list[dict[str, Any]]:
    if not AUCTION_EVENTS_PATH.exists():
        return []
    int_cols = [
        "fail_count",
        "min_bid_price",
        "min_bid_rate",
        "comp_asking_price",
        "winning_price",
    ]
    rows: list[dict[str, Any]] = []
    with AUCTION_EVENTS_PATH.open("r", encoding="utf-8", newline="") as f:
        for raw in csv.DictReader(f):
            row: dict[str, Any] = {k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
            for col in int_cols:
                row[col] = parse_opt_int(row.get(col))
            rows.append(row)
    return rows


def load_auction_snapshots() -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    if not AUCTION_SNAPSHOTS_DIR.exists():
        return [], {}
    int_cols = [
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
        "best_discount_amount",
        "sold_count",
    ]
    float_cols = [
        "avg_min_bid_rate",
        "best_discount_pct",
        "avg_discount_pct",
        "avg_winning_rate",
    ]
    weeks: list[str] = []
    by_week: dict[str, list[dict[str, Any]]] = {}
    for csv_path in sorted(AUCTION_SNAPSHOTS_DIR.glob("*.csv")):
        week = csv_path.stem
        rows: list[dict[str, Any]] = []
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            for raw in csv.DictReader(f):
                row: dict[str, Any] = {k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
                for col in int_cols:
                    row[col] = parse_opt_int(row.get(col))
                for col in float_cols:
                    row[col] = parse_opt_float(row.get(col))
                rows.append(row)
        weeks.append(week)
        by_week[week] = rows
    return weeks, by_week


def maybe_highlight(text: str, curr: int | None, prev: int | None) -> str:
    if curr is not None and prev is not None and curr != prev:
        return f'<span class="changed-cell">{text}</span>'
    return text


def to_eok_float(manwon: int | None) -> float | None:
    if manwon is None:
        return None
    return round(manwon / 10000, 4)


def chart_block(chart_id: str, config: dict[str, Any]) -> str:
    json_str = json.dumps(config, ensure_ascii=False)
    return (
        f'<div class="chart-box"><canvas id="{chart_id}"></canvas></div>\n'
        f'<script type="application/json" class="bundang-chart-config" data-target="{chart_id}">\n'
        f"{json_str}\n"
        f"</script>\n"
    )


def load_complexes() -> list[dict[str, Any]]:
    data = yaml.safe_load(COMPLEXES_PATH.read_text(encoding="utf-8")) or {}
    return data.get("complexes", [])


def load_weekly_data() -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    weeks: list[str] = []
    by_week: dict[str, list[dict[str, Any]]] = {}

    for csv_path in sorted(WEEKLY_DIR.glob("*.csv")):
        week = csv_path.stem
        rows: list[dict[str, Any]] = []
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for raw in reader:
                row: dict[str, Any] = {k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
                for field in INT_FIELDS:
                    row[field] = parse_opt_int(row.get(field))
                rows.append(row)
        weeks.append(week)
        by_week[week] = rows
    return weeks, by_week


def effective_sale_min(row: dict[str, Any]) -> int | None:
    """Primary chart/comparison baseline: normal minimum asking price, fallback to special if normal absent."""
    if row.get("sale_min_normal") is not None:
        return row["sale_min_normal"]
    return row.get("sale_min_special")


def row_has_price_change(curr: dict[str, Any], prev: dict[str, Any] | None) -> list[tuple[str, int, int]]:
    """Return list of (label, prev_val, curr_val) for changed price metrics."""
    if not prev:
        return []
    checks = [
        ("매매 일반 최저", "sale_min_normal"),
        ("저층·특수 최저", "sale_min_special"),
        ("전세 일반 최저", "jeonse_min_normal"),
        ("KB시세", "kb_price"),
        ("최근 실거래", "last_trade_price"),
    ]
    changes: list[tuple[str, int, int]] = []
    for label, field in checks:
        c_val = curr.get(field)
        p_val = prev.get(field)
        if c_val is not None and p_val is not None and c_val != p_val:
            changes.append((label, p_val, c_val))
    return changes


def primary_area_map(complexes: list[dict[str, Any]]) -> dict[str, str]:
    """Return {complex_id: primary_area_type} for overview/weekly summaries."""
    result: dict[str, str] = {}
    for c in complexes:
        tracked = c.get("tracked_areas", [])
        primaries = [str(a["area_type"]) for a in tracked if a.get("is_primary") is True]
        if primaries:
            result[c["id"]] = primaries[0]
        elif tracked:
            result[c["id"]] = str(tracked[0]["area_type"])
    return result


def filter_primary_rows(
    rows: list[dict[str, Any]],
    primaries: dict[str, str],
) -> list[dict[str, Any]]:
    return [r for r in rows if primaries.get(r["complex_id"]) == r["area_type"]]


def build_overview(
    complexes: list[dict[str, Any]],
    weeks: list[str],
    by_week: dict[str, list[dict[str, Any]]],
    history_by_key: dict[tuple[str, str], list[dict[str, Any]]],
    auction_cases: list[dict[str, Any]],
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    primaries = primary_area_map(complexes)
    latest_week = weeks[-1]
    prev_week = weeks[-2] if len(weeks) >= 2 else None
    all_latest_rows = by_week[latest_week]
    latest_weekly_map = {(r["complex_id"], r["area_type"]): r for r in all_latest_rows}
    complex_order = {c["id"]: i for i, c in enumerate(complexes)}
    latest_rows = sorted(
        filter_primary_rows(all_latest_rows, primaries),
        key=lambda r: complex_order.get(r["complex_id"], 999),
    )
    prev_rows = filter_primary_rows(by_week[prev_week], primaries) if prev_week else []
    prev_map = {(r["complex_id"], r["area_type"]): r for r in prev_rows}
    latest_date = latest_rows[0]["date"] if latest_rows else "-"
    prev_date = prev_rows[0]["date"] if prev_rows else None
    latest_date_ko = fmt_date_ko(latest_date)
    prev_date_ko = fmt_date_ko(prev_date) if prev_date else None
    week_date_map = {w: (by_week[w][0]["date"] if by_week[w] else w) for w in weeks}

    active_auctions_by_complex: dict[str, list[dict[str, Any]]] = defaultdict(list)
    pending_auctions_by_complex: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ac in auction_cases:
        if is_active_case(ac):
            active_auctions_by_complex[ac["complex_id"]].append(ac)
        elif is_pending_case(ac):
            pending_auctions_by_complex[ac["complex_id"]].append(ac)
    total_active_auctions = sum(len(v) for v in active_auctions_by_complex.values())
    total_pending_auctions = sum(len(v) for v in pending_auctions_by_complex.values())

    changed_items: list[tuple[dict[str, Any], dict[str, Any], list[tuple[str, int, int]]]] = []
    normal_prices = [v for r in latest_rows if (v := effective_sale_min(r)) is not None]
    avg_sale = round(sum(normal_prices) / len(normal_prices)) if normal_prices else None

    for r in latest_rows:
        prev_r = prev_map.get((r["complex_id"], r["area_type"]))
        changes = row_has_price_change(r, prev_r)
        if changes:
            changed_items.append((complex_map[r["complex_id"]], r, changes))

    auction_link_label = (
        f"진행 {total_active_auctions} · 대기 {total_pending_auctions}"
        if total_pending_auctions > 0
        else f"{total_active_auctions}건"
    )
    lines: list[str] = [
        "# 전체 시세 요약",
        "",
        f"최신 조사일: **{latest_date_ko}** · [이번 주 주간 시세 보기](weekly/{latest_week}.md) · [주간 경매 보기 ({auction_link_label})](auctions/index.md)",
        "",
        "> 전체 요약 및 주간 요약에는 **각 단지의 대표 평형 1개**만 표시됩니다. 단지명을 클릭하면 추적 중인 모든 평형의 상세 추이를 확인할 수 있습니다.",
        "",
        '<div class="kpi-grid kpi-grid-4">',
        f'  <div class="kpi-card"><div class="kpi-label">최신 조사일</div><div class="kpi-value">{fmt_date_short(latest_date)}</div><div class="kpi-sub">{latest_date_ko}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">추적 단지 / 총 평형</div><div class="kpi-value">{len(complexes)}개 / {len(all_latest_rows)}개</div><div class="kpi-sub">요약표는 대표 평형 기준</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">직전 조사 대비 가격 변동</div><div class="kpi-value">{len(changed_items)}건</div><div class="kpi-sub">{"대표 평형 · " + fmt_date_short(prev_date) + " 대비" if prev_date else "초기 기준 조사"}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">대표 평형 평균 최저 호가</div><div class="kpi-value">{fmt_eok_compact(avg_sale)}</div><div class="kpi-sub">일반 매물 기준</div></div>',
        "</div>",
        "",
        "## 이번 주 가격 변동 하이라이트 (대표 평형)",
        "",
    ]

    if not prev_week:
        lines.extend([
            "!!! info \"초기 기준 조사 안내\"",
            f"    현재 **{latest_date_ko}**은 첫 번째 기록입니다. 다음 조사 데이터가 추가되면 직전 조사 대비 호가·KB시세·실거래가 변동 항목이 자동으로 하이라이트되고 여기에 정리됩니다.",
            "",
        ])
    elif not changed_items:
        lines.extend([
            f"**{prev_date_ko or prev_week}** 대비 주요 가격 지표(호가·KB시세·실거래가)에 변동이 발생한 단지가 없습니다.",
            "",
        ])
    else:
        lines.extend([
            "| 권역 | 단지명 | 평형 | 변동 항목 | 전주 → 금주 | 변동폭 |",
            "| :--- | :--- | :---: | :--- | :---: | :---: |",
        ])
        for c, r, changes in changed_items:
            for label, p_val, c_val in changes:
                lines.append(
                    f"| {region_badge(c['region'])} "
                    f"| [{c['name']}](complexes/{c['id']}.md) "
                    f"| {r['area_type']} "
                    f"| {label} "
                    f"| {fmt_eok_compact(p_val)} → **{fmt_eok_compact(c_val)}** "
                    f"| {delta_badge(c_val, p_val)} |"
                )
        lines.append("")

    # Full sortable summary table
    lines.extend([
        "## 전체 단지 최신 현황 — 대표 평형 (컬럼 클릭 시 정렬)",
        "",
        "| 권역 | 단지명 | 대표 평형 | 매매 일반 최저 | 전주 대비 | 저층·특수 최저 | 전세 일반 최저 | KB시세 | 최근 실거래 | 매물(매/전) | 경매 (동기간 호가 대비) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    for r in latest_rows:
        c = complex_map[r["complex_id"]]
        prev_r = prev_map.get((r["complex_id"], r["area_type"]))
        extra_cnt = len(c.get("tracked_areas", [])) - 1
        area_label = f"**{r['area_type']}**" + (f" (+{extra_cnt})" if extra_cnt > 0 else "")

        s_norm = r["sale_min_normal"]
        p_norm = prev_r["sale_min_normal"] if prev_r else None
        s_spec = r["sale_min_special"]
        p_spec = prev_r["sale_min_special"] if prev_r else None
        j_norm = r["jeonse_min_normal"]
        p_jnorm = prev_r["jeonse_min_normal"] if prev_r else None
        kb = r["kb_price"]
        p_kb = prev_r["kb_price"] if prev_r else None
        lt = r["last_trade_price"]
        p_lt = prev_r["last_trade_price"] if prev_r else None

        s_cnt = "-" if r["sale_count"] is None else str(r["sale_count"])
        j_cnt = "-" if r["jeonse_count"] is None else str(r["jeonse_count"])
        lt_txt = fmt_eok_compact(lt)
        if lt is not None and r.get("last_trade_date"):
            lt_txt = f"{lt_txt} ({r['last_trade_date'][2:7]})"

        c_auctions = active_auctions_by_complex.get(c["id"], [])
        c_pending = pending_auctions_by_complex.get(c["id"], [])
        if c_auctions:
            best_pair: tuple[float, int | None, int | None, int] | None = None
            for ac in c_auctions:
                comp_p, _ = resolve_comp_price(ac, latest_weekly_map)
                _, pct = calc_discount(ac.get("min_bid_price"), comp_p)
                if pct is not None and (best_pair is None or pct < best_pair[0]):
                    best_pair = (pct, ac.get("min_bid_price"), comp_p, ac.get("fail_count") or 0)
            count_lbl = (
                f"진행 {len(c_auctions)} · 대기 {len(c_pending)}"
                if c_pending
                else f"진행 {len(c_auctions)}건"
            )
            badge = (
                f" {discount_badge(best_pair[1], best_pair[2], compact=True)} (유찰{best_pair[3]})"
                if best_pair is not None
                else ""
            )
            auction_cell = f"[{count_lbl}](complexes/{c['id']}.md#auctions){badge}"
        elif c_pending:
            auction_cell = f"[대기 {len(c_pending)}건](complexes/{c['id']}.md#auctions) <span class=\"auction-status auction-status--pending\">감정중</span>"
        else:
            auction_cell = "-"

        lines.append(
            f"| {region_badge(c['region'])} "
            f"| [{c['name']}](complexes/{c['id']}.md) "
            f"| {area_label} "
            f"| {maybe_highlight(fmt_eok_compact(s_norm), s_norm, p_norm)} "
            f"| {delta_badge(s_norm, p_norm)} "
            f"| {maybe_highlight(fmt_eok_compact(s_spec), s_spec, p_spec)} "
            f"| {maybe_highlight(fmt_eok_compact(j_norm), j_norm, p_jnorm)} "
            f"| {maybe_highlight(fmt_eok_compact(kb), kb, p_kb)} "
            f"| {maybe_highlight(lt_txt, lt, p_lt)} "
            f"| {s_cnt} / {j_cnt} "
            f"| {auction_cell} |"
        )

    lines.append("")

    # Chart 1: Current price comparison bar chart
    labels = [f"{complex_map[r['complex_id']]['name']} ({r['area_type']})" for r in latest_rows]
    bar_cfg = {
        "type": "bar",
        "data": {
            "labels": labels,
            "datasets": [
                {
                    "label": "매매 일반 최저가 (억원)",
                    "data": [to_eok_float(r["sale_min_normal"]) for r in latest_rows],
                    "backgroundColor": "rgba(15, 118, 110, 0.82)",
                },
                {
                    "label": "저층·특수 최저가 (억원)",
                    "data": [to_eok_float(r["sale_min_special"]) for r in latest_rows],
                    "backgroundColor": "rgba(217, 119, 6, 0.78)",
                },
                {
                    "label": "KB시세 (억원)",
                    "data": [to_eok_float(r["kb_price"]) for r in latest_rows],
                    "backgroundColor": "rgba(37, 99, 235, 0.75)",
                },
                {
                    "label": "최근 실거래가 (억원)",
                    "data": [to_eok_float(r["last_trade_price"]) for r in latest_rows],
                    "backgroundColor": "rgba(100, 116, 139, 0.65)",
                },
            ],
        },
        "options": {
            "plugins": {
                "title": {
                    "display": True,
                    "text": f"단지별 현재 가격 비교 ({latest_date_ko}, 단위: 억원)",
                }
            },
            "scales": {
                "y": {
                    "beginAtZero": False,
                    "title": {"display": True, "text": "억원"},
                }
            },
        },
    }

    lines.extend([
        "## 단지별 현재 가격 비교",
        "",
        chart_block("overview-price-compare", bar_cfg),
    ])

    # Chart 2: Region average trend over weeks
    regions: list[str] = []
    for c in complexes:
        if c["region"] not in regions:
            regions.append(c["region"])

    region_datasets = []
    for idx, region in enumerate(regions):
        series: list[float | None] = []
        for w in weeks:
            vals = [
                v
                for r in filter_primary_rows(by_week[w], primaries)
                if complex_map[r["complex_id"]]["region"] == region
                and (v := effective_sale_min(r)) is not None
            ]
            series.append(round(sum(vals) / len(vals) / 10000, 2) if vals else None)
        color = region_color(region, idx)
        region_datasets.append(
            {
                "label": f"{region} 평균 매매 최저가",
                "data": series,
                "borderColor": color,
                "backgroundColor": color,
                "tension": 0.2,
                "pointRadius": 5,
                "spanGaps": True,
            }
        )

    region_line_cfg = {
        "type": "line",
        "data": {"labels": [fmt_date_short(week_date_map[w]) for w in weeks], "datasets": region_datasets},
        "options": {
            "plugins": {
                "title": {
                    "display": True,
                    "text": "권역별 평균 매매 최저 호가 추이 (단위: 억원)",
                }
            },
            "scales": {
                "y": {
                    "beginAtZero": False,
                    "title": {"display": True, "text": "억원"},
                }
            },
        },
    }

    lines.extend([
        "## 권역별 추이 비교",
        "",
        chart_block("overview-region-trend", region_line_cfg),
    ])

    return "\n".join(lines)


def synthesize_weekly_summary(
    week: str,
    prev_week: str | None,
    complex_map: dict[str, dict[str, Any]],
    rows: list[dict[str, Any]],
    prev_rows: list[dict[str, Any]] | None,
) -> list[str]:
    """Return curated notes/weekly/<week>.md lines if present, else auto-synthesize pure price/supply bullets."""
    note_path = WEEKLY_NOTES_DIR / f"{week}.md"
    if note_path.exists():
        raw_lines = [ln.strip() for ln in note_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if raw_lines:
            return raw_lines

    sentences: list[str] = []
    prev_all_map = {(r["complex_id"], r["area_type"]): r for r in (prev_rows or [])}

    if not prev_week:
        prices = [v for r in rows if (v := effective_sale_min(r)) is not None]
        if prices:
            sentences.append(
                f"- **호가 현황**: 추적 단지 매매 일반 최저 호가는 **{fmt_eok_compact(min(prices))} ~ {fmt_eok_compact(max(prices))}** 구간에 형성돼 있습니다."
            )
    else:
        up_list: list[str] = []
        down_list: list[str] = []
        supply_up_flat: list[str] = []
        trade_changes: list[str] = []
        kb_changes: list[str] = []
        for r in rows:
            pr = prev_all_map.get((r["complex_id"], r["area_type"]))
            if not pr:
                continue
            cname = complex_map[r["complex_id"]]["name"]
            label = f"{cname} {r['area_type']}"
            c_sale, p_sale = r.get("sale_min_normal"), pr.get("sale_min_normal")
            c_cnt, p_cnt = r.get("sale_count"), pr.get("sale_count")
            if c_sale is not None and p_sale is not None:
                if c_sale > p_sale:
                    up_list.append(f"{label}({fmt_delta_amount(c_sale - p_sale)})")
                elif c_sale < p_sale:
                    down_list.append(f"{label}({fmt_delta_amount(c_sale - p_sale)})")
                elif c_cnt is not None and p_cnt is not None and c_cnt > p_cnt:
                    supply_up_flat.append(f"{label}({p_cnt}→{c_cnt}건)")
            c_lt, p_lt = r.get("last_trade_price"), pr.get("last_trade_price")
            if c_lt is not None and p_lt is not None and c_lt != p_lt:
                trade_changes.append(f"{label}({fmt_delta_amount(c_lt - p_lt)})")
            c_kb, p_kb = r.get("kb_price"), pr.get("kb_price")
            if c_kb is not None and p_kb is not None and c_kb != p_kb:
                kb_changes.append(f"{label}({fmt_delta_amount(c_kb - p_kb)})")

        # Bullet 1: Asking price & listing supply divergence
        s1_clauses: list[str] = []
        if down_list:
            s1_clauses.append(f"{', '.join(down_list[:3])} 호가가 하향 조정됐습니다.")
        if up_list:
            s1_clauses.append(f"{', '.join(up_list[:3])} 호가가 상향됐습니다.")
        if supply_up_flat:
            s1_clauses.append(f"{', '.join(supply_up_flat[:3])}은 매물이 늘었으나 호가는 보합을 유지했습니다.")
        if not s1_clauses:
            prev_lbl = fmt_date_ko(prev_rows[0]["date"]) if prev_rows and prev_rows[0].get("date") else (prev_week or "")
            s1_clauses.append(f"직전 조사({prev_lbl}) 대비 추적 평형의 매매 일반 최저 호가는 전반적으로 보합세입니다.")
        sentences.append(f"- **호가·매물**: {' '.join(s1_clauses)}")

        # Bullet 2: Actual trade (매매가) & KB index
        s2_parts: list[str] = []
        if trade_changes:
            s2_parts.append(f"실거래가 {', '.join(trade_changes[:3])} 갱신")
        if kb_changes:
            s2_parts.append(f"KB시세 {', '.join(kb_changes[:3])} 변동")
        if s2_parts:
            sentences.append(f"- **실거래·KB**: {' · '.join(s2_parts)}.")

    return sentences


def synthesize_auction_summary(
    week: str,
    complex_map: dict[str, dict[str, Any]],
    week_cases: list[dict[str, Any]],
    week_weekly_map: dict[tuple[str, str], dict[str, Any]],
) -> list[str]:
    """Return curated notes/auctions/<week>.md lines if present, else auto-synthesize 1-2 auction bullets."""
    note_path = AUCTION_NOTES_DIR / f"{week}.md"
    if note_path.exists():
        raw_lines = [ln.strip() for ln in note_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if raw_lines:
            return raw_lines

    bullets: list[str] = []
    act = [a for a in week_cases if is_active_case(a)]
    pend = [a for a in week_cases if is_pending_case(a)]
    bargains: list[str] = []
    for a in act:
        cp, _ = resolve_comp_price(a, week_weekly_map)
        _, pct = calc_discount(a.get("min_bid_price"), cp)
        if pct is not None and pct <= -10.0:
            cname = complex_map.get(a["complex_id"], {}).get("name", a["complex_id"])
            bargains.append(f"{cname} `{a['case_no']}`(유찰 {a.get('fail_count') or 0}회, **{pct:.1f}%**)")

    if bargains:
        bullets.append(
            f"- **접근 검토 구간**: 진행 **{len(act)}건** 중 {', '.join(bargains[:3])}이 동기간 호가 대비 -10% 이상 할인 구간에 도달했습니다."
        )
    elif act:
        bullets.append(
            f"- **진행 물건**: 매각기일 확정 물건 **{len(act)}건**(신건 중심)으로, 아직 동기간 호가 대비 -10% 이상 할인 구간에 진입한 물건은 없습니다."
        )
    else:
        bullets.append("- **진행 물건**: 현재 추적 단지 중 매각기일이 확정된 진행 경매 물건은 없습니다.")

    if pend:
        bullets.append(
            f"- **감정평가 진행대기**: 총 **{len(pend)}건**이 감정평가·배당요구 단계에서 대기 중입니다."
        )
    return bullets


def build_weekly_report(
    week: str,
    prev_week: str | None,
    complexes: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    prev_rows: list[dict[str, Any]] | None,
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    primaries = primary_area_map(complexes)
    primary_rows = filter_primary_rows(rows, primaries)
    prev_primary_rows = filter_primary_rows(prev_rows, primaries) if prev_rows else []
    prev_map = {(r["complex_id"], r["area_type"]): r for r in prev_primary_rows}
    week_date = primary_rows[0]["date"] if primary_rows else "-"
    prev_date = prev_primary_rows[0]["date"] if prev_primary_rows else None
    week_date_ko = fmt_date_ko(week_date)
    prev_date_ko = fmt_date_ko(prev_date) if prev_date else None

    summary_lines = synthesize_weekly_summary(
        week, prev_week, complex_map, rows, prev_rows
    )

    changed_by_region: dict[str, list[tuple[dict[str, Any], dict[str, Any], list[tuple[str, int, int]]]]] = defaultdict(list)
    for r in primary_rows:
        c = complex_map[r["complex_id"]]
        prev_r = prev_map.get((r["complex_id"], r["area_type"]))
        changes = row_has_price_change(r, prev_r)
        if changes:
            changed_by_region[c["region"]].append((c, r, changes))

    lines = [
        f"# 주간 시세 — {week_date_ko}",
        "",
        f"- **조사일**: {week_date_ko}",
        f"- **비교 기준 조사일**: {prev_date_ko}" if prev_date_ko else "- **비교 기준 조사일**: 없음 (초기 기준 조사)",
        f"- **표시 기준**: 단지별 대표 평형 ({len(primary_rows)}개 단지 · 전체 추적 평형 {len(rows)}개)",
        "",
        '!!! abstract "이번 주 시세 추이 요약 (매매 · 전세 · 호가)"',
    ]
    for sl in summary_lines:
        lines.append(f"    {sl}")
    lines.extend([
        "",
        "## 1. 가격 변동 하이라이트 (대표 평형)",
        "",
    ])

    if not prev_week:
        lines.extend([
            "!!! info \"초기 기준 조사\"",
            "    이 날짜는 최초 기준 스냅샷입니다. 다음 조사부터 변동 단지가 권역별로 자동 집계됩니다.",
            "",
        ])
    elif not changed_by_region:
        lines.extend([
            f"직전 조사({prev_date_ko or prev_week}) 대비 주요 가격 지표 변동 단지가 없습니다.",
            "",
        ])
    else:
        for region, items in changed_by_region.items():
            lines.extend([
                f"### {region_badge(region)}",
                "",
                "| 단지명 | 평형 | 변동 항목 | 전주 | 금주 | 변동폭 | 메모 |",
                "| :--- | :---: | :--- | :---: | :---: | :---: | :--- |",
            ])
            for c, r, changes in items:
                for label, p_val, c_val in changes:
                    lines.append(
                        f"| [{c['name']}](../complexes/{c['id']}.md) "
                        f"| {r['area_type']} "
                        f"| {label} "
                        f"| {fmt_eok_compact(p_val)} "
                        f"| **{fmt_eok_compact(c_val)}** "
                        f"| {delta_badge(c_val, p_val)} "
                        f"| {r.get('note') or '-'} |"
                    )
            lines.append("")

    # Grouped snapshot by region
    lines.extend([
        "## 2. 권역별 전체 스냅샷",
        "",
    ])

    rows_by_region: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in primary_rows:
        rows_by_region[complex_map[r["complex_id"]]["region"]].append(r)

    for region, region_rows in rows_by_region.items():
        lines.extend([
            f"### {region_badge(region)}",
            "",
            "| 단지명 | 대표 평형 | 매매 일반 최저 | 전주 대비 | 저층·특수 최저 | 전세 일반 최저 | KB시세 | 최근 실거래 | 매물(매/전) | 비고 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for r in region_rows:
            c = complex_map[r["complex_id"]]
            prev_r = prev_map.get((r["complex_id"], r["area_type"]))
            s_norm = r["sale_min_normal"]
            p_norm = prev_r["sale_min_normal"] if prev_r else None
            s_spec = r["sale_min_special"]
            p_spec = prev_r["sale_min_special"] if prev_r else None
            j_norm = r["jeonse_min_normal"]
            p_jnorm = prev_r["jeonse_min_normal"] if prev_r else None
            kb = r["kb_price"]
            p_kb = prev_r["kb_price"] if prev_r else None
            lt = r["last_trade_price"]
            p_lt = prev_r["last_trade_price"] if prev_r else None

            s_cnt = "-" if r["sale_count"] is None else str(r["sale_count"])
            j_cnt = "-" if r["jeonse_count"] is None else str(r["jeonse_count"])

            lines.append(
                f"| [{c['name']}](../complexes/{c['id']}.md) "
                f"| {r['area_type']} "
                f"| {maybe_highlight(fmt_eok_compact(s_norm), s_norm, p_norm)} "
                f"| {delta_badge(s_norm, p_norm)} "
                f"| {maybe_highlight(fmt_eok_compact(s_spec), s_spec, p_spec)} "
                f"| {maybe_highlight(fmt_eok_compact(j_norm), j_norm, p_jnorm)} "
                f"| {maybe_highlight(fmt_eok_compact(kb), kb, p_kb)} "
                f"| {maybe_highlight(fmt_eok_compact(lt), lt, p_lt)} "
                f"| {s_cnt} / {j_cnt} "
                f"| {r.get('note') or '-'} |"
            )
        lines.append("")

    return "\n".join(lines)


def build_auctions_page(
    complexes: list[dict[str, Any]],
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
    auction_cases: list[dict[str, Any]],
    auction_events: list[dict[str, Any]],
    snap_weeks: list[str],
    snaps_by_week: dict[str, list[dict[str, Any]]],
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    active_cases = [ac for ac in auction_cases if is_active_case(ac)]
    pending_cases = [ac for ac in auction_cases if is_pending_case(ac)]
    sold_cases = [ac for ac in auction_cases if is_sold_case(ac)]

    # Sort active cases by soonest auction_date, then largest discount
    def _active_sort_key(ac: dict[str, Any]) -> tuple[str, float]:
        comp_p, _ = resolve_comp_price(ac, latest_weekly_map)
        _, pct = calc_discount(ac.get("min_bid_price"), comp_p)
        return (ac.get("auction_date") or "9999-99-99", pct if pct is not None else 999.0)

    active_cases.sort(key=_active_sort_key)
    pending_cases.sort(key=lambda ac: (ac.get("dividend_deadline") or "9999-99-99", ac.get("receipt_date") or ""))
    sold_cases.sort(key=lambda ac: ac.get("auction_date") or "", reverse=True)

    # Latest inspection date
    latest_date = "-"
    if snap_weeks:
        last_snaps = snaps_by_week[snap_weeks[-1]]
        if last_snaps and last_snaps[0].get("date"):
            latest_date = last_snaps[0]["date"]
    elif auction_cases:
        dates = [ac.get("last_updated_date") for ac in auction_cases if ac.get("last_updated_date")]
        if dates:
            latest_date = max(dates)

    # Aggregate KPIs
    new_cnt = sum(1 for ac in active_cases if (ac.get("fail_count") or 0) == 0)
    failed_cnt = sum(1 for ac in active_cases if (ac.get("fail_count") or 0) > 0)
    active_complex_ids = {ac["complex_id"] for ac in active_cases}
    any_auction_complex_ids = {ac["complex_id"] for ac in (active_cases + pending_cases)}
    courts = sorted({c.get("court") for c in complexes if c.get("court")})

    best_disc_case: dict[str, Any] | None = None
    best_disc_comp: int | None = None
    best_disc_pct: float | None = None
    disc_pcts: list[float] = []
    min_rates: list[int] = []
    for ac in active_cases:
        if ac.get("min_bid_rate") is not None:
            min_rates.append(ac["min_bid_rate"])
        comp_p, _ = resolve_comp_price(ac, latest_weekly_map)
        _, pct = calc_discount(ac.get("min_bid_price"), comp_p)
        if pct is not None:
            disc_pcts.append(pct)
            if best_disc_pct is None or pct < best_disc_pct:
                best_disc_pct = pct
                best_disc_case = ac
                best_disc_comp = comp_p

    avg_rate_txt = f"{sum(min_rates) / len(min_rates):.1f}%" if min_rates else "-"
    avg_disc_sub = (
        f"동기간 호가 대비 평균 {sum(disc_pcts) / len(disc_pcts):+.1f}%"
        if disc_pcts
        else "동기간 호가 비교 대상 없음"
    )
    if best_disc_case is not None and best_disc_comp is not None:
        best_c = complex_map.get(best_disc_case["complex_id"])
        best_c_name = best_c["name"] if best_c else best_disc_case["complex_id"]
        best_excl = f"{best_disc_case['exclusive_m2']:.2f}㎡" if best_disc_case.get("exclusive_m2") else ""
        best_fc = best_disc_case.get("fail_count") or 0
        best_kpi_val = discount_badge(best_disc_case.get("min_bid_price"), best_disc_comp)
        best_kpi_sub = f"{best_c_name} · {best_excl} · 유찰 {best_fc}회"
    else:
        best_kpi_val = "-"
        best_kpi_sub = "진행 물건 없음"

    latest_week_snap = snap_weeks[-1] if snap_weeks else "-"
    latest_snaps = snaps_by_week.get(latest_week_snap, []) if snap_weeks else []
    latest_snap_by_c = {s["complex_id"]: s for s in latest_snaps}
    tot_wk_new = sum((s.get("week_new_cases") or 0) for s in latest_snaps)
    tot_wk_fail = sum((s.get("week_failed_events") or 0) for s in latest_snaps)
    tot_wk_sold = sum((s.get("week_sold_events") or 0) for s in latest_snaps)
    latest_scopes = {s.get("window_scope") for s in latest_snaps if s.get("window_scope")}
    latest_scope_label = " · ".join(sorted(latest_scopes)) if latest_scopes else "주간 1주 변화"

    latest_date_ko = fmt_date_ko(latest_date)
    first_snap_date_ko = (
        fmt_date_ko(snaps_by_week[snap_weeks[0]][0].get("date"))
        if snap_weeks and snaps_by_week.get(snap_weeks[0])
        else latest_date_ko
    )
    snap_date_map = {
        w: (snaps_by_week[w][0].get("date") if snaps_by_week.get(w) else w)
        for w in snap_weeks
    }

    latest_auc_summary = synthesize_auction_summary(
        latest_week_snap, complex_map, active_cases + pending_cases, latest_weekly_map
    )

    lines: list[str] = [
        "# 전체 경매 추이",
        "",
        f"최신 조사일: **{latest_date_ko}** (`{latest_scope_label}`) · 출처: [대한민국 법원 경매정보](https://www.courtauction.go.kr/pgj/index.on) ({' · '.join(courts) if courts else '-'})",
        "",
        '!!! abstract "최근 주간 경매 요약"',
    ]
    for sl in latest_auc_summary:
        lines.append(f"    {sl}")
    lines.extend([
        "",
        f"> **조사 범위 · 주간 변화량 트래킹 기준**: 최초 기준일(**{first_snap_date_ko}**)은 **최근 3개월치** 경매(진행·감정평가 진행대기·매각결과)를 포함하며, **이후 매주 정기 조사는 직전 1주치 변화량(신규·유찰·낙찰·취하)**을 누적 트래킹합니다. **신규 단지가 추가될 때는 직전 1개월치** 경매 이력을 초기 조사해 합류합니다.",
        ">",
        "> **동기간 동일/유사 조건 호가 대비 괴리 & 유찰 횟수**: 경매 최저매각가와 동기간의 같은 단지·동일(또는 유사) 전용면적·동일 층군 Npay 최저 호가를 비교하며, **유찰 횟수(`유찰 0회` 등)**를 함께 표시합니다. 호가 대비 **-10% 이상 할인**은 초록 배지(접근 검토 구간), **0~-10% 할인**은 파란 배지, 호가 이상은 붉은 배지로 강조합니다.",
        "",
        '<div class="kpi-grid kpi-grid-4">',
        f'  <div class="kpi-card"><div class="kpi-label">진행 경매 / 진행대기</div><div class="kpi-value">{len(active_cases)}건 / 대기 {len(pending_cases)}건</div><div class="kpi-sub">신건 {new_cnt} · 유찰 {failed_cnt} · 감정중 {len(pending_cases)}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">당기 변화 ({fmt_date_short(latest_date)})</div><div class="kpi-value">신규 {tot_wk_new} · 유찰 {tot_wk_fail} · 낙찰 {tot_wk_sold}</div><div class="kpi-sub">{latest_scope_label} · 관련 {len(any_auction_complex_ids)}/{len(complexes)}개 단지</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">동기간 호가 대비 최대 할인</div><div class="kpi-value">{best_kpi_val}</div><div class="kpi-sub">{best_kpi_sub}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">평균 최저가율 (감정가 대비)</div><div class="kpi-value">{avg_rate_txt}</div><div class="kpi-sub">{avg_disc_sub}</div></div>',
        "</div>",
        "",
        "## 1. 주차별 경매 추이 (전체 · 권역별)",
        "",
    ])

    if not snap_weeks:
        lines.extend(["아직 누적된 경매 스냅샷이 없습니다.", ""])
    else:
        regions: list[str] = []
        for c in complexes:
            if c["region"] not in regions:
                regions.append(c["region"])

        trend_datasets: list[dict[str, Any]] = []
        max_total_count = 0
        weekly_summary_rows: list[dict[str, Any]] = []

        for idx, region in enumerate(regions):
            color = region_color(region, idx)
            reg_series: list[int] = []
            for w in snap_weeks:
                cnt = sum(
                    (s.get("active_count") or 0) + (s.get("pending_count") or 0)
                    for s in snaps_by_week[w]
                    if complex_map.get(s["complex_id"], {}).get("region") == region
                )
                reg_series.append(cnt)
            trend_datasets.append(
                {
                    "type": "bar",
                    "label": f"{region} 경매(진행+대기)",
                    "data": reg_series,
                    "backgroundColor": color,
                    "stack": "active_counts",
                    "maxBarThickness": 42,
                    "yAxisID": "y",
                    "order": 2,
                }
            )

        avg_min_rate_series: list[float | None] = []
        avg_vs_comp_ratio_series: list[float | None] = []
        prev_tot_active: int | None = None
        prev_tot_pending: int | None = None

        for w in snap_weeks:
            w_snaps = snaps_by_week[w]
            w_date = w_snaps[0].get("date") if w_snaps else "-"
            scopes = sorted({s.get("window_scope") for s in w_snaps if s.get("window_scope")})
            w_scope = " · ".join(scopes) if scopes else "주간 1주 변화"
            tot_active = sum((s.get("active_count") or 0) for s in w_snaps)
            tot_pending = sum((s.get("pending_count") or 0) for s in w_snaps)
            tot_new = sum((s.get("new_count") or 0) for s in w_snaps)
            tot_failed = sum((s.get("failed_count") or 0) for s in w_snaps)
            wk_new = sum((s.get("week_new_cases") or 0) for s in w_snaps)
            wk_fail = sum((s.get("week_failed_events") or 0) for s in w_snaps)
            wk_sold = sum((s.get("week_sold_events") or 0) for s in w_snaps)
            d_act = None if prev_tot_active is None else (tot_active - prev_tot_active)
            d_pend = None if prev_tot_pending is None else (tot_pending - prev_tot_pending)
            prev_tot_active = tot_active
            prev_tot_pending = tot_pending

            max_total_count = max(max_total_count, tot_active + tot_pending)

            rate_w_sum = sum(
                s["avg_min_bid_rate"] * (s.get("active_count") or 0)
                for s in w_snaps
                if s.get("avg_min_bid_rate") is not None and (s.get("active_count") or 0) > 0
            )
            rate_w_den = sum(
                (s.get("active_count") or 0)
                for s in w_snaps
                if s.get("avg_min_bid_rate") is not None and (s.get("active_count") or 0) > 0
            )
            w_avg_rate = round(rate_w_sum / rate_w_den, 1) if rate_w_den > 0 else None

            disc_w_sum = sum(
                s["avg_discount_pct"] * (s.get("active_count") or 0)
                for s in w_snaps
                if s.get("avg_discount_pct") is not None and (s.get("active_count") or 0) > 0
            )
            disc_w_den = sum(
                (s.get("active_count") or 0)
                for s in w_snaps
                if s.get("avg_discount_pct") is not None and (s.get("active_count") or 0) > 0
            )
            w_avg_disc = round(disc_w_sum / disc_w_den, 1) if disc_w_den > 0 else None
            w_vs_comp_ratio = round(100.0 + w_avg_disc, 1) if w_avg_disc is not None else None

            best_disc_rows = [s for s in w_snaps if s.get("best_discount_pct") is not None]
            best_row = min(best_disc_rows, key=lambda s: s["best_discount_pct"]) if best_disc_rows else None

            avg_min_rate_series.append(w_avg_rate)
            avg_vs_comp_ratio_series.append(w_vs_comp_ratio)
            weekly_summary_rows.append(
                {
                    "week": w,
                    "date": w_date,
                    "scope": w_scope,
                    "tot_active": tot_active,
                    "tot_pending": tot_pending,
                    "d_act": d_act,
                    "d_pend": d_pend,
                    "tot_new": tot_new,
                    "tot_failed": tot_failed,
                    "wk_new": wk_new,
                    "wk_fail": wk_fail,
                    "wk_sold": wk_sold,
                    "avg_rate": w_avg_rate,
                    "avg_disc": w_avg_disc,
                    "best_amt": best_row.get("best_discount_amount") if best_row else None,
                    "best_pct": best_row.get("best_discount_pct") if best_row else None,
                }
            )

        trend_datasets.extend(
            [
                {
                    "type": "line",
                    "label": "감정가 대비 평균 최저가율 (%)",
                    "data": avg_min_rate_series,
                    "borderColor": "#d97706",
                    "backgroundColor": "#d97706",
                    "borderWidth": 2,
                    "borderDash": [6, 4],
                    "tension": 0.2,
                    "pointRadius": 5,
                    "spanGaps": True,
                    "yAxisID": "y1",
                    "order": 1,
                },
                {
                    "type": "line",
                    "label": "호가 대비 경매가 비율 (%, 100% 미만=할인)",
                    "data": avg_vs_comp_ratio_series,
                    "borderColor": "#059669",
                    "backgroundColor": "#059669",
                    "borderWidth": 2.5,
                    "tension": 0.2,
                    "pointRadius": 5,
                    "spanGaps": True,
                    "yAxisID": "y1",
                    "order": 1,
                },
            ]
        )

        trend_cfg = {
            "type": "bar",
            "data": {"labels": [fmt_date_short(snap_date_map[w]) for w in snap_weeks], "datasets": trend_datasets},
            "options": {
                "plugins": {
                    "title": {
                        "display": True,
                        "text": "주차별 권역 경매 건수(진행+대기) 및 가격 수준 추이",
                    }
                },
                "scales": {
                    "x": {"stacked": True},
                    "y": {
                        "stacked": True,
                        "beginAtZero": True,
                        "suggestedMax": max(5, max_total_count * 2),
                        "position": "left",
                        "ticks": {"stepSize": 1},
                        "title": {"display": True, "text": "경매 건수 (건)"},
                    },
                    "y1": {
                        "beginAtZero": False,
                        "suggestedMin": 60,
                        "suggestedMax": 110,
                        "position": "right",
                        "grid": {"drawOnChartArea": False},
                        "title": {"display": True, "text": "비율 (%)"},
                    },
                },
            },
        }
        lines.extend([
            chart_block("auctions-weekly-trend", trend_cfg),
            "| 조사일 | 조사 범위 | 진행 (전주 대비) | 대기 (전주 대비) | 기간 내 신규/유찰/낙찰 | 평균 최저가율 | 평균 호가 괴리 | 최대 호가 할인 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        for wr in reversed(weekly_summary_rows):
            rate_str = f"{wr['avg_rate']:.1f}%" if wr["avg_rate"] is not None else "-"
            avg_disc_str = f"{wr['avg_disc']:+.1f}%" if wr["avg_disc"] is not None else "-"
            if wr["best_amt"] is not None and wr["best_pct"] is not None:
                cls = "discount-strong" if wr["best_pct"] <= -10 else ("discount-mild" if wr["best_pct"] < 0 else "discount-premium")
                arrow = "▼" if wr["best_amt"] < 0 else "▲"
                best_str = f'<span class="{cls}">{arrow} {fmt_delta_amount(wr["best_amt"])} ({wr["best_pct"]:+.1f}%)</span>'
            else:
                best_str = "-"
            lines.append(
                f"| [{fmt_date_ko(wr['date'])}]({wr['week']}.md) "
                f"| {wr['scope']} "
                f"| **{wr['tot_active']}건**{count_delta_badge(wr['d_act'])} "
                f"| {wr['tot_pending']}건{count_delta_badge(wr['d_pend'])} "
                f"| +{wr['wk_new']} / 유찰 {wr['wk_fail']} / 낙찰 {wr['wk_sold']} "
                f"| {rate_str} "
                f"| {avg_disc_str} "
                f"| {best_str} |"
            )
        lines.append("")

    lines.extend([
        "## 2. 단지별 경매 추이 및 종합 현황 (컬럼 클릭 시 정렬)",
        "",
        "| 권역 | 단지명 | 관할법원 | 진행 (전주 대비) | 대기 (전주 대비) | 신건 / 유찰 | 최저매각가 범위 | 동기간 호가 대비 괴리 (유찰) | 평균 최저가율 | 빠른 매각기일 | 최근 낙찰 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    active_by_c: dict[str, list[dict[str, Any]]] = defaultdict(list)
    pending_by_c: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sold_by_c: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ac in active_cases:
        active_by_c[ac["complex_id"]].append(ac)
    for pc in pending_cases:
        pending_by_c[pc["complex_id"]].append(pc)
    for sc in sold_cases:
        sold_by_c[sc["complex_id"]].append(sc)

    # Show complexes with active cases first, then pending, then sold
    ordered_complexes = sorted(
        complexes,
        key=lambda c: (
            -len(active_by_c.get(c["id"], [])),
            -len(pending_by_c.get(c["id"], [])),
            -len(sold_by_c.get(c["id"], [])),
        ),
    )
    for c in ordered_complexes:
        cid = c["id"]
        c_act = active_by_c.get(cid, [])
        c_pend = pending_by_c.get(cid, [])
        c_sold = sold_by_c.get(cid, [])
        if c_act:
            c_new = sum(1 for a in c_act if (a.get("fail_count") or 0) == 0)
            c_fail = sum(1 for a in c_act if (a.get("fail_count") or 0) > 0)
            min_bids = [a["min_bid_price"] for a in c_act if a.get("min_bid_price") is not None]
            if min_bids:
                lo, hi = min(min_bids), max(min_bids)
                bid_range = fmt_eok_compact(lo) if lo == hi else f"{fmt_eok_compact(lo)} ~ {fmt_eok_compact(hi)}"
            else:
                bid_range = "-"
            rates = [a["min_bid_rate"] for a in c_act if a.get("min_bid_rate") is not None]
            rate_str = f"{sum(rates) / len(rates):.1f}%" if rates else "-"
            dates = [a["auction_date"] for a in c_act if a.get("auction_date")]
            next_date = min(dates) if dates else "-"

            c_best: tuple[float, int | None, int | None, int] | None = None
            for a in c_act:
                cp, _ = resolve_comp_price(a, latest_weekly_map)
                _, pct = calc_discount(a.get("min_bid_price"), cp)
                if pct is not None and (c_best is None or pct < c_best[0]):
                    c_best = (pct, a.get("min_bid_price"), cp, a.get("fail_count") or 0)
            disc_cell = f"{discount_badge(c_best[1], c_best[2])} (유찰{c_best[3]})" if c_best else "-"
            cnt_cell = f"**{len(c_act)}건**"
            split_cell = f"{c_new} / {c_fail}"
        else:
            cnt_cell = "0건"
            split_cell = "-"
            bid_range = "-"
            disc_cell = "-"
            rate_str = "-"
            next_date = "-"

        c_snap = latest_snap_by_c.get(cid, {})
        d_act_c = c_snap.get("delta_active")
        d_pend_c = c_snap.get("delta_pending")
        cnt_cell = (f"**{len(c_act)}건**" if c_act else "0건") + count_delta_badge(d_act_c)
        pend_cell = (
            f'<span class="auction-status auction-status--pending">{len(c_pend)}건</span>' if c_pend else "0건"
        ) + count_delta_badge(d_pend_c)

        if c_sold:
            ls = c_sold[0]
            l_win = fmt_eok_compact(ls.get("winning_price"))
            l_rate = f"({ls['winning_rate']}%)" if ls.get("winning_rate") is not None else ""
            sold_cell = f"{l_win} {l_rate}".strip()
        else:
            sold_cell = "-"

        lines.append(
            f"| {region_badge(c['region'])} "
            f"| [{c['name']}](../complexes/{cid}.md#auctions) "
            f"| {c.get('court') or '-'} "
            f"| {cnt_cell} "
            f"| {pend_cell} "
            f"| {split_cell} "
            f"| {bid_range} "
            f"| {disc_cell} "
            f"| {rate_str} "
            f"| {next_date} "
            f"| {sold_cell} |"
        )

    lines.extend([
        "",
        "## 3. 진행 · 진행대기 경매 물건 상세 (동기간 동일/유사조건 호가 비교)",
        "",
    ])

    if not active_cases:
        lines.extend([
            "현재 추적 단지 중 매각기일이 지정된 진행 경매 물건이 없습니다.",
            "",
        ])
    else:
        lines.extend([
            "| 권역 | 단지명 | 사건번호 (계) | 동·호수 (전용㎡ · 층군) | 감정가 | 최저매각가 (율) | 동기간 비교 호가 (조건) | 호가 대비 괴리 | 진행상태 (유찰) | 매각기일 | 다음 유찰 예상가(80%) |",
            "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        bar_labels: list[str] = []
        bar_appraisal: list[float | None] = []
        bar_comp: list[float | None] = []
        bar_min_bid: list[float | None] = []

        for ac in active_cases:
            c = complex_map.get(ac["complex_id"])
            c_name = c["name"] if c else ac["complex_id"]
            c_region = c["region"] if c else "-"
            comp_p, _ = resolve_comp_price(ac, latest_weekly_map)
            excl_txt = f"{ac['exclusive_m2']:.2f}㎡" if ac.get("exclusive_m2") is not None else "-"
            floor_txt = ac.get("floor_band") or "-"
            dong_ho = ac.get("dong_ho") or "-"
            rate_txt = f" ({ac['min_bid_rate']}%)" if ac.get("min_bid_rate") is not None else ""
            dept_txt = f" ({ac['dept']})" if ac.get("dept") else ""
            mtype = ac.get("comp_match_type") or "동일조건"
            comp_txt = f"{fmt_eok_compact(comp_p)} ({mtype})" if comp_p is not None else "-"
            next_bid = ac.get("next_min_bid_price")
            if next_bid is not None:
                next_txt = f"{fmt_eok_compact(next_bid)} {discount_badge(next_bid, comp_p, compact=True)}"
            else:
                next_txt = "-"

            lines.append(
                f"| {region_badge(c_region)} "
                f"| [{c_name}](../complexes/{ac['complex_id']}.md#auctions) "
                f"| `{ac['case_no']}`{dept_txt} "
                f"| {dong_ho} ({excl_txt} · {floor_txt}) "
                f"| {fmt_eok_compact(ac.get('appraisal_price'))} "
                f"| **{fmt_eok_compact(ac.get('min_bid_price'))}**{rate_txt} "
                f"| {comp_txt} "
                f"| {discount_badge(ac.get('min_bid_price'), comp_p)} "
                f"| {auction_status_badge(ac.get('status'), ac.get('fail_count'))} "
                f"| {ac.get('auction_date') or '-'} "
                f"| {next_txt} |"
            )

            bar_labels.append(f"{c_name} {excl_txt} (유찰{ac.get('fail_count') or 0})")
            bar_appraisal.append(to_eok_float(ac.get("appraisal_price")))
            bar_comp.append(to_eok_float(comp_p))
            bar_min_bid.append(to_eok_float(ac.get("min_bid_price")))

        lines.append("")
        for ac in active_cases:
            c = complex_map.get(ac["complex_id"])
            c_name = c["name"] if c else ac["complex_id"]
            lines.append(render_case_detail_card(ac, c_name, latest_weekly_map))

        # Chart 1: Appraisal vs Comparable Asking Price vs Auction Min Bid
        all_bar_vals = [v for v in (bar_appraisal + bar_comp + bar_min_bid) if v is not None]
        y_min = max(0.0, round(min(all_bar_vals) * 0.85, 1)) if all_bar_vals else 0.0
        compare_cfg = {
            "type": "bar",
            "data": {
                "labels": bar_labels,
                "datasets": [
                    {
                        "label": "감정가 (억원)",
                        "data": bar_appraisal,
                        "backgroundColor": "rgba(100, 116, 139, 0.72)",
                        "maxBarThickness": 52,
                    },
                    {
                        "label": "동기간 비교 최저 호가 (억원)",
                        "data": bar_comp,
                        "backgroundColor": "rgba(37, 99, 235, 0.80)",
                        "maxBarThickness": 52,
                    },
                    {
                        "label": "경매 최저매각가 (억원)",
                        "data": bar_min_bid,
                        "backgroundColor": "rgba(5, 150, 105, 0.85)",
                        "maxBarThickness": 52,
                    },
                ],
            },
            "options": {
                "plugins": {
                    "title": {
                        "display": True,
                        "text": "진행 경매 가격 비교 — 감정가 vs 동기간 비교 호가 vs 최저매각가 (억원)",
                    }
                },
                "scales": {
                    "y": {
                        "beginAtZero": False,
                        "suggestedMin": y_min,
                        "title": {"display": True, "text": "억원"},
                    }
                },
            },
        }
        lines.extend([
            "### 가격 비교 차트 (감정가 · 동기간 비교 호가 · 최저매각가)",
            "",
            chart_block("auctions-price-compare", compare_cfg),
        ])

    # Section 2-B: Pending cases (감정평가 · 배당요구 진행대기)
    if pending_cases:
        lines.extend([
            "### 감정평가 · 배당요구 진행대기 물건 (매각기일 지정 전)",
            "",
            "> 경매 개시결정 이후 **감정평가 및 배당요구종기 단계에 있어 아직 감정가·매각기일이 확정되지 않은 예비 경매 물건**입니다. 감정가 및 매각기일이 확정되면 위 진행 목록으로 자동 승격됩니다.",
            "",
            "| 권역 | 단지명 | 사건번호 (계) | 경매구분 | 동·호수 (층군) | 접수일 | 배당요구종기 | 청구금액 | 진행 단계 | 비고 |",
            "| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :--- |",
        ])
        for pc in pending_cases:
            c = complex_map.get(pc["complex_id"])
            c_name = c["name"] if c else pc["complex_id"]
            c_region = c["region"] if c else "-"
            dept_txt = f" ({pc['dept']})" if pc.get("dept") else ""
            lines.append(
                f"| {region_badge(c_region)} "
                f"| [{c_name}](../complexes/{pc['complex_id']}.md#auctions) "
                f"| `{pc['case_no']}`{dept_txt} "
                f"| {pc.get('case_type') or '-'} "
                f"| {pc.get('dong_ho') or '-'} ({pc.get('floor_band') or '-'}) "
                f"| {pc.get('receipt_date') or '-'} "
                f"| {pc.get('dividend_deadline') or '-'} "
                f"| {fmt_eok_compact(pc.get('claim_amount'))} "
                f"| {auction_status_badge(pc.get('status'), pc.get('fail_count'))} "
                f"| {pc.get('note') or '-'} |"
            )
        lines.append("")
        for pc in pending_cases:
            c = complex_map.get(pc["complex_id"])
            c_name = c["name"] if c else pc["complex_id"]
            lines.append(render_case_detail_card(pc, c_name, latest_weekly_map))

    # Section 4: Recent Sold (Winning) Results
    lines.extend([
        "## 4. 최근 매각(낙찰) 결과 이력",
        "",
    ])
    if not sold_cases:
        lines.extend([
            "최근 기록된 매각(낙찰) 이력이 아직 없습니다. 매주 `매각결과검색` 수집 시 낙찰가·낙찰가율·당시 호가 대비 괴리가 자동으로 누적됩니다.",
            "",
        ])
    else:
        lines.extend([
            "| 권역 | 단지명 | 사건번호 | 동·호수 (전용㎡) | 감정가 | 낙찰가 (낙찰가율) | 당시 동일조건 호가 | 호가 대비 괴리 | 매각기일 | 비고 |",
            "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for sc in sold_cases:
            c = complex_map.get(sc["complex_id"])
            c_name = c["name"] if c else sc["complex_id"]
            c_region = c["region"] if c else "-"
            comp_p, _ = resolve_comp_price(sc, latest_weekly_map)
            excl_txt = f"{sc['exclusive_m2']:.2f}㎡" if sc.get("exclusive_m2") is not None else "-"
            w_rate = f" ({sc['winning_rate']}%)" if sc.get("winning_rate") is not None else ""
            lines.append(
                f"| {region_badge(c_region)} "
                f"| [{c_name}](../complexes/{sc['complex_id']}.md#auctions) "
                f"| `{sc['case_no']}` "
                f"| {sc.get('dong_ho') or '-'} ({excl_txt}) "
                f"| {fmt_eok_compact(sc.get('appraisal_price'))} "
                f"| **{fmt_eok_compact(sc.get('winning_price'))}**{w_rate} "
                f"| {fmt_eok_compact(comp_p)} "
                f"| {discount_badge(sc.get('winning_price'), comp_p)} "
                f"| {sc.get('auction_date') or '-'} "
                f"| {sc.get('note') or '-'} |"
            )
        lines.append("")

    return "\n".join(lines)


def build_weekly_auction_report(
    week: str,
    prev_week: str | None,
    complexes: list[dict[str, Any]],
    week_snaps: list[dict[str, Any]],
    prev_snaps: list[dict[str, Any]] | None,
    week_events: list[dict[str, Any]],
    auction_cases: list[dict[str, Any]],
    week_weekly_map: dict[tuple[str, str], dict[str, Any]],
    has_weekly_price_page: bool,
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    snap_by_c = {s["complex_id"]: s for s in week_snaps}
    w_date = week_snaps[0].get("date") if week_snaps else "-"
    w_date_ko = fmt_date_ko(w_date)
    prev_date = prev_snaps[0].get("date") if prev_snaps else None
    prev_date_ko = fmt_date_ko(prev_date) if prev_date else None

    scopes = sorted({s.get("window_scope") for s in week_snaps if s.get("window_scope")})
    scope_label = " · ".join(scopes) if scopes else "주간 1주 변화"

    tot_active = sum((s.get("active_count") or 0) for s in week_snaps)
    tot_pending = sum((s.get("pending_count") or 0) for s in week_snaps)
    tot_new = sum((s.get("new_count") or 0) for s in week_snaps)
    tot_failed = sum((s.get("failed_count") or 0) for s in week_snaps)
    wk_new = sum((s.get("week_new_cases") or 0) for s in week_snaps)
    wk_fail = sum((s.get("week_failed_events") or 0) for s in week_snaps)
    wk_sold = sum((s.get("week_sold_events") or 0) for s in week_snaps)
    rel_c_cnt = sum(1 for s in week_snaps if (s.get("active_count") or 0) > 0 or (s.get("pending_count") or 0) > 0)

    rate_w_sum = sum(
        s["avg_min_bid_rate"] * (s.get("active_count") or 0)
        for s in week_snaps
        if s.get("avg_min_bid_rate") is not None and (s.get("active_count") or 0) > 0
    )
    rate_w_den = sum(
        (s.get("active_count") or 0)
        for s in week_snaps
        if s.get("avg_min_bid_rate") is not None and (s.get("active_count") or 0) > 0
    )
    avg_rate_txt = f"{rate_w_sum / rate_w_den:.1f}%" if rate_w_den > 0 else "-"

    disc_w_sum = sum(
        s["avg_discount_pct"] * (s.get("active_count") or 0)
        for s in week_snaps
        if s.get("avg_discount_pct") is not None and (s.get("active_count") or 0) > 0
    )
    disc_w_den = sum(
        (s.get("active_count") or 0)
        for s in week_snaps
        if s.get("avg_discount_pct") is not None and (s.get("active_count") or 0) > 0
    )
    avg_disc_sub = (
        f"동기간 호가 대비 평균 {disc_w_sum / disc_w_den:+.1f}%"
        if disc_w_den > 0
        else "비교 호가 대상 없음"
    )

    best_rows = [s for s in week_snaps if s.get("best_discount_pct") is not None]
    if best_rows:
        br = min(best_rows, key=lambda s: s["best_discount_pct"])
        b_amt, b_pct = br.get("best_discount_amount"), br.get("best_discount_pct")
        b_cls = "discount-strong" if b_pct <= -10 else ("discount-mild" if b_pct < 0 else "discount-premium")
        b_arrow = "▼" if (b_amt or 0) < 0 else "▲"
        best_val = f'<span class="{b_cls}">{b_arrow} {fmt_delta_amount(b_amt)} ({b_pct:+.1f}%)</span>'
        best_c_name = complex_map.get(br["complex_id"], {}).get("name", br["complex_id"])
        best_sub = f"{best_c_name}"
    else:
        best_val = "-"
        best_sub = "진행 물건 없음"

    quick_links = ["[전체 경매 추이](index.md)"]
    if has_weekly_price_page:
        quick_links.append(f"[같은 주 주간 시세](../weekly/{week}.md)")

    w_cases_for_summary = [a for a in auction_cases if (a.get("first_seen_week") or "") <= week]
    auc_summary_lines = synthesize_auction_summary(
        week, complex_map, w_cases_for_summary, week_weekly_map
    )

    lines: list[str] = [
        f"# 주간 경매 — {w_date_ko}",
        "",
        f"- **조사일**: {w_date_ko}",
        f"- **조사 범위**: `{scope_label}`",
        f"- **비교 기준 조사일**: {prev_date_ko}" if prev_date_ko else "- **비교 기준 조사일**: 없음 (최초 3개월 기준선)",
        f"- **바로가기**: {' · '.join(quick_links)}",
        "",
        '!!! abstract "이번 주 경매 요약"',
    ]
    for sl in auc_summary_lines:
        lines.append(f"    {sl}")
    lines.extend([
        "",
        '<div class="kpi-grid kpi-grid-4">',
        f'  <div class="kpi-card"><div class="kpi-label">진행 경매 / 진행대기</div><div class="kpi-value">{tot_active}건 / 대기 {tot_pending}건</div><div class="kpi-sub">신건 {tot_new} · 유찰 {tot_failed} · 감정중 {tot_pending}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">당기 변화 (신규 · 유찰 · 낙찰)</div><div class="kpi-value">+{wk_new} · 유찰 {wk_fail} · 낙찰 {wk_sold}</div><div class="kpi-sub">{scope_label} · 관련 {rel_c_cnt}/{len(complexes)}개 단지</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">동기간 호가 대비 최대 할인</div><div class="kpi-value">{best_val}</div><div class="kpi-sub">{best_sub}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">평균 최저가율 (감정가 대비)</div><div class="kpi-value">{avg_rate_txt}</div><div class="kpi-sub">{avg_disc_sub}</div></div>',
        "</div>",
        "",
        "## 1. 당기 변화 내역 (신규 · 유찰 · 낙찰 · 변경)",
        "",
    ])

    if not week_events:
        lines.extend([
            "직전 조사 대비 신규·유찰·낙찰·취하 등 변동 이벤트가 없습니다.",
            "",
        ])
    else:
        lines.extend([
            "| 권역 | 단지명 | 사건번호 | 상태 (유찰) | 최저매각가 (율) | 동기간 비교 호가 | 호가 대비 괴리 | 메모 |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for ev in week_events:
            c = complex_map.get(ev["complex_id"])
            c_name = c["name"] if c else ev["complex_id"]
            c_region = c["region"] if c else "-"
            ev_rate = f" ({ev['min_bid_rate']}%)" if ev.get("min_bid_rate") is not None else ""
            ev_price = ev.get("winning_price") or ev.get("min_bid_price")
            lines.append(
                f"| {region_badge(c_region)} "
                f"| [{c_name}](../complexes/{ev['complex_id']}.md#auctions) "
                f"| `{ev.get('case_no') or '-'}` "
                f"| {auction_status_badge(ev.get('status'), ev.get('fail_count'))} "
                f"| {fmt_eok_compact(ev.get('min_bid_price'))}{ev_rate} "
                f"| {fmt_eok_compact(ev.get('comp_asking_price'))} "
                f"| {discount_badge(ev_price, ev.get('comp_asking_price'))} "
                f"| {ev.get('note') or '-'} |"
            )
        lines.append("")

    # Section 2: Per-complex snapshot for this week
    lines.extend([
        "## 2. 단지별 경매 스냅샷 (전주 대비)",
        "",
        "| 권역 | 단지명 | 조사 범위 | 진행 (전주 대비) | 대기 (전주 대비) | 기간 내 신규/유찰/낙찰 | 최저매각가 범위 | 최대 호가 할인 | 평균 최저가율 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    ordered_c = sorted(
        complexes,
        key=lambda c: (
            -(snap_by_c.get(c["id"], {}).get("active_count") or 0),
            -(snap_by_c.get(c["id"], {}).get("pending_count") or 0),
        ),
    )
    for c in ordered_c:
        s = snap_by_c.get(c["id"])
        if not s:
            continue
        act_c = s.get("active_count") or 0
        pend_c = s.get("pending_count") or 0
        lo, hi = s.get("min_bid_low"), s.get("min_bid_high")
        if lo is not None and hi is not None:
            mb_range = fmt_eok_compact(lo) if lo == hi else f"{fmt_eok_compact(lo)} ~ {fmt_eok_compact(hi)}"
        else:
            mb_range = "-"
        b_amt, b_pct = s.get("best_discount_amount"), s.get("best_discount_pct")
        if b_amt is not None and b_pct is not None:
            cls = "discount-strong" if b_pct <= -10 else ("discount-mild" if b_pct < 0 else "discount-premium")
            arrow = "▼" if b_amt < 0 else "▲"
            b_str = f'<span class="{cls}">{arrow} {fmt_delta_amount(b_amt)} ({b_pct:+.1f}%)</span>'
        else:
            b_str = "-"
        r_str = f"{s['avg_min_bid_rate']:.1f}%" if s.get("avg_min_bid_rate") is not None else "-"
        pend_html = f'<span class="auction-status auction-status--pending">{pend_c}건</span>' if pend_c else "0건"
        lines.append(
            f"| {region_badge(c['region'])} "
            f"| [{c['name']}](../complexes/{c['id']}.md#auctions) "
            f"| {s.get('window_scope') or scope_label} "
            f"| {f'**{act_c}건**' if act_c else '0건'}{count_delta_badge(s.get('delta_active'))} "
            f"| {pend_html}{count_delta_badge(s.get('delta_pending'))} "
            f"| +{s.get('week_new_cases') or 0} / 유찰 {s.get('week_failed_events') or 0} / 낙찰 {s.get('week_sold_events') or 0} "
            f"| {mb_range} "
            f"| {b_str} "
            f"| {r_str} |"
        )
    lines.append("")

    # Section 3: Cases active/pending as of this week
    w_cases = [a for a in auction_cases if (a.get("first_seen_week") or "") <= week]
    w_active = [a for a in w_cases if is_active_case(a)]
    w_pending = [a for a in w_cases if is_pending_case(a)]

    lines.extend([
        "## 3. 당주 기준 진행 · 진행대기 물건 상세",
        "",
    ])
    if not w_active and not w_pending:
        lines.extend(["당주 기준 진행·진행대기 중인 경매 물건이 없습니다.", ""])
    else:
        if w_active:
            lines.extend([
                "### 진행 물건 (동기간 비교 호가 대비)",
                "",
                "| 권역 | 단지명 | 사건번호 (계) | 동·호수 (전용㎡ · 층군) | 감정가 | 최저매각가 (율) | 동기간 비교 호가 | 호가 대비 괴리 | 진행상태 (유찰) | 매각기일 | 다음 유찰 예상가 |",
                "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for ac in sorted(w_active, key=lambda a: a.get("auction_date") or "9999-99-99"):
                c = complex_map.get(ac["complex_id"])
                c_name = c["name"] if c else ac["complex_id"]
                c_region = c["region"] if c else "-"
                cp, _ = resolve_comp_price(ac, week_weekly_map)
                excl = f"{ac['exclusive_m2']:.2f}㎡" if ac.get("exclusive_m2") is not None else "-"
                rate_s = f" ({ac['min_bid_rate']}%)" if ac.get("min_bid_rate") is not None else ""
                dept_s = f" ({ac['dept']})" if ac.get("dept") else ""
                mtype = ac.get("comp_match_type") or "동일조건"
                nb = ac.get("next_min_bid_price")
                nb_s = f"{fmt_eok_compact(nb)} {discount_badge(nb, cp, compact=True)}" if nb is not None else "-"
                lines.append(
                    f"| {region_badge(c_region)} "
                    f"| [{c_name}](../complexes/{ac['complex_id']}.md#auctions) "
                    f"| `{ac['case_no']}`{dept_s} "
                    f"| {ac.get('dong_ho') or '-'} ({excl} · {ac.get('floor_band') or '-'}) "
                    f"| {fmt_eok_compact(ac.get('appraisal_price'))} "
                    f"| **{fmt_eok_compact(ac.get('min_bid_price'))}**{rate_s} "
                    f"| {fmt_eok_compact(cp)} ({mtype}) "
                    f"| {discount_badge(ac.get('min_bid_price'), cp)} "
                    f"| {auction_status_badge(ac.get('status'), ac.get('fail_count'))} "
                    f"| {ac.get('auction_date') or '-'} "
                    f"| {nb_s} |"
                )
            lines.append("")
            for ac in sorted(w_active, key=lambda a: a.get("auction_date") or "9999-99-99"):
                c = complex_map.get(ac["complex_id"])
                lines.append(render_case_detail_card(ac, c["name"] if c else ac["complex_id"], week_weekly_map))

        if w_pending:
            lines.extend([
                "### 감정평가 · 배당요구 진행대기 물건",
                "",
                "| 권역 | 단지명 | 사건번호 (계) | 경매구분 | 동·호수 (층군) | 접수일 | 배당요구종기 | 청구금액 | 진행 단계 | 비고 |",
                "| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :--- |",
            ])
            for pc in sorted(w_pending, key=lambda a: (a.get("dividend_deadline") or "9999-99-99", a.get("receipt_date") or "")):
                c = complex_map.get(pc["complex_id"])
                c_name = c["name"] if c else pc["complex_id"]
                c_region = c["region"] if c else "-"
                dept_s = f" ({pc['dept']})" if pc.get("dept") else ""
                lines.append(
                    f"| {region_badge(c_region)} "
                    f"| [{c_name}](../complexes/{pc['complex_id']}.md#auctions) "
                    f"| `{pc['case_no']}`{dept_s} "
                    f"| {pc.get('case_type') or '-'} "
                    f"| {pc.get('dong_ho') or '-'} ({pc.get('floor_band') or '-'}) "
                    f"| {pc.get('receipt_date') or '-'} "
                    f"| {pc.get('dividend_deadline') or '-'} "
                    f"| {fmt_eok_compact(pc.get('claim_amount'))} "
                    f"| {auction_status_badge(pc.get('status'), pc.get('fail_count'))} "
                    f"| {pc.get('note') or '-'} |"
                )
            lines.append("")
            for pc in sorted(w_pending, key=lambda a: (a.get("dividend_deadline") or "9999-99-99", a.get("receipt_date") or "")):
                c = complex_map.get(pc["complex_id"])
                lines.append(render_case_detail_card(pc, c["name"] if c else pc["complex_id"], week_weekly_map))

    return "\n".join(lines)


def build_complex_page(
    c: dict[str, Any],
    history_by_area: dict[str, list[dict[str, Any]]],
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
    complex_auctions: list[dict[str, Any]],
    complex_events: list[dict[str, Any]],
    complex_snaps: list[tuple[str, dict[str, Any]]],
) -> str:
    redev = c.get("redevelopment") or {}
    loc_var = c.get("location_variance") or {}
    land_share = (
        f"{redev['land_share_pyeong']}평"
        if redev.get("land_share_pyeong") is not None
        else "-"
    )
    redev_stage = redev.get("stage") or "-"
    parking = (
        f"세대당 {c['parking_per_household']}대"
        if c.get("parking_per_household") is not None
        else "-"
    )
    reg_slug = region_slug(c["region"])

    lines = [
        f"# {c['name']}",
        "",
        f'<div class="complex-meta-bar complex-meta-bar--{reg_slug}">'
        f'{region_badge(c["region"], c.get("sub_region"))} '
        f'<span>{c["complex_type"]}</span> · '
        f'<a href="{c["naver_url"]}" target="_blank" rel="noopener">Npay 부동산 바로가기 ↗</a>'
        f"</div>",
        "",
        "## 단지 개요",
        "",
        "| 항목 | 내용 |",
        "| :--- | :--- |",
        f"| **주소** | {c.get('address') or '-'} |",
        f"| **규모 / 준공** | {c.get('households', '-'):,}세대 ({c.get('buildings', '-')}개동) · {c.get('completion_date') or '-'} |",
        f"| **주차** | {parking} |",
        f"| **대지지분 / 추진 단계** | 대지지분 `{land_share}` · {redev_stage} |",
        f"| **입지·동 편차 메모** | {loc_var.get('note') or '-'} |",
        f"| **선정 이유** | {c.get('selection_reason') or '-'} |",
        "",
    ]

    # Sort tracked areas so primary area appears first, followed by the rest in config order
    ordered_areas = sorted(
        c.get("tracked_areas", []),
        key=lambda a: (0 if a.get("is_primary") is True else 1),
    )
    for area_cfg in ordered_areas:
        area = str(area_cfg["area_type"])
        hist = history_by_area.get(area, [])
        supply_str = f"{area_cfg.get('supply_m2')}㎡" if area_cfg.get("supply_m2") else ""
        excl_str = f"전용 {area_cfg.get('exclusive_m2')}㎡" if area_cfg.get("exclusive_m2") else ""
        hh_str = f"{area_cfg.get('type_households')}세대" if area_cfg.get("type_households") else ""
        meta_parts = " / ".join(p for p in [supply_str, excl_str, hh_str] if p)
        primary_tag = ' <span class="tag-primary">대표</span>' if area_cfg.get("is_primary") is True else ""

        lines.extend([
            f"## {area} 추이" + (f" ({meta_parts})" if meta_parts else "") + primary_tag,
            "",
        ])

        if not hist:
            lines.extend(["아직 기록된 주차 데이터가 없습니다.", ""])
            continue

        latest = hist[-1]
        prev = hist[-2] if len(hist) >= 2 else None

        # Jeonse ratio if both available
        j_ratio = ""
        if latest["jeonse_min_normal"] and latest["sale_min_normal"]:
            ratio_val = latest["jeonse_min_normal"] / latest["sale_min_normal"] * 100
            j_ratio = f"전세가율 약 {ratio_val:.1f}%"
        elif latest["reb_jeonse"] and latest["reb_price"]:
            ratio_val = latest["reb_jeonse"] / latest["reb_price"] * 100
            j_ratio = f"부동산원 전세가율 약 {ratio_val:.1f}%"

        lt_sub = (
            f"{latest.get('last_trade_date') or ''} · {latest.get('last_trade_floor') or '-'}층 ({latest.get('last_trade_type') or '매매'})"
            if latest["last_trade_price"]
            else "기록 없음"
        )

        lines.extend([
            '<div class="kpi-grid">',
            f'  <div class="kpi-card"><div class="kpi-label">매매 일반 최저가 ({fmt_date_short(latest["date"])})</div><div class="kpi-value">{fmt_eok_korean(latest["sale_min_normal"])}</div><div class="kpi-sub">{delta_badge(latest["sale_min_normal"], prev["sale_min_normal"] if prev else None)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">매매 저층·특수 최저가</div><div class="kpi-value">{fmt_eok_korean(latest["sale_min_special"])}</div><div class="kpi-sub">{delta_badge(latest["sale_min_special"], prev["sale_min_special"] if prev else None)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">전세 일반 최저가</div><div class="kpi-value">{fmt_eok_korean(latest["jeonse_min_normal"])}</div><div class="kpi-sub">{j_ratio or "-"}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">KB시세 (매매)</div><div class="kpi-value">{fmt_eok_korean(latest["kb_price"])}</div><div class="kpi-sub">{delta_badge(latest["kb_price"], prev["kb_price"] if prev else None)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">최근 실거래가</div><div class="kpi-value">{fmt_eok_korean(latest["last_trade_price"])}</div><div class="kpi-sub">{lt_sub}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">매물 수 (매매 / 전세)</div><div class="kpi-value">{"-" if latest["sale_count"] is None else latest["sale_count"]} / {"-" if latest["jeonse_count"] is None else latest["jeonse_count"]}</div><div class="kpi-sub">동일매물 묶기 기준</div></div>',
            "</div>",
            "",
        ])

        # Chart 1: Sale price trend (left axis) + Sale listing count (right axis, translucent bars)
        week_labels = [fmt_date_short(r["date"]) for r in hist]
        safe_area = re.sub(r"[^a-zA-Z0-9_-]", "", area)
        sale_counts = [r["sale_count"] for r in hist if r["sale_count"] is not None]
        sale_count_max = max(sale_counts) * 2 if sale_counts else 10

        sale_chart_cfg = {
            "type": "bar",
            "data": {
                "labels": week_labels,
                "datasets": [
                    {
                        "type": "line",
                        "label": "매매 일반 최저가",
                        "data": [to_eok_float(r["sale_min_normal"]) for r in hist],
                        "borderColor": "#0f766e",
                        "backgroundColor": "#0f766e",
                        "borderWidth": 2.5,
                        "tension": 0.2,
                        "pointRadius": 5,
                        "spanGaps": True,
                        "yAxisID": "y",
                        "order": 1,
                    },
                    {
                        "type": "line",
                        "label": "매매 저층·특수 최저가",
                        "data": [to_eok_float(r["sale_min_special"]) for r in hist],
                        "borderColor": "#d97706",
                        "backgroundColor": "#d97706",
                        "borderWidth": 2,
                        "borderDash": [6, 4],
                        "tension": 0.2,
                        "pointRadius": 5,
                        "spanGaps": True,
                        "yAxisID": "y",
                        "order": 1,
                    },
                    {
                        "type": "line",
                        "label": "KB시세",
                        "data": [to_eok_float(r["kb_price"]) for r in hist],
                        "borderColor": "#2563eb",
                        "backgroundColor": "#2563eb",
                        "borderWidth": 2,
                        "tension": 0.2,
                        "pointRadius": 5,
                        "spanGaps": True,
                        "yAxisID": "y",
                        "order": 1,
                    },
                    {
                        "type": "line",
                        "label": "최근 실거래가",
                        "data": [to_eok_float(r["last_trade_price"]) for r in hist],
                        "borderColor": "#dc2626",
                        "backgroundColor": "#dc2626",
                        "borderWidth": 2,
                        "borderDash": [2, 3],
                        "tension": 0.2,
                        "pointRadius": 5,
                        "spanGaps": True,
                        "yAxisID": "y",
                        "order": 1,
                    },
                    {
                        "type": "bar",
                        "label": "매매 매물 수 (건)",
                        "data": [r["sale_count"] for r in hist],
                        "backgroundColor": "rgba(15, 118, 110, 0.22)",
                        "borderColor": "rgba(15, 118, 110, 0.45)",
                        "borderWidth": 1,
                        "maxBarThickness": 44,
                        "yAxisID": "y1",
                        "order": 2,
                    },
                ],
            },
            "options": {
                "plugins": {
                    "title": {
                        "display": True,
                        "text": f"{c['name']} {area} 매매 가격 및 매물 수 추이",
                    }
                },
                "scales": {
                    "y": {
                        "beginAtZero": False,
                        "position": "left",
                        "title": {"display": True, "text": "매매가 (억원)"},
                    },
                    "y1": {
                        "beginAtZero": True,
                        "suggestedMax": sale_count_max,
                        "position": "right",
                        "grid": {"drawOnChartArea": False},
                        "title": {"display": True, "text": "매매 매물 수 (건)"},
                    },
                },
            },
        }
        lines.extend([
            "### 매매 추이",
            "",
            chart_block(f"sale-{c['id']}-{safe_area}", sale_chart_cfg),
            "| 조사일 | 매매 일반 최저 | 전주 대비 | 저층·특수 최저 | KB시세 | 최근 실거래 | 매매 매물 수 | 메모 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for i in range(len(hist) - 1, -1, -1):
            r = hist[i]
            pr = hist[i - 1] if i > 0 else None
            s_cnt = "-" if r["sale_count"] is None else f"{r['sale_count']}건"
            lt_txt = fmt_eok_compact(r["last_trade_price"])
            if r["last_trade_price"] is not None and r.get("last_trade_date"):
                lt_txt = f"{lt_txt} ({r['last_trade_date'][2:]})"

            lines.append(
                f"| [{fmt_date_ko(r['date'])}](../weekly/{r['week']}.md) "
                f"| {maybe_highlight(fmt_eok_compact(r['sale_min_normal']), r['sale_min_normal'], pr['sale_min_normal'] if pr else None)} "
                f"| {delta_badge(r['sale_min_normal'], pr['sale_min_normal'] if pr else None)} "
                f"| {maybe_highlight(fmt_eok_compact(r['sale_min_special']), r['sale_min_special'], pr['sale_min_special'] if pr else None)} "
                f"| {maybe_highlight(fmt_eok_compact(r['kb_price']), r['kb_price'], pr['kb_price'] if pr else None)} "
                f"| {maybe_highlight(lt_txt, r['last_trade_price'], pr['last_trade_price'] if pr else None)} "
                f"| {s_cnt} "
                f"| {r.get('note') or '-'} |"
            )

        lines.append("")

        # Chart 2 + Table 2: Jeonse trend (completely separated from Sale)
        has_jeonse = any(
            r["jeonse_min_normal"] is not None
            or r["jeonse_min_special"] is not None
            or r["kb_jeonse"] is not None
            or r["jeonse_count"] not in (None, 0)
            for r in hist
        )

        lines.extend(["### 전세 추이", ""])
        if not has_jeonse:
            lines.extend([
                "입주 예정(분양권) 등 전세 매물·시세가 없는 평형입니다.",
                "",
            ])
        else:
            jeonse_counts = [r["jeonse_count"] for r in hist if r["jeonse_count"] is not None]
            jeonse_count_max = max(jeonse_counts) * 2 if jeonse_counts else 10
            jeonse_chart_cfg = {
                "type": "bar",
                "data": {
                    "labels": week_labels,
                    "datasets": [
                        {
                            "type": "line",
                            "label": "전세 일반 최저가",
                            "data": [to_eok_float(r["jeonse_min_normal"]) for r in hist],
                            "borderColor": "#7c3aed",
                            "backgroundColor": "#7c3aed",
                            "borderWidth": 2.5,
                            "tension": 0.2,
                            "pointRadius": 5,
                            "spanGaps": True,
                            "yAxisID": "y",
                            "order": 1,
                        },
                        {
                            "type": "line",
                            "label": "전세 저층·특수 최저가",
                            "data": [to_eok_float(r["jeonse_min_special"]) for r in hist],
                            "borderColor": "#d97706",
                            "backgroundColor": "#d97706",
                            "borderWidth": 2,
                            "borderDash": [6, 4],
                            "tension": 0.2,
                            "pointRadius": 5,
                            "spanGaps": True,
                            "yAxisID": "y",
                            "order": 1,
                        },
                        {
                            "type": "line",
                            "label": "KB 전세시세",
                            "data": [to_eok_float(r["kb_jeonse"]) for r in hist],
                            "borderColor": "#2563eb",
                            "backgroundColor": "#2563eb",
                            "borderWidth": 2,
                            "tension": 0.2,
                            "pointRadius": 5,
                            "spanGaps": True,
                            "yAxisID": "y",
                            "order": 1,
                        },
                        {
                            "type": "bar",
                            "label": "전세 매물 수 (건)",
                            "data": [r["jeonse_count"] for r in hist],
                            "backgroundColor": "rgba(124, 58, 237, 0.20)",
                            "borderColor": "rgba(124, 58, 237, 0.45)",
                            "borderWidth": 1,
                            "maxBarThickness": 44,
                            "yAxisID": "y1",
                            "order": 2,
                        },
                    ],
                },
                "options": {
                    "plugins": {
                        "title": {
                            "display": True,
                            "text": f"{c['name']} {area} 전세 가격 및 매물 수 추이",
                        }
                    },
                    "scales": {
                        "y": {
                            "beginAtZero": False,
                            "position": "left",
                            "title": {"display": True, "text": "전세가 (억원)"},
                        },
                        "y1": {
                            "beginAtZero": True,
                            "suggestedMax": jeonse_count_max,
                            "position": "right",
                            "grid": {"drawOnChartArea": False},
                            "title": {"display": True, "text": "전세 매물 수 (건)"},
                        },
                    },
                },
            }
            lines.extend([
                chart_block(f"jeonse-{c['id']}-{safe_area}", jeonse_chart_cfg),
                "| 조사일 | 전세 일반 최저 | 전주 대비 | 전세 저층·특수 최저 | KB 전세시세 | 전세가율 | 전세 매물 수 |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for i in range(len(hist) - 1, -1, -1):
                r = hist[i]
                pr = hist[i - 1] if i > 0 else None
                j_cnt = "-" if r["jeonse_count"] is None else f"{r['jeonse_count']}건"
                ratio_txt = "-"
                if r["jeonse_min_normal"] and r["sale_min_normal"]:
                    ratio_txt = f"{r['jeonse_min_normal'] / r['sale_min_normal'] * 100:.1f}%"
                lines.append(
                    f"| [{fmt_date_ko(r['date'])}](../weekly/{r['week']}.md) "
                    f"| {maybe_highlight(fmt_eok_compact(r['jeonse_min_normal']), r['jeonse_min_normal'], pr['jeonse_min_normal'] if pr else None)} "
                    f"| {delta_badge(r['jeonse_min_normal'], pr['jeonse_min_normal'] if pr else None)} "
                    f"| {maybe_highlight(fmt_eok_compact(r['jeonse_min_special']), r['jeonse_min_special'], pr['jeonse_min_special'] if pr else None)} "
                    f"| {maybe_highlight(fmt_eok_compact(r['kb_jeonse']), r['kb_jeonse'], pr['kb_jeonse'] if pr else None)} "
                    f"| {ratio_txt} "
                    f"| {j_cnt} |"
                )
            lines.append("")

        lines.extend([
            "> **매물 상세(동·층·입주가능일 6개월+·세낀 여부)**: 개별 매물 상세 정보는 `data/weekly/YYYY-Www.csv`에 보관됩니다.",
            "",
        ])

    # Auction status & trends section for this complex
    lines.extend([
        "## 경매 추이 및 현황 { #auctions }",
        "",
    ])
    c_active = [a for a in complex_auctions if is_active_case(a)]
    c_pending = [a for a in complex_auctions if is_pending_case(a)]
    c_sold = [a for a in complex_auctions if is_sold_case(a)]
    has_snap_activity = any(
        (s.get("active_count") or 0) > 0
        or (s.get("pending_count") or 0) > 0
        or (s.get("sold_count") or 0) > 0
        for _, s in complex_snaps
    )
    court_label = c.get("court") or "-"

    if not c_active and not c_pending and not c_sold and not has_snap_activity:
        lines.extend([
            f"관할법원: **{court_label}** · 현재 진행·진행대기 중이거나 최근 기록된 경매 물건이 없습니다. ([전체 경매 추이 보기](../auctions/index.md))",
            "",
        ])
    else:
        c_new = sum(1 for a in c_active if (a.get("fail_count") or 0) == 0)
        c_fail = sum(1 for a in c_active if (a.get("fail_count") or 0) > 0)
        c_rates = [a["min_bid_rate"] for a in c_active if a.get("min_bid_rate") is not None]
        c_avg_rate = f"{sum(c_rates) / len(c_rates):.1f}%" if c_rates else "-"
        c_best: tuple[float, int | None, int | None, str] | None = None
        for a in c_active:
            cp, _ = resolve_comp_price(a, latest_weekly_map)
            _, pct = calc_discount(a.get("min_bid_price"), cp)
            if pct is not None and (c_best is None or pct < c_best[0]):
                excl = f"{a['exclusive_m2']:.2f}㎡" if a.get("exclusive_m2") is not None else "-"
                fc = a.get("fail_count") or 0
                c_best = (pct, a.get("min_bid_price"), cp, f"전용 {excl} · 유찰 {fc}회")

        lines.extend([
            f"관할법원: **{court_label}** · 전 평형 기준 집계 · [전체 경매 추이 보기](../auctions/index.md)",
            "",
            '<div class="kpi-grid">',
            f'  <div class="kpi-card"><div class="kpi-label">진행 경매 / 진행대기</div><div class="kpi-value">{len(c_active)}건 / 대기 {len(c_pending)}건</div><div class="kpi-sub">신건 {c_new} · 유찰 {c_fail} · 감정중 {len(c_pending)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">동기간 호가 대비 최대 할인</div><div class="kpi-value">{discount_badge(c_best[1], c_best[2]) if c_best else "-"}</div><div class="kpi-sub">{c_best[3] if c_best else "매각기일 확정 물건 없음"}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">평균 최저가율 / 최근 낙찰</div><div class="kpi-value">{c_avg_rate} / {len(c_sold)}건</div><div class="kpi-sub">감정가 대비 기준</div></div>',
            "</div>",
            "",
        ])

        if c_active:
            c_active_sorted = sorted(c_active, key=lambda a: a.get("auction_date") or "9999-99-99")
            lines.extend([
                "### 진행·예정 물건 (동기간 동일/유사조건 호가 비교)",
                "",
                "| 사건번호 (계) | 동·호수 (전용㎡ · 층군) | 감정가 | 최저매각가 (율) | 동기간 비교 호가 (조건) | 호가 대비 괴리 | 진행상태 (유찰) | 매각기일 | 다음 유찰 예상가 |",
                "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for a in c_active_sorted:
                cp, _ = resolve_comp_price(a, latest_weekly_map)
                excl = f"{a['exclusive_m2']:.2f}㎡" if a.get("exclusive_m2") is not None else "-"
                rate_s = f" ({a['min_bid_rate']}%)" if a.get("min_bid_rate") is not None else ""
                dept_s = f" ({a['dept']})" if a.get("dept") else ""
                mtype = a.get("comp_match_type") or "동일조건"
                comp_s = f"{fmt_eok_compact(cp)} ({mtype})" if cp is not None else "-"
                nb = a.get("next_min_bid_price")
                nb_s = f"{fmt_eok_compact(nb)} {discount_badge(nb, cp, compact=True)}" if nb is not None else "-"
                lines.append(
                    f"| `{a['case_no']}`{dept_s} "
                    f"| {a.get('dong_ho') or '-'} ({excl} · {a.get('floor_band') or '-'}) "
                    f"| {fmt_eok_compact(a.get('appraisal_price'))} "
                    f"| **{fmt_eok_compact(a.get('min_bid_price'))}**{rate_s} "
                    f"| {comp_s} "
                    f"| {discount_badge(a.get('min_bid_price'), cp)} "
                    f"| {auction_status_badge(a.get('status'), a.get('fail_count'))} "
                    f"| {a.get('auction_date') or '-'} "
                    f"| {nb_s} |"
                )
            lines.append("")
            for a in c_active_sorted:
                lines.append(render_case_detail_card(a, c["name"], latest_weekly_map))

        if c_pending:
            c_pending_sorted = sorted(c_pending, key=lambda a: (a.get("dividend_deadline") or "9999-99-99", a.get("receipt_date") or ""))
            lines.extend([
                "### 감정평가 · 배당요구 진행대기 물건 (매각기일 지정 전)",
                "",
                "| 사건번호 (계) | 경매구분 | 동·호수 (층군) | 접수일 | 배당요구종기 | 청구금액 | 진행 단계 | 비고 |",
                "| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :--- |",
            ])
            for pc in c_pending_sorted:
                dept_s = f" ({pc['dept']})" if pc.get("dept") else ""
                lines.append(
                    f"| `{pc['case_no']}`{dept_s} "
                    f"| {pc.get('case_type') or '-'} "
                    f"| {pc.get('dong_ho') or '-'} ({pc.get('floor_band') or '-'}) "
                    f"| {pc.get('receipt_date') or '-'} "
                    f"| {pc.get('dividend_deadline') or '-'} "
                    f"| {fmt_eok_compact(pc.get('claim_amount'))} "
                    f"| {auction_status_badge(pc.get('status'), pc.get('fail_count'))} "
                    f"| {pc.get('note') or '-'} |"
                )
            lines.append("")
            for pc in c_pending_sorted:
                lines.append(render_case_detail_card(pc, c["name"], latest_weekly_map))

        if complex_snaps:
            snap_labels = [fmt_date_short(s.get("date")) for _, s in complex_snaps]
            snap_counts = [(s.get("active_count") or 0) for _, s in complex_snaps]
            snap_pend_counts = [(s.get("pending_count") or 0) for _, s in complex_snaps]
            snap_rates = [s.get("avg_min_bid_rate") for _, s in complex_snaps]
            snap_vs_comp = [
                round(100.0 + s["avg_discount_pct"], 1) if s.get("avg_discount_pct") is not None else None
                for _, s in complex_snaps
            ]
            c_auc_cfg = {
                "type": "bar",
                "data": {
                    "labels": snap_labels,
                    "datasets": [
                        {
                            "type": "bar",
                            "label": "진행 경매 건수 (건)",
                            "data": snap_counts,
                            "backgroundColor": "rgba(15, 118, 110, 0.45)",
                            "borderColor": "rgba(15, 118, 110, 0.8)",
                            "borderWidth": 1,
                            "stack": "c_auc",
                            "maxBarThickness": 42,
                            "yAxisID": "y",
                            "order": 2,
                        },
                        {
                            "type": "bar",
                            "label": "진행대기·감정중 건수 (건)",
                            "data": snap_pend_counts,
                            "backgroundColor": "rgba(124, 58, 237, 0.30)",
                            "borderColor": "rgba(124, 58, 237, 0.7)",
                            "borderWidth": 1,
                            "stack": "c_auc",
                            "maxBarThickness": 42,
                            "yAxisID": "y",
                            "order": 2,
                        },
                        {
                            "type": "line",
                            "label": "감정가 대비 평균 최저가율 (%)",
                            "data": snap_rates,
                            "borderColor": "#d97706",
                            "backgroundColor": "#d97706",
                            "borderWidth": 2,
                            "borderDash": [6, 4],
                            "tension": 0.2,
                            "pointRadius": 5,
                            "spanGaps": True,
                            "yAxisID": "y1",
                            "order": 1,
                        },
                        {
                            "type": "line",
                            "label": "호가 대비 경매가 비율 (%, 100% 미만=할인)",
                            "data": snap_vs_comp,
                            "borderColor": "#059669",
                            "backgroundColor": "#059669",
                            "borderWidth": 2.5,
                            "tension": 0.2,
                            "pointRadius": 5,
                            "spanGaps": True,
                            "yAxisID": "y1",
                            "order": 1,
                        },
                    ],
                },
                "options": {
                    "plugins": {
                        "title": {
                            "display": True,
                            "text": f"{c['name']} 주차별 경매 건수 및 가격 수준 추이",
                        }
                    },
                    "scales": {
                        "x": {"stacked": True},
                        "y": {
                            "stacked": True,
                            "beginAtZero": True,
                            "suggestedMax": max(4, max(a + b for a, b in zip(snap_counts, snap_pend_counts)) * 2),
                            "position": "left",
                            "ticks": {"stepSize": 1},
                            "title": {"display": True, "text": "경매 건수 (건)"},
                        },
                        "y1": {
                            "beginAtZero": False,
                            "suggestedMin": 60,
                            "suggestedMax": 110,
                            "position": "right",
                            "grid": {"drawOnChartArea": False},
                            "title": {"display": True, "text": "비율 (%)"},
                        },
                    },
                },
            }
            lines.extend([
                "### 주차별 경매 추이",
                "",
                chart_block(f"auction-complex-{c['id']}", c_auc_cfg),
                "| 조사일 | 조사 범위 | 진행 (전주 대비) | 대기 (전주 대비) | 기간 내 신규/유찰/낙찰 | 최저매각가 범위 | 최대 호가 할인 | 평균 최저가율 |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for sw, s in reversed(complex_snaps):
                lo, hi = s.get("min_bid_low"), s.get("min_bid_high")
                if lo is not None and hi is not None:
                    mb_range = fmt_eok_compact(lo) if lo == hi else f"{fmt_eok_compact(lo)} ~ {fmt_eok_compact(hi)}"
                else:
                    mb_range = "-"
                b_amt, b_pct = s.get("best_discount_amount"), s.get("best_discount_pct")
                if b_amt is not None and b_pct is not None:
                    cls = "discount-strong" if b_pct <= -10 else ("discount-mild" if b_pct < 0 else "discount-premium")
                    arrow = "▼" if b_amt < 0 else "▲"
                    b_str = f'<span class="{cls}">{arrow} {fmt_delta_amount(b_amt)} ({b_pct:+.1f}%)</span>'
                else:
                    b_str = "-"
                r_str = f"{s['avg_min_bid_rate']:.1f}%" if s.get("avg_min_bid_rate") is not None else "-"
                lines.append(
                    f"| [{fmt_date_ko(s.get('date'))}](../auctions/{sw}.md) "
                    f"| {s.get('window_scope') or '주간 1주 변화'} "
                    f"| **{s.get('active_count') or 0}건**{count_delta_badge(s.get('delta_active'))} "
                    f"| {s.get('pending_count') or 0}건{count_delta_badge(s.get('delta_pending'))} "
                    f"| +{s.get('week_new_cases') or 0} / 유찰 {s.get('week_failed_events') or 0} / 낙찰 {s.get('week_sold_events') or 0} "
                    f"| {mb_range} "
                    f"| {b_str} "
                    f"| {r_str} |"
                )
            lines.append("")

        if complex_events:
            lines.extend([
                "### 사건 진행 이력 (유찰 · 변경 · 낙찰 타임라인)",
                "",
                "| 조사일 | 사건번호 | 상태 | 최저매각가 (율) | 당시 비교 호가 | 호가 대비 괴리 | 메모 |",
                "| :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
            ])
            for ev in reversed(complex_events):
                ev_rate = f" ({ev['min_bid_rate']}%)" if ev.get("min_bid_rate") is not None else ""
                ev_price = ev.get("winning_price") or ev.get("min_bid_price")
                ev_date_cell = (
                    f"[{fmt_date_ko(ev.get('date'))}](../auctions/{ev['week']}.md)"
                    if ev.get("week")
                    else fmt_date_ko(ev.get("date"))
                )
                lines.append(
                    f"| {ev_date_cell} "
                    f"| `{ev.get('case_no') or '-'}` "
                    f"| {auction_status_badge(ev.get('status'), ev.get('fail_count'))} "
                    f"| {fmt_eok_compact(ev.get('min_bid_price'))}{ev_rate} "
                    f"| {fmt_eok_compact(ev.get('comp_asking_price'))} "
                    f"| {discount_badge(ev_price, ev.get('comp_asking_price'))} "
                    f"| {ev.get('note') or '-'} |"
                )
            lines.append("")

        if c_sold:
            lines.extend([
                "### 최근 매각(낙찰) 이력",
                "",
                "| 사건번호 | 동·호수 (전용㎡) | 감정가 | 낙찰가 (낙찰가율) | 당시 동일조건 호가 | 호가 대비 괴리 | 매각기일 |",
                "| :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
            ])
            for sc in sorted(c_sold, key=lambda x: x.get("auction_date") or "", reverse=True):
                cp, _ = resolve_comp_price(sc, latest_weekly_map)
                excl = f"{sc['exclusive_m2']:.2f}㎡" if sc.get("exclusive_m2") is not None else "-"
                wr = f" ({sc['winning_rate']}%)" if sc.get("winning_rate") is not None else ""
                lines.append(
                    f"| `{sc['case_no']}` "
                    f"| {sc.get('dong_ho') or '-'} ({excl}) "
                    f"| {fmt_eok_compact(sc.get('appraisal_price'))} "
                    f"| **{fmt_eok_compact(sc.get('winning_price'))}**{wr} "
                    f"| {fmt_eok_compact(cp)} "
                    f"| {discount_badge(sc.get('winning_price'), cp)} "
                    f"| {sc.get('auction_date') or '-'} |"
                )
            lines.append("")

    # Merge optional qualitative notes
    note_path = NOTES_DIR / f"{c['id']}.md"
    if note_path.exists():
        note_content = note_path.read_text(encoding="utf-8").strip()
        if note_content:
            lines.extend(["## 단지 메모", "", note_content, ""])

    return "\n".join(lines)


def update_mkdocs_nav(
    complexes: list[dict[str, Any]],
    weeks: list[str],
    week_date_map: dict[str, str],
    snap_weeks: list[str],
    snap_date_map: dict[str, str],
) -> None:
    content = MKDOCS_PATH.read_text(encoding="utf-8")
    if NAV_START not in content or NAV_END not in content:
        raise RuntimeError("Missing AUTO-GENERATED NAV markers in mkdocs.yml")

    nav_lines = [
        NAV_START,
        "nav:",
        "  - 전체 요약: index.md",
        "  - 전체 지도: map.md",
        "  - 주간 시세:",
    ]
    for w in reversed(weeks):
        label = fmt_date_ko(week_date_map.get(w)) if week_date_map.get(w) else w
        nav_lines.append(f"      - {label}: weekly/{w}.md")

    nav_lines.append("  - 주간 경매:")
    nav_lines.append("      - 전체 경매 추이: auctions/index.md")
    for sw in reversed(snap_weeks):
        slabel = fmt_date_ko(snap_date_map.get(sw)) if snap_date_map.get(sw) else sw
        nav_lines.append(f"      - {slabel}: auctions/{sw}.md")

    nav_lines.append("  - 단지별 추이:")
    by_region: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in complexes:
        by_region[c["region"]].append(c)

    for region, items in by_region.items():
        nav_lines.append(f"      - {region}:")
        for c in items:
            nav_lines.append(f"          - {c['name']}: complexes/{c['id']}.md")

    nav_lines.extend([
        "  - 조사 방법:",
        "      - methodology/index.md",
        "      - 단지 추가 절차: methodology/complex-onboarding.md",
        "      - 지표 및 데이터 정의: methodology/metrics-definition.md",
        "      - 주간 업데이트 체크리스트: methodology/weekly-checklist.md",
        NAV_END,
    ])

    replacement = "\n".join(nav_lines)
    pattern = re.compile(
        re.escape(NAV_START) + r".*?" + re.escape(NAV_END),
        flags=re.DOTALL,
    )
    updated = pattern.sub(replacement, content, count=1)
    MKDOCS_PATH.write_text(updated, encoding="utf-8")


def load_env_var(name: str) -> str:
    """Load an environment variable from os.environ or fallback to local .env."""
    val = os.environ.get(name, "").strip()
    if val:
        return val
    if not ENV_PATH.exists():
        return ""
    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == name:
            return v.strip().strip('"').strip("'")
    return ""


def build_full_map_page(
    complexes: list[dict[str, Any]],
    latest_date: str,
) -> str:
    """Generate dedicated full-width interactive Naver Map page (docs/map.md)."""
    total_cnt = sum(1 for c in complexes if c.get("lat") is not None and c.get("lng") is not None)
    return "\n".join(
        [
            "---",
            "hide:",
            "  - navigation",
            "  - toc",
            "---",
            "",
            "# 전체 단지 지도",
            "",
            f"추적 중인 **{total_cnt}개 단지**의 위치와 최신 대표 평형 최저 호가({fmt_date_ko(latest_date)} 기준)를 넓은 화면에서 한눈에 비교합니다. 마커나 우측 목록을 클릭하면 시세 요약과 상세 추이 페이지로 이동할 수 있습니다.",
            "",
            '<div id="full-naver-map-app" class="fmap-app">',
            '  <div class="fmap-loading">네이버 전체 지도를 불러오는 중...</div>',
            "</div>",
            "",
        ]
    )


def write_map_assets(
    complexes: list[dict[str, Any]],
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
    auctions_by_complex: dict[str, list[dict[str, Any]]],
) -> None:
    """Generate Naver Map config (gitignored) and public complex coordinate/price dataset."""
    JS_ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    naver_key = load_env_var("NAVER_MAP_CLIENT_ID")
    config_js = (
        "// Auto-generated by scripts/build_docs.py (gitignored)\n"
        f"window.BUNDANG_NAVER_MAP_KEY = {json.dumps(naver_key)};\n"
    )
    (JS_ASSETS_DIR / "naver_map_config.js").write_text(config_js, encoding="utf-8")

    items: list[dict[str, Any]] = []
    for idx, c in enumerate(complexes):
        lat = c.get("lat")
        lng = c.get("lng")
        if lat is None or lng is None:
            continue
        tracked = c.get("tracked_areas", [])
        primary = next((a for a in tracked if a.get("is_primary")), tracked[0] if tracked else None)
        area_type = str(primary["area_type"]) if primary else ""
        latest = latest_weekly_map.get((c["id"], area_type), {})
        sale_min = latest.get("sale_min_normal")
        jeonse_min = latest.get("jeonse_min_normal")
        c_auctions = auctions_by_complex.get(c["id"], [])
        active_auc = sum(1 for a in c_auctions if is_active_case(a))
        pending_auc = sum(1 for a in c_auctions if is_pending_case(a))
        items.append(
            {
                "id": c["id"],
                "name": c["name"],
                "region": c["region"],
                "sub_region": c.get("sub_region") or "",
                "region_slug": region_slug(c["region"]),
                "color": region_color(c["region"], idx),
                "lat": float(lat),
                "lng": float(lng),
                "area_type": area_type,
                "sale_min_normal": sale_min,
                "jeonse_min_normal": jeonse_min,
                "price_compact": fmt_eok_compact(sale_min),
                "jeonse_compact": fmt_eok_compact(jeonse_min),
                "naver_url": c.get("naver_url") or "",
                "address": c.get("address") or "",
                "households": c.get("households") or 0,
                "completion_date": str(c.get("completion_date") or ""),
                "active_auctions": active_auc,
                "pending_auctions": pending_auc,
            }
        )

    data_js = (
        "// Auto-generated by scripts/build_docs.py — do not edit manually\n"
        f"window.BUNDANG_COMPLEX_MAP_DATA = {json.dumps(items, ensure_ascii=False, indent=2)};\n"
    )
    (JS_ASSETS_DIR / "complex_map_data.js").write_text(data_js, encoding="utf-8")


def main() -> int:
    complexes = load_complexes()
    weeks, by_week = load_weekly_data()
    if not weeks:
        raise RuntimeError("No weekly CSV files found in data/weekly/")

    auction_cases = load_auction_cases()
    auction_events = load_auction_events()
    snap_weeks, snaps_by_week = load_auction_snapshots()

    WEEKLY_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    COMPLEX_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    AUCTION_DOCS_DIR.mkdir(parents=True, exist_ok=True)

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

    # 1. Overview (docs/index.md)
    overview_md = build_overview(complexes, weeks, by_week, history_by_key, auction_cases)
    (DOCS_DIR / "index.md").write_text(overview_md + "\n", encoding="utf-8")

    # 2. Weekly price summary archives (docs/weekly/*.md)
    for idx, w in enumerate(weeks):
        prev_w = weeks[idx - 1] if idx > 0 else None
        weekly_md = build_weekly_report(
            w,
            prev_w,
            complexes,
            by_week[w],
            by_week[prev_w] if prev_w else None,
        )
        (WEEKLY_DOCS_DIR / f"{w}.md").write_text(weekly_md + "\n", encoding="utf-8")

    # 3. Auctions dashboard (docs/auctions/index.md) + per-week auction reports (docs/auctions/YYYY-Www.md)
    auctions_md = build_auctions_page(
        complexes,
        latest_weekly_map,
        auction_cases,
        auction_events,
        snap_weeks,
        snaps_by_week,
    )
    (AUCTION_DOCS_DIR / "index.md").write_text(auctions_md + "\n", encoding="utf-8")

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
        )
        (AUCTION_DOCS_DIR / f"{sw}.md").write_text(wk_auc_md + "\n", encoding="utf-8")

    # 4. Complex detail pages (docs/complexes/*.md)
    for c in complexes:
        area_hist: dict[str, list[dict[str, Any]]] = {}
        for area_cfg in c.get("tracked_areas", []):
            area = str(area_cfg["area_type"])
            area_hist[area] = history_by_key.get((c["id"], area), [])
        complex_md = build_complex_page(
            c,
            area_hist,
            latest_weekly_map,
            auctions_by_complex.get(c["id"], []),
            events_by_complex.get(c["id"], []),
            snaps_by_complex.get(c["id"], []),
        )
        (COMPLEX_DOCS_DIR / f"{c['id']}.md").write_text(complex_md + "\n", encoding="utf-8")

    # 5. Generate interactive Naver Map page (docs/map.md) and JS assets
    latest_date = by_week[weeks[-1]][0]["date"] if by_week[weeks[-1]] else weeks[-1]
    full_map_md = build_full_map_page(complexes, latest_date)
    (DOCS_DIR / "map.md").write_text(full_map_md + "\n", encoding="utf-8")
    write_map_assets(complexes, latest_weekly_map, auctions_by_complex)

    # 6. Update mkdocs.yml nav
    week_date_map = {w: (by_week[w][0]["date"] if by_week[w] else w) for w in weeks}
    snap_date_map = {sw: (snaps_by_week[sw][0].get("date") if snaps_by_week[sw] else sw) for sw in snap_weeks}
    update_mkdocs_nav(complexes, weeks, week_date_map, snap_weeks, snap_date_map)

    print(
        f"Built docs successfully: 1 overview, {len(weeks)} weekly report(s), 1 auction overview + {len(snap_weeks)} weekly auction report(s), {len(complexes)} complex page(s)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
