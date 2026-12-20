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
from pathlib import Path
from typing import Any

import yaml

ROOT = Path.cwd()
COMPLEXES_PATH = ROOT / "config" / "complexes.yaml"
WEEKLY_DIR = ROOT / "data" / "weekly"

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
cfg = yaml.safe_load(COMPLEXES_PATH.read_text(encoding="utf-8")) or {}
complexes = cfg.get("complexes", [])
if only_ids:
    complexes = [c for c in complexes if c["id"] in only_ids]

if not complexes:
    raise RuntimeError("No matching complexes found in config/complexes.yaml")

# Balance shards by number of tracked areas (greedy LPT scheduling)
buckets: list[list[dict[str, Any]]] = [[] for _ in range(min(num_workers, len(complexes)))]
bucket_loads = [0] * len(buckets)
for c in sorted(complexes, key=lambda x: len(x.get("tracked_areas", [])), reverse=True):
    min_idx = min(range(len(buckets)), key=lambda i: bucket_loads[i])
    buckets[min_idx].append(c)
    bucket_loads[min_idx] += max(1, len(c.get("tracked_areas", [])))

for idx, b in enumerate(buckets, start=1):
    names = [f"{c['name']}({len(c.get('tracked_areas', []))})" for c in b]
    log(f"Worker chrome-{idx} (port {9320 + idx}): {', '.join(names)}")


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

STRICT BROWSER ISOLATION:
- ONLY use MCP tools belonging to `{mcp_name}` (connected to dedicated Chrome on port {9320 + worker_idx}).
- NEVER call tools from other `chrome-*` servers.
- Do NOT bypass any CAPTCHA, anti-bot challenge, or access control. If blocked, stop that complex and record the message in `errors`.

COLLECTION RULES (apply to every assigned complex & tracked area):
1. Navigate directly to `naver_url` on `{mcp_name}`.
2. For each tracked area (`naver_area_label`), collect **매매 + 전세 only** (skip 월세; for `아파트분양권` before move-in, leave jeonse prices null and `jeonse_count: 0`).
3. Ensure **동일매물 묶기 ON** (default on `fin.land.naver.com`) and sort **낮은가격순**.
4. **All prices MUST be integers in 만원 (manwon)** — e.g. 15억 5,000만 → `155000`, 7억 8,000만 → `78000`. Use `null` if unavailable.
5. **일반 vs 저층·특수 분리 기준**:
   - `sale_min_normal`: Lowest asking price among **4층 이상(중·고층)** listings. **Include 일반 급매, 세낀 매물(세안고/임대승계), and move-in > 6 months away** in normal listings!
   - `sale_min_special`: Lowest asking price ONLY for **저층(1~3층)** or **거래·세금·법적 특수조건 (양도세 매수부담, 경매/공매, 지분매매, 조건부 거래)** when lower than `sale_min_normal` (otherwise `null`).
6. **Mandatory DB detail recording**:
   - Record `dong`, `floor`, `note` for the representative lowest listings.
   - If move-in date is **more than 6 months after `{target_date}`**, record it in `*_move_in` (otherwise `""`).
   - If the broker description mentions **세안고 / 세낀 / 세입자 / 전세안고 / 임대승계**, record it in `*_tenant` (otherwise `""`).
7. Also collect `sale_max`, `sale_count`, `jeonse_min_normal` (+ dong/floor/note), `jeonse_min_special`, `jeonse_count`, `kb_price`, `kb_jeonse`, `reb_price`, `reb_jeonse`.
   - For `complex_type == "아파트"`: you may leave `last_trade_*` empty/null because `scripts/fetch_molit_trades.py --update-week {target_week}` fills all actual trades via official MOLIT API in 2 seconds (do NOT waste clicks opening the 실거래가 tab unless already visible on screen!).
   - For `complex_type == "아파트분양권"`: collect `last_trade_price` / `last_trade_date` / `last_trade_floor` / `last_trade_type` (입주권/분양권) from the page.
8. Minimize unnecessary screenshots; prefer DOM/snapshot extraction so each complex finishes quickly.

ASSIGNED COMPLEXES:
{target_json}

Return `worker_id: {worker_idx}`, `rows` (one entry per assigned `(complex_id, area_type)`), and `errors` via `finish`."""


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
    for c in cfg.get("complexes", []):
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

print(json.dumps({"week": target_week, "rows": len(collected_by_key), "errors": all_errors, "csv": str(csv_path)}, ensure_ascii=False))
