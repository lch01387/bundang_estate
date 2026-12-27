# Bundang Estate — Agent Rules

이 레포지토리(`bundang_estate`)는 분당·구성남 및 인접 수도권 약 20개 아파트 단지의 시세·호가를 주기적으로 조사하고, GitHub Pages(MkDocs Material)로 정리하는 프로젝트입니다.

## 1. 핵심 아키텍처 원칙 (Single Source of Truth)

- **원본 데이터와 설정만 수정합니다.**
  - 단지 마스터 및 메타정보: `config/complexes.yaml`
  - 전역 조사 기본값: `config/defaults.yaml`
  - 주차별 시세 스냅샷(유일한 시계열 원본): `data/weekly/YYYY-Www.csv`
  - 법원 경매 원본 및 주간 스냅샷: `data/auctions/cases.csv`, `data/auctions/events.csv`, `data/auctions/snapshots/YYYY-Www.csv`
  - 단지별 정성 메모: `notes/<complex_id>.md`
  - 조사 방법 문서: `docs/methodology/*.md`
- **자동 생성 파일은 직접 수동 편집하지 않습니다.**
  - `docs/index.md`, `docs/weekly/*.md`, `docs/auctions/index.md`, `docs/complexes/*.md`, 그리고 `mkdocs.yml`의 `nav:` 섹션은 `python3 scripts/build_docs.py`가 생성합니다.

## 2. 단지 추가 프로토콜 ("XX단지를 추가하겠다" / "XX단지 추가해줘")

사용자가 새 단지 추가를 요청하면 **바로 등록하지 말고** 반드시 `docs/methodology/complex-onboarding.md` 절차를 따릅니다.

1. **선조사 (질문 전에 먼저 실행)**
   - Npay 부동산(`/browser`) 또는 공개 자료로 후보 단지의 정식 명칭, 네이버 단지 ID/URL, 주소, 세대수, 동 수, 준공(또는 입주예정)년월, **전체 평형 및 타입별 세대수**를 먼저 파악합니다.
   - 구축·재건축·리모델링 대상 단지라면 **대지지분(평)**과 **추진 단계**(선도지구, 통합재건축, 예비안전진단, 조합설립 등)도 함께 조사합니다.
   - 대단지 내 블록·동별 입지 편차가 있는지도 확인합니다.
2. **사용자에게 묻는 항목은 딱 3가지 (A-1·2·3)만 질문**
   - **① 단지 확정**: 동명·유사 단지 구분 및 네이버 URL 확인
   - **② 추적할 평형·세부 타입 & 대표 평형 선택**: 미리 조사한 전체 평형·세대수 표와 함께 **작은 평수 중 최다 세대수 타입**과 **큰 평수 중 최다 세대수 타입**을 반드시 추천해 제시하고, 사용자가 **추적할 평형 목록**(복수 가능)과 그중 **전체 요약·주간 요약에 노출할 대표 평형 1개(`is_primary: true`)**를 직접 선택하도록 요청 (특수 타입 테라스/펜트 등은 기본 제외 제안)
   - **③ 권역(`region`) 분류**: 전체 요약표·차트·사이드바에서 묶을 권역명 (예: `구성남`, `분당`, `송파` 등) 및 선택적으로 세부 생활권(`sub_region`)·선정 이유 한 줄
