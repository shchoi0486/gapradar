#!/usr/bin/env python3
"""GapRadar 분석 코어 — 리뷰 태그 분류(수익화/운영 vs 제품 본질 · 긍정/부정)와 앱별 집계.
표준 라이브러리만 사용한다. build_data.py / weekly-update.py 가 import 한다.
"""
import re, math
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))

# id, family(m=수익화/운영, c=제품 본질), polarity(pos/neg), ko, en, ja
TAGS = [
    ("m_ads", "m", "neg", "광고 과다·강제 시청", "Excessive / forced ads", "広告が多すぎる・強制視聴"),
    ("m_paywall", "m", "neg", "구독·유료화 강제", "Forced subscription / paywall", "サブスク・課金の強制"),
    ("m_billing", "m", "neg", "결제·환불·지원 무응답", "Billing, refund & support", "課金・返金・サポート"),
    ("m_account", "m", "neg", "로그인·계정·기기변경", "Login & account", "ログイン・アカウント"),
    ("m_ads_pos", "m", "pos", "광고 적음·방해 없음", "Minimal / no ads", "広告が少ない"),
    ("m_price_pos", "m", "pos", "가격·가성비 만족", "Fair pricing", "価格に満足"),
    ("c_missing", "c", "neg", "기능 제거·부재", "Missing / removed features", "機能の削除・不足"),
    ("c_bug", "c", "neg", "버그·튕김·느려짐", "Bugs, crashes, lag", "バグ・クラッシュ・重い"),
    ("c_design", "c", "neg", "UI·디자인·가독성", "UI, design & readability", "UI・デザイン・読みやすさ"),
    ("c_ux", "c", "neg", "사용성·동선 불편", "Usability & flow", "使い勝手・導線"),
    ("c_data", "c", "neg", "데이터 손실·백업/동기화", "Data loss & sync", "データ消失・バックアップ"),
    ("c_notif", "c", "neg", "알림·위젯 오류", "Notifications & widgets", "通知・ウィジェット不具合"),
    ("c_update", "c", "neg", "업데이트 후 퇴보", "Regression after update", "アップデートで改悪"),
    ("c_compat", "c", "neg", "호환·기기·OS 제약", "Device / OS limits", "端末・OS互換の制約"),
    ("c_accuracy", "c", "neg", "정확도·인식 오류", "Accuracy & recognition", "精度・認識ミス"),
    ("c_privacy", "c", "neg", "권한·개인정보", "Permissions & privacy", "権限・プライバシー"),
    ("c_other", "c", "neg", "기타 불만", "Other complaints", "その他の不満"),
    ("c_feature_pos", "c", "pos", "핵심 기능 강점", "Core feature strength", "核機能の強み"),
    ("c_design_pos", "c", "pos", "UI·디자인·가독성", "Clean UI & design", "UI・デザインの良さ"),
    ("c_ux_pos", "c", "pos", "사용성·편의·동선", "Ease of use", "使いやすさ・導線"),
    ("c_speed_pos", "c", "pos", "속도·안정성", "Speed & stability", "速度・安定性"),
    ("c_data_pos", "c", "pos", "백업·연동·동기화", "Backup & integration", "バックアップ・連携"),
    ("c_support_pos", "c", "pos", "개발자 소통·업데이트", "Developer responsiveness", "開発者の対応・更新"),
    ("c_custom_pos", "c", "pos", "커스터마이징·옵션", "Customization", "カスタマイズ"),
    ("c_offline_pos", "c", "pos", "오프라인·계정 없음", "Offline & no account", "オフライン・登録不要"),
]
TAG_INFO = {t[0]: {"id": t[0], "family": t[1], "pol": t[2], "ko": t[3], "en": t[4], "ja": t[5]} for t in TAGS}
TAG_ORDER = [t[0] for t in TAGS]
PRODUCT_NEG = [t[0] for t in TAGS if t[1] == "c" and t[2] == "neg" and t[0] != "c_other"]
MONO_NEG = [t[0] for t in TAGS if t[1] == "m" and t[2] == "neg"]
PRODUCT_POS = [t[0] for t in TAGS if t[1] == "c" and t[2] == "pos"]
MONO_POS = [t[0] for t in TAGS if t[1] == "m" and t[2] == "pos"]


def _c(pat):
    return re.compile(pat, re.I)


def _any(pats, text):
    return any(p.search(text) for p in pats)


