"""수집한 글에서 분류값과 금액을 뽑는 규칙 모음.

화면의 필터와 점수는 여기서 정한 분류값(hostType, cat, whoType …)에 기대므로
값의 철자를 바꾸면 assets/page-*.js 의 배점표도 함께 고쳐야 한다.
"""
from __future__ import annotations

import re

from . import dates

# ── 국내 ─────────────────────────────────────────────────────────────

# 로마자 약어는 앞뒤에 다른 알파벳이 없을 때만 인정한다.
# ('BANDAI' · 'DAILY' 안의 AI, 'MAX' 안의 AX 는 인공지능이 아니다.)
_AI = r"(?<![A-Za-z])A\.?I\.?(?![A-Za-z])"
_AI_WORD = re.compile(
    _AI + r"|(?<![A-Za-z])(?:AX|LLM)(?![A-Za-z])|GPT|인공지능|생성형|머신러닝|딥러닝|챗봇|데이터|알고리즘")

# 제목에 AI가 없어도 본문에서 AI 부문을 두거나 AI 작품을 받을 법한 창작 공모전
CREATIVE_TITLE = re.compile(
    "영상|숏폼|UCC|영화|필름|애니|이미지|그림|일러스트|삽화|캐릭터|포스터|웹툰|만화|사진|"
    "디자인|이모티콘|굿즈|로고|아트|드로잉|창작|게임")

# 로마자 약칭은 앞뒤에 다른 알파벳이 없을 때만 인정한다 ('KTX' 는 KT 가 아니다).
_CORPORATE = re.compile(
    r"삼성|현대자동차|현대차|현대모비스|현대백화점|HD현대|네이버|카카오|롯데|한화|포스코|신한|"
    r"하나금융|하나은행|우리금융|우리은행|넥슨|엔씨소프트|크래프톤|쿠팡|토스|우아한형제들|"
    r"(?<![A-Za-z])(?:LG|SKT?|KT|CJ|KB|NHN|NAVER)(?![A-Za-z])")
_REGIONS = ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원",
            "충북", "충남", "전북", "전남", "경북", "경남", "제주")
# 지자체: '대전광역시' · '경기도' · '포항시' · '강남구청'. 지역 이름으로 시작하기만 하는
# 기관('부산과학기술대학교')은 지자체가 아니므로 끝 글자까지 본다.
_LOCAL_GOV = re.compile(
    r"특별시|광역시|특별자치|시청$|군청$|구청$|도청$"
    r"|^(?:" + "|".join(_REGIONS) + r")[가-힣]{0,3}(?:시|도|군|구)$"
    r"|^[가-힣]{2,3}(?:시|군)$")
_PUBLIC = re.compile(r"(?:청|처|위원회|공사|공단|진흥원|연구원|정보원|평가원|재단|협회)$")
_MINISTRY = re.compile(r"[가-힣]{2,}부$")
_NOT_MINISTRY = ("본부", "사업부", "학부", "지부")


def has_ai_word(text: str) -> bool:
    return bool(_AI_WORD.search(text or ""))


# 공모전 게시판에는 서포터즈 · 기자단 모집과 서비스 광고가 섞여 올라온다.
_CONTEST_WORD = re.compile(
    r"공모|경진|대회|콘테스트|챌린지|어워즈|어워드|해커톤|게임잼|페스티벌|영화제|영상제|광고제|올림피아드|"
    r"contest|challenge|award|competition|hackathon|festival", re.I)
_RECRUIT = re.compile(r"모집|서포터즈|기자단|봉사|멘토|앰버서더|홍보대사|장학생|인턴|채용")


def looks_like_contest(title: str) -> bool:
    """게시판 글 제목이 대회인가. 모집 글과 '…라면?' 식의 광고를 거른다."""
    if re.search(r"[?？]", title or ""):
        return False
    return bool(_CONTEST_WORD.search(title or "")) or not _RECRUIT.search(title or "")


def parse_won(text: str) -> int | None:
    """'1억 2천만원' · '1,200만 원' · '300만원' → 원 단위 정수."""
    if not text:
        return None
    compact = re.sub(r"[,\s]", "", text)
    total = 0.0
    for pattern, unit in ((r"(\d+(?:\.\d+)?)억", 100_000_000),
                          (r"(\d+(?:\.\d+)?)천만", 10_000_000)):
        match = re.search(pattern, compact)
        if match:
            total += float(match.group(1)) * unit
            compact = compact.replace(match.group(0), "", 1)
    match = re.search(r"(\d+(?:\.\d+)?)만", compact)
    if match:
        total += float(match.group(1)) * 10_000
    return int(total) or None


