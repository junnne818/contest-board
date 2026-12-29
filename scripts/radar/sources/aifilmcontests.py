"""aifilmcontests.com (해외 주 소스, AI 영화제 집계).

사이트맵에서 대회 페이지 주소를 모으고, 각 페이지의 JSON-LD Event 를 읽는다.
"""
from __future__ import annotations

import re

from .. import classify, dates, net

NAME = "aifilmcontests"
SITEMAP = "https://aifilmcontests.com/sitemap.xml"


def parse_sitemap(xml: str) -> list[str]:
    """대회 페이지 주소. 사이트맵의 priority 가 높은 것부터 돌려준다.

    이 사이트는 접수 중인 대회에 높은 priority 를, 끝난 대회에 낮은 값을 준다.
    조회 건수에 한도가 있으므로 열려 있는 대회를 먼저 보려는 것이다. priority 가
    없으면 사이트맵 순서를 그대로 따른다.
    """
    entries = []
    for block in re.findall(r"<url>(.*?)</url>", xml or "", re.S):
        loc = re.search(r"<loc>\s*(.*?)\s*</loc>", block, re.S)
        if not loc or "/contests/" not in loc.group(1):
            continue
        priority = re.search(r"<priority>\s*([\d.]+)\s*</priority>", block)
        entries.append((float(priority.group(1)) if priority else 0.5, loc.group(1)))
    entries.sort(key=lambda entry: -entry[0])          # 안정 정렬 — 같은 값은 원래 순서
    return [url for _, url in entries]


def _fee(offers: dict) -> tuple[str | None, str]:
    """참가비. price 는 '0' · '25' · 'Tiered on FilmFreeway' · 'Not published' 처럼 자유 형식이다."""
    price = str(offers.get("price", "") or "").strip()
    if not price or re.search(r"not (?:yet )?(?:published|specified|stated|announced|listed)|unknown|tb[ad]\b|n/a", price, re.I):
        return None, "참가비 미공개"
    if re.fullmatch(r"[\d,.]+", price):
        if float(price.replace(",", "") or 0) == 0:
            return "free", "무료"
        return "paid", f"참가비 {offers.get('priceCurrency') or 'USD'} {price}"
    if re.fullmatch(r"free(?: entry)?", price, re.I):
        return "free", "무료"
    return "paid", "참가비 있음 · " + (price if len(price) <= 120 else price[:120].rsplit(" ", 1)[0] + "…")


def section(lines: list[str], label: str, stops: tuple[str, ...]) -> str:
    """'라벨' 줄 다음부터 다음 라벨 앞까지. 아래쪽 '비슷한 대회' 카드가 섞이지 않게 처음 것만 본다."""
    if label not in lines:
        return ""
    begin = lines.index(label) + 1
    end = next((i for i in range(begin, min(begin + 25, len(lines))) if lines[i] in stops), begin + 6)
    return " ".join(lines[begin:end])