# ---- 부정(불만) 패턴 ----
ADS_POS = _c(r"광고가?\s*(?:전혀|아예|별로)?\s*없이\s*(?:쓸|사용|이용|즐|편|볼|할|화)|광고가?\s*(?:전혀|아예)?\s*없(?:어서|는\s*게|는\s*점|음|네요|고\s*좋|어서\s*좋)|광고\s*없이\s*(?:쓸|사용|이용|즐|편|볼|할)|광고\s*없는\s*(?:게|점|버전이?\s*좋|앱이?\s*좋|무료가?\s*좋|무료\s*앱이?\s*좋)|광고가?\s*(?:거의\s*)?(?:별로\s*)?적(?:어서|은\s*편|게\s*좋|네요|어요)|광고\s*제거[가-힣]*\s*(?:좋|최고|감사|행복|만족)|no\s+ads|ad[-\s]?free|without\s+ads|no\s+commercials|minimal\s+ads|very\s+few\s+ads|no\s+pop[-\s]?ups?|not\s+many\s+ads|few\s+ads")
ADS_NEG = _c(r"광고\s*(?:가|를|도|는|에)?\s*(?:너무|많|과|심|계속|자주|강제|때문|뜨|나오|보여|시청|클릭|폭|창|팝업|로\s*인한|좀|가\s*많|를\s*봐|해)|광고\s*(?:제거|없애|빼)|강제\s*광고|영상\s*광고|광고창|전면\s*광고|배너\s*광고|광고가\s*너무|광고\s*때문|\bads?\b.{0,25}(?:too|many|lot|every|constantly|nonstop|pop|annoy|intrusive|force|watch|while|before|after|interrupt|block|ruin|terrible|massive|excessive)|\b(?:too|so|many|lot of|full of|constant|nonstop|forced|excessive|annoying|intrusive|pop-?up)\s+ads?\b|advert(?:isement)?s?.{0,20}(?:too many|annoy|every|intrusive|pop)|commercials?|paywall.{0,10}ads|ads?.{0,15}(?:gate|walled|blocked)")
PAYWALL_NEG = _c(r"구독\s*(?:강제|때문|으로\s*바뀌|전환|유도|해야|을\s*해야|료가?\s*비싸|취소|함정|사기|압박|요구|떠|팝업|을\s*끊|을\s*해지|결제|만\s*하면|모델|방식|가\s*비싸|가격)|유료(?:화|로\s*바뀌|로\s*전환|만|라서|버전만|결제|가\s*비싸|강제|를\s*강요)|프리미엄(?:으로|만|결제|유료|가\s*비싸|을\s*사|으로\s*바뀌|기능)|무료\s*(?:체험|기간|버전)?\s*(?:가|는)?\s*(?:끝|제한|않|줄|빼|사라)|체험\s*(?:후|이|만료|끝)|일부러\s*(?:유료|구독)|돈을?\s*(?:내|받)고도|구독료|월\s*결제|연\s*결제|인앱\s*결제|paywall|subscription\s*(?:fee|trap|only|required|walled|model|based|to\s+use|for|is\s+too|price|cancel)|requires?\s+(?:a\s+)?subscription|behind\s+(?:a\s+)?paywall|premium\s+only|premium\s+(?:version|feature|subscription|plan|price)|free\s+trial|trial\s+(?:ends|expired|ran)|now\s+(?:wants?|requires?|charges?|costs?)|used\s+to\s+be\s+free|went\s+(?:to\s+)?subscription|switch(?:ed)?\s+to\s+(?:a\s+)?subscription|subscri(?:ption|be|bing)\s+(?:and|to|for|price|cost|fee|is|was|now)|force(?:d|s)?\s+(?:to\s+)?(?:pay|subscribe|upgrade|premium)|paid\s+(?:for|version|app|premium)|in-?app\s+purchase|upgrade\s+to\s+(?:premium|pro|plus)|charge[sd]?\s+me|rip[-\s]?off|money\s+grab|greedy|cash\s+grab|became\s+(?:a\s+)?subscription|now\s+costs?|cost\s+money\s+now")
BILLING_NEG = _c(r"환불|고객센터|고객\s*지원|문의\s*(?:를|했|해|에|도|가|답)|답변\s*(?:이|을|도|없|안|이\s*없|달)|답장|응답\s*(?:이|을|도|없|안)|상담|메일\s*(?:을|도|에)?\s*(?:보냈|했|안)|환불\s*(?:요청|해|안|불가|거부|되지)|결제\s*(?:취소|오류|가\s*안|해지|됐|가\s*되었|가\s*됨)|구독\s*취소|취소\s*(?:가|를)?\s*(?:안\s*되|되지|불가|어렵|힘들)|support\b|refund|no\s+response|never\s+(?:replied|responded|answered)|customer\s+(?:service|support|care)|cancel(?:led|ing)?\s+(?:my\s+)?(?:subscription|account|plan)|can'?t\s+cancel|cannot\s+cancel|unsubscrib|charged\s+(?:me|my|for)|wrong(?:ly)?\s+charged|overcharg|billing\s+(?:issue|error|problem)|double\s+charg")
ACCOUNT_NEG = _c(r"로그인|계정\s*(?:이|을|도|이\s*없|연동|삭제|잠금|복구|을\s*만들|가\s*안|이\s*안|을\s*찾|분실)|본인\s*인증|비밀번호\s*(?:를|가|를?\s*잊|가\s*안|오류|찾)|기기\s*변경|휴대폰\s*변경|폰\s*바꿨|폰\s*을\s*바꾸|\baccount\b|log\s*in|sign\s*in|sign[-\s]?up|verify|verification|password|reset\s+my|locked\s+out|can'?t\s+(?:log|sign)\s*in|device\s+change|new\s+phone|lost\s+my\s+(?:account|password)")
_MISSING = _c(r"기능이?\s*(?:없|빠|사라|줄|부족|아쉽)|기능\s*(?:제거|삭제|빠졌|사라|부재|을\s*뺀|을\s*없)|지원\s*(?:을\s*)?안|지원하지|없어졌|없어짐|사라졌|사라짐|빠졌|빼버렸|빼앗|할\s*수\s*없|할수없|못\s*(?:쓴|씀|쓰|하|찾|끄|지|보)|불가능|불가\s*함|안\s*되는\s*기능|안됨|안\s*돼요|안되요|작동\s*안|동작\s*안|없는\s*게|없는게|없어서|없으면|있었으면|있으면\s*좋|추가해\s*(?:주|줬)|넣어\s*(?:주|줬)|개선\s*해\s*(?:주|줬)|아쉬워요|아쉽습니다|아쉽네요|no\s+longer|removed|missing|used\s+to\s+(?:be|have|work|let|allow)|can'?t\s+(?:find|use|get|see|access|turn|cancel|export|import|sync|backup|restore|edit|delete|share)|cannot\s+(?:find|use|get|see|access|turn)|not\s+available|there\s+(?:is|are)\s+no|no\s+option|wish\s+(?:it|there|you|i)|would\s+be\s+(?:great|nice|better)|please\s+(?:add|fix|make|allow|bring)|add\s+(?:a|an|the)\s+\w+|bring\s+back|lacks?\s+(?:a|an|the)?|lacking|too\s+limited|limited\s+options?|doesn'?t\s+(?:have|allow|let|support|show)|don'?t\s+(?:have|allow|let|support)|lack\s+of|only\s+allows?")
_BUG = _c(r"튕|버그|오류|멈춤|멈춰|멈추|느려|느림|렉\b|강제\s*종료|강종|오작동|에러|무한\s*로딩|계속\s*꺼|꺼져요|꺼집니다|닫혀요|닫힘|로딩\s*(?:만|이\s*계속|화면)|검은\s*화면|먹통|멈춰버|안\s*열려요|안열|열리지\s*않|crash|bugs?|glitch|freeze|frozen|lag|slow|not\s+working|doesn'?t\s+work|does\s+not\s+work|broken|error|stuck|infinite\s+loading|keeps? crashing|keeps? closing|force\s*clos|restart\s+(?:itself|over|randomly)|won'?t\s+(?:open|load|start|work)|fails?\s+to\s+(?:load|open|save)|unresponsive")
_DATA = _c(r"동기화\s*(?:가|를)?\s*(?:안|이\s*안|오류|실패|가\s*안)|백업\s*(?:이|을|가)?\s*(?:안|이\s*안|안됨|실패|없|오류|사라)|복구\s*(?:가|를)?\s*(?:안|불가|실패|못)|날아갔|날아감|날라갔|사라졌어요|사라짐|유실|데이터\s*(?:가|를|가\s*다|가\s*삭제|초기화|손실)|기록이\s*(?:다\s*)?(?:사라|날아|없어)|내용이\s*다\s*사라|모두\s*사라|전부\s*사라|다\s*지워|지워졌|지워짐|초기화\s*(?:됐|되었|됨)|lost\s+(?:all|my|everything)|disappear|wiped|data\s*(?:loss|lost|gone)|lost\s+data|all\s+my\s+(?:notes|data|pictures|photos|records|history)|didn'?t\s+save|not\s+saved|lost\s+(?:notes|data|photos|records|everything)|deleted\s+my|sync(?:ing)?\s+(?:issue|problem|fail|not|doesn'?t)|(?:doesn'?t|not|failed\s+to)\s+(?:sync|backup|restore|save)|backup\s+(?:doesn'?t|not|failed|missing)|restore\s+(?:doesn'?t|not|failed)", )
_UPDATE = _c(r"업데이트\s*(?:후|이후|하고|한\s*뒤|때문|로\s*인해|하면서|에서|이후로|된\s*후|하니|하고\s*나서|를\s*하고|가\s*되고)|업데이트.{0,15}(?:퇴보|망|별로|이상|느려|안\s*되|사라|바뀌|없어|버그|구려|나빠|최악)|(?:최근|이번|새|최신)\s*(?:업데이트|버전|패치)|패치\s*(?:후|하고)|이전\s*버전|예전(?:에는|보다|처럼|에\s*비|보다\s*더)|바뀌었|바뀌어버|바뀌었어요|바뀜|since\s+(?:the\s+)?(?:update|last)|after\s+(?:the\s+)?update|updated?\s+(?:and|to|now|version)|new\s+(?:update|version)\s+(?:is|made|ruined|broke|has|changed|removed)|ruined|got\s+worse|worse\s+(?:than|after|since|now)|downhill|used\s+to\s+be\s+(?:better|great|good|free|easy)|isn'?t\s+the\s+same|was\s+better\s+before|latest\s+version", )
_NOTIF = _c(r"알림\s*(?:이|을|도|이\s*안|이\s*안\s*와|이\s*안\s*오|이\s*안\s*웃|오류|이\s*안\s*움|이\s*안\s*옴|이\s*안\s*뜨|이\s*안\s*되|이\s*안\s*빔|을\s*못|이\s*없|이\s*소리|이\s*울리지|이\s*늘|이\s*제대로|이\s*먹통|이\s*꺼)|위젯\s*(?:이|을|이\s*안|이\s*안\s*보|오류|이\s*깨|이\s*사라|이\s*없|이\s*안\s*뜨|이\s*안\s*오|이\s*먹통|이\s*제대로|이\s*반영|이\s*하얀|이\s*까맣|이\s*빈)|notification\s*(?:s)?\s*(?:not|don'?t|doesn'?t|never|issue|problem|fail|missing|won'?t|stopped|late|delay|broken)|widget\s*(?:s)?\s*(?:not|don'?t|doesn'?t|never|issue|problem|fail|missing|won'?t|stopped|broken|blank|black|white)|no\s+notifications?|alarm\s+(?:didn'?t|doesn'?t|not|never)\s*(?:go\s*off|ring|sound|wake)", )
_COMPAT = _c(r"호환\s*(?:이|을|안|성|불가)|아이폰\s*(?:에서는|에서|으로|용|의)|아이패드|태블릿\s*(?:에서|에는|용|에선|의)|웨어\s*OS|wear\s*os|스마트워치|가로\s*모드|landscape|desktop|pc\s*(?:버전|에서|용|없|는\s*없)|windows\s*(?:버전|용|에서)|mac\s*(?:버전|용|에서)|tablet|ipad|iphone\s+(?:version|app)|cross[-\s]?platform|watch\s*(?:app|version)|android\s+(?:tv|auto)|tv\s*version|web\s*version", )
_ACCURACY = _c(r"부정확|정확하지\s*않|정확도|정확성|(?:틀려|틀림|틀리|잘못\s*(?:인식|번역|계산|읽|표시)|오\s*인식|오인식|인식\s*(?:이|률|도)?\s*(?:안|잘\s*못|틀|오|엉망|엉)|번역이\s*(?:이상|엉망|틀|안|이상하게)|오역|발음\s*(?:을|이)?\s*잘\s*못)|inaccurate|incorrect|wrong\s+(?:answer|translation|number|amount|result|info)|misrecogn|mistranslat|mis-?translat|doesn'?t\s+recognize|does\s+not\s+recognize|poor\s+(?:accuracy|recognition|translation)|recognition\s+(?:is|doesn'?t|fails?|poor|bad)|translation\s+(?:is\s+)?(?:wrong|bad|off|offensive|inaccurate)|miscalculat|off\s+by", )
_PRIVACY = _c(r"권한\s*(?:이|을|이\s*너무|때문|요구|과다|없이)|개인정보|정보\s*수집|추적\s*(?:한다|함|을|이)|privacy|permission|tracking\s*(?:data|me|my)|data\s*collection|invasive", )
_DESIGN_NEG = _c(r"디자인\s*(?:이|을|은|도)?\s*(?:별로|구리|못생|촌스|예전|옛날|안\s*이쁘|안\s*예쁘|마음에\s*안|나쁘|최악|형편|별로)|가독성|글씨가\s*(?:너무\s*)?(?:작|크|깨|안\s*보|흐리)|글자가\s*(?:작|깨|안\s*보)|글자\s*(?:가\s*)?(?:깨|작아|너무)|폰트가\s*(?:작|안\s*보|가독)|화면이\s*(?:복잡|산만|답답)|복잡하고\s*(?:산만|어렵)|산만하|촌스럽|못생겼|구리다|구림|옛날\s*(?:디자인|느낌|UI)|ui\s*(?:가|도|가\s*)?(?:별로|구리|최악|옛날|안\s*이쁘|불편)|ux\s*(?:가|도)?\s*(?:별로|구리|최악)|ugly|outdated\s*(?:ui|design|look)|cluttered|hard\s+to\s+read|small\s+text|tiny\s+font|bad\s+(?:ui|design|layout)|(?:ui|design|layout)\s+(?:is\s+|looks?\s+)?(?:bad|terrible|awful|poor|outdated|clunky|confusing|crowded|cheap)|confusing\s+(?:interface|ui|layout)|poor\s+design|looks?\s+dated|not\s+pretty|eyesore", )
_UX_NEG = _c(r"불편\s*(?:해|하|함|한|합니다|했|해요|하다)|불편을|불편이|복잡\s*(?:해|하|함|합니다|하다|해서|해요|하고)|복잡하고|복잡한|어렵\s*(?:다|게|습니다|네요|고|어서|다가)|헷갈\s*(?:려|립|리|린|린다)|직관적이지|번거|귀찮|한참\s*걸|오래\s*걸|여러\s*번|여러\s*단계|단계가\s*많|찾기\s*(?:가\s*)?(?:어렵|힘들)|어디에\s*있는지\s*모르|동선이|사용성이\s*(?:불편|별로|안\s*좋|떨어|나쁘)|사용하기\s*(?:불편|어렵|힘들)|쓰기\s*(?:불편|어렵|힘들)|too\s+complicated|clunky|complicated|hard\s+to\s+(?:use|find|navigate)|unintuitive|inconvenient|tedious|too\s+many\s+(?:steps|clicks|taps)|awkward|cumbersome|pain\s+to\s+use|difficult\s+to\s+(?:use|find|navigate)|not\s+user[-\s]?friendly|takes\s+(?:too\s+long|forever)\s+to\s+\w+|buried\s+in\s+menus|difficult\s+to\s+find", )

