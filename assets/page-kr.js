/* 국내 페이지 설정 — 단추, 필터, 한 줄에 무엇을 보여줄지를 정한다. */
(function () {
  'use strict';
  const { esc, groupByField } = window.Radar;

  const MAN = 10000;
  const EOK = 100000000;
  const FAR = 99999;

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
    if (c.prizeTotal != null) return `약 ${won(c.prizeTotal)}`;            // 달러로 적힌 상금을 바꾼 값
    return '상금은 공고에서 확인';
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
      search: '공모전, 주최 검색',
      empty: '조건에 맞는 공모전이 없어요',
      noun: '공모전'
    },
    verifyLabels: { prize: '상금', deadline: '마감일' },

    weight: c => prizeValue(c) ?? -1,       // 마감일이 같을 때 상금이 큰 것부터
    quick: [
      { key: 'week', label: '7일 안에 마감', test: within(7) },
      { key: 'video', label: '영상', test: c => c.cat === 'AI영상·콘텐츠' },
      { key: 'big', label: '상금 1천만원 이상', test: inPrize(1000 * MAN, Infinity) },
      { key: 'room', label: '2주 넘게 남음', test: c => c.left !== null && c.left >= 14 }
    ],
    searchFields: c => [c.title, c.host, c.cat, c.who, c.note, c.alias].concat(c.tags || []),
    other: { file: 'data/global.js', dataVar: 'GLOBAL_DATA', page: 'global.html', label: '해외' },

    filters: items => [
      { id: 'due', label: '마감', single: true, options: [
        { key: 'd7', label: '7일 이내', test: within(7) },
        { key: 'd14', label: '14일 이내', test: within(14) },
        { key: 'd30', label: '30일 이내', test: within(30) },
      ] },
      /* 총상금 기준. 실제 목록의 대부분이 1,000만원 아래라서 그 구간을 잘게 나눴다. */
      { id: 'prize', label: '총상금', options: [
        { key: '1000', label: '1,000만원 이상', test: inPrize(1000 * MAN, Infinity) },
        { key: '300', label: '300만~1,000만', test: inPrize(300 * MAN, 1000 * MAN) },
        { key: '100', label: '100만~300만', test: inPrize(100 * MAN, 300 * MAN) },
        { key: 'low', label: '100만원 미만', test: inPrize(0, 100 * MAN) },
        { key: 'none', label: '미공개', test: c => prizeValue(c) === null }
      ] },
      groupByField(items, 'cat', 'cat', '분야'),
      groupByField(items, 'whoType', 'who', '대상')
    ],

    sorts: [
      { key: 'due', label: '마감 빠른순', compare: (a, b) => (a.left ?? FAR) - (b.left ?? FAR) || b.weight - a.weight },
      { key: 'prize', label: '상금 높은순', compare: (a, b) => (prizeValue(b) ?? -1) - (prizeValue(a) ?? -1) || (a.left ?? FAR) - (b.left ?? FAR) },
      { key: 'new', label: '새로 올라온순', compare: (a, b) => (b.firstSeen || '').localeCompare(a.firstSeen || '') || (a.left ?? FAR) - (b.left ?? FAR) },
      { key: 'quiet', label: '조회 적은순 (덜 알려진 것)', compare: (a, b) => (a.views ?? Infinity) - (b.views ?? Infinity) || (prizeValue(b) ?? -1) - (prizeValue(a) ?? -1) },
      { key: 'title', label: '이름순', compare: (a, b) => a.title.localeCompare(b.title, 'ko') }
    ],

    undatedText: () => '미정',
    dueNote: (c, ui) => esc(ui.shortDate(c.deadline)),
    ownerLine: c => c.host,
    byline: c => [c.host, c.whoType === '전국민' ? '누구나' : c.whoType === '지역·소속한정' ? c.who : c.whoType].filter(Boolean).join(' · '),
    summary: (c, ui) => [ui.dueText(c), `총상금 ${prizeLabel(c)}`, c.host].filter(Boolean).join(' · '),

    prizeLine: c => (prizeValue(c) === null ? `<span class="none">${esc(prizeLabel(c))}</span>` : `<b>${esc(prizeLabel(c))}</b>`),
    badges: c => (c.prizeNote ? '<span class="badge">전액 현금 아님</span>' : '') + (c.whoType === '지역·소속한정' ? '<span class="badge">참가 제한 있음</span>' : '') + (c.fee === 'paid' ? '<span class="badge">참가비 있음</span>' : '') + (c.tags || []).filter(tag => /AI 활용 가능|채용/.test(tag))
      .map(tag => `<span class="badge">${esc(tag)}</span>`).join(''),

    columns: [
      { head: 'D-day', cell: (c, ui) => ui.dueCell(c) },
      { head: '마감일', cls: 'nowrap', cell: (c, ui) => esc(ui.dateLabel(c.deadline) || '일정 미정') },
      { head: '공모전', cls: 'name', cell: (c, ui) => ui.titleLink(c) },
      { head: '주최', cell: c => esc(c.host) },
      { head: '분야', cls: 'nowrap', cell: c => esc(c.cat) },
      { head: '총상금', cls: 'num', cell: c => esc(prizeLabel(c)) },
      { head: '대상', cls: 'nowrap', cell: c => esc(c.whoType) },
      { head: '', cell: (c, ui) => ui.detailButton(c) }
    ],

    detailRows: (c, ui) => [
      ['마감', `<b>${esc(ui.dateLabel(c.deadline) || '공고에서 확인')}</b>${c.deadline ? '<small>마감 시각은 공고에서 확인하세요</small>' : ''}`],
      ['총상금', `<b>${esc(prizeLabel(c))}</b>` + (c.topPrize && c.topPrize !== '공고 확인 필요' ? `<small>${esc(c.topPrize)}</small>` : '') +
        (c.prizeNote ? `<small>공고 문장: <q>${esc(c.prizeNote)}</q></small>` : '')],
      ['참가 대상', esc(/^(기타|공고 확인)$/.test(c.who) ? '공고에서 확인' : c.who)],
      c.feeText ? ['참가비', esc(c.feeText)] : null,
      ['작품 권리', (c.rights && c.rights.length ? c.rights.map(line => `<q>${esc(line)}</q>`).join('') + '<small>공고에서 그대로 옮긴 문장이에요. ' : '<small>')
        + '전체 조건은 공고와 첨부파일에서 확인하세요</small>'],
      ['분야', esc(c.cat)],
      c.bonus && c.bonus.length ? ['추가 혜택', esc(c.bonus.join(', '))] : null,
      reach(c) ? ['관심', `${esc(reach(c))}<small>링커리어 기준. 낮을수록 덜 알려진 공모전이에요</small>`] : null,
      c.note ? ['참고', esc(c.note)] : null,
      c.listing && c.listing !== c.url ? ['출처', ui.link(c.listing, ui.siteName(c.listing) + '에 올라온 공고')] : null
    ],

    calendar: {
      skipEmptyMonths: false,
      tip: c => `${c.title} (${prizeLabel(c)})`,
      note: '날짜를 누르면 그날 마감하는 공모전이 보여요.',
      undated: n => `마감일을 알 수 없는 ${n}개는 목록에서 볼 수 있어요.`
    },

    csv: {
      name: 'AI공모전',
      columns: [
        ['D-day', (c, ui) => ui.dueText(c)],
        ['마감일', c => c.deadline || ''],
        ['공모전', c => c.title],
        ['주최', c => c.host],
        ['분야', c => c.cat],
        ['총상금(원)', c => c.prizeTotal ?? ''],
        ['시상', c => c.topPrize || ''],
        ['시상 방식(공고 문장)', c => c.prizeNote || ''],
        ['작품 권리(공고 문장)', c => (c.rights || []).join(' / ')],
        ['참가대상', c => c.who],
        ['조회수', c => c.views ?? ''],
        ['처음 수집', c => c.firstSeen || ''],
        ['링크', c => c.url]
      ]
    }
  });
})();
