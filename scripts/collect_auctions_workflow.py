"""Parallel court auction collection workflow for Antigravity `run_workflow`.

Queries Korea Supreme Court Auction (`courtauction.go.kr`) per unique court configured
in `config/complexes.yaml` (`물건상세검색` + `매각예정물건` + `매각결과검색`), matches
tracked complexes by `molit_umd_nm` + `auction_keywords`, looks up comparable same-area /
same-floor-band lowest asking prices on Npay 부동산 (`fin.land.naver.com`) when needed,
and updates:
  - `data/auctions/cases.csv`
  - `data/auctions/events.csv`
  - `data/auctions/snapshots/YYYY-Www.csv`

Prerequisites:
  1. ./scripts/start_chrome_pool.sh     (7 workers: chrome-1..4 Npay, chrome-5..7 Auctions)
  2. Invoke via Antigravity `run_workflow` (runs in parallel with collect_weekly_workflow.py!):
       run_workflow(
         ScriptPath="/Users/user/dev/bundang_estate/scripts/collect_auctions_workflow.py",
         Cwd="/Users/user/dev/bundang_estate",
         Args={"week": "2026-W53", "date": "2027-01-02", "worker_offset": 4, "model": "flash"}
       )
     (Pass `"worker_offset": 0` only if running standalone with a 4-Chrome pool.)
  3. ./scripts/stop_chrome_pool.sh
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import subprocess
import time
from pathlib import Path
from typing import Any

ROOT = Path.cwd()
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"
AUCTIONS_DIR = ROOT / "data" / "auctions"
CASES_PATH = AUCTIONS_DIR / "cases.csv"
EVENTS_PATH = AUCTIONS_DIR / "events.csv"
SNAPSHOTS_DIR = AUCTIONS_DIR / "snapshots"

CASE_COLUMNS = [
    "complex_id",
    "court",
    "dept",
    "case_no",
    "item_no",
    "case_type",
    "receipt_date",
    "claim_amount",
    "dividend_deadline",
    "stage",
    "dong_ho",
    "exclusive_m2",
    "land_right_m2",
    "floor_band",
    "matched_area_type",
    "appraisal_price",
    "min_bid_price",
    "min_bid_rate",
    "next_min_bid_price",
    "fail_count",
    "status",
    "auction_date",
    "comp_date",
    "comp_match_type",
    "comp_asking_price",
    "comp_source",
    "comp_asking_note",
    "occupancy_status",
    "special_rights",
    "case_detail_summary",
    "winning_price",
    "winning_rate",
    "note",
    "first_seen_week",
    "last_updated_date",
]

EVENT_COLUMNS = [
    "date",
    "week",
    "court",
    "case_no",
    "item_no",
    "complex_id",
    "status",
    "fail_count",
    "min_bid_price",
    "min_bid_rate",
    "comp_asking_price",
    "winning_price",
    "note",
]

SNAPSHOT_COLUMNS = [
    "date",
    "week",
    "complex_id",
    "window_scope",
    "active_count",
    "pending_count",
    "delta_active",
    "delta_pending",
    "new_count",
    "failed_count",
    "week_new_cases",
    "week_failed_events",
    "week_sold_events",
    "week_withdrawn_events",
    "appraisal_low",
    "appraisal_high",
    "min_bid_low",
    "min_bid_high",
    "avg_min_bid_rate",
    "best_discount_amount",
    "best_discount_pct",
    "avg_discount_pct",
    "sold_count",
    "avg_winning_rate",
]

ACTIVE_STATUSES = {"신건", "유찰", "매각예정", "변경", "재매각"}
PENDING_STATUSES = {"진행대기"}

CASE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "complex_id": {"type": "string"},
        "court": {"type": "string"},
        "dept": {"type": "string"},
        "case_no": {"type": "string"},
        "item_no": {"type": "string"},
        "case_type": {"type": "string"},
        "receipt_date": {"type": "string"},
        "claim_amount": {"type": ["integer", "null"]},
        "dividend_deadline": {"type": "string"},
        "stage": {"type": "string"},
        "dong_ho": {"type": "string"},
        "exclusive_m2": {"type": "string"},
        "land_right_m2": {"type": "string"},
        "floor_band": {"type": "string"},
        "matched_area_type": {"type": "string"},
        "appraisal_price": {"type": ["integer", "null"]},
        "min_bid_price": {"type": ["integer", "null"]},
        "min_bid_rate": {"type": ["number", "null"]},
        "next_min_bid_price": {"type": ["integer", "null"]},
        "fail_count": {"type": ["integer", "null"]},
        "status": {"type": "string"},
        "auction_date": {"type": "string"},
        "comp_date": {"type": "string"},
        "comp_match_type": {"type": "string"},
        "comp_asking_price": {"type": ["integer", "null"]},
        "comp_source": {"type": "string"},
        "comp_asking_note": {"type": "string"},
        "occupancy_status": {"type": "string"},
        "special_rights": {"type": "string"},
        "case_detail_summary": {"type": "string"},
        "winning_price": {"type": ["integer", "null"]},
        "winning_rate": {"type": ["number", "null"]},
        "note": {"type": "string"},
    },
    "required": [
        "complex_id",
        "court",
        "case_no",
        "item_no",
        "dong_ho",
        "floor_band",
        "fail_count",
        "status",
    ],
}

WORKER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "court": {"type": "string"},
        "cases": {"type": "array", "items": CASE_SCHEMA},
        "errors": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["court", "cases", "errors"],
}


def load_complexes(path: Path) -> list[dict[str, Any]]:
    """Load complexes from config/complexes.yaml via PyYAML (fallback to .venv)."""
    try:
        import yaml

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return data.get("complexes", [])
    except ModuleNotFoundError:
        venv_py = ROOT / ".venv" / "bin" / "python"
        out = subprocess.check_output(
            [
                str(venv_py),
                "-c",
                "import json, pathlib, sys, yaml; print(json.dumps(yaml.safe_load(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')) or {}, ensure_ascii=False))",
                str(path),
            ],
            text=True,
        )
        return json.loads(out).get("complexes", [])


today = dt.date.today()
iso_year, iso_week, _ = today.isocalendar()
target_date = str(args.get("date") or today.isoformat())
target_week = str(args.get("week") or f"{iso_year}-W{iso_week:02d}")
worker_model = str(args.get("model") or "flash")
# Default offset=4 uses chrome-5..chrome-7 (ports 9325..9327) so auctions run in parallel with Npay (chrome-1..4).
worker_offset = int(args.get("worker_offset", 4))
# Lookback mode: "weekly" (default: 7-day delta), "onboarding" (1-month active + 6-month sold for new complexes), "baseline" (3-month)
collection_mode = str(args.get("mode") or "weekly")
onboarding_ids = set(args.get("onboarding_complex_ids") or [])

# Detect days elapsed since last auction snapshot so gaps > 7 days are auto-backfilled via apartsearcher.ai
last_snap_date_str: str | None = None
gap_days = 7
if SNAPSHOTS_DIR.exists():
    prev_snaps = sorted(p for p in SNAPSHOTS_DIR.glob("*.csv") if p.stem < target_week)
    if prev_snaps:
        with prev_snaps[-1].open("r", encoding="utf-8", newline="") as f:
            snap_dates = [r.get("date", "").strip() for r in csv.DictReader(f) if r.get("date", "").strip()]
        if snap_dates:
            last_snap_date_str = max(snap_dates)
            try:
                gap_days = (dt.date.fromisoformat(target_date) - dt.date.fromisoformat(last_snap_date_str)).days
            except ValueError:
                gap_days = 7
gap_cutoff_date = (dt.date.fromisoformat(target_date) - dt.timedelta(days=7)).isoformat()

phase("Group tracked complexes by court")
all_complexes = load_complexes(COMPLEXES_PATH)
by_court: dict[str, list[dict[str, Any]]] = {}
for c in all_complexes:
    court = c.get("court")
    if court:
        by_court.setdefault(str(court), []).append(c)

if not by_court:
    raise RuntimeError("No complexes with `court` configured in config/complexes.yaml")

# Load latest weekly prices so workers know tracked-area comparable prices immediately
latest_weekly_prices: dict[tuple[str, str], dict[str, Any]] = {}
weekly_files = sorted(WEEKLY_DIR.glob("*.csv"))
if weekly_files:
    with weekly_files[-1].open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            latest_weekly_prices[(row["complex_id"], row["area_type"])] = {
                "sale_min_normal": int(row["sale_min_normal"]) if row.get("sale_min_normal") else None,
                "sale_min_special": int(row["sale_min_special"]) if row.get("sale_min_special") else None,
                "week": row.get("week", ""),
            }

# Load existing active/pending cases so workers explicitly re-verify them via PGJ159M00.xml
preloaded_existing_cases: list[dict[str, str]] = []
if CASES_PATH.exists():
    with CASES_PATH.open("r", encoding="utf-8", newline="") as f:
        preloaded_existing_cases = list(csv.DictReader(f))

court_list = list(by_court.items())[:3]
for idx, (court_name, clist) in enumerate(court_list, start=1):
    w_num = worker_offset + idx
    log(f"Worker chrome-{w_num} (port {9320 + w_num}, {court_name}): {', '.join(c['name'] for c in clist)}")


def build_court_prompt(worker_idx: int, court_name: str, targets: list[dict[str, Any]]) -> str:
    w_num = worker_offset + worker_idx
    mcp_name = f"chrome-{w_num}"
    existing_for_court = [
        {
            "case_no": r.get("case_no"),
            "item_no": r.get("item_no"),
            "complex_id": r.get("complex_id"),
            "dong_ho": r.get("dong_ho"),
            "status": r.get("status"),
            "auction_date": r.get("auction_date"),
            "dividend_deadline": r.get("dividend_deadline"),
            "stage": r.get("stage"),
        }
        for r in preloaded_existing_cases
        if r.get("court") == court_name and r.get("status") not in ("매각", "취하", "기각", "취소")
    ]
    target_payload = []
    for c in targets:
        areas_info = []
        for a in c.get("tracked_areas", []):
            key = (c["id"], str(a["area_type"]))
            wp = latest_weekly_prices.get(key, {})
            areas_info.append(
                {
                    "area_type": a["area_type"],
                    "exclusive_m2": a.get("exclusive_m2"),
                    "latest_normal_price": wp.get("sale_min_normal"),
                    "latest_special_price": wp.get("sale_min_special"),
                }
            )
        target_payload.append(
            {
                "complex_id": c["id"],
                "name": c["name"],
                "umd_nm": c.get("molit_umd_nm", ""),
                "auction_keywords": c.get("auction_keywords") or [c["name"]],
                "naver_url": c.get("naver_url", ""),
                "tracked_areas": areas_info,
            }
        )

    gap_note = (
        f"- **GAP > 7 DAYS DETECTED** ({gap_days} days since last snapshot `{last_snap_date_str}`): "
        f"query `courtauction.go.kr` for the most recent 7 days (`{gap_cutoff_date}` ~ `{target_date}`) AND "
        f"cross-check BOTH `https://apartsearcher.ai` and `https://richgo.ai` to backfill any sold (`매각`/`낙찰`) cases in the uncovered gap window (`{last_snap_date_str}` ~ `{gap_cutoff_date}`), verifying final disposition (`배당종결`/`매각`, excluding `기각`/`취하`) on `courtauction.go.kr` `PGJ159M00.xml`!\n"
        if last_snap_date_str and gap_days > 7
        else ""
    )

    lookback_instruction = (
        "LOOKBACK POLICY:\n"
        "- Existing tracked complexes: capture all currently active/pending cases AND any changes (new filings, failed bids, newly sold cases, withdrawals) since the last snapshot.\n"
        f"{gap_note}"
        "- Newly onboarded complexes (marked `is_new_complex: true`): perform a **past 1-month initial lookback** for 진행·예정·배당요구종기공고 AND a **past 6-month lookback** for 매각결과(낙찰) by cross-checking BOTH `https://apartsearcher.ai` and `https://richgo.ai` (plus `courtauction.go.kr` `PGJ159M00.xml` to exclude `기각`/`취하`).\n"
        "- Sold backfill mode (`mode == 'sold_backfill'`): cross-check BOTH `https://apartsearcher.ai` and `https://richgo.ai` for **past 6 months** of 매각/낙찰 across all target complexes.\n"
        if collection_mode != "baseline"
        else "LOOKBACK POLICY:\n- Initial baseline: capture **past 3 months** for 진행/예정/배당요구종기공고 and **past 6 months** for 매각결과(낙찰 via `apartsearcher.ai` + `richgo.ai` cross-check).\n"
    )

    return f"""You are Auction Worker #{worker_idx} querying Korea Supreme Court Auction (`courtauction.go.kr`) for court `{court_name}` (as of `{target_date}`, week `{target_week}`).

