# 지표 및 데이터 정의

## 1. 금액 및 단위 규칙

- **원본 CSV 저장 단위**: 모든 금액은 **만원 단위 정수**로 저장합니다.
  - 예: `15억 5,000만원` → `155000`, `7억 9,000만원` → `79000`
- **리포트 표시 포맷**: 빌드 스크립트가 자동으로 `15.50억` / `15억 5,000` 형태로 포맷팅합니다.
- **미제공·해당없음 값**: 빈 셀(`""`)로 저장합니다 (예: 입주 전 분양권 단지의 KB시세 및 전세).

---

## 2. 일반 매물 vs 저층·특수조건 분리 기준

최저 호가 1개만 기록하면 저층이나 양도세 매수부담 같은 비정상 거래 조건에 의해 시계열이 왜곡되므로, **동일매물 묶기 ON** 상태에서 아래 두 트랙으로 분리 기록합니다.

| 구분 | 기준 | CSV 컬럼 |
| :--- | :--- | :--- |
| **일반 매물 최저가 (기준가)** | **4층 이상(중·고층)** 매물 중 최저가 (**일반 급매·세낀 매물(실입주 불가)·입주가능일 6개월 이후 매물 모두 일반 매물에 포함**) | `sale_min_normal` (+ `dong`, `floor`, `note`, `move_in`, `tenant`) |
| **저층·특수조건 최저가** | **1~3층(저층)** 이거나 **양도세 매수부담·경매/공매·지분매매·조건부 거래** 등 거래·세금·법적 특수조건이 붙은 매물 중 일반 최저가보다 낮은 최저가 | `sale_min_special` (+ `dong`, `floor`, `note`, `move_in`, `tenant`) |

- 전세 역시 동일하게 `jeonse_min_normal`과 `jeonse_min_special`(저층·특수조건)으로 분리 관리합니다.
- 차트의 주 시계열 기준선은 **일반 매물 최저가(`sale_min_normal`)**를 사용하며, 일반 최저가가 비어 있고 저층·특수 최저가만 존재하는 주차에는 해당 값을 보조 표시합니다.

---

## 3. 동(棟) · 입주가능일(6개월+) · 세낀 매물 기록 규칙

- 대단지·블록 분리 단지(예: 헤리스톤 1~4단지)에서는 최저가 매물이 어느 동인지가 가격 해석의 핵심입니다.
- **세낀 매물(실입주 불가)**과 **입주가능일이 6개월 이후로 먼 매물**은 특수조건으로 분리하지 않고 **일반 매물로 집계**하되, 아래 두 가지 실거주 참고 정보를 **반드시 DB(`data/weekly/*.csv`)에 기록**합니다.
  1. **입주가능일이 조사일 기준 6개월 이후로 먼 경우**: `sale_min_normal_move_in`, `sale_min_special_move_in` 컬럼에 입주가능일(예: `2027-08 이후 (8개월+)`) 기록
  2. **부동산 매물 소개문구에 세낀 매물(세입자·전세안고·임대승계 등) 표기가 있는 경우**: `sale_min_normal_tenant`, `sale_min_special_tenant` 컬럼에 원문 요약(예: `세낀매물(전세 7억, 만기 27.10)`) 기록
- 리포트에는 핵심 가격과 요약만 간결히 보여주되, 언제든 `"그 매물 몇 동이야?"`, `"세낀 매물이야?"`, `"입주 언제 가능해?"`라고 질의해 확인할 수 있게 유지합니다.

---

## 4. 분양권 · 입주권, 실거래 이상치 제외 및 재건축 메타정보

- **분양권·입주권 단지**: 실거래가(`last_trade_type`) 및 호가 메모(`note`)에 `입주권` / `분양권` 구분을 명시합니다. KB시세는 입주 후 제공 시점부터 누적합니다.
- **실거래 이상치 제외 규칙 (`config/defaults.yaml`)**: 거래유형(직거래·중개거래·분양권 등)과 무관하게 **동일 평형 기준가(최근 실거래 중앙값, 3건 미만 시 KB시세·매매 최저가) 대비 ±20% 이상 괴리된 모든 이상치 거래**는 `data/transactions/apt_trades.csv` 및 `data/weekly/*.csv` 원본에는 그대로 기록·보관하되, **Pages 리포트(최근 실거래가, 실거래 대비 괴리율, 6개월 실거래 내역 표·범위, 차트, 변동 하이라이트)에서는 제외**해 시세 왜곡을 방지합니다.
- **재건축·리모델링 단지**: `config/complexes.yaml`의 `redevelopment` 블록에 **대지지분(평)**과 **추진 단계**(선도지구, 통합재건축, 예비안전진단, 조합설립, 사업시행인가, 관리처분 등)를 저장합니다.

---

## 5. 가격 변동 하이라이트 규칙

전주(직전 기록 주차) 대비 변화가 있는 경우 아래와 같이 강조합니다.

