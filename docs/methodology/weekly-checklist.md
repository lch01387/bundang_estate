# 주간 업데이트 체크리스트

권장 조사 시점은 **매주 토요일 또는 일요일**입니다. (KB시세가 보통 금요일에 주간 갱신되기 때문에 주말에 조사하면 호가와 KB시세를 같은 주차로 맞추기 좋습니다.)

---

## 1. 데이터 수집 (`data/weekly/YYYY-Www.csv`)

1. 직전 주차 CSV를 복사하거나 템플릿으로 이번 주차 파일(`data/weekly/YYYY-Www.csv`)을 생성합니다.
2. `config/complexes.yaml`에 등록된 단지 × 추적 평형별로 아래 항목을 조사합니다.
   - **Npay 부동산 (`/browser` + 로컬 크롬 원격 디버깅)**
     - 크롬 주소창에서 `chrome://inspect/#remote-debugging` 활성화 확인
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
# 1) CSV 스키마·단위 오타·급등락 이상치 검증
python3 scripts/validate_data.py

# 2) 전체 요약, 주간 요약본, 단지별 페이지, Chart.js 차트, mkdocs.yml nav 재생성
python3 scripts/build_docs.py

# 3) 로컬 미리보기 (선택)
mkdocs serve
```

---

## 3. 커밋 & GitHub Pages 자동 배포

```bash
git add config/ data/ notes/ docs/ mkdocs.yml
git commit -m "data: update weekly prices (2026-W51)"
git push origin main
```

`main` 브랜치에 push되면 `.github/workflows/pages.yml`이 자동으로 검증 → 빌드 → GitHub Pages 배포를 수행합니다.
