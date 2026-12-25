(function () {
  'use strict';
  const bouton = document.querySelector('#portefeuille-visuel [data-theme-toggle]');
  function appliquer(theme) {
    document.documentElement.dataset.theme = theme;
    if (bouton) {
      bouton.textContent = theme === 'dark' ? 'Thème clair' : 'Thème sombre';
      bouton.setAttribute('aria-pressed', String(theme === 'dark'));
    }
  }
  let theme = 'dark';
  try { theme = localStorage.getItem('gestionLocativeTheme') === 'light' ? 'light' : 'dark'; } catch (_) {}
  appliquer(theme);
  if (bouton) bouton.addEventListener('click', function () {
    const prochain = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    appliquer(prochain);
    try { localStorage.setItem('gestionLocativeTheme', prochain); } catch (_) {}
  });
})();
