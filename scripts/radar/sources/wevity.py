"""위비티 공모전 (국내 보조 소스).

'AI' 검색 결과에서 접수 중 · 마감 임박 · 접수 예정 목록을 읽고, 접수기간 · 상금 ·
대상 · 홈페이지는 상세 페이지의 정보 표에서 읽는다. 제목 검색으로 AI 공모전을,
본문 검색으로 AI 부문을 두었거나 AI 작품도 받는 창작 공모전을 찾는다.
"""
from __future__ import annotations

import re

from .. import classify, dates, net

NAME = "wevity"
BASE = "https://www.wevity.com/"
VIEW_URL = BASE + "?c=find&s=1&gub=1&gbn=view&ix={id}"
DELAY = 1.0                      # 목록 · 상세를 합쳐 100번 안팎을 읽는다. 천천히 읽는다.
SEARCHES = ("name", "contents")  # 공모전명 · 공모내용
MODES = ("ing", "soon", "future")  # 접수중 · 마감임박 · 접수예정 (마감된 것은 읽지 않는다)


def parse_list(html: str) -> list[dict] | None:
    """목록 한 쪽의 공모전. 목록 틀이 없으면 None, 결과가 없으면 빈 목록."""
    soup = net.soup_of(html)
    if soup.select_one("ul.list") is None:
        return None
    rows = []
    for item in soup.select("ul.list > li"):
        link = item.select_one("div.tit a[href]")
        number = re.search(r"[?&]ix=(\d+)", link["href"]) if link else None
        if number is None:
            continue                                   # 표 머리글
        for badge in link.select("span"):
            badge.extract()                            # '신규' · 'SPECIAL' 표시
        host = item.select_one("div.organ")
        rows.append({
            "id": number.group(1),
            "title": re.sub(r"\s+", " ", link.get_text(" ", strip=True)),
            "host": host.get_text(" ", strip=True) if host else "",
        })
    return rows


def pick(rows: list[dict]) -> list[dict]:
    """목록에서 상세를 읽어 볼 후보만 고른다."""
    picked = []
    for row in rows:
        title = row["title"]
        if not classify.looks_like_contest(title):
            continue                                   # 서포터즈 모집 · 서비스 광고
        ai_in_title = classify.has_ai_word(title)
        # 제목에 AI가 없으면 창작 공모전만 본문을 확인해 본다.
        if not ai_in_title and not classify.CREATIVE_TITLE.search(title):
            continue
        picked.append({**row, "ai_in_title": ai_in_title})
    return picked


def read_info(soup) -> dict[str, str]:
    """상세 페이지의 정보 표 → '라벨 → 값'. 링크는 '라벨:link' 로 따로 담는다."""
    info = {}
    for item in soup.select("ul.cd-info-list > li"):
        label = item.select_one("span.tit")
        name = label.get_text(strip=True) if label else ""
        if not name:
            continue
        link = item.select_one("a[href^=http]")
        label.extract()
        for extra in item.select("span.cil-dday"):
            extra.extract()                            # 'D-13'
        info[name] = re.sub(r"\s+", " ", item.get_text(" ", strip=True))
        if link is not None:
            info[name + ":link"] = link["href"].strip()
    return info


def read_prize(text: str) -> dict:
    """'총 상금' 칸. 대개 구간('3천만원~1천만원' · '1천만원이하')으로만 적혀 있다."""
    text = (text or "").strip()
    if "~" in text:
        amounts = sorted(a for a in map(classify.parse_won, text.split("~")) if a)
        if len(amounts) == 2:
            return {"prizeMin": amounts[0], "prizeMax": amounts[1], "prizeApprox": True}
    amount = classify.parse_won(text)
    if not amount:
        return {}                                      # '다양한 혜택' · '취업특전'
    if "이하" in text:
        return {"prizeMax": amount, "prizeApprox": True}
    if "이상" in text:
        return {"prizeMin": amount, "prizeApprox": True}
    return {"prizeTotal": amount}