def _host_part(name: str) -> str:
    if _CORPORATE.search(name):
        return "대기업"
    if _LOCAL_GOV.search(name):
        return "지자체"
    if re.search(r"\(주\)|㈜|주식회사|\(유\)|유한회사", name):
        return "기타"                                  # '(주)○○진흥원' 은 민간 회사다
    if _PUBLIC.search(name) or (_MINISTRY.search(name) and not name.endswith(_NOT_MINISTRY)):
        return "정부·공공"
    return "기타"


def host_type(host: str) -> str:
    """주최 유형. 공동 주최('A · B')면 점수가 가장 높은 쪽을 따른다."""
    parts = [p.strip() for p in re.split(r"[·,/|]|\s-\s", host or "") if p.strip()]
    kinds = {_host_part(p) for p in parts}
    for kind in ("정부·공공", "대기업", "지자체"):
        if kind in kinds:
            return kind
    return "기타"


_MUSIC = re.compile(r"음악|음원|작곡|노래|캐롤|CM송|송캠프")
_VIDEO = re.compile(r"영상|UCC|숏폼|영화|필름|드라마|예고편|애니|모션|뮤직\s*비디오|music video|미디어아트|광고제", re.I)
_KR_CATEGORIES = (
    ("AI영상·콘텐츠", _VIDEO),                         # 영상이 섞이면 영상 작업자가 놓치지 않게 먼저 본다
    ("음악", _MUSIC),
    ("해커톤·개발", re.compile(r"해커톤|메이커톤|hackathon|게임잼|개발|앱|어플|소프트웨어|임베디드|에이전트|(?<![A-Za-z])SW(?![A-Za-z])", re.I)),
    ("AI 이미지·아트", re.compile(r"이미지|그림|일러스트|삽화|캐릭터|포스터|아트|웹툰|만화|사진|디자인|이모티콘|굿즈|로고|드로잉")),
    ("아이디어·기획", re.compile(r"아이디어|기획|제안|정책")),
    ("데이터·알고리즘", re.compile(r"경진대회|알고리즘|데이터|분석|예측|모델|올림피아드", re.I)),
    ("AI영상·콘텐츠", re.compile(r"콘텐츠|광고|예술|마케팅|marketing", re.I)),
    ("데이터·알고리즘", re.compile(r"챌린지|challenge", re.I)),
)


def _kr_category(text: str) -> str | None:
    return next((name for name, pattern in _KR_CATEGORIES if pattern.search(text or "")), None)


def kr_category(title: str, field: str = "") -> str:
    """분야. 제목으로 먼저 정하고, 제목에 단서가 없을 때만 공고의 분류 항목을 본다.

    규칙의 순서가 우선순위다. 영상 표현이 함께 있으면 결과물이 영상이므로 이미지보다
    앞에 두고, '아이디어 경진대회' 는 알고리즘 대회가 아니므로 아이디어를 앞에 둔다.
    """
    return _kr_category(title) or _kr_category(field) or "기타"


_WHO_LABEL = re.compile(r"(?:참가|지원|응모|모집|신청)\s*(?:자격|대상)|^\W*대상\s*[:：|]")
_ANY_SCHOOL = re.compile(r"국내|전국|해외|전문|년제|일반|사이버|원격|소재")
_ONE_SCHOOL = re.compile(r"([가-힣]{2,}대학교|[가-힣]{2,4}대)\s*(?:학생|재학|휴학|학부|대학원|소속)")
_ONE_REGION = re.compile(
    r"(?:" + "|".join(_REGIONS) + r")(?:광역시|특별시|도|시)?[가-힣/·,\s]{0,8}(?:지역|소재|거주|청년|시민|도민|주민)|[가-힣]{2,4}\s*지역민")


