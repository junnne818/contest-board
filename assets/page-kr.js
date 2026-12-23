/* 국내 페이지 설정 — 점수, 필터, 카드에 무엇을 보여줄지를 정한다.
   배점을 바꾸려면 아래 SCORE 표만 고치면 된다. */
(function () {
  'use strict';
  const { esc, groupByField, tierGroup } = window.Radar;

  const MAN = 10000;
  const EOK = 100000000;
  const FAR = 99999;

  /* ── 중요도 배점 (합계 100) ───────────────────────── */
  const SCORE = {
    prizeSteps: [[5000 * MAN, 40], [2000 * MAN, 32], [1000 * MAN, 24], [500 * MAN, 16]],
    prizeSmall: 10,
    prizeUnknown: 8,
    host: { '정부·공공': 25, '대기업': 22, '지자체': 16, '기타': 10 },
    who: { '전국민': 20, '대학생': 14, '청소년·어린이': 12, '전문가한정': 10, '지역·소속한정': 8 },
    bonus: [[/채용/, 15], [/인턴|멘토/, 10], [/전시|사업화|상용화|확산/, 7], [/장관상|사장상/, 5]]
  };

  /* 상금이 구간으로만 공개된 경우 정렬·점수에 쓸 대표값 */
  function prizeValue(c) {
    if (c.prizeTotal != null) return c.prizeTotal;
    if (c.prizeMin != null && c.prizeMax != null) return (c.prizeMin + c.prizeMax) / 2;
    if (c.prizeMin != null) return c.prizeMin;
    if (c.prizeMax != null) return c.prizeMax / 2;
    return null;
  }
  const exactPrize = c => (c.prizeApprox || c.prizeTotal == null ? 0 : c.prizeTotal);

  function won(n) {
    if (n >= EOK) {
      const eok = Math.floor(n / EOK);
      const rest = Math.round((n % EOK) / MAN);
      return rest ? `${eok}억 ${rest.toLocaleString('ko-KR')}만원` : `${eok}억원`;
    }
    return `${Math.round(n / MAN).toLocaleString('ko-KR')}만원`;
  }
  function prizeLabel(c) {
    if (!c.prizeApprox && c.prizeTotal != null) return won(c.prizeTotal);
    if (c.prizeMin != null && c.prizeMax != null) return `${won(c.prizeMin)}~${won(c.prizeMax)}`;
    if (c.prizeMin != null) return `${won(c.prizeMin)} 이상`;
    if (c.prizeMax != null) return `${won(c.prizeMax)} 이하`;
    if (c.prizeTotal != null) return won(c.prizeTotal);
    return '상금 미공개';
  }

  function score(c) {
    const prize = prizeValue(c);
    const step = prize === null ? null : SCORE.prizeSteps.find(([floor]) => prize >= floor);
    const bonusText = (c.bonus || []).join(' ');
    const bonus = SCORE.bonus.find(([pattern]) => pattern.test(bonusText));
    return [
      { label: '상금 규모', max: 40, value: prize === null ? SCORE.prizeUnknown : step ? step[1] : SCORE.prizeSmall },
      { label: '주최 위상', max: 25, value: SCORE.host[c.hostType] ?? 10 },
      { label: '참가 범위', max: 20, value: SCORE.who[c.whoType] ?? 10 },
      { label: '부가 혜택', max: 15, value: bonus ? bonus[1] : 0 }
    ];
  }

  const within = days => c => c.left !== null && c.left >= 0 && c.left <= days;
  const count = n => Number(n).toLocaleString('ko-KR');
  /* 링커리어 조회수 · 스크랩 수. 얼마나 알려졌는지(=경쟁이 얼마나 몰릴지)를 가늠하는 참고값이다. */
  const reach = c => (c.views == null ? '' : `조회 ${count(c.views)}` + (c.scraps == null ? '' : ` · 스크랩 ${count(c.scraps)}`));
  const inPrize = (min, max) => c => {
    const p = prizeValue(c);
    return p !== null && p >= min && p < max;
  };

  Radar.start({
    dataVar: 'KR_DATA',
    dataFile: 'data/kr.js',
    storagePrefix: 'radar_kr_',
    text: {
      search: '공모전명 · 주최 · 키워드 검색 (예: 해커톤, 영상, 대학생)',
      empty: '조건에 맞는 공모전이 없습니다',
      noun: '공모전'
    },
    verifyLabels: { prize: '상금', deadline: '마감일' },

    score,
    searchFields: c => [c.title, c.host, c.cat, c.who, c.note].concat(c.tags || []),

    filters: items => [
      { id: 'due', label: 'D-day', single: true, options: [
        { key: 'open', label: '접수중 전체', test: c => c.left !== null && c.left >= 0 },
        { key: 'd7', label: '7일 이내 🔥', test: within(7) },
        { key: 'd14', label: '14일 이내', test: within(14) },
        { key: 'd30', label: '30일 이내', test: within(30) },
        { key: 'room', label: '2주 이상 여유', test: c => c.left !== null && c.left >= 14 },
        { key: 'tbd', label: '일정 미정', test: c => c.left === null }
      ] },
      /* 총상금 기준. 실제 목록의 대부분이 1,000만원 아래라서 그 구간을 잘게 나눴다. */
      { id: 'prize', label: '총상금', options: [
        { key: '1000', label: '1,000만원 ↑', test: inPrize(1000 * MAN, Infinity) },
        { key: '300', label: '300만~1,000만', test: inPrize(300 * MAN, 1000 * MAN) },
        { key: '100', label: '100만~300만', test: inPrize(100 * MAN, 300 * MAN) },
        { key: 'low', label: '100만원 ↓', test: inPrize(0, 100 * MAN) },
        { key: 'none', label: '미공개', test: c => prizeValue(c) === null }
      ] },
      tierGroup(),
      groupByField(items, 'cat', 'cat', '분야'),
      groupByField(items, 'whoType', 'who', '대상')
    ],

    sorts: [
      { key: 'due', label: '마감 임박순', compare: (a, b) => (a.left ?? FAR) - (b.left ?? FAR) || b.score - a.score },
      { key: 'prize', label: '상금 높은순', compare: (a, b) => (prizeValue(b) ?? -1) - (prizeValue(a) ?? -1) || (a.left ?? FAR) - (b.left ?? FAR) },
      { key: 'score', label: '중요도순', compare: (a, b) => b.score - a.score || (a.left ?? FAR) - (b.left ?? FAR) },
      { key: 'new', label: '최근 등록순', compare: (a, b) => (b.firstSeen || '').localeCompare(a.firstSeen || '') || (a.left ?? FAR) - (b.left ?? FAR) },
      { key: 'quiet', label: '조회 적은순', compare: (a, b) => (a.views ?? Infinity) - (b.views ?? Infinity) || (prizeValue(b) ?? -1) - (prizeValue(a) ?? -1) },
      { key: 'title', label: '이름순', compare: (a, b) => a.title.localeCompare(b.title, 'ko') }
    ],

    kpis: (open, ui) => {
      const soon = open.filter(within(7)).length;
      return [
        { label: '접수 가능', value: open.length, unit: '건' },
        { label: '확인된 총 상금', value: won(open.reduce((sum, c) => sum + exactPrize(c), 0)) },
        { label: '7일 내 마감', value: soon, unit: '건', tone: soon ? 'hot' : '' },
        { label: 'S·A급 공모전', value: open.filter(c => c.tier === 'S' || c.tier === 'A').length, unit: '건' },
        { label: '★ 관심 등록', value: ui.starCount(), unit: '건' }
      ];
    },
    tally: list => ` <span>· 확인된 합계 상금 <b>${won(list.reduce((sum, c) => sum + exactPrize(c), 0))}</b></span>`,

    undatedText: () => '미정',
    dueNote: (c, ui) => esc(ui.shortDate(c.deadline)),
    owner: c => c.host,
    ownerLine: c => `${c.host} · ${c.hostType}`,
    summary: (c, ui) => [ui.dueText(c), `총상금 ${prizeLabel(c)}`, c.host].filter(Boolean).join(' · '),

    prizeBlock: c => {
      const kind = prizeValue(c) === null ? ' is-none' : c.prizeApprox ? ' is-range' : '';
      return `<div class="prize"><div class="prize__line">
        <span class="prize__sum${kind}">${esc(prizeLabel(c))}</span>
        <span class="prize__side">${esc(c.topPrize || '')}</span></div></div>`;
    },
    facts: (c, ui) => [
      ['분야', esc(c.cat)],
      ['대상', esc(c.who)],
      ['마감', esc(ui.dateLabel(c.deadline) || '일정 미정')]
    ].concat(reach(c) ? [['관심', esc(reach(c))]] : []),
    badges: c => (c.tags || []).map(tag =>
      `<span class="badge${/채용|고액|AI 활용/.test(tag) ? ' badge--key' : ''}">${esc(tag)}</span>`).join(''),

    columns: [
      { head: 'D-day', cell: (c, ui) => ui.dueCell(c) },
      { head: '마감일', cls: 'nowrap', cell: (c, ui) => esc(ui.dateLabel(c.deadline) || '일정 미정') },
      { head: '등급', cell: (c, ui) => ui.tierBadge(c) },
      { head: '공모전', cls: 'name', cell: (c, ui) => ui.titleLink(c) },
      { head: '주최', cell: c => esc(c.host) },
      { head: '분야', cls: 'nowrap', cell: c => esc(c.cat) },
      { head: '총상금', cls: 'num', cell: c => esc(prizeLabel(c)) },
      { head: '대상', cls: 'nowrap', cell: c => esc(c.whoType) },
      { head: '점수', cls: 'num', cell: c => c.score },
      { head: '', cell: (c, ui) => ui.detailButton(c) }
    ],

    detailRows: (c, ui) => [
      ['마감', `${esc(ui.dateLabel(c.deadline) || '일정 미정')} <b class="duecell due--${ui.tone(c)}">${esc(ui.dueText(c))}</b>`],
      ['총상금', `<b>${esc(prizeLabel(c))}</b>` +
        (c.prizeApprox ? '<span class="hint">상금이 구간으로만 공개되어 정확한 금액이 아닙니다.</span>' : '')],
      ['시상', esc(c.topPrize || '—')],
      ['분야', esc(c.cat)],
      ['참가대상', esc(c.who)],
      c.bonus && c.bonus.length ? ['부가혜택', esc(c.bonus.join(' · '))] : null,
      reach(c) ? ['관심도', `${esc(reach(c))}<span class="hint">링커리어 공고 기준입니다. 덜 알려진 공모전일수록 경쟁이 덜할 수 있습니다(참고용).</span>`] : null,
      ['비고', esc(c.note || '—')]
    ],

    calendar: {
      skipEmptyMonths: false,
      tip: c => `${c.title} (${prizeLabel(c)})`,
      note: '날짜를 누르면 그날 마감하는 공모전을 볼 수 있습니다.',
      undated: n => `일정 미정 ${n}건은 캘린더에 표시되지 않습니다.`
    },

    csv: {
      name: 'AI공모전',
      columns: [
        ['D-day', (c, ui) => ui.dueText(c)],
        ['마감일', c => c.deadline || ''],
        ['등급', c => c.tier],
        ['점수', c => c.score],
        ['공모전', c => c.title],
        ['주최', c => c.host],
        ['분야', c => c.cat],
        ['총상금(원)', c => c.prizeTotal ?? ''],
        ['시상', c => c.topPrize || ''],
        ['참가대상', c => c.who],
        ['조회수', c => c.views ?? ''],
        ['처음 수집', c => c.firstSeen || ''],
        ['링크', c => c.url]
      ]
    }
  });
})();
