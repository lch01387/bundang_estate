"""4-way parallel weekly collection workflow for Antigravity `run_workflow`.

Prerequisites:
  1. Run `./scripts/setup_mcp_chrome_pool.sh` once (registers MCP servers chrome-1..chrome-4)
     and start a session where those MCP tools are loaded.
  2. Start the dedicated 4-Chrome pool before running:
       ./scripts/start_chrome_pool.sh
  3. Invoke via Antigravity `run_workflow`:
       run_workflow(
         ScriptPath="/Users/user/Desktop/부동산/scripts/collect_weekly_workflow.py",
         Cwd="/Users/user/Desktop/부동산",
         Args={"week": "2026-W52", "date": "2026-12-27", "workers": 4, "model": "flash"}
       )
  4. Stop Chrome pool when done:
       ./scripts/stop_chrome_pool.sh
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import time
from pathlib import Path
from typing import Any

ROOT = Path.cwd()
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"


def load_complexes_stdlib(path: Path) -> list[dict[str, Any]]:
    """Zero-dependency parser for config/complexes.yaml (works on system python3 without PyYAML)."""
    complexes: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    in_areas = False
    cur_area: dict[str, Any] | None = None

    def parse_val(raw: str) -> Any:
        s = raw.strip()
        if not s or s == "null":
            return None
        if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
            return s[1:-1]
        if s == "true":
            return True
        if s == "false":
            return False
        try:
            return int(s)
        except ValueError:
            pass
        try:
            return float(s)
        except ValueError:
            return s

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 2 and stripped.startswith("- "):
            cur = {"tracked_areas": []}
            complexes.append(cur)
            in_areas = False
            cur_area = None
            k, _, v = stripped[2:].partition(":")
            cur[k.strip()] = parse_val(v)
        elif cur is not None and indent == 4:
            if stripped == "tracked_areas:":
                in_areas = True
                cur_area = None
            else:
                in_areas = False
                cur_area = None
                if ":" in stripped:
                    k, _, v = stripped.partition(":")
                    if v.strip():
                        cur[k.strip()] = parse_val(v)
        elif cur is not None and in_areas and indent == 6 and stripped.startswith("- "):
            cur_area = {}
            cur["tracked_areas"].append(cur_area)
            k, _, v = stripped[2:].partition(":")
            cur_area[k.strip()] = parse_val(v)
        elif cur_area is not None and in_areas and indent == 8 and ":" in stripped:
            k, _, v = stripped.partition(":")
            cur_area[k.strip()] = parse_val(v)

    return complexes

CSV_COLUMNS = [
    "date",
    "week",
    "complex_id",
    "area_type",
    "sale_min_normal",
    "sale_min_normal_dong",
    "sale_min_normal_floor",
    "sale_min_normal_note",
    "sale_min_normal_move_in",
    "sale_min_normal_tenant",
    "sale_min_special",
    "sale_min_special_dong",
    "sale_min_special_floor",
    "sale_min_special_note",
    "sale_min_special_move_in",
    "sale_min_special_tenant",
    "sale_max",
    "sale_count",
    "jeonse_min_normal",
    "jeonse_min_normal_dong",
    "jeonse_min_normal_floor",
    "jeonse_min_normal_note",
    "jeonse_min_special",
    "jeonse_min_special_dong",
    "jeonse_min_special_floor",
    "jeonse_min_special_note",
    "jeonse_count",
    "kb_price",
    "kb_jeonse",
    "reb_price",
    "reb_jeonse",
    "last_trade_price",
    "last_trade_date",
    "last_trade_floor",
    "last_trade_type",
    "note",
]

ROW_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "complex_id": {"type": "string"},
        "area_type": {"type": "string"},
        "sale_min_normal": {"type": ["integer", "null"]},
        "sale_min_normal_dong": {"type": "string"},
        "sale_min_normal_floor": {"type": "string"},
        "sale_min_normal_note": {"type": "string"},
        "sale_min_normal_move_in": {"type": "string"},
        "sale_min_normal_tenant": {"type": "string"},
        "sale_min_special": {"type": ["integer", "null"]},
        "sale_min_special_dong": {"type": "string"},
        "sale_min_special_floor": {"type": "string"},
        "sale_min_special_note": {"type": "string"},
        "sale_min_special_move_in": {"type": "string"},
        "sale_min_special_tenant": {"type": "string"},
        "sale_max": {"type": ["integer", "null"]},
        "sale_count": {"type": ["integer", "null"]},
        "jeonse_min_normal": {"type": ["integer", "null"]},
        "jeonse_min_normal_dong": {"type": "string"},
        "jeonse_min_normal_floor": {"type": "string"},
        "jeonse_min_normal_note": {"type": "string"},
        "jeonse_min_special": {"type": ["integer", "null"]},
        "jeonse_min_special_dong": {"type": "string"},
        "jeonse_min_special_floor": {"type": "string"},
        "jeonse_min_special_note": {"type": "string"},
        "jeonse_count": {"type": ["integer", "null"]},
        "kb_price": {"type": ["integer", "null"]},
        "kb_jeonse": {"type": ["integer", "null"]},
        "reb_price": {"type": ["integer", "null"]},
        "reb_jeonse": {"type": ["integer", "null"]},
        "last_trade_price": {"type": ["integer", "null"]},
        "last_trade_date": {"type": "string"},
        "last_trade_floor": {"type": "string"},
        "last_trade_type": {"type": "string"},
        "note": {"type": "string"},
    },
    "required": [
        "complex_id",
        "area_type",
        "sale_min_normal",
        "sale_count",
        "note",
    ],
}

WORKER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "worker_id": {"type": "integer"},
        "rows": {"type": "array", "items": ROW_SCHEMA},
        "errors": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["worker_id", "rows", "errors"],
}

# --- Parse inputs ---
today = dt.date.today()
iso_year, iso_week, _ = today.isocalendar()
target_date = str(args.get("date") or today.isoformat())
target_week = str(args.get("week") or f"{iso_year}-W{iso_week:02d}")
num_workers = max(1, min(4, int(args.get("workers") or 4)))
worker_model = str(args.get("model") or "flash")
only_ids = set(args.get("complex_ids") or [])
write_csv = bool(args.get("write_csv", True))

phase("Load targets and shard across Chrome pool")
all_complexes = args.get("complexes") or load_complexes_stdlib(COMPLEXES_PATH)
complexes = list(all_complexes)
if only_ids:
    complexes = [c for c in complexes if c["id"] in only_ids]

if not complexes:
    raise RuntimeError("No matching complexes found in config/complexes.yaml")

# Balance shards by individual (complex, area) pair so multi-area complexes don't bottleneck 1 worker
area_items: list[tuple[dict[str, Any], dict[str, Any]]] = []
for c in complexes:
    for a in c.get("tracked_areas", []):
        area_items.append((c, a))

worker_cnt = min(num_workers, len(area_items))
raw_buckets: list[list[tuple[dict[str, Any], dict[str, Any]]]] = [[] for _ in range(worker_cnt)]
for idx, pair in enumerate(area_items):
    raw_buckets[idx % worker_cnt].append(pair)

# Regroup each worker's assigned (complex, area) pairs into complex objects
buckets: list[list[dict[str, Any]]] = []
for rb in raw_buckets:
    by_cid: dict[str, dict[str, Any]] = {}
    for c, a in rb:
        cid = c["id"]
        if cid not in by_cid:
            by_cid[cid] = {**c, "tracked_areas": []}
        by_cid[cid]["tracked_areas"].append(a)
    buckets.append(list(by_cid.values()))

for idx, b in enumerate(buckets, start=1):
    labels = [
        f"{c['name']}[{','.join(str(a['area_type']) for a in c['tracked_areas'])}]"
        for c in b
    ]
    log(f"Worker chrome-{idx} (port {9320 + idx}): {', '.join(labels)}")


def build_worker_prompt(worker_idx: int, assigned: list[dict[str, Any]]) -> str:
    mcp_name = f"chrome-{worker_idx}"
    target_json = json.dumps(
        [
            {
                "complex_id": c["id"],
                "name": c["name"],
                "complex_type": c.get("complex_type", "아파트"),
                "naver_url": c["naver_url"],
                "tracked_areas": [
                    {
                        "area_type": a["area_type"],
                        "naver_area_label": a.get("naver_area_label", ""),
                        "naver_pyeong_no": a.get("naver_pyeong_no"),
                        "sale_url": (
                            f"{c['naver_url']}?tab=article&articleTradeTypes=A1&articlePyeongTypeNumbers={a['naver_pyeong_no']}"
                            if a.get("naver_pyeong_no")
                            else c["naver_url"]
                        ),
                        "jeonse_url": (
                            f"{c['naver_url']}?tab=article&articleTradeTypes=B1&articlePyeongTypeNumbers={a['naver_pyeong_no']}"
                            if a.get("naver_pyeong_no") and c.get("complex_type", "아파트") == "아파트"
                            else None
                        ),
                        "price_url": (
                            f"{c['naver_url']}?tab=transaction&transactionPyeongTypeNumber={a['naver_pyeong_no']}&transactionTradeType=A1"
                            if a.get("naver_pyeong_no")
                            else c["naver_url"]
                        ),
                    }
                    for a in c.get("tracked_areas", [])
                ],
            }
            for c in assigned
        ],
        ensure_ascii=False,
        indent=2,
    )
    return f"""You are Chrome Worker #{worker_idx} collecting weekly Korean apartment market data for `{target_week}` (as of `{target_date}`).

