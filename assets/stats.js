/* 방문 통계 (GoatCounter). 쿠키를 쓰지 않고, 방문과 유입 경로, 단추를 누른 사람 수를 센다.

   CODE 가 비어 있으면 아무것도 보내지 않는다. 가입할 때 정한 코드(코드.goatcounter.com)를 적으면 켜진다.
   내 방문을 빼려면 그 브라우저에서 주소 끝에 #not-me 를 붙여 한 번 연다. 한 번 더 열면 다시 센다. */
(function () {
  'use strict';
  var CODE = 'junkitsch';
  var HOST = 'junnne818.github.io';           // 복사본이나 내 컴퓨터에서 연 것은 세지 않는다
  var SKIP = 'radar_not_me';

  function skipped() { try { return localStorage.getItem(SKIP) === '1'; } catch (e) { return false; } }
  if (!CODE || location.hostname !== HOST) return;

  function toggle() {
    if (location.hash !== '#not-me') return;
    try {
      if (skipped()) localStorage.removeItem(SKIP); else localStorage.setItem(SKIP, '1');
      history.replaceState(history.state, '', location.pathname + location.search);    // 새로고침으로 다시 뒤집히지 않게
    } catch (e) { /* 저장 불가 */ }
    alert(skipped() ? '이 브라우저의 방문은 이제 세지 않아요.' : '이 브라우저의 방문을 다시 세요.');
  }
  toggle();
  window.addEventListener('hashchange', toggle);
  var note = document.getElementById('statsNote');
  if (note) note.hidden = false;              // 통계를 켰을 때만 안내가 보인다
  if (navigator.webdriver) return;

  function send(path, title, event) {
    if (skipped()) return;
    var from = document.referrer.indexOf(location.origin + '/contest-board/') === 0 ? '' : document.referrer;   // 두 페이지 사이 이동은 유입이 아니다
    var data = { p: path, t: title, e: event ? 'true' : '', r: event ? '' : from, s: screen.width,
      q: location.search, rnd: Math.random().toString(36).slice(2, 7) };
    var query = Object.keys(data).filter(function (k) { return data[k]; })
      .map(function (k) { return k + '=' + encodeURIComponent(data[k]); }).join('&');
    var url = 'https://' + CODE + '.goatcounter.com/count?' + query;
    try { if (navigator.sendBeacon && navigator.sendBeacon(url)) return; } catch (e) { /* 아래 방법으로 */ }
    new Image().src = url;
  }

  function visit() { send(location.pathname.replace(/index\.html$/, ''), document.title, false); }
  if (document.visibilityState === 'visible') visit();
  else document.addEventListener('visibilitychange', function once() {      // 뒤에서 미리 열린 화면은 볼 때 센다
    if (document.visibilityState !== 'visible') return;
    document.removeEventListener('visibilitychange', once);
    visit();
  });

  var shown = null;
  document.addEventListener('radar:detail', function (e) {
    shown = e.detail;
    if (shown.push) send('상세 보기/' + shown.id, shown.title, true);     // 공유 주소로 바로 열린 것은 누른 것이 아니다
  });
  document.addEventListener('click', function (e) {
    var el = e.target.closest && e.target.closest('[data-stat]');
    if (!el) return;
    var name = el.dataset.stat;
    if (name !== '공고 보기') send(name, name, true);
    else if (el.dataset.id) send(name + '/' + el.dataset.id, el.textContent, true);
    else if (shown) send(name + '/' + shown.id, shown.title, true);
  }, true);
})();