# ---- 긍정(강점) 패턴 ----
FEATURE_POS = _c(r"유용|정확\s*(?:해|하|도|성)|정확하게\s*(?:인식|번역|기록|계산|읽)|잘\s*(?:작동|인식|번역|기록|동작|동기화|되고|나와|가져)|도움이\s*(?:많이|된|됨|돼|많)|도움을\s*(?:많이|받|주)|핵심\s*기능|기능이\s*(?:좋|많|유용|훌륭|훌륭해|알차|뛰어|강력|다\s*좋)|알차|굿|꿀앱|최고(?:의|로|였|예요|입니다|다)|최애|만족\s*(?:해|합니|스럽|도|할|해요)|훌륭|굉장|대박|완벽|혁신|helpful|useful|accurate|works?\s+(?:great|well|perfectly|flawlessly)|exactly\s+what\s+i\s+need|essential|lifesaver|game\s+changer|love\s+(?:this|the)\s+(?:app|feature|widget)|best\s+(?:app|feature|tool|widget|tracker)|brilliant|amazing|excellent|fantastic|awesome|perfect|solid\s+app|great\s+(?:app|feature|tool|idea)|really\s+helps|very\s+helpful|highly\s+recommend|reliable|spot\s+on", )
DESIGN_POS = _c(r"디자인\s*(?:이|도|이\s*너무|이\s*정말|이\s*진짜)?\s*(?:예쁘|이쁘|깔끔|귀엽|아름|심플|멋|세련|고급)|예쁘|이쁘|귀엽|깔끔\s*(?:하|해|한|해서|하고|히|한\s*UI|한\s*디자인|이|합니다|해요|했)|가독성\s*(?:이|이\s*좋|좋)|보기\s*(?:편하|좋|편|쉬)|눈이\s*(?:편|아프지)|폰트\s*(?:가|도)?\s*(?:예쁘|좋|마음에|깔끔|보기\s*편)|테마\s*(?:가|도)?\s*(?:예쁘|좋|많|다양)|인터페이스가\s*(?:예쁘|깔끔|직관|편|좋)|레이아웃\s*(?:이|도)?\s*(?:깔끔|좋|예쁘|편)|심플\s*(?:하|한|해서|하고|한\s*UI|한\s*디자인|함|해요|합니다|한\s*게\s*좋)|beautiful|clean\s*(?:ui|design|interface|look|layout)?|cute\s*(?:design|ui|app|interface)?|nice\s+(?:design|ui|layout|interface|look)|great\s+(?:design|ui|layout|interface)|love\s+the\s+(?:design|ui|layout|interface|look)|aesthetic|pretty\s+(?:design|ui|interface|app)|looks?\s+(?:great|good|nice|amazing|beautiful|clean|modern)|modern\s+(?:ui|design|interface)|intuitive\s+(?:ui|design|interface|layout)|well[-\s]?designed|gorgeous", )
UX_POS = _c(r"편하\s*(?:다|게|고|해|해요|합니다|네요|단|함)|편리\s*(?:하|해|함|하고|합니다)|편하게\s*쓸|쉽\s*(?:다|게|고|게\s*쓸|게\s*사|게\s*찾|게\s*입력|습니다|네요|게\s*사용|게\s*관리|게\s*쓴)|간단\s*(?:하|해|한|하게|히|합니다|하고|해요)|간편\s*(?:하|해|한|하게|합니다|해요)|직관적\s*(?:이|으로|인|이고)|손이?\s*(?:덜|적게)\s*(?:가|들)|빠르게\s*(?:입력|기록)|한\s*손|접근성\s*(?:이|도)?\s*좋|user[-\s]?friendly|easy\s+to\s+(?:use|navigate|find|record|track)|intuitive(?!\s*(?:ui|design|interface|layout))|convenient|straightforward|no\s+hassle|a\s+breeze|effortless|simple\s+(?:to\s+use|and\s+clean|ui|interface|app)|very\s+easy|super\s+easy|quick\s+and\s+easy", )
SPEED_POS = _c(r"빠르\s*(?:다|게|고|네요|고\s*좋|고\s*편|게\s*작동|게\s*열|게\s*반응|고\s*안정)|빠른\s*(?:속도|반응|로딩|실행|동작)|끊김\s*없|렉\s*없|튕기지\s*않|튕김\s*없|안정적\s*(?:이|으로|인|이고)|안정\s*(?:적|됨|돼|하게\s*작동)|가볍\s*(?:고|게|다|습니다|네요)|부드럽\s*(?:럽|게|워|운)|쾌적|fast\s+(?:and|&|application|app|search|loading)|smooth(?:ly)?|no\s+lag|lag[-\s]?free|stable|reliable\s+app|responsive|snappy|lightweight|doesn'?t\s+lag|never\s+crash", )
DATA_POS = _c(r"동기화\s*(?:가|도)?\s*(?:잘|훌륭|좋|완벽|문제\s*없|잘\s*됨)|잘\s*동기화|백업\s*(?:이|을|도|가)?\s*(?:잘|쉽게|간편|완벽|문제\s*없|지원|있어|되|해|해요|합니다|기능)|복원\s*(?:도|이|을)?\s*(?:잘|쉽게|완벽|잘\s*됨|되)|연동\s*(?:이|도)?\s*(?:잘|쉽게|훌륭|좋|완벽|편리)|내보내\s*(?:기|기)?\s*(?:가|도)?\s*(?:쉽|좋|되|가능|편리|있어)|가져오기\s*(?:가|도)?\s*(?:쉽|좋|되|가능|편리|있어)|위젯\s*(?:이|도|가)?\s*(?:잘|좋|예쁘|편리|유용|훌륭|너무\s*좋)|sync(?:s|ing)?\s+(?:well|great|perfectly|flawless|nice|seamlessly|works)|backup\s+(?:works|is|feature|option|easy|great|nice|well)|works\s+(?:across|with)\s+(?:my|all|devices|pc|phone)|export(?:s|ing)?\s+(?:works|is|easy|great|nice|to)|import\s+(?:from|works)|integration\s+(?:works|is)|widget\s+(?:works|is|looks)\s*(?:great|well|perfect|nice|beautiful|amazing)?|cloud\s+sync|syncs?\s+across", )
SUPPORT_POS = _c(r"개발자\s*(?:가|님|의|분|께서)?\s*(?:친절|빠르|답변|소통|응답|정말|열심|좋|훌륭|업데이트|고생|감사|가\s*피드백)|답변\s*(?:이|도|을)?\s*(?:빠르|친절|빨리|잘|좋|감사|주셔서|주시고|해주)|피드백\s*(?:을|이|에)\s*(?:빠르|잘|반영|귀|주셔서|해주)|빠르게\s*(?:수정|고쳐|응답|패치|반영|해결|업데이트)|바로\s*(?:고쳐|수정|패치|반영|해결)|친절하\s*(?:시|게\s*답|게\s*안내)|소통\s*(?:이|을)\s*(?:잘|좋|훌륭)|developer(?:s)?\s+(?:is|are|was|were)?\s*(?:very\s+)?(?:responsive|helpful|great|quick|friendly|amazing|awesome|good|active|nice)|responsive\s+developer|quick\s+(?:fix|response|reply|update)|fixed\s+(?:it\s+)?(?:quickly|fast|in)|great\s+(?:support|customer\s+service)|support\s+is\s+(?:great|good|amazing|responsive|helpful|quick)|listen(?:s|ing)?\s+to\s+(?:users?|feedback)|attentive\s+developer|fast\s+(?:fix|updates|response)", )
CUSTOM_POS = _c(r"커스터마이징|커스텀\s*(?:이|도|화)?\s*(?:잘|좋|많|다양|가능|편리|자유)|설정\s*(?:이|도|이\s*많|이\s*다양|을\s*많이|이\s*세세|이\s*풍부|이\s*자세)|옵션\s*(?:이|도)?\s*(?:많|다양|풍부|세세|좋)|테마\s*(?:가|도|를)?\s*(?:많|다양|예쁘|좋|자유|바꿀|적용|커스)|위젯\s*(?:을|도|이)?\s*(?:여러|다양|많|자유|커스|추가|바꿀)|커스|다양한\s*(?:기능|옵션|테마|설정|위젯|템플릿)|세세한\s*(?:설정|옵션|조절)|personaliz|customiz|lots?\s+of\s+(?:options|settings|themes|customization)|theme\s+options|flexible\s+(?:options|settings)|adjust(?:able)?\s+settings", )
OFFLINE_POS = _c(r"오프라인\s*(?:으로|에서|도|이|지원|가능|이라|이어서)?\s*(?:잘|좋|사용|가능|되|완벽|편)|가입\s*(?:없|없이|을\s*안|하지\s*않|필요\s*없)|계정\s*(?:없이|없이도|없어도|필요\s*없|가입\s*없)|회원\s*가입\s*(?:없|을\s*안|하지\s*않|필요\s*없)|프라이버시\s*(?:를|가)?\s*(?:지켜|좋|중요|보호)|광고\s*없는\s*무료|offline(?:ly)?\s*(?:and|works?|use|usage|mode|support|available|is|great|perfect)?|no\s+account\s+(?:needed|required|necessary)|without\s+(?:an?\s+)?account|no\s+sign[-\s]?up|no\s+registration|privacy\s*(?:friendly|focused|first)|on[-\s]?device|local\s+only", )
PRICE_POS = _c(r"가성비|값어치|돈\s*아깝지\s*않|돈이?\s*아깝지|한\s*번(?:만)?\s*(?:결제|구매|사면)|1회\s*결제|일회성\s*결제|평생\s*(?:결제|구매|무료|이용|쓸)|평생결제|무료로\s*(?:도\s*)?(?:충분|쓸\s*만|쓸수|사용|좋|괜찮)|무료(?:라서|인데|버전)(?:도)?\s*(?:좋|충분|괜찮|훌륭|감사|고맙)|합리적\s*(?:인)?\s*가격|가격\s*(?:이|도)?\s*(?:착하|합리|괜찮|좋|만족|적당|저렴)|저렴\s*(?:하|해|하고|해서|한)|비싸지\s*않|만족스러운\s*가격|worth\s+(?:it|every|the|paying|money)|one[-\s]?time\s+(?:purchase|payment|fee|price)|lifetime\s+(?:purchase|payment|licen|deal|access)|affordable|very\s+cheap|great\s+(?:price|value)|reasonable\s+price|good\s+(?:price|value)|free\s+(?:version\s+)?is\s+(?:enough|great|good|fine)|good\s+for\s+free|can'?t\s+complain\s+(?:for|about)\s+the\s+price", )

