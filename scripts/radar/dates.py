"""날짜 도우미. 기준 시간대는 한국(KST, UTC+9, 서머타임 없음)이다."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def today_kst() -> date:
    return datetime.now(KST).date()


def iso_from_any(value) -> str | None:
    """epoch(초·밀리초) 또는 날짜 문자열을 YYYY-MM-DD 로 바꾼다."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 10_000_000_000 else value
        try:
            return datetime.fromtimestamp(seconds, KST).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    match = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value))
    return match.group(0) if match else None


def find_dates(text: str) -> list[str]:
    """'2026.01.05 ~ 2026.02.01' 같은 글에서 날짜를 순서대로 뽑는다."""
    found = []
    for y, m, d in re.findall(r"(20\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})", text or ""):
        try:
            found.append(date(int(y), int(m), int(d)).isoformat())
        except ValueError:
            continue
    return found