def eligibility(text: str) -> tuple[str, str] | None:
    """본문의 자격 줄에서 (대상 설명, 참가 범위). 특별한 제한을 못 찾으면 None.

    게시판의 '참여대상' 칸은 '대학생' 처럼 고르는 값이라 '○○대 학생만' 이 드러나지 않는다.
    """
    lines = [line.strip() for line in (text or "").split("\n") if line.strip()]
    for index, line in enumerate(lines):
        label = _WHO_LABEL.search(line) if len(line) < 90 else None
        if not label:
            continue
        own = line[label.end():].strip(" :：|-")
        said = [own] if len(own) > 3 else lines[index + 1:index + 4]
        blob = " ".join(said)
        shown = re.sub(r"^[\W_]+", "", " ".join(said[:1] + [s for s in said[1:2] if s[:1] == "(" or len(said[0]) < 8]))[:80]
        if re.search(r"미취업|졸업\s*예정", blob) and not re.search(r"누구나|재학|휴학|대학생", blob):
            return shown, "취업준비생"
        if re.search(r"지역\s*무관|전국|제한\s*없", blob):
            continue
        school = _ONE_SCHOOL.search(blob)
        if "참여대학" in blob or _ONE_REGION.search(blob) or (school and not _ANY_SCHOOL.search(school.group(1))):
            return shown, "지역·소속한정"
    return None


_PERIOD_LABEL = re.compile(r"(?:접수|응모|모집|신청)\s*(?:기간|일정|일시)?\s*(?:[:：|—-]|$)|(?:접수|응모|모집|신청)\s*기간")
_NOT_MAIN = re.compile(r"얼리|사전|설명회|특강|교육|발표|심사|투표|추가")


def body_periods(text: str, start: str | None) -> tuple[list[str], list[str]]:
    """본문의 접수기간 끝 날짜들. (시작일까지 게시판 칸과 같은 것, 그렇지 않은 것)"""
    lines = [line.strip() for line in (text or "").split("\n") if line.strip()]
    begin = tuple(int(part) for part in start.split("-")[1:]) if start else None
    sure, unsure = set(), set()
    for index, line in enumerate(lines):
        label = _PERIOD_LABEL.search(line) if len(line) < 120 else None
        if not label or _NOT_MAIN.search(line):
            continue
        said = line[label.start():]
        end = dates.period_end(said, start)
        if end is None and len(line) < 16 and index + 1 < len(lines):
            said = lines[index + 1]
            end = dates.period_end(said, start)
        if end and (not start or end >= start):
            (sure if begin and dates.period_start(said) == begin else unsure).add(end)
    return sorted(sure), sorted(unsure)


def true_deadline(text: str, start: str | None, listed: str | None) -> tuple[str | None, str, bool]:
    """(마감일, 안내, 확인 필요). 게시판 칸에는 행사 전체 기간이 적힌 경우가 있어 본문과 견준다.

    시작일까지 같은 접수기간이 본문에 있으면 본문의 끝 날짜를 따른다. 시작일이 다르거나
    없으면 연장된 공고일 수 있으므로 칸의 값을 두고 확인 표시만 붙인다.
    """
    sure, unsure = body_periods(text, start)
    ends = [end for end in sure if not listed or end <= listed]
    if not ends or ends == [listed]:                   # 게시판 칸 자체도 본문에 함께 읽힌다
        return listed, "", bool(listed and any(end < listed for end in unsure))
    if len(ends) == 1:
        return ends[0], "", False
    today = dates.today_kst().isoformat()
    coming = [end for end in ends if end >= today]
    return (coming[0] if coming else listed), "부문이나 차수마다 마감이 달라요. 가장 빠른 날짜로 표시했어요.", False


_BODY_PRIZE = re.compile(r"총\s*상금\s*(?:은|규모)?\s*[:：]?\s*((?:[\d,.]+\s*(?:억|천만|만)\s*)+원)(?!\s*(?:이하|이상|미만|~))")


def body_prize(text: str) -> int | None:
    match = _BODY_PRIZE.search(text or "")
    return parse_won(match.group(1)) if match else None


def who_type(target: str) -> str:
    """참가 범위. 제목은 보지 않는다 — 제목의 도시 이름은 개최지인 경우가 많다."""
    text = (target or "").strip()
    if not text or re.search(r"제한\s*없음|누구나|일반인", text):
        return "전국민"
    if re.search("|".join(_REGIONS) + r"|도민|시민|군민|구민|재학생에 한", text) and "전국" not in text:
        return "지역·소속한정"
    if re.search(r"청소년|어린이|초등|중학|고등", text):
        return "청소년·어린이"
    if "대학" in text:
        return "대학생"
    return "전국민"


