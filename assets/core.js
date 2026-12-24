/* 공통 엔진.
   페이지별 설정(page-kr.js, page-global.js)이 Radar.start(설정)을 부르면
   배너 · 요약 · 필터 · 카드/표/캘린더 · 상세 창을 그린다.

   type="module" 을 쓰지 않는 이유: 모듈은 file:// 에서 막힌다.
   일반 <script> 는 더블클릭으로 연 파일에서도 동작한다. */
(function () {
  'use strict';

  const DAY_MS = 86400000;
  const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];
  const TIERS = ['S', 'A', 'B', 'C'];
  const MAX_MONTHS = 18;
  const VIEWS = ['card', 'table', 'calendar'];
  const NEW_DAYS = 7;        // 처음 수집된 지 이만큼 안 지났으면 '새로 올라옴'
  const NEW_MAX_DAYS = 30;   // 오랜만에 열었을 때 거슬러 올라가는 한도
  const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

  /* 수집한 문자열은 전부 이 함수를 거쳐 innerHTML 에 들어간다.
     제목에 꺾쇠가 든 공모전이 실제로 있고, 외부에서 긁어 온 값이기도 하다. */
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

  function tierOf(total) {
    return total >= 80 ? 'S' : total >= 65 ? 'A' : total >= 50 ? 'B' : 'C';
  }
  function dueTone(left) {
    if (left === null || left < 0) return 'none';
    if (left <= 7) return 'hot';
    if (left <= 21) return 'warm';
    return 'cool';
  }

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
    const values = [...new Set(items.map(c => c[field]).filter(Boolean))];
    return { id, label, options: values.map(v => ({ key: v, label: v, test: c => c[field] === v })) };
  }
  function tierGroup() {
    return { id: 'tier', label: '중요도', options: TIERS.map(t => ({ key: t, label: `${t}급`, test: c => c.tier === t })) };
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
    const switches = {};
    (cfg.switches || []).forEach(s => { switches[s.key] = store.read(s.key, s.initial); });

    const items = records.map(rec => {
      const parts = cfg.score(rec);
      const total = parts.reduce((sum, p) => sum + p.value, 0);
      const item = Object.assign({}, rec, {
        left: daysLeft(rec.deadline), parts, score: total, tier: tierOf(total), isNew: isNew(rec)
      });
      item.haystack = cfg.searchFields(item).filter(Boolean).join(' ').toLowerCase();
      return item;
    });
    const byId = new Map(items.map(c => [String(c.id), c]));

    const isClosed = c => c.left !== null && c.left < 0;
    const needsCheck = c => Array.isArray(c.verify) && c.verify.length > 0;
    const verifyText = c => c.verify.map(v => cfg.verifyLabels[v] || v).join('·');

    function dueText(c) {
      if (c.left === null) return cfg.undatedText ? cfg.undatedText(c) : '미정';
      if (c.left < 0) return '마감';
      if (c.left === 0) return 'TODAY';
      return 'D-' + c.left;
    }

    /* 페이지 설정이 HTML 조각을 만들 때 쓰는 도구 모음 */
    const ui = {
      esc, dateLabel, shortDate, switches, dueText,
      starCount: () => starred.size,
      tone: c => dueTone(c.left),
      tierBadge: c => `<span class="tier tier--${c.tier}">${c.tier}</span>`,
      newTag: c => (c.isNew ? '<span class="newtag" title="최근에 새로 올라온 대회">NEW</span>' : ''),
      dueCell: c => `<span class="duecell due--${dueTone(c.left)}">${esc(dueText(c))}</span>`,
      titleLink: c =>
        `<a href="${esc(safeUrl(c.url))}" target="_blank" rel="noopener noreferrer">${esc(c.title)}</a>` +
        (c.isNew ? ' ' + ui.newTag(c) : '') +
        (needsCheck(c) ? ' <span class="warnmark" title="확인 필요">⚠</span>' : ''),
      link: (url, label) =>
        `<a href="${esc(safeUrl(url))}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`,
      detailButton: c => `<button class="btn btn--small" data-act="detail" data-id="${esc(c.id)}">상세</button>`
    };

    const groups = cfg.filters(items);
    /* 고른 필터 · 정렬 · 보기 방식은 이 브라우저에 기억해 두고 다음에 그대로 연다.
       '내 조건'을 한 번 맞춰 두면 매번 다시 고르지 않아도 된다. 지금은 없는 선택지는 버린다. */
    const saved = store.read('ui', {}) || {};
    const savedPicks = g => (saved.picks && Array.isArray(saved.picks[g.id]) ? saved.picks[g.id] : [])
      .map(String).filter(key => g.options.some(o => String(o.key) === key));
    const state = {
      query: '',
      sort: cfg.sorts.some(s => s.key === saved.sort) ? saved.sort : cfg.sorts[0].key,
      view: VIEWS.includes(saved.view) ? saved.view : 'card',
      picks: Object.fromEntries(groups.map(g => [g.id, new Set(g.single ? savedPicks(g).slice(0, 1) : savedPicks(g))])),
      starOnly: false, showClosed: false, newOnly: false,
      hideDone: Boolean(saved.hideDone),
      filtersOpen: false
    };
    const FLAGS = [
      { key: 'newOnly', label: '새로 올라온' },
      { key: 'starOnly', label: '★ 관심만' },
      { key: 'showClosed', label: '마감 포함' },
      { key: 'hideDone', label: '완료 숨김' }
    ];
    const remember = () => store.write('ui', {
      sort: state.sort, view: state.view, hideDone: state.hideDone,
      picks: Object.fromEntries(groups.map(g => [g.id, [...state.picks[g.id]]]))
    });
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
           <button class="reset" data-act="reset">필터 초기화</button>`
        : '';
      return `<div class="panel__row"><span class="panel__label">${esc(g.label)}</span>
        <div class="chips">${chips}</div>${tail}</div>`;
    }).join('');

    root.innerHTML = `
      <div class="fresh" id="rFresh"></div>
      <div id="rNotice"></div>
      <section class="kpis" id="rKpis" aria-label="요약"></section>
      <section class="panel" id="rPanel" aria-label="검색과 필터">
        <div class="panel__row panel__row--main">
          <input class="field" id="rQuery" type="search" autocomplete="off"
                 aria-label="검색" placeholder="${esc(cfg.text.search)}">
          <select class="pick" id="rSort" aria-label="정렬">
            ${cfg.sorts.map(s => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join('')}
          </select>
          <div class="views" id="rViews" role="group" aria-label="보기 방식">
            <button data-view="card" aria-pressed="true">카드</button>
            <button data-view="table" aria-pressed="false">표</button>
            <button data-view="calendar" aria-pressed="false">캘린더</button>
          </div>
          <button class="filterbtn" id="rFilterBtn" data-act="filters" aria-expanded="false" aria-controls="rFilters">
            필터 <small id="rActive"></small></button>
        </div>
        <div class="panel__filters" id="rFilters">${groupRows}</div>
      </section>
      <div class="count" id="rCount" aria-live="polite"></div>
      <div id="rView"></div>
      <dialog class="modal" id="rModal" aria-labelledby="rModalTitle">
        <div class="modal__head"><h2 id="rModalTitle"></h2><p id="rModalOwner"></p></div>
        <dl class="modal__body" id="rModalBody"></dl>
        <div class="modal__foot">
          <a class="btn btn--main" id="rModalLink" target="_blank" rel="noopener noreferrer">공식 페이지 열기</a>
          <button class="btn" id="rModalShare" data-act="share">공유</button>
          <button class="btn" data-act="close">닫기</button>
        </div>
      </dialog>`;

    const $ = id => document.getElementById(id);
    const modal = $('rModal');

    /* ── 필터 · 정렬 ──────────────────────────────── */
    function visible() {
      const query = state.query.trim().toLowerCase();
      const list = items.filter(c => {
        if (!state.showClosed && isClosed(c)) return false;
        if (state.hideDone && applied.has(c.id)) return false;
        if (state.starOnly && !starred.has(c.id)) return false;
        if (state.newOnly && !c.isNew) return false;
        for (const g of groups) {                      // 묶음끼리는 AND, 묶음 안에서는 OR
          const picked = state.picks[g.id];
          if (picked.size && !g.options.some(o => picked.has(o.key) && o.test(c))) return false;
        }
        return !query || c.haystack.includes(query);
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
      document.querySelectorAll('[data-switch]').forEach(b =>
        b.setAttribute('aria-pressed', String(Boolean(switches[b.dataset.switch]))));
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
        b.querySelector('small').textContent = pool.filter(option.test).length;
      });
    }

    /* ── 그리기 ───────────────────────────────────── */
    const blank = (title, body) => `<div class="blank"><b>${esc(title)}</b>${esc(body)}</div>`;

    function verifyBadge(c) {
      return needsCheck(c)
        ? `<span class="badge badge--warn" title="공식 공고에서 확인이 필요합니다">⚠ ${esc(verifyText(c))} 확인필요</span>`
        : '';
    }

    function cardHTML(c) {
      const id = esc(c.id);
      const star = starred.has(c.id);
      const done = applied.has(c.id);
      const classes = ['entry', done ? 'is-done' : '', isClosed(c) ? 'is-closed' : ''].filter(Boolean).join(' ');
      return `
        <article class="${classes}" data-entry="${id}">
          <button class="entry__star${star ? ' is-on' : ''}" data-act="star" data-id="${id}"
                  aria-pressed="${star}" aria-label="관심 등록" title="관심 등록">${star ? '★' : '☆'}</button>
          <div class="entry__top">
            <div class="due due--${dueTone(c.left)}"><b>${esc(dueText(c))}</b><span>${cfg.dueNote(c, ui) || '&nbsp;'}</span></div>
            <div class="entry__head">
              <h2>${esc(c.title)}</h2>
              <p>${ui.tierBadge(c)}${ui.newTag(c)} ${esc(cfg.owner(c))}</p>
            </div>
          </div>
          <div class="entry__body">
            ${cfg.prizeBlock(c, ui)}
            <dl class="facts">${cfg.facts(c, ui).map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join('')}</dl>
            <div class="badges">${cfg.badges(c, ui)}${verifyBadge(c)}</div>
          </div>
          <div class="entry__foot">
            <a class="btn btn--main" href="${esc(safeUrl(c.url))}" target="_blank" rel="noopener noreferrer">공고 보기</a>
            <button class="btn" data-act="detail" data-id="${id}">상세</button>
            <button class="btn btn--icon${done ? ' is-on' : ''}" data-act="done" data-id="${id}"
                    aria-pressed="${done}" aria-label="지원 완료 표시" title="지원 완료 표시">✓</button>
          </div>
        </article>`;
    }

    /* 마감 임박순일 때는 '언제까지인가'로 묶어 보여준다. 목록을 훑는 기준이 마감일이기 때문이다. */
    function dueGroup(c) {
      if (c.left === null) return '일정 미정';
      if (c.left < 0) return '마감됨';
      if (c.left <= 1) return '오늘과 내일';
      if (c.left <= 7) return '7일 안';
      if (c.left <= 14) return '2주 안';
      if (c.left <= 30) return '한 달 안';
      return '한 달 뒤';
    }
    function groupedHTML(list) {
      const groups = new Map();
      list.forEach(c => {
        const name = dueGroup(c);
        if (!groups.has(name)) groups.set(name, []);
        groups.get(name).push(c);
      });
      return [...groups].map(([name, rows]) => `
        <section class="group">
          <h3 class="group__head"><span>${esc(name)}</span><small>${rows.length}건</small></h3>
          <div class="cards">${rows.map(cardHTML).join('')}</div>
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
      if (!byDay.size) return blank('표시할 마감일이 없습니다', '필터를 완화해 보세요.');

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
          const dots = here.slice(0, 4).map(c => `<i style="background:var(--tier-${c.tier.toLowerCase()})"></i>`).join('');
          const tip = here.map(c => cfg.calendar.tip(c, ui)).join(' / ');
          cells.push(`<button class="day day--has${today}" data-day="${iso}" title="${esc(tip)}"
            aria-label="${esc(`${m + 1}월 ${d}일 마감 ${here.length}건`)}"><span>${d}</span><span class="day__dots">${dots}</span></button>`);
        }
        return `<section class="month">
          <h3>${y}년 ${m + 1}월 <small>· 마감 ${count}건</small></h3>
          <div class="month__grid">
            ${WEEKDAYS.map(w => `<span class="month__dow">${w}</span>`).join('')}${cells.join('')}
          </div></section>`;
      }).join('');

      const undated = list.filter(c => !toDate(c.deadline)).length;
      return `<div class="months">${blocks}</div>
        <div class="legend">
          ${TIERS.map(t => `<span><i style="background:var(--tier-${t.toLowerCase()})"></i>${t}급</span>`).join('')}
          <span>· ${cfg.calendar.note}</span>
          ${undated ? `<span>· ${esc(cfg.calendar.undated(undated))}</span>` : ''}
          ${cut ? `<span>· ${MAX_MONTHS}개월 이후 마감은 표에서 확인하세요.</span>` : ''}
        </div>`;
    }

    function paintFresh() {
      const el = $('rFresh');
      if (!bundle) {
        el.className = 'fresh fresh--error';
        el.innerHTML = `<i></i><span><b>데이터 파일을 읽지 못했습니다.</b>
          <code>${esc(cfg.dataFile)}</code> 이 있는지 확인하거나 <code>python scripts/update.py</code> 를 실행하세요.</span>`;
        return;
      }
      const made = new Date(bundle.generatedAt);
      const sources = Object.entries(meta.bySource || {}).map(([name, n]) => `${name} ${n}`).join(' · ');
      const warnings = Array.isArray(meta.warnings) ? meta.warnings : [];
      let tone = '', message;
      if (isNaN(made)) {
        tone = ' fresh--aging';
        message = '수집 시각이 기록되지 않았습니다.';
      } else {
        const age = Math.max(0, Math.floor((Date.now() - made.getTime()) / DAY_MS));
        const stamp = `${made.getFullYear()}.${pad2(made.getMonth() + 1)}.${pad2(made.getDate())}`;
        if (age <= 9) {
          message = `목록은 <b>${stamp}</b> 수집분입니다 (${age}일 전). D-day는 지금 이 순간 기준으로 계산됩니다.`;
        } else if (age <= 20) {
          tone = ' fresh--aging';
          message = `목록을 수집한 지 <b>${age}일</b> 지났습니다. 새로 열린 ${esc(cfg.text.noun)}이 빠져 있을 수 있습니다.`;
        } else {
          tone = ' fresh--stale';
          message = `목록이 <b>${age}일</b>째 갱신되지 않았습니다. 자동 갱신이 멈췄는지 확인해 주세요.`;
        }
      }
      el.className = 'fresh' + tone;
      const stale = Array.isArray(meta.staleSources) ? meta.staleSources : [];
      el.innerHTML = `<i></i><span>${message}</span>` +
        (sources ? `<code class="fresh__src">${esc(sources)}</code>` : '') +
        (stale.length ? `<code title="이 소스는 이번에 읽지 못해 직전 수집분을 보여줍니다">⚠ ${esc(stale.join(', '))} 는 예전 수집분</code>` : '') +
        (warnings.length ? `<code title="${esc(warnings.join(' / '))}">⚠ 수집 경고 ${warnings.length}</code>` : '');
    }

    /* 열자마자 '그동안 새로 올라온 것'부터 보이게 한다. */
    function paintNotice() {
      const fresh = items.filter(c => c.isNew && !isClosed(c)).length;
      if (!fresh || state.newOnly) { $('rNotice').innerHTML = ''; return; }
      const since = sinceVisit ? `지난 방문(${shortDate(newSince)}) 이후` : `최근 ${NEW_DAYS}일 동안`;
      $('rNotice').innerHTML = `<button class="notice" data-act="shownew">
        <span>${esc(since)} 새로 올라온 ${esc(cfg.text.noun)} <b>${fresh}건</b></span><span class="notice__go">모아 보기</span></button>`;
    }

    function paint() {
      const list = visible();
      paintCounts();
      const open = items.filter(c => !isClosed(c));

      $('rKpis').innerHTML = cfg.kpis(open, ui).map(k => `
        <div class="kpi${k.tone ? ` kpi--${k.tone}` : ''}">
          <div class="kpi__label">${esc(k.label)}${k.hint ? ` · ${esc(k.hint)}` : ''}</div>
          <div class="kpi__value">${esc(k.value)}${k.unit ? `<small>${esc(k.unit)}</small>` : ''}</div>
        </div>`).join('');

      const active = activeCount();
      $('rActive').textContent = active || '';
      $('rCount').innerHTML = `<span><b>${list.length}</b>건 표시 · 전체 ${items.length}건 중</span>` +
        (list.length ? cfg.tally(list, ui) : '') +
        (active || state.query.trim()
          ? ` <span class="count__active">· ${active ? `조건 ${active}개 적용 중` : '검색 중'}
              <button class="reset" data-act="reset">초기화</button></span>`
          : '');
      paintNotice();
      remember();

      const view = $('rView');
      if (!list.length) {
        view.innerHTML = blank(cfg.text.empty, '필터를 초기화하거나 검색어를 지워 보세요.');
      } else if (state.view === 'table') {
        view.innerHTML = tableHTML(list);
      } else if (state.view === 'calendar') {
        view.innerHTML = calendarHTML(list);
      } else {
        view.innerHTML = state.sort === 'due' ? groupedHTML(list) : `<div class="cards">${list.map(cardHTML).join('')}</div>`;
      }
    }

    /* ── 상세 창 ──────────────────────────────────── */
    function checkedNote(iso) {
      const days = -daysLeft(iso);
      if (!(days > 0)) return ' <span class="muted">(오늘 확인)</span>';
      return days > 14
        ? ` <span class="warnmark">(${days}일 전 · 재확인 필요)</span>`
        : ` <span class="muted">(${days}일 전)</span>`;
    }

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
      try { history.pushState({ detail: c.id }, '', '#c=' + encodeURIComponent(c.id)); } catch (e) { /* file:// 일부 브라우저 */ }
    }

    /* 상세 창을 열면 주소에 #c=… 를 붙인다. 그 주소를 보내면 같은 대회가 바로 열리고,
       휴대폰의 뒤로 가기는 페이지를 떠나는 대신 창을 닫는다. */
    function openDetail(c, push = true) {
      shown = c;
      if (push) {
        if (leaving) queued = c; else pushDetail(c);
      }
      $('rModalTitle').textContent = c.title;
      $('rModalOwner').innerHTML = `${ui.tierBadge(c)} ${esc(cfg.ownerLine(c))} · 중요도 ${c.score}/100`;

      const rows = cfg.detailRows(c, ui).filter(Boolean);
      if (needsCheck(c)) {
        rows.push(['⚠ 주의', `<span class="warnmark">${esc(verifyText(c).replace(/·/g, ' · '))} 정보가 확정되지 않았습니다. 공식 페이지에서 반드시 확인하세요.</span>`]);
      }
      if (toDate(c.checkedAt)) rows.push(['최종 확인', esc(dateLabel(c.checkedAt)) + checkedNote(c.checkedAt)]);
      if (toDate(c.deadline) && !isClosed(c)) {
        rows.push(['마감 알림', `<span class="acts">
          <a class="btn btn--small" href="${esc(googleCalendarUrl(eventOf(c)))}" target="_blank" rel="noopener noreferrer">구글 캘린더에 추가</a>
          <button class="btn btn--small" data-act="ics">캘린더 파일(.ics)</button></span>
          <span class="hint">마감일을 내 캘린더에 넣어 두면 휴대폰이 알려줍니다. 파일은 사흘 전 · 하루 전 알림이 들어 있습니다.</span>`]);
      }

      const bar = (label, value, max, strong) => `
        <div class="bar"><span class="bar__label">${strong ? `<b>${esc(label)}</b>` : esc(label)}</span>
          <span class="bar__track"><span class="bar__fill" style="width:${Math.min(100, value / max * 100)}%"></span></span>
          <span class="bar__num">${strong ? `<b>${value}</b>` : `${value}/${max}`}</span></div>`;
      rows.push(['중요도 산정', `<div class="bars">${
        c.parts.map(p => bar(p.label, p.value, p.max)).join('')}${bar('합계', c.score, 100, true)}</div>`]);

      $('rModalBody').innerHTML = rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join('');
      $('rModalLink').href = safeUrl(c.url);
      $('rModalShare').textContent = '공유';
      if (!modal.open) modal.showModal();
    }

    async function share(c) {
      const url = location.href.split('#')[0] + '#c=' + encodeURIComponent(c.id);
      const text = [c.title, cfg.summary ? cfg.summary(c, ui) : ''].filter(Boolean).join(' — ');
      try {
        if (navigator.share) { await navigator.share({ title: c.title, text, url }); return; }
        await navigator.clipboard.writeText(`${text}\n${url}`);
        $('rModalShare').textContent = '복사했습니다';
      } catch (e) {
        if (e && e.name === 'AbortError') return;        // 공유 창을 그냥 닫았다
        window.prompt('아래 주소를 복사하세요', url);
      }
    }

    /* ── 이벤트 ───────────────────────────────────── */
    function toggle(set, key) {
      if (set.has(key)) set.delete(key); else set.add(key);
    }

    root.addEventListener('click', event => {
      const el = event.target.closest('[data-act], [data-group], [data-flag], [data-view], [data-day]');
      if (!el || !root.contains(el)) return;

      if (el.dataset.group) {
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
        state.view = 'card';
        syncControls();
        paint();
        const target = [...root.querySelectorAll('[data-entry]')].find(n => n.dataset.entry === String(sameDay[0].id));
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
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
        if (act === 'shownew') {
          state.newOnly = true;
          syncControls();
          paint();
          $('rCount').scrollIntoView({ behavior: 'smooth', block: 'start' });
          return;
        }
        if (act === 'star' && item) { toggle(starred, item.id); store.write('star', [...starred]); }
        if (act === 'done' && item) { toggle(applied, item.id); store.write('done', [...applied]); }
        if (act === 'reset') {
          state.query = '';
          $('rQuery').value = '';
          Object.values(state.picks).forEach(set => set.clear());
          state.starOnly = false; state.showClosed = false; state.hideDone = false; state.newOnly = false;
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
        else if (detailId()) history.replaceState(null, '', location.pathname + location.search);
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
      const el = event.target.closest('[data-tool], [data-switch]');
      if (!el) return;
      if (el.dataset.switch) {
        const key = el.dataset.switch;
        switches[key] = !switches[key];
        store.write(key, switches[key]);
        syncControls();
        paint();
      } else if (el.dataset.tool === 'theme') {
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

    const todayLabel = document.getElementById('todayLabel');
    if (todayLabel) todayLabel.textContent = `${dateLabel(isoOf(TODAY))} 기준`;

    syncControls();
    paintFresh();
    paint();

    const linked = byId.get(detailId());              // 받은 주소에 대회가 지정돼 있으면 바로 연다
    if (linked) openDetail(linked, false);
  }

  window.Radar = { start, esc, groupByField, tierGroup };
})();
