"""수집한 글에서 분류값과 금액을 뽑는 규칙 모음.

화면의 필터와 점수는 여기서 정한 분류값(hostType, cat, whoType …)에 기대므로
값의 철자를 바꾸면 assets/page-*.js 의 배점표도 함께 고쳐야 한다.
"""
from __future__ import annotations

import re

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


_KR_CATEGORIES = (
    ("해커톤·개발", re.compile(r"해커톤|hackathon|게임잼|개발|앱|어플|소프트웨어|임베디드|에이전트|(?<![A-Za-z])SW(?![A-Za-z])", re.I)),
    ("AI영상·콘텐츠", re.compile(r"영상|UCC|숏폼|영화|필름|드라마|예고편|애니|모션|뮤직비디오|미디어아트|광고제|"
                             r"음악|음원|작곡|노래|캐롤|CM송")),
    ("AI 이미지·아트", re.compile(r"이미지|그림|일러스트|삽화|캐릭터|포스터|아트|웹툰|만화|사진|디자인|이모티콘|굿즈|로고|드로잉")),
    ("아이디어·기획", re.compile(r"아이디어|기획|제안|정책")),
    ("데이터·알고리즘", re.compile(r"경진대회|알고리즘|데이터|분석|예측|챌린지|모델|올림피아드")),
    ("AI영상·콘텐츠", re.compile(r"콘텐츠|광고|예술|마케팅")),
)


def _kr_category(text: str) -> str | None:
    return next((name for name, pattern in _KR_CATEGORIES if pattern.search(text or "")), None)


def kr_category(title: str, field: str = "") -> str:
    """분야. 제목으로 먼저 정하고, 제목에 단서가 없을 때만 공고의 분류 항목을 본다.

    규칙의 순서가 우선순위다. 영상 표현이 함께 있으면 결과물이 영상이므로 이미지보다
    앞에 두고, '아이디어 경진대회' 는 알고리즘 대회가 아니므로 아이디어를 앞에 둔다.
    """
    return _kr_category(title) or _kr_category(field) or "아이디어·기획"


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

_TO_USD = {"$": 1.0, "€": 1.08, "£": 1.27}          # 달러 환산 참고값
_MONEY = re.compile(r"(?:US)?([$€£])\s?(\d[\d,]*(?:\.\d+)?)\s*(million|[MK]\b)?", re.I)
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