# 사진·그림 공모전 본문의 'AI'는 대개 "AI 생성물은 받지 않는다"는 뜻이다.
# 다만 "AI 사용 내역을 거짓으로 적으면 제외" 는 금지가 아니라 표기 규정이므로,
# AI 와 금지어 사이에 내역 · 여부 · 표기 같은 말이 끼면 금지로 보지 않는다.
_BAN_WORD = r"(?:불가|금지|제외|불허|실격|무효|받지\s*않|인정하지\s*않|사용할\s*수\s*없)"
_NO_DISCLOSURE = r"(?:(?!내역|여부|표기|명시|고지|출처|사실)[^.\n])"
_AI_BANNED = re.compile(
    r"(?:생성형\s*)?" + _AI + r"\s*(?:사용|활용)?\s*" + _BAN_WORD
    + r"|(?:생성형\s*)?" + _AI + r"(?:를|로|으로|가|에\s*의해)?\s*(?:활용|사용|생성|제작|작성|창작|만든|만들)"
    + _NO_DISCLOSURE + r"{0,22}?" + _BAN_WORD
    + r"|" + _AI + r"\s*(?:생성물|제작물|창작물|생성\s*이미지|생성\s*작품)" + _NO_DISCLOSURE + r"{0,22}?" + _BAN_WORD)
# AI 로 만든 작품을 따로 받는다는 분명한 표시
_AI_TRACK = re.compile(
    _AI + r"\s*(?:생성\s*|활용\s*|창작\s*)?(?:이미지\s*|영상\s*|영화\s*|음악\s*|게임\s*|콘텐츠\s*|작품\s*)?"
    r"(?:부문|분야|트랙|세션|특별상)")
# AI 전용 공모전은 아니지만 AI 로 만든 작품도 받는다고 밝힌 경우.
# 'AI 활용 가능 여부를 적어 주세요' 는 허용이 아니라 표기 요구다.
_WORK = r"(?:영상|이미지|작품|콘텐츠|결과물)"
_OK = r"(?:가능|허용|환영|인정)(?!\s*여부)"
_AI_WELCOME = re.compile(
    r"(?:생성형\s*)?" + _AI + r"\s*(?:도구|툴|기술|프로그램|서비스)?(?:를|을)?\s*(?:자유롭게\s*)?"
    r"(?:활용|사용|생성|제작)\s*(?:모두\s*|도\s*)?(?:" + _OK + r"|할\s*수\s*있)"
    r"|" + _AI + r"(?:로|를\s*(?:활용|이용)(?:해|하여))\s*(?:만든|제작한|생성한)\s*" + _WORK + r"[^.\n]{0,14}" + _OK
    + r"|" + _AI + r"(?:를|을)?\s*(?:활용|사용)한\s*" + _WORK + r"[^.\n]{0,14}" + _OK
    + r"|" + _AI + r"\s*(?:활용|사용)\s*(?:여부\s*)?(?:무관|제한\s*없)")
# 'PSD, AI' · 'AI 파일' 은 일러스트레이터 확장자다.
_AI_FILE = re.compile(r"(?:PSD|EPS|PDF)\s*[,·/]\s*AI|AI\s*[,·/]\s*(?:PSD|EPS|PDF)|AI\s*(?:원본|파일|형식)|\.ai\b",
                      re.I)
_AI_MENTION = re.compile(r"생성형|인공지능|" + _AI)


def ai_contest(text: str) -> tuple[bool, str]:
    """본문으로 AI 공모전인지 판정한다. (판정, 사유)"""
    if not text:
        return True, ""
    if _AI_TRACK.search(text):
        return True, "AI 부문 있음"
    if _AI_BANNED.search(text):
        return False, "AI 생성물 응모 금지"
    if not _AI_MENTION.search(_AI_FILE.sub(" ", text)):
        return False, "AI 언급이 파일 형식뿐"
    return True, ""


def has_ai_track(text: str) -> bool:
    return bool(_AI_TRACK.search(text or ""))


AI_WELCOME_TAG = "AI 활용 가능"                       # 화면 배지 · 검색어로 쓰인다


