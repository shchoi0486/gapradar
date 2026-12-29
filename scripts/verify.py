#!/usr/bin/env python3
"""AppRadar v4 Playwright 검증 — 모바일(390×844) · 데스크톱(1440×1000).

v4 검증 항목
- 하단 탭 5개 순서(인기앱 · 틈새기회 · 트렌드 · 저장 · 리포트) + 390px 라벨 한 줄·겹침 없음
- 첫 화면(라우트 없음 / #/ / #/popular) = 인기앱 탭, #/gap · #/explore = 틈새기회 탭
- 인기앱: 제목 "인기앱" · 부제(앱 57개) · 퀵 칩 4개(종합 추천/평점 높은순/리뷰 많은순/다운로드 많은순) · 쉬운 말 한 줄 설명
- 틈새기회: 제목 "틈새기회" · 부제(앱 73개) · 퀵 칩 4개(종합 추천/불만 높은순/기능·UX 불만/다운로드 많은순) · 쉬운 말 한 줄 설명 · 정렬 검증
- 트렌드/저장/리포트 탭 제목 아래 한 줄 설명
- 필터 바텀시트 다중 선택(인기앱 평점 2구간 / 틈새기회 카테고리 2개 + 평점 2구간 + 제품 불만 2개)
- 상세 페이지 평점 분포 한 줄, KO/EN/JA 전환, 콘솔·페이지 에러 0
- 대표 스크린샷 v4-popular-first.png / v4-gap-tab.png

실행: python3 scripts/verify.py [--base URL] [--shots DIR]
"""
import argparse, json, os, sys, threading, functools, re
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
    bench = [a for a in apps if a.get("role") == "benchmark"]
    gap = [a for a in apps if a.get("role") != "benchmark"]
    N_BENCH, N_GAP = len(bench), len(gap)

    def exp_order(lst, key):
        # app.js filteredApps() 정렬과 동일: 값 내림차순 → rank 오름차순 → score 내림차순
        return [a["id"] for a in sorted(lst, key=lambda a: (-(a.get(key) or 0), a.get("rank") or 999, -(a.get("score") or 0)))]

    exp_bench_rank = exp_order(bench, "benchmarkScore")
    exp_bench_score = exp_order(bench, "score")
    exp_bench_reviews = exp_order(bench, "ratings")
    exp_bench_installs = exp_order(bench, "installs")
    exp_gap_rank = exp_order(gap, "legacyScore")
    exp_gap_low = exp_order(gap, "lowShare")
    exp_gap_prod = exp_order(gap, "topProductShare")
    exp_gap_installs = exp_order(gap, "installs")

    # 인기앱 필터: 평점 4.5★+ / 4.2–4.5 (벤치마킹 앱 57개 모두 4.2★+)
    exp_45_bench = [a for a in bench if (a.get("score") or 0) >= 4.5]
    exp_42_45_bench = [a for a in bench if 4.2 <= (a.get("score") or 0) < 4.5]

    # 틈새기회 필터: 카테고리(금융·생산성) + 평점 2구간(3.2–3.6 · 2.5–3.2)
    exp_gap_geo = [a for a in gap if a.get("gg") in ("finance", "productivity") and 3.2 <= (a.get("score") or 0) < 3.6]
    exp_gap_geo2 = [a for a in gap if a.get("gg") in ("finance", "productivity") and (3.2 <= (a.get("score") or 0) < 3.6 or 2.5 <= (a.get("score") or 0) < 3.2)]
    exp_gap_prod2 = [a for a in gap if any(t[0] in ("c_data", "c_bug") for t in (a.get("lowTags") or []))]
    exp_45_geo = [a for a in exp_45_bench if a.get("gg") in ("finance", "productivity")]

    # 상세: 평점 분포 우측 숫자가 긴 앱
    detail_app = next(a for a in apps if a["title"].startswith("메모장"))
    detail_id = detail_app["id"]
    dhist = detail_app.get("histogram") or [0, 0, 0, 0, 0]
    dtotal = sum(dhist) or 1
    exp_cnt_5 = f"{dhist[4]:,} · {dhist[4] / dtotal * 100:.1f}%"

    def shot(pg, name, full=False):
        p = os.path.join(args.shots, args.prefix + name)
        pg.screenshot(path=p, full_page=full)
        return p

    def card_ids(pg):
        return pg.eval_on_selector_all("#appList .app-row", "els => els.map(e => e.dataset.id)")

    def nav_info(pg):
        return pg.eval_on_selector_all("#bottomNav .nav-item", """els => els.map(e => {
            const sp = e.querySelector('span:not(.nav-badge)');
            const r = e.getBoundingClientRect();
            const sr = sp ? sp.getBoundingClientRect() : null;
            const cs = sp ? getComputedStyle(sp) : null;
            return {view: e.dataset.view, active: e.classList.contains('active'),
                    label: sp ? sp.textContent.trim() : e.innerText.trim(), w: r.width, h: r.height,
                    spanW: sr ? sr.width : 0, spanH: sr ? sr.height : 0, fs: cs ? parseFloat(cs.fontSize) : 0,
                    scrollW: sp ? sp.scrollWidth : 0, clientW: sp ? sp.clientWidth : 0};
        })""")

    def chip_labels(pg):
        n = pg.locator("#quickChips .qchip").count()
        return [pg.locator("#quickChips .qchip").nth(i).inner_text().replace("\n", " ").strip() for i in range(n)]

    def single_line(pg, sel):
        return pg.eval_on_selector_all(sel, """els => els.map(e => {
            const r = e.getBoundingClientRect();
            const rects = e.getClientRects().length;
            const cs = getComputedStyle(e);
            return {text: e.textContent.trim().slice(0, 40), h: Math.round(r.height * 10) / 10,
                    rects: rects, ws: cs.whiteSpace, sw: e.scrollWidth, cw: e.clientWidth,
                    lines: Math.round(r.height / parseFloat(cs.lineHeight || 0))};
        })""")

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

        check("모바일: 타이틀 AppRadar", "AppRadar" in pg.title(), pg.title())
        check("모바일: 첫 화면(라우트 없음) = 인기앱 탭", pg.locator("#bottomNav .nav-item.active").get_attribute("data-view") == "popular",
              pg.locator("#bottomNav .nav-item.active").get_attribute("data-view"))
        check("모바일: 첫 화면 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"),
              pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        ni = nav_info(pg)
        labels = [n["label"] for n in ni]
        check("모바일: 하단 탭 5개 순서(인기앱·틈새기회·트렌드·저장·리포트)", len(ni) == 5 and labels == ["인기앱", "틈새기회", "트렌드", "저장", "리포트"], str(labels))
        check("모바일: 하단 탭 데이터 뷰 순서(popular·explore·trends·saved·report)", [n["view"] for n in ni] == ["popular", "explore", "trends", "saved", "report"], str([n["view"] for n in ni]))
        check("모바일: 하단 탭 라벨 한 줄·겹침 없음(5개 균등)",
              all(n["spanH"] <= 16 and n["spanW"] <= n["w"] + 0.5 and n["spanW"] <= 70 for n in ni) and all(abs(n["w"] - 78) < 2 for n in ni),
              str([(n["label"], round(n["w"], 1), round(n["spanW"], 1), n["spanH"]) for n in ni]))
        nav_box = pg.locator("#bottomNav").bounding_box()
        check("모바일: 하단 탭이 뷰포트 하단에 고정", nav_box is not None and abs((nav_box["y"] + nav_box["height"]) - 844) < 2, str(nav_box))

        # ---------- 인기앱 탭 (첫 화면) ----------
        check("모바일: 인기앱 제목 '인기앱'", pg.locator(".popular-head .view-title").inner_text().strip() == "인기앱", pg.locator(".popular-head .view-title").inner_text())
        psub = pg.locator(".popular-head .view-sub").inner_text().strip()
        check(f"모바일: 인기앱 부제 명확한 설명('…따라할 만한 앱 {N_BENCH}개')", psub == f"평점·리뷰·다운로드가 높아 그대로 따라할 만한 앱 {N_BENCH}개", psub)
        ids_pop = card_ids(pg)
        check(f"모바일: 인기앱 기본 목록 = 따라할 인기앱 {N_BENCH}개", len(ids_pop) == N_BENCH and all(by_id[i]["role"] == "benchmark" for i in ids_pop), f"n={len(ids_pop)}")
        check("모바일: 인기앱 기본 정렬 = 종합 추천(따라할 점수)순", ids_pop == exp_bench_rank, f"{ids_pop[:3]} vs {exp_bench_rank[:3]}")
        check("모바일: 인기앱 #1 배지", pg.locator("#appList .app-row").first.locator(".rank-b").inner_text().strip() == "#1")
        pchips = chip_labels(pg)
        check("모바일: 인기앱 퀵 칩 4개(종합 추천·평점 높은순·리뷰 많은순·다운로드 많은순)",
              pchips == ["종합 추천", "평점 높은순", "리뷰 많은순", "다운로드 많은순"], str(pchips))
        rule_pop = pg.locator("#rankRule").inner_text().strip()
        check("모바일: 인기앱 종합 추천 한 줄 설명(쉬운 말)", rule_pop == "평점·리뷰·다운로드·칭찬 비중을 함께 본 추천순", rule_pop)
        check("모바일: 랭킹 설명에 수식(log·×) 없음", "log" not in rule_pop and "×" not in rule_pop, rule_pop)
        check("모바일: 인기앱 기본 필터 배지 0", pg.locator("#fbCount").is_hidden(), pg.locator("#fbCount").inner_text() if not pg.locator("#fbCount").is_hidden() else "hidden")
        shot(pg, "v4-popular-first.png")

        pg.click("#quickChips .qchip[data-q=scoreDesc]"); pg.wait_for_timeout(300)
        check("모바일: 인기앱 '평점 높은순' 정렬", card_ids(pg) == exp_bench_score, f"{card_ids(pg)[:3]}")
        check("모바일: 인기앱 '평점 높은순' 설명", pg.locator("#rankRule").inner_text().strip() == "Play 평점이 높은 앱부터", pg.locator("#rankRule").inner_text())
        pg.click("#quickChips .qchip[data-q=reviews]"); pg.wait_for_timeout(300)
        check("모바일: 인기앱 '리뷰 많은순' 정렬", card_ids(pg) == exp_bench_reviews, f"{card_ids(pg)[:3]}")
        check("모바일: 인기앱 '리뷰 많은순' 설명", pg.locator("#rankRule").inner_text().strip() == "리뷰(평점) 수가 많은 앱부터", pg.locator("#rankRule").inner_text())
        pg.click("#quickChips .qchip[data-q=installs]"); pg.wait_for_timeout(300)
        check("모바일: 인기앱 '다운로드 많은순' 정렬", card_ids(pg) == exp_bench_installs, f"{card_ids(pg)[:3]}")
        check("모바일: 인기앱 '다운로드 많은순' 설명", pg.locator("#rankRule").inner_text().strip() == "다운로드(설치) 수가 많은 앱부터", pg.locator("#rankRule").inner_text())
        pg.click("#quickChips .qchip[data-q=recommend]"); pg.wait_for_timeout(300)
        check("모바일: 인기앱 '종합 추천' 복귀", card_ids(pg) == exp_bench_rank)

        # ---------- 인기앱 필터: 4.5★+ / 4.2–4.5 다중 선택 ----------
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(300)
        sheet_txt = pg.locator("#sheetRoot .sheet-body").inner_text()
        check("모바일: 시트 섹션 10개 유지", pg.locator("#sheetRoot .fgroup").count() == 10, str(pg.locator("#sheetRoot .fgroup").count()))
        check("모바일: 평점 구간 라벨(4.5★+ / 4.2 – 4.5 / 3.6 – 4.2 / 3.2 – 3.6 / 2.5 – 3.2)",
              all(k in sheet_txt for k in ["4.5★+", "4.2 – 4.5", "3.6 – 4.2", "3.2 – 3.6", "2.5 – 3.2"]), sheet_txt[:100].replace("\n", " "))
        check("모바일: 다중 선택 안내(인기앱 기본은 앱 유형 1개 선택)", sheet_txt.count("여러 개 선택 가능") == 5 and sheet_txt.count("1개 선택") == 1, f"multi={sheet_txt.count('여러 개 선택 가능')} sel1={sheet_txt.count('1개 선택')}")
        pg.click("#sheetRoot .pick[data-group=score][data-value='45plus']"); pg.wait_for_timeout(200)
        ids_45 = card_ids(pg)
        check(f"모바일: '4.5★+' 필터 → {len(exp_45_bench)}개", set(ids_45) == {a['id'] for a in exp_45_bench} and len(ids_45) == len(exp_45_bench), f"n={len(ids_45)}")
        check("모바일: 4.5★+ 선택 시 배지 1", (not pg.locator("#fbCount").is_hidden()) and pg.locator("#fbCount").inner_text().strip() == "1", pg.locator("#fbCount").inner_text())
        pg.click("#sheetRoot .pick[data-group=score][data-value='42to45']"); pg.wait_for_timeout(250)
        ids_both = card_ids(pg)
        exp_both = set(a["id"] for a in exp_45_bench) | set(a["id"] for a in exp_42_45_bench)
        check(f"모바일: '4.5★+' + '4.2–4.5' 동시 선택(OR) → {len(exp_both)}개", set(ids_both) == exp_both and len(ids_both) == len(exp_both), f"n={len(ids_both)} exp={len(exp_both)}")
        check("모바일: 활성 필터 배지 = 2", pg.locator("#fbCount").inner_text().strip() == "2", pg.locator("#fbCount").inner_text())
        check("모바일: 섹션 힌트 '2개 선택'", pg.locator("#sheetRoot .fgroup[data-multi-group=score] .fgroup-hint").inner_text().strip() == "2개 선택")
        pg.click("#sheetRoot .pick[data-group=score][data-value='']"); pg.wait_for_timeout(200)
        check("모바일: '전체' 칩 → 평점 다중 선택 초기화", card_ids(pg) == exp_bench_rank and pg.locator("#sheetRoot .pick[data-group=score].on").count() == 1)
        pg.click("#sheetRoot .sheet-head .icon-btn"); pg.wait_for_timeout(200)

        # ---------- 틈새기회 탭 ----------
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(400)
        check("모바일: 틈새기회 탭 해시 #/gap", "#/gap" in pg.url, pg.url)
        check("모바일: 틈새기회 제목 '틈새기회'", pg.locator(".gap-head .view-title").inner_text().strip() == "틈새기회", pg.locator(".gap-head .view-title").inner_text())
        gsub = pg.locator(".gap-head .view-sub").inner_text().strip()
        check(f"모바일: 틈새기회 부제 명확한 설명('…들어갈 만한 앱 {N_GAP}개')", gsub == f"불만이 쌓여 더 잘 만들어 들어갈 만한 앱 {N_GAP}개", gsub)
        ids_gap = card_ids(pg)
        check(f"모바일: 틈새기회 기본 목록 = 틈새 기회 {N_GAP}개", len(ids_gap) == N_GAP and all(by_id[i]["role"] != "benchmark" for i in ids_gap), f"n={len(ids_gap)}")
        check("모바일: 틈새기회 기본 정렬 = 종합 추천(기회 점수)순", ids_gap == exp_gap_rank, f"{ids_gap[:3]} vs {exp_gap_rank[:3]}")
        gchips = chip_labels(pg)
        check("모바일: 틈새기회 퀵 칩 4개(종합 추천·불만 높은순·기능·UX 불만·다운로드 많은순)",
              gchips == ["종합 추천", "불만 높은순", "기능·UX 불만", "다운로드 많은순"], str(gchips))
        rule_gap = pg.locator("#rankRule").inner_text().strip()
        check("모바일: 틈새기회 종합 추천 한 줄 설명(쉬운 말)", rule_gap == "평점이 낮고 1~2★ 불만·리뷰·다운로드가 많을수록 위로 — 빈틈이 큰 순", rule_gap)
        check("모바일: 틈새기회 설명에 수식(log·×) 없음", "log" not in rule_gap and "×" not in rule_gap, rule_gap)
        check("모바일: 틈새기회 기본 필터 배지 0", pg.locator("#fbCount").is_hidden(), pg.locator("#fbCount").inner_text() if not pg.locator("#fbCount").is_hidden() else "hidden")
        check("모바일: 틈새기회 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
        shot(pg, "v4-gap-tab.png")

        pg.click("#quickChips .qchip[data-q=lowShare]"); pg.wait_for_timeout(300)
        check("모바일: 틈새기회 '불만 높은순' 정렬(1~2★ 비중)", card_ids(pg) == exp_gap_low, f"{card_ids(pg)[:3]}")
        check("모바일: '불만 높은순' 설명", pg.locator("#rankRule").inner_text().strip() == "1~2★ 불만 비중이 높은 앱부터", pg.locator("#rankRule").inner_text())
        pg.click("#quickChips .qchip[data-q=productPain]"); pg.wait_for_timeout(300)
        check("모바일: 틈새기회 '기능·UX 불만' 정렬(제품 불만 비중)", card_ids(pg) == exp_gap_prod, f"{card_ids(pg)[:3]}")
        check("모바일: '기능·UX 불만' 설명(광고·결제 제외)", pg.locator("#rankRule").inner_text().strip() == "광고·결제 불만 제외, 앱 기능·버그·사용성 불만 비중이 큰 순", pg.locator("#rankRule").inner_text())
        pg.click("#quickChips .qchip[data-q=installs]"); pg.wait_for_timeout(300)
        check("모바일: 틈새기회 '다운로드 많은순' 정렬", card_ids(pg) == exp_gap_installs, f"{card_ids(pg)[:3]}")
        check("모바일: 틈새기회 '다운로드 많은순' 설명", pg.locator("#rankRule").inner_text().strip() == "다운로드(설치) 수가 많은 앱부터", pg.locator("#rankRule").inner_text())
        pg.click("#quickChips .qchip[data-q=recommend]"); pg.wait_for_timeout(300)
        check("모바일: 틈새기회 '종합 추천' 복귀", card_ids(pg) == exp_gap_rank)

        # ---------- 틈새기회 필터: 카테고리 2개 + 평점 2구간 다중 OR ----------
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(250)
        gsheet_txt = pg.locator("#sheetRoot .sheet-body").inner_text()
        check("모바일: 틈새기회 시트 기본 앱 유형 1개 선택(틈새 기회)", gsheet_txt.count("여러 개 선택 가능") == 5 and gsheet_txt.count("1개 선택") == 1, f"multi={gsheet_txt.count('여러 개 선택 가능')} sel1={gsheet_txt.count('1개 선택')}")
        pg.click("#sheetRoot .pick[data-group=genre][data-value=finance]"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=genre][data-value=productivity]"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=score][data-value='32to36']"); pg.wait_for_timeout(250)
        ids_g1 = card_ids(pg)
        check(f"모바일: 틈새기회 카테고리 2개 + 평점 3.2–3.6 → {len(exp_gap_geo)}개", set(ids_g1) == {a['id'] for a in exp_gap_geo} and len(ids_g1) == len(exp_gap_geo), f"n={len(ids_g1)} exp={len(exp_gap_geo)}")
        check("모바일: 배지 개수 = 3(카테고리 2 + 평점 1)", pg.locator("#fbCount").inner_text().strip() == "3", pg.locator("#fbCount").inner_text())
        pg.click("#sheetRoot .pick[data-group=score][data-value='25to32']"); pg.wait_for_timeout(250)
        ids_g2 = card_ids(pg)
        check(f"모바일: 틈새기회 평점 2구간 동시 선택(OR) → {len(exp_gap_geo2)}개", set(ids_g2) == {a['id'] for a in exp_gap_geo2} and len(ids_g2) == len(exp_gap_geo2), f"n={len(ids_g2)} exp={len(exp_gap_geo2)}")
        check("모바일: 배지 개수 = 4(카테고리 2 + 평점 2)", pg.locator("#fbCount").inner_text().strip() == "4", pg.locator("#fbCount").inner_text())
        check("모바일: 결과가 2개 카테고리·2개 평점 구간에만 속함", all(by_id[i]["gg"] in ("finance", "productivity") and (by_id[i]["score"] or 0) >= 2.5 for i in ids_g2))
        pg.click("#sheetRoot .pick[data-group=genre][data-value='']"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=score][data-value='']"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=productPain][data-value=c_data]"); pg.wait_for_timeout(120)
        pg.click("#sheetRoot .pick[data-group=productPain][data-value=c_bug]"); pg.wait_for_timeout(200)
        check(f"모바일: 틈새기회 제품 불만 2개(데이터 손실 + 버그) OR → {len(exp_gap_prod2)}개", set(card_ids(pg)) == {a['id'] for a in exp_gap_prod2} and len(card_ids(pg)) == len(exp_gap_prod2), f"n={len(card_ids(pg))} exp={len(exp_gap_prod2)}")
        pg.click("#sheetRoot .pick[data-group=productPain][data-value='']"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .btn.primary"); pg.wait_for_timeout(250)
        check(f"모바일: 틈새기회 필터 전체 해제 후 기본 목록 복귀 → {N_GAP}개", card_ids(pg) == exp_gap_rank and pg.locator("#clearAll").is_hidden(), f"n={len(card_ids(pg))}")

        # ---------- 라우트 별칭 ----------
        pg.goto(base + "#/explore", wait_until="networkidle"); pg.wait_for_selector("#appList .app-row"); pg.wait_for_timeout(300)
        check("모바일: #/explore → 틈새기회 탭", pg.locator(".gap-head .view-title").count() == 1 and pg.locator(".gap-head .view-title").inner_text().strip() == "틈새기회" and len(card_ids(pg)) == N_GAP, f"n={len(card_ids(pg))}")
        pg.goto(base + "#/gap", wait_until="networkidle"); pg.wait_for_selector("#appList .app-row"); pg.wait_for_timeout(300)
        check("모바일: #/gap → 틈새기회 탭", pg.locator(".gap-head .view-title").count() == 1 and len(card_ids(pg)) == N_GAP)
        pg.goto(base + "#/popular", wait_until="networkidle"); pg.wait_for_selector("#appList .app-row"); pg.wait_for_timeout(300)
        check("모바일: #/popular → 인기앱 탭", pg.locator(".popular-head .view-title").count() == 1 and len(card_ids(pg)) == N_BENCH)
        pg.goto(base + "#/", wait_until="networkidle"); pg.wait_for_selector("#appList .app-row"); pg.wait_for_timeout(300)
        check("모바일: #/ → 인기앱 탭", pg.locator(".popular-head .view-title").count() == 1 and len(card_ids(pg)) == N_BENCH)

        # ---------- 상세: 평점 분포 줄바꿈 ----------
        pg.goto(base + "#/app/" + detail_id, wait_until="networkidle")
        pg.wait_for_selector(".hist-row .cnt"); pg.wait_for_timeout(400)
        cnts = single_line(pg, ".hist-row .cnt")
        check("모바일: 평점 분포 행 5개", len(cnts) == 5, str(len(cnts)))
        check("모바일: 상세 평점 분포 첫 행 숫자 포맷", cnts[0]["text"] == exp_cnt_5 if cnts else False, f"{cnts[0]['text'] if cnts else ''} vs {exp_cnt_5}")
        check("모바일: 평점 분포 우측 숫자 전부 한 줄(줄바꿈 없음)",
              all(c["rects"] == 1 and c["ws"] == "nowrap" and c["h"] <= 18 and c["sw"] <= c["cw"] + 1 for c in cnts), str([(c["text"], c["rects"], c["h"]) for c in cnts]))
        check("모바일: 상세 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
        for tab in ["strengths", "balanced", "pain", "reviews"]:
            pg.click(f".dtab[data-tab={tab}]"); pg.wait_for_timeout(200)
        pg.click(".dtab[data-tab=overview]"); pg.wait_for_timeout(200)
        pg.click(".detail-topbar .icon-btn[data-action=closeDetail]"); pg.wait_for_timeout(400)

        # ---------- 트렌드/저장/리포트: 제목 아래 한 줄 설명 ----------
        pg.goto(base, wait_until="networkidle"); pg.wait_for_selector("#appList .app-row"); pg.wait_for_timeout(300)
        exp_subs = {
            "trends": "어떤 카테고리에 불만·칭찬이 몰리는지 한눈에 보는 히트맵",
            "saved": "관심 있는 앱을 북마크하고 메모를 남기며, 최대 4개까지 나란히 비교합니다",
            "report": "이번 주 요약과 현재 목록을 CSV·JSON·Markdown 파일로 내려받습니다",
        }
        for v, phrase in exp_subs.items():
            pg.click(f"#bottomNav .nav-item[data-view={v}]"); pg.wait_for_timeout(400)
            ov = pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            sub_el = pg.locator("#main .view-sub")
            sub = sub_el.first.inner_text().strip() if sub_el.count() else ""
            check(f"모바일: {v} 탭 로딩·가로 오버플로 없음·제목 아래 설명", ov and pg.locator("#main .view").count() == 1 and phrase in sub, sub[:80])

        # ---------- EN / JA ----------
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(300)
        pg.click("#langSwitch button[data-lang=en]"); pg.wait_for_timeout(400)
        en_nav = [n["label"] for n in nav_info(pg)]
        check("모바일 EN: 하단 탭 라벨(Top Apps·Gap Picks·Trends·Saved·Reports)", en_nav == ["Top Apps", "Gap Picks", "Trends", "Saved", "Reports"], str(en_nav))
        en_ni = nav_info(pg)
        check("모바일 EN: 하단 탭 라벨 한 줄·겹침 없음", all(n["spanH"] <= 16 and n["spanW"] <= n["w"] + 0.5 for n in en_ni), str([(n["label"], round(n["w"], 1), round(n["spanW"], 1), n["spanH"]) for n in en_ni]))
        check("모바일 EN: 틈새기회 제목·부제·칩 번역", pg.locator(".gap-head .view-title").inner_text().strip() == "Gap Picks" and f"{N_GAP}" in pg.locator(".gap-head .view-sub").inner_text() and chip_labels(pg) == ["Recommended", "Most complaints", "Feature/UX issues", "Most downloads"], f"{pg.locator('.gap-head .view-title').inner_text()} | {chip_labels(pg)}")
        pg.click("#bottomNav .nav-item[data-view=popular]"); pg.wait_for_timeout(350)
        en_pop = chip_labels(pg)
        check("모바일 EN: 인기앱 퀵 칩 번역", en_pop == ["Recommended", "Highest rating", "Most reviews", "Most downloads"], str(en_pop))
        check("모바일 EN: 인기앱 제목·부제 번역", pg.locator(".popular-head .view-title").inner_text().strip() == "Top Apps" and f"{N_BENCH}" in pg.locator(".popular-head .view-sub").inner_text(), pg.locator(".popular-head .view-sub").inner_text())
        check("모바일 EN: 한 줄 설명 번역·수식 없음", pg.locator("#rankRule").inner_text().strip() == "Recommended order weighing rating, reviews, downloads and praise share", pg.locator("#rankRule").inner_text())
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(250)
        en_sheet = pg.locator("#sheetRoot .sheet-body").inner_text()
        check("모바일 EN: 시트 다중 선택 라벨(Multi-select)", all(k in en_sheet for k in ["4.5★+", "4.2 – 4.5", "Multi-select"]), en_sheet[:120].replace("\n", " "))
        check("모바일 EN: 번역 키 누락 없음", not re.search(r"\b(sheet|filters|popular|gap|quick|rankRule)\.[a-zA-Z]+", en_sheet))
        pg.click("#sheetRoot .sheet-head .icon-btn"); pg.wait_for_timeout(200)
        pg.goto(base + "#/app/" + detail_id, wait_until="networkidle"); pg.wait_for_selector(".hist-row .cnt"); pg.wait_for_timeout(400)
        en_cnts = single_line(pg, ".hist-row .cnt")
        check("모바일 EN: 평점 분포 숫자 한 줄", all(c["rects"] == 1 and c["h"] <= 18 and c["sw"] <= c["cw"] + 1 for c in en_cnts))
        pg.click(".detail-topbar .icon-btn[data-action=closeDetail]"); pg.wait_for_timeout(400)
        # JA
        pg.click("#langSwitch button[data-lang=ja]"); pg.wait_for_timeout(400)
        ja_nav = [n["label"] for n in nav_info(pg)]
        check("모바일 JA: 하단 탭 라벨(人気アプリ·ニッチ機会·トレンド·保存·レポート)", ja_nav == ["人気アプリ", "ニッチ機会", "トレンド", "保存", "レポート"], str(ja_nav))
        ja_ni = nav_info(pg)
        check("모바일 JA: 하단 탭 라벨 한 줄·겹침 없음", all(n["spanH"] <= 16 and n["spanW"] <= n["w"] + 0.5 for n in ja_ni), str([(n["label"], round(n["w"], 1), round(n["spanW"], 1), n["spanH"]) for n in ja_ni]))
        pg.click("#bottomNav .nav-item[data-view=popular]"); pg.wait_for_timeout(350)
        ja_chips = chip_labels(pg)
        check("모바일 JA: 인기앱 퀵 칩 번역", ja_chips == ["総合おすすめ", "評価が高い順", "レビュー多い順", "ダウンロード多い順"], str(ja_chips))
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(350)
        ja_gchips = chip_labels(pg)
        check("모바일 JA: 틈새기회 퀵 칩 번역", ja_gchips == ["総合おすすめ", "不満多い順", "機能・UX 不満", "ダウンロード多い順"], str(ja_gchips))
        check("모바일 JA: 틈새기회 제목·부제 번역", pg.locator(".gap-head .view-title").inner_text().strip() == "ニッチ機会" and f"{N_GAP}" in pg.locator(".gap-head .view-sub").inner_text(), pg.locator(".gap-head .view-sub").inner_text())
        pg.click("#langSwitch button[data-lang=ko]"); pg.wait_for_timeout(300)
        ctx.close()

        # ================= DESKTOP 1440×1000 =================
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True, locale="ko-KR", device_scale_factor=1)
        pg = ctx.new_page()
        pg.on("console", lambda m: console_errors.append(f"desktop console:{m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: console_errors.append(f"desktop pageerror:{e}"))
        pg.goto(base, wait_until="networkidle")
        pg.wait_for_selector("#appList .app-row")
        pg.wait_for_timeout(400)
        d_ni = nav_info(pg)
        check("데스크톱: 좌측 레일 5개 탭 순서(인기앱·틈새기회·트렌드·저장·리포트)", [n["label"] for n in d_ni] == ["인기앱", "틈새기회", "트렌드", "저장", "리포트"], str([n["label"] for n in d_ni]))
        rail = pg.locator("#bottomNav").bounding_box()
        check("데스크톱: 좌측 세로 레일", rail is not None and abs(rail["x"]) < 2 and rail["height"] > 700, str(rail))
        check("데스크톱: 첫 화면 = 인기앱 탭", pg.locator("#bottomNav .nav-item.active").get_attribute("data-view") == "popular" and card_ids(pg) == exp_bench_rank)
        check("데스크톱: 2열 그리드", pg.evaluate("getComputedStyle(document.querySelector('#appList')).gridTemplateColumns.split(' ').length") == 2)
        shot(pg, "v4-desktop-popular.png")
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(450)
        check("데스크톱: 틈새기회 탭 = 73개·종합 추천순", "#/gap" in pg.url and card_ids(pg) == exp_gap_rank and pg.locator(".gap-head .view-title").inner_text().strip() == "틈새기회", pg.url)
        shot(pg, "v4-desktop-gap.png")
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(300)
        pg.click("#sheetRoot .pick[data-group=genre][data-value=finance]"); pg.wait_for_timeout(180)
        pg.click("#sheetRoot .pick[data-group=genre][data-value=productivity]"); pg.wait_for_timeout(180)
        pg.click("#sheetRoot .pick[data-group=score][data-value='32to36']"); pg.wait_for_timeout(220)
        check(f"데스크톱: 틈새기회 다중 필터(카테고리 2개 + 평점 3.2–3.6) → {len(exp_gap_geo)}개", set(card_ids(pg)) == {a['id'] for a in exp_gap_geo} and len(card_ids(pg)) == len(exp_gap_geo), f"n={len(card_ids(pg))} exp={len(exp_gap_geo)}")
        pg.click("#sheetRoot .sheet-head .icon-btn"); pg.wait_for_timeout(200)
        pg.goto(base + "#/app/" + detail_id, wait_until="networkidle"); pg.wait_for_selector(".hist-row .cnt"); pg.wait_for_timeout(400)
        d_cnts = single_line(pg, ".hist-row .cnt")
        check("데스크톱: 평점 분포 숫자 한 줄", all(c["rects"] == 1 and c["sw"] <= c["cw"] + 1 for c in d_cnts))
        ctx.close()
        browser.close()

    # ---------- 캐시 버전 확인 (로컬 파일) ----------
    html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    check("index.html: v4 캐시버스터 쿼리(20261229v4)", html.count("?v=20261229v4") == 3, str(re.findall(r"\?v=[0-9a-z]+", html)))
    hdr = open(os.path.join(ROOT, "_headers"), encoding="utf-8").read()
    check("_headers: /assets/*·/data/*·/ 모두 max-age=0, must-revalidate", hdr.count("max-age=0, must-revalidate") >= 4 and "max-age=300" not in hdr and "max-age=14400" not in hdr, hdr.replace("\n", " | ")[:200])
    check("index.html: 첫 화면 브랜드 버튼이 인기앱으로 연결", 'data-action="go" data-view="popular"' in html)
    check("콘솔·페이지 에러 0", len(console_errors) == 0, "; ".join(console_errors[:5]))

    passed = sum(1 for r in results if r["ok"])
    out = {"base": base, "passed": passed, "total": len(results), "results": results, "console_errors": console_errors}
    name = "verify-v4-report-live.json" if args.base else "verify-v4-report-local.json"
    with open(os.path.join(args.shots, name), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print(f"\n{passed}/{len(results)} PASS · console_errors={len(console_errors)}")
    return 0 if passed == len(results) and not console_errors else 1


if __name__ == "__main__":
    sys.exit(main())
