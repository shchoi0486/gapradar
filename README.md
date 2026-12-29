# AppRadar — Play 스토어 리뷰 틈새 레이더

Play 스토어 공개 리뷰(1~5점)를 **별점별로** 분석해 1인 개발자가 진입할 수 있는 틈새 앱 기회와, 경쟁 앱에서 **따라할 강점 · 3★가 말하는 장단점 · 1~2★ 개선 기회**를 한 화면에서 보여주는 실무형 웹 서비스입니다. 서버·DB·API 키 비용 0원(정적 사이트 + GitHub Actions 배치)으로 동작합니다.

- 라이브: https://appradar.seriescalc.com (Cloudflare Pages `gapradar` 프로젝트 → 커스텀 도메인 `appradar.seriescalc.com`)
- 저장소: https://github.com/shchoi0486/gapradar
- 브랜드명은 `assets/i18n.js` 상단의 `APPRADAR_CONFIG.APP_NAME` 한 곳에서 바꾸면 됩니다 (`index.html`의 `<span id="brandName">`은 JS가 덮어씀).
- UI: 화이트 & 블랙 모바일 웹앱(순백 `#FFFFFF` · 블랙 `#111111` · 포인트 코럴 `#FF4D4F` / 코발트 `#2563EB`) + 하단 고정 탭 5개(`인기앱` · `틈새기회` · `트렌드` · `저장` · `리포트`, 데스크톱에서는 좌측 세로 레일). 첫 화면(라우트 없음 · `#/` · `#/popular`)은 `인기앱` 탭입니다.

## 데이터 (2026-12-29 실측 · v2 랭킹 확장)

| 항목 | 값 |
|---|---|
| 전체 앱 | **130개** = 틈새 기회(gap) **73개** + 따라할 인기앱(benchmark) **57개** (한국어 73 · 영어 57) |
| 분석 리뷰 | **36,951건** — 1~2★ 11,603 · 3★ 5,576 · 4★ 7,411 · 5★ 12,361 |
| 틈새 기회 앱 | 1~2★ 30%+ · 평점 2.5~4.1 · 73개 (2026-12-25 수집, 1~2★ 6,908 + 3~5★ 8,618건) |
| 따라할 인기앱 | **평점 4.2★+ · 설치 1M+ · 리뷰 다수** 57개 — 4~5★ 강점 리뷰를 집중 수집(앱당 4~5★ 200+건) |
| 수집 방식 | `google-play-scraper 1.4.0` — gap: 1★100/2★50 최신 + 5★60/4★50/3★60 유용 · benchmark: 5★100·4★100·3★60 유용 + 5★80·2★40·1★60 최신 |
| 레이트리밋 | 요청 간 **1.0~1.5초 랜덤 간격**, HTTP 429 시 **8초×시도 횟수 지수 백오프**(최대 4회) — v2 수집 실측 429 0회 |
| 수요 신호 | Google 자동완성(`suggestqueries.google.com`, 50개 쿼리) 실측 결과 |
| 원본 수집·1차 리포트 | `work/app-gap-research/` (1,881개 앱 스캔 → 212 상세 → 123 후보 → 73 진입 가능) + `scripts/.cache` (v2 벤치마킹 수집 원본) |

`data/`에 정적으로 번들되어 있습니다.

- `data/apps.json` — 130개 앱 요약(역할 `role: gap|benchmark` · 평점 `score` · 평점(리뷰) 수 `ratings`/`reviews_count` · 설치 · 히스토그램 · 1~2★/3★/4~5★ 태그 집계 · `legacyScore`·`productScore`·`benchmarkScore`·`strengthTop`/`strengthTopShare` · `rankScore`/`rank`·`benchmarkRank`·`legacyRank`·포지셔닝 지표)
- `data/meta.json` — 전체 집계(태그별 별점 분포·카테고리 히트맵·언어권 비교·TOP 5·`totals.gapApps/benchmarkApps`·`rankRules`)
- `data/reviews/<appId>.json` — 앱별 리뷰 원문(별점·날짜·좋아요 수·태그·개발자 답변 여부)