def parse_detail(html: str, candidate: dict, page_url: str) -> tuple[dict | None, str]:
    """(레코드, 제외 사유). 제외 사유는 제목에 AI가 있었는데 뺀 경우에만 채운다."""
    soup = net.soup_of(html)
    body = soup.select_one("div.contest-detail") or soup
    text = body.get_text("\n", strip=True)
    info = read_info(soup)
    if "접수기간" not in info:
        return None, "정보 표 없음" if candidate["ai_in_title"] else ""

    is_ai, reason = classify.ai_contest(text)
    if not is_ai:
        return None, reason if candidate["ai_in_title"] else ""
    welcome = False
    if not candidate["ai_in_title"] and not classify.has_ai_track(text):
        if not classify.ai_welcome(text):
            return None, ""                            # 본문에 AI가 스쳐 지나갈 뿐이다
        welcome = True                                 # AI 전용은 아니지만 AI 작품도 받는다

    period = dates.find_dates(info["접수기간"])
    if not period:
        return None, "접수기간 없음" if candidate["ai_in_title"] else ""
    start = period[0] if len(period) > 1 else None
    deadline, split, doubt = classify.true_deadline(text, start, period[-1])

    prize = read_prize(info.get("총 상금", ""))
    exact = classify.body_prize(text)                  # 표에는 구간만, 본문에는 금액이 적힌 공고가 많다
    if exact and prize.get("prizeMin", 0) <= exact <= prize.get("prizeMax", exact):
        prize = {"prizeTotal": exact}
    first = re.sub(r"\s+", " ", info.get("1등 상금", "")).strip()
    target = info.get("응모대상", "").strip()
    fields = [part.strip() for part in info.get("분야", "").split(",") if part.strip()]
    host = candidate["host"] or info.get("주최/주관", "").strip() or "미상"

    limit = classify.eligibility(text)
    lines = net.body_lines(html, "div.contest-detail")
    notes = (["AI로 만든 작품도 받는다고 공고에 적혀 있어요."] if welcome else []) + ([split] if split else [])

    if first:
        top_prize = f"1등 {first[:40]}"
    elif prize:
        top_prize = ""
    else:
        top_prize = "공고 확인 필요"

    return {
        "id": f"wv-{candidate['id']}",
        "title": candidate["title"],
        "host": host,
        "hostType": classify.host_type(host),
        # 위비티의 분야는 여러 개를 한꺼번에 고르는 칸이라, 많이 고른 공고는 단서가 못 된다.
        "cat": classify.kr_category(candidate["title"], " ".join(fields) if len(fields) <= 2 else ""),
        "start": start,
        "deadline": deadline,
        "prizeTotal": None,
        **prize,
        "topPrize": top_prize,
        "prizeNote": classify.mixed_prize(lines),
        "rights": classify.rights_quotes(lines),
        "who": limit[0] if limit else target or "공고 확인",
        "whoType": limit[1] if limit else classify.who_type(target),
        "bonus": [],
        "note": " ".join(notes),
        "url": net.notice_url(info.get("홈페이지:link"), page_url),
        "listing": page_url,
        "tags": [classify.AI_WELCOME_TAG] if welcome else [],
        "verify": ([] if "prizeTotal" in prize else ["prize"]) + (["deadline"] if doubt else []),
        "source": NAME,
    }, ""


def find_candidates(pages: int) -> dict[str, dict] | None:
    """검색 결과를 모은다. 첫 목록부터 읽지 못하면 None."""
    found: dict[str, dict] = {}
    for search in SEARCHES:
        for mode in MODES:
            for page in range(1, pages + 1):
                first = (search, mode, page) == (SEARCHES[0], MODES[0], 1)
                html = net.fetch_text(BASE, params={"c": "find", "s": 1, "gub": 1, "sp": search,
                                                    "sw": "AI", "gbn": "list", "mode": mode, "gp": page})
                net.pause(DELAY)
                rows = parse_list(html) if html is not None else None
                if rows is None:
                    if first:
                        return None
                    if html is not None:
                        net.warn(f"위비티 목록({search}/{mode} {page}쪽)을 읽지 못했습니다 — 페이지 구조가 바뀐 것 같습니다")
                    break
                if not rows:
                    break                              # 목록의 끝
                for candidate in pick(rows):
                    found.setdefault(candidate["id"], candidate)
    return found


def fetch(pages: int = 12) -> list[dict]:
    candidates = find_candidates(pages)
    if candidates is None:
        net.warn("위비티 검색 목록을 읽지 못했습니다")
        return []
    if not any(c["ai_in_title"] for c in candidates.values()):
        net.warn("위비티 검색 결과에 AI 공모전이 한 건도 없습니다 — 검색 방식이 바뀐 것 같습니다")
        return []

    records, dropped = [], []
    for candidate in candidates.values():
        url = VIEW_URL.format(id=candidate["id"])
        html = net.fetch_text(url)
        net.pause(DELAY)
        if html is None:
            continue
        record, reason = parse_detail(html, candidate, url)
        if record:
            records.append(record)
        elif reason:
            dropped.append(f"{candidate['title'][:24]}({reason})")
    if dropped:
        print(f"   위비티에서 제외 {len(dropped)}건: " + ", ".join(dropped[:4]))
    if not records:
        net.warn(f"위비티 후보 {len(candidates)}건에서 한 건도 만들지 못했습니다")
    return records
