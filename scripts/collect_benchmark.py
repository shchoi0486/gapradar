#!/usr/bin/env python3
"""AppRadar 벤치마킹(잘된 인기앱) 수집기.

scripts/seed_benchmark.json 의 앱(평점 4.2★+ · 설치 1M+ · 리뷰 다수)을 Google Play 공개 데이터에서
실제로 수집해 scripts/.cache(또는 --research-dir)의 주간 파이프라인 원본 파일에 합칩니다.

- 앱 상세 1회 + 리뷰 7회(앱당):
    1★ 60 최신(NEWEST) · 2★ 40 최신 · 3★ 60 유용(MOST_RELEVANT)
    4★ 100 유용 · 5★ 100 유용 · 5★ 80 최신  → 4~5★ 강점 리뷰를 촘촘히 확보
- 모든 요청 사이 1.0~1.5초 랜덤 간격, HTTP 429 시 8초×시도 횟수 지수 백오프(최대 4회).
- 앱 1개 끝날 때마다 원본 파일을 저장하므로 중간에 멈춰도 다시 실행하면 이어서 수집합니다.

사용:
  python3 scripts/collect_benchmark.py --slice 0:15
  python3 scripts/collect_benchmark.py                # 전체
"""
import argparse, json, os, random, shutil, sys, time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
KST = timezone(timedelta(hours=9))
PACE_MIN, PACE_MAX = 1.0, 1.5
BACKOFF_BASE = 8
MAX_RETRIES = 4

# (score, count, sort) — benchmark apps: rich 4~5★ strength sample
BENCH_PLAN = [
    (5, 100, "relevant"),
    (5, 80, "newest"),
    (4, 100, "relevant"),
    (3, 60, "relevant"),
    (2, 40, "newest"),
    (1, 60, "newest"),
]
APP_FIELDS = ("title", "developer", "developerWebsite", "score", "ratings", "reviews", "minInstalls", "realInstalls",
              "histogram", "price", "offersIAP", "containsAds", "inAppProductPrice", "lastUpdatedOn", "released",
              "version", "url", "genre")


def log(msg):
    print(f"[{datetime.now(KST).strftime('%H:%M:%S')}] {msg}", flush=True)


def pace(extra=0.0):
    time.sleep(PACE_MIN + random.random() * (PACE_MAX - PACE_MIN) + extra)


def with_retry(fn, label, stats):
    for attempt in range(MAX_RETRIES):
        try:
            res = fn()
            stats["requests"] += 1
            return res
        except Exception as e:  # noqa: BLE001
            msg = repr(e)[:220]
            is429 = "429" in msg
            stats["errors"].append({"label": label, "attempt": attempt, "err": msg, "rate429": is429})
            if is429:
                stats["rate429"] += 1
            wait = BACKOFF_BASE * (attempt + 1) * (1.5 if is429 else 1.0)
            log(f"  retry {attempt + 1}/{MAX_RETRIES} {label}: {msg} — sleep {wait:.0f}s")
            time.sleep(wait)
    return None


def clean_review(r):
    at = r.get("at")
    return {
        "reviewId": r.get("reviewId"),
        "score": int(r.get("score") or 0),
        "content": r.get("content") or "",
        "at": at.strftime("%Y-%m-%d") if hasattr(at, "strftime") else at,
        "thumbsUpCount": r.get("thumbsUpCount") or 0,
        "appVersion": r.get("appVersion"),
        "replyContent": (r.get("replyContent") or "")[:500],
    }