FAST = {
    "m_ads_pos": ADS_POS, "m_ads": ADS_NEG, "m_paywall": PAYWALL_NEG, "m_billing": BILLING_NEG,
    "m_account": ACCOUNT_NEG, "m_price_pos": PRICE_POS,
    "c_missing": _MISSING, "c_bug": _BUG, "c_data": _DATA, "c_update": _UPDATE, "c_notif": _NOTIF,
    "c_compat": _COMPAT, "c_accuracy": _ACCURACY, "c_privacy": _PRIVACY, "c_design": _DESIGN_NEG,
    "c_ux": _UX_NEG, "c_feature_pos": FEATURE_POS, "c_design_pos": DESIGN_POS, "c_ux_pos": UX_POS,
    "c_speed_pos": SPEED_POS, "c_data_pos": DATA_POS, "c_support_pos": SUPPORT_POS,
    "c_custom_pos": CUSTOM_POS, "c_offline_pos": OFFLINE_POS,
}

# 강한(명시적) 단점 문구 — 4~5★에서도 불만으로 인정할 만한 표현
STRONG_NEG_HINT = _c(r"하지만|그런데|다만|아쉽|별로|최악|불편|안\s*돼|안됨|오류|버그|튕|날아|사라|강제|비싸|과하|심하|그리구|however|but\b|except|wish|downside|only\s+complaint|annoying|hate|terrible|worst|issue|problem|missing|removed|too\s+expensive|bug|crash")


