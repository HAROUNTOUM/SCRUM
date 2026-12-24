// Campus video behind the sign-in page: the poster stays when motion or data should be saved.
(function () {
  var video = document.querySelector('.campus-video');
  var toggle = document.querySelector('[data-control="video"]');
  if (!video || !toggle) return;

  var saveData = navigator.connection && navigator.connection.saveData;
  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function refresh() {
    toggle.textContent = video.paused ? 'Lancer la vidéo' : 'Mettre la vidéo en pause';
  }
  function play() {
    var started = video.play();
    if (started && started.catch) started.catch(refresh); // autoplay refused: keep the poster
  }

  video.addEventListener('play', refresh);
  video.addEventListener('pause', refresh);
  toggle.addEventListener('click', function () { if (video.paused) play(); else video.pause(); });
  toggle.hidden = false;
  refresh();
  if (!saveData && !reducedMotion) play();
})();

// National anthem: starts when the page opens. Browsers refuse sound before the visitor interacts
// with the site, so in that case it starts at the first click, tap or key press.
(function () {
  var audio = document.querySelector('.anthem');
  var toggle = document.querySelector('[data-control="anthem"]');
  if (!audio || !toggle) return;

  var GESTURES = ['pointerup', 'keydown'];

  // Arriving from another page of the site (signing out, for instance) is not opening the site.
  function cameFromSite() {
    return document.referrer.indexOf(location.origin + '/') === 0;
  }
  function refresh() {
    toggle.textContent = audio.paused ? "Écouter l'hymne national" : "Couper l'hymne national";
  }
  function stopWaiting() {
    GESTURES.forEach(function (name) { document.removeEventListener(name, onGesture, true); });
  }
  function onGesture(event) {
    if (toggle.contains(event.target)) return; // the button handles its own click
    start();
  }
  function start() {
    var started = audio.play();
    if (started && started.catch) started.catch(refresh); // refused: the next gesture tries again
  }

  // 'playing', not 'play': the latter may fire even when the browser then refuses the sound.
  audio.addEventListener('playing', function () {
    stopWaiting();
    refresh();
  });
  audio.addEventListener('pause', refresh);
  audio.addEventListener('ended', refresh);
  toggle.addEventListener('click', function () { if (audio.paused) start(); else audio.pause(); });
  toggle.hidden = false;
  refresh();

  if (cameFromSite()) return;
  GESTURES.forEach(function (name) { document.addEventListener(name, onGesture, true); });
  start();
})();