def prep_cache(research):
    os.makedirs(research, exist_ok=True)
    src_dir = os.path.abspath(os.path.join(HERE, "..", "..", "app-gap-research"))
    for name in ("selected_apps.json", "raw_reviews.json", "raw_reviews_high.json", "raw_suggest.json", "opportunities_top5.json"):
        dst = os.path.join(research, name)
        src = os.path.join(src_dir, name)
        if not os.path.exists(dst) and os.path.exists(src):
            shutil.copyfile(src, dst)
            log(f"copied {name} from app-gap-research")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--research-dir", default=os.path.join(HERE, ".cache"))
    ap.add_argument("--slice", default="", help="start:end (seed_benchmark.json 인덱스)")
    ap.add_argument("--skip-detail", action="store_true")
    args = ap.parse_args()
    research = os.path.abspath(args.research_dir)
    prep_cache(research)

    from google_play_scraper import app as gp_app, reviews, Sort
    SORTS = {"relevant": Sort.MOST_RELEVANT, "newest": Sort.NEWEST}

    seed = json.load(open(os.path.join(HERE, "seed_benchmark.json"), encoding="utf-8"))
    start, end = 0, len(seed)
    if args.slice:
        a, b = args.slice.split(":")
        start, end = int(a or 0), int(b or len(seed))
    todo = seed[start:end]

    sel_path = os.path.join(research, "selected_apps.json")
    low_path = os.path.join(research, "raw_reviews.json")
    high_path = os.path.join(research, "raw_reviews_high.json")
    selected = json.load(open(sel_path, encoding="utf-8"))
    raw_low = json.load(open(low_path, encoding="utf-8"))
    raw_high = json.load(open(high_path, encoding="utf-8"))
    by_id = {a["appId"]: i for i, a in enumerate(selected)}

    stats = {"started": datetime.now(KST).isoformat(), "requests": 0, "rate429": 0, "errors": [], "apps": []}
    t0 = time.time()
    for i, e in enumerate(todo, start=start):
        aid = e["appId"]
        if raw_low.get(aid) or raw_high.get(aid):
            log(f"{i + 1}/{len(seed)} {aid} — 이미 수집됨, 건너뜀")
            continue
        lang, country = e["_locale"]
        rec = dict(e)

        if not args.skip_detail:
            d = with_retry(lambda: gp_app(aid, lang=lang, country=country), f"app:{aid}", stats)
            if d:
                for k in APP_FIELDS:
                    if d.get(k) is not None:
                        rec[k] = d[k]
            pace()

        low_rows, high_rows = [], []
        for score, cnt, sk in BENCH_PLAN:
            def _rv(score=score, cnt=cnt, sk=sk):
                return reviews(aid, lang=lang, country=country, sort=SORTS[sk], count=cnt, filter_score_with=score)[0]
            rv = with_retry(_rv, f"reviews:{aid}:{score}:{sk}", stats)
            rows = rv or []
            if score <= 2:
                low_rows.extend(rows)
            else:
                high_rows.extend(rows)
            pace()
        raw_low[aid] = [clean_review(r) for r in low_rows]
        raw_high[aid] = [clean_review(r) for r in high_rows]

        if aid in by_id:
            for k, v in rec.items():
                if k not in ("_locale",):
                    selected[by_id[aid]][k] = v
            selected[by_id[aid]]["_locale"] = [lang, country]
        else:
            by_id[aid] = len(selected)
            selected.append(rec)

        # 저장(앱 단위 체크포인트)
        json.dump(selected, open(sel_path, "w", encoding="utf-8"), ensure_ascii=False)
        json.dump(raw_low, open(low_path, "w", encoding="utf-8"), ensure_ascii=False)
        json.dump(raw_high, open(high_path, "w", encoding="utf-8"), ensure_ascii=False)
        stats["apps"].append(aid)
        log(f"{i + 1}/{len(seed)} {aid} — low={len(raw_low[aid])} high={len(raw_high[aid])} req={stats['requests']} err={len(stats['errors'])} elapsed={time.time() - t0:.0f}s")

    stats["ended"] = datetime.now(KST).isoformat()
    stats["seconds"] = round(time.time() - t0, 1)
    json.dump(stats, open(os.path.join(research, f"benchmark_stats_{start}_{end}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"done slice {start}:{end} · requests={stats['requests']} · 429={stats['rate429']} · errors={len(stats['errors'])} · {stats['seconds']}s")


if __name__ == "__main__":
    main()
