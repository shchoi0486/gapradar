#!/usr/bin/env python3
"""AppRadar 데이터 번들 빌더.
입력: work/app-gap-research/ 의 실측 수집 파일(selected_apps, raw_reviews, raw_reviews_high, raw_suggest*, opportunities_top5)
출력: work/gapradar/data/{apps.json, meta.json, reviews/<appId>.json}
사용: python3 build_data.py [--research DIR] [--out DIR]
"""
import argparse, json, os, sys, re, math
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gap_analysis as ga  # noqa

KST = timezone(timedelta(hours=9))

TOP5_LOCAL = {
    "com.malangstudio.alarmmon": {
        "theme": {"ko": "광고 0 미션 알람 (한국)", "en": "Zero-ad mission alarm (KR)", "ja": "広告ゼロのミッション目覚まし（韓国）"},
        "pos": {
            "ko": "알람 설정에도, 알람 끌 때에도 광고 0. 미션 알람 3종(수학·기억·흔들기)＋1탭 종료, 계정·구독 없이 평생 1회 결제 ₩3,900. 설정 화면에 광고가 뜨지 않고 오프라인으로 동작.",
            "en": "Zero ads when setting or dismissing an alarm. Three mission alarms (math, memory, shake) + 1-tap dismiss, no account, no subscription — one-time ₩3,900. No ad on the setup screen, works offline.",
            "ja": "アラーム設定時も停止時も広告ゼロ。ミッション解除3種（計算・記憶・シェイク）＋1タップ停止、アカウント・サブスクなしの買い切り₩3,900。設定画面に広告を出さずオフライン動作。"}},
    "net.relaxio.relaxio": {
        "theme": {"ko": "광고·구독 없는 오프라인 수면 사운드 (글로벌)", "en": "Offline sleep sounds, no ads or subscription", "ja": "広告もサブスクもないオフライン睡眠音（グローバル）"},
        "pos": {
            "ko": "광고 없음, 구독 없음, 오프라인 동작. 수면 사운드 믹싱(기차＋식당＋비)을 평생 1회 결제 $4.99로. 아이가 눌러도 결제창이 뜨지 않는 단순한 재생 화면.",
            "en": "No ads. No subscription. Works offline. Sound mixing (train + diner + rain) with a one-time $4.99. A simple player where a child's tap can never open a checkout.",
            "ja": "広告なし・サブスクなし・オフライン動作。睡眠音のミックス（電車＋食堂＋雨）を買い切り$4.99で。子どもが触っても課金画面が出ないシンプルな再生画面。"}},
    "com.naraorganics.nara": {
        "theme": {"ko": "구독 없는 가족 공유 육아 기록 (글로벌)", "en": "Subscription-free shared baby tracker", "ja": "サブスク不要の家族共有育児記録（グローバル）"},
        "pos": {
            "ko": "Android 네이티브·오프라인 우선·가족 2인 무료·Nara CSV 가져오기·평생 $14.99. 수유·수면·기저귀 1탭 기록, 언제든 CSV로 내보내기.",
            "en": "Android-native, offline-first, two family members free, Nara CSV import, lifetime $14.99. One-tap feeding/sleep/diaper logging and CSV export anytime.",
            "ja": "Androidネイティブ・オフライン優先・家族2人無料・NaraのCSV取り込み・買い切り$14.99。授乳・睡眠・おむつを1タップ記録、いつでもCSV書き出し。"}},
    "com.marchlab.haema": {
        "theme": {"ko": "백업·복원이 실제로 되는 일기·노트 (한국)", "en": "Diary & notes with backup that actually restores (KR)", "ja": "バックアップと復元が本当に効く日記・ノート（韓国）"},
        "pos": {
            "ko": "매일 자동백업＋복원 테스트＋PDF/마크다운 내보내기＋구독 없음(1회 결제 ₩4,900). 기기 변경·앱 삭제 후에도 원클릭 복원.",
            "en": "Daily auto-backup, restore tested, PDF/Markdown export, no subscription (one-time ₩4,900). One-click restore after a new phone or reinstall.",
            "ja": "毎日自動バックアップ＋復元テスト＋PDF/Markdown書き出し＋サブスクなし（買い切り₩4,900）。機種変更・再インストール後も1タップ復元。"}},
    "pdfscanner.scan.pdf.scanner.free": {
        "theme": {"ko": "구독 함정 없는 문서 스캐너 (글로벌+한국)", "en": "Document scanner without subscription traps", "ja": "サブスクの罠がない文書スキャナー（グローバル＋韓国）"},
        "pos": {
            "ko": "구독 없음, 워터마크 없음, 계정 없음, 오프라인. ML Kit 온디바이스 스캔·OCR 무료＋PDF 도구 1회 결제 ₩4,900. 무료체험 자동결제 없음.",
            "en": "No subscription. No watermark. No account. Offline. Free on-device scan & OCR via ML Kit, PDF tools with a one-time ₩4,900. No auto-renewing free trial.",
            "ja": "サブスクなし・透かしなし・アカウントなし・オフライン。ML Kitのオンデバイススキャン・OCRは無料、PDFツールは買い切り₩4,900。自動更新の無料体験なし。"}},
}

