"""소스 목록. 새 소스는 모듈을 만들고 아래 표에 한 줄을 더한다.

각 모듈은 NAME 과 fetch(**옵션) 을 내놓는다. fetch 는 레코드 리스트를 돌려주며,
실패하면 net.warn 으로 경고를 남기고 빈 리스트를 돌려준다 (collect 가 이를 실패로 센다).
"""
from __future__ import annotations

from .. import net
from . import aifactory, aifilmcontests, devpost, linkareer, melies, wevity

KR = (linkareer, wevity, aifactory)
GLOBAL = (aifilmcontests, devpost, melies)

# 애초에 영상·이미지 창작 대회만 싣는 소스. 제목 검사 없이 통과시킨다.
# ('Chroma Awards' 처럼 이름만으로는 창작 대회인지 알 수 없는 영화제가 있다.)
CREATIVE_ONLY = {aifilmcontests.NAME, melies.NAME, "manual"}


def collect(modules, options: dict, skip: set[str]) -> tuple[list[dict], set[str]]:
    """소스를 차례로 돌린다. (레코드, 실패한 소스 이름) 을 돌려준다.

    한 소스에서 예외가 나도 나머지는 계속한다. '실패'는 예외가 났거나, 경고를
    남기고 한 건도 못 가져온 경우다. 조건에 맞는 대회가 없어서 0건인 것은
    실패가 아니다 (경고가 없다).
    """
    records: list[dict] = []
    failed: set[str] = set()
    for module in modules:
        if module.NAME in skip:
            print(f" · {module.NAME} 건너뜀")
            continue
        print(f" · {module.NAME}")
        warned_before = len(net.warnings)
        try:
            found = module.fetch(**options.get(module.NAME, {}))
        except Exception as error:                     # noqa: BLE001 — 소스 격리가 목적
            net.warn(f"{module.NAME} 수집 중 오류: {type(error).__name__}: {error}")
            found = []
        if not found and len(net.warnings) > warned_before:
            failed.add(module.NAME)
            print("   실패 — 직전 수집분을 그대로 둡니다")
        else:
            print(f"   {len(found)}건")
        records.extend(found)
    return records, failed
