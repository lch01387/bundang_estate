# Bundang Estate — Agent Rules

이 레포지토리(`bundang_estate`)는 분당·구성남 및 인접 수도권 약 20개 아파트 단지의 시세·호가를 주기적으로 조사하고, GitHub Pages(MkDocs Material)로 정리하는 프로젝트입니다.

## 1. 핵심 아키텍처 원칙 (Single Source of Truth)

- **원본 데이터와 설정만 수정합니다.**
  - 단지 마스터 및 메타정보: `config/complexes.yaml`
  - 전역 조사 기본값: `config/defaults.yaml`
  - 주차별 시세 스냅샷(유일한 시계열 원본): `data/weekly/YYYY-Www.csv`
  - 법원 경매 원본 및 주간 스냅샷: `data/auctions/cases.csv`, `data/auctions/events.csv`, `data/auctions/snapshots/YYYY-Www.csv`
  - 단지별 정성 메모 및 주간 시세·경매 요약: `notes/<complex_id>.md`, `notes/weekly/YYYY-Www.md`, `notes/auctions/YYYY-Www.md`
  - 조사 방법 문서: `docs/methodology/*.md`
- **자동 생성 파일은 직접 수동 편집하지 않습니다.**
  - `docs/index.md`(전체 지도), `docs/overview.md`(전체 요약), `docs/weekly/*.md`, `docs/auctions/{index,sold,YYYY-Www}.md`, `docs/complexes/*.md`, `docs/assets/javascripts/complex_map_data.js`, `docs/assets/javascripts/naver_map_config.js`(gitignored), 그리고 `mkdocs.yml`의 `nav:` 섹션은 `python3 scripts/build_docs.py`가 생성합니다.

## 2. 단지 추가 프로토콜 ("XX단지를 추가하겠다" / "XX단지 추가해줘")

사용자가 새 단지 추가를 요청하면 **바로 등록하지 말고** 반드시 `docs/methodology/complex-onboarding.md` 절차를 따릅니다.

1. **선조사 (질문 전에 먼저 실행)**
   - Npay 부동산(`/browser`) 또는 공개 자료로 후보 단지의 정식 명칭, 네이버 단지 ID/URL, 주소, **WGS84 좌표(`lat`, `lng`)**, 세대수, 동 수, 준공(또는 입주예정)년월, **전체 평형 및 타입별 세대수**를 먼저 파악합니다.
   - 구축·재건축·리모델링 대상 단지라면 **대지지분(평)**과 **추진 단계**(선도지구, 통합재건축, 예비안전진단, 조합설립 등)도 함께 조사합니다.
   - 대단지 내 블록·동별 입지 편차가 있는지도 확인합니다.
2. **사용자에게 묻는 항목은 딱 3가지 (A-1·2·3)만 질문**
   - **① 단지 확정**: 동명·유사 단지 구분 및 네이버 URL 확인
   - **② 추적할 평형·세부 타입 & 대표 평형 선택**: 미리 조사한 전체 평형·세대수 표와 함께 **작은 평수 중 최다 세대수 타입**과 **큰 평수 중 최다 세대수 타입**을 반드시 추천해 제시하고, 사용자가 **추적할 평형 목록**(복수 가능)과 그중 **전체 요약·주간 요약에 노출할 대표 평형 1개(`is_primary: true`)**를 직접 선택하도록 요청 (특수 타입 테라스/펜트 등은 기본 제외 제안)
   - **③ 권역(`region`) 분류**: 전체 요약표·차트·사이드바에서 묶을 권역명 (예: `구성남`, `분당`, `송파` 등) 및 선택적으로 세부 생활권(`sub_region`)·선정 이유 한 줄