# OS·정책 한계 체크: appId → (level, note key)
FEAS: dict[str, tuple[str, str]] = {}
for _aid in ["com.malangstudio.alarmmon", "com.munice.miraclenight_android"]:
    FEAS[_aid] = ("yes", "alarm")
for _aid in ["net.relaxio.relaxio", "com.sleeptot"]:
    FEAS[_aid] = ("yes", "foreground_media")
for _aid in ["com.tianxingjian.screenshot", "com.softin.recgo", "com.screencastomatic.app", "kr.co.simplebestapp.screenrecord"]:
    FEAS[_aid] = ("caution", "screen_record")
for _aid in ["com.naraorganics.nara", "com.glow.android.baby"]:
    FEAS[_aid] = ("yes", "local_family_sync")
for _aid in ["com.marchlab.haema"]:
    FEAS[_aid] = ("yes", "backup_export")
for _aid in ["com.flexcil.flexcilnote", "com.nhn.android.navermemo", "com.gion.android.GnMemoG", "com.zoho.notebook", "com.goodnotes.android.app"]:
    FEAS[_aid] = ("caution" if _aid == "com.nhn.android.navermemo" else "yes", "note_export")
for _aid in ["jp.co.johospace.jorte", "com.nhn.android.calendar", "com.hellowo.day2life", "com.azeravn.bulletjournal"]:
    FEAS[_aid] = ("caution", "calendar_widget")
for _aid in ["pdfscanner.scan.pdf.scanner.free", "com.glority.everlens", "com.orcascan.bulkbarcodescanner"]:
    FEAS[_aid] = ("yes", "scanner_ondevice")
for _aid in ["com.nhn.android.moneybook"]:
    FEAS[_aid] = ("caution", "sms_finance")
for _aid in ["View.EsayPocketMoney.SangGeon", "view.pocketmoney.ljhee"]:
    FEAS[_aid] = ("yes", "local_finance")
for _aid in ["family.firfin.app", "money.fold.marble", "ru.zenmoney.androidsub", "com.Splitwise.SplitwiseMobile", "app.SubscriptionStopper", "com.receiptpalapp.android"]:
    FEAS[_aid] = ("caution", "finance_sync")
for _aid in ["at.nk.tools.iTranslate", "com.ticktalk.translatevoice", "com.flitto.app", "com.ilivedata.viitor", "com.immersivetranslate.transtify", "app.intent.android"]:
    FEAS[_aid] = ("caution", "translate_api")
for _aid in ["com.lastpass.lpandroid", "com.twofasapp.pass"]:
    FEAS[_aid] = ("caution", "security_trust")
for _aid in ["nextapp.fx", "com.mauriciotogneri.fileexplorer", "com.cbinnovations.androideraser"]:
    FEAS[_aid] = ("caution", "file_saf")
