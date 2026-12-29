#!/usr/bin/env node
/* 화면 검증. 사이트를 임시 폴더에 복사하고 가짜 데이터를 넣은 뒤,
   더블클릭으로 연 것과 같은 file:// 주소로 두 페이지를 열어 동작을 확인한다.

     node tests/ui_check.js            (playwright 와 chromium 이 필요)
     node tests/ui_check.js --shots DIR  스크린샷도 저장

   여기서 쓰는 대회는 전부 지어낸 것이다. 실제 data/ 는 건드리지 않는다. */
'use strict';

process.env.TZ = 'Asia/Seoul';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { pathToFileURL } = require('url');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..');
const shotsAt = process.argv.indexOf('--shots');
const SHOTS = shotsAt > -1 ? path.resolve(process.argv[shotsAt + 1] || 'shots') : null;

const pad = n => String(n).padStart(2, '0');
function day(offset) {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() + offset);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const kr = (id, title, deadline, extra) => Object.assign({
  id, title, host: '테스트 주최', hostType: '기타', cat: '아이디어·기획', start: null, deadline,
  prizeTotal: null, topPrize: '공고 확인 필요', who: '누구나', whoType: '전국민', bonus: [], note: '',
  url: 'https://example.org/' + id, tags: [], verify: [], source: 'manual'
}, extra);

const KR = [
  kr('k1', '오늘 마감 AI 영상 공모전', day(0), { hostType: '정부·공공', host: '가상부', cat: 'AI영상·콘텐츠',
    prizeTotal: 60000000, topPrize: '대상 2,000만원', bonus: ['입상자 채용 연계'], tags: ['영상', '채용연계'], checkedAt: day(-20) }),
  kr('k2', '사흘 뒤 마감 해커톤', day(3), { hostType: '대기업', host: '가상전자', cat: '해커톤·개발',
    prizeTotal: 12000000, prizeNote: '현금과 <b>크레딧</b>으로 구성', rights: ['저작권은 창작자에게 <i>있습니다</i>.'], whoType: '대학생', who: '대학생', firstSeen: day(-2), views: 1234, scraps: 56 }),
  kr('k3', '열흘 뒤 마감 <img src=x onerror="window.__xss=1"> 공모전', day(10), { prizeTotal: 3000000 }),
  kr('k4', '같은 날 마감 A', day(40), { prizeMin: 10000000, prizeMax: 30000000, prizeApprox: true, verify: ['deadline', 'prize'], deadlineAlt: day(50),
    listing: 'https://linkareer.com/activity/1' }),
  kr('k5', '같은 날 마감 B', day(40), { cat: 'AI 이미지·아트', firstSeen: day(-10), views: 98765 }),
  kr('k6', '일정 미정 공모전', null, { verify: ['deadline', 'prize'] }),
  kr('k7', '이미 끝난 공모전', day(-2), { prizeTotal: 90000000 })
];

const gl = (id, title, deadline, extra) => Object.assign({
  id, title, org: 'Test Org', orgType: '영화제', orgTier: 'mid', cat: 'AI 필름', deadline, tz: 'PT', recur: 'once',
  cash: 0, credit: 0, prizeText: '', who: 'Anyone', whoType: '전세계 누구나', fee: 'free', feeText: '무료',
  entry: '온라인 제출', career: 'festival', bonus: [], note: '', url: 'https://example.org/' + id, tags: [],
  verify: [], source: 'manual'
}, extra);

const GLOBAL = [
  gl('g1', 'Big Cash Film Prize', day(5), { cash: 100000, orgTier: 'top', career: 'top', prizeText: 'Grand prize $50,000',
    listing: 'https://example.org/listing/g1' }),
  gl('g2', 'Credit Challenge', day(20), { credit: 30000, fee: 'sub', feeText: '구독 필요', orgType: 'AI 플랫폼', cat: 'AI 광고',
    firstSeen: day(-1) }),
  // 기록을 시작한 날 본 대회는 날짜가 최근이어도 새 대회가 아니다

  gl('g3', 'Paid Festival', day(200), { cash: 5000, fee: 'paid', feeText: '참가비 USD 25', firstSeen: day(-3) }),
  gl('g4', 'Weekly Remix', null, { recur: 'weekly', credit: 500, orgType: 'AI 플랫폼', career: 'platform' }),
  gl('g5', 'Undated Festival', null, { verify: ['prize', 'deadline'] }),
  gl('g6', 'Closed Contest', day(-3), { cash: 999 })
];

