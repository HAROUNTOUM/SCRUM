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