3. **물어보지 않고 디폴트로 자동 적용하는 규칙 (`config/defaults.yaml`)**
   - 요약본 표시 범위: **전체 요약(`docs/overview.md`)과 주간 요약(`docs/weekly/*.md`)에는 각 단지의 대표 평형(`is_primary: true`) 1개만 표시**하고, 단지별 상세 페이지(`docs/complexes/*.md`)에는 추적 중인 모든 평형을 표시
   - 거래 유형: **매매 + 전세**만 수집 (월세 제외, 입주 전 분양권 단지는 전세 자동 공란)
   - 매물 집계: **동일매물 묶기 ON**
   - 저층·특수조건 분리: **일반 매물 최저가**(4층 이상 — 일반 급매·세낀 매물·입주 6개월 이후 포함)와 **저층(1~3층)·특수조건(양도세 매수부담/경매/공매/지분매매 등 거래·세금 특수조건만) 최저가**를 별도 컬럼으로 분리 관리
   - 시세 지표: **KB시세 디폴트 포함** (+ 한국부동산원 시세, 최근 실거래가, 매매/전세 매물 수)
   - 실거래 이상치 처리: **거래유형(직거래·중개거래·분양권 등)과 무관하게 동일 평형 기준가(실거래 중앙값, 3건 미만 시 KB시세·매매 최저가) 대비 ±20% 이상 괴리된 실거래 이상치**는 원본 CSV(`data/transactions/apt_trades.csv`, `data/weekly/*.csv`)에는 그대로 기록·보관하되, **GitHub Pages 리포트(최근 실거래가·실거래 대비 괴리·6개월 실거래 표·차트·변동 하이라이트)에서는 제외**
   - 동(棟) 및 입주·세입자 정보 보관: 최저가 대표 매물의 **동(`dong`)·층(`floor`)·조건(`note`)**과 함께, **입주가능일이 조사일 기준 6개월 이후로 먼 경우(`move_in`)** 및 **부동산 매물 소개문구에 세낀 매물 표기가 있는 경우(`tenant`)**를 `data/weekly/*.csv`에 반드시 기록해 추후 질의에 바로 답할 수 있게 유지
   - 입지 편차: 편차가 큰 단지는 가능한 범위에서 구분·필터링하되, 별도 요청이 없으면 단지 전체를 수집하고 `dong` 정보로 구분
   - 재건축·리모델링 메타정보: `대지지분(평)`과 `추진 단계`를 `config/complexes.yaml`에 자동 저장
   - 리포트 표시: **핵심 지표**만 리포트에 깔끔하게 표시하고, 자잘한 매물 상세는 `data/`에만 보관
   - 변동 강조: 전주 대비 **가격 변동이 있는 항목은 하이라이트**, 특히 **주간 요약본**에 변동 단지를 모아서 강조 정리
4. **등록 및 빌드**
   - 사용자 확정 후 `config/complexes.yaml`에 등록하고, 해당 주차 `data/weekly/YYYY-Www.csv`와 함께 **신규 단지의 직전 1개월치 진행·진행대기 경매(`courtauction.go.kr`) + 최근 6개월치 낙찰(매각) 이력(`apartsearcher.ai` + `richgo.ai` 교차 조회 및 대법원 `경매사건검색` 종국결과 검증)**을 초기 조사해 `data/auctions/`에 반영한 뒤 `scripts/validate_data.py`와 `scripts/build_docs.py`를 실행합니다. (낙찰일 기준 **2개월 이내** 물건만 현재 호가와 비교하고, **2개월 초과** 낙찰 물건은 호가 비교 제외)

## 3. 주간 업데이트 프로토콜 (3트랙 동시 병렬 + 전용 크롬 풀)

