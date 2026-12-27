"""Shared constants, formatters, badges, and data loaders for Bundang Estate."""

from __future__ import annotations

import csv
import datetime as dt
import html
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]
PYEONG_M2 = 3.305785

ROOT = Path(__file__).resolve().parent.parent.parent
ENV_PATH = ROOT / ".env"
DEFAULTS_PATH = ROOT / "config" / "defaults.yaml"
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"
TRANSACTIONS_PATH = ROOT / "data" / "transactions" / "apt_trades.csv"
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


def fmt_date_ko(date_str: str | None) -> str:
    """Format 'YYYY-MM-DD' as '2026년 12월 27일 (일)'."""
    if not date_str or date_str == "-":
        return "-"
    try:
        d = dt.date.fromisoformat(date_str.strip()[:10])
        return f"{d.year}년 {d.month}월 {d.day}일 ({WEEKDAY_KO[d.weekday()]})"
    except ValueError:
        return date_str


def fmt_date_short(date_str: str | None) -> str:
    """Format 'YYYY-MM-DD' for compact chart axes as '2026.12.27 (일)'."""
    if not date_str or date_str == "-":
        return "-"
    try:
        d = dt.date.fromisoformat(date_str.strip()[:10])
        return f"{d.year}.{d.month:02d}.{d.day:02d} ({WEEKDAY_KO[d.weekday()]})"
    except ValueError:
        return date_str


def week_representative_date(rows: list[dict[str, Any]], fallback: str = "-") -> str:
    """Return a single unified representative date (latest date) for all rows in a week."""
    dates = [(r.get("date") or "").strip() for r in rows if (r.get("date") or "").strip()]
    return max(dates) if dates else fallback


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


def fmt_pyeong_price(manwon: int | None, exclusive_m2: float | None) -> str:
    """Format exclusive-area price per pyeong as sortable '6,120만'."""
    if manwon is None or not exclusive_m2 or exclusive_m2 <= 0:
        return "-"
    pyeong = exclusive_m2 / PYEONG_M2
    per_pyeong = round(manwon / pyeong)
    return f"{per_pyeong:,}만"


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
    """Return (diff_manwon, pct) comparing price vs reference price."""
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


def trade_gap_badge(asking: int | None, last_trade: int | None) -> str:
    """Show asking price vs latest actual trade gap (negative = cheaper than last trade)."""
    diff, pct = calc_discount(asking, last_trade)
    if diff is None or pct is None:
        return '<span class="delta-flat">-</span>'
    if pct <= -5.0:
        cls = "discount-strong"
    elif pct < 0.0:
        cls = "discount-mild"
    elif pct > 0.0:
        cls = "discount-premium"
    else:
        return '<span class="delta-flat">0.0%</span>'
    arrow = "▼" if pct < 0 else "▲"
    sign = "" if pct < 0 else "+"
    title = html.escape(f"호가 {fmt_eok_compact(asking)} vs 최근 실거래 {fmt_eok_compact(last_trade)} ({fmt_delta_amount(diff)})")
    return f'<span class="{cls}" title="{title}">{arrow} {sign}{pct:.1f}%</span>'


def clip_note(text: str | None, max_len: int = 36) -> str:
    """Truncate long notes in wide weekly tables while preserving full text on hover."""
    raw = (text or "").strip()
    if not raw or raw == "-":
        return "-"
    # Avoid breaking Markdown table pipes
    safe_raw = raw.replace("|", "·")
    if len(safe_raw) <= max_len:
        return html.escape(safe_raw)
    short = html.escape(safe_raw[:max_len].rstrip())
    full = html.escape(safe_raw)
    return f'<span class="note-clip" title="{full}">{short}…</span>'


