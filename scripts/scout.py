#!/usr/bin/env python3
"""새 소스 후보 점검. 수집기를 만들기 전에 '여기서 읽히는가'부터 확인한다.

  python scripts/scout.py https://example.com/list [주소 …] [--dump 폴더]

주소마다 robots.txt 가 허용하는지, 응답 코드와 크기, 페이지에 어떤 구조가
들었는지를 한 줄로 보여준다. GitHub Actions 의 '소스 점검'에서 주소를 넣어
돌리면 GitHub 서버에서 막히는 사이트인지 미리 알 수 있다.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlsplit

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from radar import net  # noqa: E402


def robots_verdict(url: str) -> str:
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        response = requests.get(robots_url, headers=net.HEADERS, timeout=net.TIMEOUT)
    except requests.RequestException as error:
        return f"robots 못 읽음({type(error).__name__})"
    if response.status_code == 404:
        return "robots 없음"
    if not response.ok or "<html" in response.text[:300].lower():
        return f"robots 못 읽음(HTTP {response.status_code})"
    parser = robotparser.RobotFileParser()
    parser.parse(response.text.splitlines())
    allowed = parser.can_fetch("*", url)
    delay = parser.crawl_delay("*")
    return ("robots 허용" if allowed else "robots 금지") + (f", 간격 {delay}초" if delay else "")


def look(url: str, dump: Path | None, index: int) -> str:
    try:
        response = requests.get(url, headers=net.HEADERS, timeout=net.TIMEOUT)
    except requests.RequestException as error:
        return f"요청 실패({type(error).__name__})"
    body = response.text if response.content else ""
    if dump is not None:
        dump.mkdir(parents=True, exist_ok=True)
        (dump / f"{index:02d}-{urlsplit(url).netloc}.html").write_bytes(response.content)
    title = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
    marks = [name for name, needle in (("NEXT_DATA", "__NEXT_DATA__"), ("NUXT", "__NUXT__"),
                                       ("JSON-LD", "application/ld+json"))
             if needle in body]
    kind = response.headers.get("content-type", "?").split(";")[0]
    return (f"HTTP {response.status_code} · {kind} · {len(response.content):,}B · "
            f"링크 {len(re.findall(r'<a[ >]', body))}개 · 'AI' {len(re.findall(r'AI', body))}번"
            + (f" · {'/'.join(marks)}" if marks else "")
            + (f" · 제목 '{re.sub(r'\\s+', ' ', title.group(1)).strip()[:40]}'" if title else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description="새 소스 후보 점검")
    parser.add_argument("urls", nargs="+")
    parser.add_argument("--dump", type=Path, help="받은 페이지를 이 폴더에 저장")
    args = parser.parse_args()
    for index, url in enumerate(args.urls, 1):
        print(f"[{index}] {url}")
        print(f"    {robots_verdict(url)}")
        print(f"    {look(url, args.dump, index)}")
        net.pause()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