- 매주 `docs/methodology/weekly-checklist.md` 순서대로 진행합니다.
- **3개 트랙 동시 병렬 실행 원칙**: 매주 조사 시 **① 네이버부동산 호가·시세(전용 크롬 4중 병렬 `chrome-1~4`, 포트 `9321~9324` — 속도 및 네이버 차단·레이트리밋 방지)**, **② 국토부 실거래가 Open API(`fetch_molit_trades.py`)**, **③ 법원 경매정보(`courtauction.go.kr`, 전용 크롬 3중 병렬 `chrome-5~7`, 포트 `9325~9327`)** 3개 트랙을 순차 대기하지 않고 **동시에 병렬 실행**합니다. (`./scripts/start_chrome_pool.sh`로 7대 풀을 한 번에 기동하고, 3개 트랙이 모두 끝난 뒤 `data/weekly/YYYY-Www.csv`의 `last_trade_*` 및 `data/auctions/cases.csv`의 동기간 비교 호가 `comp_asking_price`를 일괄 결합합니다.)
- 20개 단지 고속 수집 시에는 **전용 크롬 7개 풀(`scripts/start_chrome_pool.sh`, 포트 `9321~9327`) + `chrome-1`~`chrome-7` MCP + `run_workflow` (`scripts/collect_weekly_workflow.py` + `scripts/collect_auctions_workflow.py`, `model="flash"`)**를 동시 실행합니다.
- 일반 `아파트` 단지의 실거래가는 브라우저 클릭 대신 로컬 `.env`(gitignored)의 `MOLIT_API_KEY`를 사용해 `.venv/bin/python scripts/fetch_molit_trades.py --months 6 --ref-date YYYY-MM-DD --update-week YYYY-Www`로 2초 만에 일괄 반영합니다.
- 법원 경매 진행·예정·매각결과 및 **감정평가·배당요구 진행대기(`배당요구종기공고`)** 물건은 `courtauction.go.kr`에서 `scripts/collect_auctions_workflow.py`로 관할법원별 병렬 수집해 **주간 경매(`docs/auctions/`)**로 매주 트래킹합니다.
  - **조사 범위 정책 (`config/defaults.yaml`)**: `2026-W52`는 최초 기준선으로 **3개월치** 진행·대기를 포함하고, **그다음 주차부터는 직전 1주치 변화량(신규·유찰·당주 낙찰·취하 및 전주 대비 증감)**을 기록합니다. **새 단지가 추가될 때는 직전 1개월치 진행·대기 경매와 최근 6개월치 낙찰 내역**을 초기 조사해 합류합니다.
  - **과거 낙찰(6개월) 및 7일 초과 공백 보완 소스**: `courtauction.go.kr`의 `매각결과검색`(`PGJ158M00.xml`)은 **매각기일 다음날부터 7일간만** 결과를 제공합니다. 따라서 **최근 7일치 낙찰은 `courtauction.go.kr`**에서 직접 수집하되, ① **신규 단지 추가 시 최근 6개월 소급 낙찰** 또는 ② **직전 조사일로부터 7일을 초과해 업데이트할 때의 공백 기간**(예: 10일 만에 조사 시 최근 7일은 대법원, 나머지 앞선 3일 공백)은 공개 경매 아카이브 **`https://apartsearcher.ai`와 `https://richgo.ai`를 함께 교차 조회**(경기권 누락 방지)하고, 포착된 사건은 `courtauction.go.kr` `경매사건검색`(`PGJ159M00.xml`)으로 최종 종국결과(`배당종결`/`매각` 확인, `기각`·`취하` 제외)를 교차 검증합니다.
  - **낙찰 물건 호가 비교 기준 (수집 시점 2개월)**: 신규 단지 편입 또는 과거 6개월 소급 수집 시점에 **2개월 이내** 낙찰 건만 현재 호가와 비교해 `comp_asking_price`에 기록하고, **2개월 초과** 과거 낙찰 건은 당시 호가를 알 수 없으므로 비교 호가를 생략(`-`)합니다. (한 번 기록된 당시 비교 호가는 이후 시간이 지나도 계속 유지·표시하며, 누적 낙찰 전체는 **`낙찰 이력`(`docs/auctions/sold.md`)**과 각 **단지별 추이**에 표시합니다.)
  - 경매 물건은 **동기간의 동일/유사 조건(같은 단지·전용면적·층군) 최저 호가** 대비 할인/프리미엄과 **유찰 횟수(`유찰 0회` 등)**를 반드시 함께 기록합니다.
  - 표에 표시할 핵심 수치뿐 아니라 경매구분, 접수일, 배당요구종기일, 청구금액, 진행단계(감정평가중/기일확정), 대지권, 다음 유찰 예상가, 점유·임차/당사자 현황, 특이권리 등을 `data/auctions/cases.csv`에 상세 저장합니다.
- 매주 주간 수집을 마치면 `notes/weekly/YYYY-Www.md`(**주간 시세** — 매매·전세·호가·매물 추이만)와 `notes/auctions/YYYY-Www.md`(**주간 경매** — 진행·유찰·접근 구간·진행대기만)에 순수 시장 추이를 각 2~3개 짧은 불릿으로 분리 작성합니다. 단지 신규 편입·기준선 확립 같은 관리성 문구는 포함하지 않습니다 (미작성 시 `build_docs.py`가 데이터 기반으로 자동 생성).
- 금액은 모두 **만원 단위 정수**로 저장합니다 (예: 15억 5,000만원 → `155000`).
- 수집 후 반드시 아래 명령으로 검증 및 문서 재생성을 수행합니다:
  ```bash
  python3 scripts/validate_data.py
  python3 scripts/build_docs.py
  ```

## 4. 세부 매물 · 경매 물건 질의 응답 규칙

- 사용자가 `"포레스티아 최저가 몇 동이야?"`, `"저층 빼고 얼마야?"`, `"대지지분 얼마야?"`, `"경매 나온 거 있어?"`, `"파크리오 경매 물건 임차인이나 진행상태 어때?"` 등을 물으면 먼저 `data/weekly/*.csv`, `data/auctions/{cases,events}.csv`, `config/complexes.yaml`을 직접 읽어 답변합니다.
- 경매 물건에 대해 CSV에 기록된 요약보다 더 깊은 정보(매각물건명세서·현황조사서·감정평가서 세부내역, 최신 기일결과, 당사자·권리관계 원문 등)가 필요한 질의인 경우, **대한민국 법원 경매정보(`courtauction.go.kr`)에 직접 접속해 실시간으로 조회·확인해 답변하는 것을 허용**합니다.