FEAS["com.synology.projectkailash"] = ("no", "nas_hw")
FEAS["com.doeatapp"] = ("no", "delivery_logistics")
FEAS["app.kids360.parent"] = ("no", "parental_trust")
for _aid in ["com.emeals", "com.mob.mobappprod", "com.littlelunchess.android", "de.feastr.plan"]:
    FEAS[_aid] = ("caution", "meal_content")
for _aid in ["com.zerofasting.zero", "com.dailyburn.fasting.tracker", "me.fastyle.health", "com.whisperarts.period.tracker"]:
    FEAS[_aid] = ("yes", "health_fasting")
FEAS["com.wsl.noom"] = ("caution", "health_coaching")
for _aid in ["com.montunosoftware.dosecast", "ch.innovation6.tom.android", "com.careaide"]:
    FEAS[_aid] = ("caution", "medical_reminder")
for _aid in ["com.dimowner.audiorecorder", "com.hiqrecorder.full", "com.hiqrecorder.fu"]:
    FEAS[_aid] = ("yes", "foreground_media")
FEAS["com.baxoliono.batterymanager"] = ("caution", "battery_system")
for _aid in ["com.jndapp.oneui.widgets.pack", "org.kustom.widget"]:
    FEAS[_aid] = ("caution", "widget_system")
FEAS["co.kr.intocns.app.intopet"] = ("caution", "pet_ai")
FEAS["kr.co.partzone"] = ("caution", "auto_booking")
for _aid in ["com.convertbee", "com.math.bmi.scientific.calculator.converter.android", "com.eokman.excr"]:
    FEAS[_aid] = ("yes", "unit_offline")
DEFAULT_FEAS = {"productivity": ("yes", "note_export"), "health": ("yes", "health_fasting"), "finance": ("yes", "local_finance"),
                "lifestyle": ("yes", "calendar_widget"), "family": ("yes", "local_family_sync"), "media": ("yes", "foreground_media"),
                "daily": ("caution", "meal_content"), "other": ("caution", "generic")}

# Google 자동완성 수요 신호 — 테마별 관련 검색어(원문 그대로)
THEME_QUERIES = {
    "alarm": ["광고 없는 알람", "알람 앱 추천", "알람 앱 광고", "alarm app without ads", "best alarm app reddit"],
    "sleep": ["화이트 노이즈 앱", "수면 사운드 앱", "white noise app no ads", "white noise app offline"],
    "baby": ["육아 기록 앱", "육아 일기 앱", "baby tracker app free", "baby tracker app no subscription"],
    "notes": ["일기 앱 백업", "일기 앱 추천", "diary app with backup", "journal app backup", "메모 앱", "할일 앱"],
    "scanner": ["pdf 스캔 앱", "문서 스캔 앱 추천", "pdf scanner app no subscription", "document scanner app reddit", "문서 스캔", "document scanner"],
    "finance": ["가계부 카드문자 자동", "가계부 앱 추천", "가계부 검색", "split expenses app free", "receipt scanner app free", "가계부 앱", "best budget app", "expense tracker", "mint alternative"],
    "subscription": ["구독", "subscription tracker", "subscription tracker app"],
    "translate": ["번역 앱"],
    "diet": ["식단 앱", "calorie counter app", "myfitnesspal alternative", "yazio alternative", "grocery list app"],
    "habit": ["할일 앱", "습관 앱", "habit tracker app"],
    "photo": ["사진 정리"],
}
APP_THEME = {
    "com.malangstudio.alarmmon": "alarm", "com.munice.miraclenight_android": "alarm",
    "net.relaxio.relaxio": "sleep", "com.sleeptot": "sleep",
    "com.naraorganics.nara": "baby", "com.glow.android.baby": "baby",
    "com.marchlab.haema": "notes", "com.flexcil.flexcilnote": "notes", "com.nhn.android.navermemo": "notes", "com.gion.android.GnMemoG": "notes",
    "com.zoho.notebook": "notes", "com.goodnotes.android.app": "notes", "jp.co.johospace.jorte": "notes", "com.hellowo.day2life": "notes",
    "com.azeravn.bulletjournal": "notes", "com.trello": "habit", "co.pixo.apps.focuskeeper": "habit", "com.ozeito.pomotimer": "habit",
    "pdfscanner.scan.pdf.scanner.free": "scanner", "com.glority.everlens": "scanner", "com.orcascan.bulkbarcodescanner": "scanner",
    "com.nhn.android.moneybook": "finance", "View.EsayPocketMoney.SangGeon": "finance", "view.pocketmoney.ljhee": "finance",
    "family.firfin.app": "finance", "money.fold.marble": "finance", "ru.zenmoney.androidsub": "finance", "com.Splitwise.SplitwiseMobile": "finance",
    "com.receiptpalapp.android": "finance", "com.eokman.excr": "finance", "app.SubscriptionStopper": "subscription",
    "at.nk.tools.iTranslate": "translate", "com.ticktalk.translatevoice": "translate", "com.flitto.app": "translate",
    "com.ilivedata.viitor": "translate", "com.immersivetranslate.transtify": "translate", "app.intent.android": "translate",
    "com.wsl.noom": "diet", "com.zerofasting.zero": "diet", "com.dailyburn.fasting.tracker": "diet", "me.fastyle.health": "diet",
    "com.emeals": "diet", "com.mob.mobappprod": "diet", "com.littlelunchess.android": "diet", "de.feastr.plan": "diet",
    "com.synology.projectkailash": "photo",
}


