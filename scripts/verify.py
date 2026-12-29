#!/usr/bin/env python3
"""AppRadar v3 Playwright 검증 — 모바일(390×844) · 데스크톱(1440×1000).

v3 검증 항목
- 하단 탭 5개(탐색 · 인기앱 · 트렌드 · 저장 · 리포트) + 390px에서 라벨 한 줄·겹침 없음
- 인기앱 탭: 따라할 인기앱 57개(benchmarkScore 순) · 퀵 정렬 5개(종합 추천순/평점 높은순/리뷰 많은순/설치 많은순/4~5★ 강점순)
- 필터 바텀시트 다중 선택: 카테고리 2개 + 평점 구간 2개(4.5★+ / 4.2–4.5) 동시 선택 OR 조합 필터, '전체' 초기화, 배지 개수
- 평점 구간 4.5★+ / 4.2–4.5 / 3.6–4.2 / 3.2–3.6 / 2.5–3.2
- 상세 페이지 '평점 분포 (Play 전체)' 우측 숫자 한 줄(줄바꿈 없음)
- KO/EN/JA 전환, 콘솔·페이지 에러 0, 대표 스크린샷(v3-benchmark-tab / v3-multi-filter / v3-detail-fixed)

실행: python3 scripts/verify_v3.py [--base URL] [--shots DIR]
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
    bench = [a for a in apps if a.get("role") == "benchmark"]
    gap = [a for a in apps if a.get("role") != "benchmark"]
    N_BENCH, N_GAP = len(bench), len(gap)
    exp_bench_rank = sorted(bench, key=lambda a: -(a.get("benchmarkScore") or 0))
    top_bench = exp_bench_rank[0]
    exp_45 = [a for a in apps if (a.get("score") or 0) >= 4.5]
    exp_42_45 = [a for a in apps if 4.2 <= (a.get("score") or 0) < 4.5]
    exp_high_two = [a for a in apps if (a.get("score") or 0) >= 4.2]

    def in_genres(a, gs): return a.get("gg") in gs

    exp_geo2 = [a for a in apps if in_genres(a, {"finance", "productivity"})]
    exp_geo2_score2 = [a for a in exp_geo2 if (a.get("score") or 0) >= 4.2]
    exp_geo2_bench = [a for a in exp_geo2 if a.get("role") == "benchmark"]
    exp_prod2 = [a for a in apps if any(t[0] in ("c_data", "c_bug") for t in (a.get("lowTags") or []))]
    exp_mono2 = [a for a in apps if any(t[0] in ("m_ads", "m_paywall") for t in (a.get("lowTags") or []))]
    exp_all_roles = TOTAL

    # 상세: 평점 분포 우측 숫자가 긴 앱 (215,931 · 92.4%)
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
            return {label: sp ? sp.textContent.trim() : e.innerText.trim(), w: r.width, h: r.height,
                    spanW: sr ? sr.width : 0, spanH: sr ? sr.height : 0, fs: cs ? parseFloat(cs.fontSize) : 0,
                    scrollW: sp ? sp.scrollWidth : 0, clientW: sp ? sp.clientWidth : 0};
        })""")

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
        check(f"모바일: 탐색 탭 전체 랭킹 {TOTAL}개 로딩", pg.locator("#appList .app-row").count() == TOTAL, str(pg.locator("#appList .app-row").count()))
        check("모바일: 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"),
              pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        ni = nav_info(pg)
        labels = [n["label"] for n in ni]
        check("모바일: 하단 탭 5개(탐색·인기앱·트렌드·저장·리포트)", len(ni) == 5 and labels == ["탐색", "인기앱", "트렌드", "저장", "리포트"], str(labels))
        check("모바일: 하단 탭 라벨 한 줄·겹침 없음(5개 균등)",
              all(n["spanH"] <= 16 and n["spanW"] <= n["w"] + 0.5 and n["spanW"] <= 70 for n in ni) and all(abs(n["w"] - 78) < 2 for n in ni),
              str([(n["label"], round(n["w"], 1), round(n["spanW"], 1), n["spanH"]) for n in ni]))
        check("모바일: 하단 탭 라벨에 '잘만든앱' 표현 없음", "잘만든앱" not in pg.locator("#bottomNav").inner_text(), pg.locator("#bottomNav").inner_text().replace("\n", " "))
        nav_box = pg.locator("#bottomNav").bounding_box()
        check("모바일: 하단 탭이 뷰포트 하단에 고정", nav_box is not None and abs((nav_box["y"] + nav_box["height"]) - 844) < 2, str(nav_box))
        chips = [pg.locator("#quickChips .qchip").nth(i).inner_text().replace("\n", " ").strip() for i in range(pg.locator("#quickChips .qchip").count())]
        check("모바일: 탐색 퀵 칩 5개 유지", len(chips) == 5 and "전체 랭킹" in chips[0], str(chips))

        # ---------- 인기앱 탭 ----------
        pg.click("#bottomNav .nav-item[data-view=popular]")
        pg.wait_for_timeout(450)
        check("모바일: 인기앱 탭 해시 #/popular", "#/popular" in pg.url, pg.url)
        check("모바일: 인기앱 탭 타이틀 표시", pg.locator(".popular-head .view-title").inner_text().strip() == "인기앱", pg.locator(".popular-head .view-title").inner_text())
        ids_pop = card_ids(pg)
        check(f"모바일: 인기앱 탭 기본 목록 = 따라할 인기앱 {N_BENCH}개", len(ids_pop) == N_BENCH and all(by_id[i]["role"] == "benchmark" for i in ids_pop), f"n={len(ids_pop)}")
        check("모바일: 인기앱 기본 정렬 = benchmarkScore순", ids_pop == [a["id"] for a in exp_bench_rank], f"{ids_pop[:3]} vs {[a['id'] for a in exp_bench_rank[:3]]}")
        check("모바일: 인기앱 #1 = 간편가계부·#1 배지", pg.locator("#appList .app-row").first.locator(".rank-b").inner_text().strip() == "#1" and top_bench["title"].split(" ")[0] in pg.locator("#appList .app-row").first.inner_text(), pg.locator("#appList .app-row").first.inner_text().replace("\n", " ")[:80])
        pchips = [pg.locator("#quickChips .qchip").nth(i).inner_text().strip() for i in range(pg.locator("#quickChips .qchip").count())]
        check("모바일: 인기앱 퀵 정렬 5개(종합 추천순·평점 높은순·리뷰 많은순·설치 많은순·4~5★ 강점순)",
              pchips == ["종합 추천순", "평점 높은순", "리뷰 많은순", "설치 많은순", "4~5★ 강점순"], str(pchips))
        check("모바일: 인기앱 기본 필터 배지 0", pg.locator("#fbCount").is_hidden(), pg.locator("#fbCount").inner_text() if not pg.locator("#fbCount").is_hidden() else "hidden")
        check("모바일: 인기앱 랭킹 규칙 문구", "따라할 인기앱 랭킹" in pg.locator("#rankRule").inner_text(), pg.locator("#rankRule").inner_text()[:60])
        check("모바일: 인기앱 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
        shot(pg, "v3-benchmark-tab.png")

        # 퀵 정렬 동작
        exp_score = sorted(bench, key=lambda a: (-(a.get("score") or 0), a.get("rank") or 999))
        pg.click("#quickChips .qchip[data-q=scoreDesc]")
        pg.wait_for_timeout(300)
        ids_sc = card_ids(pg)
        check("모바일: 인기앱 '평점 높은순' 정렬", ids_sc[0] == exp_score[0]["id"] and all((by_id[ids_sc[i]].get("score") or 0) >= (by_id[ids_sc[i + 1]].get("score") or 0) - 1e-9 for i in range(len(ids_sc) - 1)), f"{ids_sc[:3]} top={exp_score[0]['title']}")
        exp_rev = sorted(bench, key=lambda a: -(a.get("ratings") or 0))
        pg.click("#quickChips .qchip[data-q=reviews]")
        pg.wait_for_timeout(300)
        ids_rv = card_ids(pg)
        check("모바일: 인기앱 '리뷰 많은순' 정렬", ids_rv[0] == exp_rev[0]["id"] and all((by_id[ids_rv[i]].get("ratings") or 0) >= (by_id[ids_rv[i + 1]].get("ratings") or 0) for i in range(len(ids_rv) - 1)), f"{ids_rv[:3]}")
        exp_inst = sorted(bench, key=lambda a: (-(a.get("installs") or 0), -(a.get("ratings") or 0)))
        pg.click("#quickChips .qchip[data-q=installs]")
        pg.wait_for_timeout(300)
        ids_in = card_ids(pg)
        check("모바일: 인기앱 '설치 많은순' 정렬", ids_in[0] == exp_inst[0]["id"] and all((by_id[ids_in[i]].get("installs") or 0) >= (by_id[ids_in[i + 1]].get("installs") or 0) for i in range(len(ids_in) - 1)), f"{ids_in[:3]}")
        exp_str = sorted(bench, key=lambda a: -(a.get("strengthTopShare") or 0))
        pg.click("#quickChips .qchip[data-q=strength]")
        pg.wait_for_timeout(300)
        ids_st = card_ids(pg)
        check("모바일: 인기앱 '4~5★ 강점순' 정렬", ids_st[0] == exp_str[0]["id"] and all((by_id[ids_st[i]].get("strengthTopShare") or 0) >= (by_id[ids_st[i + 1]].get("strengthTopShare") or 0) for i in range(len(ids_st) - 1)), f"{ids_st[:3]}")
        pg.click("#quickChips .qchip[data-q=recommend]")
        pg.wait_for_timeout(300)
        check("모바일: '종합 추천순' 복귀", card_ids(pg) == [a["id"] for a in exp_bench_rank])

        # ---------- 인기앱 필터: 4.5★+ / 4.2–4.5 다중 선택 ----------
        pg.click("#btnFilter")
        pg.wait_for_selector("#sheetRoot .sheet")
        pg.wait_for_timeout(300)
        sheet_txt = pg.locator("#sheetRoot .sheet-body").inner_text()
        check("모바일: 시트 섹션 10개 유지", pg.locator("#sheetRoot .fgroup").count() == 10, str(pg.locator("#sheetRoot .fgroup").count()))
        check("모바일: 평점 구간 세분화 라벨(4.5★+ / 4.2 – 4.5 / 3.6 – 4.2 / 3.2 – 3.6 / 2.5 – 3.2)",
              all(k in sheet_txt for k in ["4.5★+", "4.2 – 4.5", "3.6 – 4.2", "3.2 – 3.6", "2.5 – 3.2"]), sheet_txt[:100].replace("\n", " "))
        check("모바일: 다중 선택 안내 문구 표시(인기앱 기본은 앱 유형 1개 선택)", sheet_txt.count("여러 개 선택 가능") == 5 and sheet_txt.count("1개 선택") == 1, f"multi={sheet_txt.count('여러 개 선택 가능')} sel1={sheet_txt.count('1개 선택')}")
        check("모바일: 제품 불만·수익화 불만도 칩(셀렉트 아님)",
              pg.locator("#sheetRoot select").count() == 0 and pg.locator("#sheetRoot .pick[data-group=productPain]").count() == 12 and pg.locator("#sheetRoot .pick[data-group=monoPain]").count() == 5,
              f"selects={pg.locator('#sheetRoot select').count()} prod={pg.locator('#sheetRoot .pick[data-group=productPain]').count()} mono={pg.locator('#sheetRoot .pick[data-group=monoPain]').count()}")
        # 평점 4.5★+ + 4.2–4.5 동시 선택 → 4.2★+ 전체(57)
        pg.click("#sheetRoot .pick[data-group=score][data-value='45plus']")
        pg.wait_for_timeout(200)
        ids_45 = card_ids(pg)
        check(f"모바일: '4.5★+' 필터 → {len(exp_45)}개", set(ids_45) == {a["id"] for a in exp_45} and len(ids_45) == len(exp_45), f"n={len(ids_45)} exp={len(exp_45)}")
        check("모바일: 4.5★+ 선택 시 배지 1", (not pg.locator("#fbCount").is_hidden()) and pg.locator("#fbCount").inner_text().strip() == "1",
              f"badge={pg.locator('#fbCount').inner_text() if not pg.locator('#fbCount').is_hidden() else 'hidden'} hint={pg.locator('#sheetRoot .fgroup[data-multi-group=score] .fgroup-hint').inner_text()}")
        pg.click("#sheetRoot .pick[data-group=score][data-value='42to45']")
        pg.wait_for_timeout(250)
        ids_both = card_ids(pg)
        check(f"모바일: '4.5★+' + '4.2–4.5' 동시 선택(OR) → {len(exp_high_two)}개", set(ids_both) == {a["id"] for a in exp_high_two} and len(ids_both) == len(exp_high_two), f"n={len(ids_both)} exp={len(exp_high_two)}")
        check("모바일: 활성 필터 배지 = 2", (not pg.locator("#fbCount").is_hidden()) and pg.locator("#fbCount").inner_text().strip() == "2", pg.locator("#fbCount").inner_text())
        check("모바일: 섹션 힌트 '2개 선택'", pg.locator("#sheetRoot .fgroup[data-multi-group=score] .fgroup-hint").inner_text().strip() == "2개 선택", pg.locator("#sheetRoot .fgroup[data-multi-group=score] .fgroup-hint").inner_text())
        shot(pg, "v3-multi-filter.png")
        # '전체' 칩 → 평점 다중 선택 초기화
        pg.click("#sheetRoot .pick[data-group=score][data-value='']")
        pg.wait_for_timeout(200)
        pg.click("#sheetRoot .pick[data-group=score][data-value='42to45']")
        pg.wait_for_timeout(200)
        ids_4245 = card_ids(pg)
        check(f"모바일: '전체' 후 '4.2 – 4.5'만 → {len(exp_42_45)}개", set(ids_4245) == {a["id"] for a in exp_42_45} and len(ids_4245) == len(exp_42_45), f"n={len(ids_4245)}")
        pg.click("#sheetRoot .pick[data-group=score][data-value='']")
        pg.wait_for_timeout(200)
        check("모바일: '전체' 칩 → 다중 선택 해제·힌트 복귀", pg.locator("#sheetRoot .fgroup[data-multi-group=score] .fgroup-hint").inner_text().strip() == "여러 개 선택 가능" and pg.locator("#sheetRoot .pick[data-group=score].on").count() == 1)
        pg.click("#sheetRoot .btn.primary")
        pg.wait_for_timeout(250)

        # ---------- 탐색 탭: 카테고리 2개 + 평점 2개 다중 선택 ----------
        pg.click("#bottomNav .nav-item[data-view=explore]")
        pg.wait_for_timeout(400)
        check("모바일: 탐색 탭 복귀 시 전체 랭킹 유지", pg.locator("#appList .app-row").count() == TOTAL, str(pg.locator("#appList .app-row").count()))
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(250)
        pg.click("#sheetRoot .pick[data-group=genre][data-value=finance]")
        pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=genre][data-value=productivity]")
        pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=score][data-value='45plus']")
        pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=score][data-value='42to45']")
        pg.wait_for_timeout(250)
        ids_multi = card_ids(pg)
        check(f"모바일: 카테고리 2개(금융·생산성) + 평점 2개(4.5★+·4.2–4.5) 다중 OR → {len(exp_geo2_score2)}개",
              set(ids_multi) == {a["id"] for a in exp_geo2_score2} and len(ids_multi) == len(exp_geo2_score2), f"n={len(ids_multi)} exp={len(exp_geo2_score2)}")
        check("모바일: 배지 개수 = 4(카테고리 2 + 평점 2)", pg.locator("#fbCount").inner_text().strip() == "4", pg.locator("#fbCount").inner_text())
        check("모바일: 카테고리 힌트 '2개 선택'", pg.locator("#sheetRoot .fgroup[data-multi-group=genre] .fgroup-hint").inner_text().strip() == "2개 선택", pg.locator("#sheetRoot .fgroup[data-multi-group=genre] .fgroup-hint").inner_text())
        apply_txt = pg.locator("#sheetApply").inner_text()
        check("모바일: 시트 적용 버튼 개수 일치", str(len(exp_geo2_score2)) in apply_txt, apply_txt)
        pg.click("#sheetApply"); pg.wait_for_timeout(300)
        ids_after = card_ids(pg)
        check("모바일: 시트 닫힘 후에도 다중 필터 유지", set(ids_after) == {a["id"] for a in exp_geo2_score2} and pg.locator("#sheetRoot .sheet").count() == 0)
        # 카테고리 칩 확인
        rev_ids = pg.evaluate("""() => Array.from(document.querySelectorAll('#appList .app-row')).map(e => e.dataset.id)""")
        check("모바일: 결과가 2개 카테고리·2개 평점 구간에만 속함", all(by_id[i]["gg"] in ("finance", "productivity") and (by_id[i]["score"] or 0) >= 4.2 for i in rev_ids))
        pg.click("#clearAll"); pg.wait_for_timeout(300)
        check(f"모바일: 전체 초기화 → {TOTAL}개", pg.locator("#appList .app-row").count() == TOTAL)

        # 제품 불만 / 수익화 불만 다중 선택
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(250)
        pg.click("#sheetRoot .pick[data-group=productPain][data-value=c_data]"); pg.wait_for_timeout(120)
        pg.click("#sheetRoot .pick[data-group=productPain][data-value=c_bug]"); pg.wait_for_timeout(200)
        check(f"모바일: 제품 불만 2개(데이터 손실 + 버그) OR → {len(exp_prod2)}개", set(card_ids(pg)) == {a["id"] for a in exp_prod2}, f"n={len(card_ids(pg))} exp={len(exp_prod2)}")
        pg.click("#sheetRoot .pick[data-group=productPain][data-value='']"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .pick[data-group=monoPain][data-value=m_ads]"); pg.wait_for_timeout(120)
        pg.click("#sheetRoot .pick[data-group=monoPain][data-value=m_paywall]"); pg.wait_for_timeout(200)
        check(f"모바일: 수익화 불만 2개(광고 + 구독) OR → {len(exp_mono2)}개", set(card_ids(pg)) == {a["id"] for a in exp_mono2}, f"n={len(card_ids(pg))} exp={len(exp_mono2)}")
        pg.click("#sheetRoot .pick[data-group=monoPain][data-value='']"); pg.wait_for_timeout(150)
        # 앱 유형 2개(틈새 + 인기) → 전체
        pg.click("#sheetRoot .pick[data-group=role][data-value=gap]"); pg.wait_for_timeout(120)
        pg.click("#sheetRoot .pick[data-group=role][data-value=benchmark]"); pg.wait_for_timeout(200)
        check(f"모바일: 앱 유형 2개(틈새 + 인기) → {exp_all_roles}개", pg.locator("#appList .app-row").count() == exp_all_roles, str(pg.locator("#appList .app-row").count()))
        pg.click("#sheetRoot .pick[data-group=role][data-value='']"); pg.wait_for_timeout(150)
        pg.click("#sheetRoot .btn.primary"); pg.wait_for_timeout(250)

        # ---------- 상세: 평점 분포 줄바꿈 ----------
        pg.goto(base + "#/app/" + detail_id, wait_until="networkidle")
        pg.wait_for_selector(".hist-row .cnt")
        pg.wait_for_timeout(400)
        cnts = single_line(pg, ".hist-row .cnt")
        check("모바일: 평점 분포 행 5개", len(cnts) == 5, str(len(cnts)))
        check("모바일: 상세 평점 분포 첫 행 숫자 포맷", cnts[0]["text"] == exp_cnt_5 if cnts else False, f"{cnts[0]['text'] if cnts else ''} vs {exp_cnt_5}")
        check("모바일: 평점 분포 우측 숫자 전부 한 줄(줄바꿈 없음)",
              all(c["rects"] == 1 and c["ws"] == "nowrap" and c["h"] <= 18 and c["sw"] <= c["cw"] + 1 for c in cnts), str([(c["text"], c["rects"], c["h"], c["sw"], c["cw"]) for c in cnts]))
        check("모바일: 상세 가로 오버플로 없음", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        shot(pg, "v3-detail-fixed.png")
        # 상세 탭·통계 바 한 줄 확인
        statv = single_line(pg, ".d-stat .v")
        check("모바일: 상세 통계 바 값 한 줄", all(s["rects"] == 1 and s["h"] <= 26 for s in statv), str([(s["text"], s["rects"], s["h"]) for s in statv]))
        statk = pg.eval_on_selector_all(".d-stat .k", "els => els.map(e => ({t:e.textContent.trim(), h:e.getBoundingClientRect().height, sw:e.scrollWidth, cw:e.clientWidth}))")
        check("모바일: 상세 통계 바 라벨 박스 넘침 없음", all(k["sw"] <= k["cw"] + 1 for k in statk), str(statk))
        # 다른 탭들
        for tab in ["strengths", "balanced", "pain", "reviews"]:
            pg.click(f".dtab[data-tab={tab}]")
            pg.wait_for_timeout(250)
        pg.click(".dtab[data-tab=overview]"); pg.wait_for_timeout(200)
        # 뒤로 → 탐색 복귀
        pg.click(".detail-topbar .icon-btn[data-action=closeDetail]")
        pg.wait_for_timeout(400)

        # ---------- 나머지 탭 가로 오버플로 ----------
        pg.goto(base, wait_until="networkidle"); pg.wait_for_selector("#appList .app-row"); pg.wait_for_timeout(300)
        for v in ["popular", "trends", "saved", "report"]:
            pg.click(f"#bottomNav .nav-item[data-view={v}]")
            pg.wait_for_timeout(400)
            ov = pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            check(f"모바일: {v} 탭 로딩·가로 오버플로 없음", ov and pg.locator("#main .view").count() == 1, pg.evaluate("document.documentElement.scrollWidth + '/' + window.innerWidth"))

        # ---------- EN / JA ----------
        pg.click("#bottomNav .nav-item[data-view=explore]"); pg.wait_for_timeout(300)
        pg.click("#langSwitch button[data-lang=en]"); pg.wait_for_timeout(400)
        en_nav = [n["label"] for n in nav_info(pg)]
        check("모바일 EN: 하단 탭 라벨(Explore·Top Apps·Trends·Saved·Report)", en_nav == ["Explore", "Top Apps", "Trends", "Saved", "Report"], str(en_nav))
        en_ni = nav_info(pg)
        check("모바일 EN: 하단 탭 라벨 한 줄·겹침 없음", all(n["spanH"] <= 16 and n["spanW"] <= n["w"] + 0.5 for n in en_ni), str([(n["label"], round(n["w"], 1), round(n["spanW"], 1), n["spanH"]) for n in en_ni]))
        pg.click("#bottomNav .nav-item[data-view=popular]"); pg.wait_for_timeout(350)
        en_chips = [pg.locator("#quickChips .qchip").nth(i).inner_text().strip() for i in range(pg.locator("#quickChips .qchip").count())]
        check("모바일 EN: 인기앱 퀵 정렬 번역", en_chips == ["Recommended", "Highest rating", "Most reviews", "Most installs", "4–5★ strength"], str(en_chips))
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(250)
        en_sheet = pg.locator("#sheetRoot .sheet-body").inner_text()
        check("모바일 EN: 시트 다중 선택 라벨(4.5★+·4.2 – 4.5·Multi-select)", all(k in en_sheet for k in ["4.5★+", "4.2 – 4.5", "Multi-select"]), en_sheet[:120].replace("\n", " "))
        check("모바일 EN: 번역 키 누락 없음", not re.search(r"\b(sheet|filters|sheet|popular|app)\.[a-zA-Z]+", en_sheet) and "multiHint" not in en_sheet)
        pg.click("#sheetRoot .sheet-head .icon-btn"); pg.wait_for_timeout(200)
        pg.goto(base + "#/app/" + detail_id, wait_until="networkidle"); pg.wait_for_selector(".hist-row .cnt"); pg.wait_for_timeout(400)
        en_cnts = single_line(pg, ".hist-row .cnt")
        check("모바일 EN: 평점 분포 숫자 한 줄", all(c["rects"] == 1 and c["h"] <= 18 and c["sw"] <= c["cw"] + 1 for c in en_cnts), str([(c["text"], c["rects"], c["h"]) for c in en_cnts]))
        en_title = pg.locator(".panel-h h3").first.inner_text()
        check("모바일 EN: 'Rating distribution' 라벨", "Rating distribution" in en_title, en_title)
        pg.click(".detail-topbar .icon-btn[data-action=closeDetail]"); pg.wait_for_timeout(400)
        # JA
        pg.click("#langSwitch button[data-lang=ja]"); pg.wait_for_timeout(400)
        ja_nav = [n["label"] for n in nav_info(pg)]
        check("모바일 JA: 하단 탭 라벨(探索·人気アプリ·トレンド·保存·レポート)", ja_nav == ["探索", "人気アプリ", "トレンド", "保存", "レポート"], str(ja_nav))
        ja_ni = nav_info(pg)
        check("모바일 JA: 하단 탭 라벨 한 줄·겹침 없음", all(n["spanH"] <= 16 and n["spanW"] <= n["w"] + 0.5 for n in ja_ni), str([(n["label"], round(n["w"], 1), round(n["spanW"], 1), n["spanH"]) for n in ja_ni]))
        pg.goto(base, wait_until="networkidle"); pg.wait_for_selector("#appList .app-row"); pg.wait_for_timeout(300)
        pg.click("#bottomNav .nav-item[data-view=popular]"); pg.wait_for_timeout(350)
        ja_chips = [pg.locator("#quickChips .qchip").nth(i).inner_text().strip() for i in range(pg.locator("#quickChips .qchip").count())]
        check("모바일 JA: 인기앱 퀵 정렬 번역", ja_chips == ["総合おすすめ順", "評価が高い順", "レビュー多い順", "インストール多い順", "4〜5★ 強み順"], str(ja_chips))
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(250)
        ja_sheet = pg.locator("#sheetRoot .sheet-body").inner_text()
        check("모바일 JA: 시트 다중 선택 라벨(4.5★+·4.2 – 4.5·複数選択可)", all(k in ja_sheet for k in ["4.5★+", "4.2 – 4.5", "複数選択可"]), ja_sheet[:120].replace("\n", " "))
        pg.click("#sheetRoot .sheet-head .icon-btn"); pg.wait_for_timeout(200)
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
        check("데스크톱: 좌측 레일 5개 탭", [n["label"] for n in d_ni] == ["탐색", "인기앱", "트렌드", "저장", "리포트"], str([n["label"] for n in d_ni]))
        rail = pg.locator("#bottomNav").bounding_box()
        check("데스크톱: 좌측 세로 레일", rail is not None and abs(rail["x"]) < 2 and rail["height"] > 700, str(rail))
        check("데스크톱: 2열 그리드", pg.evaluate("getComputedStyle(document.querySelector('#appList')).gridTemplateColumns.split(' ').length") == 2)
        pg.click("#bottomNav .nav-item[data-view=popular]"); pg.wait_for_timeout(450)
        check(f"데스크톱: 인기앱 탭 {N_BENCH}개·benchmarkScore순", card_ids(pg) == [a["id"] for a in exp_bench_rank])
        shot(pg, "v3-desktop-popular.png")
        pg.click("#btnFilter"); pg.wait_for_selector("#sheetRoot .sheet"); pg.wait_for_timeout(300)
        pg.click("#sheetRoot .pick[data-group=score][data-value='45plus']"); pg.wait_for_timeout(180)
        pg.click("#sheetRoot .pick[data-group=score][data-value='42to45']"); pg.wait_for_timeout(220)
        check(f"데스크톱: 다중 선택(평점 2구간) → {len(exp_high_two)}개", set(card_ids(pg)) == {a["id"] for a in exp_high_two})
        shot(pg, "v3-desktop-multi-filter.png")
        pg.click("#sheetRoot .sheet-head .icon-btn"); pg.wait_for_timeout(200)
        pg.goto(base + "#/app/" + detail_id, wait_until="networkidle"); pg.wait_for_selector(".hist-row .cnt"); pg.wait_for_timeout(400)
        d_cnts = single_line(pg, ".hist-row .cnt")
        check("데스크톱: 평점 분포 숫자 한 줄", all(c["rects"] == 1 and c["sw"] <= c["cw"] + 1 for c in d_cnts), str([(c["text"], c["rects"]) for c in d_cnts]))
        shot(pg, "v3-desktop-detail.png")
        ctx.close()
        browser.close()

    # ---------- 캐시 버전 확인 (로컬 파일) ----------
    html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    check("index.html: v3 캐시버스터 쿼리(20261229v3)", html.count("?v=20261229v3") == 3, str(re.findall(r"\?v=[0-9a-z]+", html)))
    hdr = open(os.path.join(ROOT, "_headers"), encoding="utf-8").read()
    check("_headers: /assets/*·/data/*·/ 모두 max-age=0, must-revalidate", hdr.count("max-age=0, must-revalidate") >= 4 and "max-age=300" not in hdr and "max-age=14400" not in hdr, hdr.replace("\n", " | ")[:200])
    check("콘솔·페이지 에러 0", len(console_errors) == 0, "; ".join(console_errors[:5]))

    passed = sum(1 for r in results if r["ok"])
    out = {"base": base, "passed": passed, "total": len(results), "results": results, "console_errors": console_errors}
    name = "verify-v3-report-live.json" if args.base else "verify-v3-report-local.json"
    with open(os.path.join(args.shots, name), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print(f"\n{passed}/{len(results)} PASS · console_errors={len(console_errors)}")
    return 0 if passed == len(results) and not console_errors else 1


if __name__ == "__main__":
    sys.exit(main())
