"""씨네21 '영화인 JOB' 공개모집 (국내 영화제 출품 공고).

영화제는 공모전 모음 사이트에 잘 올라오지 않고 이 게시판에 출품 공고를 낸다. 채용 · 수강생 모집이
함께 올라오므로 출품 · 공모전 글만 읽고, AI 규정이 적힌 것만 싣는다.
"""
from __future__ import annotations

import re
from datetime import timedelta

from .. import classify, dates, net

NAME = "cine21"
LIST_URL = "https://cine21.com/community/recruit/list_items/"
VIEW_URL = "https://cine21.com/community/recruit/view/?wr_id={id}"
DELAY = 1.0
WORDS = ("출품", "공모")
MAX_AGE_DAYS = 150       # 이보다 오래된 글은 접수가 끝난 것으로 본다
_CALL = re.compile(r"출품|공모전|공모\b|작품\s*모집")
_NOT_CALL = re.compile(r"스터디|수강|강의|특강|교육생|교육\s*(?:과정|프로그램)|무료\s*교육|팀원|함께\s*(?:준비|하실)|자원|스태프|채용|연출자|배우|참가자\s*모집")
_DAY = r"(?:(20\d{2})\s*[.\-/년]\s*)?(\d{1,2})\s*[.\-/월]\s*(\d{1,2})"
_CLOSE = re.compile(r"(?:마감|~|∼|까지)[^\d\n]{0,12}" + _DAY)

_LABEL = re.compile(r"(?:접수|출품|공모|응모|모집)\s*(?:기간|일정|마감)|마감\s*일|^\W*(?:접수|마감)\s*[:：]")


def close_date(title: str, lines: list[str], posted: str) -> str | None:
    """마감일. 제목의 '(~2027.2.21.)' → '접수 기간' 이라고 적힌 줄(과 그 다음 줄) → 접수 이야기 근처의 줄 순서로 본다."""
    spots = [title]
    for n, line in enumerate(lines):
        if _LABEL.search(line) and not re.search(r"발표|심사|얼리|상영", line):
            spots += lines[n:n + 2]
    spots += [line for n, line in enumerate(lines)
                       if re.search(r"접수|출품|공모|응모|마감", " ".join(lines[max(0, n - 2):n + 1]))
                       and not re.search(r"발표|심사|얼리|상영|행사|영화제\s*기간|시상식|제작|완성|개최|진행|자격", line)]
    for spot in spots:
        match = _CLOSE.search(spot)
        if match:
            end = dates.period_end("~" + ".".join(part for part in match.groups() if part), posted)
            if end:
                return end
    return None


def parse_detail(html: str, candidate: dict, page_url: str) -> tuple[dict | None, str]:
    lines = net.body_lines(html, "div.board_view div.board_contents")
    text = "\n".join(lines)
    ok, caution, reason = classify.judge(text, candidate["title"])
    if not ok:
        return None, reason or "AI 규정이 안 적힘"       # 영화제는 규정을 따로 두는 곳이 많아 늘 기록한다
    deadline = close_date(candidate["title"], lines, candidate["posted"])
    if not deadline:
        return None, "마감일을 찾지 못함"
    prize = classify.body_prize(text)
    title = re.sub(r"\s*\([^()]*~[^()]*\)\s*$", "", candidate["title"]).strip()
    host = candidate["host"] or "미상"
    limit = classify.eligibility(text)
    notes, badges = classify.ai_notes(caution)
    return {
        "id": f"cine-{candidate['id']}",
        "title": title,
        "host": host,
        "hostType": classify.host_type(host),
        "cat": classify.kr_category(title, "영화"),
        "start": None,
        "deadline": deadline,
        "prizeTotal": prize,
        "topPrize": "" if prize else "공고 확인 필요",
        "prizeNote": classify.mixed_prize(lines),
        "rights": classify.rights_quotes(lines),
        "who": limit[0] if limit else "공고 확인",
        "whoType": limit[1] if limit else "전국민",
        "bonus": [],
        "note": " ".join(notes),
        "url": page_url,
        "listing": page_url,
        "tags": badges,
        "verify": [] if prize else ["prize"],
        "source": NAME,
    }, ""


def pick(items: list[dict], since: str) -> list[dict]:
    rows = []
    for item in items:
        title, posted = (item.get("wr_subject") or "").strip(), (item.get("wr_datetime") or "")[:10]
        if posted >= since and _CALL.search(title) and not _NOT_CALL.search(title):
            rows.append({"id": str(item["wr_id"]), "title": title, "posted": posted,
                         "host": (item.get("wr_1") or "").strip()})
    return rows


def fetch(pages: int = 6) -> list[dict]:
    since = (dates.today_kst() - timedelta(days=MAX_AGE_DAYS)).isoformat()
    found: dict[str, dict] = {}
    for word in WORDS:
        for page in range(1, pages + 1):
            data = net.fetch_json(LIST_URL, params={"p": page, "ca_name": "공개모집", "search": "s", "search_q": word})
            net.pause(DELAY)
            items = data.get("items") if isinstance(data, dict) else None
            if items is None or (not items and page == 1):
                net.note_missed(net.MAX_DEAD)
                if data is not None:
                    net.warn("씨네21 목록을 읽지 못했습니다 — 응답 구조가 바뀐 것 같습니다")
                break
            for row in pick(items, since):
                found.setdefault(row["id"], row)
            if not items or (items[-1].get("wr_datetime") or "")[:10] < since:
                break
    return net.read_all(found.values(), lambda row: VIEW_URL.format(**row), parse_detail, "씨네21", DELAY, "cine-")
