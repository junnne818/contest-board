"""콘테스트코리아 (국내 보조 소스).

링커리어 · 위비티에 없는 공모전이 있고, 같은 공고라도 AI 규정이 여기에만 글로 적힌 경우가 있다.
목록에는 끝난 공고가 섞여 있어 '접수중 · 마감임박 · 접수예정' 만 읽는다. 상세에는 사이트가 넣은
'AI 3줄 요약' 같은 상자가 있어 (주최 측 글이 아니다) 반드시 빼고 판정한다.
"""
from __future__ import annotations

import re

from .. import classify, dates, net

NAME = "contestkorea"
LIST_URL = "https://www.contestkorea.com/sub/list.php"
VIEW_URL = "https://www.contestkorea.com/sub/view.php?int_gbn=1&Txt_bcode={field}&str_no={id}"
DELAY = 0.7
OPEN = ("접수중", "마감임박", "접수예정")
SITE_BOXES = "h2[class^=tip], p[class^=tip_box]"
# 문학 · 네이밍 · 과학IT · 미술디자인웹툰 · 음악 · 사진영상 · 아이디어 · 다양한 분야 (스포츠 · 요리/오디션 제외)
FIELDS = ("030110001", "030210001", "030310001", "030610001", "030810001", "030910001", "031210001", "031810001")
QUIET_PAGES = 5          # 접수 중인 공고가 없는 쪽이 이만큼 이어지면 그 분야는 끝난 것으로 본다


def parse_list(html: str) -> tuple[list[dict], int] | None:
    """(접수 중인 공고, 쪽에 있던 공고 수). 구조를 못 읽으면 None."""
    box = net.soup_of(html).select_one("div.list_style_2 > ul")
    if box is None:
        return None
    rows, seen = [], 0
    for item in box.find_all("li", recursive=False):
        link = item.select_one("div.title a[href*=str_no]")
        name = link.select_one("span.txt") if link else None
        if name is None:
            continue
        seen += 1
        state = item.select_one("span.condition")
        if state is None or state.get_text(strip=True) not in OPEN:
            continue
        number = re.search(r"str_no=(\d+)", link["href"])
        field = re.search(r"Txt_bcode=(\d+)", link["href"])
        host = item.select_one("li.icon_1")
        rows.append({
            "id": number.group(1),
            "field": field.group(1) if field else FIELDS[-1],
            "title": re.sub(r"\s+", " ", name.get_text(" ", strip=True)),
            "host": re.sub(r"^주최\s*\.\s*", "", host.get_text(" ", strip=True)) if host else "",
        })
    return rows, seen


def read_info(soup) -> dict[str, str]:
    """상세 위쪽의 정보 표 → '라벨 → 값'. 링크는 '홈페이지:link' 로 따로 담는다."""
    info = {}
    for row in soup.select("div.view_top_area table tr"):
        label, value = row.select_one("th"), row.select_one("td")
        if label is None or value is None:
            continue
        name = re.sub(r"\s+", "", label.get_text())
        info[name] = re.sub(r"\s+", " ", value.get_text(" ", strip=True))
        link = value.select_one("a[val2]")
        if link is not None and link["val2"].startswith("http"):
            info[name + ":link"] = link["val2"].strip()
    return info


def parse_detail(html: str, candidate: dict, page_url: str) -> tuple[dict | None, str]:
    """(레코드, 제외 사유)."""
    lines = net.body_lines(html, "div.view_detail_area div.txt", drop=SITE_BOXES)
    text = "\n".join(lines)
    info = read_info(net.soup_of(html))
    if "접수기간" not in info:
        net.note_odd_page()
    ok, caution, reason = classify.judge(text, candidate["title"])
    if not ok:
        return None, reason
    period = dates.find_dates(info.get("접수기간", ""))
    if not period:
        return None, "접수기간 없음"
    start = period[0] if len(period) > 1 else None
    deadline, split, doubt = classify.true_deadline(text, start, period[-1])

    # '5,000,000만원' 은 원을 만원으로 잘못 적은 것이다 (500억 원짜리 공모전은 없다)
    award = re.sub(r"(?<![\d,])(\d[\d,]{5,})\s*만\s*원", lambda m: f"{int(m.group(1).replace(',', '')) // 10000}만원",
                   info.get("시상내역", ""))
    typo = award != info.get("시상내역", "")
    total = re.search(r"총상금\s*:\s*([^/)]+)", award)
    first = re.search(r"1위\s*:\s*([^/)]+)", award)
    prize = classify.parse_won(total.group(1)) if total else classify.body_prize(text)
    target = re.sub(r"^해당자\s*▶\s*", "", info.get("참가대상", "")).strip()
    target = re.sub(r"^\(\s*(.*?)\s*\)$", r"\1", target)
    limit = classify.eligibility(text)
    host = candidate["host"] or info.get("주최.주관", "") or "미상"
    fee = info.get("참가비용", "")
    notes, badges = classify.ai_notes(caution)
    notes += [split] if split else []
    return {
        "id": f"ck-{candidate['id']}",
        "title": candidate["title"],
        "host": host,
        "hostType": classify.host_type(host),
        "cat": classify.kr_category(candidate["title"], ""),
        "start": start,
        "deadline": deadline,
        "prizeTotal": prize,
        "topPrize": f"1등 {first.group(1).strip()}" if first else "" if prize else "공고 확인 필요",
        "prizeNote": classify.mixed_prize(lines),
        "rights": classify.rights_quotes(lines),
        "who": limit[0] if limit else target or "공고 확인",
        "whoType": limit[1] if limit else classify.who_type(target),
        "bonus": [],
        **({"fee": "paid", "feeText": fee[:40]} if re.search(r"유료|[\d,]+\s*(?:만\s*)?원", fee) and "무료" not in fee else {}),
        "note": " ".join(notes),
        "url": net.notice_url(info.get("홈페이지:link"), page_url),
        "listing": page_url,
        "tags": badges,
        "verify": ([] if prize and not typo else ["prize"]) + (["deadline"] if doubt else []),
        "source": NAME,
    }, ""


def fetch(pages: int = 40) -> list[dict]:
    found: dict[str, dict] = {}
    for field in FIELDS:
        quiet = 0
        for page in range(1, pages + 1):
            html = net.fetch_text(LIST_URL, params={"int_gbn": 1, "Txt_bcode": field, "page": page})
            net.pause(DELAY)
            parsed = parse_list(html) if html is not None else None
            if parsed is None:
                net.note_missed(net.MAX_DEAD)
                if html is not None:
                    net.warn(f"콘테스트코리아 목록({field} {page}쪽)을 읽지 못했습니다 — 페이지 구조가 바뀐 것 같습니다")
                break
            rows, seen = parsed
            for row in rows:
                found.setdefault(row["id"], row)
            quiet = 0 if rows else quiet + 1
            if not seen or quiet >= QUIET_PAGES:
                break
        else:
            net.warn(f"콘테스트코리아 목록({field})이 {pages}쪽을 넘습니다 — 뒤쪽 공모전을 읽지 못했습니다")
    if not found:
        net.warn("콘테스트코리아에서 접수 중인 공모전을 한 건도 찾지 못했습니다")
    return net.read_all(found.values(), lambda row: VIEW_URL.format(**row), parse_detail, "콘테스트코리아", DELAY, "ck-")
