#!/usr/bin/env python3
"""AppRadar Playwright 검증 — 모바일(390×844) · 데스크톱(1440×1000).
하단 탭 4개 전환, 필터 바텀시트, 앱 상세 페이지(5탭 X-Ray·북마크·비교·리포트), KO/EN/JA 전환,
트렌드 히트맵, 리포트 내보내기(CSV/JSON/MD), 콘솔/페이지 에러 0건과 대표 스크린샷 저장.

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
    ap.add_argument("--prefix", default="")
    args = ap.parse_args()
    os.makedirs(args.shots, exist_ok=True)
    srv = None
    base = args.base
    if not base:
        srv, port = start_server(ROOT)
        base = f"http://127.0.0.1:{port}/"
    if not base.endswith("/"):
        base += "/"

    results = []
    console_errors = []

    def check(name, cond, detail=""):
        results.append({"name": name, "ok": bool(cond), "detail": str(detail)[:400]})
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)

    apps_json = json.load(open(os.path.join(ROOT, "data", "apps.json"), encoding="utf-8"))
    meta_json = json.load(open(os.path.join(ROOT, "data", "meta.json"), encoding="utf-8"))
    by_id = {a["id"]: a for a in apps_json}
    exp_lens = sum(1 for a in apps_json if (a.get("productShare") or 0) >= 0.3 and (a.get("nLow") or 0) >= 10)
    exp_low50 = sum(1 for a in apps_json if (a.get("lowShare") or 0) >= 0.5)
    exp_hot = sum(1 for a in apps_json if (a.get("installs") or 0) >= 1000000)
    exp_combo = sum(1 for a in apps_json if a.get("locale") == "ko" and a.get("gg") == "productivity"
                    and any(x[0] == "c_data" for x in (a.get("lowTags") or [])))

    def num_in(text):
        m = re.search(r"([\d,]+)", text or "")
        return int(m.group(1).replace(",", "")) if m else -1

    def shot(pg, name, full=False):
        p = os.path.join(args.shots, (args.prefix + name))
        pg.screenshot(path=p, full_page=full)
        return p

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ================= MOBILE 390×844 =================
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True, locale="ko-KR", device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        pg.on("console", lambda m: console_errors.append(f"mobile console:{m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: console_errors.append(f"mobile pageerror:{e}"))
        pg.goto(base, wait_until="networkidle")
        pg.wait_for_selector("#appList .app-row")
        pg.wait_for_timeout(300)

        # 1. 기본 로딩·브랜드
        check("모바일: 타이틀 AppRadar", "AppRadar" in pg.title() and "GapRadar" not in pg.title(), pg.title())
        check("모바일: 헤더 브랜드 AppRadar", pg.locator("#brandName").inner_text().strip() == "AppRadar")
        check("모바일: 앱 카드 73개 로딩", pg.locator("#appList .app-row").count() == 73, str(pg.locator("#appList .app-row").count()))
        nav_items = pg.locator("#bottomNav .nav-item")
        nav_labels = [nav_items.nth(i).inner_text().strip() for i in range(nav_items.count())]
        check("모바일: 하단 탭 4개(탐색·트렌드·저장·리포트)", nav_items.count() == 4 and nav_labels == ["탐색", "트렌드", "저장", "리포트"], str(nav_labels))
        nav_box = pg.locator("#bottomNav").bounding_box()
        check("모바일: 하단 탭이 뷰포트 하단에 고정", nav_box is not None and abs((nav_box["y"] + nav_box["height"]) - 844) < 2, str(nav_box))
        check("모바일: 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"),
              pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        kpi_absent = pg.locator("#kpi, .kpi, .topbar .tb-nav, .top5-strip").count() == 0
        check("모바일: KPI 바·상단 탭·TOP5 스트립 제거됨", kpi_absent)
        check("모바일: 언어 전환 KO/EN/JA 3버튼", pg.locator("#langSwitch button").count() == 3, pg.locator("#langSwitch").inner_text().replace("\n", " "))
        first_card = pg.locator("#appList .app-row").first.inner_text().replace("\n", " ")
        check("모바일: 첫 카드 컴팩트(이름·메타·태그·평점)", ("Nara Baby & Pregnancy Tracker" in first_card) and ("1~2★" in first_card) and len(first_card) < 140, first_card[:140])
        check("모바일: 카드에 장문 요약 없음", pg.locator("#appList .app-row p").count() == 0)
        sc1 = shot(pg, "01-mobile-explore.png")

        # 2. 검색
        pg.fill("#f-q", "알람")
        pg.wait_for_timeout(250)
        n_q = pg.locator("#appList .app-row").count()
        check("모바일: 키워드 검색 '알람'", 1 <= n_q < 73, f"n={n_q}")
        pg.fill("#f-q", "")
        pg.wait_for_timeout(200)
        check("모바일: 검색 초기화 → 73", pg.locator("#appList .app-row").count() == 73)

        # 3. 퀵 칩
        pg.click(".qchip[data-q=product]")
        pg.wait_for_timeout(250)
        n_lens = pg.locator("#appList .app-row").count()
        lens_first = pg.locator("#appList .app-row").first.inner_text().replace("\n", " ")
        check("모바일: 퀵칩 '제품 본질만'", n_lens == exp_lens and "해마 일기" in lens_first, f"n={n_lens}, exp={exp_lens}, first={lens_first[:50]}")
        pg.click(".qchip[data-q=product]")
        pg.wait_for_timeout(200)
        pg.click(".qchip[data-q=low50]")
        pg.wait_for_timeout(250)
        n_low50 = pg.locator("#appList .app-row").count()
        check("모바일: 퀵칩 '1~2★ 50%+'", n_low50 == exp_low50 and n_low50 > 0, f"n={n_low50}, exp={exp_low50}")
        shot(pg, "01b-mobile-explore-low50.png")
        pg.click(".qchip[data-q=low50]")
        pg.wait_for_timeout(200)
        pg.click(".qchip[data-q=hot]")
        pg.wait_for_timeout(250)
        n_hot = pg.locator("#appList .app-row").count()
        check("모바일: 퀵칩 '인기 기회'(설치 1M+ 기회순)", n_hot == exp_hot and n_hot > 0, f"n={n_hot}, exp={exp_hot}")
        pg.click(".qchip[data-q=all]")
        pg.wait_for_timeout(250)
        check("모바일: 퀵칩 '전체 73' 리셋", pg.locator("#appList .app-row").count() == 73 and "73" in pg.locator(".qchip[data-q=all]").inner_text())

        # 4. 필터 바텀시트
        pg.click("#btnFilter")
        pg.wait_for_selector("#sheetRoot .sheet")
        pg.wait_for_timeout(250)
        sheet_box = pg.locator("#sheetRoot .sheet").bounding_box()
        check("모바일: 필터 바텀시트 열림(하단 시트)", sheet_box is not None and abs((sheet_box["y"] + sheet_box["height"]) - 844) < 2, str(sheet_box))
        groups = pg.locator("#sheetRoot .fgroup").count()
        check("모바일: 시트 섹션(카테고리·언어·설치·평점·불만2·정렬·북마크)", groups == 8, str(groups))
        shot(pg, "02-mobile-filter-sheet.png")
        pg.click("#sheetRoot .pick[data-group=genre][data-value=productivity]")
        pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=lang][data-value=ko]")
        pg.wait_for_timeout(150)
        pg.select_option("#f-prodpain", "c_data")
        pg.wait_for_timeout(250)
        n_sheet = pg.locator("#appList .app-row").count()
        apply_txt = pg.locator("#sheetApply").inner_text()
        check("모바일: 시트 필터 조합(생산성+한국어+데이터손실)", n_sheet == exp_combo and str(exp_combo) in apply_txt, f"n={n_sheet}, exp={exp_combo}, apply={apply_txt}")
        pg.click("#sheetApply")
        pg.wait_for_timeout(200)
        check("모바일: 시트 적용 후 닫힘·필터 배지", pg.locator("#sheetRoot .sheet").count() == 0 and pg.locator("#fbCount").inner_text().strip() == "3", pg.locator("#fbCount").inner_text())
        pg.click("#clearAll")
        pg.wait_for_timeout(250)
        check("모바일: 전체 초기화 → 73", pg.locator("#appList .app-row").count() == 73 and not pg.locator("#clearAll").is_visible())

        # 5. 앱 상세 페이지
        pg.locator("#appList .app-row").first.click()
        pg.wait_for_selector("#detail:not([hidden]) .d-tabs")
        pg.wait_for_timeout(450)
        check("모바일: 앱 카드 → 상세 페이지 진입", pg.locator("#detail").get_attribute("hidden") is None and "#/app/" in pg.url, pg.url)
        check("모바일: 상세 상단 뒤로가기 버튼", pg.locator("#detail [data-action=closeDetail]").count() == 1)
        tabs = pg.locator("#detailTabs .dtab")
        tab_labels = [tabs.nth(i).inner_text().split("\n")[0].strip() for i in range(tabs.count())]
        check("모바일: 별점별 X-Ray 5탭", tabs.count() == 5 and tab_labels[0] == "개요" and "4~5★" in tab_labels[1] and tab_labels[4] == "전체 리뷰", str(tab_labels))
        d_title = pg.locator("#detail .d-hero h1").inner_text()
        check("모바일: 상세 제목이 실제 앱", "Nara Baby" in d_title, d_title)
        check("모바일: 상세 통계 4칸", pg.locator("#detail .d-stats .d-stat").count() == 4)
        shot(pg, "03-mobile-detail-overview.png")
        # 상세 탭 전환
        pg.click("#detailTabs .dtab[data-tab=strengths]")
        pg.wait_for_timeout(300)
        n_cards_pos = pg.locator("#detailBody .tag-card").count()
        check("모바일: 상세 '4~5★ 강점' 탭", n_cards_pos >= 1 and "4~5★" in pg.locator("#detailTabs .dtab.active").inner_text(), f"cards={n_cards_pos}")
        pg.click("#detailTabs .dtab[data-tab=balanced]")
        pg.wait_for_timeout(250)
        check("모바일: 상세 '3★ 장단점' 탭", pg.locator("#detailTabs .dtab.active[data-tab=balanced]").count() == 1)
        pg.click("#detailTabs .dtab[data-tab=pain]")
        pg.wait_for_timeout(250)
        n_cards_pain = pg.locator("#detailBody .tag-card").count()
        check("모바일: 상세 '1~2★ 개선 기회' 탭", n_cards_pain >= 1, f"cards={n_cards_pain}")
        pg.click("#detailTabs .dtab[data-tab=reviews]")
        pg.wait_for_timeout(400)
        n_rev = pg.locator("#dr-review-list .review-item").count()
        check("모바일: 상세 '전체 리뷰' 탭·원문 로딩", n_rev >= 10, f"items={n_rev}")
        shot(pg, "04-mobile-detail-reviews.png")
        # 북마크·비교
        pg.locator("#detail .d-actions [data-action=toggleBookmark]").click()
        pg.wait_for_timeout(250)
        bm1 = pg.evaluate("JSON.parse(localStorage.getItem('appradar.bookmarks.v1')||'{}')")
        app_id1 = list(bm1.keys())[0] if bm1 else ""
        check("모바일: 북마크 저장(localStorage)", len(bm1) == 1 and by_id.get(app_id1, {}).get("title", "")[:8] in "Nara Baby & Pregnancy Tracker", str(list(bm1.keys())))
        check("모바일: 저장 탭 뱃지 표시", pg.locator("#bottomNav .nav-badge").count() == 1 and pg.locator("#bottomNav .nav-badge").inner_text() == "1")
        pg.locator("#detail .d-actions [data-action=toggleCompare]").click()
        pg.wait_for_timeout(200)
        cmp1 = pg.evaluate("JSON.parse(localStorage.getItem('appradar.compare.v1')||'[]')")
        check("모바일: 비교함 추가", len(cmp1) == 1 and cmp1[0] == app_id1, str(cmp1))
        # 앱 리포트 내보내기
        with pg.expect_download() as dl:
            pg.locator("#detail .d-actions [data-action=exportAppMd]").click()
        d = dl.value
        pth = os.path.join(args.shots, "downloads"); os.makedirs(pth, exist_ok=True)
        fp = os.path.join(pth, d.suggested_filename); d.save_as(fp)
        txt = open(fp, encoding="utf-8").read()
        check("모바일: 앱 리포트 MD 내보내기", d.suggested_filename.startswith("appradar-") and d.suggested_filename.endswith(".md") and txt.startswith("# AppRadar — "), d.suggested_filename)
        # 뒤로가기 → 탐색 복귀
        pg.click("#detail [data-action=closeDetail]")
        pg.wait_for_timeout(350)
        check("모바일: 상세 뒤로가기 → 탐색 목록 유지", pg.locator("#detail").is_hidden() and pg.locator("#appList .app-row").count() == 73, pg.url)

        # 두 번째 앱 비교 담기
        pg.locator("#appList .app-row").nth(1).click()
        pg.wait_for_selector("#detail:not([hidden]) .d-tabs")
        pg.wait_for_timeout(300)
        pg.locator("#detail .d-actions [data-action=toggleCompare]").click()
        pg.wait_for_timeout(200)
        pg.click("#detail [data-action=closeDetail]")
        pg.wait_for_timeout(300)

        # 6. 저장 탭
        pg.click("#bottomNav .nav-item[data-view=saved]")
        pg.wait_for_timeout(300)
        check("모바일: 하단 '저장' 탭 → 북마크 표시", pg.locator(".view-saved .saved-card").count() == 1, str(pg.locator(".view-saved .saved-card").count()))
        pg.fill(".saved-note", "1차 후보")
        pg.wait_for_timeout(150)
        note_ok = pg.evaluate("Object.values(JSON.parse(localStorage.getItem('appradar.bookmarks.v1')||'{}'))[0].note") == "1차 후보"
        check("모바일: 북마크 메모 저장", note_ok)
        shot(pg, "05-mobile-saved.png")
        pg.click(".view-saved .seg button[data-tab=compare]")
        pg.wait_for_timeout(300)
        check("모바일: 저장 > 비교 탭 표(table) 2개 앱", pg.locator(".cmp-table thead th").count() == 3 and pg.locator(".cmp-table tbody tr").count() >= 9, f"th={pg.locator('.cmp-table thead th').count()}")
        shot(pg, "06-mobile-compare.png")

        # 7. 트렌드 탭
        pg.click("#bottomNav .nav-item[data-view=trends]")
        pg.wait_for_timeout(2400)
        check("모바일: 하단 '트렌드' 탭 → 히트맵", pg.locator("table.heat td[data-action=heatCell]").count() > 20, str(pg.locator("table.heat td[data-action=heatCell]").count()))
        check("모바일: 트렌드 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        check("모바일: 히트맵 모드 세그먼트 4개", pg.locator("#heat-seg button").count() == 4)
        shot(pg, "07-mobile-trends.png")
        pg.click("#heat-seg button[data-mode=strength]")
        pg.wait_for_timeout(300)
        check("모바일: 히트맵 '따라할 강점' 모드 전환", pg.locator("#heat-seg button.on[data-mode=strength]").count() == 1 and pg.locator("table.heat td[data-mode=strength]").count() > 10)
        pg.locator("table.heat td[data-action=heatCell]").first.click()
        pg.wait_for_timeout(400)
        check("모바일: 히트맵 셀 → 탐색 필터 이동", pg.locator(".view-explore").count() == 1 and pg.locator("#appList .app-row").count() < 73, f"n={pg.locator('#appList .app-row').count()}")
        pg.click("#clearAll"); pg.wait_for_timeout(250)

        # 8. 리포트 탭 + 내보내기
        pg.click("#bottomNav .nav-item[data-view=report]")
        pg.wait_for_timeout(2400)
        check("모바일: 하단 '리포트' 탭 → 주간 요약·내보내기", pg.locator(".issue-hero").count() == 1 and pg.locator(".export-card .export-btns button").count() == 4)
        check("모바일: 리포트 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        shot(pg, "08-mobile-report.png", full=True)
        with pg.expect_download() as dl:
            pg.click(".export-card [data-action=exportMd]")
        dd = dl.value; fp = os.path.join(pth, dd.suggested_filename); dd.save_as(fp)
        md = open(fp, encoding="utf-8").read()
        check("모바일: Markdown 주간 리포트 내보내기", dd.suggested_filename.startswith("appradar-weekly-") and md.startswith("# AppRadar") and "| # |" in md and "1인 개발 포지셔닝" in md and "SeriesSnap · seriessnap.co@gmail.com" in md, dd.suggested_filename + f" ({len(md)} chars)")
        with pg.expect_download() as dl:
            pg.click(".export-card [data-action=exportCsv]")
        dd = dl.value; fp = os.path.join(pth, dd.suggested_filename); dd.save_as(fp)
        csv_txt = open(fp, encoding="utf-8-sig").read()
        check("모바일: CSV 내보내기(73행)", dd.suggested_filename.endswith(".csv") and len(csv_txt.strip().splitlines()) == 74, f"lines={len(csv_txt.strip().splitlines())}")
        with pg.expect_download() as dl:
            pg.click(".export-card [data-action=exportJson]")
        dd = dl.value; fp = os.path.join(pth, dd.suggested_filename); dd.save_as(fp)
        js_txt = json.load(open(fp, encoding="utf-8"))
        check("모바일: JSON 내보내기(AppRadar·73개)", js_txt.get("generator") == "AppRadar" and js_txt.get("count") == 73, str(js_txt.get("generator")))

        # 9. KO/EN/JA 전환 — 탐색·시트·상세
        pg.click("#bottomNav .nav-item[data-view=explore]")
        pg.wait_for_timeout(300)
        pg.click("#langSwitch button[data-lang=en]")
        pg.wait_for_timeout(350)
        nav_en = [pg.locator("#bottomNav .nav-item").nth(i).locator("span").first.inner_text().strip() for i in range(4)]
        check("모바일: EN 전환 — 하단 탭", nav_en == ["Explore", "Trends", "Saved", "Report"], str(nav_en))
        check("모바일: EN 전환 — 타이틀·검색·퀵칩", "Play Store review niche radar" in pg.title() and "Search app" in pg.locator("#f-q").get_attribute("placeholder") and "Product core only" in pg.locator("#quickChips").inner_text(), pg.locator("#quickChips").inner_text().replace("\n", " "))
        pg.click("#bottomNav .nav-item[data-view=trends]"); pg.wait_for_timeout(300)
        check("모바일: EN 전환 — 트렌드 화면", "Evaluation trends" in pg.locator(".view-title").inner_text(), pg.locator(".view-title").inner_text())
        pg.click("#bottomNav .nav-item[data-view=saved]"); pg.wait_for_timeout(300)
        check("모바일: EN 전환 — 저장 화면", pg.locator(".view-title").inner_text().strip() == "Saved" and "Bookmarks" in pg.locator(".saved-seg").inner_text() and "Compare" in pg.locator(".saved-seg").inner_text(), pg.locator(".saved-seg").inner_text().replace("\n", " "))
        pg.click("#bottomNav .nav-item[data-view=report]"); pg.wait_for_timeout(300)
        check("모바일: EN 전환 — 리포트 화면", pg.locator(".view-title").inner_text().strip() == "Report" and "Export" in pg.locator(".export-card").inner_text() and "Markdown report" in pg.locator(".export-btns").inner_text(), pg.locator(".export-card").inner_text()[:80].replace("\n", " "))
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(300)
        pg.locator("#appList .app-row").first.click()
        pg.wait_for_selector("#detail:not([hidden]) .d-tabs")
        pg.wait_for_timeout(400)
        en_tabs = [pg.locator("#detailTabs .dtab").nth(i).inner_text().split("\n")[0] for i in range(5)]
        check("모바일: EN 전환 — 상세 5탭", en_tabs[0] == "Overview" and "4–5★" in en_tabs[1] and en_tabs[4] == "All reviews", str(en_tabs))
        pg.click("#detailTabs .dtab[data-tab=overview]")
        pg.wait_for_timeout(250)
        check("모바일: EN 전환 — 상세 개요 콘텐츠", "Rating distribution" in pg.locator("#detailBody").inner_text())
        pg.click("#detail [data-action=closeDetail]")
        pg.wait_for_timeout(300)
        pg.click("#langSwitch button[data-lang=ja]")
        pg.wait_for_timeout(350)
        nav_ja = [pg.locator("#bottomNav .nav-item").nth(i).locator("span").first.inner_text().strip() for i in range(4)]
        check("모바일: JA 전환 — 하단 탭", nav_ja == ["探索", "トレンド", "保存", "レポート"], str(nav_ja))
        pg.click("#btnFilter"); pg.wait_for_timeout(300)
        sheet_ja = pg.locator("#sheetRoot .sheet").inner_text()
        check("모바일: JA 전환 — 필터 시트", "カテゴリ" in sheet_ja and "件のアプリを見る" in sheet_ja, sheet_ja[:60].replace("\n", " "))
        shot(pg, "09-mobile-ja-sheet.png")
        pg.click("#sheetRoot [data-action=closeSheet] >> nth=1")
        pg.wait_for_timeout(200)
        pg.click("#bottomNav .nav-item[data-view=trends]"); pg.wait_for_timeout(300)
        check("모바일: JA 전환 — 트렌드 화면", "評価トレンド" in pg.locator(".view-title").inner_text(), pg.locator(".view-title").inner_text())
        pg.click("#bottomNav .nav-item[data-view=report]"); pg.wait_for_timeout(300)
        check("모바일: JA 전환 — 리포트 화면", pg.locator(".view-title").inner_text().strip() == "レポート" and "書き出し" in pg.locator(".export-card").inner_text(), pg.locator(".export-card").inner_text()[:60].replace("\n", " "))
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(300)
        pg.click("#langSwitch button[data-lang=ko]")
        pg.wait_for_timeout(300)

        # 콘솔 에러 0
        check("모바일: 콘솔·페이지 에러 0", len(console_errors) == 0, "; ".join(console_errors[:3]))
        m_err = len(console_errors)
        ctx.close()

        # ================= DESKTOP 1440×1000 =================
        ctx2 = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True, locale="ko-KR")
        pg2 = ctx2.new_page()
        pg2.on("console", lambda m: console_errors.append(f"desktop console:{m.text}") if m.type == "error" else None)
        pg2.on("pageerror", lambda e: console_errors.append(f"desktop pageerror:{e}"))
        pg2.goto(base, wait_until="networkidle")
        pg2.wait_for_selector("#appList .app-row")
        pg2.wait_for_timeout(300)
        check("데스크톱: 앱 카드 73개", pg2.locator("#appList .app-row").count() == 73)
        nav2 = pg2.locator("#bottomNav").evaluate("el => { const s = getComputedStyle(el); const r = el.getBoundingClientRect(); return {dir:s.flexDirection, w:r.width, left:r.left, top:r.top, pos:s.position}; }")
        check("데스크톱: 좌측 세로 내비게이션 레일", nav2["dir"] == "column" and nav2["w"] == 216 and nav2["pos"] == "fixed" and nav2["left"] == 0, str(nav2))
        cols = pg2.locator("#appList").evaluate("el => getComputedStyle(el).gridTemplateColumns")
        check("데스크톱: 앱 리스트 2열 그리드", len(cols.split()) == 2, cols)
        check("데스크톱: 브랜드·언어 전환", pg2.locator("#brandName").inner_text() == "AppRadar" and pg2.locator("#langSwitch button").count() == 3)
        shot(pg2, "10-desktop-explore.png")
        pg2.locator("#appList .app-row").first.click()
        pg2.wait_for_selector("#detail:not([hidden]) .d-tabs")
        pg2.wait_for_timeout(450)
        check("데스크톱: 상세 페이지 전체 화면", pg2.locator("#detail:not([hidden])").count() == 1 and pg2.locator("#detail .d-stats").count() == 1)
        shot(pg2, "11-desktop-detail.png")
        pg2.click("#detailTabs .dtab[data-tab=reviews]")
        pg2.wait_for_timeout(400)
        check("데스크톱: 상세 전체 리뷰 탭", pg2.locator("#dr-review-list .review-item").count() >= 10)
        pg2.click("#detail [data-action=closeDetail]")
        pg2.wait_for_timeout(300)
        pg2.click("#btnFilter"); pg2.wait_for_timeout(350)
        sheet_box2 = pg2.locator("#sheetRoot .sheet").bounding_box()
        check("데스크톱: 필터 모달 중앙 표시", sheet_box2 is not None and sheet_box2["y"] > 20 and sheet_box2["y"] + sheet_box2["height"] < 1000, str(sheet_box2))
        shot(pg2, "12-desktop-filter-modal.png")
        pg2.keyboard.press("Escape")
        pg2.wait_for_timeout(200)
        pg2.click("#bottomNav .nav-item[data-view=trends]")
        pg2.wait_for_timeout(400)
        check("데스크톱: 트렌드 히트맵", pg2.locator("table.heat td[data-action=heatCell]").count() > 20)
        shot(pg2, "13-desktop-trends.png")
        pg2.click("#bottomNav .nav-item[data-view=report]")
        pg2.wait_for_timeout(350)
        check("데스크톱: 리포트", pg2.locator(".issue-hero").count() == 1)
        check("데스크톱: 가로 오버플로 없음", pg2.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
        pg2.goto(base + "#/app/com.naraorganics.nara", wait_until="networkidle")
        pg2.wait_for_selector("#detail:not([hidden]) .d-tabs")
        pg2.wait_for_timeout(350)
        check("데스크톱: 딥링크 #/app/<id> 직접 진입", "Nara Baby" in pg2.locator("#detail .d-hero h1").inner_text())
        check("데스크톱: 콘솔·페이지 에러 0", len(console_errors) == m_err, "; ".join(console_errors[m_err:m_err + 3]))
        ctx2.close()
        browser.close()

    ok = sum(1 for r in results if r["ok"])
    total = len(results)
    report = {"base": base, "passed": ok, "total": total, "results": results, "consoleErrors": console_errors}
    tag = "live" if args.base else "local"
    out = os.path.join(args.shots, f"verify-report-{tag}.json")
    json.dump(report, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n{ok}/{total} PASS · report: {out}")
    print("shots:", ", ".join(sorted(os.path.basename(x) for x in [sc1])))
    sys.exit(0 if ok == total and not console_errors else 1)


if __name__ == "__main__":
    main()