const bundle = (name, contests, meta) => `window.${name} = ${JSON.stringify({
  generatedAt: new Date().toISOString(),
  _meta: Object.assign({ autoCount: 0, finalCount: contests.length, manualCount: contests.length,
    bySource: { manual: contests.length }, warnings: [] }, meta),
  contests
})};\n`;

let failed = 0;
function check(label, actual, expected) {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  if (!ok) failed++;
  console.log(`${ok ? '  ok  ' : ' FAIL '} ${label}${ok ? '' : `\n        기대 ${JSON.stringify(expected)}\n        실제 ${JSON.stringify(actual)}`}`);
}

(async () => {
  const site = fs.mkdtempSync(path.join(os.tmpdir(), 'radar-ui-'));
  for (const name of ['index.html', 'global.html', 'assets', 'manifest.webmanifest']) {
    fs.cpSync(path.join(ROOT, name), path.join(site, name), { recursive: true });
  }
  fs.mkdirSync(path.join(site, 'data'));
  fs.writeFileSync(path.join(site, 'data', 'kr.js'),
    bundle('KR_DATA', KR, { warnings: ['테스트 경고'], staleSources: ['aifactory'], trackedSince: day(-60) }));
  fs.writeFileSync(path.join(site, 'data', 'global.js'), bundle('GLOBAL_DATA', GLOBAL, { trackedSince: day(-3) }));
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const url = name => pathToFileURL(path.join(site, name)).href;

  // 로캘이 UTF-8 이 아니면(CI 컨테이너의 기본값) 크롬이 한글 파일 이름을 'download' 로 바꾼다.
  const env = Object.assign({}, process.env);
  if (process.platform === 'linux' && !/utf-?8/i.test(env.LC_ALL || env.LANG || '')) env.LC_ALL = 'C.UTF-8';
  const browser = await chromium.launch({ env });
  const context = await browser.newContext({
    timezoneId: 'Asia/Seoul', locale: 'ko-KR', colorScheme: 'light', acceptDownloads: true,
    viewport: { width: 1280, height: 900 }, deviceScaleFactor: SHOTS ? 2 : 1
  });
  context.setDefaultTimeout(4000);          // 화면이 바뀌어 못 찾는 단추를 오래 기다리지 않는다
  const page = await context.newPage();
  const errors = [];
  const external = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('request', r => { if (!r.url().startsWith('file:') && !r.url().startsWith('blob:')) external.push(r.url()); });

  const count = sel => page.locator(sel).count();
  const text = sel => page.locator(sel).first().innerText();
  const titles = () => page.locator('.entry h3').allInnerTexts();
  const shot = async name => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png'), fullPage: true }); };

  /* ── 국내 ───────────────────────────────────────── */
  console.log('국내 페이지');
  await page.goto(url('index.html'));
  check('마감된 대회를 뺀 카드 수', await count('.entry'), 5);
  check('기본은 마감 빠른순, 마감일을 모르는 것은 따로', (await titles()).map(t => t.slice(0, 5)),
    ['오늘 마감', '사흘 뒤 ', '열흘 뒤 ', '같은 날 ', '같은 날 ']);
  check('D-day 표기', await page.locator('.due b').allInnerTexts(), ['오늘', 'D-3', 'D-10', 'D-40', 'D-40']);
  check('제목의 건수는 지금 낼 수 있는 것만', await text('#total'), '5개');
  const tab = key => page.click(`[data-quick="${key}"]`);
  await tab('tbd');
  check('마감일을 모르는 것 모아 보기', await titles(), ['일정 미정 공모전']);
  await tab('all');
  await page.fill('#rQuery', '미정 일정');
  check('검색은 낱말 순서와 상관없이, 마감일을 모르는 것까지', await titles(), ['일정 미정 공모전']);
  await page.fill('#rQuery', '');
  check('제목의 HTML 은 글자로만 표시', [await page.evaluate(() => window.__xss), await count('.entry h3 img')], [undefined, 0]);
  check('갱신일 표시', await text('#lead'), '오늘 업데이트 · 로그인 없이 무료');
  check('수집 내부 사정은 방문자에게 보이지 않음', await page.locator('#rFresh').innerText(), '');
  check('새로 올라온 대회 — 최근 7일', [await count('.entry .newtag'), await text('[data-quick="new"] small')], [1, '1']);
  await shot('kr-card');

  check('섞인 상금 · 마감일 확인 표시', [await page.locator('.entry[data-entry="k2"] .badges').innerText(), await page.locator('.entry[data-entry="k4"] .badges').innerText(),
    await count('.entry[data-entry="k3"] .badges')], ['새 공고\n전액 현금 아님', '마감일 확인', 0]);
  check('검색용 목록은 화면에 남지 않음', await count('.plain'), 0);

  await tab('new');
  check('새 공고만 모아 보기', [await titles(), await page.getAttribute('[data-quick="new"]', 'aria-pressed')], [['사흘 뒤 마감 해커톤'], 'true']);
  await page.click('#rCount [data-act="reset"]');
  check('안내 줄의 초기화', [await count('.entry'), await count('#rCount [data-act]')], [5, 0]);

  // 오랜만에 열면 지난 방문 이후 올라온 것까지 새 대회로 본다
  await page.evaluate(([last, prev]) => localStorage.setItem('radar_kr_visit', JSON.stringify({ last, prev })), [day(-20), day(-25)]);
  await page.reload();
  check('새로 올라온 대회 — 지난 방문 이후', [await count('.entry .newtag'), await text('[data-quick="new"] small')], [2, '2']);
  check('방문일은 하루에 한 번만 갱신', await page.evaluate(() => JSON.parse(localStorage.getItem('radar_kr_visit'))), { last: day(0), prev: day(-20) });
  await page.reload();
  check('같은 날 다시 열어도 표시 유지', await count('.entry .newtag'), 2);
  await page.evaluate(() => localStorage.removeItem('radar_kr_visit'));
  await page.reload();

  await page.click('#rFilterBtn');
  await page.click('.chip[data-group="due"][data-key="d7"]');
  check('7일 이내 필터', await count('.entry'), 2);
  await page.click('.chip[data-group="due"][data-key="d14"]');
  check('마감 묶음은 하나만 선택', [await count('.entry'), await count('.chip[data-group="due"][aria-pressed="true"]')], [3, 1]);
  await page.click('#rCount [data-act="reset"]');
  await page.click('.chip[data-group="cat"][data-key="해커톤·개발"]');
  await page.click('.chip[data-group="cat"][data-key="AI 이미지·아트"]');
  check('같은 묶음 안에서는 OR', await count('.entry'), 2);
  await page.click('.chip[data-group="who"][data-key="대학생"]');
  check('묶음끼리는 AND', await titles(), ['사흘 뒤 마감 해커톤']);
  await page.click('#rCount [data-act="reset"]');
  await page.fill('#rQuery', '가상전자');
  check('주최 이름으로 검색', await titles(), ['사흘 뒤 마감 해커톤']);
  await page.fill('#rQuery', '없는 낱말 zzz');
  check('결과가 없을 때 안내', await count('.blank'), 1);
  await page.click('#rCount [data-act="reset"]');
  check('초기화하면 검색어도 지움', [await page.inputValue('#rQuery'), await count('.entry')], ['', 5]);

  await page.selectOption('#rSort', 'prize');
  check('상금순 — 구간은 중간값으로', (await titles()).slice(0, 3).map(t => t.slice(0, 7)), ['오늘 마감 A', '같은 날 마감', '사흘 뒤 마감']);
  await page.selectOption('#rSort', 'quiet');
  check('조회 적은순 — 조회수를 모르는 대회는 뒤로', (await titles()).slice(0, 2), ['사흘 뒤 마감 해커톤', '같은 날 마감 B']);
  await page.selectOption('#rSort', 'new');
  check('최근 등록순', (await titles()).slice(0, 2), ['사흘 뒤 마감 해커톤', '같은 날 마감 B']);

  // 골라 둔 조건은 다음에 열 때 그대로다
  await page.click('.chip[data-group="prize"][data-key="1000"]');
  await page.click('#rViews [data-view="table"]');
  await page.reload();
  check('필터 · 정렬 · 보기 방식 기억', [await count('.sheet tbody tr'), await page.inputValue('#rSort'),
    await page.getAttribute('.chip[data-group="prize"][data-key="1000"]', 'aria-pressed'), (await text('#rActive')) === '1'],
    [3, 'new', 'true', true]);
  await page.click('#rViews [data-view="card"]');
  await page.click('#rCount [data-act="reset"]');
  await page.selectOption('#rSort', 'due');
  await page.reload();
  check('초기화한 것도 기억', [await count('.entry'), await page.inputValue('#rSort')], [5, 'due']);
  await page.fill('#rQuery', '마감');
  await tab('week');
  await page.goto('about:blank');
  await page.goBack();
  check('공고를 보고 뒤로 오면 조건 그대로', [await page.inputValue('#rQuery'), await page.getAttribute('[data-quick="week"]', 'aria-pressed'), await count('.entry')], ['마감', 'true', 2]);
  await page.click('#rCount [data-act="reset"]');
  await page.click('#rFilterBtn');

  const whoCount = () => page.locator('.chip[data-group="who"][data-key="전국민"] small').innerText();
  check('칩의 건수는 마감분을 빼고 셈', await whoCount(), '5');
  await page.click('.chip[data-flag="showClosed"]');
  check('마감 포함', [await count('.entry'), await count('.entry.is-closed'), await whoCount()], [6, 1, '6']);
  await page.click('.chip[data-flag="showClosed"]');

  await page.click('.entry[data-entry="k2"] [data-act="star"]');
  check('누른 뒤에도 초점이 그 자리에', await page.evaluate(() => document.activeElement.dataset.id), 'k2');
  await page.click('.entry[data-entry="k1"] h3 button');
  await page.click('#rModalDone');
  await page.click('#rModal [data-act="close"]');
  await page.waitForFunction(() => location.hash === '');
  check('찜 · 지원 표시', [await count('.entry__star.is-on'), await count('.entry.is-done'), await text('[data-quick="star"] small')], [1, 1, '1']);
  await page.reload();
  check('새로 고쳐도 기록 유지', [await count('.entry__star.is-on'), await count('.entry.is-done')], [1, 1]);
  await tab('star');
  check('찜만 보기', await titles(), ['사흘 뒤 마감 해커톤']);
  await tab('all');
  await page.click('#rFilterBtn');
  await page.click('.chip[data-flag="hideDone"]');
  check('지원한 것 숨기기', await count('.entry'), 4);
  await page.click('.chip[data-flag="hideDone"]');

  await page.click('#rViews [data-view="table"]');
  check('표 보기', [await count('.sheet tbody tr'), await count('.sheet thead th'), await count('.sheet tr.is-done')], [5, 8, 1]);
  check('표의 확인 필요 표시', await count('.sheet .warnmark'), 1);
  const oneLine = async sel => (await page.locator(sel).first().boundingBox()).height < 34;
  const noWrap = sel => page.locator(sel).first().evaluate(el => getComputedStyle(el).whiteSpace);
  check('표의 버튼 · 분야 칸이 줄바꿈되지 않음', [await oneLine('.sheet .btn--small'), await noWrap('.sheet td:first-child .duecell')], [true, 'nowrap']);
  await shot('kr-table');

  await page.click('#rViews [data-view="calendar"]');
  check('캘린더 — 마감 있는 날', await count('.day--has'), 4);
  check('캘린더 — 오늘 표시', await count('.day--today'), 1);
  await shot('kr-calendar');
  await page.click(`.day[data-day="${day(3)}"]`);
  check('하루 한 건이면 상세 창', [await page.locator('#rModal').evaluate(d => d.open), await text('#rModalTitle')], [true, '사흘 뒤 마감 해커톤']);
  check('상세 창을 열면 맨 위부터 · 초점은 제목', [await page.locator('#rModal').evaluate(d => d.scrollTop), await page.evaluate(() => document.activeElement.id)], [0, 'rModalTitle']);
  check('공고 문장을 글자 그대로 옮김', [/현금과 <b>크레딧<\/b>으로 구성/.test(await text('#rModalBody')), /저작권은 창작자에게 <i>있습니다<\/i>\./.test(await text('#rModalBody'))], [true, true]);
  check('조회수 표시', /조회 1,234 · 스크랩 56/.test(await text('#rModalBody')), true);
  await page.click('#rModal [data-act="close"]');
  await page.click(`.day[data-day="${day(40)}"]`);
  check('하루 여러 건이면 달력 아래에 그날 것만', await count('#rDay .entry'), 2);
  await page.click('#rViews [data-view="card"]');

  await page.click('.entry[data-entry="k1"] [data-act="detail"]');
  const detail = await page.locator('#rModalBody').innerText();
  check('상세 창 내용', [/입상자 채용 연계/.test(detail), /6,000만원/.test(detail), await page.getAttribute('#rModalLink', 'href')],
    [true, true, 'https://example.org/k1']);
  await shot('kr-detail');
  check('캘린더 추가 링크', /^https:\/\/calendar\.google\.com\/calendar\/render\?action=TEMPLATE&text=.+&dates=\d{8}\/\d{8}&details=/.test(
    await page.getAttribute('#rModalBody .acts a', 'href')), true);
  const [icsDownload] = await Promise.all([page.waitForEvent('download'), page.click('#rModal [data-act="ics"]')]);
  const ics = fs.readFileSync(await icsDownload.path(), 'utf8');
  const compact = iso => iso.replace(/-/g, '');
  check('캘린더 파일', [ics.startsWith('BEGIN:VCALENDAR\r\n'), ics.includes(`DTSTART;VALUE=DATE:${compact(day(0))}\r\nDTEND;VALUE=DATE:${compact(day(1))}`),
    ics.includes('SUMMARY:[마감] 오늘 마감 AI 영상 공모전'), ics.includes('TRIGGER:-PT63H'), ics.includes('URL:https://example.org/k1'),
    ics.split('\r\n').every(line => Buffer.byteLength(line) <= 75), /\.ics$/.test(icsDownload.suggestedFilename())],
    [true, true, true, true, true, true, true]);
  check('상세 창을 열면 주소에 대회가 적힘', await page.evaluate(() => location.hash), '#c=k1');
  await page.evaluate(() => { navigator.share = async data => { window.__shared = data; }; });
  await page.click('#rModal [data-act="share"]');
  check('공유', await page.evaluate(() => [window.__shared.title, /#c=k1$/.test(window.__shared.url), /오늘 · 총상금 6,000만원 · 가상부/.test(window.__shared.text)]),
    ['오늘 마감 AI 영상 공모전', true, true]);
  await page.keyboard.press('Escape');
  check('Esc 로 닫기', await page.locator('#rModal').evaluate(d => d.open), false);
  await page.click('.entry[data-entry="k4"] [data-act="detail"]');
  check('구간 상금 · 확인 필요 안내', [/1,000만원~3,000만원/.test(await text('#rModalBody')), /공고에 뚜렷하지 않아요/.test(await text('#rModalBody'))], [true, true]);
  check('다른 마감일과 출처 이름', [/^상금 정보가 공고에 뚜렷하지 않아요[\s\S]*다른 곳에는 .+로 적혀 있으니/.test(await text('#rModalBody')), await page.locator('#rModalBody dd a').innerText()], [true, '링커리어에 올라온 공고']);
  check('닫고 바로 다른 대회를 열어도 그 대회가 남음', [await text('#rModalTitle'), await page.waitForFunction(() => location.hash === '#c=k4').then(() => true)], ['같은 날 마감 A', true]);
  await page.mouse.click(5, 300);
  check('바깥을 눌러 닫기', await page.locator('#rModal').evaluate(d => d.open), false);
  await page.waitForFunction(() => location.hash === '');
  await tab('tbd');
  await page.click('.entry[data-entry="k6"] [data-act="detail"]');
  check('마감일이 없으면 캘린더 추가도 없음', await count('#rModal [data-act="ics"]'), 0);
  await page.goBack();
  check('뒤로 가기는 창만 닫음', [await page.locator('#rModal').evaluate(d => d.open), await count('.entry'), await page.evaluate(() => location.hash)], [false, 1, '']);
  await tab('all');
  await page.goto(url('index.html') + '#c=k2');
  check('주소로 바로 열기', [await page.locator('#rModal').evaluate(d => d.open), await text('#rModalTitle')], [true, '사흘 뒤 마감 해커톤']);
  await page.click('#rModal [data-act="close"]');
  // dialog 의 close 이벤트는 한 박자 늦게 온다
  check('닫으면 주소에서도 지움', await page.waitForFunction(() => location.hash === '', null, { timeout: 3000 }).then(() => true, () => false), true);

  await page.click('.foot summary');
  const [download] = await Promise.all([page.waitForEvent('download'), page.click('[data-tool="csv"]')]);
  const csv = fs.readFileSync(await download.path(), 'utf8');
  const lines = csv.split('\r\n');
  check('CSV — BOM · 머리글 · 줄 수', [csv.charCodeAt(0), lines[0].startsWith('\ufeff"D-day","마감일"'), lines.length], [0xFEFF, true, 6]);
  check('CSV — 따옴표 처리', lines.find(l => l.includes('onerror')).includes('onerror=""window.__xss=1"">'), true);
  check('CSV — 파일 이름', download.suggestedFilename(), `AI공모전_${day(0)}.csv`);

  await page.click('[data-tool="theme"]');
  check('테마 전환', await page.evaluate(() => document.documentElement.dataset.theme), 'dark');
  await shot('kr-dark');

  /* ── 해외 ───────────────────────────────────────── */
  console.log('해외 페이지');
  await page.click('.pages a[href="global.html"]');
  await page.waitForSelector('.entry');
  check('테마가 페이지를 넘어 유지', await page.evaluate(() => document.documentElement.dataset.theme), 'dark');
  await page.click('[data-tool="theme"]');
  check('카드 수 (상시 접수 포함, 날짜 모르는 것 제외)', await count('.entry'), 4);
  check('D-day 표기 (반복 대회는 주기)', await page.locator('.entry .due b').allInnerTexts(), ['D-5', 'D-20', 'D-200', '주간']);
  check('기록을 시작한 날 본 대회는 새 대회가 아님', await page.locator('.entry:has(.newtag) h3').allInnerTexts(), ['Credit Challenge']);
  check('원화 함께 표시', await text('.entry[data-entry="g1"] .entry__prize'), '$100,000 약 1.4억원');
  await shot('global-card');
  await tab('best');
  check('무료이면서 현금 상금', await titles(), ['Big Cash Film Prize']);
  await tab('all');
  await page.click('#rFilterBtn');
  await page.click('.chip[data-group="fee"][data-key="free"]');
  check('무료 출품 필터', await count('.entry'), 2);
  await page.click('#rCount [data-act="reset"]');
  await page.click('.chip[data-group="due"][data-key="recur"]');
  check('반복·상시 필터', await titles(), ['Weekly Remix']);
  await page.click('#rCount [data-act="reset"]');
  await page.selectOption('#rSort', 'cash');
  check('현금 상금순', (await titles()).slice(0, 2), ['Big Cash Film Prize', 'Paid Festival']);
  await page.click('#rViews [data-view="table"]');
  check('표 보기', [await count('.sheet tbody tr'), await count('.sheet thead th')], [4, 9]);
  check('표의 버튼 · 분야 칸이 줄바꿈되지 않음', [await oneLine('.sheet .btn--small'), await noWrap('.sheet td:first-child .duecell')], [true, 'nowrap']);
  await page.click('#rViews [data-view="calendar"]');
  const months = await count('.month');
  check('캘린더 — 빈 달은 건너뜀', months >= 2 && months <= 4, true);
  await shot('global-calendar');
  await page.click('#rViews [data-view="card"]');
  await page.click('.entry[data-entry="g1"] [data-act="detail"]');
  check('수집 출처 링크', await page.locator('#rModalBody dd a').getAttribute('href'), 'https://example.org/listing/g1');
  check('제작 문의 길', await page.locator('.modal__ask a').getAttribute('href'), 'https://www.instagram.com/junkitsch/');
  await page.keyboard.press('Escape');
  await page.click('.entry[data-entry="g4"] [data-act="detail"]');
  check('반복 대회 상세', /주간 반복 · 상시 접수/.test(await text('#rModalBody')), true);
  await page.keyboard.press('Escape');

  check('자바스크립트 오류 없음', errors, []);
  check('외부 요청 없음', external, []);

  /* ── 어느 목록에서 찾아도 나오는가 ─────────────── */
  console.log('두 목록을 오가는 검색');
  // 국내에서 열리는 영화제가 두 목록에 함께 실린 상태
  const both = path.join(site, 'both');
  for (const name of ['index.html', 'global.html', 'assets']) fs.cpSync(path.join(site, name), path.join(both, name), { recursive: true });
  fs.mkdirSync(path.join(both, 'data'));
  fs.writeFileSync(path.join(both, 'data', 'kr.js'), bundle('KR_DATA', KR.concat(kr('k8', '가상국제단편영화제 AI 경쟁부문', day(60), { alias: 'Gasang International Short Film Festival', fee: 'paid', feeText: '참가비 €15' }))));
  fs.writeFileSync(path.join(both, 'data', 'global.js'), bundle('GLOBAL_DATA', GLOBAL.concat(gl('k8', 'Gasang International Short Film Festival AI Competition', day(60), { fee: 'paid', alias: '가상 국제 단편 영화제' }))));
  const finder = await context.newPage();
  const found = () => finder.locator('.entry h3').allInnerTexts();
  await finder.goto(url('both/index.html') + '?q=' + encodeURIComponent('gasang'));
  check('국내 — 영어 이름으로도 찾음', await found(), ['가상국제단편영화제 AI 경쟁부문']);
  check('국내 — 참가비 배지', (await finder.locator('.entry').first().innerText()).includes('참가비'), true);
  await finder.goto('about:blank');
  await finder.goto(url('both/index.html') + '?q=' + encodeURIComponent('가상 국제 단편'));
  check('국내 — 띄어쓰기가 달라도 찾음', (await found()).length, 1);
  await finder.goto('about:blank');
  await finder.goto(url('both/index.html') + '?q=Weekly');
  await finder.waitForSelector('#rOther a');
  check('국내에 없으면 해외 목록에 있다고 알림', [(await found()).length, (await finder.locator('#rOther').innerText()).includes('해외 목록에도 1개')], [0, true]);
  await finder.click('#rOther a');
  await finder.waitForSelector('.entry');
  check('누르면 해외에서 바로 검색됨', await found(), ['Weekly Remix']);
  // 저쪽에서 예전에 골라 둔 필터가 결과를 가리면 '없는 대회'로 보인다
  await finder.goto(url('both/global.html'));
  await finder.evaluate(() => { const b = document.querySelector('.chip[data-group="due"][data-key="d7"]'); b.click(); });
  await finder.goto('about:blank');
  await finder.goto(url('both/global.html') + '?q=gasang');
  check('기억해 둔 필터가 있어도 검색 결과가 보임', (await found()).length, 1);
  await finder.click('#rViews [data-view="table"]');
  await finder.click('#rViews [data-view="card"]');
  await finder.reload();
  await finder.goto('about:blank');
  await finder.goto(url('both/global.html'));
  check('기억해 둔 필터는 지워지지 않음', await finder.locator('.chip[data-group="due"][data-key="d7"]').getAttribute('aria-pressed'), 'true');
  await finder.fill('#rQuery', 'gasang');
  await finder.waitForSelector('[data-act="unfilter"]');
  check('조건 때문에 가려진 결과가 있으면 알림', (await finder.locator('.blank').innerText()).includes('1개가 가려져'), true);
  await finder.click('[data-act="unfilter"]');
  check('조건만 지우면 검색어는 남음', [(await found()).length, await finder.inputValue('#rQuery')], [1, 'gasang']);
  await finder.fill('#rQuery', 'Gāsang');
  check('억양 부호가 달라도 찾음', (await found()).length, 1);
  await finder.close();

  /* ── 좁은 화면 ──────────────────────────────────── */
  console.log('좁은 화면 (390px)');
  const phone = await browser.newContext({ timezoneId: 'Asia/Seoul', viewport: { width: 390, height: 800 }, deviceScaleFactor: SHOTS ? 2 : 1,
    isMobile: true, hasTouch: true });
  const small = await phone.newPage();
  for (const name of ['index.html', 'global.html']) {
    await small.goto(url(name));
    const box = sel => small.locator(sel).first().boundingBox();
    check(`${name} — 상단 바는 한 줄`, (await box('.topbar')).height <= 60, true);
    check(`${name} — 첫 화면에 목록이 보임`, (await box('.entry')).y < 620, true);
    check(`${name} — 필터는 접혀 있음`, await small.locator('#rFilters').isVisible(), false);
    await small.tap('#rFilterBtn');
    await small.tap('.chip[data-group="due"][data-key="d7"]');
    check(`${name} — 필터를 펴서 고르면 단추에 개수 표시`, [await small.locator('#rFilters').isVisible(), await small.locator('#rActive').innerText()], [true, '1']);
    await small.tap('#rApply');
    check(`${name} — 'N개 보기'를 누르면 필터가 접힘`, await small.locator('#rFilters').isVisible(), false);
    await small.tap('#rCount [data-act="reset"]');
    for (const view of ['card', 'calendar']) {
      await small.click(`#rViews [data-view="${view}"]`);
      const overflow = await small.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      check(`${name} ${view} — 가로로 넘치지 않음`, overflow <= 0, true);
    }
    await small.click('#rViews [data-view="card"]');
    if (SHOTS) await small.screenshot({ path: path.join(SHOTS, `phone-${name.replace('.html', '')}.png`), fullPage: true });
  }
  await phone.close();

  /* ── 자바스크립트를 끈 브라우저 (검색 로봇이 처음 보는 것) ── */
  const plain = await browser.newContext({ javaScriptEnabled: false });
  const still = await plain.newPage();
  for (const name of ['index.html', 'global.html']) {
    await still.goto(url(name));
    check(`${name} — 스크립트 없이도 목록이 보임`, [await still.locator('.plain li a').count() > 5, await still.locator('.plain').isVisible()], [true, true]);
  }
  await plain.close();

  /* ── 방문 통계 ── 진짜 주소인 척 파일을 내주고, 통계 서버로 가는 요청은 가로채서 본다 */
  console.log('방문 통계');
  const HOME = 'https://junnne818.github.io/contest-board/';
  async function statsRun(code) {
    const ctx = await browser.newContext({ timezoneId: 'Asia/Seoul', locale: 'ko-KR' });
    await ctx.addInitScript(() => {
      Object.defineProperty(navigator, 'webdriver', { get: () => false });
      navigator.sendBeacon = u => { console.log('BEACON ' + u); return true; };
      window.alert = () => {};
    });
    await ctx.route('**/*', route => {
      const at = route.request().url().split(/[?#]/)[0];
      if (!at.startsWith(HOME)) return route.abort();
      const name = at.slice(HOME.length) || 'index.html';
      let body = fs.readFileSync(path.join(site, name));
      if (name === 'assets/stats.js') body = String(body).replace(/var CODE = '[^']*'/, `var CODE = '${code}'`);
      const type = { html: 'text/html', js: 'text/javascript', css: 'text/css', svg: 'image/svg+xml' }[name.split('.').pop()] || 'application/octet-stream';
      return route.fulfill({ body, contentType: type + (type.startsWith('text') ? '; charset=utf-8' : '') });
    });
    const tabPage = await ctx.newPage();
    const sent = [];
    tabPage.on('console', m => { if (m.text().startsWith('BEACON ')) sent.push(new URL(m.text().slice(7))); });
    return { ctx, page: tabPage, sent, names: () => sent.map(u => (u.searchParams.get('e') ? '* ' : '') + u.searchParams.get('p')) };
  }
  const off = await statsRun('');
  await off.page.goto(HOME);
  await off.page.click('.entry[data-entry="k2"] [data-act="detail"]');
  check('코드가 비어 있으면 아무것도 보내지 않고 안내도 없음', [off.sent.length, await off.page.locator('#statsNote').getAttribute('hidden')], [0, '']);
  await off.ctx.close();
  const on = await statsRun('testcode');
  await on.page.goto(HOME + '?tab=week&utm_source=instagram&utm_campaign=story');
  await on.page.click('.entry[data-entry="k2"] [data-act="detail"]');
  await on.page.evaluate(() => document.querySelectorAll('#rModal a').forEach(a => a.addEventListener('click', e => e.preventDefault())));
  await on.page.click('#rModalLink');
  await on.page.click('.modal__ask a');
  check('방문과 누른 단추를 셈', on.names(), ['/contest-board/', '* 상세 보기/k2', '* 공고 보기/k2', '* 제작 문의']);
  check('유입 이름과 보내는 곳', [on.sent[0].hostname, on.sent[0].searchParams.get('q'), await on.page.locator('#statsNote').getAttribute('hidden')],
    ['testcode.goatcounter.com', '?tab=week&utm_source=instagram&utm_campaign=story', null]);
  await on.page.goto('about:blank');
  on.sent.length = 0;
  await on.page.goto(HOME + '#c=k2');
  await on.page.waitForSelector('#rModal[open]');
  check('공유 주소로 열린 상세는 누른 것으로 세지 않음', on.names(), ['/contest-board/']);
  await on.page.goto('about:blank');
  await on.page.goto(HOME);
  on.sent.length = 0;
  await on.page.goto(HOME + '#not-me');            // 이미 열린 화면에서 주소만 바꿔도 된다
  await on.page.waitForFunction(() => !location.hash);
  await on.page.reload();
  await on.page.goto('about:blank');
  await on.page.goto(HOME);
  check('내 방문 빼기', on.names(), []);
  await on.ctx.close();

  const lossy = await context.newPage();
  await lossy.route('**/core.js*', route => route.abort());
  await lossy.goto(url('index.html'));
  check('화면 파일을 못 받아도 목록은 보임', [await lossy.locator('.plain').isVisible(), await lossy.locator('.loading').count()], [true, 0]);
  await lossy.close();

  /* ── 데이터 파일이 없을 때 ──────────────────────── */
  console.log('데이터 파일 없음');
  fs.rmSync(path.join(site, 'data', 'kr.js'));
  const bare = await context.newPage();
  const bareErrors = [];
  bare.on('pageerror', e => bareErrors.push(e.message));
  await bare.goto(url('index.html'));
  check('읽지 못했다고 알리고 다시 불러오기만 보여 줌', [await bare.locator('#rFresh [data-act="reload"]').isVisible(), await bare.locator('#rQuery').isVisible(), bareErrors], [true, false, []]);

  await browser.close();
  fs.rmSync(site, { recursive: true, force: true });
  console.log(failed ? `\n실패 ${failed}건` : '\n모두 통과');
  process.exit(failed ? 1 : 0);
})().catch(error => { console.error(error); process.exit(1); });
