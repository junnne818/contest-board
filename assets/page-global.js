/* 해외 페이지 설정.
   국내와 다른 점: 현금(USD)과 플랫폼 크레딧을 따로 세고, 반복·상시 대회가 있으며,
   참가비 유무와 마감 시간대를 함께 보여준다. */
(function () {
  'use strict';
  const { esc, groupByField, tierGroup } = window.Radar;

  /* 원화 병기에 쓰는 참고 환율. 필요하면 이 숫자만 바꾼다. */
  const KRW_PER_USD = 1380;
  const FAR = 99999;

  const RECUR = { daily: '매일', weekly: '주간', monthly: '월간', rolling: '상시' };
  const FEE_WORD = { free: '무료', sub: '구독', paid: '유료' };
  const FEE_BADGE = {
    free: '<span class="badge badge--free">무료</span>',
    sub: '<span class="badge">구독필요</span>',
    paid: '<span class="badge badge--warn">참가비</span>'
  };

  /* ── 중요도 배점 (합계 100) ───────────────────────── */
  const SCORE = {
    cashSteps: [[500000, 35], [100000, 32], [25000, 27], [10000, 22], [5000, 17], [1000, 12]],
    cashSmall: 8,
    cashNone: 3,
    creditSteps: [[100000, 10], [25000, 8], [5000, 5]],
    creditSmall: 3,
    org: { top: 20, major: 15, mid: 10, small: 5 },
    fee: { free: 15, sub: 9, paid: 5 },
    limitedPenalty: 5,
    career: { top: 20, festival: 14, platform: 8, laurel: 4 }
  };
  const stepOf = (steps, amount) => {
    const hit = steps.find(([floor]) => amount >= floor);
    return hit ? hit[1] : null;
  };

  function score(c) {
    const limited = c.whoType === '업계 한정' || c.whoType === '학생';
    return [
      { label: '현금 상금', max: 35, value: c.cash ? stepOf(SCORE.cashSteps, c.cash) ?? SCORE.cashSmall : SCORE.cashNone },
      { label: '크레딧·부상', max: 10, value: c.credit ? stepOf(SCORE.creditSteps, c.credit) ?? SCORE.creditSmall : 0 },
      { label: '주최 신뢰도', max: 20, value: SCORE.org[c.orgTier] ?? 8 },
      { label: '참가 용이성', max: 15, value: Math.max(0, (SCORE.fee[c.fee] ?? 8) - (limited ? SCORE.limitedPenalty : 0)) },
      { label: '커리어 가치', max: 20, value: SCORE.career[c.career] ?? 6 }
    ];
  }

  function usd(n) {
    if (n == null) return '미공개';
    if (n === 0) return '없음';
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
  const sum = (list, field) => list.reduce((total, c) => total + (c[field] || 0), 0);
  const deadlineText = (c, ui) =>
    c.deadline ? `${esc(ui.dateLabel(c.deadline))}${c.tz ? ` <b>${esc(c.tz)}</b>` : ''}` : '';

  Radar.start({
    dataVar: 'GLOBAL_DATA',
    dataFile: 'data/global.js',
    storagePrefix: 'radar_global_',
    switches: [{ key: 'krw', initial: true }],
    text: {
      search: '대회명 · 플랫폼 · 키워드 검색 (예: film, 무료, 단편)',
      empty: '조건에 맞는 대회가 없습니다',
      noun: '대회'
    },
    verifyLabels: { prize: '상금', deadline: '마감일', fee: '참가비' },

    score,
    searchFields: c => [c.title, c.org, c.cat, c.who, c.note, c.prizeText, c.feeText].concat(c.tags || []),

    filters: items => [
      { id: 'due', label: 'D-day', single: true, options: [
        { key: 'open', label: '접수중 전체', test: c => (c.left === null ? recurring(c) : c.left >= 0) },
        { key: 'd7', label: '7일 이내 🔥', test: within(7) },
        { key: 'd14', label: '14일 이내', test: within(14) },
        { key: 'd30', label: '30일 이내', test: within(30) },
        { key: 'd90', label: '90일 이내', test: within(90) },
        { key: 'room', label: '2주 이상 여유', test: c => c.left !== null && c.left >= 14 },
        { key: 'recur', label: '반복·상시', test: recurring },
        { key: 'tbd', label: '일정 미정', test: c => c.left === null && !recurring(c) }
      ] },
      { id: 'cash', label: '현금 상금', options: [
        { key: '100k', label: '$100,000 ↑', test: cashIn(100000, Infinity) },
        { key: '25k', label: '$25,000~100,000', test: cashIn(25000, 100000) },
        { key: '5k', label: '$5,000~25,000', test: cashIn(5000, 25000) },
        { key: 'low', label: '$5,000 ↓', test: cashIn(1, 5000) },
        { key: 'none', label: '현금 없음·미공개', test: c => !c.cash }
      ] },
      { id: 'kind', label: '상금 유형', options: [
        { key: 'cash', label: '💵 현금 상금', test: c => c.cash > 0 },
        { key: 'credit', label: '🎟 크레딧·구독', test: c => c.credit > 0 },
        { key: 'career', label: '🎬 상영·커리어', test: c => c.career === 'top' || c.career === 'festival' }
      ] },
      { id: 'fee', label: '참가 조건', options: [
        { key: 'free', label: '무료 출품', test: c => c.fee === 'free' },
        { key: 'sub', label: '플랫폼 구독 필요', test: c => c.fee === 'sub' },
        { key: 'paid', label: '참가비 있음', test: c => c.fee === 'paid' },
        { key: 'anyone', label: '전세계 누구나', test: c => c.whoType === '전세계 누구나' }
      ] },
      groupByField(items, 'orgType', 'org', '주최 유형'),
      groupByField(items, 'cat', 'cat', '분야'),
      tierGroup()
    ],

    sorts: [
      { key: 'due', label: '마감 임박순', compare: (a, b) => (a.left ?? FAR) - (b.left ?? FAR) || b.score - a.score },
      { key: 'cash', label: '현금 상금순', compare: (a, b) => (b.cash ?? -1) - (a.cash ?? -1) || b.score - a.score },
      { key: 'total', label: '총 상금가치순', compare: (a, b) => (b.cash || 0) + (b.credit || 0) - (a.cash || 0) - (a.credit || 0) || b.score - a.score },
      { key: 'score', label: '중요도순', compare: (a, b) => b.score - a.score || (a.left ?? FAR) - (b.left ?? FAR) },
      { key: 'new', label: '최근 등록순', compare: (a, b) => (b.firstSeen || '').localeCompare(a.firstSeen || '') || (a.left ?? FAR) - (b.left ?? FAR) },
      { key: 'title', label: '이름순', compare: (a, b) => a.title.localeCompare(b.title, 'ko') }
    ],

    kpis: (open, ui) => {
      const cash = sum(open, 'cash');
      const credit = sum(open, 'credit');
      const soon = open.filter(within(14)).length;
      return [
        { label: '접수 가능', value: open.length, unit: '건' },
        { label: '현금 상금 합계', value: usd(cash), tone: 'cash', hint: ui.switches.krw ? krw(cash) : '' },
        { label: '크레딧·부상 합계', value: usd(credit), hint: ui.switches.krw ? krw(credit) : '' },
        { label: '14일 내 마감', value: soon, unit: '건', tone: soon ? 'hot' : '' },
        { label: '무료 출품', value: open.filter(c => c.fee === 'free').length, unit: '건' }
      ];
    },
    tally: (list, ui) => {
      const cash = sum(list, 'cash');
      return ` <span>· 현금 <b style="color:var(--cash)">${usd(cash)}</b>` +
        (ui.switches.krw && cash ? ` <span class="muted">(${krw(cash)})</span>` : '') +
        `</span> <span>· 크레딧 <b style="color:var(--credit)">${usd(sum(list, 'credit'))}</b></span>`;
    },

    undatedText: c => RECUR[c.recur] || '미정',
    dueNote: (c, ui) => [ui.shortDate(c.deadline), c.tz].filter(Boolean).map(esc).join('<br>'),
    owner: c => c.org,
    ownerLine: c => `${c.org} · ${c.orgType}`,
    summary: (c, ui) => [ui.dueText(c), `현금 ${usd(c.cash)}`, c.org, c.tz ? `마감은 ${c.tz} 시간대 기준` : ''].filter(Boolean).join(' · '),

    prizeBlock: (c, ui) => `
      <div class="prize">
        <div class="prize__line"><span class="prize__key">현금</span>
          <span class="prize__sum${c.cash ? ' is-cash' : ' is-none'}">${usd(c.cash)}</span>
          ${ui.switches.krw && c.cash ? `<span class="prize__side">${krw(c.cash)}</span>` : ''}</div>
        ${c.credit ? `<div class="prize__line"><span class="prize__key">크레딧</span>
          <span class="prize__sum is-credit">${usd(c.credit)}</span>
          ${ui.switches.krw ? `<span class="prize__side">${krw(c.credit)}</span>` : ''}</div>` : ''}
        ${c.prizeText ? `<div class="prize__text">${esc(c.prizeText)}</div>` : ''}
      </div>`,
    facts: (c, ui) => [
      ['마감', c.deadline ? deadlineText(c, ui) + (c.tz ? ' 기준' : '') : esc(recurring(c) ? `${RECUR[c.recur]} 반복 · 상시` : '일정 미정')],
      ['대상', esc(c.who)],
      ['응모', esc([c.entry, c.feeText].filter(Boolean).join(' · '))]
    ],
    badges: c => (FEE_BADGE[c.fee] || '') +
      (recurring(c) ? `<span class="badge badge--key">${esc(RECUR[c.recur])} 반복</span>` : '') +
      (c.tags || []).map(tag => `<span class="badge">${esc(tag)}</span>`).join(''),

    columns: [
      { head: 'D-day', cell: (c, ui) => ui.dueCell(c) },
      { head: '마감(현지)', cls: 'nowrap', cell: (c, ui) => deadlineText(c, ui) || '—' },
      { head: '등급', cell: (c, ui) => ui.tierBadge(c) },
      { head: '대회', cls: 'name', cell: (c, ui) => ui.titleLink(c) },
      { head: '주최', cell: c => esc(c.org) },
      { head: '분야', cls: 'nowrap', cell: c => esc(c.cat) },
      { head: '현금', cls: 'num', cell: c => `<span style="color:var(--${c.cash ? 'cash' : 'ink-3'})">${usd(c.cash)}</span>` },
      { head: '크레딧', cls: 'num', cell: c => (c.credit ? `<span style="color:var(--credit)">${usd(c.credit)}</span>` : '—') },
      { head: '참가', cls: 'nowrap', cell: c => esc(FEE_WORD[c.fee] || '—') },
      { head: '점수', cls: 'num', cell: c => c.score },
      { head: '', cell: (c, ui) => ui.detailButton(c) }
    ],

    detailRows: (c, ui) => [
      ['마감', c.deadline
        ? `${deadlineText(c, ui)}${c.tz ? ' 기준' : ''} · <b class="duecell due--${ui.tone(c)}">${esc(ui.dueText(c))}</b>
           <span class="hint">표기 시간대 기준 날짜입니다. 한국 시간과 차이가 날 수 있으니 정확한 마감 시각은 공식 페이지에서 확인하세요.</span>`
        : `<b>${esc(recurring(c) ? `${RECUR[c.recur]} 반복 · 상시 접수` : '일정 미정')}</b>`],
      ['현금 상금', `<b style="color:var(--cash)">${usd(c.cash)}</b>${c.cash ? ` <span class="muted">${krw(c.cash)}</span>` : ''}`],
      c.credit ? ['크레딧·부상', `<b style="color:var(--credit)">${usd(c.credit)}</b> <span class="muted">${krw(c.credit)} 상당</span>`] : null,
      c.prizeText ? ['시상 내역', esc(c.prizeText)] : null,
      ['참가 대상', esc(c.who)],
      ['참가 조건', esc([c.feeText, c.entry ? `응모 방식: ${c.entry}` : ''].filter(Boolean).join(' · '))],
      ['분야', esc(c.cat)],
      c.bonus && c.bonus.length ? ['부가 가치', esc(c.bonus.join(' · '))] : null,
      c.note ? ['비고', esc(c.note)] : null,
      c.listing ? ['수집 출처', ui.link(c.listing, '디렉터리 페이지 ↗')] : null
    ],

    calendar: {
      skipEmptyMonths: true,
      tip: c => `${c.title} — ${usd(c.cash)}`,
      note: '날짜는 <b>표기 시간대</b> 기준입니다.',
      undated: n => `마감일이 없는 ${n}건(반복·상시 포함)은 캘린더에 표시되지 않습니다.`
    },

    csv: {
      name: '해외AI공모전',
      columns: [
        ['D-day', (c, ui) => ui.dueText(c)],
        ['마감일', c => c.deadline || ''],
        ['시간대', c => c.tz || ''],
        ['반복', c => RECUR[c.recur] || '단발'],
        ['등급', c => c.tier],
        ['점수', c => c.score],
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

  const rate = document.getElementById('fxRate');
  if (rate) rate.textContent = KRW_PER_USD.toLocaleString('ko-KR');
})();
