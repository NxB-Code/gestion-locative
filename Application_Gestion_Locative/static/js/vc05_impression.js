
(function () {
  if (window.vc05ImpressionInstallee) return;
  window.vc05ImpressionInstallee = true;
  let etats = null;
  window.addEventListener('beforeprint', function () {
    if (etats) return;
    etats = Array.from(document.querySelectorAll('details.fiche-section')).map(function (section) {
      const etat = [section, section.open];
      section.open = true;
      return etat;
    });
  });
  window.addEventListener('afterprint', function () {
    (etats || []).forEach(function (etat) { etat[0].open = etat[1]; });
    etats = null;
  });
})();