### v2 랭킹 규칙

```
틈새 기회 랭킹(gap)      = log10(평점 수) × (1 − 평점/5) × 1~2★ 비중 × 최상위 불만 집중도 × (0.5 + 0.5 × 2026 리뷰 비중)
따라할 인기앱 랭킹(benchmark) = 평점 × log10(리뷰 수) × log10(설치 수) × 4~5★ 강점 집중도(대표 강점 태그 비중)
기본 통합 랭킹(default)  = 역할별 1위를 100점으로 환산한 정규화 점수를 합쳐 정렬
리뷰·다운 TOP            = log10(리뷰 수) × log10(설치 수)
```

- 카드에는 현재 정렬/모드 기준 **`#1`, `#2`, `#3` 순위 배지**가 붙고, 따라할 인기앱은 블루 `따라할 강점 TOP`, 틈새 기회는 코럴 `불만 TOP` 태그가 표시됩니다.
- 목록 위 규칙 한 줄(`#rankRule`)은 수식(`log10(...)`) 대신 현재 정렬을 쉬운 말로 설명합니다(예: `평점·리뷰·다운로드·칭찬 비중을 함께 본 추천순`, `광고·결제 불만 제외, 앱 기능·버그·사용성 불만 비중이 큰 순`).

## 핵심 기능

### 1. 인기앱 (Top Apps) — 첫 화면 · 따라할 인기앱 57개
- 하단 첫 탭 `인기앱`(기본 첫 화면, `#/popular`, EN `Top Apps`, JA `人気アプリ`)은 제목 아래 `평점·리뷰·다운로드가 높아 그대로 따라할 만한 앱 57개` 설명과 함께 따라할 인기앱 57개(`role: benchmark`)를 종합 추천(`benchmarkScore`) 순으로 보여줍니다.
- 상단 퀵 칩 4개: `종합 추천`(benchmarkScore) / `평점 높은순` / `리뷰 많은순` / `다운로드 많은순` + 검색·필터 바텀시트(다중 선택 그대로).
- **컴팩트 랭킹 카드**: 순위 배지(`#1`…) + 앱 아이콘 · 이름 · 짧은 메타(카테고리 · 설치수 · 리뷰수) · 우측 평점(4.2★+ 블루 / 3.6~4.2 블랙 / 3.6 미만 코럴) + 핵심 태그 1개(따라할 인기앱 블루 `따라할 강점 TOP`, 틈새 기회 코럴 `불만 TOP`) + 보조 지표(4~5★ 수집 리뷰 수 또는 1~2★ 비중)
- 960px 이상 데스크톱에서는 2열 그리드 + 좌측 세로 내비게이션 레일

### 1-B. 틈새기회 (Gap Picks) — 불만 쌓인 틈새 앱 73개 + 필터
- 두 번째 탭 `틈새기회`(`#/gap` 또는 `#/explore`, EN `Gap Picks`, JA `ニッチ機会`)은 제목 아래 `불만이 쌓여 더 잘 만들어 들어갈 만한 앱 73개` 설명과 함께 틈새 기회 73개(`role: gap`)를 종합 추천(기회 점수 `legacyScore`) 순으로 보여줍니다.
- 상단 퀵 칩 4개: `종합 추천`(기회 점수) / `불만 높은순`(1~2★ 비중 `lowShare`) / `기능·UX 불만`(제품 불만 비중 `topProductShare`, 광고·결제 제외) / `다운로드 많은순`(설치 수).
- 검색바 1줄 + 우측 `필터` 아이콘 버튼(바텀시트: **앱 유형** · **평점 구간** · **최소 리뷰 수** · **최소 설치** · **정렬** · 카테고리 · 언어 · 제품 불만 유형 · 수익화 불만 · 북마크만)
  - **다중 선택(Multi-select)**: 앱 유형 · 평점 구간 · 카테고리 · 언어 · 제품 불만 유형 · 수익화 불만은 칩을 여러 개 동시에 선택 가능(섹션 안 OR · 섹션 간 AND). `전체` 칩을 누르면 해당 섹션만 초기화되고, 필터 배지에는 선택한 항목 수가 반영됩니다.
  - 앱 유형: `전체` / `틈새 기회 (불만)` / `따라할 인기앱 (고평점)` (다중)
  - 평점 구간: `전체` / `4.5★+` / `4.2 – 4.5` / `3.6 – 4.2` / `3.2 – 3.6` / `2.5 – 3.2` (다중)
  - 최소 리뷰 수(단일): `전체` / `1만+` / `5만+` / `10만+` / `50만+` (Play 평점 수 `ratings`)
  - 최소 설치(단일): `전체` / `100K+` / `1M+` / `5M+` / `10M+` / `50M+`
  - 정렬(단일): `기본 랭킹순` / `따라할 인기앱순` / `기회 점수순` / `리뷰 많은순` / `설치 많은순` / `평점 높은순` / `평점 낮은순` / `4~5★ 강점순`
