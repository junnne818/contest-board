"""Devpost 해커톤 (해외, 공개 JSON API).

결과물이 영상·이미지인 대회만 싣는다. 일반 개발 해커톤은 AI를 쓰더라도
이 목록의 성격과 맞지 않아 제목으로 걸러낸다.
"""
from __future__ import annotations

import re
from datetime import date

from .. import classify, dates, net

NAME = "devpost"
API = "https://devpost.com/api/hackathons"
MIN_CASH = 1000
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH_RE = re.compile("|".join(_MONTHS), re.I)


def period_end(period: str) -> str | None:
    """'Aug 12 - 18, 2026' · 'Jun 30 - Aug 18, 2026' → 끝나는 날."""
    start, sep, end = (period or "").partition(" - ")
    if not sep:
        return None
    month = _MONTH_RE.search(end) or _MONTH_RE.search(start)
    year = re.search(r"20\d{2}", end) or re.search(r"20\d{2}", start)
    day = re.search(r"\b(\d{1,2})\b", re.sub(r"20\d{2}", "", end))
    if not (month and year and day):
        return None
    try:
        return date(int(year.group(0)), _MONTHS.index(month.group(0).lower()) + 1, int(day.group(1))).isoformat()
    except ValueError:
        return None


def parse_page(payload: dict, today: str, min_cash: int = MIN_CASH) -> list[dict]:
    records = []
    for item in (payload or {}).get("hackathons") or []:
        if item.get("invite_only"):
            continue
        # prize_amount 는 '$<span …>8,750</span>' 같은 HTML 조각이다.
        prize = re.sub(r"<[^>]+>", "", item.get("prize_amount") or "")
        if "$" not in prize:                           # 달러가 아닌 상금은 환산하지 않는다
            continue
        cash = int(re.sub(r"\D", "", prize) or 0)
        if cash < min_cash:
            continue
        deadline = period_end(item.get("submission_period_dates") or "")
        if deadline and deadline < today:
            continue
        title = (item.get("title") or "").strip()
        if not title or not classify.is_creative(title, strict=True):
            continue

        themes = [t.get("name", "") for t in item.get("themes") or [] if isinstance(t, dict)]
        category = classify.global_category(title)
        if re.search(r"film|movie|cinema|video|trailer|animat|영상|영화", title, re.I):
            category = "AI 필름"                        # 'hackathon' 이라는 낱말에 밀리지 않게
        note = [f"접수 기간 {item.get('submission_period_dates') or '미상'}"]
        if item.get("registrations_count"):
            note.append(f"참가 등록 {item['registrations_count']}명")
        if themes:
            note.append("주제 " + ", ".join(themes))

        records.append({
            "id": f"dp-{item.get('id')}",
            "title": title,
            "org": (item.get("organization_name") or "").strip() or "미상",
            "orgType": "해커톤",
            "orgTier": classify.org_tier(item.get("organization_name") or "", title),
            "cat": category,
            "deadline": deadline,
            "tz": "현지",
            "recur": "once",
            "cash": cash,
            "credit": 0,
            "prizeText": f"총 상금 ${cash:,}",
            "who": "전 세계 누구나 (Devpost 계정)",
            "whoType": "전세계 누구나",
            "fee": "free",
            "feeText": "무료",
            "entry": "Devpost 제출",
            "career": "platform",
            "bonus": [],
            "note": " · ".join(note),
            "url": item.get("url") or "https://devpost.com/hackathons",
            "tags": ["해커톤"] + (["온라인"] if "Online" in str(item.get("displayed_location")) else []),
            "verify": [] if deadline else ["deadline"],
            "source": NAME,
        })
    return records


def fetch(pages: int = 6, min_cash: int = MIN_CASH) -> list[dict]:
    today = dates.today_kst().isoformat()
    records, seen = [], set()
    for page in range(1, pages + 1):
        payload = net.fetch_json(API, params={"search": "ai", "status[]": "open",
                                              "order_by": "deadline", "page": page})
        if payload is None:
            break
        if not payload.get("hackathons"):
            if page == 1:
                net.warn("Devpost 응답에 해커톤이 없습니다 — API 형식이 바뀐 것 같습니다")
            break
        for record in parse_page(payload, today, min_cash):
            if record["id"] not in seen:
                seen.add(record["id"])
                records.append(record)
        net.pause()
    return records