def load_json(base, name, default=None):
    p = os.path.join(base, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def build_suggest_map(research):
    """검색어 → 실제 Google 자동완성 결과 수집."""
    out = {}
    import glob
    for fn in sorted(os.path.basename(p) for p in glob.glob(os.path.join(research, "raw_suggest*.json"))):
        data = load_json(research, fn, [])
        for e in data:
            key = (e.get("q") or "").strip().lower()
            if not key:
                continue
            cur = out.setdefault(key, {"q": e.get("q"), "lang": e.get("lang"), "sug": []})
            for s in e.get("suggestions") or []:
                if s not in cur["sug"]:
                    cur["sug"].append(s)
    return out


def signals_for(app_id, locale, suggest_map):
    theme = APP_THEME.get(app_id)
    if not theme:
        # 제목 기반 추론
        return []
    sugs = []
    for q in THEME_QUERIES.get(theme, []):
        e = suggest_map.get(q.lower())
        if e:
            for s in e["sug"]:
                if s not in sugs:
                    sugs.append(s)
    # 관련성 높은 것 우선 (광고 없는/무료/no ads/no subscription/backup/추천/alternative)
    def score(s):
        ls = s.lower()
        sc = 0
        if any(k in ls for k in ["광고 없는", "없는", "무료", "no ads", "without ads", "no subscription", "without subscription", "no commercials", "backup", "offline", "free"]):
            sc += 3
        if any(k in ls for k in ["추천", "alternative", "대안", "best", "reddit"]):
            sc += 1
        if "아이폰" in s or "iphone" in ls:
            sc -= 1  # Android 리뷰 기준
        return (-sc, len(s))
    sugs.sort(key=score)
    return sugs[:7]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--research", default=os.path.join(HERE, "..", "..", "app-gap-research"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "data"))
    args = ap.parse_args(argv)
    research = os.path.abspath(args.research)
    outdir = os.path.abspath(args.out)
    os.makedirs(os.path.join(outdir, "reviews"), exist_ok=True)

    sel = load_json(research, "selected_apps.json")
    bench_seed = load_json(HERE, "seed_benchmark.json", []) or []
    BENCH_IDS = {e["appId"] for e in bench_seed}
    low = load_json(research, "raw_reviews.json", {})
    high = load_json(research, "raw_reviews_high.json", {})
    top5_path = os.path.join(research, "opportunities_top5.json")
    if not os.path.exists(top5_path):
        seed5 = os.path.join(HERE, "seed_top5.json")
        if os.path.exists(seed5):
            top5 = json.load(open(seed5, encoding="utf-8")).get("top5", [])
        else:
            top5 = []
    else:
        top5 = load_json(research, "opportunities_top5.json", {}).get("top5", [])
    suggest_map = build_suggest_map(research)

    if not sel:
        raise SystemExit("selected_apps.json 없음")

    top5_by_id = {e["appId"]: e for e in top5}
    apps_meta = []
    apps_an = []
    reviews_out = {}
    total_reviews = 0

    for a in sel:
        aid = a["appId"]
        rows = []
        seen_ids = set()
        for src_name, src in (("low", low.get(aid, [])), ("high", high.get(aid, []))):
            for r in src:
                rid = r.get("reviewId")
                if rid and rid in seen_ids:
                    continue
                if rid:
                    seen_ids.add(rid)
                rows.append({
                    "reviewId": rid, "score": int(r.get("score") or 0),
                    "content": (r.get("content") or "")[:1200],
                    "at": r.get("at"), "thumbsUpCount": r.get("thumbsUpCount") or 0,
                    "hasReply": bool(r.get("replyContent")), "appVersion": r.get("appVersion"),
                })
        rows.sort(key=lambda r: (r.get("at") or ""), reverse=True)

        an = ga.analyze_app(a, rows)
        gg = ga.genre_group(a.get("genre"))
        an_slim = {k: v for k, v in an.items() if k != "reviews_tagged"}
        # 상위 불만(제품/수익화)이 c_other 뿐이면 None 처리
        apps_an.append(an_slim)

        feas = FEAS.get(aid) or DEFAULT_FEAS.get(gg, DEFAULT_FEAS["other"])
        loc = (a.get("_locale") or ["ko"])[0]
        sigs = list(top5_by_id.get(aid, {}).get("demandSignals") or []) or signals_for(aid, loc, suggest_map)
        title_local = a.get("title")
        role = "benchmark" if aid in BENCH_IDS else "gap"
        ratings_n = a.get("ratings") or 0
        n_high = an["n4"] + an["n5"]
        # 4~5★ 강점 집중도: 앱의 대표 강점 태그(구체 태그 우선, 없으면 핵심 기능 강점)와 그 비중
        spec_pos = [(tg, cnt) for tg, cnt in an["highPosTags"] if tg != "c_feature_pos"]
        if spec_pos and n_high:
            strength_top, strength_top_cnt = spec_pos[0]
        else:
            strength_top, strength_top_cnt = an["topStrength"], round(an["topStrengthShare"] * n_high)
        strength_top_share = round((strength_top_cnt or 0) / n_high, 3) if n_high else 0.0
        meta = {
            "id": aid, "title": a.get("title"), "dev": a.get("developer"), "role": role,
            "locale": loc, "genre": a.get("genre") or "", "gg": gg,
            "score": a.get("score"), "ratings": ratings_n, "reviews_count": ratings_n,
            "reviewsText": a.get("reviews") or 0, "installs": a.get("minInstalls") or 0,
            "realInstalls": a.get("realInstalls"), "histogram": a.get("histogram") or [0, 0, 0, 0, 0],
            "lowShare": an["lowShare"], "fresh": an["fresh"],
            "price": a.get("price") or 0, "offersIAP": bool(a.get("offersIAP")), "containsAds": bool(a.get("containsAds")),
            "iap": a.get("inAppProductPrice"), "updated": a.get("lastUpdatedOn"), "released": a.get("released"),
            "url": a.get("url") or f"https://play.google.com/store/apps/details?id={aid}",
            "devSite": a.get("developerWebsite") or None,
            "nLow": an["nLow"], "n3": an["n3"], "n4": an["n4"], "n5": an["n5"], "nHigh": n_high,
            "strengthTop": strength_top, "strengthTopShare": strength_top_share,
            "strengthFocus": strength_top_share,
            "productShare": an["productShare"], "monoShare": an["monoShare"],
            "pureMonoShare": an["pureMonoShare"], "pureProdShare": an["pureProdShare"], "bothShare": an["bothShare"],
            "topProductPain": an["topProductPain"], "topProductShare": an["topProductShare"],
            "topMonoPain": an["topMonoPain"], "topMonoShare": an["topMonoShare"],
            "topAnyPain": an["topAnyPain"], "topAnyShare": an["topAnyShare"],
            "topStrength": an["topStrength"], "topStrengthShare": an["topStrengthShare"],
            "legacyScore": an["legacyScore"], "productScore": an["productScore"], "productScoreDensity": an["productScoreDensity"],
            "lowTags": an["lowAllTags"], "highPosTags": an["highPosTags"], "midNegTags": an["midNegTags"], "midPosTags": an["midPosTags"],
            "feas": {"level": feas[0], "key": feas[1]},
            "signals": sigs,
            "top5": (top5_by_id[aid]["rank"] if aid in top5_by_id else None),
        }
        if aid in TOP5_LOCAL:
            meta["pos"] = TOP5_LOCAL[aid]["pos"]
            meta["theme"] = TOP5_LOCAL[aid]["theme"]
        apps_meta.append(meta)

        # 리뷰 파일
        counts = Counter(r["score"] for r in rows)
        rev_rows = [[r["score"], r.get("at") or "", r.get("thumbsUpCount") or 0, " ".join(r.get("tags") or []),
                     r.get("content") or "", 1 if r.get("hasReply") else 0] for r in rows]
        reviews_out[aid] = {"appId": aid, "counts": {str(k): v for k, v in sorted(counts.items())}, "n": len(rows), "reviews": rev_rows}
        total_reviews += len(rows)

    # 역할 구분 & 점수
    gap_apps = [m for m in apps_meta if m.get("role") != "benchmark"]
    bench_apps = [m for m in apps_meta if m.get("role") == "benchmark"]
    for m in apps_meta:
        if m.get("role") == "benchmark" and (m.get("score") or 0) > 0 and (m.get("ratings") or 0) > 0 and (m.get("installs") or 0) > 0:
            # 따라할 인기앱 점수 = 평점 × log10(리뷰 수) × log10(설치 수) × 4~5★ 강점 집중도
            m["benchmarkScore"] = round(m["score"] * math.log10(m["ratings"]) * math.log10(m["installs"]) * max(0.01, m.get("strengthFocus") or 0), 3)
        else:
            m["benchmarkScore"] = 0

    # 틈새 기회 랭킹 (gap 앱끼리)
    by_legacy = sorted(gap_apps, key=lambda x: -(x["legacyScore"] or 0))
    for i, m in enumerate(by_legacy, 1):
        m["legacyRank"] = i
    by_prod = sorted(gap_apps, key=lambda x: -(x["productScore"] or 0))
    for i, m in enumerate(by_prod, 1):
        m["productRank"] = i
    by_prod_density = sorted(gap_apps, key=lambda x: -(x["productScoreDensity"] or 0))
    for i, m in enumerate(by_prod_density, 1):
        m["productDensityRank"] = i
    # 따라할 인기앱 랭킹 (benchmark 앱끼리)
    by_bench = sorted(bench_apps, key=lambda x: -(x["benchmarkScore"] or 0))
    for i, m in enumerate(by_bench, 1):
        m["benchmarkRank"] = i

    # 기본 통합 랭킹 = 역할별 1위를 100점으로 환산한 정규화 점수
    max_legacy = max([m.get("legacyScore") or 0 for m in gap_apps] + [1e-9])
    max_bench = max([m.get("benchmarkScore") or 0 for m in bench_apps] + [1e-9])
    for m in apps_meta:
        if m.get("role") == "benchmark":
            m["rankScore"] = round(100.0 * (m.get("benchmarkScore") or 0) / max_bench, 2)
        else:
            m["rankScore"] = round(100.0 * (m.get("legacyScore") or 0) / max_legacy, 2)
    for i, m in enumerate(sorted(apps_meta, key=lambda x: (-(x.get("rankScore") or 0), -(x.get("score") or 0))), 1):
        m["rank"] = i

    agg = ga.aggregate(apps_an, apps_meta)

    # 집계 재계산(한국어/영어 외 locale, top5)
    loc_counts = Counter(m["locale"] for m in apps_meta)
    gg_counts = Counter(m["gg"] for m in apps_meta)
    star_counts = Counter()
    for aid, ro in reviews_out.items():
        for k, v in ro["counts"].items():
            star_counts[k] += v

    generated = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    meta = {
        "generatedAt": generated,
        "generatedDay": datetime.now(KST).strftime("%Y-%m-%d"),
        "totals": {
            "apps": len(apps_meta), "gapApps": len(gap_apps), "benchmarkApps": len(bench_apps),
            "reviews": total_reviews, "ratingsTotal": sum(m.get("ratings") or 0 for m in apps_meta),
            "low": sum(1 for _ in []) or sum(v["nLow"] for v in apps_an),
            "mid": sum(v["n3"] for v in apps_an),
            "high": sum(v["n4"] + v["n5"] for v in apps_an),
            "s1": star_counts.get("1", 0), "s2": star_counts.get("2", 0), "s3": star_counts.get("3", 0),
            "s4": star_counts.get("4", 0), "s5": star_counts.get("5", 0),
            "locales": dict(loc_counts), "genres": dict(gg_counts),
        },
        "funnel": {"keywords": 90, "uniqueAppsScanned": 1881, "detailsChecked": 212, "candidates": 123, "addressable": len(gap_apps), "benchmark": len(bench_apps),
                   "lowReviews": sum(v["nLow"] for v in apps_an), "highReviews": sum(v["n4"] + v["n5"] + v["n3"] for v in apps_an)},
        "method": "google-play-scraper 1.4.0 (search/app/reviews) + Google suggest. Gap apps: 1~2★ newest (1★100·2★50/app) + 3★60·4★50·5★60 most-relevant. Benchmark apps (4.2★+ · 1M+ installs): 5★100·4★100·3★60 most-relevant + 5★80·2★40·1★60 newest. Rate limit 1.0~1.5s + 429 exponential backoff. Tag classifier: ko/en keyword dictionary (multi-label), split into Monetization/Ops vs Product Core.",
        "rankRules": {"gap": "틈새 기회 랭킹 = log10(평점 수) × (1 − 평점/5) × 1~2★ 비중 × 최상위 불만 집중도 × (0.5 + 0.5 × 2026 리뷰 비중)", "benchmark": "따라할 인기앱 랭킹 = 평점 × log10(리뷰 수) × log10(설치 수) × 4~5★ 강점 집중도", "default": "기본 통합 랭킹 = 역할별 랭킹 점수를 각 1위=100점으로 환산해 섞은 순위"},
        "tags": [{"id": t[0], "family": t[1], "pol": t[2]} for t in ga.TAGS],
        "tagOrder": ga.TAG_ORDER,
        "aggregate": agg,
        "top5": [{"rank": e["rank"], "appId": e["appId"], "title": e["app"], **TOP5_LOCAL.get(e["appId"], {})} for e in top5],
        "sources": ["Google Play 공개 리뷰·앱 정보 (한국어·영어)", "Google 자동완성 (suggestqueries.google.com)"],
    }

    with open(os.path.join(outdir, "apps.json"), "w", encoding="utf-8") as f:
        json.dump(apps_meta, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    for aid, ro in reviews_out.items():
        with open(os.path.join(outdir, "reviews", aid + ".json"), "w", encoding="utf-8") as f:
            json.dump(ro, f, ensure_ascii=False, separators=(",", ":"))

    print("apps:", len(apps_meta), "reviews:", total_reviews, "low/mid/high:", meta["totals"]["low"], meta["totals"]["mid"], meta["totals"]["high"])
    print("stars:", {k: star_counts[k] for k in ("1", "2", "3", "4", "5")})
    print("out:", outdir)
    print("apps.json KB:", round(os.path.getsize(os.path.join(outdir, "apps.json")) / 1024, 1),
          "meta.json KB:", round(os.path.getsize(os.path.join(outdir, "meta.json")) / 1024, 1),
          "reviews total MB:", round(sum(os.path.getsize(os.path.join(outdir, "reviews", f)) for f in os.listdir(os.path.join(outdir, "reviews"))) / 1e6, 2))


if __name__ == "__main__":
    main()
