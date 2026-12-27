# Bundang Estate — 분당·구성남 아파트 주간 시세 아카이브

분당·구성남 및 인접 수도권 약 20개 주요 아파트 단지의 **매매/전세 호가, KB시세, 최근 실거래가, 매물 수, 법원 경매 진행·추이(동일조건 최저 호가 대비 괴리)**를 매주 추적하고, GitHub Pages로 정리하는 리서치 레포지토리입니다.

- **GitHub Pages 대시보드**: [https://lch01387.github.io/bundang_estate/](https://lch01387.github.io/bundang_estate/)

---

## 디렉토리 구조

```text
bundang_estate/
├── AGENTS.md                 # 에이전트용 단지 추가(온보딩) 및 주간 조사 규칙
├── mkdocs.yml                # GitHub Pages(MkDocs Material) 설정
├── config/
│   ├── defaults.yaml         # 전역 조사 기본값 (매매+전세, 동일매물 묶기, 저층/특수 분리, KB시세 등)
│   └── complexes.yaml        # 조사 대상 단지 마스터 (권역, 평형, 대지지분·재건축 단계 등)
├── data/
│   ├── weekly/               # 주차별 원본 CSV (YYYY-Www.csv, 만원 단위 정수 + 동/층 상세)
│   ├── transactions/         # 국토부 실거래가 Open API 원본 CSV (apt_trades.csv)
│   └── auctions/             # 법원 경매 마스터(cases.csv) · 사건 이력(events.csv) · 주차별 스냅샷(snapshots/)
├── notes/                    # 단지별 정성 메모 (빌드 시 단지 페이지 하단에 자동 병합)
├── scripts/
│   ├── start_chrome_pool.sh  # 4중 병렬 수집용 전용 크롬 4개 기동 (포트 9321~9324)
│   ├── stop_chrome_pool.sh   # 전용 크롬 4개 일괄 종료
│   ├── setup_mcp_chrome_pool.sh # Antigravity MCP 서버(chrome-1~4) 최초 1회 등록
│   ├── collect_weekly_workflow.py   # 4중 병렬 주간 호가·시세 수집 워크플로우 (run_workflow + flash)
│   ├── collect_auctions_workflow.py # 법원별 병렬 경매 진행·예정·낙찰 수집 워크플로우
│   ├── fetch_molit_trades.py # 국토교통부 실거래가 Open API 일괄 수집 (.env의 MOLIT_API_KEY 사용)
│   ├── validate_data.py      # 주간·경매 CSV 정합성·이상치 검증
│   └── build_docs.py         # data/ + config/ + notes/ → docs/ 리포트·차트·네비게이션 자동 생성
└── docs/
    ├── index.md              # [자동생성] 전체 요약표(정렬 가능) + 권역별 비교 차트 + 변동 하이라이트
    ├── weekly/               # [자동생성] 주간 시세 리포트 (매매·전세 호가·실거래 변동 집중 정리)
    ├── auctions/             # [자동생성] 주간 경매 리포트 및 전체 추이 (변화량 + 동기간 호가 대비 할인 비교)
    ├── complexes/            # [자동생성] 단지별 추이 페이지 (매매/전세/경매 차트 + 표 + 메모)
    └── methodology/          # [수동관리] 조사 방법 · 지표 정의 · 단지 온보딩 · 주간 체크리스트
```

---

## 빠른 실행 (로컬)

```bash
# 1. 의존성 설치 (최초 1회)
pip install -r requirements.txt

# 2. 환경변수 설정 (.env는 gitignored, .env.example 참고)
#    - MOLIT_API_KEY: 국토교통부 아파트 매매 실거래가 Open API 키
#    - NAVER_MAP_CLIENT_ID: 네이버 클라우드 플랫폼 Web Dynamic Map Client ID
#      (GitHub Pages 배포 시에는 GitHub Actions Secret의 NAVER_MAP_CLIENT_ID를 자동 주입)

# 3. 데이터 검증 및 문서/차트 재생성
python3 scripts/validate_data.py
python3 scripts/build_docs.py

# 4. 로컬 미리보기 (http://127.0.0.1:8000)
mkdocs serve
```

## GitHub Pages 활성화 (최초 1회)

GitHub 레포 **Settings → Pages → Build and deployment → Source**에서 **`GitHub Actions`**를 선택하면, `main` 브랜치에 push할 때마다 `.github/workflows/pages.yml`이 자동으로 검증·빌드·배포를 수행합니다.
