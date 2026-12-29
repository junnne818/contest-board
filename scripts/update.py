#!/usr/bin/env python3
"""공모전 데이터 갱신.

  python scripts/update.py                 수집 → data/kr.js, data/global.js 갱신
  python scripts/update.py --dry-run       파일을 쓰지 않고 결과만 출력
  python scripts/update.py --manual-only   수집 없이 data/manual.*.json 만 다시 반영
  python scripts/update.py --stamp-only    화면 파일을 고친 뒤 HTML 의 캐시 버전만 다시 찍기
  python scripts/update.py --only kr       한 페이지만
  python scripts/update.py --skip devpost  특정 소스 제외 (여러 번 쓸 수 있음)

데이터 파일이 .json 이 아니라 .js 인 이유: 브라우저는 file:// 로 연 페이지에서
fetch() 로 로컬 JSON 을 읽지 못한다. <script src> 는 읽을 수 있어서, 같은 파일로
'더블클릭해서 열기'와 '웹에 배포하기'가 모두 된다.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from radar import dates, net, pipeline, sources  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않는다")
    parser.add_argument("--manual-only", action="store_true", help="수집하지 않고 보정 파일만 다시 반영한다")
    parser.add_argument("--stamp-only", action="store_true", help="css · js 주소의 캐시 버전과 검색용 목록만 다시 쓴다")
    parser.add_argument("--only", choices=sorted(pipeline.PAGES), help="한 페이지만 갱신한다")
    parser.add_argument("--skip", action="append", default=[], metavar="SOURCE", help="건너뛸 소스 이름")
    parser.add_argument("--force", action="store_true", help="건수가 절반 아래로 줄어도 기록한다")
    parser.add_argument("--linkareer-pages", type=int, default=60, help="링커리어 목록 조회 쪽수")
    parser.add_argument("--festival-limit", type=int, default=120, help="aifilmcontests 상세 조회 최대 건수")
    parser.add_argument("--devpost-pages", type=int, default=6, help="Devpost 목록 조회 쪽수")
    parser.add_argument("--devpost-min-cash", type=int, default=sources.devpost.MIN_CASH,
                        help="이 금액(USD) 미만 상금의 해커톤은 제외한다")
    args = parser.parse_args()

    if args.stamp_only:
        for page in pipeline.PAGES.values():
            pipeline.stamp_assets(pipeline.ROOT / page.html)
            bundle = pipeline.read_bundle(pipeline.ROOT / "data" / page.bundle) or {}
            pipeline.write_plain(pipeline.ROOT / page.html, bundle.get("contests", []), dates.today_kst().isoformat())
        return 0

    today = dates.today_kst().isoformat()
    options = {
        "linkareer": {"pages": args.linkareer_pages},
        "aifilmcontests": {"limit": args.festival_limit},
        "devpost": {"pages": args.devpost_pages, "min_cash": args.devpost_min_cash},
    }
    modules = {"kr": sources.KR, "global": sources.GLOBAL}
    data = pipeline.ROOT / "data"
    state = pipeline.load_state(data / "state.json")
    health = pipeline.load_health(data / "state.json")
    tracked_since = health["trackedSince"] or today

    print(f"공모전 데이터 갱신 · 기준일 {today} (KST)")
    ok = True
    ran: set[str] = set()
    failed: set[str] = set()
    held: list[str] = []
    # 해외를 먼저 한다. 국내에서 열리는 해외 등록 대회를 국내 목록에도 싣기 때문이다.
    for key, page in reversed(pipeline.PAGES.items()):
        if args.only and args.only != key:
            continue
        page_failed: set[str] = set()
        all_failed = False
        if args.manual_only:
            previous = pipeline.read_bundle(data / page.bundle) or {}
            auto = [r for r in previous.get("contests", []) if r.get("source") != "manual"]
        else:
            print(f"\n── {page.label} 수집 ──")
            auto, page_failed, partial = sources.collect(modules[key], options, set(args.skip))
            before = pipeline.read_bundle(data / page.bundle)
            names = {m.NAME for m in modules[key] if m.NAME not in args.skip}
            thin = set() if args.force else pipeline.shrunken(
                auto, before, today, page.grace_days) & names - page_failed
            if thin:                                   # 일부만 읽힌 소스는 못 읽은 만큼 직전 수집분으로 메운다
                net.warn(f"{', '.join(sorted(thin))} 에서 읽은 건수가 직전의 절반에 못 미칩니다 — 못 읽은 것은 직전 수집분을 씁니다")
                page_failed |= thin
            kept = pipeline.fill_gaps(auto, before, set(partial) - page_failed, net.ids_read)
            if kept:
                print(f"  · 일부를 못 읽은 소스({', '.join(sorted(partial))})에서 확인 못 한 직전 수집분 {len(kept)}건을 유지")
                auto = auto + kept
            ran |= names
            all_failed = bool(names) and names <= page_failed
            # 한두 쪽은 흔한 일시 장애다. 그보다 많이 못 읽었으면 실패로 세어, 이어지면 사람에게 알린다.
            failed |= page_failed | {name for name, gaps in partial.items() if gaps >= net.MAX_DEAD}
        if key == "kr":
            moved = pipeline.held_in_korea(pipeline.read_bundle(data / pipeline.PAGES["global"].bundle))
            abroad = {m.NAME for m in modules["global"]}
            auto = [r for r in auto if r.get("source") not in abroad] + moved
            print(f" · 해외 목록에서 국내 개최 대회 {len(moved)}건을 함께 싣습니다")
        for twin in pipeline.PAGES.values():
            if twin is not page:
                pipeline.cross_check(auto, pipeline.read_bundle(data / twin.bundle), state)
        written = pipeline.build(page, auto, today=today, state=state, dry_run=args.dry_run, force=args.force,
                                 failed=page_failed, tracked_since=tracked_since,
                                 all_failed=all_failed, recollected=not args.manual_only)
        if not written:
            held.append(page.label)
        ok &= written

    persistent = pipeline.note_health(health, ran, failed, today)
    if not args.dry_run:
        pipeline.prune_state(state, today)
        pipeline.save_state(data / "state.json", state, health)

    if net.warnings:
        print(f"\n경고 {len(net.warnings)}건:")
        for message in net.warnings:
            print("  -", message)
    print("\n완료." if ok else "\n일부 페이지를 갱신하지 않았습니다.")
    report(today, held, failed, persistent)
    return 0 if ok else 1


def report(today: str, held: list[str], failed: set[str], persistent: list[str]) -> None:
    """사람이 봐야 할 문제가 있는지 정리한다.

    update-report.md 는 Actions 가 이슈 본문으로 쓴다. 한 번의 소스 실패는 일시
    장애로 보고 알리지 않는다 (직전 수집분으로 메워지므로 화면도 멀쩡하다).
    """
    alert = bool(held or persistent)
    lines = [f"기준일 {today} (KST)", ""]
    if held:
        lines.append(f"- **{', '.join(held)} 목록을 갱신하지 않았습니다.** 수집 건수가 직전의 절반 아래로 줄었습니다. "
                     "소스 사이트의 구조가 바뀌었거나 접속이 막힌 것으로 보입니다. 화면에는 직전 목록이 그대로 보입니다.")
    if persistent:
        lines.append(f"- **{', '.join(persistent)}** 소스가 {pipeline.ALERT_AFTER_FAILS}회 이상 연달아 실패했습니다. "
                     "이 소스의 대회는 예전 수집분으로 보이고 있으며, 마감이 지나면 하나씩 빠집니다.")
    once = sorted(failed - set(persistent))
    if once:
        lines.append(f"- {', '.join(once)} 소스가 이번에 실패했습니다 (1회 — 일시 장애일 수 있어 지켜봅니다).")
    if net.warnings:
        lines += ["", "경고:"] + [f"- {message}" for message in net.warnings[:20]]
    if not alert and not once and not net.warnings:
        lines.append("- 문제 없음.")
    if alert:
        lines += ["", "조치: Actions 탭의 **소스 점검** 을 실행하면 어느 사이트가 문제인지 바로 보입니다. "
                  "다음 실행이 정상이면 이 이슈는 자동으로 닫힙니다."]
    (pipeline.ROOT / "update-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"alert={'true' if alert else 'false'}\n")


if __name__ == "__main__":
    raise SystemExit(main())