{lookback_instruction}
STRICT BROWSER PROTOCOL:
- ONLY use MCP tools belonging to `{mcp_name}` (port {9320 + w_num}).
- First call `list_pages` (`{{}}`) to get the active `pageId`, then reuse it.
- Do NOT take screenshots; use `navigate_page` + `evaluate_script` (`waitForStableDom: false`).
- Do NOT bypass any CAPTCHA or access control; if blocked, record in `errors` and stop.

SEARCH STEPS ON `courtauction.go.kr`:
- **W2X NAVIGATION TIP**: If opening a direct `w2xPath` URL triggers `"W2X 파일을 읽어들이는데 실패했습니다"`, navigate to `https://www.courtauction.go.kr/pgj/index.on` first and click the top navigation menu (`경매물건 > 물건상세검색 / 매각예정물건 / 매각결과검색`, `경매공고 > 배당요구종기공고`, `경매사건 > 경매사건검색`).
1. **물건상세검색** (`https://www.courtauction.go.kr/pgj/index.on?w2xPath=/pgj/ui/pgj100/PGJ151F00.xml`):
   - Select court `{court_name}` (`mf_wfm_mainFrame_sbx_rletCortOfc`), 대분류 `건물`, 중분류 `주거용건물`, 소분류 `아파트`, click `mf_wfm_mainFrame_btn_gdsDtlSrch`, set page size to `40` (and paginate if >40).
