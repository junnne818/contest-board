/* 해외 페이지 설정.
   국내와 다른 점: 현금(USD)과 플랫폼 크레딧을 따로 세고, 반복·상시 대회가 있으며,
   참가비 유무와 마감 시간대를 함께 보여준다. */
(function () {
  'use strict';
  const { esc, groupByField } = window.Radar;

  /* 원화 병기에 쓰는 참고 환율. 필요하면 이 숫자만 바꾼다. */
  const KRW_PER_USD = 1380;
  const FAR = 99999;

  const RECUR = { daily: '매일', weekly: '주간', monthly: '월간', rolling: '상시' };
  const FEE_WORD = { free: '무료', sub: '구독', paid: '유료' };
  function usd(n) {
    if (n == null) return '상금은 공고에서 확인';
    if (n === 0) return '현금 상금 없음';
    return '$' + n.toLocaleString('en-US');
  }
  function krw(n) {
    if (!n) return '';
    const value = n * KRW_PER_USD;
    if (value >= 100000000) {
      const eok = value / 100000000;
      return `약 ${eok >= 10 ? Math.round(eok) : eok.toFixed(1)}억원`;
    }
    return `약 ${Math.round(value / 10000).toLocaleString('ko-KR')}만원`;
  }

  const recurring = c => Boolean(c.recur) && c.recur !== 'once';
  const within = days => c => c.left !== null && c.left >= 0 && c.left <= days;
  const cashIn = (min, max) => c => c.cash != null && c.cash >= min && c.cash < max;
  const deadlineText = (c, ui) =>
    c.deadline ? `${esc(ui.dateLabel(c.deadline))}${c.tz ? ` <b>${esc(c.tz)}</b>` : ''}` : '';

  Radar.start({
    dataVar: 'GLOBAL_DATA',
    dataFile: 'data/global.js',
    storagePrefix: 'radar_global_',
    text: {
      search: '대회, 주최 검색',
      empty: '조건에 맞는 대회가 없어요',
      noun: '대회'
    },
    verifyLabels: { prize: '상금', deadline: '마감일', fee: '참가비' },

    weight: c => (c.cash || 0) + (c.credit || 0) / 10,
    undatedGroup: '상시 접수',
    openEnded: c => recurring(c),
    quick: [
      { key: 'best', label: '무료 + 현금 상금', test: c => c.fee === 'free' && c.cash > 0 && !(c.verify || []).includes('prize') },
      { key: 'week', label: '7일 안에 마감', test: within(7) },
      { key: 'free', label: '무료 출품', test: c => c.fee === 'free' },
      { key: 'cash', label: '현금 상금 있음', test: c => c.cash > 0 },
      { key: 'room', label: '2주 넘게 남음', test: c => c.left !== null && c.left >= 14 }
    ],
    searchFields: c => [c.title, c.org, c.cat, c.who, c.note, c.prizeText, c.feeText, c.alias].concat(c.tags || []),
    other: { file: 'data/kr.js', dataVar: 'KR_DATA', page: 'index.html', label: '국내' },

    filters: items => [
      { id: 'due', label: '마감', single: true, options: [
        { key: 'd7', label: '7일 이내', test: within(7) },
        { key: 'd14', label: '14일 이내', test: within(14) },
        { key: 'd30', label: '30일 이내', test: within(30) },
        { key: 'd90', label: '90일 이내', test: within(90) },
        { key: 'recur', label: '반복·상시', test: recurring },
      ] },
      { id: 'cash', label: '현금 상금', options: [
        { key: '100k', label: '$100,000 이상', test: cashIn(100000, Infinity) },
        { key: '25k', label: '$25,000~100,000', test: cashIn(25000, 100000) },
        { key: '5k', label: '$5,000~25,000', test: cashIn(5000, 25000) },
        { key: 'low', label: '$5,000 미만', test: cashIn(1, 5000) },
        { key: 'none', label: '없거나 미공개', test: c => !c.cash }
      ] },
      { id: 'fee', label: '참가 조건', options: [
        { key: 'free', label: '무료 출품', test: c => c.fee === 'free' },
        { key: 'sub', label: '플랫폼 구독 필요', test: c => c.fee === 'sub' },
        { key: 'paid', label: '참가비 있음', test: c => c.fee === 'paid' },
        { key: 'anyone', label: '전세계 누구나', test: c => c.whoType === '전세계 누구나' }
      ] },
      groupByField(items, 'orgType', 'org', '주최 유형'),
      groupByField(items, 'cat', 'cat', '분야')
    ],

    sorts: [
      { key: 'due', label: '마감 빠른순', compare: (a, b) => (a.left ?? FAR) - (b.left ?? FAR) || b.weight - a.weight },
      { key: 'cash', label: '현금 상금순', compare: (a, b) => (b.cash ?? -1) - (a.cash ?? -1) || b.weight - a.weight },
      { key: 'new', label: '새로 올라온순', compare: (a, b) => (b.firstSeen || '').localeCompare(a.firstSeen || '') || (a.left ?? FAR) - (b.left ?? FAR) }
    ],

    undatedText: c => RECUR[c.recur] || '미정',
    dueNote: (c, ui) => esc(ui.shortDate(c.deadline)),
    ownerLine: c => c.org,
    byline: c => c.org,
    summary: (c, ui) => [ui.dueText(c), c.cash ? `상금 ${usd(c.cash)}` : '', c.org, c.tz ? `마감은 ${c.tz} 시간대 기준` : ''].filter(Boolean).join(' · '),

    prizeLine: c => {
      if (c.cash) return `<b>${usd(c.cash)}</b> <span>${krw(c.cash)}</span>`;
      if (c.credit) return `<b>크레딧 ${usd(c.credit)}</b>`;
      return `<span class="none">${usd(c.cash)}</span>`;
    },
    badges: c => (c.whoType === '지역 제한' ? '<span class="badge">지역 제한</span>' : '') + (c.fee === 'free' ? '<span class="badge badge--good">무료</span>'
      : c.fee ? `<span class="badge">${c.fee === 'sub' ? '구독 필요' : '참가비 있음'}</span>` : ''),

    columns: [
      { head: 'D-day', cell: (c, ui) => ui.dueCell(c) },
      { head: '마감(현지)', cls: 'nowrap', cell: (c, ui) => deadlineText(c, ui) || '—' },
      { head: '대회', cls: 'name', cell: (c, ui) => ui.titleLink(c) },
      { head: '주최', cell: c => esc(c.org) },
      { head: '분야', cls: 'nowrap', cell: c => esc(c.cat) },
      { head: '현금', cls: 'num', cell: c => usd(c.cash) },
      { head: '크레딧', cls: 'num', cell: c => (c.credit ? usd(c.credit) : '—') },
      { head: '참가', cls: 'nowrap', cell: c => esc(FEE_WORD[c.fee] || '—') },
      { head: '', cell: (c, ui) => ui.detailButton(c) }
    ],

    detailRows: (c, ui) => [
      ['마감', c.deadline
        ? `<b>${esc(ui.dateLabel(c.deadline))}</b><small>${esc(c.tz && c.tz !== '현지' ? c.tz + ' 시간' : '현지 시간')} 기준. 한국과 하루 차이 날 수 있어요</small>`
        : `<b>${esc(recurring(c) ? `${RECUR[c.recur]} 반복 · 상시 접수` : '공고에서 확인')}</b>`],
      ['상금', `<b>${usd(c.cash)}</b>` + (c.cash ? `<small>${krw(c.cash)} (1달러 ${KRW_PER_USD.toLocaleString('ko-KR')}원으로 계산)</small>` : '')],
      c.credit ? ['크레딧', `<b>${usd(c.credit)}</b><small>AI 서비스 이용권이라 현금으로 바꿀 수 없어요</small>`] : null,
      c.prizeText && !/공고 확인/.test(c.prizeText) ? ['시상 내역', esc(c.prizeText)] : null,
      ['참가비', esc(c.feeText || '공고에서 확인')],
      ['참가 대상', esc(c.who)],
      c.entry ? ['내는 방법', esc(c.entry)] : null,
      ['분야', esc(c.cat)],
      c.bonus && c.bonus.length ? ['추가 혜택', esc(c.bonus.join(', '))] : null,
      c.note ? ['참고', esc(c.note)] : null,
      c.listing ? ['출처', ui.link(c.listing, ui.siteName(c.listing) + '의 대회 소개 (영어)')] : null
    ],

    calendar: {
      skipEmptyMonths: true,
      tip: c => `${c.title} — ${usd(c.cash)}`,
      note: '날짜는 현지 시간 기준이에요.',
      undated: n => `마감일이 없는 ${n}개는 목록에서 볼 수 있어요.`
    },

    csv: {
      name: '해외AI공모전',
      columns: [
        ['D-day', (c, ui) => ui.dueText(c)],
        ['마감일', c => c.deadline || ''],
        ['시간대', c => c.tz || ''],
        ['반복', c => RECUR[c.recur] || '단발'],
        ['대회', c => c.title],
        ['주최', c => c.org],
        ['분야', c => c.cat],
        ['현금USD', c => c.cash ?? ''],
        ['현금KRW', c => (c.cash ? c.cash * KRW_PER_USD : '')],
        ['크레딧USD', c => c.credit || ''],
        ['참가조건', c => c.feeText || ''],
        ['응모방식', c => c.entry || ''],
        ['대상', c => c.who],
        ['처음 수집', c => c.firstSeen || ''],
        ['링크', c => c.url]
      ]
    }
  });
})();
