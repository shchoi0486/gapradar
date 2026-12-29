#!/usr/bin/env python3
"""AppRadar 주간 자동 수집 파이프라인 (서버비 0원 · GitHub Actions 전용).

동작
1. 시드(scripts/seed_apps.json) 73개 앱의 상세 정보(평점·리뷰 수·히스토그램)를 새로 읽는다.
2. 별점별 리뷰를 수집한다 — 1★·2★ 최신순(NEWEST 100/50) + 5★·4★·3★ 유용순(MOST_RELEVANT 60/50/60).
   모든 요청 사이에 1.0~1.5초 랜덤 간격, HTTP 429면 8초×시도 횟수 지수 백오프(최대 4회).
3. Google 자동완성(수요 신호)을 같은 간격으로 다시 읽는다.
4. build_data.py 로 data/{apps.json, meta.json, reviews/*.json} 을 재생성한다.
5. --commit 이면 data/ 변경분을 커밋·푸시한다.

사용 예
  python3 scripts/weekly-update.py --commit
  python3 scripts/weekly-update.py --skip-collect --out /tmp/gapradar-out   # 기존 수집본으로 데이터만 재빌드
  python3 scripts/weekly-update.py --collect-limit 2 --out /tmp/test --no-suggest  # 빠른 연결 테스트
"""
import argparse, json, os, random, shutil, subprocess, sys, time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
KST = timezone(timedelta(hours=9))
PACE_MIN, PACE_MAX = 1.0, 1.5
BACKOFF_BASE = 8          # seconds × attempt
MAX_RETRIES = 4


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


def refresh_suggest(research, stats, limit=None):
    try:
        import requests
    except Exception:  # noqa: BLE001
        log("requests 없음 — 자동완성 갱신 건너뜀")
        return
    seed = json.load(open(os.path.join(HERE, "seed_suggest.json"), encoding="utf-8"))
    existing = {}
    path = os.path.join(research, "raw_suggest.json")
    if os.path.exists(path):
        try:
            for e in json.load(open(path, encoding="utf-8")):
                existing[(e.get("q") or "").lower()] = e.get("suggestions") or []
        except Exception:  # noqa: BLE001
            pass
    out, url = [], "https://suggestqueries.google.com/complete/search"
    for i, e in enumerate(seed):
        if limit and i >= limit:
            break
        q = e["q"]
        hl = "ko" if e.get("lang") == "ko" else "en"
        gl = "kr" if hl == "ko" else "us"
        res = with_retry(lambda q=q, hl=hl, gl=gl: requests.get(url, params={"client": "firefox", "hl": hl, "gl": gl, "q": q}, timeout=15), f"suggest:{q}", stats)
        sug = existing.get(q.lower(), [])
        if res is not None and res.status_code == 200:
            try:
                data = res.json()
                if len(data) > 1 and isinstance(data[1], list):
                    sug = data[1]
            except Exception:  # noqa: BLE001
                pass
        out.append({"lang": e.get("lang") or hl, "q": q, "suggestions": sug})
        pace()
    if out:
        json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        log(f"suggest refreshed: {len(out)} queries")


def collect(apps, research, stats, limit=None, no_suggest=False):
    from google_play_scraper import app as gp_app, reviews, Sort

    if not no_suggest:
        refresh_suggest(research, stats, limit=(8 if limit else None))

    bench_seed = json.load(open(os.path.join(HERE, "seed_benchmark.json"), encoding="utf-8"))
    bench_ids = {e["appId"] for e in bench_seed}

    selected, raw_low, raw_high = [], {}, {}
    for i, a in enumerate(apps):
        if limit and i >= limit:
            break
        aid = a["appId"]
        lang, country = a["_locale"]
        # 벤치마킹 앱(평점 4.2★+·설치 1M+)은 4~5★ 강점 리뷰를 더 촘촘히 수집
        low_plan = ((1, 60), (2, 40)) if aid in bench_ids else ((1, 100), (2, 50))
        high_plan = ((5, 100), (4, 100), (3, 60)) if aid in bench_ids else ((5, 60), (4, 50), (3, 60))
        high_newest_plan = ((5, 80),) if aid in bench_ids else ()

        def _app(aid=aid, lang=lang, country=country):
            return gp_app(aid, lang=lang, country=country)

        d = with_retry(_app, f"app:{aid}", stats)
        if d:
            for k in ("title", "developer", "developerWebsite", "score", "ratings", "reviews", "minInstalls", "realInstalls",
                      "histogram", "price", "offersIAP", "containsAds", "inAppProductPrice", "lastUpdatedOn", "released",
                      "version", "url", "genre"):
                if d.get(k) is not None:
                    a[k] = d[k]
        pace()

        low_rows = []
        for score, cnt in low_plan:
            def _low(aid=aid, lang=lang, country=country, score=score, cnt=cnt):
                return reviews(aid, lang=lang, country=country, sort=Sort.NEWEST, count=cnt, filter_score_with=score)[0]
            rv = with_retry(_low, f"reviews:{aid}:{score}", stats)
            low_rows.extend(rv or [])
            pace()
        raw_low[aid] = [clean_review(r) for r in low_rows]

        high_rows = []
        for score, cnt in high_plan:
            def _hi(aid=aid, lang=lang, country=country, score=score, cnt=cnt):
                return reviews(aid, lang=lang, country=country, sort=Sort.MOST_RELEVANT, count=cnt, filter_score_with=score)[0]
            rv = with_retry(_hi, f"reviews:{aid}:{score}", stats)
            high_rows.extend(rv or [])
            pace()
        for score, cnt in high_newest_plan:
            def _hi2(aid=aid, lang=lang, country=country, score=score, cnt=cnt):
                return reviews(aid, lang=lang, country=country, sort=Sort.NEWEST, count=cnt, filter_score_with=score)[0]
            rv = with_retry(_hi2, f"reviews:{aid}:{score}:newest", stats)
            high_rows.extend(rv or [])
            pace()
        raw_high[aid] = [clean_review(r) for r in high_rows]
        selected.append(a)
        log(f"{i + 1}/{min(len(apps), limit or len(apps))} {aid} low={len(raw_low[aid])} high={len(raw_high[aid])} req={stats['requests']} err={len(stats['errors'])}")

    with open(os.path.join(research, "selected_apps.json"), "w", encoding="utf-8") as f:
        json.dump(selected, f, ensure_ascii=False)
    with open(os.path.join(research, "raw_reviews.json"), "w", encoding="utf-8") as f:
        json.dump(raw_low, f, ensure_ascii=False)
    with open(os.path.join(research, "raw_reviews_high.json"), "w", encoding="utf-8") as f:
        json.dump(raw_high, f, ensure_ascii=False)


