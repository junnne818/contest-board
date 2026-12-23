#!/usr/bin/env bash
# 커밋을 원격에 올린다. 그사이 원격이 바뀌었으면 받아서 그 위에 얹고 다시 시도한다.
# 강제 푸시는 하지 않는다 — 사람이 올린 커밋을 지우는 일이 없어야 한다.
set -euo pipefail

branch="${1:-$(git rev-parse --abbrev-ref HEAD)}"

for attempt in 1 2 3 4 5; do
  if git push origin "HEAD:${branch}"; then
    exit 0
  fi
  echo "푸시 실패 (${attempt}/5) — 원격 변경을 받아 다시 시도합니다"
  sleep $((attempt * 3))
  git fetch origin "${branch}"
  if ! git rebase "origin/${branch}"; then
    git rebase --abort
    echo "원격 변경과 자동으로 합치지 못했습니다. 다음 실행에서 다시 수집합니다."
    exit 1
  fi
done

echo "다섯 번 시도했지만 올리지 못했습니다."
exit 1