2. **매각예정물건** (`https://www.courtauction.go.kr/pgj/index.on?w2xPath=/pgj/ui/pgj100/PGJ157M00.xml`):
   - Select court `{court_name}` (`mf_wfm_mainFrame_sbx_dspslSchdGdsCortOfc`), `건물 > 주거용건물 > 아파트`, click `mf_wfm_mainFrame_btn_dspslSchdGdsSrch`, set page size to `40`.
3. **매각결과검색** (`https://www.courtauction.go.kr/pgj/index.on` → 메뉴 `경매물건 > 매각결과검색`, `PGJ158M00.xml`):
   - **7-DAY RETENTION NOTE**: `courtauction.go.kr` only retains sold results for **7 days** after the sale date (no date-range search). For regular weekly runs (past 7 days), query `courtauction.go.kr` directly.
   - **6-MONTH SOLD HISTORY BACKFILL / ONBOARDING**: For newly onboarded complexes (`is_new_complex: true`), `mode == "sold_backfill"`, or `gap_days > 7`, cross-check BOTH **`https://apartsearcher.ai`** (strong Seoul & recent Gyeonggi coverage) and **`https://richgo.ai`** (strong historical Gyeonggi coverage) for residential apartment sold (`매각`/`낙찰`) records, and verify final disposition (`배당종결`/`매각`, excluding `기각`/`취하`) on `courtauction.go.kr` `경매사건검색` (`PGJ159M00.xml`).