- **상승 (`▲`)**: 붉은 계열 하이라이트 배지 (한국 부동산·금융 관행)
- **하락 (`▼`)**: 푸른 계열 하이라이트 배지
- **신규/보합 (`-`)**: 중립 표시
- **주간 요약본 (`docs/weekly/YYYY-Www.md`)**: 매주 변동이 발생한 단지(매매 일반 최저가, 저층·특수 최저가, 전세 최저가, KB시세, 실거래가 중 하나라도 변동)를 상단에 별도 표로 모아 정리합니다.

---

## 6. 주간 CSV 스키마 (`data/weekly/YYYY-Www.csv`)

| 컬럼명 | 설명 | 예시 |
| :--- | :--- | :--- |
| `date` | 조사 기준일 (`YYYY-MM-DD`) | `2026-12-20` |
| `week` | ISO 주차 (`YYYY-Www`) | `2026-W51` |
| `complex_id` | `config/complexes.yaml`의 `id` | `sanseong_forestia` |
| `area_type` | 추적 평형 코드 | `84A` |
| `sale_min_normal` | 매매 일반 최저 호가 (만원) | `160000` |
| `sale_min_normal_dong` | 매매 일반 최저가 동 | `118동` |
| `sale_min_normal_floor` | 매매 일반 최저가 층 | `20/24` |
| `sale_min_normal_note` | 매매 일반 최저가 메모(향·특징) | `남동향` |
| `sale_min_normal_move_in` | 매매 일반 최저가 입주가능일 (6개월 이후면 필수 기록) | `2027-08 (8개월+)` |
| `sale_min_normal_tenant` | 매매 일반 최저가 소개문구상 세낀/세입자 여부 | `세낀매물` |
| `sale_min_special` | 매매 저층·특수 최저 호가 (만원) | `155000` |
| `sale_min_special_dong` | 매매 저층·특수 최저가 동 | `112동` |
| `sale_min_special_floor` | 매매 저층·특수 최저가 층 | `2/28` |
| `sale_min_special_note` | 매매 저층·특수 사유 | `저층, 전세안고` |
| `sale_min_special_move_in` | 매매 저층·특수 입주가능일 (6개월 이후면 필수 기록) | `2027-09 (9개월+)` |
| `sale_min_special_tenant` | 매매 저층·특수 소개문구상 세낀/세입자 여부 | `전세안고 (7억)` |
| `sale_max` | 해당 평형 매매 최고 호가 (만원) | `200000` |
| `sale_count` | 해당 평형 매매 매물 수 (동일매물 묶기) | `42` |
| `jeonse_min_normal` | 전세 일반 최저 호가 (만원) | `78000` |
| `jeonse_min_normal_dong` | 전세 일반 최저가 동 | `114동` |
| `jeonse_min_normal_floor` | 전세 일반 최저가 층 | `10/25` |
| `jeonse_min_normal_note` | 전세 일반 최저가 메모 | `남향` |
| `jeonse_min_special` | 전세 저층·특수 최저 호가 (만원) | `74000` |
| `jeonse_min_special_dong` | 전세 저층·특수 최저가 동 | `105동` |
| `jeonse_min_special_floor` | 전세 저층·특수 최저가 층 | `1/20` |
| `jeonse_min_special_note` | 전세 저층·특수 사유 | `저층` |
| `jeonse_count` | 해당 평형 전세 매물 수 (동일매물 묶기) | `18` |
| `kb_price` | KB시세 매매 일반평균가 (만원) | `161500` |
| `kb_jeonse` | KB시세 전세 일반평균가 (만원) | `79000` |
| `reb_price` | 한국부동산원 매매 일반평균가 (만원) | `159500` |
| `reb_jeonse` | 한국부동산원 전세 일반평균가 (만원) | `79000` |
| `last_trade_price` | 최근 매매 실거래가 (만원) | `161500` |
| `last_trade_date` | 최근 매매 실거래 계약일 | `2026-11-09` |
| `last_trade_floor` | 최근 매매 실거래 층 | `22` |
| `last_trade_type` | 거래 구분 (`매매` / `입주권` / `분양권`) | `매매` |
| `note` | 이번 주 특이사항 요약 | `KB시세 대비 일반호가 소폭 하회` |

---

## 7. 법원 경매 지표 및 데이터 정의 (`data/auctions/`)

경매 물건은 추적 중인 대표 평형뿐 아니라 단지 내 모든 평형에서 발생할 수 있으므로, **단지 전체 평형**을 대상으로 대법원 경매정보(`courtauction.go.kr`)를 매주 수집해 3개 파일에 누적합니다.

### 핵심 비교 지표: 동기간 동일/유사 조건 최저 호가 대비 괴리 & 유찰 횟수

