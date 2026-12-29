/* 공통 엔진.
   페이지별 설정(page-kr.js, page-global.js)이 Radar.start(설정)을 부르면
   배너 · 요약 · 필터 · 카드/표/캘린더 · 상세 창을 그린다.

   type="module" 을 쓰지 않는 이유: 모듈은 file:// 에서 막힌다.
   일반 <script> 는 더블클릭으로 연 파일에서도 동작한다. */
(function () {
  'use strict';

  const DAY_MS = 86400000;
  const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];
  const MAX_MONTHS = 18;
  const VIEWS = ['card', 'table', 'calendar'];
  const NEW_DAYS = 7;        // 처음 수집된 지 이만큼 안 지났으면 '새로 올라옴'
  const NEW_MAX_DAYS = 30;   // 오랜만에 열었을 때 거슬러 올라가는 한도
  const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

  /* 수집한 문자열은 전부 이 함수를 거쳐 innerHTML 에 들어간다.
     제목에 꺾쇠가 든 공모전이 실제로 있고, 외부에서 긁어 온 값이기도 하다. */
  /* 검색 대상 글. 붙여 쓴 것도 넣어 띄어쓰기가 달라도 찾는다. */
  const fold = text => String(text).normalize('NFD').replace(/[\u0300-\u036f]/g, '').normalize('NFC')
    .toLowerCase().replace(/[‘’]/g, "'").replace(/[‐-―]/g, '-');      // 'Dobogó' 를 dobogo 로도 찾는다
  const searchText = fields => {
    const text = fold(fields.filter(Boolean).join(' '));
    return text + ' ' + text.replace(/\s+/g, '');
  };

  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ESCAPES[ch]);
  const pad2 = n => String(n).padStart(2, '0');
  const safeUrl = url => (/^https?:\/\//i.test(url || '') ? url : '#');

  const TODAY = new Date();
  TODAY.setHours(0, 0, 0, 0);

  function toDate(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
    return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
  }
  function isoOf(date) {
    return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
  }
  /* 마감까지 남은 날. 보는 사람의 시간대에서 자정 기준으로 센다. */
  function daysLeft(iso) {
    const date = toDate(iso);
    return date ? Math.round((date - TODAY) / DAY_MS) : null;
  }
  function dateLabel(iso) {
    const d = toDate(iso);
    return d ? `${d.getFullYear()}.${pad2(d.getMonth() + 1)}.${pad2(d.getDate())}(${WEEKDAYS[d.getDay()]})` : '';
  }
  function shortDate(iso) {
    const d = toDate(iso);
    return d ? `${pad2(d.getMonth() + 1)}.${pad2(d.getDate())}(${WEEKDAYS[d.getDay()]})` : '';
  }
  function addDays(date, n) {
    return new Date(date.getFullYear(), date.getMonth(), date.getDate() + n);
  }

  /* ── 캘린더 일정 (.ics · 구글 캘린더) ─────────────── */
  const icsText = text => String(text ?? '').replace(/\\/g, '\\\\').replace(/([;,])/g, '\\$1').replace(/\r?\n/g, '\\n');
  function icsFold(line) {                              // 한 줄은 75바이트까지 (RFC 5545)
    const encoder = new TextEncoder();
    let out = '', width = 0;
    for (const ch of line) {
      const size = encoder.encode(ch).length;
      if (width + size > 73) { out += '\r\n '; width = 1; }
      out += ch;
      width += size;
    }
    return out;
  }
  /* 마감일 하루짜리 일정. 알림은 사흘 전과 하루 전 아침 9시에 울린다. */
  function icsFile(event) {
    const day = event.date.replace(/-/g, '');
    const next = isoOf(addDays(toDate(event.date), 1)).replace(/-/g, '');
    const stamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+/, '');
    const alarm = (note, trigger) =>
      ['BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:' + icsText(note), 'TRIGGER:' + trigger, 'END:VALARM'];
    return [
      'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//contest-board//KO', 'CALSCALE:GREGORIAN',
      'BEGIN:VEVENT',
      'UID:' + String(event.id).replace(/[^A-Za-z0-9._-]/g, '-') + '@contest-board',
      'DTSTAMP:' + stamp,
      'DTSTART;VALUE=DATE:' + day,
      'DTEND;VALUE=DATE:' + next,
      'SUMMARY:' + icsText(event.title),
      'DESCRIPTION:' + icsText(event.note + '\n' + event.url),
      'URL:' + event.url
    ].concat(alarm('마감 3일 전', '-PT63H'), alarm('내일 마감', '-PT15H'), ['END:VEVENT', 'END:VCALENDAR'])
      .map(icsFold).join('\r\n') + '\r\n';
  }
  function googleCalendarUrl(event) {
    const day = event.date.replace(/-/g, '');
    const next = isoOf(addDays(toDate(event.date), 1)).replace(/-/g, '');
    return 'https://calendar.google.com/calendar/render?action=TEMPLATE' +
      '&text=' + encodeURIComponent(event.title) + '&dates=' + day + '/' + next +
      '&details=' + encodeURIComponent(event.note + '\n' + event.url);
  }
  function saveFile(name, text, type) {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([text], { type }));
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  function dueTone(left) {
    if (left === null || left < 0) return 'none';
    if (left <= 7) return 'hot';
    if (left <= 21) return 'warm';
    return 'cool';
  }

  const svg = body => `<svg viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
  const ICON = {
    close: svg('<path d="M6 6l12 12M18 6L6 18"/>'),
    star: svg('<path class="fill" d="M12 20.3S3.6 15.4 3.6 9.3A4.6 4.6 0 0 1 12 6.7a4.6 4.6 0 0 1 8.4 2.6c0 6.1-8.4 11-8.4 11z"/>')
  };
  /* 인스타그램 · 페이스북 · 카카오톡 안의 브라우저는 파일 내려받기를 무시한다. */
  const IN_APP = /Instagram|FBAN|FBAV|KAKAOTALK|Line\//i.test(navigator.userAgent);

  function makeStore(prefix) {
    return {
      read(key, fallback) {
        try {
          const value = JSON.parse(localStorage.getItem(prefix + key));
          return value ?? fallback;
        } catch (e) {
          return fallback;
        }
      },
      write(key, value) {
        try { localStorage.setItem(prefix + key, JSON.stringify(value)); } catch (e) { /* 저장 실패는 무시 */ }
      }
    };
  }

  /* 데이터에 실제로 있는 값으로 필터 묶음을 만든다 (분야 · 참가대상 등). */
  function groupByField(items, field, id, label) {
    const values = [...new Set(items.map(c => c[field]).filter(Boolean))].sort((a, b) => (a === '기타') - (b === '기타'));
    return { id, label, options: values.map(v => ({ key: v, label: v, test: c => c[field] === v })) };
  }
  function start(cfg) {
    const root = document.getElementById('app');
    const bundle = window[cfg.dataVar] || null;
    const records = bundle && Array.isArray(bundle.contests) ? bundle.contests : [];
    const meta = (bundle && bundle._meta) || {};
    const store = makeStore(cfg.storagePrefix);

    /* '새로 올라옴' = 최근 7일 안에 처음 수집된 대회. 오랜만에 열었다면 지난 방문일까지
       거슬러 올라간다(최대 30일). 방문일은 날짜가 바뀔 때만 갱신하므로 같은 날 여러 번
       열어도 표시가 사라지지 않는다. 기록을 시작한 날 본 대회는 원래 있던 것이라 뺀다. */
    const todayIso = isoOf(TODAY);
    const visit = store.read('visit', {});
    if (visit.last !== todayIso) {
      visit.prev = visit.last || null;
      visit.last = todayIso;
      store.write('visit', visit);
    }
    const weekAgo = isoOf(addDays(TODAY, -NEW_DAYS));
    const monthAgo = isoOf(addDays(TODAY, -NEW_MAX_DAYS));
    const sinceVisit = Boolean(visit.prev) && visit.prev < weekAgo;
    const newSince = sinceVisit ? (visit.prev < monthAgo ? monthAgo : visit.prev) : weekAgo;
    const isNew = c => Boolean(c.firstSeen) && c.firstSeen > newSince && c.firstSeen !== meta.trackedSince;
    const starred = new Set(store.read('star', []));
    const applied = new Set(store.read('done', []));
    const items = records.map(rec => {
      const item = Object.assign({}, rec, { left: daysLeft(rec.deadline), weight: cfg.weight(rec), isNew: isNew(rec) });
      item.haystack = searchText(cfg.searchFields(item));
      return item;
    });
    const byId = new Map(items.map(c => [String(c.id), c]));

    const isClosed = c => c.left !== null && c.left < 0;
    const needsCheck = c => Array.isArray(c.verify) && c.verify.length > 0;
    const verifyText = c => c.verify.map(v => cfg.verifyLabels[v] || v).join('·');

    function dueText(c) {
      if (c.left === null) return cfg.undatedText ? cfg.undatedText(c) : '미정';
      if (c.left < 0) return '마감';
      if (c.left === 0) return '오늘';
      return 'D-' + c.left;
    }

    /* 어느 모음 사이트에서 본 공고인지 이름으로 밝힌다. */
    const SITES = { 'linkareer.com': '링커리어', 'www.wevity.com': '위비티', 'aifactory.space': '인공지능팩토리',
      'www.contestkorea.com': '콘테스트코리아', 'cine21.com': '씨네21', 'filmmakers.festhome.com': 'Festhome',
      'aifilmcontests.com': 'AI Film Contests', 'devpost.com': 'Devpost' };
    const siteName = url => {
      try {
        const host = new URL(url).hostname;
        return SITES[host] || SITES[Object.keys(SITES).find(key => host.endsWith('.' + key))] || '모음 사이트';
      } catch (e) { return '모음 사이트'; }
    };

    /* 페이지 설정이 HTML 조각을 만들 때 쓰는 도구 모음 */
    const ui = {
      esc, dateLabel, shortDate, dueText, siteName,
      tone: c => dueTone(c.left),
      newTag: c => (c.isNew ? '<span class="newtag">새 공고</span>' : ''),
      dueCell: c => `<span class="duecell due--${dueTone(c.left)}">${esc(dueText(c))}</span>`,
      titleLink: c =>
        `<a data-stat="공고 보기" data-id="${esc(c.id)}" href="${esc(safeUrl(c.url))}" target="_blank" rel="noopener noreferrer">${esc(c.title)}</a>` +
        (c.isNew ? ' ' + ui.newTag(c) : '') +
        (needsCheck(c) ? ' <span class="warnmark">확인 필요</span>' : ''),
      link: (url, label) =>
        `<a href="${esc(safeUrl(url))}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`,
      detailButton: c => `<button class="btn btn--small" data-act="detail" data-id="${esc(c.id)}">상세</button>`
    };

    const groups = cfg.filters(items);
    /* 고른 필터 · 정렬 · 보기 방식은 이 브라우저에 기억해 두고 다음에 그대로 연다.
       '내 조건'을 한 번 맞춰 두면 매번 다시 고르지 않아도 된다. 지금은 없는 선택지는 버린다. */
    let back = null;                                  // 공고를 보고 뒤로 온 경우: 떠나기 전 조건 그대로
    try { back = history.state && history.state.ui; } catch (e) { /* 주소 기록을 못 쓰는 환경 */ }
    const asking = back ? '' : (new URLSearchParams(location.search).get('q') || '').slice(0, 80);
    /* 다른 목록에서 검색어를 들고 온 경우: 기억해 둔 필터가 결과를 가리지 않게 비우고 연다.
       무언가 고르기 전까지는 기억해 둔 조건을 덮어쓰지 않는다. */
    let visiting = back ? Boolean(back.visiting) : Boolean(asking);
    const memory = store.read('ui', {}) || {};
    const saved = back || (visiting ? { sort: memory.sort, view: memory.view } : memory);
    const savedPicks = g => (saved.picks && Array.isArray(saved.picks[g.id]) ? saved.picks[g.id] : [])
      .map(String).filter(key => g.options.some(o => String(o.key) === key));
    /* 마감일도 없고 상시 접수도 아니면 지금 낼 수 있는지 알 수 없다. 따로 모아 둔다. */
    const hasTerm = c => c.left !== null || Boolean(cfg.openEnded && cfg.openEnded(c));
    /* 맨 위 한 줄 단추. 주소에 ?tab=week 처럼 적으면 그 단추가 눌린 채 열린다 (스토리 링크용). */
    const quick = [{ key: 'all', label: '접수 중', test: hasTerm }].concat(cfg.quick, [
      { key: 'new', label: '새 공고', test: c => c.isNew },
      { key: 'star', label: '찜', test: c => starred.has(c.id) },
      { key: 'tbd', label: '마감일 확인 필요', test: c => !hasTerm(c) }
    ]);
    const asked = new URLSearchParams(location.search).get('tab');
    const state = {
      query: back ? String(back.query || '') : asking,
      quick: [back && back.quick, asked, 'all'].find(k => quick.some(q => q.key === k)),
      day: null,
      sort: cfg.sorts.some(s => s.key === saved.sort) ? saved.sort : cfg.sorts[0].key,
      view: VIEWS.includes(saved.view) ? saved.view : 'card',
      picks: Object.fromEntries(groups.map(g => [g.id, new Set(g.single ? savedPicks(g).slice(0, 1) : savedPicks(g))])),
      showClosed: Boolean(back && back.showClosed),
      hideDone: Boolean(saved.hideDone),
      filtersOpen: false
    };
    const FLAGS = [
      { key: 'showClosed', label: '마감된 것도 보기' },
      { key: 'hideDone', label: '지원한 것 숨기기' }
    ];
    const setHistory = (extra, url) => {
      try { history.replaceState(Object.assign({}, history.state, extra), '', url); } catch (e) { /* 없어도 화면은 쓴다 */ }
    };
    const remember = () => {
      const ui = { sort: state.sort, view: state.view, hideDone: state.hideDone,
        picks: Object.fromEntries(groups.map(g => [g.id, [...state.picks[g.id]]])) };
      store.write('ui', visiting ? Object.assign({}, memory, { sort: ui.sort, view: ui.view }) : ui);
      setHistory({ ui: Object.assign({ query: state.query, quick: state.quick, showClosed: state.showClosed, visiting }, ui) });
    };
    const activeCount = () =>
      groups.reduce((n, g) => n + state.picks[g.id].size, 0) + FLAGS.filter(f => state[f.key]).length;

    /* ── 뼈대 ─────────────────────────────────────── */
    const chip = (attrs, label, count) =>
      `<button class="chip" ${attrs} aria-pressed="false">${esc(label)}` +
      (count === undefined ? '' : ` <small>${count}</small>`) + '</button>';

    const groupRows = groups.map((g, index) => {
      const chips = g.options.map(o => chip(`data-group="${esc(g.id)}" data-key="${esc(o.key)}"`, o.label, 0)).join('');
      const tail = index === groups.length - 1
        ? `<span class="panel__gap"></span>
           <div class="chips">${FLAGS.map(f => chip(`data-flag="${f.key}"`, f.label)).join('')}</div>
           <div class="panel__end"><button class="reset" data-act="reset">조건 지우기</button>
             <button class="btn btn--main" id="rApply" data-act="apply"></button></div>`
        : '';
      return `<div class="panel__row"><span class="panel__label">${esc(g.label)}</span>
        <div class="chips" data-role="picks">${chips}</div>${tail}</div>`;
    }).join('');

    root.innerHTML = `
      <div id="rFresh"></div>
      <div class="quick" id="rQuick" role="group" aria-label="자주 찾는 조건">
        ${quick.map(q => `<button class="tab" data-quick="${q.key}" aria-pressed="false">${esc(q.label)} <small></small></button>`).join('')}
      </div>
      <section class="panel" id="rPanel" aria-label="검색과 필터">
        <div class="panel__main">
          <input class="field" id="rQuery" type="search" autocomplete="off" enterkeyhint="search"
                 aria-label="검색" placeholder="${esc(cfg.text.search)}">
          <button class="filterbtn" id="rFilterBtn" data-act="filters" aria-expanded="false" aria-controls="rFilters">
            필터<small id="rActive"></small></button>
        </div>
        <div class="panel__filters" id="rFilters">${groupRows}</div>
      </section>
      <div class="bar">
        <div class="count" id="rCount" tabindex="-1"></div><p class="sr" id="rSay" role="status"></p>
        <select class="pick" id="rSort" aria-label="정렬">
          ${cfg.sorts.map(s => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join('')}
        </select>
        <div class="views" id="rViews" role="group" aria-label="보기 방식">
          <button data-view="card" aria-pressed="true">목록</button>
          <button data-view="calendar" aria-pressed="false">달력</button>
          <button data-view="table" aria-pressed="false">표</button>
        </div>
      </div>
      <div id="rOther"></div>
      <div id="rView"></div>
      <dialog class="modal" id="rModal" aria-labelledby="rModalTitle">
        <button class="modal__x" data-act="close" aria-label="닫기">${ICON.close}</button>
        <div class="modal__head"><span class="due" id="rModalDue"></span><h2 id="rModalTitle" tabindex="-1" autofocus></h2><p id="rModalOwner"></p></div>
        <div class="modal__body" id="rModalBody"></div>
        <div class="modal__foot">
          <button class="btn btn--icon" id="rModalStar" data-act="star" aria-label="찜하기"></button>
          <a class="btn btn--main" id="rModalLink" data-stat="공고 보기" target="_blank" rel="noopener noreferrer">공고 보러 가기</a>
        </div>
      </dialog>`;

    const $ = id => document.getElementById(id);
    const modal = $('rModal');

    /* ── 필터 · 정렬 ──────────────────────────────── */
    function visible() {
      const words = fold(state.query).split(/\s+/).filter(Boolean);
      const everywhere = words.length && state.quick === 'all';      // 검색은 마감일을 모르는 것까지 찾는다
      const list = items.filter(c => {
        if (!state.showClosed && isClosed(c)) return false;
        if (state.hideDone && applied.has(c.id)) return false;
        if (!everywhere && !quick.find(q => q.key === state.quick).test(c)) return false;
        for (const g of groups) {                      // 묶음끼리는 AND, 묶음 안에서는 OR
          const picked = state.picks[g.id];
          if (picked.size && !g.options.some(o => picked.has(o.key) && o.test(c))) return false;
        }
        return words.every(word => c.haystack.includes(word));
      });
      const sorter = cfg.sorts.find(s => s.key === state.sort) || cfg.sorts[0];
      return list.sort(sorter.compare);
    }

    function syncControls() {
      root.querySelectorAll('.chip[data-group]').forEach(b =>
        b.setAttribute('aria-pressed', String(state.picks[b.dataset.group].has(b.dataset.key))));
      root.querySelectorAll('.chip[data-flag]').forEach(b =>
        b.setAttribute('aria-pressed', String(state[b.dataset.flag])));
      root.querySelectorAll('#rViews button').forEach(b =>
        b.setAttribute('aria-pressed', String(b.dataset.view === state.view)));
      root.querySelectorAll('[data-quick]').forEach(b =>
        b.setAttribute('aria-pressed', String(b.dataset.quick === state.quick)));
      $('rSort').value = state.sort;
      $('rPanel').classList.toggle('is-open', state.filtersOpen);
      $('rFilterBtn').setAttribute('aria-expanded', String(state.filtersOpen));
    }

    /* 칩 옆 숫자는 지금 목록에 나올 수 있는 대회만 센다 (마감분은 '마감 포함'일 때만). */
    function paintCounts() {
      const pool = state.showClosed ? items : items.filter(c => !isClosed(c));
      root.querySelectorAll('.chip[data-group]').forEach(b => {
        const group = groups.find(g => g.id === b.dataset.group);
        const option = group.options.find(o => String(o.key) === b.dataset.key);
        const n = pool.filter(option.test).length;
        b.querySelector('small').textContent = n;
        // 눌러도 달라지는 것이 없는 단추는 숨긴다
        b.hidden = (!n || n === pool.length) && b.getAttribute('aria-pressed') !== 'true';
      });
      root.querySelectorAll('.panel__row').forEach(row => {
        const pick = row.querySelector('[data-role="picks"]');
        const off = [...pick.children].filter(b => !b.hidden).length < 1;
        pick.hidden = off;
        row.querySelector('.panel__label').hidden = off;
      });
      root.querySelectorAll('[data-quick]').forEach(b => {
        const n = pool.filter(quick.find(q => q.key === b.dataset.quick).test).length;
        b.querySelector('small').textContent = n;
        b.hidden = !n && b.dataset.quick !== state.quick && b.dataset.quick !== 'all';
      });
    }

    /* ── 그리기 ───────────────────────────────────── */
    const blank = (title, body) => `<div class="blank"><b>${esc(title)}</b>${esc(body)}</div>`;

    const starButton = c => {
      const on = starred.has(c.id);
      return `<button class="entry__star${on ? ' is-on' : ''}" data-act="star" data-id="${esc(c.id)}"
        aria-pressed="${on}" aria-label="${esc(c.title)} 찜하기">${ICON.star}</button>`;
    };

    /* 한 줄 = 언제까지 · 무엇 · 얼마. 줄 전체가 상세를 여는 단추다. */
    function cardHTML(c) {
      const id = esc(c.id);
      const done = applied.has(c.id);
      const classes = ['entry', done ? 'is-done' : '', isClosed(c) ? 'is-closed' : ''].filter(Boolean).join(' ');
      const dateDoubt = needsCheck(c) && c.verify.includes('deadline') && c.left !== null;
      const notes = ui.newTag(c) + (dateDoubt ? '<span class="badge">마감일 확인</span>' : '') + cfg.badges(c, ui) + (done ? '<span class="badge">지원함</span>' : '');
      return `
        <li class="${classes}" data-entry="${id}">
          <div class="due due--${dueTone(c.left)}"><b>${esc(dueText(c))}</b><span>${cfg.dueNote(c, ui)}</span></div>
          <div class="entry__main">
            <h3><button data-act="detail" data-id="${id}">${esc(c.title)}</button></h3>
            <p class="entry__by">${esc(cfg.byline(c))}</p>
            <p class="entry__prize">${cfg.prizeLine(c, ui)}</p>
            ${notes ? `<p class="badges">${notes}</p>` : ''}
          </div>
          ${starButton(c)}
        </li>`;
    }

    /* 마감 임박순일 때는 '언제까지인가'로 묶어 보여준다. 목록을 훑는 기준이 마감일이기 때문이다. */
    function dueGroup(c) {
      if (c.left === null) return cfg.undatedGroup || '마감일 확인 필요';
      if (c.left < 0) return '마감됨';
      if (c.left <= 1) return '오늘 · 내일 마감';
      if (c.left <= 7) return '7일 안에 마감';
      if (c.left <= 14) return '2주 안에 마감';
      if (c.left <= 30) return '한 달 안에 마감';
      return '아직 여유 있어요';
    }
    function listHTML(list) {
      const sections = new Map();
      list.forEach(c => {
        const name = state.sort === 'due' ? dueGroup(c) : cfg.sorts.find(s => s.key === state.sort).label;
        if (!sections.has(name)) sections.set(name, []);
        sections.get(name).push(c);
      });
      return [...sections].map(([name, rows]) => `
        <section class="group">
          <h2 class="group__head">${esc(name)} <small>${rows.length}</small></h2>
          <ul class="cards">${rows.map(cardHTML).join('')}</ul>
        </section>`).join('');
    }

    function tableHTML(list) {
      const cols = cfg.columns;
      const head = cols.map(col => `<th${col.cls ? ` class="${col.cls}"` : ''}>${esc(col.head)}</th>`).join('');
      const body = list.map(c =>
        `<tr${applied.has(c.id) ? ' class="is-done"' : ''}>` +
        cols.map(col => `<td${col.cls ? ` class="${col.cls}"` : ''}>${col.cell(c, ui)}</td>`).join('') +
        '</tr>').join('');
      return `<div class="sheet"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
    }

    function calendarHTML(list) {
      const byDay = new Map();
      list.forEach(c => {
        const date = toDate(c.deadline);
        if (!date) return;
        const key = isoOf(date);
        if (!byDay.has(key)) byDay.set(key, []);
        byDay.get(key).push(c);
      });
      if (!byDay.size) return blank('달력에 표시할 마감일이 없어요', '조건을 줄이면 더 볼 수 있어요.');

      const days = [...byDay.keys()].sort();
      const thisMonth = new Date(TODAY.getFullYear(), TODAY.getMonth(), 1);
      const first = toDate(days[0]);
      const last = toDate(days[days.length - 1]);
      let cursor = first < thisMonth ? new Date(first.getFullYear(), first.getMonth(), 1) : thisMonth;
      const end = new Date(last.getFullYear(), last.getMonth(), 1);
      const months = [];
      while (cursor <= end && months.length < MAX_MONTHS) {
        months.push(cursor);
        cursor = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1);
      }
      const cut = cursor <= end;                       // 너무 먼 날짜는 잘랐다는 뜻

      const blocks = months.map(month => {
        const y = month.getFullYear(), m = month.getMonth();
        const prefix = `${y}-${pad2(m + 1)}`;
        const count = days.filter(d => d.startsWith(prefix)).reduce((n, d) => n + byDay.get(d).length, 0);
        const isThisMonth = +month === +thisMonth;
        if (!count && cfg.calendar.skipEmptyMonths && !isThisMonth) return '';

        const cells = [];
        for (let i = new Date(y, m, 1).getDay(); i > 0; i--) cells.push('<span class="day day--pad"></span>');
        const length = new Date(y, m + 1, 0).getDate();
        for (let d = 1; d <= length; d++) {
          const iso = `${prefix}-${pad2(d)}`;
          const today = +new Date(y, m, d) === +TODAY ? ' day--today' : '';
          const here = byDay.get(iso);
          if (!here) {
            cells.push(`<span class="day${today}"><span>${d}</span><span class="day__dots"></span></span>`);
            continue;
          }
          const dots = here.slice(0, 3).map(() => '<i></i>').join('');
          const tip = here.map(c => cfg.calendar.tip(c, ui)).join(' / ');
          cells.push(`<button class="day day--has${today}" data-day="${iso}" title="${esc(tip)}"
            aria-label="${esc(`${m + 1}월 ${d}일 마감 ${here.length}건`)}"><span>${d}</span><span class="day__dots">${dots}</span></button>`);
        }
        return `<section class="month">
          <h2>${y}년 ${m + 1}월 <small>마감 ${count}건</small></h2>
          <div class="month__grid">
            ${WEEKDAYS.map(w => `<span class="month__dow">${w}</span>`).join('')}${cells.join('')}
          </div></section>`;
      }).join('');

      const undated = list.filter(c => !toDate(c.deadline)).length;
      return `<div class="months">${blocks}</div>
        <p class="legend">${esc([cfg.calendar.note, undated ? cfg.calendar.undated(undated) : '',
          cut ? `${MAX_MONTHS}개월 뒤 마감은 목록에서 볼 수 있어요.` : ''].filter(Boolean).join(' '))}</p>`;
    }

    /* 평소에는 제목 아래 한 줄로만 알리고, 갱신이 오래 멈췄을 때만 눈에 띄게 알린다. */
    function paintFresh() {
      const el = $('rFresh');
      const lead = document.getElementById('lead');
      if (!bundle) {
        el.innerHTML = `<div class="alert" role="alert"><b>목록을 불러오지 못했어요</b>
          인터넷 연결을 확인하고 다시 열어 주세요. <button class="reset" data-act="reload">다시 불러오기</button></div>`;
        return;
      }
      const made = toDate(isoOf(new Date(bundle.generatedAt)));
      const age = made ? Math.max(0, Math.round((TODAY - made) / DAY_MS)) : null;
      if (lead && age !== null) lead.textContent = `${age === 0 ? '오늘' : age === 1 ? '어제' : `${age}일 전`} 업데이트 · 로그인 없이 무료`;
      el.innerHTML = age !== null && age <= 7 ? '' : `<div class="alert"><b>목록이 ${age === null ? '언제 것인지 알 수 없어요' : `${age}일 전 것이에요`}</b>
        새로 열린 ${esc(cfg.text.noun)}가 빠져 있을 수 있어요. 마감일은 공고에서 한 번 더 확인해 주세요.</div>`;
    }

    let sayTimer = 0;
    function say(text) {                               // 화면을 못 보는 사람에게는 고르기가 끝난 뒤 한 번만 읽어 준다
      clearTimeout(sayTimer);
      sayTimer = setTimeout(() => { if ($('rSay').textContent !== text) $('rSay').textContent = text; }, 500);
    }

    function paint() {
      const list = visible();
      const was = document.activeElement;
      const held = was && was.dataset && was.dataset.act && ($('rView').contains(was) || $('rCount').contains(was))
        ? { act: was.dataset.act, id: was.dataset.id } : null;
      draw(list);
      say(`${list.length}개`);
      if (held) {                                      // 줄을 다시 그려도 초점은 누른 자리에 둔다
        const same = [...root.querySelectorAll('#rView [data-act], #rCount [data-act]')]
          .find(n => n.dataset.act === held.act && n.dataset.id === held.id);
        (same || $('rCount')).focus({ preventScroll: true });
      }
    }

    /* 찾는 대회가 반대쪽 목록에만 있을 수 있다. 검색할 때 그쪽도 세어 알려준다. */
    let otherItems = null;
    function paintOther(list) {
      const slot = $('rOther');
      const words = fold(state.query).split(/\s+/).filter(Boolean);
      slot.innerHTML = '';
      if (!words.length || !cfg.other || !bundle) return;
      if (!otherItems) {
        otherItems = [];
        const tag = document.createElement('script');
        tag.src = `${cfg.other.file}?v=${todayIso}`;
        tag.onload = () => {
          otherItems = ((window[cfg.other.dataVar] || {}).contests || [])
            .filter(c => !byId.has(String(c.id)) && !(daysLeft(c.deadline) < 0))
            .map(c => searchText([c.title, c.host, c.org, c.cat, c.who, c.note, c.prizeText, c.feeText, c.alias].concat(c.tags || [])));
          paintOther(visible());
        };
        document.head.appendChild(tag);
        return;
      }
      const n = otherItems.filter(text => words.every(w => text.includes(w))).length;
      if (n) slot.innerHTML = `<a class="other" href="${cfg.other.page}?q=${encodeURIComponent(state.query.trim())}">${cfg.other.label} 목록에도 ${n}개 있어요 <b>보기</b></a>`;
    }

    function draw(list) {
      paintCounts();
      const total = document.getElementById('total');
      if (total && bundle) total.textContent = `${items.filter(c => !isClosed(c) && hasTerm(c)).length}개`;

      const active = activeCount();
      const narrowed = active || state.query.trim() || state.quick !== 'all';
      $('rActive').textContent = active || '';
      $('rApply').textContent = `${list.length}개 보기`;
      root.classList.toggle('is-broken', !bundle);
      $('rCount').innerHTML = `<b>${list.length}개</b>` +
        (narrowed ? ` <button class="reset" data-act="reset">조건 지우기</button>` : '');
      remember();

      const view = $('rView');
      paintOther(list);
      if (!bundle) view.innerHTML = '';
      else if (!list.length) {
        const words = fold(state.query).split(/\s+/).filter(Boolean);
        const hidden = words.length ? items.filter(c => !isClosed(c) && words.every(w => c.haystack.includes(w))).length : 0;
        view.innerHTML = hidden
          ? `<div class="blank"><b>고른 조건 때문에 ${hidden}개가 가려져 있어요</b>검색어는 그대로 두고 조건만 지울 수 있어요.
            <button class="btn" data-act="unfilter">조건만 지우기</button></div>`
          : `<div class="blank"><b>${esc(cfg.text.empty)}</b>조건을 줄이면 더 볼 수 있어요.
            <button class="btn" data-act="reset">전체 보기</button></div>`;
      } else if (state.view === 'table') {
        view.innerHTML = tableHTML(list);
      } else if (state.view === 'calendar') {
        const picked = state.day ? list.filter(c => c.deadline === state.day) : [];
        view.innerHTML = calendarHTML(list) + `<section class="group" id="rDay">${picked.length
          ? `<h2 class="group__head">${esc(dateLabel(state.day))} 마감 <small>${picked.length}</small></h2><ul class="cards">${picked.map(cardHTML).join('')}</ul>` : ''}</section>`;
      } else {
        view.innerHTML = listHTML(list);
      }
    }

    /* ── 상세 창 ──────────────────────────────────── */
    const eventOf = c => ({
      id: c.id, date: c.deadline, title: `[마감] ${c.title}`, url: safeUrl(c.url),
      note: cfg.summary ? cfg.summary(c, ui) : ''
    });
    const detailId = () => {
      const match = /^#c=(.+)$/.exec(location.hash);
      try { return match ? decodeURIComponent(match[1]) : null; } catch (e) { return null; }
    };
    let shown = null;
    let leaving = false;      // 창을 닫으며 부른 history.back() 이 아직 끝나지 않았다
    let queued = null;        // 그 사이에 연 대회 (뒤로 가기가 끝난 뒤 주소에 적는다)
    function pushDetail(c) {
      try { history.pushState(Object.assign({}, history.state, { detail: c.id }), '', '#c=' + encodeURIComponent(c.id)); } catch (e) { /* file:// 일부 브라우저 */ }
    }

    /* 상세 창을 열면 주소에 #c=… 를 붙인다. 그 주소를 보내면 같은 대회가 바로 열리고,
       휴대폰의 뒤로 가기는 페이지를 떠나는 대신 창을 닫는다. */
    function openDetail(c, push = true) {
      shown = c;
      document.dispatchEvent(new CustomEvent('radar:detail', { detail: { id: c.id, title: c.title, push } }));   // stats.js 가 센다
      if (push) {
        if (leaving) queued = c; else pushDetail(c);
      }
      $('rModalTitle').textContent = c.title;
      $('rModalOwner').textContent = cfg.ownerLine(c);
      $('rModalDue').className = 'due due--' + dueTone(c.left);
      $('rModalDue').innerHTML = `<b>${esc(dueText(c))}</b>`;
      const dated = toDate(c.deadline) && !isClosed(c);
      const rows = cfg.detailRows(c, ui).filter(Boolean);
      const unclear = (c.verify || []).filter(v => !(v === 'deadline' && c.deadlineAlt));
      $('rModalBody').innerHTML =
        (unclear.length ? `<p class="caution">${esc(verifyText({ verify: unclear }))} 정보가 공고에 뚜렷하지 않아요. 지원 전에 공고에서 꼭 확인하세요.</p>` : '') +
        (c.deadlineAlt ? `<p class="caution">모음 사이트마다 마감일이 달라요. 다른 곳에는 ${esc(dateLabel(c.deadlineAlt))}로 적혀 있으니 지원 전에 공고에서 꼭 확인하세요.</p>` : '') +
        `<dl>${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join('')}</dl>
        <div class="acts">
          ${dated ? `<a class="btn" data-stat="캘린더 저장" href="${esc(googleCalendarUrl(eventOf(c)))}" target="_blank" rel="noopener noreferrer">구글 캘린더에 저장</a>` : ''}
          ${dated && !IN_APP ? '<button class="btn" data-act="ics" data-stat="캘린더 저장">다른 캘린더에 저장</button>' : ''}
          <button class="btn" id="rModalShare" data-act="share" data-stat="공유">공유하기</button>
          <button class="btn" id="rModalDone" data-act="done"></button>
        </div>
        <p class="modal__ask"><a data-stat="제작 문의" href="https://www.instagram.com/junkitsch/" target="_blank" rel="noopener">브랜드·행사 AI 영상 제작 문의</a></p>`;
      $('rModalLink').href = safeUrl(c.url);
      paintMine();
      modal.scrollTop = 0;
      if (!modal.open) modal.showModal();
    }

    /* 상세 창의 찜 · 지원 단추 */
    function paintMine() {
      if (!shown) return;
      const star = $('rModalStar'), done = $('rModalDone');
      star.dataset.id = done.dataset.id = shown.id;
      star.innerHTML = ICON.star;
      star.classList.toggle('is-on', starred.has(shown.id));
      star.setAttribute('aria-pressed', String(starred.has(shown.id)));
      done.textContent = applied.has(shown.id) ? '지원 완료 ✓' : '지원했어요';
      done.classList.toggle('is-on', applied.has(shown.id));
      done.setAttribute('aria-pressed', String(applied.has(shown.id)));
    }

    async function share(c) {
      const url = location.href.split(/[?#]/)[0] + '#c=' + encodeURIComponent(c.id);
      const text = [c.title, cfg.summary ? cfg.summary(c, ui) : ''].filter(Boolean).join(' — ');
      try {
        if (navigator.share) { await navigator.share({ title: c.title, text, url }); return; }
        await navigator.clipboard.writeText(`${text}\n${url}`);
        $('rModalShare').textContent = '주소를 복사했어요';
      } catch (e) {
        if (e && e.name === 'AbortError') return;        // 공유 창을 그냥 닫았다
        $('rModalShare').outerHTML = `<input class="field" id="rModalShare" readonly aria-label="공유 주소" value="${esc(url)}">`;
        $('rModalShare').select();                       // 복사가 막힌 앱에서는 주소를 보여 주고 고르게 한다
      }
    }

    /* ── 이벤트 ───────────────────────────────────── */
    function toggle(set, key) {
      if (set.has(key)) set.delete(key); else set.add(key);
    }

    root.addEventListener('click', event => {
      const el = event.target.closest('[data-act], [data-quick], [data-group], [data-flag], [data-view], [data-day]');
      if (!el || !root.contains(el)) return;

      if (el.dataset.group || el.dataset.flag || el.dataset.act === 'reset' || el.dataset.act === 'unfilter') visiting = false;
      if (el.dataset.quick) {
        state.quick = el.dataset.quick;
        el.scrollIntoView({ block: 'nearest', inline: 'center' });
      } else if (el.dataset.group) {
        const group = groups.find(g => g.id === el.dataset.group);
        const picked = state.picks[group.id];
        const key = el.dataset.key;
        if (group.single) {
          const wasOn = picked.has(key);
          picked.clear();
          if (!wasOn) picked.add(key);
        } else {
          toggle(picked, key);
        }
      } else if (el.dataset.flag) {
        state[el.dataset.flag] = !state[el.dataset.flag];
      } else if (el.dataset.view) {
        state.view = el.dataset.view;
      } else if (el.dataset.day) {
        const sameDay = visible().filter(c => c.deadline && c.deadline.startsWith(el.dataset.day));
        if (sameDay.length === 1) { openDetail(sameDay[0]); return; }
        if (!sameDay.length) return;
        state.day = el.dataset.day;
        paint();
        $('rDay').scrollIntoView({ block: 'start' });
        return;
      } else {
        const act = el.dataset.act;
        const item = byId.get(el.dataset.id);
        if (act === 'close') { modal.close(); return; }
        if (act === 'detail') { if (item) openDetail(item); return; }
        if (act === 'share') { if (shown) share(shown); return; }
        if (act === 'ics') {
          if (shown) saveFile(`마감_${shown.title.replace(/[\\/:*?"<>|]/g, ' ').slice(0, 40)}.ics`, icsFile(eventOf(shown)), 'text/calendar;charset=utf-8');
          return;
        }
        if (act === 'filters') state.filtersOpen = !state.filtersOpen;
        if (act === 'reload') { location.reload(); return; }
        if (act === 'star' && item) { toggle(starred, item.id); store.write('star', [...starred]); }
        if (act === 'done' && item) { toggle(applied, item.id); store.write('done', [...applied]); }
        if (act === 'star' || act === 'done') paintMine();
        if (act === 'apply') { state.filtersOpen = false; syncControls(); $('rCount').focus({ preventScroll: true }); $('rPanel').scrollIntoView({ block: 'start' }); return; }
        if (act === 'reset' || act === 'unfilter') {
          if (act === 'reset') { state.query = ''; $('rQuery').value = ''; }
          Object.values(state.picks).forEach(set => set.clear());
          state.quick = 'all'; state.showClosed = false; state.hideDone = false;
        }
      }
      syncControls();
      paint();
    });

    modal.addEventListener('click', event => {        // 바깥(배경) 클릭으로 닫기
      if (event.target === modal) modal.close();
    });
    modal.addEventListener('close', () => {           // 닫으면 주소의 #c=… 도 지운다
      shown = null;
      try {
        if (history.state && history.state.detail) { leaving = true; history.back(); }
        else if (detailId()) setHistory({ detail: null }, location.pathname + location.search);
      } catch (e) { leaving = false; }                // 주소를 못 바꿔도 화면은 그대로 쓴다
    });
    window.addEventListener('popstate', () => {       // 뒤로 · 앞으로 가기
      if (leaving) {                                  // 우리가 부른 뒤로 가기가 끝났다
        leaving = false;
        const next = queued;
        queued = null;
        if (next && modal.open && shown === next) pushDetail(next);
        return;
      }
      const item = byId.get(detailId());
      if (item) { if (!modal.open || shown !== item) openDetail(item, false); }
      else if (modal.open) modal.close();
    });
    $('rQuery').addEventListener('input', event => { state.query = event.target.value; paint(); });
    $('rSort').addEventListener('change', event => { state.sort = event.target.value; paint(); });

    document.addEventListener('click', event => {     // 상단 바 버튼은 #app 밖에 있다
      const el = event.target.closest('[data-tool]');
      if (!el) return;
      if (el.dataset.tool === 'theme') {
        const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        document.documentElement.dataset.theme = next;
        makeStore('radar_').write('theme', next);
      } else if (el.dataset.tool === 'csv') {
        exportCsv();
      }
    });

    /* 엑셀이 한글을 깨뜨리지 않게 BOM 을 붙이고 줄바꿈은 CRLF 로 쓴다. */
    function exportCsv() {
      const cols = cfg.csv.columns;
      const rows = [cols.map(col => col[0])].concat(visible().map(c => cols.map(col => col[1](c, ui))));
      const text = rows.map(row => row.map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(',')).join('\r\n');
      saveFile(`${cfg.csv.name}_${isoOf(new Date())}.csv`, '\ufeff' + text, 'text/csv;charset=utf-8');
    }

    /* 열어 둔 채 날짜가 바뀌면 D-day 가 틀려진다. 다시 볼 때 새로 읽는다. */
    const checkDay = () => { if (!document.hidden && isoOf(new Date()) !== todayIso) location.reload(); };
    document.addEventListener('visibilitychange', checkDay);
    window.addEventListener('pageshow', checkDay);

    $('rQuery').value = state.query;
    $('rSort').value = state.sort;
    syncControls();
    paintFresh();
    paint();

    const linked = byId.get(detailId());              // 받은 주소에 대회가 지정돼 있으면 바로 연다
    if (linked) openDetail(linked, false);
  }

  window.Radar = { start, esc, groupByField };
})();
