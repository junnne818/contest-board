"""HTTP 요청과 JSON-LD 추출.

소스 파서는 여기 있는 함수로만 바깥과 통신한다. 요청이 실패해도 예외를
밖으로 던지지 않고 경고만 남긴다. 소스 하나가 죽어도 나머지 수집은
계속되어야 하기 때문이다.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": os.environ.get(
        "RADAR_USER_AGENT",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}
TIMEOUT = 30          # 초
MAX_DEAD = 3          # 한 사이트가 이만큼 연달아 응답이 없으면 이번 실행에서는 더 묻지 않는다
PAUSE = 0.4           # 같은 사이트에 연달아 요청할 때 쉬는 시간(초)

# 실행 중 쌓인 경고. 번들의 _meta.warnings 로 나가 페이지 배너에 표시된다.
warnings: list[str] = []
_dead: dict[str, int] = {}      # 사이트별 연속 실패 횟수
_mine = threading.local()       # 지금 이 스레드(소스)가 남긴 경고 수 · 못 읽은 쪽 수 · 모양이 다른 쪽 수
ids_read: set[str] = set()      # 이번에 상세를 실제로 읽은 레코드 id. 읽고 뺀 공고를 직전 목록에서 되살리지 않는다


def warn(message: str) -> None:
    warnings.append(message)
    _mine.count = warned() + 1
    print(f"  ! {message}")


def warned() -> int:
    """이 소스가 지금까지 남긴 경고 수. 소스는 저마다 다른 스레드에서 돈다."""
    return getattr(_mine, "count", 0)


def missed() -> int:
    """이 소스가 읽지 못한 쪽 수. 0 이 아니면 결과가 완전하지 않다."""
    return getattr(_mine, "missed", 0)


def note_missed(count: int = 1) -> None:
    _mine.missed = missed() + count


def read_count() -> int:
    """이 소스가 제대로 읽은 상세 수."""
    return getattr(_mine, "read", 0)


def note_odd_page() -> None:
    """응답은 왔지만 있어야 할 자리(본문 · 정보 표)가 없는 쪽."""
    _mine.odd = getattr(_mine, "odd", 0) + 1


def pause(seconds: float = PAUSE) -> None:
    time.sleep(seconds)


def _request(url: str, params: dict | None, attempts: int) -> requests.Response | None:
    host = urlsplit(url).netloc
    if _dead.get(host, 0) >= MAX_DEAD:                 # 멈춘 사이트를 기다리다 전체 작업이 시간 초과로 끊기지 않게
        note_missed()
        return None
    last = ""
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, headers=HEADERS, params=params, timeout=TIMEOUT)
        except requests.RequestException as error:
            last = type(error).__name__
        else:
            if response.ok:
                _dead[host] = 0
                return response
            last = f"HTTP {response.status_code}"
            if response.status_code in (401, 403, 404, 410):
                break                                  # 다시 해도 같은 답이 온다
        if attempt < attempts:
            time.sleep(1.5 * attempt)
    warn(f"요청 실패 {url} ({last})")
    if last not in ("HTTP 404", "HTTP 410"):           # 글 하나가 지워진 것은 사이트 장애가 아니다
        note_missed()
        _dead[host] = _dead.get(host, 0) + 1
        if _dead[host] == MAX_DEAD:
            warn(f"{host} 이(가) 연달아 {MAX_DEAD}번 응답하지 않아 이번에는 더 요청하지 않습니다")
    return None


def fetch_text(url: str, params: dict | None = None, attempts: int = 3) -> str | None:
    response = _request(url, params, attempts)
    return response.text if response is not None else None


def fetch_json(url: str, params: dict | None = None, attempts: int = 3):
    response = _request(url, params, attempts)
    if response is None:
        return None
    try:
        return response.json()
    except ValueError:
        warn(f"JSON 아님 {url}")
        note_missed(MAX_DEAD)
        return None


ODD_SHARE = 0.3          # 상세의 이만큼이 못 알아볼 모양이면 사이트 구조가 바뀐 것으로 본다


def read_all(candidates, url_of, parse_detail, label: str, delay: float, prefix: str) -> list[dict]:
    """후보의 상세를 모두 읽어 레코드를 만든다.

    제목만 보고 버리지 않는다. 'AI 이야기가 나오는데 뺀' 공고는 전부 기록에 남겨,
    규칙이 놓친 것이 있는지 나중에 찾아볼 수 있게 한다.
    """
    candidates = list(candidates)
    records, dropped = [], []
    read = odd = 0
    for candidate in candidates:
        url = url_of(candidate)
        html = fetch_text(url)
        pause(delay)
        if html is None:
            continue
        read += 1
        before = getattr(_mine, "odd", 0)
        record, reason = parse_detail(html, candidate, url)
        if getattr(_mine, "odd", 0) > before:          # 본문을 못 찾았는데 실으면 AI 금지 규정도 못 본 채 싣게 된다
            odd += 1
            dropped.append(f"   뺌 [{label}] {candidate['title'][:40]} — 본문이나 정보 표를 못 찾음 {url}")
            continue
        ids_read.add(prefix + candidate["id"])
        if record:
            records.append(record)
        elif reason:
            dropped.append(f"   뺌 [{label}] {candidate['title'][:40]} — {reason} {url}")
    _mine.read = getattr(_mine, "read", 0) + read - odd
    if odd:
        note_missed()
    if odd > read * ODD_SHARE:
        warn(f"{label} 상세 {read}건 중 {odd}건에서 본문이나 정보 표를 찾지 못했습니다 — 페이지 구조가 바뀐 것 같습니다")
        note_missed(MAX_DEAD)
    elif read >= 20 and not records:
        warn(f"{label} 상세 {read}건에서 한 건도 만들지 못했습니다 — 페이지 구조가 바뀐 것 같습니다")
        note_missed(MAX_DEAD)
        ids_read.difference_update({prefix + c["id"] for c in candidates})     # 잘못 읽은 것이니 직전 수집분을 살린다
    print(f"   {label}: 상세 {len(candidates)}건 중 {read}건 확인, {len(records)}건 채택, AI가 언급됐지만 뺀 {len(dropped)}건\n" + "\n".join(dropped))
    return records


def notice_url(homepage: str | None, page_url: str) -> str:
    """공고로 바로 가는 주소. 홈페이지 칸이 기관 첫 화면이나 SNS 프로필이면 모음 사이트의 공고를 쓴다."""
    if not homepage:
        return page_url
    parts = urlsplit(homepage)
    front = re.fullmatch(r"/?(?:(?:ko|kr|en|main|home|index)(?:\.\w+)?/?)*", parts.path, re.I) and not parts.query
    profile = re.search(r"(?:instagram|facebook|youtube|x|threads)\.(?:com|net)$", parts.netloc) \
        and not re.search(r"/(?:p|reel|posts|watch)\b", parts.path)
    return page_url if front or profile else homepage


def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


_BLOCKS = ("p", "div", "li", "ul", "ol", "table", "tr", "td", "th", "section", "article", "dt", "dd",
           "h1", "h2", "h3", "h4", "h5", "h6", "blockquote")


def body_lines(html: str, selector: str, drop: str = "") -> list[str]:
    """공고 본문의 줄 목록. 한 문장 안의 굵은 글씨 같은 꾸밈 태그에서는 줄을 끊지 않는다.

    본문 영역을 못 찾으면 빈 목록이다. 페이지 전체를 읽으면 남의 자기소개서 같은 글이 섞인다.
    drop 은 본문 안에 모음 사이트가 끼워 넣은 상자의 선택자다 (주최 측이 쓴 글이 아니다).
    """
    body = soup_of(html).select_one(selector)
    if body is None:
        note_odd_page()
        return []
    for tag in body.select(drop) if drop else ():
        tag.decompose()
    for tag in body.find_all("br"):
        tag.replace_with("\n")
    for tag in body.find_all(_BLOCKS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    lines = (re.sub(r"\s+", " ", line).strip() for line in body.get_text("").split("\n"))
    return [line for line in lines if line]


def jsonld(html: str) -> list:
    """페이지에 든 JSON-LD 블록을 전부 읽어 리스트로 돌려준다."""
    blocks: list = []
    for tag in soup_of(html).select('script[type="application/ld+json"]'):
        raw = tag.string or tag.get_text()
        if not raw or not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        blocks.extend(data if isinstance(data, list) else [data])
    return blocks


def find_type(node, wanted: str) -> list[dict]:
    """JSON-LD 트리 어디에 있든 @type 이 wanted 인 노드를 모은다."""
    found: list[dict] = []

    def walk(value) -> None:
        if isinstance(value, dict):
            kind = value.get("@type")
            if kind == wanted or (isinstance(kind, list) and wanted in kind):
                found.append(value)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(node)
    return found