def ai_welcome(text: str) -> bool:
    """본문이 'AI 로 만든 작품도 받는다'고 밝히는가.

    금지 문구가 함께 있거나, '보조 수단으로만' 허용하는 문장은 받는 것으로 보지 않는다.
    """
    text = text or ""
    if _AI_BANNED.search(text):
        return False
    for match in _AI_WELCOME.finditer(text):
        start = text.rfind("\n", 0, match.start()) + 1
        end = text.find("\n", match.end())
        if "보조" not in text[start:len(text) if end < 0 else end]:
            return True
    return False



# ── 해외 ─────────────────────────────────────────────────────────────

_TO_USD = {"$": 1.0, "€": 1.08, "£": 1.27, "₩": 1 / 1380, "₹": 0.0118, "¥": 0.0066, "元": 0.14}
_CODES = {"KRW": "₩", "JPY": "¥", "CNY": "元", "RMB": "元", "INR": "₹", "EUR": "€", "GBP": "£", "USD": "$"}          # 달러 환산 참고값
_MONEY = re.compile(r"(?:US)?([$€£₩₹¥元])\s?(\d[\d,]*(?:\.\d+)?)\s*(million|[MK]\b)?", re.I)
_UNIT = {"million": 1_000_000, "m": 1_000_000, "k": 1_000}
_PRIZE_WORD = re.compile(r"prize|cash|award|purse|pool|grant|fund|contest|competition|winn|bounty", re.I)
_FEE_BEFORE = re.compile(r"fee|entry|entries|submission|ticket|budget|early\s?bird|as low as", re.I)
_FEE_AFTER = re.compile(r"^[\s\-–+]*(?:\d+\s*)?[)\s]*(?:tier|entry|fee|per (?:work|film|entry|submission)|via|early\s?bird|film\b)|"
                        r"^.{0,16}(?:tier|member)", re.I)
_CREDIT_AFTER = re.compile(r"^\+?\s*(?:in|of|worth of)?\s*(?:[A-Z][\w.]*\s+){0,2}(credits?|comput\w+)", re.S)
_INKIND_AFTER = re.compile(r"^\+?\s*(?:in|of|worth of)?\s*(?:[A-Z][\w.]*\s+){0,2}(?:promotional|partner|subscription|software|tools)", re.S)
_ROUGH = re.compile(r"not yet (?:published|announced)|valued at|credits?|in-kind|\beach\b", re.I)
MIN_PRIZE_USD = 100


def prize_usd(text: str) -> dict:
    """설명문에서 상금을 뽑는다. {cash, credit, rough}

    설명문에는 참가비 · 제작비 · 크레딧 금액이 상금과 섞여 나온다. 그래서
    상금을 말하는 문장 안에 있고, 바로 옆에 참가비를 뜻하는 말이 없는 금액만
    현금으로 받는다. 크레딧은 따로 센다. rough 는 금액이 대략값이라는 뜻이다.
    """
    cash = credit = 0.0
    rough = False
    for sentence in re.split(r"(?<=[.!?;])\s+", text or ""):
        if not _PRIZE_WORD.search(sentence):
            continue
        for match in _MONEY.finditer(sentence):
            amount = float(match.group(2).replace(",", "")) * _UNIT.get((match.group(3) or "").lower(), 1)
            amount *= _TO_USD[match.group(1)]
            before = sentence[max(0, match.start() - 32):match.start()]
            after = sentence[match.end():match.end() + 40]
            if _CREDIT_AFTER.match(after):
                credit = max(credit, amount)
            elif _INKIND_AFTER.match(after) or _FEE_BEFORE.search(before) or _FEE_AFTER.search(after):
                continue
            elif amount >= MIN_PRIZE_USD:
                if amount > cash:
                    cash, rough = amount, bool(_ROUGH.search(sentence))
    if re.search(r"not yet (?:published|announced)", text or "", re.I):
        rough = True
    return {"cash": int(cash) or None, "credit": int(credit) or None, "rough": rough}