- 인기앱 탭과 필터 상태를 따로 기억합니다(틈새기회 기본 필터 = 틈새 기회 + 기회 점수순, 배지 0).

### 2. 별점별 벤치마킹 X-Ray (앱 상세 페이지 — 카드 탭 시 전체 화면 진입)
- **개요** — 평점 분포(Play 전체), 1~2★ 리뷰 성격 분리 바(제품 본질만/둘 다/수익화·운영만/분류 외), 제품·수익화 태그 분포, 벤치마킹 요약, **1인 개발 포지셔닝**, Google 자동완성 수요 신호, OS·정책 한계 체크
- **🌟 4~5★ 따라할 강점** — 4~5★ 리뷰에서 반복되는 칭찬 태그별 비중 + 실제 원문(별점·날짜·👍·개발자 답변) + 「따라할 점」 플레이북
- **⚖️ 3★ 현실 장단점** — 3★가 인정한 점 vs 아쉬워한 점, 대표 3★ 원문
- **⚠️ 1~2★ 개선 기회** — **제품 본질 결함**(기능·디자인·동선·안정성·백업·호환·정확도·권한)과 **수익화·운영 불만**(광고·구독·결제/환불/지원·계정)을 명확히 분리해 표시
- **전체 리뷰** — 별점 탭(All/5★/4★/3★/1~2★), 원문 검색, 태그 필터, 유용순/최신순/오래된순, 40건씩 더 보기

### 3. 트렌드 (하단 탭) — 카테고리×태그 히트맵 (130개 앱 · 36,951건 기준)
- 태그별 별점 분포 표(4~5★ / 3★ / 1~2★ · 앱 커버리지)
- 카테고리(7개 장르군) × 태그 히트맵 — **제품 결함 · 따라할 강점 · 3★ 아쉬움 · 수익화 불만** 모드 전환, 셀 클릭 시 해당 앱 목록으로 이동
- 한국어권 vs 영어권 불만 점유율 비교
- 「이 데이터에서 배울 점」 — 4~5★ 강점 TOP · 3★ 개선 TOP · 수익화 제외 제품 결함 TOP

### 4. 리포트 (하단 탭) — 주간 요약 & 내보내기
- 현재 틈새기회 필터 결과를 **CSV(UTF-8 BOM) / JSON / Markdown 주간 리포트**로 내보내기 + 북마크 JSON (CSV에 앱유형·인기앱점수 컬럼 포함)
- 제품 기준 기회 Top 5 · **따라할 인기앱 Top 5** · 이번 주 따라할 강점 · 3★ 개선 포인트 · 수익화·운영 주의 앱 · PackLoop 연동 카드 · Pro 미리보기
- 상세 페이지의 `앱 리포트` 버튼으로 해당 앱만의 Markdown 리포트도 내보내기

