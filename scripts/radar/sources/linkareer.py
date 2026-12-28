"""링커리어 공모전 (국내 주 소스).

목록 페이지의 __NEXT_DATA__ 에 든 Apollo 캐시에서 활동(Activity) 노드를 읽고,
상금 · 대상 · 접수기간은 상세 페이지의 정보 패널에서 읽는다.
"""
from __future__ import annotations

import json
import re

from .. import classify, dates, net

NAME = "linkareer"
LIST_URL = "https://linkareer.com/list/contest"
DETAIL_URL = "https://linkareer.com/activity/{id}"
DELAY = 1.0          # 이 사이트의 robots.txt 가 요청 사이 1초를 요구한다 (Crawl-delay: 1)
PANEL_LABELS = ("참여대상", "시상규모", "접수기간", "홈페이지", "활동혜택", "공모분야", "추가혜택")


def parse_list(html: str, today: str) -> tuple[list[dict], int] | None:
    """(AI 공모전 후보, 페이지에 있던 활동 수). 구조를 못 읽으면 None."""
    tag = net.soup_of(html).select_one("script#__NEXT_DATA__")
    if tag is None or not tag.string:
        return None
    try:
        cache = json.loads(tag.string)["props"]["pageProps"]["__APOLLO_STATE__"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return None

    candidates, seen = [], 0
    for key, node in cache.items():
        if not key.startswith("Activity:") or not isinstance(node, dict):
            continue
        title = (node.get("title") or "").strip()
        if not title or not node.get("id"):
            continue
        seen += 1
        close = dates.iso_from_any(node.get("recruitCloseAt"))
        if close and close < today:
            continue
        ai_in_title = classify.has_ai_word(title)
        # 제목에 AI가 없어도 창작 공모전이면 본문에 AI 부문이 있는지 확인해 본다.
        if not ai_in_title and not classify.CREATIVE_TITLE.search(title):
            continue
        candidates.append({
            "id": str(node["id"]),
            "title": title,
            "host": (node.get("organizationName") or "").strip(),
            "close": close,
            "ai_in_title": ai_in_title,
            # 얼마나 알려진 공모전인지 가늠하는 참고값 (경쟁 정도의 간접 지표)
            "views": node.get("viewCount") if isinstance(node.get("viewCount"), int) else None,
            "scraps": node.get("scrapCount") if isinstance(node.get("scrapCount"), int) else None,
        })
    return candidates, seen


def read_panel(text: str) -> dict[str, str]:
    """본문 줄 목록에서 '라벨 → 값' 을 잘라낸다. 라벨은 줄 하나를 통째로 차지한다."""
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    starts: dict[str, int] = {}
    for index, line in enumerate(lines):
        if line in PANEL_LABELS and line not in starts:
            starts[line] = index
    ordered = sorted(starts.items(), key=lambda item: item[1])
    panel = {}
    for n, (label, index) in enumerate(ordered):
        if n + 1 < len(ordered):
            end = ordered[n + 1][1]
        else:
            # 마지막 라벨 뒤에는 본문이 이어진다. 값이 어디서 끝나는지 알 수 없으므로
            # 한 줄만 받는다 (날짜는 시작 · 끝이 줄로 나뉘는 경우가 있어 세 줄).
            end = index + 1 + (3 if label == "접수기간" else 1)
        panel[label] = " ".join(lines[index + 1:min(end, index + 9, len(lines))])
    return panel


def parse_detail(html: str, candidate: dict, page_url: str) -> tuple[dict | None, str]:
    """(레코드, 제외 사유). 제외 사유는 제목에 AI가 있었는데 뺀 경우에만 채운다."""
    text = net.soup_of(html).get_text("\n", strip=True)
    is_ai, reason = classify.ai_contest(text)
    if not is_ai:
        return None, reason if candidate["ai_in_title"] else ""
    welcome = False
    if not candidate["ai_in_title"] and not classify.has_ai_track(text):
        if not classify.ai_welcome(text):
            return None, ""                            # 근거가 부족한 '혹시나' 후보
        welcome = True                                 # AI 전용은 아니지만 AI 작품도 받는다

    panel = read_panel(text)
    period = dates.find_dates(panel.get("접수기간", ""))
    start = period[0] if period else None
    deadline = period[-1] if len(period) > 1 else candidate["close"]
    deadline, split, doubt = classify.true_deadline(text, start, deadline)
    if not deadline:
        return None, ""

    prize_text = panel.get("시상규모", "").strip()
    prize = classify.parse_won(prize_text)
    top = re.search(r"(?:대상|1등|최우수상)\s*[:：]?\s*([\d,]+\s*만?\s*원)", text)
    homepage = re.search(r"https?://[^\s\"'<>]+", panel.get("홈페이지", ""))
    target = panel.get("참여대상", "").strip()
    field = panel.get("공모분야", "").strip()
    host = candidate["host"] or "미상"
    limit = classify.eligibility(text)
    lines = net.body_lines(html, "article#DETAIL")
    notes = (["AI로 만든 작품도 받는다고 공고에 적혀 있어요."] if welcome else []) + ([split] if split else [])
    # 활동혜택('입사 시 가산점, 전시기회')과 추가혜택(자유 서술)을 함께 부가 혜택으로 본다.
    perks = [part.strip() for part in re.split(r"[,·]", panel.get("활동혜택", "")) if part.strip()]
    perks = [perk for perk in perks if perk not in ("기타", "상장 수여")]
    if panel.get("추가혜택", "").strip():
        perks.append(panel["추가혜택"].strip())

    if top:
        top_prize = f"1등 {re.sub(r'\s+', ' ', top.group(1)).strip()}"
    elif prize:
        top_prize = ""                                 # 총액만 아는 경우 — 같은 말을 두 번 쓰지 않는다
    else:
        top_prize = "공고 확인 필요"

    return {
        "id": f"lk-{candidate['id']}",
        "title": candidate["title"],
        "host": host,
        "hostType": classify.host_type(host),
        "cat": classify.kr_category(candidate["title"], field),
        "start": start,
        "deadline": deadline,
        "prizeTotal": prize,
        "topPrize": top_prize,
        "prizeNote": classify.mixed_prize(lines),
        "rights": classify.rights_quotes(lines),
        "who": limit[0] if limit else target or "공고 확인",
        "whoType": limit[1] if limit else classify.who_type(target),
        "bonus": perks,
        "note": " ".join(notes),
        "url": net.notice_url(homepage.group(0).rstrip(".,)") if homepage else None, page_url),
        "listing": page_url,
        "tags": ([classify.AI_WELCOME_TAG] if welcome else []) + [word for word in re.split(r"[\s/,]+", field) if word][:3],
        "verify": ([] if prize else ["prize"]) + (["deadline"] if doubt else []),
        "views": candidate.get("views"),
        "scraps": candidate.get("scraps"),
        "source": NAME,
    }, ""


def fetch(pages: int = 20) -> list[dict]:
    today = dates.today_kst().isoformat()
    candidates: dict[str, dict] = {}
    for page in range(1, pages + 1):
        html = net.fetch_text(LIST_URL, params={"page": page})
        if html is None:
            break
        parsed = parse_list(html, today)
        if parsed is None:
            net.warn(f"링커리어 목록 {page}쪽을 읽지 못했습니다 — 페이지 구조가 바뀐 것 같습니다")
            break
        found, seen = parsed
        if not seen:
            if page == 1:
                net.warn("링커리어 목록 첫 쪽에 공모전이 없습니다")
            break                                      # 목록의 끝
        for candidate in found:
            candidates.setdefault(candidate["id"], candidate)
        net.pause(DELAY)

    records, dropped = [], []
    for candidate in candidates.values():
        net.pause(DELAY)
        url = DETAIL_URL.format(id=candidate["id"])
        html = net.fetch_text(url)
        if html is None:
            continue
        record, reason = parse_detail(html, candidate, url)
        if record:
            records.append(record)
        elif reason:
            dropped.append(f"{candidate['title'][:24]}({reason})")
    if dropped:
        print(f"   AI 공모전이 아니라서 제외 {len(dropped)}건: " + ", ".join(dropped[:4]))
    if candidates and not records:
        net.warn(f"링커리어 후보 {len(candidates)}건에서 한 건도 만들지 못했습니다")
    return records
