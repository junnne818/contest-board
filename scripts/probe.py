#!/usr/bin/env python3
"""소스 점검. 각 사이트에 한두 번만 요청해 '닿는지 · 읽히는지'를 확인한다.

  python scripts/probe.py

데이터 파일은 건드리지 않는다. 수집 건수가 갑자기 줄었을 때, 또는 새 환경
(CI · 다른 네트워크)에서 처음 돌리기 전에 쓴다. 한 곳이라도 못 읽으면 1 로 끝난다.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from radar import dates, net  # noqa: E402
from radar.sources import aifactory, aifilmcontests, cine21, contestkorea, devpost, linkareer, wevity  # noqa: E402

TODAY = dates.today_kst().isoformat()


def check_linkareer() -> str:
    html = net.fetch_text(linkareer.LIST_URL, params={"page": 1}, attempts=1)
    parsed = linkareer.parse_list(html, TODAY) if html else None
    if parsed is None:
        raise RuntimeError("목록 구조를 읽지 못함")
    candidates, seen = parsed
    if not seen:
        raise RuntimeError("목록이 비어 있음")
    detail = ""
    if candidates:
        url = linkareer.DETAIL_URL.format(id=candidates[0]["id"])
        page = net.fetch_text(url, attempts=1)
        labels = linkareer.read_panel(net.soup_of(page).get_text("\n", strip=True)) if page else {}
        if not labels:
            raise RuntimeError("상세 페이지의 정보 패널을 읽지 못함")
        detail = f", 상세 패널 항목 {len(labels)}개"
    return f"첫 쪽 활동 {seen}건, 접수 중 {len(candidates)}건{detail}"


def check_wevity() -> str:
    html = net.fetch_text(wevity.BASE, params={"c": "find", "s": 1, "gub": 1, "sp": "name", "sw": "AI",
                                               "gbn": "list", "mode": "ing", "gp": 1}, attempts=1)
    rows = wevity.parse_list(html) if html else None
    if not rows:
        raise RuntimeError("검색 목록을 읽지 못함")
    candidates = wevity.pick(rows)
    if not candidates:
        raise RuntimeError("첫 쪽에 AI 공모전 후보가 없음")
    url = wevity.VIEW_URL.format(id=candidates[0]["id"])
    detail = net.fetch_text(url, attempts=1)
    if not detail or "접수기간" not in wevity.read_info(net.soup_of(detail)):
        raise RuntimeError("상세 페이지에서 접수기간을 읽지 못함")
    return f"첫 쪽 {len(rows)}건 중 후보 {len(candidates)}건, 상세 정보 표 확인"


def check_contestkorea() -> str:
    html = net.fetch_text(contestkorea.LIST_URL, params={"int_gbn": 1, "Txt_bcode": "030910001", "page": 1}, attempts=1)
    rows, seen = (contestkorea.parse_list(html) if html else None) or ([], 0)
    if not rows:
        raise RuntimeError("목록에서 접수 중인 공고를 읽지 못함")
    detail = net.fetch_text(contestkorea.VIEW_URL.format(**rows[0]), attempts=1)
    if not detail or not dates.find_dates(contestkorea.read_info(net.soup_of(detail)).get("접수기간", "")):
        raise RuntimeError("상세 페이지에서 접수기간을 읽지 못함")
    return f"첫 쪽 {seen}건 중 접수 중 {len(rows)}건, 상세 정보 표 확인"


def check_cine21() -> str:
    data = net.fetch_json(cine21.LIST_URL, params={"p": 1, "ca_name": "공개모집", "search": "s", "search_q": "출품"}, attempts=1)
    items = (data or {}).get("items")
    if not items:
        raise RuntimeError("목록 응답에 글이 없음")
    page = net.fetch_text(cine21.VIEW_URL.format(id=items[0]["wr_id"]), attempts=1)
    if not page or not net.body_lines(page, "div.board_view div.board_contents"):
        raise RuntimeError("상세 페이지의 본문을 읽지 못함")
    return f"첫 쪽 {len(items)}건, 상세 본문 확인"


def check_aifactory() -> str:
    html = net.fetch_text(aifactory.URL, attempts=1)
    records = aifactory.parse(html) if html else None
    if records is None:
        raise RuntimeError("카드 목록을 찾지 못함")
    return f"접수 중인 AI 대회 {len(records)}건"


def check_aifilmcontests() -> str:
    xml = net.fetch_text(aifilmcontests.SITEMAP, attempts=1)
    urls = aifilmcontests.parse_sitemap(xml or "")
    if not urls:
        raise RuntimeError("사이트맵에 대회 주소가 없음")
    html = net.fetch_text(urls[0], attempts=1)
    if not html or not net.find_type(net.jsonld(html), "Event"):
        raise RuntimeError("대회 페이지에 Event 정보가 없음")
    return f"대회 주소 {len(urls)}개, 첫 페이지 Event 확인"


def check_devpost() -> str:
    payload = net.fetch_json(devpost.API, params={"search": "ai", "status[]": "open",
                                                  "order_by": "deadline", "page": 1}, attempts=1)
    items = (payload or {}).get("hackathons")
    if not items:
        raise RuntimeError("응답에 해커톤이 없음")
    return f"첫 쪽 해커톤 {len(items)}건, 조건 통과 {len(devpost.parse_page(payload, TODAY))}건"


CHECKS = (
    ("linkareer", check_linkareer),
    ("wevity", check_wevity),
    ("contestkorea", check_contestkorea),
    ("cine21", check_cine21),
    ("aifactory", check_aifactory),
    ("aifilmcontests", check_aifilmcontests),
    ("devpost", check_devpost),
)


def main() -> int:
    failed = 0
    for name, check in CHECKS:
        before = len(net.warnings)
        try:
            print(f"  ok    {name:15s} {check()}")
        except Exception as error:                     # noqa: BLE001 — 점검은 끝까지 돌린다
            failed += 1
            reason = "; ".join(net.warnings[before:]) or str(error)
            print(f"  FAIL  {name:15s} {reason}")
    print(f"\n{len(CHECKS) - failed}/{len(CHECKS)} 소스 정상")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