3. **물어보지 않고 디폴트로 자동 적용하는 규칙 (`config/defaults.yaml`)**
   - 요약본 표시 범위: **전체 요약(`docs/index.md`)과 주간 요약(`docs/weekly/*.md`)에는 각 단지의 대표 평형(`is_primary: true`) 1개만 표시**하고, 단지별 상세 페이지(`docs/complexes/*.md`)에는 추적 중인 모든 평형을 표시
   - 거래 유형: **매매 + 전세**만 수집 (월세 제외, 입주 전 분양권 단지는 전세 자동 공란)
   - 매물 집계: **동일매물 묶기 ON**
   - 저층·특수조건 분리: **일반 매물 최저가**(4층 이상 — 일반 급매·세낀 매물·입주 6개월 이후 포함)와 **저층(1~3층)·특수조건(양도세 매수부담/경매/공매/지분매매 등 거래·세금 특수조건만) 최저가**를 별도 컬럼으로 분리 관리
   - 시세 지표: **KB시세 디폴트 포함** (+ 한국부동산원 시세, 최근 실거래가, 매매/전세 매물 수)
   - 동(棟) 및 입주·세입자 정보 보관: 최저가 대표 매물의 **동(`dong`)·층(`floor`)·조건(`note`)**과 함께, **입주가능일이 조사일 기준 6개월 이후로 먼 경우(`move_in`)** 및 **부동산 매물 소개문구에 세낀 매물 표기가 있는 경우(`tenant`)**를 `data/weekly/*.csv`에 반드시 기록해 추후 질의에 바로 답할 수 있게 유지
   - 입지 편차: 편차가 큰 단지는 가능한 범위에서 구분·필터링하되, 별도 요청이 없으면 단지 전체를 수집하고 `dong` 정보로 구분
   - 재건축·리모델링 메타정보: `대지지분(평)`과 `추진 단계`를 `config/complexes.yaml`에 자동 저장
   - 리포트 표시: **핵심 지표**만 리포트에 깔끔하게 표시하고, 자잘한 매물 상세는 `data/`에만 보관
   - 변동 강조: 전주 대비 **가격 변동이 있는 항목은 하이라이트**, 특히 **주간 요약본**에 변동 단지를 모아서 강조 정리
4. **등록 및 빌드**
   - 사용자 확정 후 `config/complexes.yaml`에 등록하고, 필요 시 해당 주차 `data/weekly/YYYY-Www.csv`를 갱신한 뒤 `scripts/validate_data.py`와 `scripts/build_docs.py`를 실행합니다.

## 3. 주간 업데이트 프로토콜 (4중 병렬 전용 크롬 지원)

- 매주 `docs/methodology/weekly-checklist.md` 순서대로 진행합니다.
- 20개 단지 고속 수집 시에는 **전용 크롬 4개 풀(`scripts/start_chrome_pool.sh`, 포트 `9321~9324`) + `chrome-1`~`chrome-4` MCP + `run_workflow` (`scripts/collect_weekly_workflow.py`, `model="flash"`)**로 4중 병렬 수집합니다.
- 일반 `아파트` 단지의 실거래가는 브라우저 클릭 대신 로컬 `.env`(gitignored)의 `MOLIT_API_KEY`를 사용해 `python3 scripts/fetch_molit_trades.py --months 6 --update-week YYYY-Www`로 2초 만에 일괄 반영합니다.
- 법원 경매 진행·예정·매각결과는 `courtauction.go.kr`에서 `scripts/collect_auctions_workflow.py`로 관할법원별 병렬 수집하며, 경매 물건과 **동일 단지·동일 전용면적·동일 층군(저층 1~3층 vs 일반 4층+)**의 최저 호가를 비교해 `data/auctions/`에 누적합니다.
- 금액은 모두 **만원 단위 정수**로 저장합니다 (예: 15억 5,000만원 → `155000`).
- 수집 후 반드시 아래 명령으로 검증 및 문서 재생성을 수행합니다:
  ```bash
  python3 scripts/validate_data.py
  python3 scripts/build_docs.py
  ```

## 4. 세부 매물 질의 응답 규칙

- 사용자가 `"포레스티아 최저가 몇 동이야?"`, `"저층 빼고 얼마야?"`, `"대지지분 얼마야?"`, `"경매 나온 거 있어?"` 등을 물으면 `data/weekly/*.csv`, `data/auctions/*.csv`, `config/complexes.yaml`을 직접 읽어 답변합니다.