def _sentence_around_neg(text, pat):
    """부정 문구가 부정적 맥락에서 쓰였는지 거친 판정(4~5★에서 과탐지 방지)."""
    return bool(pat.search(text))


# 넓은(1~3★ 전용) 키워드 — 오탐 위험이 낮은 단어는 점수대 무관하게 잡는다
BROAD_ADS = _c(r"광고")
BROAD_PAYWALL = _c(r"구독|유료|프리미엄|인앱|체험\s*(?:판|기간|후|이|만료)|무료\s*(?:체험|기간)|결제\s*(?:창|페이지|유도|팝업|하라고|를\s*유도)|paid\s+(?:subscription|version|app|premium|plan|tier)|subscription|paywall|premium|free\s+trial|trial\s+(?:end|expir|over)|in[- ]?app\s+purchase|behind\s+(?:a\s+)?paywall|charg(?:e|ed|ing)|pay\s+(?:for|to)|not\s+worth\s+the\s+(?:price|money)|won'?t\s+be\s+paying|paid\s+only|expensive|overpriced|price\s+hike|switched?\s+to\s+(?:a\s+)?subscription|subscription\s+model|monetiz|greedy|money\s+grab|cash\s+grab")
BROAD_BILLING = _c(r"환불|고객\s*(?:센터|지원|서비스)|문의|상담|답변|답장|응답|메일\s*(?:을|도|로)?\s*(?:보냈|했|보내|남겼)|연락\s*(?:이|을|도)?\s*(?:안|없|두절)|결제\s*(?:가|를|가\s*)?(?:했|한|오류|취소|됐|되었|가\s*안|가\s*됨|중복|계속|자동|들어|빠져|안|해지|돼|됨|창|유도|해야)|중복\s*결제|이중\s*결제|자동\s*(?:결제|으로\s*결제|으로\s*사|결제|구독)|구독\s*(?:취소|해지|요금|료|결제|튀|이\s*안|을\s*안)|돈이?\s*(?:계속|또|자꾸)\s*(?:나가|빠져|들어)|비싸|비쌈|가격|과금|반환|돈\s*아깝|refund|no\s+response|never\s+(?:replied|responded|answered)|customer\s+(?:service|support|care)|cancel(?:led|ing)?\s+(?:my\s+)?(?:subscription|account|plan)|can'?t\s+cancel|cannot\s+cancel|unsubscrib|charged\s+(?:me|my|for|twice)|wrong(?:ly)?\s+charg|overcharg|billing\s+(?:issue|error|problem)|double\s+charg|reply|respond(?:ed)?|contact(?:ed)?\s+(?:support|them|the\s+dev)|email(?:ed)?\s+(?:support|them|the\s+dev)|sent\s+an?\s+email")
BROAD_ACCOUNT = _c(r"로그인|계정|본인\s*인증|비밀번호|기기\s*변경|휴대폰\s*변경|폰\s*바꿨|연동\s*(?:이|을|도)?\s*(?:안|없|오류)|\baccount\b|log\s*in|login|sign\s*in|sign[\s-]?up|password|locked\s+out|new\s+phone|changed\s+(?:my\s+)?phone|device\s+change|transfer\s+.*(?:records|data|notes|everything)|verification")
BROAD_DATA = _c(r"동기화|백업|복구|날아|날라|사라|유실|초기화|지워|손실|데이터\s*(?:가|를|가\s*다|삭제|초기화)|위젯\s*(?:이|도|가)?\s*(?:안|사라|없|깨|검|하얀|까맣|먹통|빈)|sync|backup|restore|wiped|disappear|data\s+(?:loss|lost|gone|deleted|missing)|lost\s+(?:all|my|everything|notes|data|records|photos|pictures|progress|entries|logs)|all\s+my\s+(?:notes|data|pictures|photos|records|history|logs)|deleted\s+(?:my|all)|reset\s+(?:all|everything|itself)|erased")
BROAD_NOTIF = _c(r"알림|위젯|notification|widget", )
BROAD_UPDATE = _c(r"업데이트|패치|최신\s*버전|이전\s*버전|예전\s*(?:에는|보다|처럼|에\s*비|버전|만)|update|updated|patch|new\s+version|latest\s+version|since\s+the\s+(?:update|last)|after\s+the\s+update|used\s+to\s+be\s+(?:better|great|good|free|easy)|ruined|got\s+worse|went\s+downhill|downhill")
BROAD_BUG = _c(r"렉|튕|버그|오류|멈춤|멈춰|멈추|느려|느림|강제\s*종료|강종|오작동|에러|무한\s*로딩|계속\s*꺼|꺼져요|꺼집니다|닫혀요|닫힘|로딩\s*(?:만|이\s*계속|화면)|검은\s*화면|먹통|안\s*열려요|안열|열리지\s*않|안\s*찍|녹화.{0,12}안|저장.{0,12}안\s*되|소리가?\s*안|화면이?\s*이상|이상해|재부팅|반복\s*(?:됨|돼|해서)|끊김|끊겨|끊기|crash|bugs?|glitch|freeze|frozen|lag|slow|not\s+working|doesn'?t\s+work|does\s+not\s+work|broken|error|stuck|infinite\s+loading|restart|won'?t\s+(?:open|load|start|work|record|save)|fails?\s+to|unresponsive|could\s+not|can'?t\s+(?:save|record|open|load|hear)", )
BROAD_MISSING = _c(r"기능이?\s*(?:없|빠|사라|줄|부족|아쉽)|기능\s*(?:제거|삭제|빠졌|사라|부재|을\s*뺀|을\s*없)|지원\s*(?:을|이|도)?\s*(?:안|하지|되지|불가)|없어졌|없어짐|사라졌|사라짐|빠졌|빼버렸|빼앗|할\s*수\s*(?:가\s*)?없|할수없|못\s*(?:쓴|씀|쓰|쓰겠|쓰갰|쓰겟|하|찾|끄|지|보|넣|듣)|불가능|불가\s*(?:함|합니다|해요)|안\s*(?:돼요|돼|되요|됨|나와|나옴|나와요|나오지|먹|먹어|들어|찍|보여|뜨|움직|작동|동작|넘어)|없는\s*게|없는게|없어서|없으면|없었으면|있었으면|있으면\s*좋|추가해\s*(?:주|줬)|넣어\s*(?:주|줬)|개선\s*해\s*(?:주|줬)|아쉬|어디\s*있는지|어디에\s*있는지|어디서\s*찾|찾을\s*수\s*없|no\s+longer|removed|missing|used\s+to|can'?t\s+(?:find|use|get|see|access|turn|cancel|export|import|sync|backup|restore|edit|delete|share|save|record|hear)|cannot\s+(?:find|use|get|see|access|turn|cancel)|not\s+available|there\s+(?:is|are)\s+no|no\s+option|wish|would\s+be|please\s+(?:add|fix|make|allow|bring)|bring\s+back|lack(?:s|ing)?|too\s+limited|limited\s+options?|doesn'?t\s+(?:have|allow|let|support|show)|don'?t\s+(?:have|allow|let|support)|only\s+allows?")
BROAD_DESIGN = _c(r"디자인|가독성|글씨|글자|폰트|레이아웃|화면\s*(?:이|가)?\s*(?:복잡|산만|답답)|복잡하고\s*산만|산만|촌스|못생|옛날\s*(?:디자인|느낌|ui)|구리다|구림|\bui\b|\bux\b|ugly|outdated|clutter|hard\s+to\s+read|small\s+text|bad\s+design")
BROAD_UX = _c(r"불편|복잡|어렵|어려워|헷갈|직관|번거|귀찮|한참|오래\s*걸|여러\s*번|여러\s*단계|단계가\s*많|찾기\s*(?:힘|어렵|불편)|동선|사용성|사용하기|쓰기\s*(?:힘|불편|어렵)|이상하게|이상해|별로|구리|구림|못\s*쓰|안\s*편리|편하지\s*않|친절하지|불친절|한\s*눈에\s*안|보기\s*(?:어렵|힘)|confusing|unintuitive|clunky|complicated|hard\s+to\s+(?:use|find|navigate)|inconvenient|tedious|awkward|not\s+user[\s-]?friendly|unusable|annoying|frustrat|difficult|messy|poorly\s+designed|waste\s+of|not\s+worth|too\s+many\s+(?:steps|clicks|taps)|takes\s+forever|took\s+(?:forever|so\s+long)|buried|rip\s*off|pain\s+to\s+use")
BROAD_COMPAT = _c(r"호환|아이폰|아이패드|태블릿|갤탭|갤럭시\s*탭|웨어\s*os|wear\s*os|스마트워치|가로\s*모드|landscape|desktop|pc\s*(?:버전|에서|용|없|는)|컴퓨터|윈도우|맥\s*(?:용|에서)|안드로이드\s*지원\s*버전|지원\s*버전|tablet|ipad|iphone|watch\s*(?:app|version)|cross[\s-]?platform|android\s+(?:tv|auto)|tv\s*version|web\s*version|windows\s+version|mac\s+version|pc\s+version|other\s+devices")
BROAD_ACCURACY = _c(r"부정확|정확하지|정확도|정확성|틀려|틀림|틀리|잘못\s*(?:인식|번역|계산|읽|표시)|오\s*인식|오인식|인식\s*(?:이|률|도)?\s*(?:안|잘\s*못|틀|오|엉망|엉)|번역이\s*(?:이상|엉망|틀|안)|오역|inaccurate|incorrect|wrong\s+(?:answer|translation|number|amount|result|info|count|balance)|misrecogn|mistranslat|mis-?translat|doesn'?t\s+recognize|poor\s+(?:accuracy|recognition|translation)|miscalculat|off\s+by")
BROAD_NEG_HINT_MID = _c(r"하지만|그런데|다만|아쉽|별로|최악|불편|안\s*돼|안됨|오류|버그|튕|날아|사라|강제|비싸|과하|심하|however|but\b|except|wish|downside|annoying|hate|terrible|worst|issue|problem|missing|removed|too\s+expensive|crash", )
BROAD_POSITIVE_CTX = _c(r"업데이트\s*(?:를|가|도)?\s*(?:잘|빠르|빨리|자주|친절|감사|고맙|좋|훌륭|해주)|친절|감사|좋아요|최고|훌륭|만족|helpful|great|good|awesome|love|perfect|amazing|excellent", )


