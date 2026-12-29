"""소스 목록. 새 소스는 모듈을 만들고 아래 표에 한 줄을 더한다.

각 모듈은 NAME 과 fetch(**옵션) 을 내놓는다. fetch 는 레코드 리스트를 돌려주며,
실패하면 net.warn 으로 경고를 남기고 빈 리스트를 돌려준다 (collect 가 이를 실패로 센다).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .. import net
from . import aifactory, aifilmcontests, cine21, contestkorea, devpost, linkareer, wevity

KR = (linkareer, wevity, contestkorea, cine21, aifactory)
GLOBAL = (aifilmcontests, devpost)

# 애초에 영상·이미지 창작 대회만 싣는 소스. 제목 검사 없이 통과시킨다.
# ('Chroma Awards' 처럼 이름만으로는 창작 대회인지 알 수 없는 영화제가 있다.)
CREATIVE_ONLY = {aifilmcontests.NAME, "manual"}


def collect(modules, options: dict, skip: set[str]) -> tuple[list[dict], set[str], dict[str, int]]:
    """소스를 함께 돌린다. (레코드, 실패한 소스 이름, 일부를 못 읽은 소스 → 못 읽은 쪽 수) 를 돌려준다.

    한 소스에서 예외가 나도 나머지는 계속한다. '실패'는 예외가 났거나, 경고를
    남기고 한 건도 못 가져온 경우다. 조건에 맞는 대회가 없어서 0건인 것은
    실패가 아니다 (경고가 없다).
    """
    def run(module) -> tuple[list[dict], bool, int]:
        warned_before, missed_before, read_before = net.warned(), net.missed(), net.read_count()
        crashed = False
        try:
            found = module.fetch(**options.get(module.NAME, {}))
        except Exception as error:                     # noqa: BLE001 — 소스 격리가 목적
            net.warn(f"{module.NAME} 수집 중 오류: {type(error).__name__}: {error}")
            found, crashed = [], True
        # 상세를 읽어 보고 모두 뺀 것은 실패가 아니다. 실패로 보면 방금 뺀 공고가 직전 목록에서 되살아난다.
        nothing = not found and net.warned() > warned_before and net.read_count() == read_before
        return found, crashed or nothing, net.missed() - missed_before

    active = [module for module in modules if module.NAME not in skip]
    records: list[dict] = []
    failed: set[str] = set()
    partial: dict[str, int] = {}
    # 사이트가 서로 다르므로 동시에 읽는다. 한 사이트 안에서는 한 번에 하나씩, 쉬어 가며 읽는다.
    with ThreadPoolExecutor(max(1, len(active))) as pool:
        results = list(pool.map(run, active))
    for module, (found, broken, gaps) in zip(active, results):
        print(f" · {module.NAME}")
        if broken:
            failed.add(module.NAME)
            print("   실패 — 직전 수집분을 그대로 둡니다")
        else:
            print(f"   {len(found)}건" + (f" (못 읽은 쪽 {gaps}개)" if gaps else ""))
            if gaps:
                partial[module.NAME] = gaps
        records.extend(found)
    return records, failed, partial