### 5. 저장 (하단 탭) — 북마크 & 비교함
- `localStorage`(`appradar.bookmarks.v1`, 기존 `gapradar.*` 값 자동 이관)에 관심 앱 저장 + 앱별 메모, JSON 내보내기
- 비교함(`appradar.compare.v1`) 최대 4개 나란히 비교(평점·제품 기회 점수·제품 불만·수익화 불만·강점·3★·포지셔닝·Play 링크)

### 6. PWA · 브랜딩
- `manifest.webmanifest`(AppRadar · standalone) + 아이콘(`icon-192/512`, maskable, apple-touch) + `assets/og-image.png` OG 이미지
- 앱별 상세 URL 해시 라우팅: `/#/app/<appId>` (뒤로가기·딥링크 지원)

### 7. 한·영·일 3개국어
모든 UI·태그 라벨·플레이북·OS 한계 체크·내보내기 헤더가 `ko` / `en` / `ja`로 완전 번역. 리뷰 원문은 수집 당시 언어 그대로 표시합니다. 선택 언어는 `localStorage`에 기억됩니다.

## 분류 체계 (멀티라벨 · 25태그)

- **[수익화·운영]** `m_ads` 광고 과다·강제 시청 · `m_paywall` 구독·유료화 강제 · `m_billing` 결제·환불·지원 무응답 · `m_account` 로그인·계정 · `m_ads_pos` 광고 적음 · `m_price_pos` 가격·가성비 만족
- **[제품 본질 — 강점]** `c_feature_pos` 핵심 기능 · `c_design_pos` UI·디자인 · `c_ux_pos` 사용성·동선 · `c_speed_pos` 속도·안정성 · `c_data_pos` 백업·연동 · `c_support_pos` 개발자 소통 · `c_custom_pos` 커스터마이징 · `c_offline_pos` 오프라인·계정 없음
- **[제품 본질 — 결함]** `c_missing` 기능 제거·부재 · `c_bug` 버그·튕김·느려짐 · `c_design` UI·가독성 · `c_ux` 사용성·동선 · `c_data` 데이터 손실·동기화 · `c_notif` 알림·위젯 · `c_update` 업데이트 후 퇴보 · `c_compat` 호환·기기·OS · `c_accuracy` 정확도 · `c_privacy` 권한·개인정보 · `c_other` 기타

분류기는 `scripts/gap_analysis.py`의 한국어·영어 키워드 사전(멀티라벨)이며, 4~5★에서는 부정 표현이 명시적인 경우에만 불만 태그를 붙여 오탐을 줄였습니다. 키워드 기반의 한계는 있으므로 원문 태그 탭으로 직접 검증할 수 있습니다.

## 기회 점수

```
전체 기회 점수   = log10(평점 수) × (1 − 평점/5) × 1~2★ 비중 × 최상위 불만 집중도(분류 외 제외) × (0.5 + 0.5 × 2026 리뷰 비중)
제품 기회 점수   = log10(평점 수) × (1 − 평점/5) × 1~2★ 비중 × 최상위 '제품 본질' 불만 집중도 × (0.5 + 0.5 × 2026 리뷰 비중)
제품 불만 밀도   = log10(평점 수) × (1 − 평점/5) × 제품 불만 리뷰 비중 × (0.5 + 0.5 × 2026 리뷰 비중)
```

## 주간 자동 수집 파이프라인 (0원)

