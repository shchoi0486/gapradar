#!/usr/bin/env python3
"""AppRadar v2 Playwright 검증 — 모바일(390×844) · 데스크톱(1440×1000).

검증 항목
- 전체 랭킹(틈새 기회 + 따라할 인기앱 130개) · 순위 배지(#1…) · 퀵 칩 5개
  (전체 랭킹 · 🔥 틈새 기회 · ⭐ 따라할 인기앱 · 제품 본질만 · 리뷰·다운 TOP)
- 필터 바텀시트(앱 유형 · 평점 구간 · 최소 리뷰 수 · 최소 설치 · 정렬 · 카테고리 · 언어 · 불만 · 북마크)
  + 평점 4.2★+ & 리뷰 10만+ & 설치 10M+ 조합
- 따라할 인기앱 상세 X-Ray(4~5★ 강점/3★ 장단점/1~2★ 개선 기회/전체 리뷰)
- 트렌드·리포트 수치 갱신(전체 앱 수·리뷰 총건수·따라할 인기앱 Top 5)과 내보내기(CSV/JSON/MD)
- KO/EN/JA 전환, 콘솔·페이지 에러 0, 대표 스크린샷(v2-benchmark-ranking / v2-filter-sheet / v2-benchmark-detail)

실행: python3 scripts/verify.py [--base URL] [--shots DIR]
"""
import argparse, json, os, sys, threading, functools, math, re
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
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--shots", default=os.path.join(ROOT, "shots"))
    ap.add_argument("--prefix", default="")
    args = ap.parse_args()
    os.makedirs(args.shots, exist_ok=True)
    base = args.base
    if not base:
        srv, port = start_server(ROOT)
        base = f"http://127.0.0.1:{port}/"
    if not base.endswith("/"):
        base += "/"

    results, console_errors = [], []

    def check(name, cond, detail=""):
        results.append({"name": name, "ok": bool(cond), "detail": str(detail)[:400]})
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)

    apps = json.load(open(os.path.join(ROOT, "data", "apps.json"), encoding="utf-8"))
    meta = json.load(open(os.path.join(ROOT, "data", "meta.json"), encoding="utf-8"))
    by_id = {a["id"]: a for a in apps}
    TOTAL = len(apps)
    gap = [a for a in apps if a.get("role") != "benchmark"]
    bench = [a for a in apps if a.get("role") == "benchmark"]
    N_GAP, N_BENCH = len(gap), len(bench)
    REV_TOTAL = meta["totals"]["reviews"]
    exp_lens = [a for a in apps if (a.get("productShare") or 0) >= 0.3 and (a.get("nLow") or 0) >= 10]
    exp_hot = [a for a in apps if (a.get("score") or 0) >= 4.2 and (a.get("ratings") or 0) >= 100000 and (a.get("installs") or 0) >= 10000000]
    exp_combo = [a for a in gap if a.get("locale") == "ko" and a.get("gg") == "productivity" and any(x[0] == "c_data" for x in (a.get("lowTags") or []))]
    exp_top = sorted(apps, key=lambda a: -(math.log10((a.get("ratings") or 0) + 10) * math.log10((a.get("installs") or 0) + 10)))[:3]
    exp_bench_rank = sorted(bench, key=lambda a: -(a.get("benchmarkScore") or 0))
    top_bench = exp_bench_rank[0]
    top_bench_id = top_bench["id"]

    def num_in(text):
        m = re.search(r"([\d,]+)", text or "")
        return int(m.group(1).replace(",", "")) if m else -1

    def shot(pg, name, full=False):
        p = os.path.join(args.shots, args.prefix + name)
        pg.screenshot(path=p, full_page=full)
        return p

    def card_ids(pg):
        return pg.eval_on_selector_all("#appList .app-row", "els => els.map(e => e.dataset.id)")

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ================= MOBILE 390×844 =================
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True, locale="ko-KR", device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        pg.on("console", lambda m: console_errors.append(f"mobile console:{m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: console_errors.append(f"mobile pageerror:{e}"))
        pg.goto(base, wait_until="networkidle")
        pg.wait_for_selector("#appList .app-row")
        pg.wait_for_timeout(400)

        # 1. 기본 로딩 · 전체 랭킹
        check("모바일: 타이틀 AppRadar", "AppRadar" in pg.title() and "GapRadar" not in pg.title(), pg.title())
        check("모바일: 헤더 브랜드 AppRadar", pg.locator("#brandName").inner_text().strip() == "AppRadar")
        check(f"모바일: 전체 랭킹 카드 {TOTAL}개 로딩", pg.locator("#appList .app-row").count() == TOTAL, str(pg.locator("#appList .app-row").count()))
        nav_items = pg.locator("#bottomNav .nav-item")
        nav_labels = [nav_items.nth(i).inner_text().strip() for i in range(nav_items.count())]
        check("모바일: 하단 탭 4개(탐색·트렌드·저장·리포트)", nav_items.count() == 4 and nav_labels == ["탐색", "트렌드", "저장", "리포트"], str(nav_labels))
        nav_box = pg.locator("#bottomNav").bounding_box()
        check("모바일: 하단 탭이 뷰포트 하단에 고정", nav_box is not None and abs((nav_box["y"] + nav_box["height"]) - 844) < 2, str(nav_box))
        check("모바일: 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"),
              pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        chips = [pg.locator("#quickChips .qchip").nth(i).inner_text().replace("\n", " ").strip() for i in range(pg.locator("#quickChips .qchip").count())]
        check("모바일: 퀵 칩 5개 구성", len(chips) == 5 and "전체 랭킹" in chips[0] and "틈새 기회" in chips[1] and "따라할 인기앱" in chips[2] and "제품 본질만" in chips[3] and "리뷰·다운 TOP" in chips[4], str(chips))
        first_txt = pg.locator("#appList .app-row").first.inner_text().replace("\n", " ")
        check("모바일: 카드에 순위 배지 #1", pg.locator("#appList .app-row").first.locator(".rank-b").inner_text().strip() == "#1", first_txt[:80])
        check("모바일: 카드 메타(카테고리·설치·리뷰) 표시", "리뷰" in first_txt and "★" in first_txt and pg.locator("#appList .app-row").first.locator(".app-meta").inner_text().count("·") >= 2, pg.locator("#appList .app-row").first.locator(".app-meta").inner_text())
        check("모바일: 기본 랭킹 규칙 문구 표시", "기본 통합 랭킹" in pg.locator("#rankRule").inner_text(), pg.locator("#rankRule").inner_text()[:70])
        check("모바일: 카드 컴팩트(장문 요약 없음)", pg.locator("#appList .app-row p").count() == 0)
        check("모바일: 언어 전환 KO/EN/JA 3버튼", pg.locator("#langSwitch button").count() == 3)
        shot(pg, "01-mobile-explore.png")

        # 2. 검색
        pg.fill("#f-q", "계산기")
        pg.wait_for_timeout(300)
        n_q = pg.locator("#appList .app-row").count()
        check("모바일: 키워드 검색 '계산기'", 1 <= n_q < TOTAL, f"n={n_q}")
        pg.fill("#f-q", "")
        pg.wait_for_timeout(250)
        check(f"모바일: 검색 초기화 → {TOTAL}", pg.locator("#appList .app-row").count() == TOTAL)

        # 3. 퀵 칩 — 🔥 틈새 기회
        pg.click(".qchip[data-q=gap]")
        pg.wait_for_timeout(350)
        ids_gap = card_ids(pg)
        check(f"모바일: 퀵 칩 '🔥 틈새 기회' → {N_GAP}개", len(ids_gap) == N_GAP and all(by_id[i]["role"] != "benchmark" for i in ids_gap), f"n={len(ids_gap)}")
        check("모바일: 틈새 기회 랭킹 #1 = Nara Baby", "#1" == pg.locator("#appList .app-row").first.locator(".rank-b").inner_text().strip() and "Nara Baby" in pg.locator("#appList .app-row").first.inner_text(), pg.locator("#appList .app-row").first.inner_text().replace("\n", " ")[:70])
        check("모바일: 틈새 기회 랭킹 규칙 문구", "틈새 기회 랭킹" in pg.locator("#rankRule").inner_text(), pg.locator("#rankRule").inner_text()[:70])
        check("모바일: 틈새 카드 코럴 '불만 TOP' 태그", "불만 TOP" in pg.locator("#appList .app-row").first.locator(".tag").inner_text(), pg.locator("#appList .app-row").first.locator(".tag").inner_text())

        # 4. 퀵 칩 — ⭐ 따라할 인기앱 랭킹 (대표 스크린샷)
        pg.click(".qchip[data-q=benchmark]")
        pg.wait_for_timeout(400)
        ids_bench = card_ids(pg)
        check(f"모바일: 퀵 칩 '⭐ 따라할 인기앱' → {N_BENCH}개", len(ids_bench) == N_BENCH and all(by_id[i]["role"] == "benchmark" for i in ids_bench), f"n={len(ids_bench)}")
        check("모바일: 따라할 인기앱 랭킹 순서가 benchmarkScore순", ids_bench[:5] == [a["id"] for a in exp_bench_rank[:5]], f"{ids_bench[:3]} vs {[a['id'] for a in exp_bench_rank[:3]]}")
        b_first = pg.locator("#appList .app-row").first
        b_txt = b_first.inner_text().replace("\n", " ")
        check("모바일: 인기앱 1위 카드 = 순위+블루 강점 TOP+평점", b_first.locator(".rank-b").inner_text().strip() == "#1" and "따라할 강점 TOP" in b_first.locator(".tag").inner_text() and "blue" in b_first.locator(".tag").get_attribute("class") and f"{top_bench['score']:.2f}" in b_txt, b_txt[:100])
        check("모바일: 고평점 블루 컬러", b_first.locator(".app-rating").evaluate("el => getComputedStyle(el).color") == "rgb(37, 99, 235)", b_first.locator(".app-rating").evaluate("el => getComputedStyle(el).color"))
        check("모바일: 인기앱 랭킹 규칙 문구", "따라할 인기앱 랭킹" in pg.locator("#rankRule").inner_text(), pg.locator("#rankRule").inner_text()[:80])
        shot(pg, "v2-benchmark-ranking.png")

        # 5. 퀵 칩 — 리뷰·다운 TOP / 제품 본질만
        pg.click(".qchip[data-q=top]")
        pg.wait_for_timeout(350)
        ids_top = card_ids(pg)
        check(f"모바일: 퀵 칩 '리뷰·다운 TOP' → {TOTAL}개·상위 3개 일치", len(ids_top) == TOTAL and ids_top[:3] == [a["id"] for a in exp_top], f"{ids_top[:3]} vs {[a['id'] for a in exp_top]}")
        pg.click(".qchip[data-q=product]")
        pg.wait_for_timeout(350)
        ids_lens = card_ids(pg)
        check("모바일: 퀵 칩 '제품 본질만'", len(ids_lens) == len(exp_lens) and set(ids_lens) == {a["id"] for a in exp_lens} and pg.locator(".qchip[data-q=product].on").count() == 1, f"n={len(ids_lens)}, exp={len(exp_lens)}")
        pg.click(".qchip[data-q=product]")
        pg.wait_for_timeout(250)
        pg.click(".qchip[data-q=all]")
        pg.wait_for_timeout(300)
        check(f"모바일: '전체 랭킹' 리셋 → {TOTAL}", pg.locator("#appList .app-row").count() == TOTAL and pg.locator("#rankRule").inner_text().startswith("기본 통합 랭킹"))

        # 6. 필터 바텀시트
        pg.click("#btnFilter")
        pg.wait_for_selector("#sheetRoot .sheet")
        pg.wait_for_timeout(300)
        sheet_box = pg.locator("#sheetRoot .sheet").bounding_box()
        check("모바일: 필터 바텀시트 열림(하단 시트)", sheet_box is not None and abs((sheet_box["y"] + sheet_box["height"]) - 844) < 2, str(sheet_box))
        groups = pg.locator("#sheetRoot .fgroup").count()
        sheet_txt = pg.locator("#sheetRoot .sheet-body").inner_text()
        check("모바일: 시트 섹션 10개(앱 유형·평점·최소 리뷰·설치·정렬·카테고리·언어·불만2·북마크)", groups == 10, str(groups))
        check("모바일: 시트에 새 필터 라벨(앱 유형·평점 구간·최소 리뷰 수·최소 설치·정렬)",
              all(k in sheet_txt for k in ["앱 유형", "틈새 기회 (불만)", "따라할 인기앱 (고평점)", "평점 구간", "4.2★+ (잘된 앱)", "최소 리뷰 수", "1만+", "5만+", "10만+", "50만+", "최소 설치", "100K+", "1M+", "5M+", "10M+", "50M+", "정렬", "기본 랭킹순", "따라할 인기앱순", "기회 점수순", "리뷰 많은순", "설치 많은순", "평점 높은순", "평점 낮은순", "4~5★ 강점순"]), sheet_txt[:120].replace("\n", " "))
        shot(pg, "v2-filter-sheet.png")

        # 6-1. 평점 4.2★+ & 리뷰 10만+ & 설치 10M+
        pg.click("#sheetRoot .pick[data-group=score][data-value='42plus']"); pg.wait_for_timeout(200)
        pg.click("#sheetRoot .pick[data-group=minReviews][data-value='100000']"); pg.wait_for_timeout(200)
        pg.click("#sheetRoot .pick[data-group=installs][data-value='10000000']"); pg.wait_for_timeout(250)
        live_ids = card_ids(pg)
        exp_ids = {a["id"] for a in exp_hot}
        check("모바일: 4.2★+ & 리뷰 10만+ & 설치 10M+ 필터 결과 일치", set(live_ids) == exp_ids and len(live_ids) == len(exp_ids), f"n={len(live_ids)}, exp={len(exp_ids)}")
        apply_txt = pg.locator("#sheetApply").inner_text()
        check("모바일: 시트 적용 버튼에 결과 수 반영", str(len(exp_ids)) in apply_txt, apply_txt)
        pg.click("#sheetApply")
        pg.wait_for_timeout(300)
        check("모바일: 시트 적용 후 닫힘·필터 배지 3", pg.locator("#sheetRoot .sheet").count() == 0 and pg.locator("#fbCount").inner_text().strip() == "3", pg.locator("#fbCount").inner_text())
        after_ids = card_ids(pg)
        check("모바일: 적용된 목록도 동일", set(after_ids) == exp_ids, f"n={len(after_ids)}")
        check("모바일: 결과 카드 모두 4.2★ 이상", all((by_id[i].get("score") or 0) >= 4.2 for i in after_ids), "")
        pg.click("#clearAll")
        pg.wait_for_timeout(300)
        check(f"모바일: 전체 초기화 → {TOTAL}", pg.locator("#appList .app-row").count() == TOTAL and not pg.locator("#clearAll").is_visible())

        # 6-2. 기존 필터(카테고리·언어·제품 불만) 조합
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(250)
        pg.click("#sheetRoot .pick[data-group=role][data-value=gap]"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=genre][data-value=productivity]"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=lang][data-value=ko]"); pg.wait_for_timeout(150)
        pg.select_option("#f-prodpain", "c_data"); pg.wait_for_timeout(250)
        n_sheet = pg.locator("#appList .app-row").count()
        check("모바일: 시트 필터 조합(틈새+생산성+한국어+데이터손실)", n_sheet == len(exp_combo) and set(card_ids(pg)) == {a["id"] for a in exp_combo}, f"n={n_sheet}, exp={len(exp_combo)}")
        pg.click("#sheetApply"); pg.wait_for_timeout(250)
        check("모바일: 조합 필터 배지 4", pg.locator("#fbCount").inner_text().strip() == "4", pg.locator("#fbCount").inner_text())
        pg.click("#clearAll"); pg.wait_for_timeout(250)

        # 7. 따라할 인기앱 상세 X-Ray (대표 스크린샷)
        pg.click(".qchip[data-q=benchmark]"); pg.wait_for_timeout(350)
        pg.locator("#appList .app-row").first.click()
        pg.wait_for_selector("#detail:not([hidden]) .d-tabs")
        pg.wait_for_timeout(700)
        check("모바일: 인기앱 카드 → 상세 진입", pg.locator("#detail").get_attribute("hidden") is None and f"#/app/{top_bench_id}" in pg.url, pg.url)
        check("모바일: 상세 역할 배지 '따라할 인기앱'", pg.locator("#detail .role-pill.benchmark").count() == 1 and pg.locator("#detail .role-pill").inner_text().strip() == "따라할 인기앱")
        tabs = pg.locator("#detailTabs .dtab")
        tab_labels = [tabs.nth(i).inner_text().split("\n")[0].strip() for i in range(tabs.count())]
        check("모바일: 별점별 X-Ray 5탭", tabs.count() == 5 and tab_labels[0] == "개요" and "4~5★" in tab_labels[1] and tab_labels[4] == "전체 리뷰", str(tab_labels))
        stats_txt = pg.locator("#detail .d-stats").inner_text().replace("\n", " ")
        check("모바일: 상세 통계에 따라할 점수·리뷰 수", "따라할 점수" in stats_txt and f"{top_bench['benchmarkScore']:.1f}" in stats_txt and "리뷰" in stats_txt, stats_txt)
        shot(pg, "03-mobile-detail-overview.png")
        pg.click("#detailTabs .dtab[data-tab=strengths]")
        pg.wait_for_timeout(500)
        n_pos_cards = pg.locator("#detailBody .tag-card").count()
        n_quotes = pg.locator("#detailBody .tag-card .quote").count()
        strengths_txt = pg.locator("#detailBody").inner_text()
        check("모바일: 인기앱 '4~5★ 강점' 탭 — 태그 카드·원문 풍부", n_pos_cards >= 3 and n_quotes >= 6 and "따라할 점" in strengths_txt, f"cards={n_pos_cards}, quotes={n_quotes}")
        check("모바일: 강점 탭에 따라할 점 플레이북", "플레이북" in strengths_txt or "온보딩" in strengths_txt or "1단계" in strengths_txt, strengths_txt[:80].replace("\n", " "))
        shot(pg, "v2-benchmark-detail.png")
        pg.click("#detailTabs .dtab[data-tab=balanced]"); pg.wait_for_timeout(350)
        bal_txt = pg.locator("#detailBody").inner_text()
        check("모바일: '3★ 장단점' 탭", pg.locator("#detailBody .tag-card").count() >= 1 and ("3★" in bal_txt), pg.locator("#detailTabs .dtab.active").inner_text())
        pg.click("#detailTabs .dtab[data-tab=pain]"); pg.wait_for_timeout(350)
        check("모바일: '1~2★ 개선 기회' 탭", (pg.locator("#detailBody .tag-card").count() >= 1) or ("1~2★" in pg.locator("#detailBody").inner_text()), str(pg.locator("#detailBody .tag-card").count()))
        pg.click("#detailTabs .dtab[data-tab=reviews]"); pg.wait_for_timeout(500)
        n_rev = pg.locator("#dr-review-list .review-item").count()
        check("모바일: '전체 리뷰' 탭·원문·별점 탭", n_rev >= 20 and pg.locator("#dr-stars button").count() == 5, f"items={n_rev}")
        check("모바일: 상세 상단 뒤로가기 버튼", pg.locator("#detail [data-action=closeDetail]").count() == 1)
        pg.click("#detail [data-action=closeDetail]"); pg.wait_for_timeout(350)
        check("모바일: 상세 뒤로가기 → 인기앱 랭킹 유지", pg.locator("#detail").is_hidden() and pg.locator("#appList .app-row").count() == N_BENCH, pg.url)

        # 7-2. 틈새 기회 앱 상세(기존 기능 유지)
        pg.click(".qchip[data-q=all]"); pg.wait_for_timeout(250)
        pg.goto(base + "#/app/com.naraorganics.nara", wait_until="networkidle")
        pg.wait_for_selector("#detail:not([hidden]) .d-tabs")
        pg.wait_for_timeout(500)
        check("모바일: 틈새 기회 앱 상세(딥링크) 유지", "Nara Baby" in pg.locator("#detail .d-hero h1").inner_text() and pg.locator("#detail .role-pill.gap").count() == 1 and pg.locator("#detailTabs .dtab").count() == 5)
        pg.locator("#detail .d-actions [data-action=toggleBookmark]").click(); pg.wait_for_timeout(250)
        bm = pg.evaluate("JSON.parse(localStorage.getItem('appradar.bookmarks.v1')||'{}')")
        check("모바일: 북마크 저장(localStorage)", len(bm) == 1 and "com.naraorganics.nara" in bm, str(list(bm.keys())))
        pg.click("#detail [data-action=closeDetail]"); pg.wait_for_timeout(300)

        # 8. 저장 탭
        pg.click("#bottomNav .nav-item[data-view=saved]"); pg.wait_for_timeout(300)
        check("모바일: 하단 '저장' 탭 → 북마크 표시", pg.locator(".view-saved .saved-card").count() == 1, str(pg.locator(".view-saved .saved-card").count()))
        pg.fill(".saved-note", "1차 후보"); pg.wait_for_timeout(150)
        note_ok = pg.evaluate("Object.values(JSON.parse(localStorage.getItem('appradar.bookmarks.v1')||'{}'))[0].note") == "1차 후보"
        check("모바일: 북마크 메모 저장", note_ok)

        # 9. 트렌드 탭 — 새 데이터 수치 반영
        pg.click("#bottomNav .nav-item[data-view=trends]"); pg.wait_for_timeout(1400)
        trends_sub = pg.locator(".view-trends .view-sub").inner_text()
        check("모바일: 트렌드 부제에 전체 앱·리뷰 수 반영", f"{TOTAL}개 앱" in trends_sub and f"{REV_TOTAL:,}건" in trends_sub, trends_sub)
        check("모바일: 트렌드 히트맵 셀", pg.locator("table.heat td[data-action=heatCell]").count() > 20, str(pg.locator("table.heat td[data-action=heatCell]").count()))
        check("모바일: 트렌드 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        check("모바일: 히트맵 모드 세그먼트 4개", pg.locator("#heat-seg button").count() == 4)
        shot(pg, "07-mobile-trends.png")
        pg.click("#heat-seg button[data-mode=strength]"); pg.wait_for_timeout(350)
        check("모바일: 히트맵 '따라할 강점' 모드 전환", pg.locator("#heat-seg button.on[data-mode=strength]").count() == 1 and pg.locator("table.heat td[data-mode=strength]").count() > 10)
        pg.locator("table.heat td[data-action=heatCell]").first.click(); pg.wait_for_timeout(400)
        check("모바일: 히트맵 셀 → 탐색 필터 이동", pg.locator(".view-explore").count() == 1 and pg.locator("#appList .app-row").count() < TOTAL, f"n={pg.locator('#appList .app-row').count()}")
        pg.click("#clearAll"); pg.wait_for_timeout(250)

        # 10. 리포트 탭 — 수치·인기앱 블록·내보내기
        pg.click("#bottomNav .nav-item[data-view=report]"); pg.wait_for_timeout(1400)
        hero = pg.locator(".issue-hero").inner_text().replace("\n", " ")
        check("모바일: 리포트 상단 KPI(전체 앱·틈새·인기앱·리뷰)", f"{TOTAL}" in hero and f"{N_BENCH}" in hero and f"{REV_TOTAL:,}" in hero, hero[:160])
        rep_txt = pg.locator(".view-report").inner_text()
        check("모바일: 리포트 '따라할 인기앱 Top 5' 블록", "따라할 인기앱 Top 5" in rep_txt and top_bench["title"][:10] in rep_txt, "")
        check("모바일: 리포트 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
        shot(pg, "08-mobile-report.png", full=True)
        pth = os.path.join(args.shots, "downloads"); os.makedirs(pth, exist_ok=True)
        with pg.expect_download() as dl:
            pg.click(".export-card [data-action=exportMd]")
        dd = dl.value; fp = os.path.join(pth, dd.suggested_filename); dd.save_as(fp)
        md = open(fp, encoding="utf-8").read()
        check("모바일: Markdown 리포트(전체 앱·인기앱 블록 포함)", dd.suggested_filename.endswith(".md") and md.startswith("# AppRadar") and "따라할 인기앱 Top 5" in md and "| # |" in md and "SeriesSnap · seriessnap.co@gmail.com" in md, f"{dd.suggested_filename} ({len(md)} chars)")
        with pg.expect_download() as dl:
            pg.click(".export-card [data-action=exportCsv]")
        dd = dl.value; fp = os.path.join(pth, dd.suggested_filename); dd.save_as(fp)
        csv_lines = open(fp, encoding="utf-8-sig").read().strip().splitlines()
        check(f"모바일: CSV 내보내기({TOTAL}행+헤더·앱유형 컬럼)", len(csv_lines) == TOTAL + 1 and "앱유형" in csv_lines[0] and "인기앱점수" in csv_lines[0], f"lines={len(csv_lines)}")
        with pg.expect_download() as dl:
            pg.click(".export-card [data-action=exportJson]")
        dd = dl.value; fp = os.path.join(pth, dd.suggested_filename); dd.save_as(fp)
        js_txt = json.load(open(fp, encoding="utf-8"))
        check(f"모바일: JSON 내보내기(AppRadar·{TOTAL}개)", js_txt.get("generator") == "AppRadar" and js_txt.get("count") == TOTAL, str(js_txt.get("count")))

        # 11. KO/EN/JA 전환
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(300)
        pg.click("#langSwitch button[data-lang=en]"); pg.wait_for_timeout(400)
        chips_en = pg.locator("#quickChips").inner_text().replace("\n", " ")
        check("모바일: EN 전환 — 퀵 칩·타이틀", "Overall ranking" in chips_en and "Popular apps to copy" in chips_en and "Play Store review niche radar" in pg.title(), chips_en)
        check("모바일: EN 전환 — 랭킹 규칙", "Overall ranking =" in pg.locator("#rankRule").inner_text(), pg.locator("#rankRule").inner_text()[:60])
        pg.click(".qchip[data-q=benchmark]"); pg.wait_for_timeout(300)
        en_card = pg.locator("#appList .app-row").first.inner_text()
        check("모바일: EN 전환 — 카드 라벨", "Strength to copy TOP" in en_card and "reviews" in en_card, en_card.replace("\n", " ")[:90])
        pg.click("#btnFilter"); pg.wait_for_timeout(300)
        en_sheet = pg.locator("#sheetRoot .sheet").inner_text()
        check("모바일: EN 전환 — 필터 시트", "App type" in en_sheet and "Min reviews" in en_sheet and "Overall ranking" in en_sheet, en_sheet[:60].replace("\n", " "))
        shot(pg, "09-mobile-en-sheet.png")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
        pg.click("#bottomNav .nav-item[data-view=trends]"); pg.wait_for_timeout(350)
        check("모바일: EN 전환 — 트렌드 화면", "Evaluation trends" in pg.locator(".view-title").inner_text(), pg.locator(".view-title").inner_text())
        pg.click("#bottomNav .nav-item[data-view=saved]"); pg.wait_for_timeout(300)
        check("모바일: EN 전환 — 저장 화면", pg.locator(".view-title").inner_text().strip() == "Saved", pg.locator(".view-title").inner_text())
        pg.click("#bottomNav .nav-item[data-view=report]"); pg.wait_for_timeout(300)
        check("모바일: EN 전환 — 리포트 화면", pg.locator(".view-title").inner_text().strip() == "Report" and "Top 5 popular apps to copy" in pg.locator(".view-report").inner_text(), pg.locator(".view-title").inner_text())
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(300)
        pg.locator("#appList .app-row").first.click(); pg.wait_for_selector("#detail:not([hidden]) .d-tabs"); pg.wait_for_timeout(400)
        en_tabs = [pg.locator("#detailTabs .dtab").nth(i).inner_text().split("\n")[0] for i in range(5)]
        check("모바일: EN 전환 — 상세 5탭", en_tabs[0] == "Overview" and "4–5★" in en_tabs[1] and en_tabs[4] == "All reviews", str(en_tabs))
        pg.click("#detail [data-action=closeDetail]"); pg.wait_for_timeout(300)

        pg.click("#langSwitch button[data-lang=ja]"); pg.wait_for_timeout(400)
        nav_ja = [pg.locator("#bottomNav .nav-item").nth(i).locator("span").first.inner_text().strip() for i in range(4)]
        check("모바일: JA 전환 — 하단 탭", nav_ja == ["探索", "トレンド", "保存", "レポート"], str(nav_ja))
        chips_ja = pg.locator("#quickChips").inner_text().replace("\n", " ")
        check("모바일: JA 전환 — 퀵 칩", "総合ランキング" in chips_ja and "真似すべき人気アプリ" in chips_ja, chips_ja)
        pg.click("#btnFilter"); pg.wait_for_timeout(300)
        sheet_ja = pg.locator("#sheetRoot .sheet").inner_text()
        check("모바일: JA 전환 — 필터 시트", "アプリ類型" in sheet_ja and "最低レビュー数" in sheet_ja and "件のアプリを見る" in sheet_ja, sheet_ja[:60].replace("\n", " "))
        shot(pg, "09-mobile-ja-sheet.png")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
        pg.click("#langSwitch button[data-lang=ko]"); pg.wait_for_timeout(350)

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
        pg2.wait_for_timeout(400)
        check(f"데스크톱: 전체 랭킹 카드 {TOTAL}개", pg2.locator("#appList .app-row").count() == TOTAL)
        nav2 = pg2.locator("#bottomNav").evaluate("el => { const s = getComputedStyle(el); const r = el.getBoundingClientRect(); return {dir:s.flexDirection, w:r.width, left:r.left, top:r.top, pos:s.position}; }")
        check("데스크톱: 좌측 세로 내비게이션 레일", nav2["dir"] == "column" and nav2["w"] == 216 and nav2["pos"] == "fixed" and nav2["left"] == 0, str(nav2))
        cols = pg2.locator("#appList").evaluate("el => getComputedStyle(el).gridTemplateColumns")
        check("데스크톱: 앱 리스트 2열 그리드", len(cols.split()) == 2, cols)
        check("데스크톱: 브랜드·언어 전환", pg2.locator("#brandName").inner_text() == "AppRadar" and pg2.locator("#langSwitch button").count() == 3)
        shot(pg2, "10-desktop-explore.png")
        pg2.click(".qchip[data-q=benchmark]"); pg2.wait_for_timeout(400)
        check(f"데스크톱: 따라할 인기앱 랭킹 전환 {N_BENCH}개", pg2.locator("#appList .app-row").count() == N_BENCH and pg2.locator("#appList .app-row").first.locator(".rank-b").inner_text().strip() == "#1")
        shot(pg2, "11-desktop-benchmark-ranking.png")
        pg2.click("#btnFilter"); pg2.wait_for_timeout(350)
        sheet_box2 = pg2.locator("#sheetRoot .sheet").bounding_box()
        check("데스크톱: 필터 모달 중앙 표시", sheet_box2 is not None and sheet_box2["y"] > 20 and sheet_box2["y"] + sheet_box2["height"] < 1000, str(sheet_box2))
        shot(pg2, "12-desktop-filter-modal.png")
        pg2.keyboard.press("Escape"); pg2.wait_for_timeout(200)
        pg2.goto(base + f"#/app/{top_bench_id}", wait_until="networkidle")
        pg2.wait_for_selector("#detail:not([hidden]) .d-tabs"); pg2.wait_for_timeout(500)
        check("데스크톱: 인기앱 딥링크 상세 진입", pg2.locator("#detail .role-pill.benchmark").count() == 1 and pg2.locator("#detailTabs .dtab").count() == 5)
        pg2.click("#detailTabs .dtab[data-tab=strengths]"); pg2.wait_for_timeout(400)
        check("데스크톱: 상세 4~5★ 강점 태그 카드", pg2.locator("#detailBody .tag-card").count() >= 3)
        shot(pg2, "13-desktop-benchmark-detail.png")
        pg2.click("#detail [data-action=closeDetail]"); pg2.wait_for_timeout(300)
        pg2.click("#bottomNav .nav-item[data-view=trends]"); pg2.wait_for_timeout(500)
        check("데스크톱: 트렌드 히트맵", pg2.locator("table.heat td[data-action=heatCell]").count() > 20)
        pg2.click("#bottomNav .nav-item[data-view=report]"); pg2.wait_for_timeout(400)
        check("데스크톱: 리포트", pg2.locator(".issue-hero").count() == 1 and "따라할 인기앱 Top 5" in pg2.locator(".view-report").inner_text())
        check("데스크톱: 가로 오버플로 없음", pg2.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
        check("데스크톱: 콘솔·페이지 에러 0", len(console_errors) == m_err, "; ".join(console_errors[m_err:m_err + 3]))
        ctx2.close()
        browser.close()

    ok = sum(1 for r in results if r["ok"])
    total = len(results)
    report = {"base": base, "passed": ok, "total": total, "results": results, "consoleErrors": console_errors,
              "data": {"apps": TOTAL, "gap": N_GAP, "benchmark": N_BENCH, "reviews": REV_TOTAL}}
    tag = "live" if args.base else "local"
    out = os.path.join(args.shots, f"verify-report-{tag}.json")
    json.dump(report, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n{ok}/{total} PASS · report: {out}")
    sys.exit(0 if ok == total and not console_errors else 1)


if __name__ == "__main__":
    main()
