# 전체 시세 요약

최신 기준 주차: **`2026-W51`** (2026-12-20) · [이번 주 주간 요약본 보기](weekly/2026-W51.md)

<div class="kpi-grid">
  <div class="kpi-card"><div class="kpi-label">최신 기준 주차</div><div class="kpi-value">2026-W51</div><div class="kpi-sub">2026-12-20</div></div>
  <div class="kpi-card"><div class="kpi-label">추적 단지 / 평형</div><div class="kpi-value">2개 / 2건</div><div class="kpi-sub">목표 20개 단지 확장 중</div></div>
  <div class="kpi-card"><div class="kpi-label">전주 대비 가격 변동</div><div class="kpi-value">0건</div><div class="kpi-sub">초기 기준 주차</div></div>
  <div class="kpi-card"><div class="kpi-label">전체 평균 최저 호가</div><div class="kpi-value">17.25억</div><div class="kpi-sub">일반 매물 기준</div></div>
</div>

## 이번 주 가격 변동 하이라이트

!!! info "초기 기준 주차 안내"
    현재 `2026-W51`는 첫 번째 기록 주차입니다. 다음 주차 데이터가 추가되면 전주 대비 호가·KB시세·실거래가 변동 항목이 자동으로 하이라이트되고 여기에 정리됩니다.

## 전체 단지 최신 현황 (컬럼 클릭 시 정렬)

| 권역 | 단지명 | 평형 | 매매 일반 최저 | 전주 대비 | 저층·특수 최저 | 전세 일반 최저 | KB시세 | 최근 실거래 | 매물(매/전) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| <span class="tag-region">구성남</span> | [산성역포레스티아](complexes/sanseong_forestia.md) | 84A | 15.50억 | <span class="delta-flat">-</span> | - | 7.80억 | 16.15억 | 16.15억 (26-11) | 42 / 35 |
| <span class="tag-region">구성남</span> | [산성역헤리스톤](complexes/sanseong_harriston.md) | 84A | 19.00억 | <span class="delta-flat">-</span> | 17.33억 | - | - | 17.94억 (26-07) | 5 / 0 |

## 단지별 현재 가격 비교

<div class="chart-box"><canvas id="overview-price-compare"></canvas></div>
<script type="application/json" class="bundang-chart-config" data-target="overview-price-compare">
{"type": "bar", "data": {"labels": ["산성역포레스티아 (84A)", "산성역헤리스톤 (84A)"], "datasets": [{"label": "매매 일반 최저가 (억원)", "data": [15.5, 19.0], "backgroundColor": "rgba(15, 118, 110, 0.82)"}, {"label": "저층·특수 최저가 (억원)", "data": [null, 17.3302], "backgroundColor": "rgba(217, 119, 6, 0.78)"}, {"label": "KB시세 (억원)", "data": [16.15, null], "backgroundColor": "rgba(37, 99, 235, 0.75)"}, {"label": "최근 실거래가 (억원)", "data": [16.15, 17.936], "backgroundColor": "rgba(100, 116, 139, 0.65)"}]}, "options": {"plugins": {"title": {"display": true, "text": "단지별 현재 가격 비교 (2026-W51, 단위: 억원)"}}, "scales": {"y": {"beginAtZero": false, "title": {"display": true, "text": "억원"}}}}}
</script>

## 권역별 추이 비교

<div class="chart-box"><canvas id="overview-region-trend"></canvas></div>
<script type="application/json" class="bundang-chart-config" data-target="overview-region-trend">
{"type": "line", "data": {"labels": ["2026-W51"], "datasets": [{"label": "구성남 평균 매매 최저가", "data": [17.25], "borderColor": "#0f766e", "backgroundColor": "#0f766e", "tension": 0.2, "pointRadius": 5, "spanGaps": true}]}, "options": {"plugins": {"title": {"display": true, "text": "권역별 평균 매매 최저 호가 추이 (단위: 억원)"}}, "scales": {"y": {"beginAtZero": false, "title": {"display": true, "text": "억원"}}}}}
</script>