4. **배당요구종기공고** (`https://www.courtauction.go.kr/pgj/index.on?w2xPath=/pgj/ui/pgj100/PGJ141M00.xml&pgjId=142M01`) — captures **감정평가·배당요구 진행대기** cases BEFORE a sale date is set!
   - Select `소재지(지번주소)` radio (`mf_wfm_mainFrame_rad_srchCond_input_2`) and query each target complex's `umd_nm` (exclude non-residential 상가/근린생활시설).
   - For any matched pending case (or active case), query **경매사건검색** (`PGJ159M00.xml`) to collect rich details: `case_type` (부동산임의경매/강제경매), `receipt_date`, `claim_amount` (만원), `dividend_deadline`, `stage`, `occupancy_status` (임차인·근저당·가압류 요약), `special_rights`, `case_detail_summary`.

MATCHING & COMPARABLE ASKING PRICE RULES:
- Match a listing to a target complex ONLY when BOTH its address contains `umd_nm` (법정동) AND ALL `auction_keywords` match (avoid false positives like 상가/근린생활시설 or neighboring complex lot numbers!).
- Collect ALL floor-area types within matched complexes (do NOT filter out non-tracked areas!).
- **All prices MUST be integers in 만원 (manwon)** (divide 원 by 10,000, e.g. `1,400,000,000원` → `140000`).
- Set `floor_band`: `"저층(1~3층)"` if floor is 1~3층, else `"일반(4층+)"`.
- Set `status`: `"신건"` (유찰 0회 진행), `"유찰"` (유찰 1회+), `"매각예정"`, `"진행대기"` (감정평가·배당요구 진행 중), `"매각"`, `"취하"`, or `"변경"`. Always record integer `fail_count` (`0` for 신건/진행대기).
- Set `next_min_bid_price`: if active (`신건`/`유찰`), calculate 80% of current `min_bid_price` (rounded to 만원) as next-round projected minimum bid.
- **CRITICAL — Same-period comparable asking price (`comp_asking_price`, `comp_date`, `comp_match_type`)**:
  - **2-MONTH CUTOFF FOR SOLD CASES**: For `status == "매각"` (sold) cases, ONLY look up / populate `comp_asking_price` if `auction_date` is within **2 months (60 days)** of `{target_date}`! If a sold case is older than 2 months, leave `comp_asking_price`, `comp_source`, `comp_match_type` as `null` (do NOT waste time querying Npay for >2-month old sales).
  - For active cases and sold cases within 2 months: set `comp_date` to `"{target_date}"` (동기간 비교 기준일).
  - If the auction item's `exclusive_m2` matches one of `tracked_areas` (within ±0.15㎡): set `matched_area_type`, `comp_match_type: "동일조건"`, `comp_source: "주간DB(동일평형)"`, and use `latest_special_price` (for `저층(1~3층)` if present) or `latest_normal_price` (for `일반(4층+)`).
  - If the auction item is a **non-tracked area** in a matched complex (and has `exclusive_m2` + (`min_bid_price` or recent `winning_price`)): navigate on `{mcp_name}` to that complex's `naver_url`, find that exact `exclusive_m2` (or closest similar area → set `comp_match_type: "유사조건"`), sort 매매 by `가격순`, and record the lowest asking price matching the same `floor_band` (`저층` vs `4층+`) as `comp_asking_price`, `comp_source: "Npay직접조회"`, with a clear `comp_asking_note`!

