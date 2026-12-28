"""HTTP 요청과 JSON-LD 추출.

소스 파서는 여기 있는 함수로만 바깥과 통신한다. 요청이 실패해도 예외를
밖으로 던지지 않고 경고만 남긴다. 소스 하나가 죽어도 나머지 수집은
계속되어야 하기 때문이다.
"""
from __future__ import annotations

import json
import os
import re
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


def warn(message: str) -> None:
    warnings.append(message)
    print(f"  ! {message}")


def pause(seconds: float = PAUSE) -> None:
    time.sleep(seconds)


def _request(url: str, params: dict | None, attempts: int) -> requests.Response | None:
    host = urlsplit(url).netloc
    if _dead.get(host, 0) >= MAX_DEAD:                 # 멈춘 사이트를 기다리다 전체 작업이 시간 초과로 끊기지 않게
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
        return None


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


def body_lines(html: str, selector: str) -> list[str]:
    """공고 본문의 줄 목록. 한 문장 안의 굵은 글씨 같은 꾸밈 태그에서는 줄을 끊지 않는다.

    본문 영역을 못 찾으면 빈 목록이다. 페이지 전체를 읽으면 남의 자기소개서 같은 글이 섞인다.
    """
    body = soup_of(html).select_one(selector)
    if body is None:
        return []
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
