# Bundang Estate — 분당·구성남·수지·송파·잠실 주간 시세·경매 아카이브

분당·구성남·수지 및 참고 권역(송파·잠실) 주요 아파트 단지(현재 **5개 권역 13개 단지 · 21개 추적 평형**, 목표 약 20개)의 **매매/전세 호가, KB시세, 국토부 실거래가, 매물 수, 법원 경매 추이(동일조건 최저 호가 대비 괴리), 인터랙티브 네이버 지도**를 매주 추적해 GitHub Pages로 정리하는 리서치 레포지토리입니다.

- **GitHub Pages (전체 지도 메인)**: [https://lch01387.github.io/bundang_estate/](https://lch01387.github.io/bundang_estate/)
- **전체 시세 요약표**: [https://lch01387.github.io/bundang_estate/overview/](https://lch01387.github.io/bundang_estate/overview/)

---

## 디렉토리 구조

```text
bundang_estate/
├── AGENTS.md                        # 에이전트용 단지 추가(온보딩) 및 주간 조사 규칙
├── mkdocs.yml                       # GitHub Pages(MkDocs Material) 설정 (nav는 자동 생성)
├── .env.example                     # 로컬 환경변수 템플릿 (.env는 gitignored)
├── requirements.txt                 # MkDocs Material, PyYAML
├── config/
│   ├── defaults.yaml                # 전역 조사 기본값 (매매+전세, 동일매물 묶기, 저층/특수 분리, KB시세, 경매 범위)
│   └── complexes.yaml               # 조사 대상 단지 마스터 (권역, 평형, 좌표 lat/lng, 관할법원·키워드, 재건축 정보)
├── data/
│   ├── weekly/                      # 주차별 원본 CSV (YYYY-Www.csv, 만원 단위 정수 + 동/층/입주/세낀 상세)
│   ├── transactions/                # 국토부 실거래가 Open API 원본 CSV (apt_trades.csv, 최근 6개월)
│   └── auctions/                    # 법원 경매 마스터(cases.csv) · 사건 이력(events.csv) · 주차별 스냅샷(snapshots/)
├── notes/
│   ├── <complex_id>.md              # 단지별 정성 메모 (빌드 시 단지 페이지 하단에 자동 병합)
│   ├── weekly/YYYY-Www.md           # 주간 시세 추이 요약 (매매·전세·호가·매물)
│   └── auctions/YYYY-Www.md         # 주간 경매 추이 요약 (진행·유찰·접근 구간·진행대기)
├── scripts/
│   ├── start_chrome_pool.sh         # 3트랙 병렬 수집용 전용 크롬 7개 기동 (9321~9324 네이버 · 9325~9327 경매)
│   ├── stop_chrome_pool.sh          # 전용 크롬 풀 일괄 종료
│   ├── setup_mcp_chrome_pool.sh     # Antigravity MCP 서버(chrome-1~7) 최초 1회 등록
│   ├── collect_weekly_workflow.py   # 4중 병렬 주간 호가·시세 수집 워크플로우 (chrome-1~4 + flash)
│   ├── collect_auctions_workflow.py # 3개 관할법원 병렬 경매 진행·대기·낙찰 수집 워크플로우 (chrome-5~7 + flash)
│   ├── fetch_molit_trades.py        # 국토교통부 실거래가 Open API 일괄 수집 (.env의 MOLIT_API_KEY 사용)
│   ├── validate_data.py             # 주간·경매(cases/events/snapshots)·좌표 정합성 및 이상치 검증
│   ├── build_docs.py                # 리포트·차트·지도 데이터·네비게이션 자동 생성 엔트리포인트
│   └── lib/                         # build_docs.py 기능별 모듈 (common, prices, auctions, site_assets)
└── docs/
    ├── index.md                     # [자동생성] 전체 단지 인터랙티브 네이버 지도 (권역·13억 이하·경매 필터)
    ├── overview.md                  # [자동생성] 전체 요약표(정렬·필터·평당가·실거래 괴리) + 비교 차트
    ├── weekly/                      # [자동생성] 주간 시세 리포트 (매매·전세 호가·실거래 변동 집중 정리)
    ├── auctions/                    # [자동생성] 전체 경매 추이 · 낙찰 이력(필터) · 주차별 경매 변화 리포트
    ├── complexes/                   # [자동생성] 단지별 추이 페이지 (매매/전세/6개월 실거래/경매 + 우측 네이버 지도)
    ├── assets/                      # [CSS/JS] 스타일, 차트·정렬·필터·네이버 지도 위젯 (naver_map_config.js는 gitignored)
    └── methodology/                 # [수동관리] 조사 방법 · 지표 정의 · 단지 온보딩 · 주간 체크리스트
```

---

## 빠른 실행 (로컬)

```bash
# 1. 로컬 가상환경(.venv) 생성 및 의존성 설치 (최초 1회)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. 환경변수 설정 (.env는 gitignored, .env.example 참고)
#    - MOLIT_API_KEY: 국토교통부 아파트 매매 실거래가 Open API 키
#    - NAVER_MAP_CLIENT_ID: 네이버 클라우드 플랫폼 Web Dynamic Map Client ID
#    - NAVER_MAP_CLIENT_SECRET: NCP Client Secret (로컬 보관용)
#    ※ 로컬 미리보기에서 네이버 지도를 띄우려면 NCP 콘솔 Web 서비스 URL에
#      포트 번호 없이 http://127.0.0.1, http://localhost 를 등록하세요.

# 3. 데이터 검증 및 문서/차트/지도 재생성
.venv/bin/python scripts/validate_data.py
.venv/bin/python scripts/build_docs.py

# 4. strict 빌드 검증 또는 로컬 미리보기 (http://127.0.0.1:8000)
.venv/bin/mkdocs build --strict
.venv/bin/mkdocs serve
```

## GitHub Pages 활성화 및 Secret 설정 (최초 1회)

1. GitHub 레포 **Settings → Pages → Build and deployment → Source**에서 **`GitHub Actions`**를 선택합니다.
2. GitHub 레포 **Settings → Secrets and variables → Actions → Repository secrets**에 **`NAVER_MAP_CLIENT_ID`**를 등록합니다. (`NAVER_MAP_CLIENT_SECRET`은 등록하지 않고 로컬 `.env`에만 보관합니다.)
3. NCP 콘솔의 Web 서비스 URL에 `https://lch01387.github.io`를 등록해 두면, `main` 브랜치 push마다 `.github/workflows/pages.yml`이 검증 → 문서·지도 키 주입 빌드 → `mkdocs build --strict` → GitHub Pages 배포를 자동 수행합니다.
