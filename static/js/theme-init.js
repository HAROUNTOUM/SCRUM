// Apply the saved (or system) theme before the first paint, to avoid a flash.
(function () {
  try {
    var saved = localStorage.getItem('registre-theme');
    var dark = saved ? saved === 'dark'
      : (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  } catch (e) { /* keep light */ }
})();