def run_git(args):
    p = subprocess.run(["git", "-C", ROOT] + args, capture_output=True, text=True)
    if p.returncode != 0 and "nothing to commit" not in (p.stdout + p.stderr):
        log(f"git {' '.join(args)} → rc={p.returncode}: {(p.stderr or p.stdout).strip()[:300]}")
    return p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--research-dir", default=os.environ.get("GAPRADAR_RESEARCH_DIR", os.path.join(HERE, ".cache")))
    ap.add_argument("--out", default=os.path.join(ROOT, "data"))
    ap.add_argument("--skip-collect", action="store_true", help="수집을 건너뛰고 기존 raw 파일로 데이터만 재빌드")
    ap.add_argument("--collect-limit", type=int, default=0, help="연결 테스트용: 앞의 N개 앱만 수집")
    ap.add_argument("--no-suggest", action="store_true", help="자동완성 갱신 건너뜀")
    ap.add_argument("--commit", action="store_true", help="data/ 변경분을 커밋·푸시")
    ap.add_argument("--branch", default="main")
    args = ap.parse_args()

    research = os.path.abspath(args.research_dir)
    os.makedirs(research, exist_ok=True)
    # 시드 준비 (새 클론/CI에서도 바로 동작)
    for src_name, dst_name in (("seed_apps.json", "selected_apps.json"), ("seed_suggest.json", "raw_suggest.json"), ("seed_top5.json", "opportunities_top5.json")):
        dst = os.path.join(research, dst_name)
        if not os.path.exists(dst):
            shutil.copyfile(os.path.join(HERE, src_name), dst)
    # 벤치마킹(잘된 인기앱) 시드도 주간 수집 대상에 합친다
    seed_bench = json.load(open(os.path.join(HERE, "seed_benchmark.json"), encoding="utf-8"))
    sel_path = os.path.join(research, "selected_apps.json")
    sel = json.load(open(sel_path, encoding="utf-8"))
    have = {a["appId"] for a in sel}
    added = 0
    for b in seed_bench:
        if b["appId"] not in have:
            sel.append({"appId": b["appId"], "_locale": b["_locale"], "title": b.get("seedTitle")})
            added += 1
    if added:
        json.dump(sel, open(sel_path, "w", encoding="utf-8"), ensure_ascii=False)
        log(f"benchmark seeds appended to selected_apps: {added}")

    stats = {"started": datetime.now(KST).isoformat(), "requests": 0, "rate429": 0, "errors": []}
    t0 = time.time()
    if not args.skip_collect:
        apps = json.load(open(os.path.join(research, "selected_apps.json"), encoding="utf-8"))
        log(f"collect start: {len(apps)} apps (limit={args.collect_limit or 'all'}), pace {PACE_MIN}–{PACE_MAX}s")
        collect(apps, research, stats, limit=(args.collect_limit or None), no_suggest=args.no_suggest)
        log(f"collect done in {time.time() - t0:.1f}s · requests={stats['requests']} · 429={stats['rate429']} · errors={len(stats['errors'])}")

    # 데이터 재빌드
    import build_data
    log("build data bundle …")
    build_data.main(["--research", research, "--out", os.path.abspath(args.out)])
    stats["ended"] = datetime.now(KST).isoformat()
    stats["seconds"] = round(time.time() - t0, 1)
    try:
        json.dump(stats, open(os.path.join(research, "weekly_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass

    if args.commit:
        out_rel = os.path.relpath(os.path.abspath(args.out), ROOT)
        run_git(["add", out_rel])
        changed = subprocess.run(["git", "-C", ROOT, "diff", "--cached", "--quiet", "--", out_rel]).returncode != 0
        if changed:
            day = datetime.now(KST).strftime("%Y-%m-%d")
            run_git(["commit", "-m", f"chore(data): weekly review collection {day}"])
            run_git(["push", "origin", args.branch])
            log(f"committed & pushed data update ({day})")
        else:
            log("no data change — skip commit")
    log("weekly-update finished")


if __name__ == "__main__":
    main()