def prize_box(text: str) -> dict:
    """대회 소개의 'Prize' 칸. {cash, credit, kind}  kind: '' · grant · top · unknown

    칸 안의 금액은 모두 상금이므로 총액('total' · 'pool')을 먼저 찾고, 없으면 맨 앞 금액을 쓴다.
    지난 회차 금액이나 작품마다 다르게 주는 제작지원금은 상금으로 세지 않는다.
    """
    text = re.sub(r"\s+", " ", text or "")
    text = re.sub(r"\b(KRW|JPY|CNY|RMB|INR|EUR|GBP|USD)\s?(?=\d)", lambda m: _CODES[m.group(1)], text)
    if re.search(r"not (?:yet )?(?:been )?(?:published|announced)|prior \(|previous edition|last edition|20\d\d edition", text, re.I):
        return {"cash": None, "credit": None, "kind": "unknown"}
    cash: list[tuple[int, bool]] = []
    credit = 0
    for match in _MONEY.finditer(text):
        amount = float(match.group(2).replace(",", "")) * _UNIT.get((match.group(3) or "").lower(), 1)
        amount = int(round(amount * _TO_USD[match.group(1)]))
        after = text[match.end():match.end() + 40]
        if _CREDIT_AFTER.match(after):
            credit = max(credit, amount)
        elif amount >= MIN_PRIZE_USD and not _INKIND_AFTER.match(after):
            whole = re.match(r"\+?\s*(?:in\s+)?(?:total|(?:cash\s+)?prize pool|prize fund)", after, re.I) \
                or re.search(r"(?:total|pool)[^$€£₩₹¥]{0,14}$", text[:match.start()], re.I)
            cash.append((amount, bool(whole)))
    if re.search(r"per (?:project|film)|production (?:grant|fund)", text[:120], re.I):
        return {"cash": None, "credit": credit or None, "kind": "grant"}
    if not cash:
        none = re.search(r"no cash(?!(?:\s+\w+){0,4}\s+(?:published|stated|listed|announced|specified|disclosed|unless))", text, re.I)
        return {"cash": 0 if none else None, "credit": credit or None, "kind": "" if none or credit else "unknown"}
    lead = re.match(r"[^$€£₩₹¥]*[$€£₩₹¥]\s?[\d,.]+[^$€£₩₹¥]{0,40}\b(?:top|grand|best|first|1st)\b", text, re.I) and len(cash) > 1
    total = next((amount for amount, whole in cash if whole), None)
    return {"cash": total or cash[0][0], "credit": credit or None, "kind": "" if total or not lead else "top"}


def global_who(text: str) -> tuple[str, str]:
    """'Who can enter' 칸 → (설명, 참가 범위). 원문은 옮겨 싣지 않는다."""
    text = text or ""
    if re.search(r"open only to|residents? of|residing in|citizens of|creators (?:from|in) (?!any|all|countr)|built specifically for", text, re.I) \
            and not re.search(r"world-?wide|globally|any (?:country|nationality)|all nationalit", text, re.I):
        return "나라나 지역 제한이 있어요. 공고에서 확인하세요", "지역 제한"
    if re.search(r"world-?wide|globally|international|any (?:country|nationality)|all nationalit|open to all", text, re.I):
        return "전 세계 누구나 (나이 조건은 공고에서 확인)", "전세계 누구나"
    return "공고에서 확인", "공고 확인"


# 결과물이 이미지·영상인 대회를 가리키는 낱말
_CREATIVE = re.compile(
    r"film|movie|cinema|video|footage|reel|animat|vfx|trailer|documentar|storytell|"
    r"screenplay|narrative|image|photo|\bart\b|artwork|illustrat|design|poster|comic|"
    r"webtoon|character|creative|creator|advert|\bads?\b|commercial|avatar|"
    r"영상|영화|이미지|아트|일러스트|디자인|애니|광고|사진|웹툰|캐릭터", re.I)
# 해커톤 목록에서는 'design' · 'creative' 가 소프트웨어 분류로도 쓰여 더 좁게 본다.
_CREATIVE_STRICT = re.compile(
    r"film|movie|cinema|video|footage|reel|animat|vfx|music video|trailer|documentar|"
    r"storytell|screenplay|photo|artwork|illustrat|poster|comic|webtoon|"
    r"영상|영화|이미지|아트|일러스트|애니|사진|웹툰", re.I)


def is_creative(text: str, strict: bool = False) -> bool:
    return bool((_CREATIVE_STRICT if strict else _CREATIVE).search(text or ""))


def global_category(title: str) -> str:
    """분야. 제목만 본다 — 설명문은 '뮤직비디오 부문도 있다'는 식의 말이 많아 오판한다."""
    lowered = (title or "").lower()
    if re.search(r"music[\s-]?video|\bmv\b", lowered):
        return "음악·MV"
    if re.search(r"film (?:festival|award|competition)|cinema", lowered):
        return "AI 필름"
    if re.search(r"\bads?\b|advert|commercial|\bbrand", lowered):
        return "AI 광고"
    if re.search(r"\bimage|photo|\bstill|\bart\b|illustrat", lowered):
        return "이미지·아트"
    if re.search(r"hackathon|developer|\bapp\b|\bcode", lowered):
        return "앱·개발"
    return "AI 필름"


