#!/usr/bin/env bash
# main 의 최신 커밋을 사이트용 브랜치(gh-pages)에 그대로 복사한다.
# GitHub Pages 는 gh-pages 를 읽어 사이트를 만든다.
# gh-pages 는 사본이라 직접 고치지 않는다 — 직접 고친 내용은 여기서 덮어쓴다(그래서 강제 푸시).
set -euo pipefail

for attempt in 1 2 3 4 5; do
  if git fetch origin main && git push --force origin "FETCH_HEAD:refs/heads/gh-pages"; then
    exit 0
  fi
  echo "사이트 반영 실패 (${attempt}/5) — 다시 시도합니다"
  sleep $((attempt * 3))
done

echo "사이트용 브랜치에 올리지 못했습니다."
exit 1