EXISTING ACTIVE/PENDING CASES TO RE-VERIFY ON `PGJ159M00.xml` (return updated status/details for each):
{json.dumps(existing_for_court, ensure_ascii=False, indent=2)}

TARGET COMPLEXES FOR `{court_name}`:
{json.dumps(target_payload, ensure_ascii=False, indent=2)}

Return `court`, `cases`, and `errors` via `finish`."""


t_start = time.monotonic()
phase(f"Query {len(court_list)} court(s) in parallel ({worker_model})")
worker_tasks = [(idx + 1, court_name, targets) for idx, (court_name, targets) in enumerate(court_list)]
results = await parallel(
    worker_tasks,
    lambda item: agent(
        build_court_prompt(item[0], item[1], item[2]),
        schema=WORKER_SCHEMA,
        role=f"Auction-{item[1]}",
        type_name="self",
        model=worker_model,
    ),
)
elapsed = round(time.monotonic() - t_start, 2)
log(f"Auction collection finished in {elapsed}s across {len(court_list)} court(s).")

phase("Merge cases, append state-change events, and write weekly snapshot")
AUCTIONS_DIR.mkdir(parents=True, exist_ok=True)
SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)

existing_cases: dict[tuple[str, str, str], dict[str, str]] = {}
if CASES_PATH.exists():
    with CASES_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            k = (row["court"], row["case_no"], row["item_no"])
            existing_cases[k] = row

all_errors: list[str] = []
new_events: list[dict[str, str]] = []
collected_count = 0

for res in results:
    all_errors.extend(res.get("errors") or [])
    for c in res.get("cases") or []:
        collected_count += 1
        k = (str(c["court"]), str(c["case_no"]), str(c["item_no"]))
        prev = existing_cases.get(k)
        row = {col: (prev.get(col, "") if prev else "") for col in CASE_COLUMNS}
        for col in CASE_COLUMNS:
            if col in c and c[col] is not None and str(c[col]).strip() != "":
                row[col] = str(c[col])
        row["first_seen_week"] = prev["first_seen_week"] if prev and prev.get("first_seen_week") else target_week
        row["last_updated_date"] = target_date
        if row["comp_asking_price"] and not row["comp_date"]:
            row["comp_date"] = target_date
        if row["comp_asking_price"] and not row["comp_match_type"]:
            row["comp_match_type"] = "동일조건"
        if row["status"] in ACTIVE_STATUSES and row["min_bid_price"] and not row["next_min_bid_price"]:
            row["next_min_bid_price"] = str(round(int(row["min_bid_price"]) * 0.8))

        # Record event if brand new or status/price/fail_count changed
        changed = (
            prev is None
            or prev.get("status") != row["status"]
            or prev.get("min_bid_price") != row["min_bid_price"]
            or prev.get("fail_count") != row["fail_count"]
            or prev.get("winning_price") != row["winning_price"]
        )
        if changed:
            new_events.append(
                {
                    "date": target_date,
                    "week": target_week,
                    "court": row["court"],
                    "case_no": row["case_no"],
                    "item_no": row["item_no"],
                    "complex_id": row["complex_id"],
                    "status": row["status"],
                    "fail_count": row["fail_count"],
                    "min_bid_price": row["min_bid_price"],
                    "min_bid_rate": row["min_bid_rate"],
                    "comp_asking_price": row["comp_asking_price"],
                    "winning_price": row["winning_price"],
                    "note": row["note"] or ("신규 포착" if prev is None else "상태/가격 변동"),
                }
            )
        existing_cases[k] = row

# Write cases.csv sorted by active first, then pending, then closed
sorted_cases = sorted(
    existing_cases.values(),
    key=lambda r: (
        0 if r.get("status") in ACTIVE_STATUSES else (1 if r.get("status") in PENDING_STATUSES else 2),
        r.get("auction_date") or r.get("dividend_deadline") or "9999-99-99",
        r.get("case_no") or "",
    ),
)
with CASES_PATH.open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=CASE_COLUMNS)
    w.writeheader()
    w.writerows(sorted_cases)

# Append events.csv
existing_events: list[dict[str, str]] = []
if EVENTS_PATH.exists():
    with EVENTS_PATH.open("r", encoding="utf-8", newline="") as f:
        existing_events = list(csv.DictReader(f))
existing_events.extend(new_events)
with EVENTS_PATH.open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=EVENT_COLUMNS)
    w.writeheader()
    w.writerows(existing_events)

# Load previous snapshot (strictly earlier than target_week) to compute 1-week deltas
prev_snap_by_complex: dict[str, dict[str, str]] = {}
earlier_snaps = [p for p in sorted(SNAPSHOTS_DIR.glob("*.csv")) if p.stem < target_week]
if earlier_snaps:
    with earlier_snaps[-1].open("r", encoding="utf-8", newline="") as f:
        for srow in csv.DictReader(f):
            prev_snap_by_complex[srow["complex_id"]] = srow

# Group this week's new events by complex_id for weekly change counts
new_events_by_c: dict[str, list[dict[str, str]]] = {}
for ev in new_events:
    new_events_by_c.setdefault(ev["complex_id"], []).append(ev)

# Build weekly per-complex snapshot for trend charts & delta tracking
snap_rows: list[dict[str, str]] = []
for comp in all_complexes:
    cid = comp["id"]
    c_cases = [r for r in sorted_cases if r.get("complex_id") == cid]
    active = [r for r in c_cases if r.get("status") in ACTIVE_STATUSES]
    pending = [r for r in c_cases if r.get("status") in PENDING_STATUSES]
    sold = [r for r in c_cases if r.get("status") == "매각"]

    prev_s = prev_snap_by_complex.get(cid)
    if collection_mode == "baseline":
        window_scope = "초기 3개월 기준"
    elif prev_s is None or cid in onboarding_ids or collection_mode == "onboarding":
        window_scope = "신규편입 1개월"
    else:
        window_scope = "주간 1주 변화"

    delta_active = "" if prev_s is None else str(len(active) - int(prev_s.get("active_count") or 0))
    delta_pending = "" if prev_s is None else str(len(pending) - int(prev_s.get("pending_count") or 0))

    c_evs = new_events_by_c.get(cid, [])
    wk_new = sum(1 for e in c_evs if "신규" in (e.get("note") or ""))
    wk_failed = sum(1 for e in c_evs if e.get("status") == "유찰")
    wk_sold = sum(1 for e in c_evs if e.get("status") in ("매각", "낙찰"))
    wk_withdrawn = sum(1 for e in c_evs if e.get("status") in ("취하", "취소", "변경"))

    new_cnt = sum(1 for r in active if r.get("status") == "신건")
    fail_cnt = sum(1 for r in active if r.get("status") == "유찰")
    appraisals = [int(r["appraisal_price"]) for r in active if r.get("appraisal_price")]
    min_bids = [int(r["min_bid_price"]) for r in active if r.get("min_bid_price")]
    rates = [float(r["min_bid_rate"]) for r in active if r.get("min_bid_rate")]

    disc_pairs: list[tuple[int, float]] = []
    for r in active:
        if r.get("min_bid_price") and r.get("comp_asking_price"):
            mb = int(r["min_bid_price"])
            cp = int(r["comp_asking_price"])
            if cp > 0:
                disc_pairs.append((mb - cp, round((mb / cp - 1) * 100, 1)))

    best_disc_amt = ""
    best_disc_pct = ""
    avg_disc_pct = ""
    if disc_pairs:
        best_pair = min(disc_pairs, key=lambda x: x[1])
        best_disc_amt = str(best_pair[0])
        best_disc_pct = f"{best_pair[1]:.1f}"
        avg_disc_pct = f"{sum(p[1] for p in disc_pairs) / len(disc_pairs):.1f}"

    win_rates = [float(r["winning_rate"]) for r in sold if r.get("winning_rate")]

    snap_rows.append(
        {
            "date": target_date,
            "week": target_week,
            "complex_id": cid,
            "window_scope": window_scope,
            "active_count": str(len(active)),
            "pending_count": str(len(pending)),
            "delta_active": delta_active,
            "delta_pending": delta_pending,
            "new_count": str(new_cnt),
            "failed_count": str(fail_cnt),
            "week_new_cases": str(wk_new),
            "week_failed_events": str(wk_failed),
            "week_sold_events": str(wk_sold),
            "week_withdrawn_events": str(wk_withdrawn),
            "appraisal_low": str(min(appraisals)) if appraisals else "",
            "appraisal_high": str(max(appraisals)) if appraisals else "",
            "min_bid_low": str(min(min_bids)) if min_bids else "",
            "min_bid_high": str(max(min_bids)) if min_bids else "",
            "avg_min_bid_rate": f"{sum(rates)/len(rates):.1f}" if rates else "",
            "best_discount_amount": best_disc_amt,
            "best_discount_pct": best_disc_pct,
            "avg_discount_pct": avg_disc_pct,
            "sold_count": str(len(sold)),
            "avg_winning_rate": f"{sum(win_rates)/len(win_rates):.1f}" if win_rates else "",
        }
    )

snap_path = SNAPSHOTS_DIR / f"{target_week}.csv"
with snap_path.open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=SNAPSHOT_COLUMNS)
    w.writeheader()
    w.writerows(snap_rows)

log(f"Updated cases={len(sorted_cases)}, new_events={len(new_events)}, snapshot={snap_path.name}")
print(json.dumps({"week": target_week, "collected": collected_count, "total_cases": len(sorted_cases), "new_events": len(new_events), "elapsed_sec": elapsed, "errors": all_errors}, ensure_ascii=False))
