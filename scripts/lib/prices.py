"""Overview, weekly price report, and complex detail page builders."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from lib.auctions import render_case_detail_card
from lib.common import (
    NOTES_DIR,
    WEEKLY_NOTES_DIR,
    auction_status_badge,
    calc_discount,
    chart_block,
    clip_note,
    count_delta_badge,
    delta_badge,
    discount_badge,
    effective_sale_min,
    filter_primary_rows,
    fmt_date_ko,
    fmt_date_short,
    fmt_delta_amount,
    fmt_eok_compact,
    fmt_eok_korean,
    fmt_pyeong_price,
    is_active_case,
    is_pending_case,
    is_sold_case,
    is_sold_within_comp_window,
    listing_detail_badges,
    maybe_highlight,
    primary_area_map,
    region_badge,
    region_color,
    region_slug,
    resolve_comp_price,
    row_has_price_change,
    to_eok_float,
    trade_gap_badge,
    week_representative_date,
)


def _primary_area_cfg_map(complexes: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for c in complexes:
        tracked = c.get("tracked_areas", [])
        primary = next((a for a in tracked if a.get("is_primary") is True), tracked[0] if tracked else None)
        if primary:
            result[c["id"]] = primary
    return result


def build_overview(
    complexes: list[dict[str, Any]],
    weeks: list[str],
    by_week: dict[str, list[dict[str, Any]]],
    week_date_map: dict[str, str],
    auction_cases: list[dict[str, Any]],
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    primaries = primary_area_map(complexes)
    primary_cfg_map = _primary_area_cfg_map(complexes)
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

    latest_date = week_date_map[latest_week]
    prev_date = week_date_map[prev_week] if prev_week else None
    latest_date_ko = fmt_date_ko(latest_date)
    prev_date_ko = fmt_date_ko(prev_date) if prev_date else None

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
        f"최신 조사일: **{latest_date_ko}** · [전체 단지 지도](index.md) · [이번 주 주간 시세](weekly/{latest_week}.md) · [주간 경매 ({auction_link_label})](auctions/index.md)",
        "",
        "> 전체 요약 및 주간 요약에는 **각 단지의 대표 평형 1개**만 표시됩니다. 단지명을 클릭하면 추적 중인 모든 평형의 상세 추이와 6개월 실거래 이력을 확인할 수 있습니다.",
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
            '!!! info "초기 기준 조사 안내"',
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

    # Full sortable & filterable summary table
    lines.extend([
        "## 전체 단지 최신 현황 — 대표 평형 (컬럼 클릭 시 정렬)",
        "",
        '<div id="overview-table-filters" class="ovf-toolbar" aria-label="전체 단지 빠른 필터"></div>',
        "",
        "| 권역 | 단지명 | 대표 평형 | 매매 일반 최저 | 전주 대비 | 전용 평당가 | 저층·특수 | 전세 최저 | KB시세 | 최근 실거래 | 실거래 대비 | 매물(매/전) | 경매 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    for r in latest_rows:
        c = complex_map[r["complex_id"]]
        prev_r = prev_map.get((r["complex_id"], r["area_type"]))
        extra_cnt = len(c.get("tracked_areas", [])) - 1
        area_label = f"**{r['area_type']}**" + (f" (+{extra_cnt})" if extra_cnt > 0 else "")
        area_cfg = primary_cfg_map.get(c["id"], {})
        excl_m2 = area_cfg.get("exclusive_m2")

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

        pyeong_str = fmt_pyeong_price(effective_sale_min(r), excl_m2)
        gap_str = trade_gap_badge(s_norm, lt)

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
            count_lbl = f"진행 {len(c_auctions)} · 대기 {len(c_pending)}" if c_pending else f"진행 {len(c_auctions)}건"
            badge = (
                f" {discount_badge(best_pair[1], best_pair[2], compact=True)} (유찰{best_pair[3]})"
                if best_pair is not None
                else ""
            )
            auction_cell = f"[{count_lbl}](complexes/{c['id']}.md#auctions){badge}"
        elif c_pending:
            auction_cell = f'[대기 {len(c_pending)}건](complexes/{c["id"]}.md#auctions) <span class="auction-status auction-status--pending">감정중</span>'
        else:
            auction_cell = "-"

        lines.append(
            f"| {region_badge(c['region'])} "
            f"| [{c['name']}](complexes/{c['id']}.md) "
            f"| {area_label} "
            f"| {maybe_highlight(fmt_eok_compact(s_norm), s_norm, p_norm)} "
            f"| {delta_badge(s_norm, p_norm)} "
            f"| {pyeong_str} "
            f"| {maybe_highlight(fmt_eok_compact(s_spec), s_spec, p_spec)} "
            f"| {maybe_highlight(fmt_eok_compact(j_norm), j_norm, p_jnorm)} "
            f"| {maybe_highlight(fmt_eok_compact(kb), kb, p_kb)} "
            f"| {maybe_highlight(lt_txt, lt, p_lt)} "
            f"| {gap_str} "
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

    # Chart 2: Region average trend over weeks (kept as-is per user request)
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
    prev_date_ko: str | None,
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

        s1_clauses: list[str] = []
        if down_list:
            s1_clauses.append(f"{', '.join(down_list[:3])} 호가가 하향 조정됐습니다.")
        if up_list:
            s1_clauses.append(f"{', '.join(up_list[:3])} 호가가 상향됐습니다.")
        if supply_up_flat:
            s1_clauses.append(f"{', '.join(supply_up_flat[:3])}은 매물이 늘었으나 호가는 보합을 유지했습니다.")
        if not s1_clauses:
            s1_clauses.append(f"직전 조사({prev_date_ko or prev_week}) 대비 추적 평형의 매매 일반 최저 호가는 전반적으로 보합세입니다.")
        sentences.append(f"- **호가·매물**: {' '.join(s1_clauses)}")

        s2_parts: list[str] = []
        if trade_changes:
            s2_parts.append(f"실거래가 {', '.join(trade_changes[:3])} 갱신")
        if kb_changes:
            s2_parts.append(f"KB시세 {', '.join(kb_changes[:3])} 변동")
        if s2_parts:
            sentences.append(f"- **실거래·KB**: {' · '.join(s2_parts)}.")

    return sentences


def build_weekly_report(
    week: str,
    prev_week: str | None,
    complexes: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    prev_rows: list[dict[str, Any]] | None,
    week_date_map: dict[str, str],
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    primaries = primary_area_map(complexes)
    primary_rows = filter_primary_rows(rows, primaries)
    prev_primary_rows = filter_primary_rows(prev_rows, primaries) if prev_rows else []
    prev_map = {(r["complex_id"], r["area_type"]): r for r in prev_primary_rows}

    week_date = week_date_map[week]
    prev_date = week_date_map[prev_week] if prev_week else None
    week_date_ko = fmt_date_ko(week_date)
    prev_date_ko = fmt_date_ko(prev_date) if prev_date else None

    summary_lines = synthesize_weekly_summary(
        week, prev_week, complex_map, rows, prev_rows, prev_date_ko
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
            '!!! info "초기 기준 조사"',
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
                        f"| {clip_note(r.get('note'), 36)} |"
                    )
            lines.append("")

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
            "| 단지명 | 대표 평형 | 매매 일반 최저 | 전주 대비 | 저층·특수 | 전세 최저 | KB시세 | 최근 실거래 | 매물(매/전) | 비고 |",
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
                f"| {clip_note(r.get('note'), 36)} |"
            )
        lines.append("")

    return "\n".join(lines)


def _render_trades_history_section(
    trades: list[dict[str, Any]],
    excluded_outlier_count: int,
    current_asking: int | None,
) -> list[str]:
    """Render recent 6-month MOLIT actual trades summary & table (all trade outliers excluded)."""
    if not trades and excluded_outlier_count == 0:
        return []

    amounts = [t["deal_amount"] for t in trades if t.get("deal_amount") is not None]
    month_counts = Counter((t.get("deal_date") or "")[:7] for t in trades if t.get("deal_date"))
    month_chips = " · ".join(
        f"<code>{m[2:]}</code> {cnt}건"
        for m, cnt in sorted(month_counts.items(), reverse=True)
    )
    range_txt = (
        f"최저 <strong>{fmt_eok_compact(min(amounts))}</strong> ~ 최고 <strong>{fmt_eok_compact(max(amounts))}</strong>"
        if amounts
        else "-"
    )

    show_limit = 8
    shown = trades[:show_limit]
    footnotes: list[str] = []
    if len(trades) > show_limit:
        footnotes.append(f"총 {len(trades)}건 중 최근 {show_limit}건 표시")
    if excluded_outlier_count > 0:
        footnotes.append(f"이상치 {excluded_outlier_count}건 페이지 표시 제외(원본 `data/transactions/apt_trades.csv` 보관)")
    elif len(trades) > show_limit:
        footnotes.append("전체 원본: `data/transactions/apt_trades.csv`")

    out: list[str] = [
        f"#### 최근 6개월 국토부 실거래 내역 (총 {len(trades)}건)",
        "",
        f'<div class="trades-summary-bar"><span><strong>6개월 거래량</strong>: {month_chips or "-"}</span><span><strong>거래가 범위</strong>: {range_txt}</span></div>',
        "",
    ]
    if shown:
        out.extend([
            "| 계약일 | 실거래가 | 현재 호가 대비 | 전용㎡ | 층 | 거래유형 |",
            "| :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        for t in shown:
            amt = t.get("deal_amount")
            excl = f"{t['exclu_use_ar']:.2f}㎡" if t.get("exclu_use_ar") is not None else "-"
            flr = f"{t['floor']}층" if t.get("floor") else "-"
            gbn = t.get("dealing_gbn") or "중개거래"
            out.append(
                f"| {t.get('deal_date') or '-'} "
                f"| **{fmt_eok_compact(amt)}** ({fmt_eok_korean(amt)}) "
                f"| {trade_gap_badge(current_asking, amt)} "
                f"| {excl} "
                f"| {flr} "
                f"| {gbn} |"
            )
    if footnotes:
        out.extend(["", f"*({' · '.join(footnotes)})*"])
    out.append("")
    return out


def build_complex_page(
    c: dict[str, Any],
    history_by_area: dict[str, list[dict[str, Any]]],
    trades_by_area: dict[str, list[dict[str, Any]]],
    excluded_direct_by_area: dict[str, int],
    week_date_map: dict[str, str],
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
    complex_auctions: list[dict[str, Any]],
    complex_events: list[dict[str, Any]],
    complex_snaps: list[tuple[str, dict[str, Any]]],
    latest_date: str = "-",
    sold_comp_max_months: int = 2,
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
        latest_u_date = week_date_map.get(latest["week"], latest["date"])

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

        norm_badges = listing_detail_badges(latest, "sale_min_normal")
        spec_badges = listing_detail_badges(latest, "sale_min_special")
        pyeong_sub = fmt_pyeong_price(latest["sale_min_normal"], area_cfg.get("exclusive_m2"))
        norm_delta = delta_badge(latest["sale_min_normal"], prev["sale_min_normal"] if prev else None)
        norm_sub = f"{norm_delta}" + (f" · 전용 {pyeong_sub}/평" if pyeong_sub != "-" else "")

        lines.extend([
            '<div class="kpi-grid">',
            f'  <div class="kpi-card"><div class="kpi-label">매매 일반 최저가 ({fmt_date_short(latest_u_date)})</div><div class="kpi-value">{fmt_eok_korean(latest["sale_min_normal"])}</div><div class="kpi-sub">{norm_sub}</div>{norm_badges}</div>',
            f'  <div class="kpi-card"><div class="kpi-label">매매 저층·특수 최저가</div><div class="kpi-value">{fmt_eok_korean(latest["sale_min_special"])}</div><div class="kpi-sub">{delta_badge(latest["sale_min_special"], prev["sale_min_special"] if prev else None)}</div>{spec_badges}</div>',
            f'  <div class="kpi-card"><div class="kpi-label">전세 일반 최저가</div><div class="kpi-value">{fmt_eok_korean(latest["jeonse_min_normal"])}</div><div class="kpi-sub">{j_ratio or "-"}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">KB시세 (매매)</div><div class="kpi-value">{fmt_eok_korean(latest["kb_price"])}</div><div class="kpi-sub">{delta_badge(latest["kb_price"], prev["kb_price"] if prev else None)}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">최근 실거래가</div><div class="kpi-value">{fmt_eok_korean(latest["last_trade_price"])}</div><div class="kpi-sub">{lt_sub}</div></div>',
            f'  <div class="kpi-card"><div class="kpi-label">매물 수 (매매 / 전세)</div><div class="kpi-value">{"-" if latest["sale_count"] is None else latest["sale_count"]} / {"-" if latest["jeonse_count"] is None else latest["jeonse_count"]}</div><div class="kpi-sub">동일매물 묶기 기준</div></div>',
            "</div>",
            "",
        ])

        week_labels = [fmt_date_short(week_date_map.get(r["week"], r["date"])) for r in hist]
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
            u_date = week_date_map.get(r["week"], r["date"])
            s_cnt = "-" if r["sale_count"] is None else f"{r['sale_count']}건"
            lt_txt = fmt_eok_compact(r["last_trade_price"])
            if r["last_trade_price"] is not None and r.get("last_trade_date"):
                lt_txt = f"{lt_txt} ({r['last_trade_date'][2:]})"

            lines.append(
                f"| [{fmt_date_ko(u_date)}](../weekly/{r['week']}.md) "
                f"| {maybe_highlight(fmt_eok_compact(r['sale_min_normal']), r['sale_min_normal'], pr['sale_min_normal'] if pr else None)} "
                f"| {delta_badge(r['sale_min_normal'], pr['sale_min_normal'] if pr else None)} "
                f"| {maybe_highlight(fmt_eok_compact(r['sale_min_special']), r['sale_min_special'], pr['sale_min_special'] if pr else None)} "
                f"| {maybe_highlight(fmt_eok_compact(r['kb_price']), r['kb_price'], pr['kb_price'] if pr else None)} "
                f"| {maybe_highlight(lt_txt, r['last_trade_price'], pr['last_trade_price'] if pr else None)} "
                f"| {s_cnt} "
                f"| {r.get('note') or '-'} |"
            )

        lines.append("")

        # Content upgrade 1: 6-month actual trade history (direct-deal outliers excluded in Pages)
        area_trades = trades_by_area.get(area, [])
        excl_direct_cnt = excluded_direct_by_area.get(area, 0)
        if area_trades or excl_direct_cnt > 0:
            lines.extend(_render_trades_history_section(area_trades, excl_direct_cnt, latest["sale_min_normal"]))

        # Chart 2 + Table 2: Jeonse trend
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
                u_date = week_date_map.get(r["week"], r["date"])
                j_cnt = "-" if r["jeonse_count"] is None else f"{r['jeonse_count']}건"
                ratio_txt = "-"
                if r["jeonse_min_normal"] and r["sale_min_normal"]:
                    ratio_txt = f"{r['jeonse_min_normal'] / r['sale_min_normal'] * 100:.1f}%"
                lines.append(
                    f"| [{fmt_date_ko(u_date)}](../weekly/{r['week']}.md) "
                    f"| {maybe_highlight(fmt_eok_compact(r['jeonse_min_normal']), r['jeonse_min_normal'], pr['jeonse_min_normal'] if pr else None)} "
                    f"| {delta_badge(r['jeonse_min_normal'], pr['jeonse_min_normal'] if pr else None)} "
                    f"| {maybe_highlight(fmt_eok_compact(r['jeonse_min_special']), r['jeonse_min_special'], pr['jeonse_min_special'] if pr else None)} "
                    f"| {maybe_highlight(fmt_eok_compact(r['kb_jeonse']), r['kb_jeonse'], pr['kb_jeonse'] if pr else None)} "
                    f"| {ratio_txt} "
                    f"| {j_cnt} |"
                )
            lines.append("")

        lines.extend([
            "> **매물 상세(동·층·입주가능일 6개월+·세낀 여부)**: 개별 매물 상세 원문은 `data/weekly/YYYY-Www.csv`에 보관됩니다.",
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
            c_sold_sorted = sorted(c_sold, key=lambda x: x.get("auction_date") or "", reverse=True)
            sold_limit = 8
            shown_sold = c_sold_sorted[:sold_limit]
            older_sold = c_sold_sorted[sold_limit:]

            def _sold_row_md(sc: dict[str, Any]) -> str:
                excl = f"{sc['exclusive_m2']:.2f}㎡" if sc.get("exclusive_m2") is not None else "-"
                wr = f" ({sc['winning_rate']}%)" if sc.get("winning_rate") is not None else ""
                fc_s = f"{sc['fail_count']}회" if sc.get("fail_count") is not None else "-"
                if is_sold_within_comp_window(sc.get("auction_date"), latest_date, sold_comp_max_months):
                    cp, _ = resolve_comp_price(sc, latest_weekly_map)
                    comp_c = fmt_eok_compact(cp)
                    gap_c = discount_badge(sc.get("winning_price"), cp)
                else:
                    comp_c = f'<span class="delta-flat" title="낙찰일 {sold_comp_max_months}개월 초과 · 호가 비교 제외">-</span>'
                    gap_c = f'<span class="delta-flat" title="낙찰일 {sold_comp_max_months}개월 초과 · 호가 비교 제외">-</span>'
                return (
                    f"| `{sc['case_no']}` "
                    f"| {sc.get('dong_ho') or '-'} ({excl}) "
                    f"| {fmt_eok_compact(sc.get('appraisal_price'))} "
                    f"| **{fmt_eok_compact(sc.get('winning_price'))}**{wr} "
                    f"| {comp_c} "
                    f"| {gap_c} "
                    f"| {fc_s} "
                    f"| {sc.get('auction_date') or '-'} |"
                )

            lines.extend([
                f"### 최근 매각(낙찰) 이력 (총 {len(c_sold_sorted)}건)",
                "",
                f"낙찰일 기준 **{sold_comp_max_months}개월 이내** 물건만 현재/동기간 호가와 비교합니다. ([전체 낙찰 이력 보기 →](../auctions/sold.md))",
                "",
                "| 사건번호 | 동·호수 (전용㎡) | 감정가 | 낙찰가 (낙찰가율) | 현재/동기간 호가 | 호가 대비 괴리 | 유찰 | 매각기일 |",
                "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for sc in shown_sold:
                lines.append(_sold_row_md(sc))
            lines.append("")
            if older_sold:
                older_items = []
                for sc in older_sold:
                    excl = f"{sc['exclusive_m2']:.2f}㎡" if sc.get("exclusive_m2") is not None else "-"
                    wr = f" ({sc['winning_rate']}%)" if sc.get("winning_rate") is not None else ""
                    older_items.append(
                        f"    <li><code>{sc['case_no']}</code> · {sc.get('dong_ho') or '-'} ({excl}) · "
                        f"감정가 {fmt_eok_compact(sc.get('appraisal_price'))} → "
                        f"<strong>낙찰 {fmt_eok_compact(sc.get('winning_price'))}</strong>{wr} · "
                        f"매각일 <code>{sc.get('auction_date') or '-'}</code></li>"
                    )
                lines.append(
                    f'<details class="auction-detail">\n'
                    f'<summary><span class="auction-detail-tag">이전 낙찰</span><span>이전 매각 이력 {len(older_sold)}건 더 보기</span></summary>\n'
                    f'<div class="auction-detail-body">\n'
                    f'  <ul class="auction-detail-list">\n'
                    + "\n".join(older_items)
                    + "\n  </ul>\n</div>\n</details>\n"
                )

    note_path = NOTES_DIR / f"{c['id']}.md"
    if note_path.exists():
        note_content = note_path.read_text(encoding="utf-8").strip()
        if note_content:
            lines.extend(["## 단지 메모", "", note_content, ""])

    return "\n".join(lines)