def classify(content, score):
    """리뷰 1건 → 태그 id 리스트. 멀티라벨(수익화/운영 vs 제품 본질 · 긍정/부정)."""
    t = (content or "").strip()
    if not t:
        return ["c_other"] if score <= 2 else (["c_feature_pos"] if score >= 4 else [])
    low = score <= 2
    mid = score == 3
    high = score >= 4
    neg_ok = low or mid
    hint = bool(STRONG_NEG_HINT.search(t))
    tags = []

    # ---- 수익화/운영 ----
    if ADS_POS.search(t):
        if high or mid:
            tags.append("m_ads_pos")
    if (BROAD_ADS.search(t) and not ADS_POS.search(t) and ADSFINE(t)):
        if low or (mid and (hint or not BROAD_POSITIVE_CTX.search(t))) or (high and hint):
            tags.append("m_ads")
    if low and re.search(r"광고\s*(?:를|가|도)?\s*(?:처|넣|쳐)", t):
        if "m_ads" not in tags:
            tags.append("m_ads")
    if low or (mid and (hint or not BROAD_POSITIVE_CTX.search(t))):
        if (BROAD_PAYWALL.search(t) or PAYWALL_NEG.search(t)) and not (mid and PRICE_POS.search(t) and not hint):
            tags.append("m_paywall")
    elif high and hint and PAYWALL_NEG.search(t):
        tags.append("m_paywall")
    if low or (mid and (hint or BILLING_NEG.search(t))):
        if (BROAD_BILLING.search(t) or BILLING_NEG.search(t)) and not re.search(r"결제\s*(?:가\s*)?필요\s*없", t):
            tags.append("m_billing")
    elif high and hint and BILLING_NEG.search(t):
        tags.append("m_billing")
    if low or (mid and (hint or not BROAD_POSITIVE_CTX.search(t))):
        if BROAD_ACCOUNT.search(t) or ACCOUNT_NEG.search(t):
            tags.append("m_account")
    elif high and hint and ACCOUNT_NEG.search(t):
        tags.append("m_account")
    if PRICE_POS.search(t) and (high or mid):
        tags.append("m_price_pos")

    # ---- 제품 본질: 부정 ----
    if low or (mid and (hint or BROAD_BUG.search(t))):
        if BROAD_BUG.search(t) or _BUG.search(t):
            tags.append("c_bug")
    elif high and hint and _BUG.search(t):
        tags.append("c_bug")
    if low or (mid and (hint or BROAD_DATA.search(t))):
        if (BROAD_DATA.search(t) or _DATA.search(t)) and not (mid and re.search(r"백업\s*(?:이|도|가)?\s*(?:잘|쉽게|완벽|편리)|동기화\s*(?:가|도)\s*(?:잘|완벽)", t)):
            tags.append("c_data")
    elif high and hint and _DATA.search(t):
        tags.append("c_data")
    if low or (mid and (hint or BROAD_MISSING.search(t) and not BROAD_POSITIVE_CTX.search(t))):
        if BROAD_MISSING.search(t) or _MISSING.search(t):
            tags.append("c_missing")
    elif high and _c(r"아쉽|있었으면|있으면\s*좋|추가해|넣어|wish|would\s+be|please\s+add|hope\s+(?:you|they)|바라|빌|제안|개선|missing|would\s+love").search(t):
        tags.append("c_missing")
    if low or (mid and (hint or BROAD_DESIGN.search(t))):
        if BROAD_DESIGN.search(t) or _DESIGN_NEG.search(t):
            tags.append("c_design")
    elif high and hint and _DESIGN_NEG.search(t):
        tags.append("c_design")
    if low or (mid and (hint or BROAD_UX.search(t))):
        if BROAD_UX.search(t) or _UX_NEG.search(t):
            tags.append("c_ux")
    elif high and hint and _UX_NEG.search(t):
        tags.append("c_ux")
    if low or (mid and (hint or BROAD_NOTIF.search(t))):
        if (BROAD_NOTIF.search(t) or _NOTIF.search(t)) and not (mid and BROAD_POSITIVE_CTX.search(t) and not hint):
            tags.append("c_notif")
    elif high and hint and _NOTIF.search(t):
        tags.append("c_notif")
    if low or (mid and (hint or BROAD_UPDATE.search(t))):
        if (BROAD_UPDATE.search(t) or _UPDATE.search(t)) and not (mid and re.search(r"업데이트\s*(?:를|가|도)?\s*(?:잘|빠르|빨리|자주|친절|감사|고맙)", t) and not hint):
            tags.append("c_update")
    elif high and hint and _UPDATE.search(t):
        tags.append("c_update")
    if low or (mid and BROAD_COMPAT.search(t)):
        if BROAD_COMPAT.search(t) or _COMPAT.search(t):
            tags.append("c_compat")
    elif high and hint and _COMPAT.search(t):
        tags.append("c_compat")
    if low or (mid and (hint or BROAD_ACCURACY.search(t))):
        if BROAD_ACCURACY.search(t) or _ACCURACY.search(t):
            tags.append("c_accuracy")
    elif high and hint and _ACCURACY.search(t):
        tags.append("c_accuracy")
    if low or (mid and (hint or _PRIVACY.search(t))):
        if _PRIVACY.search(t):
            tags.append("c_privacy")
    elif high and hint and _PRIVACY.search(t):
        tags.append("c_privacy")

    # ---- 제품 본질: 강점 (3~5★) ----
    if high or mid:
        if FEATURE_POS.search(t):
            tags.append("c_feature_pos")
        if DESIGN_POS.search(t):
            tags.append("c_design_pos")
        if UX_POS.search(t):
            tags.append("c_ux_pos")
        if SPEED_POS.search(t):
            tags.append("c_speed_pos")
        if DATA_POS.search(t):
            tags.append("c_data_pos")
        if SUPPORT_POS.search(t):
            tags.append("c_support_pos")
        if CUSTOM_POS.search(t):
            tags.append("c_custom_pos")
        if OFFLINE_POS.search(t):
            tags.append("c_offline_pos")

    # 중복 제거(순서 유지)
    seen, out = set(), []
    for x in tags:
        if x not in seen:
            seen.add(x); out.append(x)

    if not out:
        if low:
            out = ["c_other"]
        elif high:
            out = ["c_feature_pos"]  # 별점 자체가 전반 만족
    elif high and not any(TAG_INFO[x]["pol"] == "pos" for x in out):
        out.append("c_feature_pos")
    return out


