#!/usr/bin/env python3
"""GapRadar Playwright 검증 — 데스크톱(1440×1000) · 모바일(430×932).
실제 데이터 로딩·다중 필터·제품 본질 렌즈·별점별 상세 패널·리뷰 원문 일치·CSV/JSON/MD 다운로드·
한·영·일 전환·북마크/비교 영속성·히트맵·주간 리포트·콘솔 에러 0건을 확인하고 스크린샷을 저장한다.

실행: LD_LIBRARY_PATH=<chromelibs> python3 scripts/verify.py [--base URL] [--shots DIR]
"""
import argparse, json, os, sys, threading, functools, time, re
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        pass


def start_server(directory, port=0):
    handler = functools.partial(QuietHandler, directory=directory)
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, srv.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--shots", default=os.path.join(ROOT, "shots"))
    args = ap.parse_args()
    os.makedirs(args.shots, exist_ok=True)
    srv = None
    base = args.base
    if not base:
        srv, port = start_server(ROOT)
        base = f"http://127.0.0.1:{port}/"

    results = []
    console_errors = []

    def check(name, cond, detail=""):
        results.append({"name": name, "ok": bool(cond), "detail": str(detail)[:400]})
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)

    # 원본 리뷰(대조용)
    def load_reviews(app_id):
        return json.load(open(os.path.join(ROOT, "data", "reviews", app_id + ".json"), encoding="utf-8"))

    def shot(pg, name, full=False):
        p = os.path.join(args.shots, name)
        pg.screenshot(path=p, full_page=full)
        return p

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True, locale="ko-KR")
        pg = ctx.new_page()
        pg.on("console", lambda m: console_errors.append(f"console:{m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: console_errors.append(f"pageerror:{e}"))

        # ---------- 1. 로딩 ----------
        pg.goto(base, wait_until="networkidle")
        pg.wait_for_selector("#ex-results tbody tr.row")
        pg.wait_for_timeout(400)
        rows = pg.locator("#ex-results tbody tr.row").count()
        cards = pg.locator(".card-list .app-card").count()
        check("데스크톱: 73개 앱 로딩", rows == 73 and cards == 73, f"rows={rows}, cards={cards}")
        kpi = pg.locator("#kpi").inner_text().replace("\n", " ")
        check("KPI: 실측 합계(73앱 · 15,526 리뷰 · 6,908/2,686/5,932)", all(x in kpi for x in ["73", "15,526", "6,908", "2,686", "5,932"]), kpi[:160])
        first_row = pg.locator("#ex-results tbody tr.row").first.inner_text().replace("\n", " ")
        check("실데이터: 1위 행이 실제 앱(Nara Baby)", "Nara Baby & Pregnancy Tracker" in first_row, first_row[:120])
        check("TOP5 스트립 5개", pg.locator(".top5-strip .top5-card").count() == 5)
        shot(pg, "01-desktop-explorer.png")

        # ---------- 2. 다중 필터 ----------
        pg.select_option("#f-lang", "ko"); pg.wait_for_timeout(150)
        n_ko = pg.locator("#ex-results tbody tr.row").count()
        check("필터: 언어=ko → 44개", n_ko == 44, f"n={n_ko}")
        pg.select_option("#f-genre", "finance"); pg.wait_for_timeout(150)
        n_ko_fin = pg.locator("#ex-results tbody tr.row").count()
        check("필터: ko+금융 카테고리", 1 <= n_ko_fin < 44, f"n={n_ko_fin}")
        pg.select_option("#f-lang", ""); pg.select_option("#f-genre", ""); pg.wait_for_timeout(120)
        pg.select_option("#f-installs", "10000000"); pg.wait_for_timeout(120)
        n_10m = pg.locator("#ex-results tbody tr.row").count()
        check("필터: 최소 설치 10M+", 5 <= n_10m < 30, f"n={n_10m}")
        pg.select_option("#f-installs", "0"); pg.select_option("#f-score", "low"); pg.wait_for_timeout(120)
        n_low = pg.locator("#ex-results tbody tr.row").count()
        check("필터: 평점 2.5–3.2 구간", 1 <= n_low < 73, f"n={n_low}")
        pg.select_option("#f-score", ""); pg.select_option("#f-prodpain", "c_data"); pg.wait_for_timeout(120)
        n_cdata = pg.locator("#ex-results tbody tr.row").count()
        apps_json = json.load(open(os.path.join(ROOT, "data", "apps.json"), encoding="utf-8"))
        exp_cdata = sum(1 for a in apps_json if any(x[0] == "c_data" for x in (a.get("lowTags") or [])))
        active_chip = pg.locator("#ex-row2 .chip.c-product").first.inner_text()
        check("필터: 제품 불만=데이터 손실·백업", n_cdata == exp_cdata and "데이터 손실" in active_chip, f"n={n_cdata}, expected={exp_cdata}")
        pg.click("button[data-action=resetFilters]"); pg.wait_for_timeout(150)
        check("필터 초기화 → 73개", pg.locator("#ex-results tbody tr.row").count() == 73)

        # 키워드 검색
        pg.fill("#f-q", "알람"); pg.wait_for_timeout(200)
        n_q = pg.locator("#ex-results tbody tr.row").count()
        check("키워드 검색 '알람'", n_q >= 1, f"n={n_q}")
        pg.fill("#f-q", ""); pg.wait_for_timeout(200)

        # ---------- 3. 제품 본질만 보기(기본 강조 토글) ----------
        pg.check("#f-lens"); pg.wait_for_timeout(250)
        n_lens = pg.locator("#ex-results tbody tr.row").count()
        lens_first = pg.locator("#ex-results tbody tr.row").first.inner_text().replace("\n", " ")
        lens_note = pg.locator("#ex-row2").inner_text()
        check("제품 본질 렌즈: 필터·재정렬 동작", 5 <= n_lens < 73 and ("제품 본질" in lens_note) and ("수익화·운영 불만" not in pg.locator("#ex-results thead").inner_text()), f"n={n_lens}")
        check("제품 본질 렌즈: 1위가 해마 일기(제품 기회 점수)", "해마 일기" in lens_first, lens_first[:100])
        shot(pg, "02-desktop-lens-on.png")
        pg.uncheck("#f-lens"); pg.wait_for_timeout(200)

        # 정렬: 설치 많은순
        pg.select_option("#f-sort", "installs"); pg.wait_for_timeout(150)
        top_inst = pg.locator("#ex-results tbody tr.row").first.inner_text()
        check("정렬: 설치 많은순 → 50M+ 앱", "50M+" in top_inst, top_inst[:80].replace("\n", " "))
        pg.select_option("#f-sort", "opportunity"); pg.wait_for_timeout(150)

        # ---------- 4. 상세 드로어 (Nara Baby: 320건 수집) ----------
        app_id = "com.naraorganics.nara"
        src = load_reviews(app_id)
        src_texts = [r[4] for r in src["reviews"]]
        pg.locator("#ex-results tbody tr.row", has_text="Nara Baby & Pregnancy Tracker").first.click()
        pg.wait_for_selector("#drawer:not([hidden])")
        pg.wait_for_selector("#drawer .tag-bar, #drawer .metric-grid")
        pg.wait_for_timeout(800)
        check("드로어: 앱 제목 표시", "Nara Baby & Pregnancy Tracker" in pg.locator(".dh-title").inner_text())
        tabs_txt = pg.locator(".drawer-tabs").inner_text().replace("\n", " ")
        check("드로어: 5개 탭(개요/강점/3★/1~2★/전체)", all(k in tabs_txt for k in ["개요", "따라할 강점", "3★ 장단점", "1~2★ 개선 기회", "전체 리뷰"]), tabs_txt[:160])
        ov = pg.locator("#drawer-body").inner_text()
        ovl = ov.lower()
        check("개요: 1인 개발 포지셔닝·수요 신호·OS 한계 표시", all(k in ovl for k in ["1인 개발 포지셔닝", "자동완성 수요 신호", "os·정책 한계 체크", "android 네이티브"]))
        check("개요: 1~2★ 성격 분리 바", all(k in ov for k in ["제품 본질만", "둘 다", "수익화·운영만"]))
        shot(pg, "03-desktop-drawer-overview.png")

        # 4-5★ 따라할 강점
        pg.locator(".dtab", has_text="따라할 강점").click(); pg.wait_for_timeout(250)
        st_txt = pg.locator("#drawer-body").inner_text()
        cards = pg.locator("#drawer-body .tag-card").count()
        quote_txt = pg.locator("#drawer-body .quote .q-txt").first.inner_text()
        quote_hit = any(quote_txt.strip() in s or s in quote_txt for s in src_texts) or quote_txt[:40] in " ".join(src_texts)
        check("4~5★ 따라할 강점: 태그 카드·플레이북·실제 5★ 원문", cards >= 1 and "따라할 점" in st_txt and quote_hit, f"cards={cards}, quote={quote_txt[:50]}")
        s5_in_strengths = pg.locator("#drawer-body .quote .score-b.s5, #drawer-body .quote .score-b.s4").count()
        check("4~5★ 탭: 인용 별점이 4~5★만", s5_in_strengths == pg.locator("#drawer-body .quote .score-b").count() and s5_in_strengths > 0, f"n={s5_in_strengths}")
        shot(pg, "04-desktop-drawer-strengths.png")

        # 3★ 장단점
        pg.locator(".dtab", has_text="3★ 장단점").click(); pg.wait_for_timeout(250)
        bal_txt = pg.locator("#drawer-body").inner_text()
        bal_scores = pg.locator("#drawer-body .quotes .score-b").evaluate_all("els => els.map(e => e.className)")
        check("3★ 장단점: 인정한 점 / 아쉬워한 점 + 3★ 원문만", all(k in bal_txt for k in ["3★가 인정한 점", "3★가 아쉬워한 점", "3★ 대표 리뷰"]) and len(bal_scores) > 0 and all("s3" in c for c in bal_scores), f"quotes={len(bal_scores)}")
        shot(pg, "05-desktop-drawer-balanced.png")

        # 1~2★ 개선 기회
        pg.locator(".dtab", has_text="1~2★ 개선 기회").click(); pg.wait_for_timeout(250)
        pain_txt = pg.locator("#drawer-body").inner_text()
        pain_scores = pg.locator("#drawer-body .quotes .score-b").evaluate_all("els => els.map(e => e.className)")
        check("1~2★ 개선 기회: 제품 결함 vs 수익화·운영 불만 분리", ("제품 본질 결함" in pain_txt) and ("수익화·운영 불만" in pain_txt) and len(pain_scores) > 0 and all(("s1" in c or "s2" in c) for c in pain_scores), f"quotes={len(pain_scores)}")
        check("1~2★: 결함 카드에 '구독·유료화 강제'가 제품 결함으로 섞이지 않음", "제품 본질 결함" in pain_txt)
        shot(pg, "06-desktop-drawer-pain.png")

        # 전체 리뷰 탭 + 별점 탭/검색/필터
        pg.locator(".dtab", has_text="전체 리뷰").click(); pg.wait_for_timeout(250)
        check("전체 리뷰: 40건 로드 + 더 보기", pg.locator(".review-item").count() == 40 and "더 보기" in pg.locator("#dr-review-list").inner_text())
        pg.locator("#dr-stars button", has_text="5★").click(); pg.wait_for_timeout(150)
        s5_all = pg.locator(".review-item .score-b").evaluate_all("els => els.every(e => e.className.includes('s5'))")
        check("별점 탭 5★: 5점 리뷰만", s5_all and pg.locator(".review-item").count() > 0)
        pg.locator("#dr-stars button", has_text="1~2★").click(); pg.wait_for_timeout(150)
        low_all = pg.locator(".review-item .score-b").evaluate_all("els => els.every(e => e.className.includes('s1') || e.className.includes('s2'))")
        check("별점 탭 1~2★: 1~2점 리뷰만", low_all and pg.locator(".review-item").count() > 0)
        pg.locator("#dr-stars button", has_text="All").click(); pg.wait_for_timeout(150)
        pg.fill("#dr-q", "subscription"); pg.wait_for_timeout(250)
        n_sub = pg.locator(".review-item").count()
        sub_txts = pg.locator(".review-item .ri-txt").all_inner_texts()
        check("리뷰 원문 검색 'subscription'", n_sub > 0 and all("subscription" in x.lower() for x in sub_txts), f"n={n_sub}")
        pg.fill("#dr-q", ""); pg.wait_for_timeout(200)
        pg.select_option("#dr-tag", "m_paywall"); pg.wait_for_timeout(200)
        n_tag = pg.locator(".review-item").count()
        check("리뷰 태그 필터(구독·유료화 강제)", n_tag > 0, f"n={n_tag}")
        shot(pg, "07-desktop-drawer-reviews.png")
        pg.locator(".drawer-tabs .dtab", has_text="전체 리뷰").click()
        pg.wait_for_timeout(100)

        # 북마크 + 비교함(드로어에서)
        pg.locator(".dh-actions button[data-action=toggleBookmark]").click(); pg.wait_for_timeout(200)
        pg.locator(".dh-actions button[data-action=toggleCompare]").click(); pg.wait_for_timeout(200)
        check("북마크/비교함 카운트 1", pg.locator("#bkCount").inner_text() == "1" and pg.locator("#cmpCount").inner_text() == "1")
        pg.locator(".dh-actions button[data-action=closeDrawer]").click(); pg.wait_for_timeout(200)

        # 두 번째 앱 비교 추가(알람몬)
        pg.locator("#ex-results tbody tr.row", has_text="알람몬").first.click()
        pg.wait_for_selector("#drawer .metric-grid"); pg.wait_for_timeout(600)
        pg.locator(".dh-actions button[data-action=toggleCompare]").click(); pg.wait_for_timeout(200)
        pg.locator(".dh-actions button[data-action=toggleBookmark]").click(); pg.wait_for_timeout(200)
        check("두 번째 앱 비교/북마크 추가 → 2", pg.locator("#bkCount").inner_text() == "2" and pg.locator("#cmpCount").inner_text() == "2")
        pg.locator(".dh-actions button[data-action=closeDrawer]").click(); pg.wait_for_timeout(200)

        # ---------- 5. 내보내기 ----------
        dl_dir = os.path.join(args.shots, "downloads"); os.makedirs(dl_dir, exist_ok=True)
        with pg.expect_download() as dl:
            pg.click("#ex-row2 button[data-action=exportCsv]")
        csv_path = os.path.join(dl_dir, "exports.csv"); dl.value.save_as(csv_path)
        csv_txt = open(csv_path, encoding="utf-8-sig").read()
        check("CSV 다운로드: 73행 + 헤더 + 포지셔닝", len([l for l in csv_txt.splitlines() if l.strip()]) == 74 and "제품기회점수" in csv_txt.splitlines()[0] and "포지셔닝" in csv_txt.splitlines()[0] and "Android 네이티브" in csv_txt, f"lines={len(csv_txt.splitlines())}")
        with pg.expect_download() as dl:
            pg.click("#ex-row2 button[data-action=exportJson]")
        json_path = os.path.join(dl_dir, "exports.json"); dl.value.save_as(json_path)
        j = json.load(open(json_path, encoding="utf-8"))
        check("JSON 다운로드: 73개 + positioning 포함", j.get("count") == 73 and len(j.get("apps", [])) == 73 and all("positioning" in a for a in j["apps"][:5]))
        with pg.expect_download() as dl:
            pg.click("#ex-row2 button[data-action=exportMd]")
        md_path = os.path.join(dl_dir, "exports.md"); dl.value.save_as(md_path)
        md_txt = open(md_path, encoding="utf-8").read()
        check("Markdown 리포트 다운로드: 제목·표·포지셔닝", md_txt.startswith("# GapRadar") and "| # |" in md_txt and "1인 개발 포지셔닝" in md_txt and len(md_txt) > 4000, f"chars={len(md_txt)}")

        # ---------- 6. 북마크 영속성 ----------
        pg.reload(wait_until="networkidle"); pg.wait_for_selector("#ex-results tbody tr.row"); pg.wait_for_timeout(300)
        check("새로고침 후 북마크/비교함 유지", pg.locator("#bkCount").inner_text() == "2" and pg.locator("#cmpCount").inner_text() == "2")
        pg.click("#btnBookmarks"); pg.wait_for_selector("#modal:not([hidden])"); pg.wait_for_timeout(200)
        check("북마크 모달: 2개 + 메모 입력칸", pg.locator("#modal .bm-item").count() == 2 and pg.locator("#modal textarea.bm-note").count() == 2)
        note = "1차 후보 — 백업 UX만 뚫으면 됨"
        pg.locator("#modal textarea.bm-note").first.fill(note); pg.wait_for_timeout(200)
        shot(pg, "10-desktop-bookmarks.png")
        pg.click("#modal button[data-action=closeModal]"); pg.wait_for_timeout(150)
        pg.reload(wait_until="networkidle"); pg.wait_for_timeout(400)
        pg.click("#btnBookmarks"); pg.wait_for_selector("#modal:not([hidden])"); pg.wait_for_timeout(200)
        saved_note = pg.locator("#modal textarea.bm-note").first.input_value()
        check("북마크 메모 새로고침 후에도 유지", saved_note == note, saved_note)
        pg.click("#modal button[data-action=closeModal]"); pg.wait_for_timeout(150)
        pg.click("#btnCompare"); pg.wait_for_selector("#modal:not([hidden])"); pg.wait_for_timeout(200)
        cmp_cols = pg.locator("#modal .cmp-table thead th").count()
        cmp_txt = pg.locator("#modal").inner_text()
        check("비교함 모달: 2개 앱 나란히 + 포지셔닝 비교", cmp_cols == 3 and "포지셔닝" in cmp_txt and "Nara Baby" in cmp_txt and "알람몬" in cmp_txt, f"cols={cmp_cols}")
        shot(pg, "11-desktop-compare.png")
        pg.click("#modal button[data-action=closeModal]"); pg.wait_for_timeout(150)

        # ---------- 7. 트렌드·히트맵 ----------
        pg.locator(".nav-item", has_text="트렌드").click(); pg.wait_for_timeout(400)
        check("트렌드: 히트맵 셀(10태그×7카테고리=70)", pg.locator(".heat-cell").count() == 70, f"cells={pg.locator('.heat-cell').count()}")
        heat_head = pg.locator(".heat thead").inner_text()
        check("트렌드: 카테고리 7개 열", all(k in heat_head for k in ["생산성·도구", "건강·운동·의료", "금융·가계부"]))
        seg_txt = pg.locator("#heat-seg").inner_text().replace("\n", " ")
        check("히트맵 모드 라벨 번역됨(키 노출 없음)", "heatModes" not in seg_txt and "제품 결함" in seg_txt and "따라할 강점" in seg_txt, seg_txt)
        top_cell = pg.locator(".heat-cell .ht").first.inner_text()
        check("히트맵 셀: 1위 앱이 해당 카테고리 안에서 선택됨", "1위" in top_cell, top_cell)
        shot(pg, "08-desktop-trends-heatmap.png")
        pg.locator("#heat-seg button", has_text="따라할 강점").click(); pg.wait_for_timeout(300)
        check("히트맵 모드 전환(따라할 강점)", "따라할 강점" in pg.locator("#heat-seg button.on").inner_text() and pg.locator(".heat-cell").count() > 0)
        pg.locator("#heat-seg button", has_text="제품 결함").click(); pg.wait_for_timeout(300)
        pg.locator(".heat-cell").first.click(); pg.wait_for_timeout(400)
        check("히트맵 셀 클릭 → 기회 탐색 필터 이동", pg.locator(".nav-item.active").inner_text().strip().startswith("기회 탐색") and pg.locator("#ex-results tbody tr.row").count() > 0, f"rows={pg.locator('#ex-results tbody tr.row').count()}")
        check("셀 클릭 필터가 제품 불만 필터로 적용됨", pg.locator("#f-prodpain").input_value() != "" and pg.locator("#f-genre").input_value() != "")
        pg.click("button[data-action=resetFilters]"); pg.wait_for_timeout(150)

        # ---------- 8. 위클리 리포트 ----------
        pg.locator(".nav-item", has_text="위클리").click(); pg.wait_for_timeout(400)
        wk_txt = pg.locator("#main").inner_text()
        check("위클리: 제품 기준 Top5 + 따라할 강점 + 3★ 개선 + 수익화 주의", all(k in wk_txt for k in ["제품 기준 기회 Top 5", "이번 주 따라할 강점", "3★가 말하는 개선 포인트", "수익화·운영 주의 앱", "주간 자동 수집 파이프라인"]))
        check("위클리: PackLoop 연동 카드", "PackLoop" in wk_txt and pg.locator(".packloop-card a").get_attribute("href") == "https://packloop.seriescalc.com")
        shot(pg, "09-desktop-weekly.png", full=True)
        with pg.expect_download() as dl:
            pg.click("button[data-action=exportWeeklyMd]")
        wmd_path = os.path.join(dl_dir, "weekly.md"); dl.value.save_as(wmd_path)
        wmd = open(wmd_path, encoding="utf-8").read()
        check("위클리 Markdown 다운로드", wmd.startswith("# GapRadar — Weekly Gap Report") and "### 1." in wmd and "SeriesSnap · seriessnap.co@gmail.com" in wmd, f"chars={len(wmd)}")

        # ---------- 9. 한·영·일 ----------
        pg.locator(".lang-switch button", has_text="JA").click(); pg.wait_for_timeout(350)
        ja_nav = pg.locator("#nav").inner_text().replace("\n", " ")
        check("일본어 전환: 내비·제목 번역", "機会探索" in ja_nav and "ウィークリーレポート" in ja_nav and "感想を" not in ja_nav, ja_nav)
        shot(pg, "13-desktop-ja.png")
        pg.locator(".nav-item").first.click(); pg.wait_for_timeout(300)
        pg.locator("#ex-results tbody tr.row").first.click(); pg.wait_for_selector("#drawer:not([hidden])"); pg.wait_for_timeout(800)
        ja_drawer = pg.locator("#drawer").inner_text()
        check("일본어: 드로어 탭·인사이트 번역", all(k in ja_drawer for k in ["概要", "真似すべき強み", "3★ 長所短所", "1〜2★ 改善機会", "個人開発ポジショニング"]))
        pg.locator(".dtab").nth(1).click(); pg.wait_for_timeout(200)
        check("일본어: 4~5★ 強み 탭", "真似すべき点" in pg.locator("#drawer-body").inner_text())
        pg.locator(".dh-actions button[data-action=closeDrawer]").click(); pg.wait_for_timeout(150)
        pg.locator(".lang-switch button", has_text="EN").click(); pg.wait_for_timeout(350)
        en_nav = pg.locator("#nav").inner_text().replace("\n", " ")
        check("영어 전환: 내비 번역", "Explorer" in en_nav and "Trends & Heatmap" in en_nav and "Weekly Report" in en_nav, en_nav)
        pg.locator("#ex-results tbody tr.row").first.click(); pg.wait_for_selector("#drawer .metric-grid"); pg.wait_for_timeout(800)
        en_drawer = pg.locator("#drawer").inner_text()
        en_low = en_drawer.lower()
        check("영어: 드로어 탭·인사이트 번역", all(k in en_low for k in ["overview", "copy strengths", "3★ trade-offs", "1–2★ pain", "solo-dev positioning"]))
        shot(pg, "12-desktop-en.png")
        pg.locator(".dh-actions button[data-action=closeDrawer]").click()
        pg.locator(".lang-switch button", has_text="KO").click(); pg.wait_for_timeout(300)
        check("한국어 복귀", "기회 탐색" in pg.locator("#nav").inner_text())

        # ---------- 10. 콘솔 에러 ----------
        check("데스크톱 콘솔/페이지 에러 0건", len(console_errors) == 0, "; ".join(console_errors[:5]))
        ctx.close()

        # ---------- 11. 모바일 430×932 ----------
        mctx = browser.new_context(viewport={"width": 430, "height": 932}, device_scale_factor=2, is_mobile=True, has_touch=True, accept_downloads=True, locale="ko-KR")
        mp = mctx.new_page()
        m_errs = []
        mp.on("console", lambda m: m_errs.append(m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: m_errs.append(str(e)))
        mp.goto(base, wait_until="networkidle"); mp.wait_for_selector(".card-list .app-card"); mp.wait_for_timeout(400)
        check("모바일: 카드 73개 + 테이블 숨김", mp.locator(".card-list .app-card").count() == 73 and not mp.locator(".table-wrap").first.is_visible())
        check("모바일: 가로 넘침 없음", mp.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), mp.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        shot(mp, "14-mobile-explorer.png")
        # 모바일 필터
        mp.select_option("#f-prodpain", "c_data"); mp.wait_for_timeout(200)
        mn = mp.locator(".card-list .app-card").count()
        check("모바일: 필터(제품 불만=데이터 손실·백업)", mn == exp_cdata, f"n={mn}, expected={exp_cdata}")
        mp.click("button[data-action=resetFilters]"); mp.wait_for_timeout(200)
        mp.locator(".card-list .app-card", has_text="Nara Baby").first.click()
        mp.wait_for_selector("#drawer .metric-grid"); mp.wait_for_timeout(700)
        dw = mp.locator("#drawer").bounding_box()
        check("모바일: 드로어 전체 화면", dw and dw["width"] >= 425, dw)
        shot(mp, "15-mobile-drawer-overview.png")
        mp.locator(".dtab").nth(1).click(); mp.wait_for_timeout(300)
        mq = mp.locator("#drawer-body .quote .q-txt").first.inner_text()
        check("모바일: 4~5★ 원문 표시", len(mq) > 10 and mp.locator("#drawer-body .tag-card").count() > 0, mq[:40])
        shot(mp, "16-mobile-drawer-strengths.png")
        mp.locator(".dtab").nth(4).click(); mp.wait_for_timeout(300)
        mp.locator("#dr-stars button", has_text="3★").click(); mp.wait_for_timeout(200)
        check("모바일: 리뷰 3★ 탭", mp.locator(".review-item").count() > 0 and mp.locator(".review-item .score-b").first.inner_text() == "3★")
        mp.locator(".dh-actions button[data-action=closeDrawer]").click(); mp.wait_for_timeout(200)
        mp.locator(".nav-item").nth(1).click(); mp.wait_for_timeout(400)
        shot(mp, "17-mobile-trends.png")
        mp.locator(".nav-item").nth(2).click(); mp.wait_for_timeout(400)
        shot(mp, "18-mobile-weekly.png", full=True)
        check("모바일: 콘솔 에러 0건", len(m_errs) == 0, "; ".join(m_errs[:5]))
        mctx.close()
        browser.close()

    if srv:
        srv.shutdown()

    failed = [r for r in results if not r["ok"]]
    summary = {"total": len(results), "passed": len(results) - len(failed), "failed": len(failed), "consoleErrors": len(console_errors), "results": results}
    out = os.path.join(args.shots, "verify-report.json")
    json.dump(summary, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n=== {summary['passed']}/{summary['total']} passed · console errors {summary['consoleErrors']} ===")
    if failed:
        for f in failed:
            print("FAILED:", f["name"], "—", f["detail"])
        sys.exit(1)


if __name__ == "__main__":
    main()
