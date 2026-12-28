#!/usr/bin/env bash
# 자동 갱신에 사람이 봐야 할 문제가 생기면 이슈를 하나 열고, 정상으로 돌아오면 닫는다.
# 이슈가 열리면 GitHub 가 저장소 주인에게 알림(메일 · 앱)을 보낸다.
#
#   ALERT    update.py 가 알림이 필요하다고 판단했는가 (true/false)
#   OUTCOME  수집 단계의 결과 (success/failure/…)
#   DRILL    true 면 알림 시험: 문제가 없어도 이슈를 연다
#   GH_TOKEN, GITHUB_REPOSITORY 는 Actions 가 넣어 준다.
set -u

LABEL="auto-update"
TITLE="자동 갱신 점검 필요"
RUN_URL="${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID:-}"

body_file="$(mktemp)"
if [ "${DRILL:-false}" = "true" ]; then
  ALERT=true
  TITLE="[시험] $TITLE"
  { echo "알림 시험입니다. 실제 문제는 없습니다."; echo; echo "이 알림을 받았다면 문제가 생겼을 때도 같은 방식으로 받게 됩니다. 다음 정상 실행이 이 이슈를 닫습니다."; } > "$body_file"
elif [ -s update-report.md ]; then
  cat update-report.md > "$body_file"
else                                   # 보고서도 못 쓰고 멈춘 경우
  { echo "수집 스크립트가 끝까지 실행되지 못했습니다."; echo; echo '```'; tail -n 30 update.log 2>/dev/null; echo '```'; } > "$body_file"
fi
# 같은 문제로 이틀마다 댓글이 쌓이지 않게, 무슨 문제인지 지문을 남기고 달라졌을 때만 다시 알린다.
print_of="$(grep -E '^- \*\*' "$body_file" | sort | sha256sum | cut -c1-12)-${OUTCOME:-}"
printf '\n실행 기록: %s\n<!-- problem:%s -->\n' "$RUN_URL" "$print_of" >> "$body_file"

open_issue="$(gh issue list --label "$LABEL" --state open --json number --jq '.[0].number // empty' 2>/dev/null || true)"

if [ "${ALERT:-false}" = "true" ] || [ "${OUTCOME:-success}" != "success" ]; then
  gh label create "$LABEL" --color D93F0B --description "자동 갱신 문제" --force >/dev/null 2>&1 || true
  if [ -n "$open_issue" ]; then
    if gh issue view "$open_issue" --json body,comments --jq '.body, .comments[].body' 2>/dev/null | grep -q "problem:$print_of"; then
      echo "이미 알린 문제라 다시 알리지 않습니다."
    else
      gh issue comment "$open_issue" --body-file "$body_file"
    fi
  else
    gh issue create --title "$TITLE" --label "$LABEL" --body-file "$body_file"
  fi
elif [ -n "$open_issue" ]; then
  gh issue close "$open_issue" --comment "정상으로 돌아왔습니다. ($(TZ=Asia/Seoul date +%F)) $RUN_URL"
fi
