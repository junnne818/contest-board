# 준키치 AI 공모전

지금 낼 수 있는 국내 AI 공모전과 해외 AI 영화제를 마감 빠른 순으로 보여주는 정적 사이트입니다.
서버와 빌드 과정이 없습니다. 파이썬 수집기가 데이터 파일을 만들고, 페이지는 그 파일을 읽어 브라우저에서 계산합니다.

| 페이지 | 파일 | 데이터 |
|---|---|---|
| 국내 | `index.html` | `data/kr.js` |
| 해외 | `global.html` | `data/global.js` |

`index.html` 을 더블클릭하면 바로 열립니다. GitHub 에 올리면 주소 하나로 PC 와 휴대폰에서 열리고,
하루에 한 번 스스로 갱신됩니다. 드는 돈은 0원입니다 ([무료로 돌아가는 조건](#무료로-돌아가는-조건)).

## 쓰는 법

- **한 줄 단추**: `7일 안에 마감`, `영상`, `상금 1천만원 이상`, `2주 넘게 남음`, `새 공고`, `찜` 을 눌러 바로 좁힙니다.
- **단추가 눌린 채 열리는 주소**: 주소 뒤에 `?tab=video` 를 붙이면 영상만 열립니다. 인스타 스토리 링크에 쓰기 좋습니다.
  국내 `week` `video` `big` `room` `new`, 해외 `week` `free` `cash` `room` `new`.
- **마감 놓치지 않기**: 상세 창에서 마감일을 내 캘린더에 넣습니다. 알림은 휴대폰 캘린더가 울립니다.
- **공유**: 상세 창의 **공유하기** 로 보낸 주소를 열면 같은 공모전이 바로 열립니다.
- 고른 필터 · 정렬 · 찜은 그 브라우저에 기억됩니다.
- **휴대폰 홈 화면에 두기**: iOS 는 Safari 공유 단추 → *홈 화면에 추가*, Android 는 Chrome 메뉴 → *홈 화면에 추가*.

## 구조

```
index.html  global.html      화면의 뼈대 (제목, 상단 바, 안내문)
manifest.webmanifest         휴대폰 홈 화면에 앱처럼 추가할 때 쓰는 정보
assets/
  logo*.svg favicon.svg      준키치 로고(윤곽선) · 앞 글자 아이콘
  icon-*.png                 홈 화면 아이콘
  og-junkitsch.png           링크를 보냈을 때 보이는 이미지
  fonts/                     Pretendard (OFL) — 외부 서버를 부르지 않게 저장소에 넣음
  app.css                    공통 스타일 (밝은/어두운 테마, 색 변수, 휴대폰 배치)
  theme.js                   테마를 가장 먼저 정함
  core.js                    공통 엔진 — 필터 · 정렬 · 목록/달력/표 · 상세 창 · CSV
  page-kr.js                 국내 설정 — 단추, 필터, 한 줄에 보일 항목
  page-global.js             해외 설정 — 위와 같음 + 환율
data/
  kr.js  global.js           수집기가 만드는 파일 (직접 고치지 않음)
  manual.kr.json             사람이 관리하는 보정 파일
  manual.global.json
  state.json                 항목을 처음 본 날, 소스별 연속 실패 횟수
scripts/
  update.py                  수집 → 병합 → data/*.js 기록
  probe.py                   소스 점검 (데이터는 건드리지 않음)
  scout.py                   새 소스 후보가 읽히는지 미리 확인
  push_with_retry.sh         Actions 에서 커밋을 올릴 때 사용
  report_issue.sh            Actions 에서 문제를 이슈로 알리고, 나으면 닫음
  publish_site.sh            main 을 사이트용 브랜치(gh-pages)에 복사
  radar/                     수집기 본체
    sources/                 소스별 파서 (사이트 하나에 파일 하나)
    classify.py              분류 · 금액 추출 규칙
    pipeline.py              병합 · 중복 통합 · 만료 처리 · 기록
tests/                       규칙 테스트(파이썬) · 화면 검증(Playwright)
.github/workflows/           자동 갱신 · 소스 점검 · 테스트
```

데이터 파일이 `.json` 이 아니라 `.js` 인 이유: 브라우저는 더블클릭으로 연 페이지(`file://`)에서
`fetch()` 로 로컬 JSON 을 읽지 못합니다. `<script src>` 는 읽을 수 있어서 같은 파일로 로컬과 웹 배포가 모두 됩니다.

## 실행

```bash
pip install -r scripts/requirements.txt
```

```bash
python scripts/update.py
```

| 옵션 | 뜻 |
|---|---|
| `--dry-run` | 파일을 쓰지 않고 결과만 출력 |
| `--manual-only` | 수집 없이 `data/manual.*.json` 만 다시 반영 |
| `--only kr` / `--only global` | 한 페이지만 |
| `--skip 소스이름` | 특정 소스 제외 (여러 번 가능) |
| `--stamp-only` | 화면 파일(css · js)을 고친 뒤 캐시 버전과 검색 로봇용 목록만 다시 씀 |
| `--force` | 건수가 절반 아래로 줄어도 기록 |

전체 수집은 6분쯤 걸립니다. 소스가 닿는지만 빨리 보려면:

```bash
python scripts/probe.py
```

## 소스

| 소스 | 페이지 | 읽는 방식 | 비고 |
|---|---|---|---|
| `linkareer` | 국내 | 목록의 `__NEXT_DATA__` → 접수 중인 공고 **전부**의 상세 페이지 | 주 소스. robots.txt 의 Crawl-delay 1초를 따름 |
| `wevity` | 국내 | 'AI' 제목 · 본문 검색(접수 중 · 마감 임박 · 접수 예정) → 상세 페이지 정보 표 | 상금은 대개 구간으로만 적혀 있어 확인 필요 표시. 모집 글 · 광고는 제목으로 거름 |
| `contestkorea` | 국내 | 분야별 목록에서 접수 중인 공고 → 상세 페이지 | 다른 곳에 없는 공고와 AI 규정이 있음. 사이트가 붙인 'AI 3줄 요약' 상자는 빼고 읽음 |
| `cine21` | 국내 | '영화인 JOB' 공개모집 중 출품 · 공모 글 | 영화제 출품 공고. 모음 사이트에는 잘 올라오지 않음 |
| `aifactory` | 국내 | 대회 목록 카드 → 상세의 참가 접수 기간 | 카드의 날짜는 대회 전체 기간이라 쓰지 않음 |
| `aifilmcontests` | 해외 | 사이트맵 → 대회 페이지의 JSON-LD `Event` | 주 소스. 소개글은 상금 추출에만 쓰고 싣지 않음 |
| `devpost` | 해외 | 공개 JSON API | 상금 $1,000 이상이고 제목이 영상·이미지 대회인 것만 |

국내 목록에 싣는 기준은 네 가지입니다 (`classify.judge`). 제목만 보고 버리지 않고 본문을 읽어 판정합니다.

- 제목에 AI 가 있는 공모전
- 제목에 AI 는 없지만 본문에 AI 부문이 있거나, 주제가 AI 인 공모전
- AI 전용은 아니지만 본문에서 AI 로 만든 작품도 받는다고 밝힌 공모전. `AI 활용 가능` 배지가 붙고, 검색창에 `AI 활용 가능` 을 넣으면 이것만 봅니다.
- 해외 목록의 대회 중 국내에서 열리는 것 (`pipeline.held_in_korea`). 부산국제단편영화제처럼 해외 모음 사이트에만 올라오는 영화제가 있어 두 목록에 모두 싣습니다.

본문에 AI 이야기가 나오는데 뺀 공고는 실행 기록에 `뺌 [소스] 제목 — 이유 주소` 로 모두 남습니다.
빠진 공모전을 알게 되면 여기서 먼저 찾아보고, 문구가 문제였다면 그 문장을 `tests/test_sources.py` 의
`MissedContestTests` 에 넣은 뒤 규칙을 고칩니다. 어느 소스에도 없는 대회는 `data/manual.*.json` 의 `extra` 에 넣습니다.

AI 생성물을 금지하거나 '보조 수단으로만' 허용하는 공모전은 싣지 않습니다. 다만 제목에 AI 가 있으면 빼지 않고 안내를 붙입니다.
부문마다 규정이 다르거나 'AI 를 쓰면 내역을 적으라'고만 한 공모전도 안내를 붙여 싣습니다.

같은 공모전이 여러 소스에 있으면 하나로 합칩니다. 정보가 더 충실한 쪽을 남기고, 빈 칸만 다른 쪽 값으로 채웁니다.
정확한 상금이 있으면 다른 소스의 상금 구간으로 바꾸지 않습니다.

소스를 더하려면 먼저 그 사이트가 GitHub 서버에서 읽히는지 확인합니다. Actions 의 **소스 점검** 을 실행할 때
주소를 넣으면 응답 코드 · robots.txt 허용 여부 · 페이지 구조를 보여줍니다 (`python scripts/scout.py <주소>` 와 같음).
읽히면 `scripts/radar/sources/` 에 `NAME` 과 `fetch()` 를 가진 모듈을 만들고 `sources/__init__.py` 의 `KR` 또는
`GLOBAL` 에 넣습니다. 중복 통합 때의 우선순위는 `pipeline.py` 의 `SOURCE_RANK` 입니다.

각 사이트의 이용약관은 운영자가 직접 확인해야 합니다. 요청 간격은 `net.py` 의 `PAUSE`,
User-Agent 는 환경 변수 `RADAR_USER_AGENT` 로 바꿀 수 있습니다.

## 처리 순서

1. 소스별 수집 — 한 소스가 실패해도 경고만 남기고 나머지는 계속
2. 실패했거나 직전의 절반도 못 읽은 소스의 자리는 **직전 수집분으로 메움** (하루 막혔다고 그 소스의 대회가 사라지지 않음)
3. (해외만) 영상·이미지 창작 대회가 아닌 것 제외
4. 보정 파일 병합 — `block` 제외, `extra` 추가
5. 중복 통합 — 정보가 충실한 쪽을 남기고 빈 칸만 다른 쪽에서 채움
6. `overrides` 적용 — 사람이 넣은 값이 항상 이김
7. 만료 제거 — 마감이 지난 단발 대회, 마감일 없이 45일 넘게 남은 단발 대회
8. 건수 확인 — 직전 목록 중 아직 마감 전인 것의 50% 아래면 소스가 깨진 것으로 보고 **파일을 쓰지 않음**
9. `data/*.js` 기록, HTML 의 `?v=` 캐시 버전 갱신, 검색 로봇용 목록을 HTML 에 기록

D-day 는 데이터에 저장하지 않습니다. 마감일만 저장하고 페이지가 열릴 때마다 계산합니다.

## 데이터 보정

자동 수집이 틀렸거나 빠뜨린 것은 `data/manual.kr.json`, `data/manual.global.json` 에서 고칩니다.
이 파일의 값은 다음 수집 때 덮어써지지 않습니다.

```json
{
  "overrides": {
    "lk-123456": { "prizeTotal": 30000000, "hostType": "정부·공공" },
    "어떤 공모전 제목": { "deadline": "2027-02-28", "verify": [] }
  },
  "extra": [
    {
      "id": "my-001", "title": "직접 추가하는 공모전", "host": "주최 기관", "hostType": "지자체",
      "cat": "AI영상·콘텐츠", "deadline": "2027-03-31", "prizeTotal": 10000000,
      "topPrize": "대상 500만원", "who": "누구나", "whoType": "전국민",
      "bonus": [], "note": "", "url": "https://example.org", "tags": [], "verify": []
    }
  ],
  "block": ["lk-999999", "목록에서 뺄 공모전 제목"]
}
```

- 키는 항목 `id` 또는 제목입니다. 제목은 공백·기호·대소문자를 무시하고 비교합니다.
- `id` 는 페이지의 CSV 에는 없으므로 `data/kr.js` 에서 찾습니다.
- 고친 뒤 `python scripts/update.py --manual-only` 로 바로 반영합니다.
- `--manual-only` 는 직전 결과 위에 보정을 다시 얹습니다. 그래서 `block` 이나 `overrides` 를 **지운** 것은
  다음 전체 수집 때 원래대로 돌아옵니다.

### 레코드 형식

국내

| 필드 | 뜻 |
|---|---|
| `id` `title` `url` | 고유값, 제목, 공식 링크 |
| `host` `hostType` | 주최 · `정부·공공` `대기업` `지자체` `기타` |
| `cat` | `AI영상·콘텐츠` `AI 이미지·아트` `해커톤·개발` `데이터·알고리즘` `아이디어·기획` |
| `start` `deadline` | `YYYY-MM-DD`, 모르면 `null` |
| `prizeTotal` | 총상금(원). 구간만 알면 `prizeMin` `prizeMax` 와 `prizeApprox: true` |
| `topPrize` | 최고상 설명 |
| `who` `whoType` | 참가 대상 · `전국민` `대학생` `청소년·어린이` `전문가한정` `지역·소속한정` |
| `bonus` `tags` | 부가 혜택, 카드에 보일 태그 |
| `verify` | 확인이 필요한 항목 — `prize` `deadline` |
| `prizeNote` | 총상금에 상품권·이용권이 섞였다고 적힌 공고 문장. 있으면 '전액 현금 아님' 배지가 붙음 |
| `rights` | 작품 권리에 관한 공고 문장 (최대 4개). 해석하지 않고 그대로 옮김 |
| `deadlineAlt` | 국내·해외 목록의 마감일이 다를 때 저쪽 날짜 |
| `note` `checkedAt` | 비고, 사람이 마지막으로 확인한 날 |
| `views` `scraps` | 링커리어 조회수 · 스크랩 수 (수집 시점) |
| `firstSeen` | 처음 수집된 날. 수집기가 채우며 "새로 올라옴" 판정에 씁니다 |

해외 (다른 것만)

| 필드 | 뜻 |
|---|---|
| `org` `orgType` `orgTier` | 주최 · 유형 · `top` `major` `mid` `small` |
| `cat` | `AI 필름` `AI 광고` `음악·MV` `이미지·아트` `앱·개발` |
| `tz` `recur` | 마감 시간대 표기 · `once` `daily` `weekly` `monthly` `rolling` |
| `cash` `credit` | 현금 · 크레딧(USD). `cash: null` 은 미공개, `0` 은 없음 |
| `prizeText` | 시상 설명 |
| `fee` `feeText` `entry` | `free` `sub` `paid` 또는 `null`(미공개) · 설명 · 응모 방식 |
| `career` | `top` `festival` `platform` `laurel` |
| `verify` | `prize` `deadline` `fee` |
| `listing` | 수집한 디렉터리 페이지 주소 |

환율은 `page-global.js` 의 `KRW_PER_USD` 고정값입니다.

## 방문 통계

`assets/stats.js` 맨 위의 `CODE` 에 GoatCounter 코드를 적으면 켜지고, 비우면 꺼집니다. 쿠키를 쓰지 않습니다.
방문 수, 유입 경로와 함께 `상세 보기` `공고 보기` `작업 보기` `제작 문의` `무료 자료` `캘린더 저장` `공유` 를 누른 사람 수를 셉니다(같은 사람이 잇따라 눌러도 한 번).
브라우저 종류, 화면 크기, 접속 지역도 GoatCounter 가 집계합니다.

- 인스타 프로필 링크: `?utm_source=instagram&utm_campaign=profile`, 스토리 링크: `?tab=video&utm_source=instagram&utm_campaign=story`
- 내 방문 빼기: 쓰는 브라우저마다 주소 끝에 `#not-me` 를 붙여 한 번 엽니다. 한 번 더 열면 다시 셉니다.
- 총합에는 단추를 누른 수도 섞입니다. 대시보드 설정의 Totals 에서 `Exclude events` 를 켜야 방문만 보입니다.

## 배포 (GitHub Pages + Actions)

1. 이 폴더를 **공개(Public)** GitHub 저장소의 `main` 브랜치에 올립니다.
2. `main` 을 `gh-pages` 브랜치로도 한 번 올립니다 (`git push origin main:gh-pages`).
   GitHub 가 이 브랜치를 보고 Pages 를 켭니다. 주소는 `https://<계정>.github.io/<저장소>/` 입니다.
3. Actions 탭에서 **소스 점검** 을 한 번 실행해 GitHub 러너에서 모든 소스가 읽히는지 확인합니다.
4. 이후로는 손댈 것이 없습니다. **데이터 갱신** 이 하루에 한 번 오전(한국 시간)에 돌고, 손으로도 실행할 수 있습니다.

`main` 이 원본이고 `gh-pages` 는 사이트용 사본입니다. 고칠 때는 `main` 만 고칩니다.
테스트를 통과한 변경과 자동 갱신 결과가 `gh-pages` 로 복사되고(`scripts/publish_site.sh`), 1~2분 뒤 사이트에 나타납니다.

| 워크플로 | 언제 | 하는 일 |
|---|---|---|
| `update.yml` | 하루에 한 번 · 수동 | 수집 → `data/` 와 HTML 캐시 버전 커밋 → 사이트 반영 → 공개된 주소에서 확인 → 문제가 있으면 이슈로 알림 |
| `probe.yml` | 수동 | 소스가 닿는지, 구조가 그대로인지 확인 |
| `ci.yml` | `main` 에 변경이 올라올 때 | 규칙 테스트 + 화면 검증 → 통과하면 사이트 반영 |

매일 깨어나 공개된 목록이 20시간보다 오래됐을 때만 수집합니다 (`update.yml` 의 `MAX_AGE_HOURS`).
그래서 한 번 빠지거나 실패하면 다음 날 바로 다시 시도합니다.
쓰기 권한은 `update.yml` 이 스스로 선언합니다 (`contents: write`, `issues: write`).

### 혼자 돌아가는 방식

| 상황 | 일어나는 일 | 사람이 할 일 |
|---|---|---|
| 정상 | 새 목록을 커밋, Pages 가 다시 배포 | 없음 |
| 소스 하나가 한 번 실패 | 그 소스의 대회는 직전 수집분으로 유지. | 없음 |
| 같은 소스가 2회 연속 실패 | **이슈 "자동 갱신 점검 필요"** 가 열림 → GitHub 가 저장소 주인에게 알림 | 사이트 구조 변경 여부 확인 |
| 건수가 직전의 절반 아래 | 목록을 덮어쓰지 않고 실행을 실패로 끝냄 + 이슈 | 위와 같음 |
| 한 사이트가 응답 없이 멈춤 | 세 번 실패하면 이번에는 그 사이트를 건너뜀 | 없음 |
| 올렸는데 사이트가 안 바뀜 | 실행을 실패로 끝냄 + 이슈, 다음 날 재시도 | Pages 설정 확인 |
| 같은 문제가 계속됨 | 이슈는 열어 두고 같은 내용을 다시 알리지 않음 | 여유 될 때 확인 |
| 다음 실행이 정상 | 열려 있던 이슈를 스스로 닫음 | 없음 |
| 갱신이 오래 멈춤 | 8일째부터 화면 위에 "N일 전 목록" 안내 | Actions 탭 확인 |

알림이 실제로 오는지 보려면 Actions → **데이터 갱신** → *Run workflow* 에서 **알림 시험** 을 켜고 실행합니다.
수집 없이 이슈만 열리고, 다음 정상 실행이 닫습니다.

마감이 지난 대회는 갱신이 멈춰도 화면에서 빠집니다 (D-day 를 열 때마다 계산하기 때문).

GitHub 는 공개 저장소에 60일 동안 활동이 없으면 예약 실행을 끕니다. 이 저장소는 갱신할 때마다 커밋이 생기므로
해당하지 않을 것으로 보지만, 문서가 "활동"의 범위를 명시하지 않습니다. 꺼졌다면 Actions 탭에서 다시 켭니다.

### 무료로 돌아가는 조건

- **저장소를 공개(Public)로 둡니다.** GitHub Free 에서 Pages 는 공개 저장소에만 제공됩니다.
- GitHub Actions 는 공개 저장소에서 표준 러너(`ubuntu-latest`) 사용이 무료입니다. 이 프로젝트는 표준 러너만 씁니다.
- 유료 API · 서버 · 데이터베이스를 쓰지 않습니다. 결제 수단을 등록할 일이 없습니다.
- 비공개로 바꾸면 Pages 가 유료 플랜을 요구하고 Actions 도 월 무료 한도 안에서만 돕니다.
- 공개 저장소이므로 코드와 수집된 목록은 누구나 볼 수 있습니다. 찜과 필터는 내 브라우저에만 있고 올라가지 않습니다.

### 바꿔야 할 것

- **사이트 이름**: `index.html`, `global.html` 의 `<title>`, `<h1>`, `og:site_name`, `og:title`
- **공유 미리보기**: 두 HTML 의 `canonical` · `og:url` · `og:image` 에 배포 주소가 들어 있습니다.
  저장소 이름이나 주소를 바꾸면 함께 고칩니다. 미리보기 이미지는 `assets/og-junkitsch.png` (1200×630) 입니다.
- **아이콘**: `assets/favicon.svg`, `assets/icon-*.png`, 이름은 `manifest.webmanifest`

## 테스트

```bash
python -m unittest discover -s tests
```

```bash
node tests/ui_check.js
```

화면 검증은 Playwright 와 Chromium 이 필요합니다 (`npm install --no-save playwright && npx playwright install chromium`).
사이트를 임시 폴더에 복사하고 가짜 데이터를 넣어 확인하므로 실제 `data/` 는 건드리지 않습니다.

## 포함하지 않은 것

- **전국민 AI 경진대회 · 데이콘**: 2026년 대회가 모두 끝나 넣지 않았습니다 (2026년 12월 확인).
  전국민 AI 경진대회는 일정이 글로만 적혀 있고, 데이콘은 데이터 분석 대회라 이 보드의 주 대상이 아닙니다.
- **링크·마감일 자동 검수**: 공고 페이지를 하나씩 열어 값을 대조하는 기능은 없습니다.
  `verify` 표시가 붙은 항목과 상금이 큰 항목은 지원 전에 공식 공고에서 확인합니다.
- **기기 사이 자동 동기화**: 서버가 없어 찜은 기기마다 따로입니다. 공유 주소와 캘린더로 옮깁니다.
- **푸시 알림**: 새 공모전을 휴대폰으로 밀어 보내지 않습니다. `새 공고` 단추로 모아 봅니다.