STRICT BROWSER ISOLATION & SPEED PROTOCOL:
- ONLY use MCP tools belonging to `{mcp_name}` (dedicated Chrome on port {9320 + worker_idx}).
- NEVER call tools from other `chrome-*` servers.
- First call `list_pages` on `{mcp_name}` (`{{}}`) to get the active `pageId` (it may not be 1 after a Chrome restart), then reuse that `pageId` for all calls!
- Do NOT take screenshots! Use `navigate_page` + `evaluate_script` (with `waitForStableDom: false`) to read rendered text super fast!
- Tool schemas (exact args):
  - `list_pages`: `{{}}`
  - `navigate_page`: `{{"pageId": <ID>, "type": "url", "url": "<URL>"}}`
  - `evaluate_script`: `{{"pageId": <ID>, "waitForStableDom": false, "function": "() => ..."}}`
  - You can click the `"가격순"` sort button inside `evaluate_script` (find button whose textContent includes `'가격순'`, click it once, wait 600ms, then read the listing panel text) so listings are sorted lowest-price-first in ONE call!
- Do NOT bypass any CAPTCHA, anti-bot challenge, or access control. If blocked, stop that complex and record the message in `errors`.

COLLECTION RULES (apply to every assigned complex & tracked area):
1. For each tracked area, navigate directly to `sale_url`, click `"가격순"` (lowest price first) if not already sorted lowest-first, and read listing text via `evaluate_script` (note `fin.land.naver.com` has 동일매물 묶기 ON by default).
2. If `jeonse_url` is not null (`complex_type == "아파트"`), navigate to `jeonse_url`, sort lowest-price-first (`가격순`), and read jeonse listings. (For `아파트분양권`, leave jeonse prices null and `jeonse_count: 0`.)
3. Navigate to `price_url`:
   - Read KB시세 (`kb_price`, `kb_jeonse` — click the `"KB부동산"` tab button inside `evaluate_script` if `"한국부동산원"` is selected by default!) and 한국부동산원 시세 (`reb_price`, `reb_jeonse`).
   - For `complex_type == "아파트"`: leave `last_trade_*` empty/null (handled in 2 seconds by official MOLIT API script!).
   - For `complex_type == "아파트분양권"`: also read `last_trade_price`, `last_trade_date` (YYYY-MM-DD), `last_trade_floor`, `last_trade_type` (입주권/분양권).
