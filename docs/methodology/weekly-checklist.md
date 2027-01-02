# 주간 업데이트 체크리스트

권장 조사 시점은 **매주 토요일 또는 일요일**입니다. (KB시세가 보통 금요일에 주간 갱신되기 때문에 주말에 조사하면 호가와 KB시세를 같은 주차로 맞추기 좋습니다.)

---

## 1. 데이터 수집 (`data/weekly/YYYY-Www.csv`)

### A. 3트랙 동시 병렬 수집 (권장 — 네이버부동산 4중 병렬 + 국토부 API + 경매 동시 실행)

- **트랙 분리 원칙**: 주간 조사 시 아래 3개 트랙은 순차 대기하지 않고 **서로 병렬로 동시 실행**합니다.
  1. **네이버부동산 호가·시세 (`scripts/collect_weekly_workflow.py`)**: 전용 크롬 4중 병렬(`chrome-1`~`chrome-4`, 포트 `9321~9324`)로 수집 (속도 확보 + 네이버 차단/레이트리밋 방지)
  2. **국토부 실거래가 Open API (`scripts/fetch_molit_trades.py`)**: 브라우저 없이 `.env`의 `MOLIT_API_KEY`로 병렬 조회해 `data/transactions/apt_trades.csv` 갱신 (~2초)
  3. **법원 경매정보 (`scripts/collect_auctions_workflow.py`)**: 경매 전용 크롬 3중 병렬(`chrome-5`~`chrome-7`, 포트 `9325~9327`, 기본 `worker_offset=4`)로 `courtauction.go.kr` 관할법원별 동시 조회
- 3개 트랙 수집이 끝나면 `fetch_molit_trades.py --update-week YYYY-Www`로 주간 CSV의 `last_trade_*`를 결합하고, 당주 경매 물건의 동기간 비교 호가(`comp_asking_price`)를 최신 주간 CSV 기준으로 맞춥니다.

최초 1회만 MCP 서버(`chrome-1`~`chrome-7`)를 등록한 뒤, 매주 아래 순서로 실행합니다.

```bash
# [최초 1회] 7개 전용 크롬 MCP 등록 후 새 agy 세션 시작
./scripts/setup_mcp_chrome_pool.sh

# [매주] 1) 전용 크롬 7개 자동 기동 (9321~9324 네이버 · 9325~9327 경매, Allow 팝업 없음)
./scripts/start_chrome_pool.sh
```

이후 Antigravity에서 *"이번 주(`YYYY-Www`) 4중 병렬 워크플로우로 수집해줘"*라고 요청하면 `scripts/collect_weekly_workflow.py`가 `config/complexes.yaml`의 단지를 4개 워커(`chrome-1`~`chrome-4`, `flash` 모델)에 자동 분배해 수집하고 `data/weekly/YYYY-Www.csv`까지 병합합니다.

법원 경매 진행·예정·매각결과 및 감정평가 진행대기(`배당요구종기공고`) 물건도 전용 크롬 풀이 켜져 있는 상태에서 `scripts/collect_auctions_workflow.py`로 관할법원별 병렬 수집합니다 (`2026-W52` 3개월 기준선 이후 매주 **직전 1주치 변화량** 트래킹, 신규 편입 단지는 **직전 1개월치 진행·대기** + **`apartsearcher.ai`·`richgo.ai` 교차 조회로 최근 6개월치 낙찰 내역** 초기 조사). 대법원 `매각결과검색`은 최근 7일치만 보존하므로, **직전 조사일 대비 7일을 초과해 실행하는 경우(예: 10일 뒤)** 최근 7일은 `courtauction.go.kr`에서, 나머지 초과 공백 기간(예: 앞선 3일)은 `apartsearcher.ai`·`richgo.ai` 교차 조회(+ 대법원 `경매사건검색` 종국결과 검증)로 자동 보완 수집합니다. 동기간 동일/유사 조건 최저 호가(낙찰은 2개월 이내만 비교) 및 사건 상세를 `data/auctions/`에 반영합니다.

수집이 끝나면 `notes/weekly/YYYY-Www.md`(**주간 시세**: 매매·전세·호가·매물 추이)와 `notes/auctions/YYYY-Www.md`(**주간 경매**: 진행·유찰·접근 검토 구간·진행대기)에 각각 순수 시장 추이만 2~3개 짧은 불릿으로 분리 작성합니다 (단지 신규 편입·기준선 설정 같은 작업/관리 메모는 제외).

```bash
# [매주] 2) 수집 완료 후 전용 크롬 4개만 일괄 종료
./scripts/stop_chrome_pool.sh

# [매주] 3) 국토부 실거래가 Open API 일괄 조회 및 주간 CSV 실거래 자동 반영 (~2초)
# (로컬 .env의 MOLIT_API_KEY 사용; gitignored)
python3 scripts/fetch_molit_trades.py --months 6 --update-week YYYY-Www
```

### B. 단건/수동 확인 기준

1. 직전 주차 CSV를 복사하거나 템플릿으로 이번 주차 파일(`data/weekly/YYYY-Www.csv`)을 생성합니다.
2. `config/complexes.yaml`에 등록된 단지 × 추적 평형별로 아래 항목을 조사합니다.
   - **Npay 부동산**
     - 각 단지의 `naver_url`로 이동 → 추적 평형(`naver_area_label`) 필터 선택 → **동일매물 묶기 ON**
     - **매매** 낮은가격순 정렬:
       - 일반 매물(4층 이상 — 급매·세낀 매물·늦은 입주 포함) 최저가 + 동·층·향 기록 (+ 입주가능일 6개월 이후 및 소개문구 세낀 매물 표기 시 DB 컬럼 기록)
       - 저층(1~3층) 또는 거래·세금 특수조건(양도세 매수부담/경매/지분매매 등) 최저가가 일반 최저가보다 낮으면 별도 컬럼에 기록
       - 매매 최고가 및 매물 수 기록
     - **전세** 낮은가격순 정렬 (입주 전 분양권은 생략):
       - 일반 최저가 + 저층·특수 최저가 + 동·층 + 매물 수 기록
     - **시세 / 실거래가**:
       - KB시세(매매·전세), 한국부동산원 시세(보조), 최근 매매 실거래가(금액·날짜·층·구분) 기록
3. 재건축·리모델링 추진 단지는 `config/complexes.yaml`의 `redevelopment.stage`에 단계 변동이 있었는지 확인합니다.
4. 단지별 정성 코멘트나 현장 특이사항이 있으면 `notes/<complex_id>.md`에 한두 줄 덧붙입니다.

---

## 2. 검증 · 리포트 생성 · 로컬 확인

```bash
# 1) CSV 스키마·단위 오타·좌표·경매 무결성·급등락 이상치 검증
.venv/bin/python scripts/validate_data.py

# 2) 전체 요약, 전체 지도, 주간 시세, 주간 경매, 단지별 페이지, 차트, mkdocs.yml nav 재생성
.venv/bin/python scripts/build_docs.py

# 3) strict 빌드 검증 및 로컬 미리보기 (선택)
.venv/bin/mkdocs build --strict
.venv/bin/mkdocs serve
```

---

## 3. 커밋 & GitHub Pages 자동 배포

```bash
git add config/ data/ notes/ docs/ mkdocs.yml
git commit -m "data: update weekly prices & auctions (YYYY-Www)"
git push origin main
```

`main` 브랜치에 push되면 `.github/workflows/pages.yml`이 자동으로 검증 → 빌드 → GitHub Pages 배포를 수행합니다.