def ADSFINE(t):
    # "광고 제거하면 좋겠다" 같은 기능 요청은 광고 과다 불만으로 유지하되, "광고 없어서" 긍정문은 제외
    return not bool(re.search(r"광고\s*(?:가|도)?\s*(?:전혀|아예)?\s*없(?:어서|는|음|는\s*게|어)", t, re.I))


# ---------------- 앱별 집계 ----------------

GENRE_GROUPS = [
    ("productivity", "생산성·도구", "Productivity & Tools", "生産性・ツール",
     {"생산성", "Productivity", "도구", "Tools", "Business"}),
    ("health", "건강·운동·의료", "Health & Fitness", "健康・フィットネス",
     {"Health & Fitness", "건강/운동", "Medical"}),
    ("finance", "금융·가계부", "Finance & Budget", "金融・家計簿",
     {"금융", "Finance"}),
    ("lifestyle", "라이프스타일·맞춤", "Lifestyle & Personalization", "ライフスタイル・カスタマイズ",
     {"라이프스타일", "맞춤 설정", "Personalization", "Lifestyle"}),
    ("family", "육아·교육", "Parenting & Education", "育児・教育",
     {"출산/육아", "Parenting", "교육", "Education"}),
    ("media", "미디어·커뮤니케이션", "Media & Communication", "メディア・通信",
     {"동영상 플레이어/편집기", "Music & Audio", "커뮤니케이션"}),
    ("daily", "식음료·쇼핑·생활", "Food, Shopping & Daily", "飲食・ショッピング・生活",
     {"Food & Drink", "식음료", "Shopping", "자동차"}),
]
GENRE_GROUP_MAP = {g: (gid, ko, en, ja) for gid, ko, en, ja, gs in GENRE_GROUPS for g in gs}


def genre_group(genre):
    hit = GENRE_GROUP_MAP.get(genre or "")
    return hit[0] if hit else "other"


def norm_date(s):
    return s or ""


def top_counts(counter, n=5):
    return [[k, v] for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]


def analyze_app(app_meta, reviews):
    """app_meta: selected_apps.json 항목, reviews: 원시 리뷰 리스트(모든 점수)."""
    low = [r for r in reviews if r["score"] <= 2]
    mid = [r for r in reviews if r["score"] == 3]
    high = [r for r in reviews if r["score"] >= 4]
    n5 = sum(1 for r in reviews if r["score"] == 5)
    n4 = sum(1 for r in reviews if r["score"] == 4)

    # 리뷰별 태그
    for r in reviews:
        r["tags"] = classify(r.get("content", ""), r["score"])

    def tag_counter(rows, subset=None):
        c = Counter()
        for r in rows:
            for tg in r["tags"]:
                if subset is None or tg in subset:
                    c[tg] += 1
        return c

    low_n = len(low) or 1
    high_n = len(high) or 1
    mid_n = len(mid) or 1

    low_all = tag_counter(low)
    low_prod = tag_counter(low, set(PRODUCT_NEG) | {"c_other"})
    low_mono = tag_counter(low, set(MONO_NEG))
    high_pos = tag_counter(high, set(PRODUCT_POS) | set(MONO_POS))
    high_neg = tag_counter(high, set(PRODUCT_NEG) | set(MONO_NEG) | {"c_other"})
    mid_pos = tag_counter(mid, set(PRODUCT_POS) | set(MONO_POS))
    mid_neg = tag_counter(mid, set(PRODUCT_NEG) | set(MONO_NEG) | {"c_other"})

    # 분리 지표
    both = prod_any = mono_any = 0
    for r in low:
        p = any(t in PRODUCT_NEG for t in r["tags"])
        m = any(t in MONO_NEG for t in r["tags"])
        prod_any += p; mono_any += m; both += (p and m)
    any_any = sum(1 for r in low if any(t in PRODUCT_NEG or t in MONO_NEG for t in r["tags"])) or 1
    product_share = round(prod_any / max(low_n, 1), 3)
    mono_share = round(mono_any / max(low_n, 1), 3)
    pure_mono = sum(1 for r in low if any(t in MONO_NEG for t in r["tags"]) and not any(t in PRODUCT_NEG for t in r["tags"]))
    pure_prod = sum(1 for r in low if any(t in PRODUCT_NEG for t in r["tags"]) and not any(t in MONO_NEG for t in r["tags"]))

    hist = app_meta.get("histogram") or [0, 0, 0, 0, 0]
    total_hist = sum(hist) or 1
    low_share = round((hist[0] + hist[1]) / total_hist, 3) if len(hist) >= 2 else None
    score = app_meta.get("score")
    ratings = app_meta.get("ratings") or 0

    # 신선도: 2026년 리뷰 비중 (1~2점 기준, 없으면 전체)
    fresh_rows = low if low else reviews
    fresh = (sum(1 for r in fresh_rows if (r.get("at") or "") >= "2026-01-01") / len(fresh_rows)) if fresh_rows else 0

    low_prod_nc = Counter({k: v for k, v in low_prod.items() if k != "c_other"})
    low_all_nc = Counter({k: v for k, v in low_all.items() if k != "c_other"})
    top_prod = low_prod_nc.most_common(1)[0] if low_prod_nc else None
    top_mono = low_mono.most_common(1)[0] if low_mono else None
    # 기존(전체 불만) 최상위 — 분류 외(c_other) 제외
    top_any = low_all_nc.most_common(1)[0] if low_all_nc else None
    top_prod_tag, top_prod_cnt = top_prod if top_prod else (None, 0)
    top_mono_tag, top_mono_cnt = top_mono if top_mono else (None, 0)
    top_any_tag, top_any_cnt = top_any if top_any else (None, 0)

    str_top = high_pos.most_common(1)[0] if high_pos else (None, 0)

    if score is not None and ratings > 0:
        base = math.log10(ratings) * (1 - score / 5.0) * (low_share or 0)
        fresh_f = 0.5 + 0.5 * fresh
        legacy = base * (top_any_cnt / max(len(low), 1)) * fresh_f
        product_score = base * (top_prod_cnt / max(len(low), 1)) * fresh_f
        product_score_density = base * (prod_any / max(len(low), 1)) * fresh_f
    else:
        legacy = product_score = product_score_density = 0

    # 인용: 태그별 상위 3개 (점수대별)
    def quotes_for(rows, tag, n=3):
        cand = [r for r in rows if tag in r["tags"] and (r.get("content") or "").strip()]
        cand.sort(key=lambda r: (-(r.get("thumbsUpCount") or 0), r.get("at") or ""), reverse=False)
        out, seen = [], set()
        for r in cand:
            k = r["content"][:40]
            if k in seen:
                continue
            seen.add(k)
            out.append({"s": r["score"], "d": r.get("at"), "t": r.get("thumbsUpCount") or 0,
                        "c": r["content"][:280], "r": r.get("hasReply", False)})
            if len(out) >= n:
                break
        return out

    def tag_bundle(rows, counter, n_quotes=2):
        items = []
        for tg, cnt in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])):
            denom = len(rows) or 1
            if tg == "c_other":
                items.append({"id": tg, "n": cnt, "sh": round(cnt / denom, 3), "q": quotes_for(rows, tg)[:1]})
                continue
            items.append({"id": tg, "n": cnt, "sh": round(cnt / denom, 3), "q": quotes_for(rows, tg, n_quotes)})
        return items

    strengths = tag_bundle(high, high_pos, 3)
    # 4~5★에 강점 태그가 하나도 없으면 전반 만족으로 채움
    if not strengths and high:
        strengths = [{"id": "c_feature_pos", "n": len(high), "sh": 1.0, "q": quotes_for(high, "c_feature_pos") or []}]
        if not strengths[0]["q"]:
            top_r = sorted(high, key=lambda r: -(r.get("thumbsUpCount") or 0))[:3]
            strengths[0]["q"] = [{"s": r["score"], "d": r.get("at"), "t": r.get("thumbsUpCount") or 0, "c": r["content"][:280], "r": r.get("hasReply", False)} for r in top_r if r.get("content")]
    balanced_pos = tag_bundle(mid, mid_pos, 2)
    balanced_neg = tag_bundle(mid, mid_neg, 2)
    pain_prod = tag_bundle(low, low_prod, 3)
    pain_mono = tag_bundle(low, low_mono, 2)

    return {
        "reviews_tagged": reviews,
        "nLow": len(low), "n3": len(mid), "n4": n4, "n5": n5,
        "lowShare": low_share, "fresh": round(fresh, 3),
        "productShare": product_share, "monoShare": mono_share,
        "pureMonoShare": round(pure_mono / max(low_n, 1), 3),
        "pureProdShare": round(pure_prod / max(low_n, 1), 3),
        "bothShare": round(both / max(low_n, 1), 3),
        "topProductPain": top_prod_tag, "topProductShare": round(top_prod_cnt / max(low_n, 1), 3),
        "topMonoPain": top_mono_tag, "topMonoShare": round(top_mono_cnt / max(low_n, 1), 3),
        "topAnyPain": top_any_tag, "topAnyShare": round(top_any_cnt / max(low_n, 1), 3),
        "topStrength": str_top[0], "topStrengthShare": round(str_top[1] / max(high_n, 1), 3),
        "legacyScore": round(legacy, 4), "productScore": round(product_score, 4),
        "productScoreDensity": round(product_score_density, 4),
        "strengths": strengths[:8], "balancedPos": balanced_pos[:5], "balancedNeg": balanced_neg[:5],
        "painProd": pain_prod[:8], "painMono": pain_mono[:4],
        "lowAllTags": top_counts(low_all, 12),
        "highPosTags": top_counts(high_pos, 8),
        "midNegTags": top_counts(mid_neg, 8),
        "midPosTags": top_counts(mid_pos, 8),
        "midCount": mid_n,
    }


