"""자동 수집 결과에 사람 보정을 얹어 화면용 번들(data/*.js)을 만든다.

단계의 순서가 곧 규칙이다 (build 참고).
  (실패한 소스는 직전 수집분으로 메움) → 병합 → 중복 통합 → 보정값 덮어쓰기
  → 만료 제거 → 건수 확인 → 기록
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import escape
from difflib import SequenceMatcher
from urllib.parse import urlsplit
from pathlib import Path

from . import classify, net
from .sources import CREATIVE_ONLY

ROOT = Path(__file__).resolve().parents[2]

GUARD_RATIO = 0.5        # 최종 건수가 직전의 이 비율 밑이면 소스가 깨진 것으로 보고 쓰지 않는다
STALE_DAYS = 45          # 마감일 없는 단발 대회를 목록에 두는 최대 기간
STATE_KEEP_DAYS = 180    # 목록에서 사라진 항목의 기록을 보관하는 기간
ALERT_AFTER_FAILS = 2    # 소스가 이만큼 연달아 실패하면 사람에게 알린다 (한 번은 일시 장애로 본다)
SHRINK_MIN = 8           # 소스별 급감 검사는 직전 건수가 이만큼은 될 때만 한다
EMPTY = (None, "", [], {})
KRW_PER_USD = 1380       # 참고 환율. classify._TO_USD · assets/page-global.js 와 같은 값
# 중복을 합칠 때 버려지는 쪽에서 가져오지 않는 필드. verify 가 비어 있다는 것은
# '확인할 것이 없다'는 뜻이지 빈 칸이 아니므로, 덜 믿을 만한 쪽의 경고로 채우면 안 된다.
PRIZE_RANGE = ("prizeMin", "prizeMax", "prizeApprox")
KEEP_OWN = ("id", "title", "source", "verify", "deadlineAlt", "alsoFrom", "alsoIds", "checkedAt", "firstSeen")

# 같은 대회가 여러 소스에 있을 때 어느 쪽을 남길지 정하는 신뢰 순위
SOURCE_RANK = {
    "manual": 100,           # 사람이 확인한 값이 항상 이긴다
    "linkareer": 30,
    "wevity": 22,            # 날짜는 정확하지만 상금은 대개 구간으로만 적혀 있다
    "aifilmcontests": 20,
    "devpost": 20,
    "contestkorea": 18,
    "cine21": 16,
    "aifactory": 10,
}


@dataclass(frozen=True)
class Page:
    key: str                 # 'kr' | 'global'
    label: str
    var: str                 # 브라우저 전역 변수 이름
    bundle: str              # data/ 안의 출력 파일
    manual: str              # data/ 안의 사람 보정 파일
    html: str                # 번들을 읽는 HTML
    grace_days: int          # 마감일이 지난 뒤 며칠 더 둘지
    creative_only: bool      # 영상·이미지 창작 대회만 남길지


PAGES = {
    "kr": Page("kr", "국내", "KR_DATA", "kr.js", "manual.kr.json", "index.html", 0, False),
    # 해외 마감은 현지 시간대 기준이라 한국 날짜로는 하루 더 열려 있는 경우가 많다.
    "global": Page("global", "해외", "GLOBAL_DATA", "global.js", "manual.global.json", "global.html", 1, True),
}


# ── 읽기 ─────────────────────────────────────────────────────────────

def normalize(title: str) -> str:
    """제목 비교용. 공백 · 기호 · 대소문자 차이를 없앤다."""
    return re.sub(r"[^0-9a-z가-힣]", "", (title or "").lower())


def load_manual(path: Path) -> dict:
    """사람 보정 파일. 형식이 틀리면 조용히 넘어가지 않고 멈춘다."""
    manual = {"overrides": {}, "extra": [], "block": []}
    if not path.exists():
        print(f"  · {path.name} 없음 — 보정 없이 진행")
        return manual
    try:
        manual.update(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as error:
        raise SystemExit(f"{path.name} 의 JSON 형식이 잘못되었습니다: {error}") from error
    if not isinstance(manual["overrides"], dict) or not isinstance(manual["extra"], list) \
            or not isinstance(manual["block"], list):
        raise SystemExit(f"{path.name}: overrides 는 객체, extra 와 block 은 배열이어야 합니다")
    for index, record in enumerate(manual["extra"]):
        if not isinstance(record, dict) or not record.get("id") or not record.get("title"):
            raise SystemExit(f"{path.name}: extra[{index}] 에 id 와 title 이 필요합니다")
    return manual


def read_bundle(path: Path) -> dict | None:
    """직전에 만든 번들을 되읽는다 (건수 비교와 --manual-only 에 쓴다)."""
    if not path.exists():
        return None
    match = re.search(r"=\s*(\{.*\})\s*;?\s*$", path.read_text(encoding="utf-8"), re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def _read_state_file(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def load_state(path: Path) -> dict:
    """항목별 기록 {id: {firstSeen, lastSeen, checkedAt?}}."""
    records = _read_state_file(path).get("records", {})
    return records if isinstance(records, dict) else {}


def load_health(path: Path) -> dict:
    """소스별 상태 {이름: {fails, lastOk}} 와 기록을 시작한 날."""
    payload = _read_state_file(path)
    sources = payload.get("sources")
    return {"sources": sources if isinstance(sources, dict) else {},
            "trackedSince": payload.get("trackedSince")}


def note_health(health: dict, ran: set[str], failed: set[str], today: str) -> list[str]:
    """이번 실행 결과를 적고, 연달아 실패해서 알려야 할 소스 이름을 돌려준다."""
    health.setdefault("trackedSince", None)
    if not health["trackedSince"]:
        health["trackedSince"] = today
    for name in sorted(ran):
        entry = health["sources"].setdefault(name, {"fails": 0, "lastOk": None})
        if name in failed:
            entry["fails"] = int(entry.get("fails") or 0) + 1
        else:
            entry["fails"] = 0
            entry["lastOk"] = today
    return [name for name in sorted(ran) if health["sources"][name]["fails"] >= ALERT_AFTER_FAILS]


# ── 병합 · 중복 통합 ─────────────────────────────────────────────────

def merge(auto: list[dict], manual: dict) -> list[dict]:
    """block 을 빼고, extra 가 이미 다루는 대회는 자동 수집분을 버린 뒤 extra 를 더한다."""
    blocked = set(manual["block"]) | {normalize(str(b)) for b in manual["block"]}
    manual_ids = {record["id"] for record in manual["extra"]}
    manual_titles = {normalize(record["title"]) for record in manual["extra"]}

    def is_blocked(record: dict) -> bool:
        return record["id"] in blocked or normalize(record.get("title", "")) in blocked

    merged = []
    for record in auto:
        title = normalize(record.get("title", ""))
        if is_blocked(record) or record["id"] in manual_ids or title in manual_titles:
            continue
        merged.append(record)
    for record in manual["extra"]:
        if not is_blocked(record):
            merged.append({**record, "source": record.get("source", "manual")})
    return merged


# 여러 대회가 함께 쓰는 주소 (모음 사이트 · SNS · 설문 · 단축 주소). 주소가 같아도 같은 대회라는 근거가 못 된다.
SHARED_SITES = ("linkareer.com", "wevity.com", "aifactory.space", "devpost.com", "dacon.io", "instagram.com",
                "facebook.com", "youtube.com", "naver.com", "naver.me", "kakao.com", "google.com", "forms.gle",
                "notion.site", "notion.so", "tistory.com", "github.io", "bit.ly", "vo.la", "me2.do", "buly.kr",
                "contestkorea.com", "cine21.com", "festhome.com", "filmfreeway.com", "aifilmcontests.com", "tinyurl.com")
# 해외 모음 사이트에서 국내 목록으로 옮겨 온 레코드의 출처 (held_in_korea)
ABROAD = {"aifilmcontests", "devpost"}


HANGUL = re.compile("[가-힣]")


def words(title: str) -> set[str]:
    """제목의 낱말 묶음 (순서 무시). 괄호 속 덧붙임 '(내용 수정)' · '(총상금 800만원)' 은 뺀다."""
    return set(re.findall(r"[0-9a-z가-힣]+", re.sub(r"\([^)]*\)", " ", (title or "").lower())))


def site(record: dict) -> str:
    """대회 공식 홈페이지의 도메인. 여러 대회가 함께 쓰는 주소면 빈 문자열."""
    if record.get("url") == record.get("listing"):     # 홈페이지를 몰라 모음 사이트의 공고 주소를 넣은 경우
        return ""
    host = urlsplit(record.get("url") or "").netloc.lower().removeprefix("www.")
    return "" if host.endswith(SHARED_SITES) else host


def page_of(record: dict) -> str:
    """공식 홈페이지에서 이 대회만의 쪽 주소 (첫 화면이면 빈 문자열)."""
    parts = urlsplit(record.get("url") or "")
    path = parts.path.rstrip("/")
    # 관공서 게시판은 '…Article.do?nttId=1' 처럼 물음표 뒤로 글을 가른다. 광고 추적값만 뺀다.
    query = "&".join(sorted(q for q in parts.query.split("&") if q and not re.match(r"utm|fbclid|gclid|src=|ref=", q)))
    return f"{site(record)}{path}?{query}" if site(record) and len(path) > 4 else ""


# 어느 공모전 제목에나 나오는 말. 이것만 겹쳐서는 같은 대회라는 근거가 못 된다.
_COMMON = re.compile(r"\d+|ai|the|of|제\d+회|.*(?:공모전?|경진대회|콘테스트|챌린지|어워즈|영상|해커톤|영화제|awards?|contest|festival|challenge|film|video)|콘텐츠|생성형|창작|숏폼|제작|활용|작품|이미지|사진|포스터|음악|디자인|아이디어|대학생|청소년|출품|공모|대회|전국|전국민|국제|2\d{3}년?")


def quality(record: dict) -> int:
    """정보가 충실한 정도. 중복일 때 높은 쪽을 남긴다."""
    points = SOURCE_RANK.get(record.get("source", ""), 0)
    if record.get("prizeTotal") is not None or record.get("cash"):
        points += 15 if record.get("prizeApprox") else 40
    points += 5 if record.get("start") else 0
    points += 5 if record.get("deadline") else 0
    return points - 5 * len(record.get("verify") or [])


_KINDS = re.compile(r"영상|숏폼|영화|사진|포스터|음악|작곡|웹툰|창업|논문|아이디어|이미지|디자인|에세이|수필|소설|슬로건|네이밍|게임|캐릭터|코딩|해커톤")


def other_kind(a: str, b: str) -> bool:
    """제목에 적힌 결과물이 서로 다른가 ('서울 청년 AI 영상 공모전' · '서울 청년 창업 경진대회')."""
    ka, kb = ({"영상" if k in ("숏폼", "영화") else k for k in _KINDS.findall(t or "")} for t in (a, b))
    return bool(ka and kb and not ka & kb)


def same_contest(a: dict, b: dict) -> bool:
    """두 레코드가 같은 대회인가.

    제목이 같으면 같다. 한쪽 제목이 다른 쪽에 들어 있으면('NHN 해커톤' ⊂
    '[NHN] 해커톤 (2026)') 마감일이 3일 안쪽일 때 같다고 본다. 표기만 조금
    다른 제목은 마감일이 똑같고, 숫자가 같고, 아주 비슷할 때만 같다고 본다.
    낱말 순서만 다른 제목도 마감일이 똑같으면 같다고 본다.
    """
    ta, tb = (normalize(re.sub(r"\[\s*track\s*\d+\s*\]", "", r.get("title", ""), flags=re.I)) for r in (a, b))
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    if len(ta) < 8 or len(tb) < 8:
        return False
    if other_kind(a["title"], b["title"]):
        return False
    ra, rb = (set(re.findall("|".join(classify._REGIONS), r["title"])) for r in (a, b))
    if ra and rb and not ra & rb:                      # '서울시 AI 영상 …' · '부산시 AI 영상 …'
        return False
    da, db = a.get("deadline"), b.get("deadline")
    short = a["title"] if len(ta) <= len(tb) else b["title"]
    named = any(not _COMMON.fullmatch(w) for w in words(re.sub(r"[()\[\]]", " ", short)))
    # 'AI 콘텐츠 공모전' 처럼 흔한 말뿐인 제목은 어느 제목에나 들어 있다. 주최나 홈페이지까지 같아야 한다.
    if (ta in tb or tb in ta) and (named or (a.get("host") and a.get("host") == b.get("host")) or (site(a) and site(a) == site(b))):
        if not da or not db:
            return True
        try:
            return abs((date.fromisoformat(da) - date.fromisoformat(db)).days) <= 3
        except ValueError:
            return True
    if not da or da != db:
        return False
    if site(a) and site(a) == site(b) and bool(HANGUL.search(ta)) != bool(HANGUL.search(tb)):
        return True                                    # 한쪽은 한글, 한쪽은 영어 이름으로 올라온 같은 대회
    own = {w for w in words(re.sub(r"[()]", " ", a["title"])) & words(re.sub(r"[()]", " ", b["title"])) if not _COMMON.fullmatch(w)}
    # 흔한 말을 뺀 고유한 낱말이 한쪽에 다 들어 있다: '왕건카레 AI 숏폼 공모' · '[왕건카레] 전국 AI 숏폼 공모전'
    ua, ub = ({w for w in words(r["title"]) if not _COMMON.fullmatch(w)} for r in (a, b))
    na, nb = (set(re.findall(r"\d+", " ".join(words(r["title"])))) for r in (a, b))      # '시즌 1' · '시즌 2' 는 다른 대회다
    unique = ua == ub and any(len(w) >= 3 and not re.match("|".join(classify._REGIONS), w) for w in ua)     # 이름 하나뿐이면 지명은 안 된다
    if (len(ua & ub) >= 2 or unique) and (na <= nb or nb <= na) and (ua <= ub or ub <= ua) and len(ua & ub) / len(ua | ub) >= 0.6 \
            and not re.search(r"부문|트랙", a["title"] + b["title"]):
        return True
    if own and (na <= nb or nb <= na) and page_of(a) and page_of(a) == page_of(b):
        return True                                    # 공고 쪽 주소와 고유한 이름이 같다: '도보고 드라마 어워즈' · 'Dobogo … (도보고 …)'
    if re.findall(r"\d+", ta) == re.findall(r"\d+", tb) and SequenceMatcher(None, ta, tb).ratio() >= 0.9:
        return True                                    # 숫자가 다르면('시즌 1' · '시즌 2') 다른 대회다
    # 소스마다 낱말 순서와 덧붙임이 다르다: 'VIVID RE:PLAY 2.5 AI 영상 창작 공모전' 과
    # '[VIVID] AI 영상 창작 공모전 RE:PLAY 2.5 (총상금 800만원)'. 낱말 묶음으로 다시 견준다.
    wa, wb = words(a.get("title", "")), words(b.get("title", ""))
    if re.findall(r"\d+", " ".join(sorted(wa))) != re.findall(r"\d+", " ".join(sorted(wb))):
        return False
    overlap = len(wa & wb) / len(wa | wb)
    if not own and not (site(a) and site(a) == site(b)):
        return False                                   # 겹치는 말이 'AI 영상 공모전' 뿐이다
    # 공식 홈페이지가 같으면 낱말이 조금 달라도('숏드라마' · '웹드라마') 같은 대회로 본다.
    return overlap >= (0.6 if site(a) and site(a) == site(b) else 0.8)


def days_apart(a: str | None, b: str | None) -> int:
    try:
        return abs((date.fromisoformat(a or "") - date.fromisoformat(b or "")).days)
    except ValueError:
        return 0


def dedupe(records: list[dict], cutoff: str = "") -> tuple[list[dict], int]:
    """중복을 하나로 합친다. 남는 쪽의 빈 칸만 버려지는 쪽 값으로 채운다.

    cutoff 전에 마감된 쪽은 아직 열려 있는 쪽을 이기지 못한다. 연장된 대회의 옛 공고가
    새 공고를 삼켜 목록에서 통째로 사라지는 일을 막는다. 날짜가 다르면 확인 표시를 붙인다.
    """
    def rank(record: dict):
        source = record.get("source")
        # 해외 목록에서 옮겨 온 것은 대표 상금만 아는 영어 소개다. 국내 공고가 있으면 늘 국내 쪽을 남긴다.
        return (not ("" < (record.get("deadline") or "") < cutoff), source == "manual",
                source not in ABROAD, quality(record))

    kept: list[dict] = []
    merged = 0
    for record in sorted(records, key=rank, reverse=True):
        twin = next((k for k in kept if k["id"] == record["id"] or same_contest(k, record)), None)
        if twin is None:
            kept.append(dict(record))
            continue
        merged += 1
        exact_prize = twin.get("prizeTotal") is not None and not twin.get("prizeApprox")
        for key, value in record.items():
            if key in KEEP_OWN or value in EMPTY or twin.get(key) not in EMPTY:
                continue
            if exact_prize and key in PRIZE_RANGE:
                continue                               # 정확한 금액이 있으면 구간 표시는 받지 않는다
            twin[key] = value
        if days_apart(twin.get("deadline"), record.get("deadline")) > 1:
            twin["verify"] = sorted({*(twin.get("verify") or []), "deadline"})
            twin.setdefault("deadlineAlt", record["deadline"])
        if record["id"] != twin["id"] and record["id"] not in twin.get("alsoIds", []):
            twin.setdefault("alsoIds", []).append(record["id"])
        if record.get("source") and record["source"] != twin.get("source") and record["source"] not in twin.get("alsoFrom", []):
            twin.setdefault("alsoFrom", []).append(record["source"])
    return kept, merged


def cross_check(records: list[dict], other: dict | None, state: dict | None = None) -> None:
    """같은 대회가 국내 · 해외 목록에 다른 마감일로 있으면 표시를 붙이고 저쪽 날짜를 적어 둔다.

    한쪽이 먼저 마감되어 목록에서 빠지면 견줄 상대가 없어진다. 그 뒤에도 표시가 남도록 state 에 기억한다.
    """
    state = {} if state is None else state
    theirs: dict[str, tuple[set, str | None]] = {}
    for r in (other or {}).get("contests", []):
        theirs[normalize(r.get("title", ""))] = ({r.get("id"), *r.get("alsoIds", [])}, r.get("deadline"))
    for record in records:
        entry = state.get(record["id"], {})
        ids, there = theirs.get(normalize(record.get("title", "")), (set(), None))
        if record["id"] in ids:                        # 우리가 옮겨 실은 어제의 사본이다. 다른 의견이 아니다
            there = None
        there = there or entry.get("deadlineAlt")
        noted = record.pop("deadlineAlt", None)        # dedupe 가 적어 둔, 같은 목록 안의 다른 날짜
        if there and record.get("deadline") and there != record["deadline"]:
            record["verify"] = sorted({*(record.get("verify") or []), "deadline"})
            record["deadlineAlt"] = there
            state.setdefault(record["id"], {})["deadlineAlt"] = there
        else:
            entry.pop("deadlineAlt", None)
            if noted and noted != record.get("deadline") and "deadline" in (record.get("verify") or []):
                record["deadlineAlt"] = noted


def held_in_korea(bundle: dict | None) -> list[dict]:
    """해외 목록 가운데 국내에서 열리는 대회를 국내 목록의 형식으로 옮긴다.

    부산국제단편영화제처럼 국내 모음 사이트에는 없고 해외 모음 사이트에만 올라오는 대회가 있다.
    개최지가 한국이면 두 목록에 모두 싣는다. 국내 소스에도 있으면 dedupe 가 국내 쪽을 남긴다.
    """
    moved = []
    for r in (bundle or {}).get("contests", []):
        if not classify.KOREAN_PLACE.search(r.get("place") or ""):
            continue
        cash = r.get("cash")
        fee = r.get("feeText") or ""
        moved.append({
            "id": r["id"],
            "title": classify.korean_title(r["title"], r.get("org", "")) or r["title"],
            "host": classify.korean_title(r.get("org", "")) or r.get("org") or "미상",
            "hostType": "기타",
            "cat": "AI영상·콘텐츠",
            "start": None,
            "deadline": r.get("deadline"),
            "prizeTotal": round(cash * KRW_PER_USD, -4) if cash else None,
            "prizeApprox": bool(cash),
            "topPrize": "해외 모음 사이트에 적힌 대표 상금이에요. 총액은 공고에서 확인하세요" if cash
            else "현금 상금 없음" if cash == 0 else "공고 확인 필요",
            "who": r.get("who") or "공고 확인",
            "whoType": {"전세계 누구나": "전국민", "지역 제한": "지역·소속한정"}.get(r.get("whoType"), "공고 확인"),
            "fee": r.get("fee"),
            "feeText": fee,
            "bonus": [],
            "note": r.get("note") or "",
            "url": r["url"],
            "listing": r.get("listing") or r["url"],
            "tags": [],
            "alias": f"{r['title']} {r.get('alias') or ''}".strip(),
            "verify": [v for v in r.get("verify") or [] if v != "fee"],
            "source": r["source"],
        })
    return moved


def apply_overrides(records: list[dict], overrides: dict) -> list[str]:
    """사람이 확인한 값으로 덮어쓴다. 적용되지 않은 키를 돌려준다.

    반드시 dedupe 뒤에 부른다. 앞에 부르면 덮어쓴 레코드가 중복 통합에서
    밀려나고 다른 소스의 값이 살아남을 수 있다.
    """
    by_title = {normalize(key): key for key in overrides}
    used: set[str] = set()
    for record in records:
        title = normalize(record.get("title", ""))
        key = next((i for i in (record["id"], *record.get("alsoIds", [])) if i in overrides), None) or by_title.get(title)
        if key is None:                                # 회차 · 괄호 표기가 다른 경우
            key = next((original for short, original in by_title.items()
                        if len(short) >= 8 and (short in title or title in short)), None)
        if key is None:
            continue
        patch = overrides[key]
        used.add(key)
        record.update(patch)
        if "deadline" in patch:
            record.pop("deadlineAlt", None)            # 사람이 확인한 날짜다
        if "prizeTotal" in patch and "prizeNote" not in patch:
            record.pop("prizeNote", None)
        if "prizeTotal" in patch and "prizeApprox" not in patch:
            record["prizeApprox"] = False              # 정확한 금액을 받았으니 구간 표시는 버린다
            record.pop("prizeMin", None)
            record.pop("prizeMax", None)
    return [key for key in overrides if key not in used]


def drop_noncreative(records: list[dict]) -> tuple[list[dict], list[str]]:
    """결과물이 영상·이미지가 아닌 대회를 뺀다 (해외 목록 전용)."""
    kept, dropped = [], []
    for record in records:
        blob = f"{record.get('title', '')} {record.get('cat', '')} {(record.get('note') or '')[:200]}"
        if record.get("source") in CREATIVE_ONLY or classify.is_creative(blob):
            kept.append(record)
        else:
            dropped.append(record.get("title", ""))
    return kept, dropped


# ── 만료 처리 ────────────────────────────────────────────────────────

def touch_state(state: dict, records: list[dict], today: str) -> None:
    """처음 본 날과 마지막으로 본 날을 적는다."""
    for record in records:
        entry = state.setdefault(record["id"], {"firstSeen": today})
        entry.setdefault("firstSeen", today)
        entry["lastSeen"] = today


def prune_state(state: dict, today: str) -> None:
    limit = (date.fromisoformat(today) - timedelta(days=STATE_KEEP_DAYS)).isoformat()
    for key in [k for k, v in state.items() if v.get("lastSeen", v.get("firstSeen", "")) < limit]:
        del state[key]


def drop_expired(records: list[dict], state: dict, today: str, grace_days: int = 0):
    """마감이 지난 단발 대회와, 마감일 없이 오래 남은 단발 대회를 뺀다.

    둘째 규칙이 없으면 마감일을 못 얻은 대회가 끝난 뒤에도 계속 남는다.
    반복·상시 대회는 마감일이 없는 게 정상이라 건드리지 않는다.
    """
    cutoff = (date.fromisoformat(today) - timedelta(days=grace_days)).isoformat()
    stale_before = (date.fromisoformat(today) - timedelta(days=STALE_DAYS)).isoformat()
    kept, expired, stale = [], 0, 0
    for record in records:
        if record.get("recur", "once") != "once":
            kept.append(record)
            continue
        deadline = record.get("deadline")
        if deadline and deadline < cutoff:
            expired += 1
        elif not deadline and state.get(record["id"], {}).get("firstSeen", today) <= stale_before:
            stale += 1
        else:
            kept.append(record)
    return kept, expired, stale


def still_open(previous: dict | None, today: str, grace_days: int = 0) -> list[dict]:
    """직전 목록 중 오늘도 마감 전인 대회. 건수 비교는 이것과 해야 한다.

    직전 '전체' 건수와 비교하면, 연말처럼 한꺼번에 마감될 때 정상인데도 막히고
    기준이 그대로라 영영 풀리지 않는다.
    """
    return drop_expired((previous or {}).get("contests", []), {}, today, grace_days)[0]


def shrunken(auto: list[dict], previous: dict | None, today: str, grace_days: int = 0) -> set[str]:
    """오류 없이 끝났지만 직전의 절반도 못 읽은 소스. 페이지 구조가 일부 바뀌면 이렇게 된다."""
    def tally(records):
        count: dict[str, int] = {}
        for record in records:
            for name in {record.get("source", "?"), *record.get("alsoFrom", [])}:
                count[name] = count.get(name, 0) + 1
        return count
    before, now = tally(still_open(previous, today, grace_days)), tally(auto)
    return {name for name, n in before.items()
            if name != "manual" and n >= SHRINK_MIN and now.get(name, 0) < n * GUARD_RATIO}


# ── 쓰기 ─────────────────────────────────────────────────────────────

def fill_gaps(auto: list[dict], previous: dict | None, partial: set[str], read: set[str]) -> list[dict]:
    """일부 쪽만 못 읽은 소스에서, 직전 목록에는 있었고 이번에 열어 보지 못한 대회를 돌려준다.

    읽고 나서 뺀 공고(read)는 되살리지 않는다. 다음 수집에서 읽히면 새 내용으로 바뀐다.
    """
    have = {r["id"] for r in auto}
    return [r for r in (previous or {}).get("contests", [])
            if r.get("source") in partial and r["id"] not in have and r["id"] not in read]


def carry_over(auto: list[dict], previous: dict | None, failed: set[str]) -> tuple[list[dict], int]:
    """실패한 소스의 자리를 직전 번들의 같은 소스 레코드로 메운다.

    소스 하나가 하루 막혔다고 그 소스의 대회가 목록에서 사라지면 안 된다.
    마감이 지난 것은 뒤의 만료 단계에서 평소대로 빠진다.
    """
    if not failed or not previous:
        return auto, 0
    have = {r["id"] for r in auto}
    kept = [r for r in previous.get("contests", []) if r.get("source") in failed and r["id"] not in have]
    return auto + kept, len(kept)


def keep_last_day(auto: list[dict], previous: dict | None, today: str, read: set[str] = frozenset()) -> list[dict]:
    """오늘 마감인데 이번 수집에 없는 대회. 마감 당일에 목록에서 먼저 빼는 모음 사이트가 있다(위비티)."""
    seen = {r["id"] for r in auto}
    return [r for r in (previous or {}).get("contests", [])
            if r.get("deadline") == today and r["id"] not in seen and r["id"] not in read and r.get("source") != "manual"
            and not any(same_contest(r, new) for new in auto)]      # 다른 곳에 같은 대회가 있다. 마감이 연장됐을 수 있다


def write_bundle(path: Path, var: str, records: list[dict], meta: dict, generated: str | None = None) -> None:
    payload = {
        "generatedAt": generated or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "_meta": meta,
        "contests": records,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "/* 자동으로 만든 파일입니다. 직접 고치지 말고 data/manual.*.json 을 고친 뒤\n"
        "   python scripts/update.py 를 실행하세요. */\n"
        f"window.{var} = {json.dumps(payload, ensure_ascii=False, indent=1)};\n",
        encoding="utf-8")


def stamp_html(path: Path, data_src: str, version: str) -> bool:
    """<script src="data/x.js?v=…"> 의 버전을 바꾼다.

    바꾸지 않으면 브라우저가 캐시에 든 옛 데이터 파일을 계속 쓴다.
    """
    if not path.exists():
        return False
    html = path.read_text(encoding="utf-8")
    pattern = re.compile(r'(<script src="' + re.escape(data_src) + r')(?:\?v=[^"]*)?(")')
    stamped, count = pattern.subn(rf"\g<1>?v={version}\g<2>", html)
    if count and stamped != html:
        path.write_text(stamped, encoding="utf-8")
    return bool(count)


def stamp_assets(path: Path) -> bool:
    """화면 파일(css · js) 주소에 내용 해시를 붙인다. 배포 직후 옛 파일과 새 HTML 이 섞이지 않게 한다."""
    if not path.exists():
        return False
    html = path.read_text(encoding="utf-8")

    def tag(match: re.Match) -> str:
        file = path.parent / match.group(2)
        if not file.exists():
            return match.group(0)
        return f'{match.group(1)}{match.group(2)}?v={hashlib.sha256(file.read_bytes()).hexdigest()[:8]}"'
    stamped = re.sub(r'((?:href|src)=")(assets/[^"?]+\.(?:css|js))(?:\?v=[^"]*)?"', tag, html)
    if stamped != html:
        path.write_text(stamped, encoding="utf-8")
    return stamped != html


PLAIN = re.compile(r"(<!-- 목록:시작 -->).*?(<!-- 목록:끝 -->)", re.S)


def plain_list(records: list[dict], today: str) -> str:
    """자바스크립트 없이도 읽히는 목록. 검색 로봇은 처음 받는 HTML 의 글자부터 읽는다.

    D-day 는 하루만 지나도 틀리므로 실제 날짜를 적는다. 화면이 켜지면 core.js 가 이 자리를 다시 그린다.
    """
    rows = []
    for record in records:
        deadline = record.get("deadline")
        try:
            due = date.fromisoformat(deadline)
        except (TypeError, ValueError):                # 없거나, 손으로 잘못 적은 날짜 — 갱신을 멈추지 않는다
            due = None
        if due and due.isoformat() < today:
            continue
        when = f"{due.year}년 {due.month}월 {due.day}일 마감" if due else "마감일은 공고에서 확인"
        title, url = escape(record.get("title", "")), record.get("url") or ""
        name = f'<a href="{escape(url)}" rel="noopener">{title}</a>' if re.match(r"https?://", url) else title
        owner = escape(record.get("host") or record.get("org") or "")
        rows.append(f"<li>{name} · " + (f"{owner} · " if owner else "") + f"{when}</li>")
    return '<ul class="plain">\n' + "\n".join(rows) + "\n</ul>"


def write_plain(path: Path, records: list[dict], today: str) -> bool:
    if not path.exists():
        return False
    html = path.read_text(encoding="utf-8")
    body = plain_list(records, today)
    filled, count = PLAIN.subn(lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", html)
    if filled != html:
        path.write_text(filled, encoding="utf-8")
    return bool(count)


def save_state(path: Path, state: dict, health: dict | None = None) -> None:
    health = health or {}
    payload = {"updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "trackedSince": health.get("trackedSince"),
               "sources": dict(sorted((health.get("sources") or {}).items())),
               "records": dict(sorted(state.items()))}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ── 조립 ─────────────────────────────────────────────────────────────

def build(page: Page, auto: list[dict], *, today: str, state: dict, root: Path = ROOT,
          dry_run: bool = False, force: bool = False,
          failed: set[str] | None = None, tracked_since: str | None = None, all_failed: bool = False,
          recollected: bool = True) -> bool:
    """한 페이지의 번들을 만든다. 건수 확인에 걸려 쓰지 않았으면 False."""
    data = root / "data"
    before = read_bundle(data / page.bundle)
    print(f"\n[{page.label}] 자동 수집 {len(auto)}건")
    auto, reused = carry_over(auto, before, failed or set())
    if reused:
        print(f"  · 실패한 소스({', '.join(sorted(failed))})의 직전 수집분 {reused}건을 유지")
    last_day = keep_last_day(auto, before, today, net.ids_read)
    if last_day:
        print(f"  · 오늘 마감이라 유지 {len(last_day)}건")
        auto = auto + last_day
    if page.creative_only:
        auto, off_topic = drop_noncreative(auto)
        if off_topic:
            print(f"  · 영상·이미지 대회가 아니라서 제외 {len(off_topic)}건: " + ", ".join(t[:30] for t in off_topic[:4]))

    manual = load_manual(data / page.manual)
    records = merge(auto, manual)
    cutoff = (date.fromisoformat(today) - timedelta(days=page.grace_days)).isoformat()
    records, duplicates = dedupe(records, cutoff)
    unused = apply_overrides(records, manual["overrides"])
    if unused:
        print(f"  · 적용되지 않은 override {len(unused)}개 (대회가 끝났거나 제목이 바뀜): " + ", ".join(unused[:5]))

    touch_state(state, records, today)
    records, expired, stale = drop_expired(records, state, today, page.grace_days)
    for record in records:
        entry = state.get(record["id"], {})
        record["firstSeen"] = entry.get("firstSeen", today)
        if entry.get("checkedAt"):
            record["checkedAt"] = entry["checkedAt"]
    records.sort(key=lambda r: (r.get("deadline") or "9999-99-99", r.get("title", "")))

    by_source: dict[str, int] = {}
    for record in records:
        by_source[record.get("source", "?")] = by_source.get(record.get("source", "?"), 0) + 1
    print(f"  보정 추가 {len(manual['extra'])}건 · 중복 통합 {duplicates}건 · 만료 {expired}건 · "
          f"방치 {stale}건 → 최종 {len(records)}건")
    print("  출처별: " + (", ".join(f"{k} {v}" for k, v in sorted(by_source.items())) or "없음"))

    # 보조 소스 하나가 막힌 정도로는 통과하고, 주 소스가 무너졌을 때만 걸리도록
    # 자동 수집량이 아니라 최종 건수로 비교한다.
    previous = len(still_open(before, today, page.grace_days))
    if previous and len(records) < previous * GUARD_RATIO and not force:
        print(f"  !! 최종 {len(records)}건이 직전 {previous}건의 {int(GUARD_RATIO * 100)}% 에 못 미칩니다. "
              "소스가 깨졌을 가능성이 커서 파일을 갱신하지 않습니다. (의도한 감소라면 --force)")
        return False

    meta = {
        "autoCount": len(auto),
        "finalCount": len(records),
        "manualCount": len(manual["extra"]),
        "bySource": dict(sorted(by_source.items())),
        "warnings": list(net.warnings),
        # 실패한 소스의 대회는 직전 수집분이다. 화면이 '일부는 예전 정보'라고 알릴 수 있게 적어 둔다.
        "staleSources": sorted(failed or []),
        # 기록을 시작한 날 본 대회는 '새로 올라온 것'이 아니라 원래 있던 것이다.
        "trackedSince": tracked_since,
    }
    if not recollected and before:                     # 보정만 다시 얹었다. 새로 모은 것처럼 적으면 다음 수집을 건너뛴다
        old = before.get("_meta", {})
        meta.update({key: old[key] for key in ("warnings", "staleSources") if key in old})
    if dry_run:
        print(f"  (dry-run) {page.bundle} 을 쓰지 않았습니다")
        return True
    # 한 곳도 못 읽었으면 새 목록이 아니다. '오늘 업데이트'라고 적지 않는다.
    write_bundle(data / page.bundle, page.var, records, meta, (before or {}).get("generatedAt") if all_failed or not recollected else None)
    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    if not stamp_html(root / page.html, f"data/{page.bundle}", version):
        print(f"  ! {page.html} 에서 data/{page.bundle} 스크립트 태그를 찾지 못했습니다")
    stamp_assets(root / page.html)
    if not write_plain(root / page.html, records, today):
        print(f"  ! {page.html} 에서 검색용 목록 자리를 찾지 못했습니다")
    print(f"  → data/{page.bundle} 기록, {page.html} 캐시 버전 {version}")
    return True