# ── 해외 주최 등급 ───────────────────────────────────────────────────
# 이름만 보고 틀림없이 알 수 있는 곳만 올린다. 유명 영화제의 지명을 빌려 쓴 신생
# 영화제가 많고('… in Cannes'), 흔한 단어와 겹치는 상표도 있어서('Big Apple Film
# Festival', 'Meta Cinema Fest') 지명과 일반 명사는 넣지 않는다.
_ORG_TOP = re.compile(
    r"\b(runway|openai|google|deepmind|youtube|adobe|kling|kuaishou|luma ?(ai|labs)|pika|bytedance|tiktok|"
    r"capcut|seedance|midjourney|nvidia|microsoft|aws|netflix|disney|sony|tribeca|sundance|sxsw)\b", re.I)
_ORG_MAJOR = re.compile(
    r"\b(elevenlabs|higgsfield|magnific|freepik|leonardo\.? ?ai|krea|minimax|hailuo|vidu|alibaba|tencent|"
    r"hunyuan|stability ai|synthesia|heygen|suno|udio|civitai|hugging ?face|kadokawa|unesco|one club|"
    r"samsung|hyundai|expo city dubai|1 billion followers)\b", re.I)
_ORG_MAJOR_EXACT = re.compile(r"\b(UN|ITU)\b")        # 대소문자를 가린다 ('un festival' 은 아니다)


def org_tier(*names: str) -> str:
    """주최·대회 이름으로 등급을 정한다: top · major · mid(알 수 없음)."""
    text = " ".join(name for name in names if name)
    if _ORG_TOP.search(text):
        return "top"
    if _ORG_MAJOR.search(text) or _ORG_MAJOR_EXACT.search(text):
        return "major"
    return "mid"


# ── 공고 문장 그대로 옮기기 ──────────────────────────────────────────
# 권리와 시상 방식은 잘못 줄이면 뜻이 달라진다. 판단하지 않고 공고의 문장을 그대로 보여준다.

_WORK = r"(?:출품작|수상작|후보작|본선작|응모작|당선작|입상작|제출물|창작물|결과물|작품|곡)"
_OWNER = re.compile(
    r"(?:저작권|저작재산권|소유권|지식\s*재산권?|지적\s*재산권?|이용\s*권한|사용권|권리\s*지분|" + _WORK + r")[^.]{0,80}?"
    r"(?:에게\s*(?:남|있)|에\s*있|귀속|양도|이전|보유|소유하|소유합|갖|가집|비독점|독점|지분은[^.]*협의)")
# 넘겨준다는 조항과 다른 곳에 못 올린다는 조항은 가장 중요하므로 아래의 제외 낱말보다 먼저 본다.
_TRANSFER = re.compile(r"(?:저작권|저작재산권|소유권|지식\s*재산권|모든\s*권리)[^.]{0,60}?(?:귀속|양도)")
_NOT_TRANSFER = re.compile(r"침해|도용|브랜드\s*자산|투자|신탁|적법")
_ONLY_HERE = re.compile(_WORK + r"[^\n]{0,80}?에서만\s*(?:운영|공개|게시|서비스|연재)")
_PROVISO = re.compile(r"(?:단|다만|그러나|하지만)[\s,]")
_USE = re.compile(
    r"(?:출품작|수상작|후보작|본선작|응모작|당선작|입상작|제출물|(?:제출|응모|출품|수상)한?\s*(?:작품|곡|영상|캐릭터|이미지|사진|음원|포스터|디자인|아이디어|시나리오)|일반\s*작품)[^.]{0,80}?(?:홍보|광고|SNS|전시|활용|게시|공개|상영|이용\s*조건)[^.]{0,40}?"
    r"(?:수\s*있|됩니다|합니다|협의|정합니다|동의)")
