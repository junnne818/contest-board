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


_END = re.compile(r"[~∼–—-]\s*(?:(20\d{2})\s*[.\-/년]\s*)?(\d{1,2})\s*[.\-/월]\s*(\d{1,2})")


def period_start(text: str) -> tuple[int, int] | None:
    """'~' 앞에 적힌 시작일의 (월, 일). 시작일이 없으면 None."""
    head = re.split(r"[~∼]", re.sub(r"\([^)]*\)", " ", text or ""))[0]
    found = re.findall(r"(\d{1,2})\s*[.\-/월]\s*(\d{1,2})(?!\d)", re.sub(r"20\d{2}\s*[.\-/년]", " ", head))
    return (int(found[-1][0]), int(found[-1][1])) if found else None


def period_end(text: str, start: str | None) -> str | None:
    """'2026. 12. 14.(월) ~ 12. 20.(일)' 의 끝 날짜. 끝에 연도가 없으면 시작일로 채운다."""
    text = re.sub(r"\([^)]*\)", " ", text or "")
    marks = [m for m in _END.finditer(text) if m.group(1) or "~" in m.group(0) or "∼" in m.group(0)]
    if not marks:
        return None
    y, m, d = marks[-1].groups()
    begin = date.fromisoformat(start) if start else today_kst()
    try:
        end = date(int(y or begin.year), int(m), int(d))
        if not y and end < begin:
            end = end.replace(year=end.year + 1)
    except ValueError:
        return None
    return end.isoformat()


def find_dates(text: str) -> list[str]:
    """'2026.01.05 ~ 2026.02.01' 같은 글에서 날짜를 순서대로 뽑는다."""
    found = []
    for y, m, d in re.findall(r"(20\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})", text or ""):
        try:
            found.append(date(int(y), int(m), int(d)).isoformat())
        except ValueError:
            continue
    return found