4. **All prices MUST be integers in 만원 (manwon)** — e.g. 15억 5,000만 → `155000`, 7억 8,000만 → `78000`. Use `null` if unavailable.
5. **일반 vs 저층·특수 분리 기준**:
   - `sale_min_normal`: Lowest asking price among **4층 이상(중·고층)** listings. **Include 일반 급매, 세낀 매물(세안고/임대승계), and move-in > 6 months away** in normal listings!
   - `sale_min_special`: Lowest asking price ONLY for **저층(1~3층)** or **거래·세금·법적 특수조건 (양도세 매수부담, 경매/공매, 지분매매, 조건부 거래)** when strictly lower than `sale_min_normal` (otherwise `null`).
6. **Mandatory DB detail recording**:
   - Record `dong`, `floor`, `note` for the representative lowest listings.
   - If move-in date is **more than 6 months after `{target_date}`**, record it in `*_move_in` (otherwise `""`).
   - If the broker description mentions **세안고 / 세낀 / 세입자 / 전세안고 / 임대승계**, record it in `*_tenant` (otherwise `""`).

ASSIGNED COMPLEXES:
{target_json}

Return `worker_id: {worker_idx}`, `rows` (one entry per assigned `(complex_id, area_type)`), and `errors` via `finish`."""


t_start = time.monotonic()
phase(f"Collect {len(complexes)} complexes across {len(buckets)} parallel Chrome workers ({worker_model})")
worker_tasks = [(idx + 1, b) for idx, b in enumerate(buckets)]
worker_results = await parallel(
    worker_tasks,
    lambda item: agent(
        build_worker_prompt(item[0], item[1]),
        schema=WORKER_SCHEMA,
        role=f"Chrome-{item[0]} Collector",
        type_name="self",
        model=worker_model,
    ),
)
browser_elapsed_sec = round(time.monotonic() - t_start, 2)
log(f"Parallel browser collection completed in {browser_elapsed_sec}s across {len(buckets)} worker(s).")

phase("Merge results into weekly CSV")
all_errors: list[str] = []
collected_by_key: dict[tuple[str, str], dict[str, Any]] = {}

for res in worker_results:
    all_errors.extend(res.get("errors") or [])
    for r in res.get("rows") or []:
        key = (r["complex_id"], r["area_type"])
        row = {col: "" for col in CSV_COLUMNS}
        row["date"] = target_date
        row["week"] = target_week
        for col in CSV_COLUMNS[2:]:
            val = r.get(col)
            row[col] = "" if val is None else str(val)
        collected_by_key[key] = row

log(f"Collected {len(collected_by_key)} row(s), {len(all_errors)} error(s).")
for err in all_errors:
    log(f"[ERROR] {err}")

csv_path = WEEKLY_DIR / f"{target_week}.csv"
if write_csv and collected_by_key:
    WEEKLY_DIR.mkdir(parents=True, exist_ok=True)
    # Preserve existing rows for other complexes if partial update (only_ids)
    merged: dict[tuple[str, str], dict[str, str]] = {}
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            for existing in csv.DictReader(f):
                merged[(existing["complex_id"], existing["area_type"])] = existing
    merged.update(collected_by_key)

    # Order rows consistently by config/complexes.yaml order
    ordered_keys: list[tuple[str, str]] = []
    for c in all_complexes:
        for a in c.get("tracked_areas", []):
            k = (c["id"], str(a["area_type"]))
            if k in merged:
                ordered_keys.append(k)
    for k in merged:
        if k not in ordered_keys:
            ordered_keys.append(k)

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for k in ordered_keys:
            writer.writerow({col: merged[k].get(col, "") for col in CSV_COLUMNS})

    log(f"Wrote {len(ordered_keys)} row(s) to {csv_path}")

print(json.dumps({"week": target_week, "rows": len(collected_by_key), "browser_elapsed_sec": browser_elapsed_sec, "errors": all_errors, "csv": str(csv_path)}, ensure_ascii=False))
