// National anthem: an entry screen asks for the sound before the sign-in page appears.
// Browsers only allow sound after a gesture; the answer to this question is that gesture.
(function () {
  var audio = document.querySelector('.anthem');
  var gate = document.querySelector('.entry-gate');
  if (!audio || !gate || typeof gate.showModal !== 'function') return;

  function play() {
    var started = audio.play();
    if (started && started.catch) started.catch(function () { /* refused: the page button remains */ });
  }

  // Signing out, or coming back from Google with an error, is not opening the site.
  function isOpeningSite() {
    var fromSite = document.referrer.indexOf(location.origin + '/') === 0;
    return !fromSite && !/[?&]erreur=/.test(location.search);
  }

  gate.addEventListener('close', function () { if (gate.returnValue === 'sound') play(); });
  if (isOpeningSite()) gate.showModal();

  // The page button is parsed after this script.
  document.addEventListener('DOMContentLoaded', function () {
    var toggle = document.querySelector('[data-control="anthem"]');
    if (!toggle) return;

    function refresh() {
      toggle.textContent = audio.paused ? "Écouter l'hymne national" : "Couper l'hymne national";
    }
    ['play', 'pause', 'ended'].forEach(function (name) { audio.addEventListener(name, refresh); });
    toggle.addEventListener('click', function () { if (audio.paused) play(); else audio.pause(); });
    toggle.hidden = false;
    refresh();
  });
})();