def listing_detail_badges(row: dict[str, Any], prefix: str) -> str:
    """Render concise dong/floor/tenant/move-in badges for lowest listing KPI cards."""
    dong = (row.get(f"{prefix}_dong") or "").strip()
    floor = (row.get(f"{prefix}_floor") or "").strip()
    tenant = (row.get(f"{prefix}_tenant") or "").strip()
    move_in = (row.get(f"{prefix}_move_in") or "").strip()
    note = (row.get(f"{prefix}_note") or "").strip()

    parts: list[str] = []
    loc_bits = [b for b in (dong, floor) if b]
    if loc_bits:
        loc_txt = " ".join(loc_bits)
        tip = f' title="{html.escape(note)}"' if note else ""
        parts.append(f'<span class="listing-loc"{tip}>{html.escape(loc_txt)}</span>')

    if tenant:
        parts.append(
            f'<span class="listing-badge listing-badge--tenant" title="{html.escape(tenant)}">세안고</span>'
        )
    if move_in:
        m = re.search(r"(20\d{2})[-./](\d{2})", move_in)
        short_mi = f"입주 {m.group(1)[2:]}.{m.group(2)}+" if m else "입주 6개월+"
        parts.append(
            f'<span class="listing-badge listing-badge--movein" title="{html.escape(move_in)}">{short_mi}</span>'
        )
    elif dong and not tenant:
        # Normal/special listing exists with no tenant/late-move-in flag recorded
        if note and any(k in note for k in ("즉시입주", "정상입주", "빠른입주", "하시입주", "입주협의", "입주가능")):
            parts.append('<span class="listing-badge listing-badge--livein">실입주</span>')

    return f'<div class="listing-meta">{" ".join(parts)}</div>' if parts else ""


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


def load_trade_filter_config() -> tuple[bool, float]:
    """Read trade outlier exclusion settings from config/defaults.yaml."""
    if not DEFAULTS_PATH.exists():
        return True, 20.0
    data = yaml.safe_load(DEFAULTS_PATH.read_text(encoding="utf-8")) or {}
    tf = data.get("trade_filtering") or {}
    exclude = bool(
        tf.get(
            "exclude_trade_outliers_in_pages",
            tf.get("exclude_direct_deal_outliers_in_pages", True),
        )
    )
    threshold = float(tf.get("outlier_deviation_pct", 20.0))
    return exclude, threshold


def load_auction_policy() -> int:
    """Return sold_comp_asking_max_months from config/defaults.yaml (default: 2)."""
    if not DEFAULTS_PATH.exists():
        return 2
    data = yaml.safe_load(DEFAULTS_PATH.read_text(encoding="utf-8")) or {}
    auc = data.get("auctions") or {}
    return int(auc.get("sold_comp_asking_max_months", 2))


