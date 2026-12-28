/* <head> 에서 먼저 실행해 테마를 정한다. 본문이 그려진 뒤에 바꾸면 화면이 번쩍인다. */
(function () {
  var theme = null;
  try { theme = JSON.parse(localStorage.getItem('radar_theme')); } catch (e) { /* 저장소를 못 쓰는 환경 */ }
  if (theme !== 'dark' && theme !== 'light') {
    var prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    theme = prefersDark ? 'dark' : 'light';
  }
  document.documentElement.dataset.theme = theme;
  document.documentElement.classList.add('js');      // 검색용 목록(.plain)은 화면이 켜질 자리에 비치지 않게 숨긴다
})();
