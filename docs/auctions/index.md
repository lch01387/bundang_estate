# 경매 현황 및 추이

최신 조사 기준일: **`2026-12-27`** (2026-W52) · 출처: [대한민국 법원 경매정보](https://www.courtauction.go.kr/pgj/index.on) (서울동부지방법원 · 성남지원)

> **동일조건 최저 호가 대비 괴리**: 경매 물건은 추적 중인 대표 평형 외 모든 평형에서 발생할 수 있으므로, **같은 단지 · 같은 전용면적 · 같은 층군(저층 1~3층 vs 일반 4층+)**의 Npay 최저 호가와 경매 최저매각가를 비교합니다. 호가 대비 **-10% 이상 할인**은 진한 초록 배지, **0~-10% 할인**은 파란 배지, 호가 이상은 붉은 배지로 강조합니다.

<div class="kpi-grid kpi-grid-4">
  <div class="kpi-card"><div class="kpi-label">진행·예정 경매</div><div class="kpi-value">1건</div><div class="kpi-sub">신건 1 · 유찰 0</div></div>
  <div class="kpi-card"><div class="kpi-label">경매 진행 단지</div><div class="kpi-value">1 / 7개</div><div class="kpi-sub">전 평형 기준 집계</div></div>
  <div class="kpi-card"><div class="kpi-label">동일조건 호가 대비 최대 할인</div><div class="kpi-value"><span class="discount-mild">▼ -5,000만 (-3.4%)</span></div><div class="kpi-sub">파크리오 · 전용 35.24㎡ (일반(4층+))</div></div>
  <div class="kpi-card"><div class="kpi-label">평균 최저가율 (감정가 대비)</div><div class="kpi-value">100.0%</div><div class="kpi-sub">호가 대비 평균 -3.4%</div></div>
</div>

## 1. 단지별 경매 종합 현황 (컬럼 클릭 시 정렬)

| 권역 | 단지명 | 관할법원 | 진행·예정 | 신건 / 유찰 | 최저매각가 범위 | 동일조건 호가 대비 최대 할인 | 평균 최저가율 | 빠른 매각기일 | 최근 낙찰 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| <span class="tag-region tag-region--jamsil">잠실</span> | [파크리오](../complexes/jamsil_parkrio.md#auctions) | 서울동부지방법원 | **1건** | 1 / 0 | 14.00억 | <span class="discount-mild">▼ -5,000만 (-3.4%)</span> | 100.0% | 2027-01-04 | - |
| <span class="tag-region tag-region--guseongnam">구성남</span> | [산성역포레스티아](../complexes/sanseong_forestia.md#auctions) | 성남지원 | 0건 | - | - | - | - | - | - |
| <span class="tag-region tag-region--guseongnam">구성남</span> | [산성역헤리스톤](../complexes/sanseong_harriston.md#auctions) | 성남지원 | 0건 | - | - | - | - | - | - |
| <span class="tag-region tag-region--bundang">분당</span> | [상록라이프](../complexes/bundang_sangnok_life.md#auctions) | 성남지원 | 0건 | - | - | - | - | - | - |
| <span class="tag-region tag-region--bundang">분당</span> | [한솔6단지주공](../complexes/bundang_hansol_6.md#auctions) | 성남지원 | 0건 | - | - | - | - | - | - |
| <span class="tag-region tag-region--bundang">분당</span> | [상록우성](../complexes/bundang_sangnok_woosung.md#auctions) | 성남지원 | 0건 | - | - | - | - | - | - |
| <span class="tag-region tag-region--songpa">송파</span> | [헬리오시티](../complexes/songpa_helio_city.md#auctions) | 서울동부지방법원 | 0건 | - | - | - | - | - | - |

## 2. 진행·예정 경매 물건 상세 (동일조건 최저 호가 비교)

| 권역 | 단지명 | 사건번호 (계) | 동·호수 (전용㎡ · 층군) | 감정가 | 최저매각가 (율) | 동일조건 최저 호가 | 호가 대비 괴리 | 진행상태 | 매각기일 | 비고 |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| <span class="tag-region tag-region--jamsil">잠실</span> | [파크리오](../complexes/jamsil_parkrio.md#auctions) | `2026타경50317` (경매7계) | 101동 7층 708호 (35.24㎡ · 일반(4층+)) | 14.00억 | **14.00억** (100%) | 14.50억 | <span class="discount-mild">▼ -5,000만 (-3.4%)</span> | <span class="auction-status auction-status--new">신건</span> | 2027-01-04 | 등기상 708호이나 현황(출입문표시) 705호 불일치 |

!!! note "동일조건 비교 호가 산출 근거"
    - **`2026타경50317` (파크리오)** [Npay직접조회]: 파크리오 52㎡(전용 35.24) 102동 중/23층 일반 최저 호가 14.5억 (101동 중층 15.5억, 26.12.27 기준)

### 가격 비교 차트 (감정가 · 동일조건 최저 호가 · 최저매각가)

<div class="chart-box"><canvas id="auctions-price-compare"></canvas></div>
<script type="application/json" class="bundang-chart-config" data-target="auctions-price-compare">
{"type": "bar", "data": {"labels": ["파크리오 35.24㎡ (2026타경50317)"], "datasets": [{"label": "감정가 (억원)", "data": [14.0], "backgroundColor": "rgba(100, 116, 139, 0.72)", "maxBarThickness": 52}, {"label": "동일조건 최저 호가 (억원)", "data": [14.5], "backgroundColor": "rgba(37, 99, 235, 0.80)", "maxBarThickness": 52}, {"label": "경매 최저매각가 (억원)", "data": [14.0], "backgroundColor": "rgba(5, 150, 105, 0.85)", "maxBarThickness": 52}]}, "options": {"plugins": {"title": {"display": true, "text": "진행 경매 가격 비교 — 감정가 vs 동일조건 최저 호가 vs 최저매각가 (억원)"}}, "scales": {"y": {"beginAtZero": false, "suggestedMin": 11.9, "title": {"display": true, "text": "억원"}}}}}
</script>

## 3. 주차별 경매 추이

<div class="chart-box"><canvas id="auctions-weekly-trend"></canvas></div>
<script type="application/json" class="bundang-chart-config" data-target="auctions-weekly-trend">
{"type": "bar", "data": {"labels": ["2026-W52"], "datasets": [{"type": "bar", "label": "구성남 진행 건수", "data": [0], "backgroundColor": "#0d9488", "stack": "active_counts", "maxBarThickness": 42, "yAxisID": "y", "order": 2}, {"type": "bar", "label": "분당 진행 건수", "data": [0], "backgroundColor": "#2563eb", "stack": "active_counts", "maxBarThickness": 42, "yAxisID": "y", "order": 2}, {"type": "bar", "label": "송파 진행 건수", "data": [0], "backgroundColor": "#7c3aed", "stack": "active_counts", "maxBarThickness": 42, "yAxisID": "y", "order": 2}, {"type": "bar", "label": "잠실 진행 건수", "data": [1], "backgroundColor": "#ea580c", "stack": "active_counts", "maxBarThickness": 42, "yAxisID": "y", "order": 2}, {"type": "line", "label": "감정가 대비 평균 최저가율 (%)", "data": [100.0], "borderColor": "#d97706", "backgroundColor": "#d97706", "borderWidth": 2, "borderDash": [6, 4], "tension": 0.2, "pointRadius": 5, "spanGaps": true, "yAxisID": "y1", "order": 1}, {"type": "line", "label": "호가 대비 경매가 비율 (%, 100% 미만=할인)", "data": [96.6], "borderColor": "#059669", "backgroundColor": "#059669", "borderWidth": 2.5, "tension": 0.2, "pointRadius": 5, "spanGaps": true, "yAxisID": "y1", "order": 1}]}, "options": {"plugins": {"title": {"display": true, "text": "주차별 권역 경매 건수 및 가격 수준 추이"}}, "scales": {"x": {"stacked": true}, "y": {"stacked": true, "beginAtZero": true, "suggestedMax": 5, "position": "left", "ticks": {"stepSize": 1}, "title": {"display": true, "text": "진행 경매 건수 (건)"}}, "y1": {"beginAtZero": false, "suggestedMin": 60, "suggestedMax": 110, "position": "right", "grid": {"drawOnChartArea": false}, "title": {"display": true, "text": "비율 (%)"}}}}}
</script>

| 주차 | 조사일 | 전체 진행·예정 | 신건 / 유찰 | 진행 단지 수 | 평균 최저가율 | 평균 호가 괴리 | 최대 호가 할인 | 당주 낙찰 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2026-W52` | 2026-12-27 | **1건** | 1 / 0 | 1개 | 100.0% | -3.4% | <span class="discount-mild">▼ -5,000만 (-3.4%)</span> | 0건 |

## 4. 최근 매각(낙찰) 결과 이력

최근 기록된 매각(낙찰) 이력이 아직 없습니다. 매주 `매각결과검색` 수집 시 낙찰가·낙찰가율·당시 호가 대비 괴리가 자동으로 누적됩니다.