경매 최저매각가(또는 낙찰가)가 실제 시장에서 얼마나 싼지(또는 아직 비싼지)를 바로 파악하기 위해, 경매 물건과 **동기간의 동일(또는 유사) 조건 — 같은 단지 · 동일/유사 전용면적 · 동일 층군(`저층(1~3층)` vs `일반(4층+)`)**의 Npay 최저 호가(`comp_asking_price`, `comp_date`, `comp_match_type`)를 매칭해 아래 괴리를 계산합니다.

- **할인액(만원)** = `최저매각가 - 동기간 비교 호가` (음수일수록 저렴, 양수일수록 비쌈)
- **괴리율(%)** = `(최저매각가 ÷ 동기간 비교 호가 - 1) × 100`
  - **-10% 이하**: 초록 배지(`.discount-strong`) — 호가 대비 뚜렷한 할인(접근 검토 구간)
  - **-10% ~ 0%**: 파란 배지(`.discount-mild`) — 호가 대비 소폭 저렴
  - **0% 초과**: 붉은 배지(`.discount-premium`) — 동기간 호가보다 비쌈
- **유찰 횟수 명시**: 아직 유찰되지 않아(`유찰 0회` 신건) 호가보다 비싸거나 할인폭이 작은 물건인지, 1~2회 유찰로 가격 메리트가 생긴 물건인지 바로 구분할 수 있도록 **모든 표·배지에 유찰 횟수(`유찰 0회`, `유찰 1회` 등)**와 **다음 유찰 시 예상 최저가(80%)**를 함께 표시합니다.
- **진행대기(감정평가·배당요구 중) 포착**: `물건상세검색`·`매각예정물건`뿐 아니라 **`배당요구종기공고`(`PGJ141M00.xml`) + `경매사건검색`(`PGJ159M00.xml`)**을 함께 조회해, 경매 개시결정 직후 감정가를 산정하며 매각기일 지정을 기다리는 `진행대기` 물건까지 사전에 기록합니다.
- **경매 추이 조사 범위 정책 (`config/defaults.yaml`)**:
  - **최초 기준 주차(`2026-W52`)**: 최근 **3개월치** 경매 진행·대기·매각결과 일괄 반영 (`window_scope: 초기 3개월 기준`)
  - **정기 주간 업데이트(`2026-W53`~)**: **직전 1주치 변화량**(신규·유찰·낙찰·취하 및 전주 대비 증감) 트래킹 (`window_scope: 주간 1주 변화`)
  - **신규 단지 추가 시**: 해당 단지의 **직전 1개월치** 경매 이력을 초기 수집해 주간 트래킹에 합류 (`window_scope: 신규편입 1개월`)
- **비교 호가 출처 우선순위**:
  1. 추적 중인 평형과 전용면적이 일치(`matched_area_type`)하면 당주 `data/weekly/YYYY-Www.csv`의 동일 층군 최저 호가를 자동 사용 (`동일조건`)
  2. 비추적 평형이면 Npay 부동산에서 해당 전용면적(없으면 가장 가까운 유사 평형 → `유사조건`)·동일 층군의 동기간 최저 호가를 직접 조회해 `comp_asking_price`·`comp_date`·`comp_asking_note`에 기록

### 경매 파일 구조 및 상세 저장 항목

| 파일 | 역할 | 주요 컬럼 |
| :--- | :--- | :--- |
| `data/auctions/cases.csv` | 사건 마스터 (표시 항목 + 질의용 상세 정보) | `complex_id`, `court`, `dept`, `case_no`, `case_type`, `receipt_date`, `claim_amount`, `dividend_deadline`, `stage`, `dong_ho`, `exclusive_m2`, `land_right_m2`, `floor_band`, `appraisal_price`, `min_bid_price`, `min_bid_rate`, `next_min_bid_price`, `fail_count`, `status`, `auction_date`, `comp_date`, `comp_match_type`, `comp_asking_price`, `comp_asking_note`, `occupancy_status`, `special_rights`, `case_detail_summary`, `winning_price`, `winning_rate` |
| `data/auctions/events.csv` | 사건 상태 변화 타임라인 (신규·유찰·변경·낙찰 append-only) | `date`, `week`, `case_no`, `complex_id`, `status`, `fail_count`, `min_bid_price`, `comp_asking_price`, `winning_price`, `note` |
| `data/auctions/snapshots/YYYY-Www.csv` | 주차별 × 단지별 경매 추이·변화량 스냅샷 | `week`, `complex_id`, `window_scope`, `active_count`, `pending_count`, `delta_active`, `delta_pending`, `week_new_cases`, `week_failed_events`, `week_sold_events`, `avg_min_bid_rate`, `best_discount_amount/pct`, `avg_discount_pct` |

> **상세 질의 시 실시간 법원 조회**: CSV에 기록된 요약 외에 매각물건명세서·현황조사서·감정평가서 세부 내용 등 추가 확인이 필요하면 에이전트가 `courtauction.go.kr`에 직접 접속해 조회·답변합니다.
