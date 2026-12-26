#!/usr/bin/env python3
"""Generate MkDocs Markdown reports, Chart.js configs, and navigation from config/ and data/."""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"
NOTES_DIR = ROOT / "notes"
DOCS_DIR = ROOT / "docs"
WEEKLY_DOCS_DIR = DOCS_DIR / "weekly"
COMPLEX_DOCS_DIR = DOCS_DIR / "complexes"
MKDOCS_PATH = ROOT / "mkdocs.yml"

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
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    primaries = primary_area_map(complexes)
    latest_week = weeks[-1]
    prev_week = weeks[-2] if len(weeks) >= 2 else None
    all_latest_rows = by_week[latest_week]
    latest_rows = filter_primary_rows(all_latest_rows, primaries)
    prev_rows = filter_primary_rows(by_week[prev_week], primaries) if prev_week else []
    prev_map = {(r["complex_id"], r["area_type"]): r for r in prev_rows}
    latest_date = latest_rows[0]["date"] if latest_rows else "-"

    changed_items: list[tuple[dict[str, Any], dict[str, Any], list[tuple[str, int, int]]]] = []
    normal_prices = [v for r in latest_rows if (v := effective_sale_min(r)) is not None]
    avg_sale = round(sum(normal_prices) / len(normal_prices)) if normal_prices else None

    for r in latest_rows:
        prev_r = prev_map.get((r["complex_id"], r["area_type"]))
        changes = row_has_price_change(r, prev_r)
        if changes:
            changed_items.append((complex_map[r["complex_id"]], r, changes))

    lines: list[str] = [
        "# 전체 시세 요약",
        "",
        f"최신 기준 주차: **`{latest_week}`** ({latest_date}) · [이번 주 주간 요약본 보기](weekly/{latest_week}.md)",
        "",
        "> 전체 요약 및 주간 요약에는 **각 단지의 대표 평형 1개**만 표시됩니다. 단지명을 클릭하면 추적 중인 모든 평형의 상세 추이를 확인할 수 있습니다.",
        "",
        '<div class="kpi-grid kpi-grid-4">',
        f'  <div class="kpi-card"><div class="kpi-label">최신 기준 주차</div><div class="kpi-value">{latest_week}</div><div class="kpi-sub">{latest_date}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">추적 단지 / 총 평형</div><div class="kpi-value">{len(complexes)}개 / {len(all_latest_rows)}개</div><div class="kpi-sub">요약표는 대표 평형 기준</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">전주 대비 가격 변동</div><div class="kpi-value">{len(changed_items)}건</div><div class="kpi-sub">{"대표 평형 · 직전 주차 대비" if prev_week else "초기 기준 주차"}</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">대표 평형 평균 최저 호가</div><div class="kpi-value">{fmt_eok_compact(avg_sale)}</div><div class="kpi-sub">일반 매물 기준</div></div>',
        "</div>",
        "",
        "## 이번 주 가격 변동 하이라이트 (대표 평형)",
        "",
    ]

    if not prev_week:
        lines.extend([
            "!!! info \"초기 기준 주차 안내\"",
            f"    현재 `{latest_week}`는 첫 번째 기록 주차입니다. 다음 주차 데이터가 추가되면 전주 대비 호가·KB시세·실거래가 변동 항목이 자동으로 하이라이트되고 여기에 정리됩니다.",
            "",
        ])
    elif not changed_items:
        lines.extend([
            f"`{prev_week}` 대비 주요 가격 지표(호가·KB시세·실거래가)에 변동이 발생한 단지가 없습니다.",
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
        "| 권역 | 단지명 | 대표 평형 | 매매 일반 최저 | 전주 대비 | 저층·특수 최저 | 전세 일반 최저 | KB시세 | 최근 실거래 | 매물(매/전) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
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
            f"| {s_cnt} / {j_cnt} |"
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
                    "text": f"단지별 현재 가격 비교 ({latest_week}, 단위: 억원)",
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
        "data": {"labels": weeks, "datasets": region_datasets},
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

    changed_by_region: dict[str, list[tuple[dict[str, Any], dict[str, Any], list[tuple[str, int, int]]]]] = defaultdict(list)
    for r in primary_rows:
        c = complex_map[r["complex_id"]]
        prev_r = prev_map.get((r["complex_id"], r["area_type"]))
        changes = row_has_price_change(r, prev_r)
        if changes:
            changed_by_region[c["region"]].append((c, r, changes))

    lines = [
        f"# 주간 요약 리포트 — {week}",
        "",
        f"- **조사 기준일**: `{week_date}`",
        f"- **비교 기준 주차**: `{prev_week}`" if prev_week else "- **비교 기준 주차**: 없음 (초기 기준 주차)",
        f"- **표시 기준**: 단지별 대표 평형 ({len(primary_rows)}개 단지 · 전체 추적 평형 {len(rows)}개)",
        "",
        "## 1. 가격 변동 하이라이트 (대표 평형)",
        "",
    ]

    if not prev_week:
        lines.extend([
            "!!! info \"초기 기준 주차\"",
            "    이 주차는 최초 기준 스냅샷입니다. 다음 주차부터 변동 단지가 권역별로 자동 집계됩니다.",
            "",
        ])
    elif not changed_by_region:
        lines.extend([
            f"직전 주차(`{prev_week}`) 대비 주요 가격 지표 변동 단지가 없습니다.",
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


def build_complex_page(
    c: dict[str, Any],
    history_by_area: dict[str, list[dict[str, Any]]],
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
            f'  <div class="kpi-card"><div class="kpi-label">매매 일반 최저가 ({latest["week"]})</div><div class="kpi-value">{fmt_eok_korean(latest["sale_min_normal"])}</div><div class="kpi-sub">{delta_badge(latest["sale_min_normal"], prev["sale_min_normal"] if prev else None)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">매매 저층·특수 최저가</div><div class="kpi-value">{fmt_eok_korean(latest["sale_min_special"])}</div><div class="kpi-sub">{delta_badge(latest["sale_min_special"], prev["sale_min_special"] if prev else None)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">전세 일반 최저가</div><div class="kpi-value">{fmt_eok_korean(latest["jeonse_min_normal"])}</div><div class="kpi-sub">{j_ratio or "-"}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">KB시세 (매매)</div><div class="kpi-value">{fmt_eok_korean(latest["kb_price"])}</div><div class="kpi-sub">{delta_badge(latest["kb_price"], prev["kb_price"] if prev else None)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">최근 실거래가</div><div class="kpi-value">{fmt_eok_korean(latest["last_trade_price"])}</div><div class="kpi-sub">{lt_sub}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">매물 수 (매매 / 전세)</div><div class="kpi-value">{"-" if latest["sale_count"] is None else latest["sale_count"]} / {"-" if latest["jeonse_count"] is None else latest["jeonse_count"]}</div><div class="kpi-sub">동일매물 묶기 기준</div></div>',
            "</div>",
            "",
        ])

        # Chart 1: Sale price trend (left axis) + Sale listing count (right axis, translucent bars)
        week_labels = [r["week"] for r in hist]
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
            "| 주차 | 조사일 | 매매 일반 최저 | 전주 대비 | 저층·특수 최저 | KB시세 | 최근 실거래 | 매매 매물 수 | 메모 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for i in range(len(hist) - 1, -1, -1):
            r = hist[i]
            pr = hist[i - 1] if i > 0 else None
            s_cnt = "-" if r["sale_count"] is None else f"{r['sale_count']}건"
            lt_txt = fmt_eok_compact(r["last_trade_price"])
            if r["last_trade_price"] is not None and r.get("last_trade_date"):
                lt_txt = f"{lt_txt} ({r['last_trade_date'][2:]})"

            lines.append(
                f"| [{r['week']}](../weekly/{r['week']}.md) "
                f"| {r['date']} "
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
                "| 주차 | 조사일 | 전세 일반 최저 | 전주 대비 | 전세 저층·특수 최저 | KB 전세시세 | 전세가율 | 전세 매물 수 |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for i in range(len(hist) - 1, -1, -1):
                r = hist[i]
                pr = hist[i - 1] if i > 0 else None
                j_cnt = "-" if r["jeonse_count"] is None else f"{r['jeonse_count']}건"
                ratio_txt = "-"
                if r["jeonse_min_normal"] and r["sale_min_normal"]:
                    ratio_txt = f"{r['jeonse_min_normal'] / r['sale_min_normal'] * 100:.1f}%"
                lines.append(
                    f"| [{r['week']}](../weekly/{r['week']}.md) "
                    f"| {r['date']} "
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

    # Merge optional qualitative notes
    note_path = NOTES_DIR / f"{c['id']}.md"
    if note_path.exists():
        note_content = note_path.read_text(encoding="utf-8").strip()
        if note_content:
            lines.extend(["## 단지 메모", "", note_content, ""])

    return "\n".join(lines)


def update_mkdocs_nav(complexes: list[dict[str, Any]], weeks: list[str]) -> None:
    content = MKDOCS_PATH.read_text(encoding="utf-8")
    if NAV_START not in content or NAV_END not in content:
        raise RuntimeError("Missing AUTO-GENERATED NAV markers in mkdocs.yml")

    nav_lines = [
        NAV_START,
        "nav:",
        "  - 전체 요약: index.md",
        "  - 주간 요약:",
    ]
    for w in reversed(weeks):
        nav_lines.append(f"      - {w}: weekly/{w}.md")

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


def main() -> int:
    complexes = load_complexes()
    weeks, by_week = load_weekly_data()
    if not weeks:
        raise RuntimeError("No weekly CSV files found in data/weekly/")

    WEEKLY_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    COMPLEX_DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # Index history per (complex_id, area_type)
    history_by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for w in weeks:
        for r in by_week[w]:
            history_by_key[(r["complex_id"], r["area_type"])].append(r)

    # 1. Overview (docs/index.md)
    overview_md = build_overview(complexes, weeks, by_week, history_by_key)
    (DOCS_DIR / "index.md").write_text(overview_md + "\n", encoding="utf-8")

    # 2. Weekly summary archives (docs/weekly/*.md)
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

    # 3. Complex detail pages (docs/complexes/*.md)
    for c in complexes:
        area_hist: dict[str, list[dict[str, Any]]] = {}
        for area_cfg in c.get("tracked_areas", []):
            area = str(area_cfg["area_type"])
            area_hist[area] = history_by_key.get((c["id"], area), [])
        complex_md = build_complex_page(c, area_hist)
        (COMPLEX_DOCS_DIR / f"{c['id']}.md").write_text(complex_md + "\n", encoding="utf-8")

    # 4. Update mkdocs.yml nav
    update_mkdocs_nav(complexes, weeks)

    print(
        f"Built docs successfully: 1 overview, {len(weeks)} weekly report(s), {len(complexes)} complex page(s)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