def parse_detail(html: str, page_url: str, today: str) -> dict | None:
    events = net.find_type(net.jsonld(html), "Event")
    if not events:
        return None
    event = events[0]
    offers = event.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    deadline = dates.iso_from_any(offers.get("validThrough")) or dates.iso_from_any(event.get("endDate"))
    if "Cancelled" in str(event.get("eventStatus", "")) or (deadline and deadline < today):
        return None

    name = (event.get("name") or "").strip()
    if not name:
        return None
    description = (event.get("description") or "").strip()
    organizer = event.get("organizer") or {}
    if isinstance(organizer, list):
        organizer = organizer[0] if organizer else {}
    lines = net.soup_of(html).get_text("\n", strip=True).split("\n")
    box = section(lines, "Prize", ("Who can enter", "AI tools allowed", "Submission deadline"))
    prize = classify.prize_box(box) if box else {**classify.prize_usd(description), "kind": ""}
    cash, credit = prize["cash"], prize["credit"] or 0    # cash None = 금액을 알 수 없음 (0 은 '없음')
    rough = bool(prize.get("rough")) or bool(cash and re.search(r"includ\w+[^.]{0,40}credits", description, re.I))
    who, who_type = classify.global_who(section(lines, "Who can enter", ("AI tools allowed", "Tagged", "Submission deadline")))
    fee, fee_text = _fee(offers)
    slug = page_url.rstrip("/").rsplit("/", 1)[-1]

    # 영화제는 현금 상금이 없는 경우가 흔하다. 금액을 모르는 것만으로는 경고하지 않고
    # ('미공개'로 표시된다), 설명문에서 어림한 금액일 때만 확인 필요로 표시한다.
    verify = []
    if cash and rough:
        verify.append("prize")
    if not deadline:
        verify.append("deadline")
    if fee is None:
        verify.append("fee")

    # 디렉터리가 쓴 소개글은 상금 · 참가비를 뽑는 데만 쓰고 옮겨 싣지 않는다 (남의 글이다).
    start, end = dates.iso_from_any(event.get("startDate")), dates.iso_from_any(event.get("endDate"))
    if start and end and start != end:
        note = f"행사 일정 {start} ~ {end}"
    elif end or start:
        note = f"행사 · 발표일 {end or start}"
    else:
        note = ""

    # 금액은 카드에 따로 표시되므로 같은 숫자를 글로 되풀이하지 않는다.
    if prize["kind"] == "grant":
        prize_text = "작품마다 금액이 다른 제작지원금이에요"
    elif cash:
        prize_text = "크레딧이나 부상이 섞인 금액일 수 있어요" if rough else \
            "가장 큰 상 하나의 금액이에요. 다른 상도 있어요" if prize["kind"] == "top" else ""
    elif credit or cash == 0:
        prize_text = ""
    else:
        prize_text = "상금 정보는 공고 확인"

    place = event.get("location") or {}
    if isinstance(place, list):
        place = place[0] if place else {}
    place = str(place.get("name") or "") if isinstance(place, dict) else str(place)

    return {
        "id": f"afc-{slug}"[:60],
        "title": name,
        "org": (organizer.get("name") or "").strip() or "미상",
        "orgType": "영화제",
        "orgTier": classify.org_tier(organizer.get("name") or "", name),
        "cat": classify.global_category(name),
        "deadline": deadline,
        "tz": "현지",
        "recur": "once",
        "cash": cash,
        "credit": credit,
        "prizeText": prize_text,
        "who": who,
        "whoType": who_type,
        "fee": fee,
        "feeText": fee_text,
        "entry": "영화제 접수 폼",
        "career": "festival",
        "bonus": [],
        "note": note,
        "url": event.get("url") or page_url,
        "listing": page_url,
        "tags": [],
        "place": place.strip(),                        # 국내에서 열리면 국내 목록에도 싣는다 (pipeline.held_in_korea)
        "alias": classify.korean_alias(f"{name} {organizer.get('name') or ''} {place}"),
        "verify": verify,
        "source": NAME,
    }


def fetch(limit: int = 120) -> list[dict]:
    xml = net.fetch_text(SITEMAP)
    if xml is None:
        return []
    urls = parse_sitemap(xml)
    if len(urls) < 10:
        net.warn(f"aifilmcontests 사이트맵에 대회 주소가 {len(urls)}개뿐입니다 — 구조가 바뀐 것 같습니다")
        return []

    today = dates.today_kst().isoformat()
    records, seen = [], set()
    for url in urls[:limit]:
        net.pause()
        html = net.fetch_text(url)
        if html is None:
            continue
        net.ids_read.add(f"afc-{url.rstrip('/').rsplit('/', 1)[-1]}"[:60])     # 취소된 대회를 직전 목록에서 되살리지 않는다
        record = parse_detail(html, url, today)    # 분류 목록 페이지에는 Event 가 없어 None
        if record and record["id"] not in seen:
            seen.add(record["id"])
            records.append(record)
    if len(urls) > limit and len(records) > limit * 0.9:
        net.warn(f"aifilmcontests 조회 한도({limit})가 열린 대회 수에 비해 작습니다 — --festival-limit 을 늘리세요")
    if len(records) < 5:
        net.warn(f"aifilmcontests 수집이 {len(records)}건으로 비정상적으로 적습니다")
    return records