def subtract_months(d: dt.date, months: int) -> dt.date:
    """Subtract calendar months from a date, clamping day to month end."""
    total = d.year * 12 + (d.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    # Find last valid day in target month
    if month == 12:
        next_first = dt.date(year + 1, 1, 1)
    else:
        next_first = dt.date(year, month + 1, 1)
    last_day = (next_first - dt.timedelta(days=1)).day
    return dt.date(year, month, min(d.day, last_day))


def is_sold_within_comp_window(
    auction_date: str | None,
    ref_date: str | None,
    max_months: int = 2,
) -> bool:
    """Return True if auction_date is within max_months (default 2) before ref_date."""
    if not auction_date or auction_date == "-" or not ref_date or ref_date == "-":
        return False
    try:
        sold_d = dt.date.fromisoformat(auction_date.strip()[:10])
        ref_d = dt.date.fromisoformat(ref_date.strip()[:10])
    except ValueError:
        return False
    cutoff = subtract_months(ref_d, max_months)
    return sold_d >= cutoff


def is_trade_outlier(
    amount: int | None,
    reference_price: int | None,
    threshold_pct: float = 20.0,
) -> bool:
    """Return True if a trade price deviates from reference_price by >= threshold_pct (any deal type)."""
    if amount is None or reference_price is None or reference_price <= 0:
        return False
    dev_pct = abs(amount / reference_price - 1.0) * 100.0
    return dev_pct >= threshold_pct


def filter_display_trades(
    trades: list[dict[str, Any]],
    fallback_ref_price: int | None = None,
    exclude_outliers: bool = True,
    threshold_pct: float = 20.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split trades into (display_trades, excluded_outliers) for GitHub Pages (all deal types)."""
    if not exclude_outliers or not trades:
        return list(trades), []

    all_prices = [t["deal_amount"] for t in trades if t.get("deal_amount") is not None]
    ref_price = int(statistics.median(all_prices)) if len(all_prices) >= 3 else fallback_ref_price

    display: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for t in trades:
        if is_trade_outlier(t.get("deal_amount"), ref_price, threshold_pct):
            excluded.append(t)
        else:
            display.append(t)
    return display, excluded


def sanitize_weekly_rows_for_pages(
    by_week: dict[str, list[dict[str, Any]]],
    display_trades_by_key: dict[tuple[str, str], list[dict[str, Any]]],
    excluded_trades_by_key: dict[tuple[str, str], list[dict[str, Any]]],
    exclude_outliers: bool = True,
    threshold_pct: float = 20.0,
) -> dict[str, list[dict[str, Any]]]:
    """Return display copies of weekly rows with outlier last_trade_* excluded for Pages (all deal types)."""
    if not exclude_outliers:
        return by_week

    sanitized: dict[str, list[dict[str, Any]]] = {}
    for w, rows in by_week.items():
        new_rows: list[dict[str, Any]] = []
        for r in rows:
            nr = dict(r)
            lt_price = nr.get("last_trade_price")
            if lt_price is not None:
                key = (nr["complex_id"], nr["area_type"])
                excl_set = {
                    (t.get("deal_date"), t.get("deal_amount"))
                    for t in excluded_trades_by_key.get(key, [])
                }
                is_matched_excluded = (nr.get("last_trade_date"), lt_price) in excl_set

                disp_prices = [
                    t["deal_amount"]
                    for t in display_trades_by_key.get(key, [])
                    if t.get("deal_amount") is not None
                ]
                ref_p = (
                    int(statistics.median(disp_prices))
                    if len(disp_prices) >= 3
                    else (nr.get("kb_price") or effective_sale_min(nr))
                )
                is_price_outlier = is_trade_outlier(lt_price, ref_p, threshold_pct)

                if is_matched_excluded or is_price_outlier:
                    w_date = (nr.get("date") or "").strip()
                    candidates = [
                        t
                        for t in display_trades_by_key.get(key, [])
                        if not w_date or (t.get("deal_date") or "") <= w_date
                    ]
                    if candidates:
                        fb = candidates[0]
                        nr["last_trade_price"] = fb["deal_amount"]
                        nr["last_trade_date"] = fb.get("deal_date") or ""
                        nr["last_trade_floor"] = str(fb.get("floor") or "")
                        nr["last_trade_type"] = "매매"
                    else:
                        nr["last_trade_price"] = None
                        nr["last_trade_date"] = ""
                        nr["last_trade_floor"] = ""
                        nr["last_trade_type"] = ""
            new_rows.append(nr)
        sanitized[w] = new_rows
    return sanitized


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


def load_apt_trades() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Load MOLIT 6-month actual trades indexed by (complex_id, area_type), newest first."""
    by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    if not TRANSACTIONS_PATH.exists():
        return by_key
    with TRANSACTIONS_PATH.open("r", encoding="utf-8", newline="") as f:
        for raw in csv.DictReader(f):
            row: dict[str, Any] = {k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
            cid = row.get("complex_id") or ""
            area = row.get("area_type") or ""
            if not cid or not area:
                continue
            row["deal_amount"] = parse_opt_int(row.get("deal_amount"))
            row["exclu_use_ar"] = parse_opt_float(row.get("exclu_use_ar"))
            by_key[(cid, area)].append(row)
    for k in by_key:
        by_key[k].sort(key=lambda r: (r.get("deal_date") or "", r.get("deal_amount") or 0), reverse=True)
    return by_key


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