# 남의 권리를 침해하지 말라는 규정, 제출 방법, 주최 측이 준 자료에 관한 문장은 작품의 권리 조건이 아니다.
_NOT_RIGHTS = re.compile(
    r"침해|도용|위반|브랜드\s*자산|투자|신탁|저작권협회|검토|확보|책임은[^.]{0,20}에게\s*있|접수는|발표\s*[:：]|\d+일\s*홈페이지에|취소|심사\s*(?:대상에서\s*)?제외|"
    r"해야\s*합|하여야|업로드|URL|요청|투표|공개된|공개되지\s*않은|않은\s*작품|있는\s*(?:작품|경우)|적법|자유롭게")
_SENTENCE = re.compile(r"(?<=[가-힣]\.)\s+|\s+\|\s+")
_BULLET = re.compile(r"^[\s\-–•·※▶■●○*]+")


def _rights_rank(sentence: str) -> int | None:
    """0 = 권리가 누구 것인지, 1 = 어디에 쓰이는지, None = 관계없는 문장"""
    if _ONLY_HERE.search(sentence) or (_TRANSFER.search(sentence) and not _NOT_TRANSFER.search(sentence)):
        return 0
    if _NOT_RIGHTS.search(sentence):
        return None
    return 0 if _OWNER.search(sentence) else 1 if _USE.search(sentence) else None


def _quote(sentences: list[str], limit: int) -> str:
    """앞에서부터 문장 단위로 담는다. 뒤 문장이 넘치면 뺀다."""
    text = sentences[0]
    for sentence in sentences[1:]:
        if len(text) + len(sentence) + 1 > limit:
            break
        text += " " + sentence
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def rights_quotes(lines: list[str]) -> list[str]:
    """상을 타면 작품의 권리와 쓰임이 어떻게 되는지 적힌 문장 (최대 4개, 공고 순서대로).

    유리한 문장만 보이고 단서가 빠지면 정반대로 읽힌다. 바로 뒤 문장과, 다음 줄의 '단, …' 도 함께 옮긴다.
    """
    lines = [_BULLET.sub("", line) for line in lines]
    found: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        if index and _PROVISO.match(line) and found and found[-1][1] == index - 1:
            rank, _, text = found[-1]
            found[-1] = (rank, index, f"{text} {line}")
            continue
        sentences = _SENTENCE.split(line)
        for n, sentence in enumerate(sentences):
            rank = _rights_rank(sentence)
            if rank is not None:
                found.append((rank, index, _quote(sentences[n:n + 2], 240)))
                break
    best = sorted(sorted(found)[:4], key=lambda item: item[1])
    return list(dict.fromkeys(text for _, _, text in best))


_NONCASH = r"(?:상품권|기프트\s*카드|기프티콘|크레딧|이용권|구독권|플랜|숙박권|상당의\s*상품)"
_MIXED = re.compile(
    r"(?:총\s*상금|시상\s*(?:규모|금액|금))[^+]*?" + _NONCASH + r"[^+]{0,20}?(?:포함|지급|구성|대체)"
    r"|현금\s*[\d,]+\s*(?:만|천만|억)?\s*원[^.]{0,30}?" + _NONCASH + r"[^.]*?구성"
    r"|총\s*상금[^+]*?전액\s*[^)]{0,10}" + _NONCASH)
_NOT_MIXED = re.compile(r"아님|아닙니다|않|제외|전액\s*현금")
_WORTH = re.compile(r"총\s*(?:상금\s*)?[\d,]+\s*(?:만|천만|억)?\s*원\s*(?:상당|규모)")
_PRIZE_ROW = re.compile(r"(?:상|\d+\s*명)[^:]{0,12}[:：)\-–]")
_EXTRA_GIFT = re.compile(r"별도|추가로|이\s*외|원\s*외|참가상|참여상|추첨|전원|및\s*" + _NONCASH)


def mixed_prize(lines: list[str]) -> str:
    """총상금에 상품권 · 이용권이 섞여 있다고 적힌 문장. 총상금과 따로 주는 경품은 해당하지 않는다."""
    lines = [line for line in lines if not _NOT_MIXED.search(line)]
    hit = next((line for line in lines if _MIXED.search(line) and not _EXTRA_GIFT.search(line)), None)
    if hit is None and any(_WORTH.search(line) for line in lines):
        # '총상금 200만원 상당'이라고만 적은 공고는 시상 내역의 상품권까지 합친 금액이다.
        hit = next((line for line in lines if re.search(_NONCASH, line) and _PRIZE_ROW.search(line)), None)
    if hit:
        return _quote(_SENTENCE.split(_BULLET.sub("", hit)), 160)
    return ""
