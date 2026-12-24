// Registre — small progressive enhancements (no dependencies).

document.addEventListener('click', function (event) {
  var input = event.target.closest('[data-select-on-click]');
  if (input) input.select();
});

document.addEventListener('change', function (event) {
  if (event.target.matches('[data-submit-on-change]')) event.target.form.requestSubmit();
});

document.addEventListener('submit', function (event) {
  var message = event.target.getAttribute('data-confirm');
  if (message && !window.confirm(message)) event.preventDefault();
});

// Theme toggle: persists the choice and updates the browser chrome.
(function () {
  var root = document.documentElement;
  var button = document.querySelector('.theme-toggle');
  var meta = document.getElementById('theme-color');
  var COLORS = { light: '#f3f5f7', dark: '#070f1c' };

  function paint(theme) {
    root.setAttribute('data-theme', theme);
    if (meta) meta.setAttribute('content', COLORS[theme]);
    if (button) button.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
  }

  paint(root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light');

  if (!button) return;
  button.addEventListener('click', function () {
    var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    paint(next);
    try { localStorage.setItem('registre-theme', next); } catch (e) { /* private mode */ }
  });
})();

// Pointer-following bloom on glass buttons.
(function () {
  if (!window.matchMedia || !window.matchMedia('(pointer: fine)').matches) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.addEventListener('pointermove', function (e) {
    var el = e.target && e.target.closest ? e.target.closest('.btn') : null;
    if (!el) return;
    var r = el.getBoundingClientRect();
    el.style.setProperty('--mx', (e.clientX - r.left) + 'px');
    el.style.setProperty('--my', (e.clientY - r.top) + 'px');
  }, { passive: true });
})();