def aggregate(apps_analysis, apps_meta):
    """전체 태그 집계(별점대별), 장르군 히트맵, 언어권 비교."""
    by_bucket = {"low": Counter(), "mid": Counter(), "high": Counter()}
    bucket_n = {"low": 0, "mid": 0, "high": 0}
    for a in apps_analysis:
        bucket_n["low"] += a["nLow"]; bucket_n["mid"] += a["n3"]; bucket_n["high"] += a["n4"] + a["n5"]
        for tg, n in a["lowAllTags"]:
            by_bucket["low"][tg] += n
        for tg, n in a["midNegTags"]:
            by_bucket["mid"][tg] += n
        for tg, n in a["midPosTags"]:
            by_bucket["mid"][tg] += n
        for tg, n in a["highPosTags"]:
            by_bucket["high"][tg] += n

    # 앱 커버리지
    cov = {"low": Counter(), "mid": Counter(), "high": Counter()}
    for a in apps_analysis:
        for tg, n in a["lowAllTags"]:
            cov["low"][tg] += 1
        for tg, n in a["midNegTags"]:
            cov["mid"][tg] += 1
        for tg, n in a["midPosTags"]:
            cov["mid"][tg] += 1
        for tg, n in a["highPosTags"]:
            cov["high"][tg] += 1

    tags_agg = {}
    for tg in TAG_ORDER:
        tags_agg[tg] = {"low": by_bucket["low"].get(tg, 0), "mid": by_bucket["mid"].get(tg, 0),
                        "high": by_bucket["high"].get(tg, 0),
                        "appsLow": cov["low"].get(tg, 0), "appsMid": cov["mid"].get(tg, 0), "appsHigh": cov["high"].get(tg, 0)}

    # 장르군 × 태그 히트맵 (1~2점 리뷰 기준 + 4~5★ 강점 기준)
    heat = {}
    for a, m in zip(apps_analysis, apps_meta):
        g = m.get("genreGroup") or m.get("gg")
        h = heat.setdefault(g, {"nLow": 0, "nHigh": 0, "nMid": 0, "low": Counter(), "high": Counter(), "mid": Counter(), "apps": []})
        h["nLow"] += a["nLow"]; h["nHigh"] += a["n4"] + a["n5"]; h["nMid"] += a["n3"]
        h["apps"].append(m.get("appId") or m.get("id"))
        for tg, n in a["lowAllTags"]:
            h["low"][tg] += n
        for tg, n in a["midNegTags"] + a["midPosTags"]:
            h["mid"][tg] += n
        for tg, n in a["highPosTags"]:
            h["high"][tg] += n
    heat_out = {}
    for g, h in heat.items():
        heat_out[g] = {"nLow": h["nLow"], "nHigh": h["nHigh"], "nMid": h["nMid"], "apps": len(h["apps"]),
                       "low": {tg: h["low"].get(tg, 0) for tg in TAG_ORDER},
                       "mid": {tg: h["mid"].get(tg, 0) for tg in TAG_ORDER},
                       "high": {tg: h["high"].get(tg, 0) for tg in TAG_ORDER}}

    # 언어권별 (ko/en) 태그 — 앱 locale 기준
    loc = {}
    for a, m in zip(apps_analysis, apps_meta):
        L = loc.setdefault(m.get("locale","ko"), {"nLow": 0, "nHigh": 0, "nMid": 0, "low": Counter(), "high": Counter(), "mid": Counter(), "apps": 0})
        L["apps"] += 1; L["nLow"] += a["nLow"]; L["nHigh"] += a["n4"] + a["n5"]; L["nMid"] += a["n3"]
        for tg, n in a["lowAllTags"]:
            L["low"][tg] += n
        for tg, n in a["midNegTags"] + a["midPosTags"]:
            L["mid"][tg] += n
        for tg, n in a["highPosTags"]:
            L["high"][tg] += n
    loc_out = {L: {"nLow": v["nLow"], "nHigh": v["nHigh"], "nMid": v["nMid"], "apps": v["apps"],
                   "low": {tg: v["low"].get(tg, 0) for tg in TAG_ORDER},
                   "mid": {tg: v["mid"].get(tg, 0) for tg in TAG_ORDER},
                   "high": {tg: v["high"].get(tg, 0) for tg in TAG_ORDER}} for L, v in loc.items()}

    return {"bucketN": bucket_n, "tags": tags_agg, "heatmap": heat_out, "locales": loc_out,
            "genreGroups": [{"id": g[0], "ko": g[1], "en": g[2], "ja": g[3]} for g in GENRE_GROUPS]}


if __name__ == "__main__":
    import json, sys, os
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app-gap-research")
    sel = json.load(open(os.path.join(base, "selected_apps.json"), encoding="utf-8"))
    low = json.load(open(os.path.join(base, "raw_reviews.json"), encoding="utf-8"))
    high = json.load(open(os.path.join(base, "raw_reviews_high.json"), encoding="utf-8"))
    all_tags = Counter(); bucket_n = Counter(); untagged = Counter()
    for a in sel:
        aid = a["appId"]
        rows = []
        for src in (low.get(aid, []), high.get(aid, [])):
            for r in src:
                rows.append({"score": r["score"], "content": r.get("content", ""), "at": r.get("at"),
                             "thumbsUpCount": r.get("thumbsUpCount", 0)})
        for r in rows:
            tgs = classify(r["content"], r["score"])
            b = "low" if r["score"] <= 2 else ("mid" if r["score"] == 3 else "high")
            bucket_n[b] += 1
            for t in tgs:
                all_tags[(b, t)] += 1
            if not tgs:
                untagged[(b, a["_locale"][0])] += 1
    print("bucketN", dict(bucket_n), "untagged", dict(untagged))
    for tg in TAG_ORDER:
        print(f"{tg:15} low={all_tags[('low',tg)]:5} mid={all_tags[('mid',tg)]:5} high={all_tags[('high',tg)]:5}")
