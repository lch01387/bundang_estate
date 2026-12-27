"""Court auction dashboard and per-week auction report builders."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from lib.common import (
    AUCTION_NOTES_DIR,
    auction_status_badge,
    calc_discount,
    chart_block,
    count_delta_badge,
    discount_badge,
    fmt_date_ko,
    fmt_date_short,
    fmt_delta_amount,
    fmt_eok_compact,
    fmt_eok_korean,
    is_active_case,
    is_pending_case,
    is_sold_case,
    is_sold_within_comp_window,
    region_badge,
    region_color,
    resolve_comp_price,
    to_eok_float,
    week_representative_date,
)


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
        f'<span class="auction-detail-tag">사건 상세</span>'
        f"<code>{case['case_no']}</code>"
        f"<span>{complex_name} {case.get('dong_ho') or '-'}</span>"
        f'<span class="auction-detail-stage">· {stage_txt}</span>'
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


def build_auctions_page(
    complexes: list[dict[str, Any]],
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
    auction_cases: list[dict[str, Any]],
    auction_events: list[dict[str, Any]],
    snap_weeks: list[str],
    snaps_by_week: dict[str, list[dict[str, Any]]],
    sold_comp_max_months: int = 2,
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    active_cases = [ac for ac in auction_cases if is_active_case(ac)]
    pending_cases = [ac for ac in auction_cases if is_pending_case(ac)]
    sold_cases = [ac for ac in auction_cases if is_sold_case(ac)]

    def _active_sort_key(ac: dict[str, Any]) -> tuple[str, float]:
        comp_p, _ = resolve_comp_price(ac, latest_weekly_map)
        _, pct = calc_discount(ac.get("min_bid_price"), comp_p)
        return (ac.get("auction_date") or "9999-99-99", pct if pct is not None else 999.0)

    active_cases.sort(key=_active_sort_key)
    pending_cases.sort(key=lambda ac: (ac.get("dividend_deadline") or "9999-99-99", ac.get("receipt_date") or ""))
    sold_cases.sort(key=lambda ac: ac.get("auction_date") or "", reverse=True)

    snap_date_map = {w: week_representative_date(snaps_by_week[w], w) for w in snap_weeks}
    latest_date = "-"
    if snap_weeks:
        latest_date = snap_date_map[snap_weeks[-1]]
    elif auction_cases:
        dates = [ac.get("last_updated_date") for ac in auction_cases if ac.get("last_updated_date")]
        if dates:
            latest_date = max(dates)

    new_cnt = sum(1 for ac in active_cases if (ac.get("fail_count") or 0) == 0)
    failed_cnt = sum(1 for ac in active_cases if (ac.get("fail_count") or 0) > 0)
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
    first_snap_date_ko = fmt_date_ko(snap_date_map[snap_weeks[0]]) if snap_weeks else latest_date_ko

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
            w_date = snap_date_map[w]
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
            split_cell = f"{c_new} / {c_fail}"
        else:
            split_cell = "-"
            bid_range = "-"
            disc_cell = "-"
            rate_str = "-"
            next_date = "-"

        c_snap = latest_snap_by_c.get(cid, {})
        cnt_cell = (f"**{len(c_act)}건**" if c_act else "0건") + count_delta_badge(c_snap.get("delta_active"))
        pend_cell = (
            f'<span class="auction-status auction-status--pending">{len(c_pend)}건</span>' if c_pend else "0건"
        ) + count_delta_badge(c_snap.get("delta_pending"))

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
            next_txt = f"{fmt_eok_compact(next_bid)} {discount_badge(next_bid, comp_p, compact=True)}" if next_bid is not None else "-"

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
            lines.append(render_case_detail_card(ac, c["name"] if c else ac["complex_id"], latest_weekly_map))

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
            lines.append(render_case_detail_card(pc, c["name"] if c else pc["complex_id"], latest_weekly_map))

    recent_sold_cases = [
        sc
        for sc in sold_cases
        if is_sold_within_comp_window(sc.get("auction_date"), latest_date, sold_comp_max_months)
    ]

    lines.extend([
        f"## 4. 최근 매각(낙찰) 결과 (최근 {sold_comp_max_months}개월 · 호가 비교)",
        "",
        f"최근 {sold_comp_max_months}개월 내 체결된 낙찰 물건만 현재/동기간 호가와 비교해 표시합니다. 2개월 초과 과거 낙찰을 포함한 전체 누적 이력은 **[낙찰 이력 ({len(sold_cases)}건) →](sold.md)**에서 권역·단지·기간별로 조회할 수 있습니다.",
        "",
    ])
    if not recent_sold_cases:
        lines.extend([
            f"최근 {sold_comp_max_months}개월 내 기록된 매각(낙찰) 이력이 아직 없습니다. ([전체 낙찰 이력 보기 ({len(sold_cases)}건) →](sold.md))",
            "",
        ])
    else:
        lines.extend([
            "| 권역 | 단지명 | 사건번호 | 동·호수 (전용㎡) | 감정가 | 낙찰가 (낙찰가율) | 현재/동기간 비교 호가 | 호가 대비 괴리 | 유찰 | 매각기일 | 비고 |",
            "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for sc in recent_sold_cases:
            c = complex_map.get(sc["complex_id"])
            c_name = c["name"] if c else sc["complex_id"]
            c_region = c["region"] if c else "-"
            comp_p, _ = resolve_comp_price(sc, latest_weekly_map)
            excl_txt = f"{sc['exclusive_m2']:.2f}㎡" if sc.get("exclusive_m2") is not None else "-"
            w_rate = f" ({sc['winning_rate']}%)" if sc.get("winning_rate") is not None else ""
            fc_s = f"{sc['fail_count']}회" if sc.get("fail_count") is not None else "-"
            lines.append(
                f"| {region_badge(c_region)} "
                f"| [{c_name}](../complexes/{sc['complex_id']}.md#auctions) "
                f"| `{sc['case_no']}` "
                f"| {sc.get('dong_ho') or '-'} ({excl_txt}) "
                f"| {fmt_eok_compact(sc.get('appraisal_price'))} "
                f"| **{fmt_eok_compact(sc.get('winning_price'))}**{w_rate} "
                f"| {fmt_eok_compact(comp_p)} "
                f"| {discount_badge(sc.get('winning_price'), comp_p)} "
                f"| {fc_s} "
                f"| {sc.get('auction_date') or '-'} "
                f"| {sc.get('note') or '-'} |"
            )
        lines.append("")

    return "\n".join(lines)


def build_sold_auctions_page(
    complexes: list[dict[str, Any]],
    latest_weekly_map: dict[tuple[str, str], dict[str, Any]],
    auction_cases: list[dict[str, Any]],
    latest_date: str,
    sold_comp_max_months: int = 2,
) -> str:
    """Generate dedicated cumulative Sold (Winning) Auction Archive page (docs/auctions/sold.md)."""
    complex_map = {c["id"]: c for c in complexes}
    sold_cases = [ac for ac in auction_cases if is_sold_case(ac)]
    sold_cases.sort(key=lambda ac: (ac.get("auction_date") or "", ac.get("case_no") or ""), reverse=True)

    recent_sold = [
        sc for sc in sold_cases if is_sold_within_comp_window(sc.get("auction_date"), latest_date, sold_comp_max_months)
    ]
    win_rates = [sc["winning_rate"] for sc in sold_cases if sc.get("winning_rate") is not None]
    avg_win_rate = f"{sum(win_rates) / len(win_rates):.1f}%" if win_rates else "-"

    recent_disc_pcts: list[float] = []
    for sc in recent_sold:
        cp, _ = resolve_comp_price(sc, latest_weekly_map)
        _, pct = calc_discount(sc.get("winning_price"), cp)
        if pct is not None:
            recent_disc_pcts.append(pct)
    avg_recent_disc = (
        f"{sum(recent_disc_pcts) / len(recent_disc_pcts):+.1f}%"
        if recent_disc_pcts
        else "-"
    )
    sold_complex_cnt = len({sc["complex_id"] for sc in sold_cases})

    lines: list[str] = [
        "# 낙찰 이력 (매각 체결 아카이브)",
        "",
        f"기준일: **{fmt_date_ko(latest_date)}** · [전체 경매 추이 보기](index.md)",
        "",
        f"> **수집 및 호가 비교 기준**: 신규 단지 추가 시 **최근 6개월치** 낙찰 내역을 초기 수집하고, 매주 새로 체결된 낙찰 물건을 누적 기록합니다. "
        f"낙찰일 기준 **{sold_comp_max_months}개월 이내** 물건만 현재/동기간 동일·유사 조건 호가와 비교하며, **{sold_comp_max_months}개월 초과** 과거 낙찰 물건은 시차 왜곡을 막기 위해 호가 비교를 생략(`-`)합니다.",
        "",
        '<div class="kpi-grid kpi-grid-4">',
        f'  <div class="kpi-card"><div class="kpi-label">누적 낙찰 건수</div><div class="kpi-value">{len(sold_cases)}건</div><div class="kpi-sub">관련 {sold_complex_cnt} / {len(complexes)}개 단지</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">최근 {sold_comp_max_months}개월 낙찰</div><div class="kpi-value">{len(recent_sold)}건</div><div class="kpi-sub">현재 호가 비교 대상</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">평균 낙찰가율</div><div class="kpi-value">{avg_win_rate}</div><div class="kpi-sub">감정가 대비 기준</div></div>',
        f'  <div class="kpi-card"><div class="kpi-label">최근 {sold_comp_max_months}개월 호가 대비</div><div class="kpi-value">{avg_recent_disc}</div><div class="kpi-sub">동일·유사조건 호가 대비 평균</div></div>',
        "</div>",
        "",
        "## 전체 낙찰 이력 (컬럼 클릭 시 정렬)",
        "",
    ]

    if not sold_cases:
        lines.extend([
            "아직 등록된 경매 낙찰(매각 체결) 이력이 없습니다.",
            "",
            "- 신규 단지 추가 시 최근 **6개월치** 낙찰 내역과 매주 정기 업데이트의 당주 낙찰 물건이 여기에 자동 누적됩니다.",
            "- 각 단지의 [단지별 추이](../overview.md) 페이지 하단 `경매 추이 및 현황`에도 동일하게 연동 표시됩니다.",
            "",
        ])
        return "\n".join(lines)

    lines.extend([
        f'<div id="sold-auction-filters" class="ovf-toolbar" data-ref-date="{latest_date}" data-comp-months="{sold_comp_max_months}" aria-label="낙찰 이력 빠른 필터"></div>',
        "",
        "| 권역 | 단지명 | 사건번호 | 동·호수 (전용㎡) | 감정가 | 낙찰가 (낙찰가율) | 현재/동기간 비교 호가 | 호가 대비 괴리 | 유찰 | 매각기일 | 비고 |",
        "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])

    for sc in sold_cases:
        c = complex_map.get(sc["complex_id"])
        c_name = c["name"] if c else sc["complex_id"]
        c_region = c["region"] if c else "-"
        excl_txt = f"{sc['exclusive_m2']:.2f}㎡" if sc.get("exclusive_m2") is not None else "-"
        w_rate = f" ({sc['winning_rate']}%)" if sc.get("winning_rate") is not None else ""
        fc_s = f"{sc['fail_count']}회" if sc.get("fail_count") is not None else "-"

        in_window = is_sold_within_comp_window(sc.get("auction_date"), latest_date, sold_comp_max_months)
        if in_window:
            comp_p, _ = resolve_comp_price(sc, latest_weekly_map)
            comp_cell = fmt_eok_compact(comp_p)
            gap_cell = discount_badge(sc.get("winning_price"), comp_p)
        else:
            comp_cell = f'<span class="delta-flat" title="낙찰일 {sold_comp_max_months}개월 초과 · 호가 비교 제외">-</span>'
            gap_cell = f'<span class="delta-flat" title="낙찰일 {sold_comp_max_months}개월 초과 · 호가 비교 제외">-</span>'

        lines.append(
            f"| {region_badge(c_region)} "
            f"| [{c_name}](../complexes/{sc['complex_id']}.md#auctions) "
            f"| `{sc['case_no']}` "
            f"| {sc.get('dong_ho') or '-'} ({excl_txt}) "
            f"| {fmt_eok_compact(sc.get('appraisal_price'))} "
            f"| **{fmt_eok_compact(sc.get('winning_price'))}**{w_rate} "
            f"| {comp_cell} "
            f"| {gap_cell} "
            f"| {fc_s} "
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
    sold_comp_max_months: int = 2,
) -> str:
    complex_map = {c["id"]: c for c in complexes}
    snap_by_c = {s["complex_id"]: s for s in week_snaps}
    w_date = week_representative_date(week_snaps, "-")
    w_date_ko = fmt_date_ko(w_date)
    prev_date = week_representative_date(prev_snaps, "") if prev_snaps else None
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
        best_sub = complex_map.get(br["complex_id"], {}).get("name", br["complex_id"])
    else:
        best_val = "-"
        best_sub = "진행 물건 없음"

    quick_links = ["[전체 경매 추이](index.md)", "[낙찰 이력](sold.md)"]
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

    # Sold cases newly recorded in this week
    week_sold_case_nos = {
        ev.get("case_no")
        for ev in week_events
        if (ev.get("status") or "").strip() in {"매각", "낙찰"}
    }
    w_sold_new = [
        sc
        for sc in auction_cases
        if is_sold_case(sc)
        and (sc.get("first_seen_week") == week or sc.get("case_no") in week_sold_case_nos)
    ]
    w_sold_new.sort(key=lambda sc: sc.get("auction_date") or "", reverse=True)
    if w_sold_new:
        lines.extend([
            f"### 당주 기록 낙찰(체결) 물건 ({len(w_sold_new)}건)",
            "",
            f"낙찰일 기준 **{sold_comp_max_months}개월 이내** 물건만 현재/동기간 호가와 비교합니다. ([전체 낙찰 이력 →](sold.md))",
            "",
            "| 권역 | 단지명 | 사건번호 | 동·호수 (전용㎡) | 감정가 | 낙찰가 (낙찰가율) | 비교 호가 | 호가 대비 괴리 | 매각기일 |",
            "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
        ])
        for sc in w_sold_new:
            c = complex_map.get(sc["complex_id"])
            c_name = c["name"] if c else sc["complex_id"]
            c_region = c["region"] if c else "-"
            excl = f"{sc['exclusive_m2']:.2f}㎡" if sc.get("exclusive_m2") is not None else "-"
            wr = f" ({sc['winning_rate']}%)" if sc.get("winning_rate") is not None else ""
            if is_sold_within_comp_window(sc.get("auction_date"), w_date, sold_comp_max_months):
                cp, _ = resolve_comp_price(sc, week_weekly_map)
                comp_c = fmt_eok_compact(cp)
                gap_c = discount_badge(sc.get("winning_price"), cp)
            else:
                comp_c = f'<span class="delta-flat" title="낙찰일 {sold_comp_max_months}개월 초과 · 호가 비교 제외">-</span>'
                gap_c = f'<span class="delta-flat" title="낙찰일 {sold_comp_max_months}개월 초과 · 호가 비교 제외">-</span>'
            lines.append(
                f"| {region_badge(c_region)} "
                f"| [{c_name}](../complexes/{sc['complex_id']}.md#auctions) "
                f"| `{sc['case_no']}` "
                f"| {sc.get('dong_ho') or '-'} ({excl}) "
                f"| {fmt_eok_compact(sc.get('appraisal_price'))} "
                f"| **{fmt_eok_compact(sc.get('winning_price'))}**{wr} "
                f"| {comp_c} "
                f"| {gap_c} "
                f"| {sc.get('auction_date') or '-'} |"
            )
        lines.append("")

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
