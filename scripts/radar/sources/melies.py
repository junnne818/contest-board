"""melies.co AI 영화제 디렉터리 (해외 보조).

디렉터리의 날짜는 출품 마감인지 행사 개최일인지 구분되지 않는다. 늦은 날짜를
마감일로 띄우면 이미 닫힌 공모에 사람을 보내게 되므로, 날짜는 비고에만 적고
마감일은 비워 '확인 필요'로 둔다.
"""
from __future__ import annotations

import re

from .. import classify, dates, net

NAME = "melies"
URL = "https://melies.co/ai-film-festivals"


def parse(html: str, today: str) -> list[dict]:
    records, seen = [], set()
    for event in net.find_type(net.jsonld(html), "Event"):
        name = (event.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        start = dates.iso_from_any(event.get("startDate"))
        end = dates.iso_from_any(event.get("endDate"))
        if end and end < today:
            continue
        records.append({
            "id": "mel-" + re.sub(r"\W+", "-", name).strip("-").lower()[:40],
            "title": name,
            "org": name,
            "orgType": "영화제",
            "orgTier": classify.org_tier(name),
            "cat": classify.global_category(name),
            "deadline": None,
            "tz": "현지",
            "recur": "once",
            "cash": None,
            "credit": 0,
            "prizeText": "상금 정보는 공고 확인",
            "who": "전 세계 창작자 누구나",
            "whoType": "전세계 누구나",
            "fee": None,
            "feeText": "참가비 미공개",
            "entry": "영화제 접수 폼",
            "career": "festival",
            "bonus": [],
            "note": (f"디렉터리에 등재된 기간은 {start or '?'} ~ {end or '?'} 입니다. "
                     "행사 일정일 수 있어 마감일로 쓰지 않았습니다. "
                     "출품 마감 · 참가비 · 상금은 공식 페이지에서 확인하세요."),
            "url": event.get("url") or URL,
            "tags": ["영화제"],
            "verify": ["deadline", "fee"],
            "source": NAME,
        })
    return records


def fetch() -> list[dict]:
    html = net.fetch_text(URL)
    if html is None:
        return []
    records = parse(html, dates.today_kst().isoformat())
    if not records:
        net.warn("melies.co 에서 한 건도 읽지 못했습니다 — 페이지 구조가 바뀐 것 같습니다")
    return records