- `scripts/weekly-update.py` — 틈새 기회 73개 + 따라할 인기앱 57개(`seed_benchmark.json`)의 상세 정보 + 별점별 리뷰(벤치마킹 앱은 4~5★ 강점 리뷰를 200건+ 추가 수집) + Google 자동완성을 1.0~1.5초 간격·429 지수 백오프로 다시 수집하고 `data/`를 재빌드합니다.
- `scripts/collect_benchmark.py` — 따라할 인기앱 57개(평점 4.2★+ · 설치 1M+ · 리뷰 다수)를 `seed_benchmark.json` 기준으로 최초 수집(앱당 앱 상세 1회 + 리뷰 7회, 앱 단위 체크포인트). `--slice 0:15`처럼 나눠 실행할 수 있습니다.
- `.github/workflows/weekly-collect.yml` — **매주 월요일 09:00 KST**(`cron: "0 0 * * 1"`) 자동 실행 + `workflow_dispatch` 수동 실행. `data/` 변경분을 커밋·푸시하면 Cloudflare Pages가 자동 재배포합니다.
- 시드 파일: `scripts/seed_apps.json`(틈새 기회 73개) · `scripts/seed_benchmark.json`(따라할 인기앱 57개) · `scripts/seed_suggest.json`(50개 쿼리) · `scripts/seed_top5.json`

로컬 실행:

```bash
pip install -r scripts/requirements.txt
python3 scripts/build_data.py --research ../app-gap-research --out data   # 기존 수집본으로 데이터만 재빌드
python3 scripts/weekly-update.py --skip-collect --out data             # 수집 없이 재빌드
python3 scripts/weekly-update.py --collect-limit 2 --out /tmp/test --no-suggest  # 연결 테스트
python3 scripts/weekly-update.py --commit                              # 전체 재수집 + 커밋
```

> GitHub Actions는 `shchoi0486` 계정의 청구 잠금이 해제된 뒤 스케줄이 실행됩니다. 잠금 중에는 로컬에서 `weekly-update.py --commit`을 돌리면 같은 결과가 됩니다.

## 로컬 미리보기

```bash
python3 -m http.server 8765 --directory .
# http://localhost:8765/
```

빌드 도구·프레임워크·런타임 의존성이 없습니다(순수 HTML/CSS/JS + JSON).

## 구조

```
index.html · manifest.webmanifest
assets/app.css · app.js · i18n.js · favicon.svg · icon-*.png · og-image.png
data/apps.json · meta.json · reviews/<appId>.json
scripts/gap_analysis.py     # 태그 사전 + 분류 + 앱별/전체 집계
scripts/build_data.py       # 데이터 번들 빌더(+ 벤치마킹 점수·랭킹)
scripts/collect_benchmark.py # 따라할 인기앱 최초 수집기
scripts/weekly-update.py    # 주간 수집 파이프라인(gap + benchmark)
scripts/verify.py           # Playwright 모바일(390×844)·데스크톱(1440×1000) v4 검증(93개 체크, 탭 순서·첫 화면·칩·설명·다중 선택·라우트)
scripts/verify_v2.py        # v2 시점 검증 스크립트(보존용)
scripts/seed_*.json
.github/workflows/weekly-collect.yml
_headers · robots.txt · sitemap.xml
```

## 수익화 / PackLoop 연동

- 상단 `PackLoop ↗` 링크(`https://packloop.seriescalc.com`)와 위클리 리포트의 PackLoop 카드 — 기회를 찾은 뒤 14일 테스트·런칭까지 이어지는 경로.
- 위클리 리포트 `Pro` 안내(이메일/웹훅 주간 발송 + 북마크 앱 별점 변화 알림) — 현재는 무료 미리보기.

## 푸터 / 개인정보

푸터에는 **SeriesSnap · seriessnap.co@gmail.com**만 표기합니다. 실명·주소·전화번호는 넣지 않았습니다.

## 한계와 주의

- 리뷰 표본은 앱당 최대 1★100 + 2★50 + 5★60 + 4★50 + 3★60건의 최신/유용 리뷰이며 Play 전체 리뷰가 아닙니다. 비중(%)은 표본 기준입니다.
- 별점·리뷰 수·히스토그램은 Play 공개 표시값입니다.
- OS·정책 한계 체크와 1인 개발 포지셔닝은 수집 데이터를 바탕으로 자동 생성한 제안이며, 출시 전 Play 정책 원문 확인이 필요합니다.
- Google Play 공개 페이지 수집은 비공식 스크래퍼를 사용하므로 요청 빈도를 낮게(≤1 req/s) 유지해야 합니다.
