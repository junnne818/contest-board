"""인공지능팩토리 경진대회 목록 (국내, 알고리즘 대회).

목록 카드만 읽는다. 카드의 날짜는 대회 기간이라 접수 마감과 다를 수 있어
마감일에는 '확인 필요' 표시를 붙인다.
"""
from __future__ import annotations

import re

from .. import classify, dates, net

NAME = "aifactory"
URL = "https://aifactory.space/ko/competition"
OPEN_BADGES = {"참가 접수중", "접수중", "진행예정"}


def parse(html: str) -> list[dict] | None:
    """접수 중인 대회 레코드. 카드 목록을 못 찾으면 None."""
    # 클래스 이름 뒤의 해시는 배포마다 바뀌므로 앞부분만 맞춰 본다.
    cards = net.soup_of(html).select("ul[class*=taskList] > li")
    if not cards:
        return None

    records, seen = [], set()
    for card in cards:
        badges = {p.get_text(strip=True) for p in card.select("p.w-full.text-center.truncate")}
        if "종료" in badges or not badges & OPEN_BADGES:
            continue
        name = card.select_one("p.text-lg.font-bold")
        if name is None:
            continue
        series = card.select_one("p[style*='linear-gradient']")
        title = name.get_text(" ", strip=True)
        if series is not None and series.get_text(strip=True):
            title = f"{series.get_text(' ', strip=True)} — {title}"
        if title in seen or not classify.has_ai_word(title):
            continue
        seen.add(title)

        text = card.get_text(" ", strip=True)
        money = re.search(r"\d[\d,.]*\s*(?:억|천만|만)\s*원", text)
        prize = classify.parse_won(money.group(0)) if money else None
        period = dates.find_dates(text)
        start = period[0] if period else None
        deadline = period[-1] if len(period) > 1 else None

        records.append({
            "id": "aif-" + re.sub(r"\W+", "-", title).strip("-").lower()[:44],
            "title": title,
            "host": "인공지능팩토리",
            "hostType": "기타",
            "cat": "데이터·알고리즘",
            "start": start,
            "deadline": deadline,
            "prizeTotal": prize,
            "topPrize": f"총 {prize // 10000:,}만원" if prize else "공고 확인 필요",
            "who": "공고 확인",
            "whoType": "전국민",
            "bonus": [],
            "note": (f"대회 기간 {start} ~ {deadline}. " if deadline else "")
                    + "표기된 날짜는 대회 기간이며 접수 마감과 다를 수 있습니다. 인공지능팩토리 목록에서 수집했습니다.",
            "url": URL,
            "tags": ["알고리즘", "데이터"],
            "verify": ["deadline"] + ([] if prize else ["prize"]),
            "source": NAME,
        })
    return records


def fetch() -> list[dict]:
    html = net.fetch_text(URL)
    if html is None:
        return []
    records = parse(html)
    if records is None:
        net.warn("인공지능팩토리 카드 목록을 찾지 못했습니다 — 페이지 구조가 바뀐 것 같습니다")
        return []
    return records
