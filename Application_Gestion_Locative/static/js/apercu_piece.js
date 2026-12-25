
(function () {
  'use strict';
  document.addEventListener('click', function (evt) {
    var lien = evt.target.closest ? evt.target.closest('[data-apercu-piece]') : null;
    if (!lien) { return; }
    var type = lien.getAttribute('data-apercu-piece');
    var boite = document.getElementById('apercu-piece-modal');
    if (!boite || !window.bootstrap || (type !== 'pdf' && type !== 'image')) { return; }
    evt.preventDefault();
    var cadre = boite.querySelector('[data-apercu-cadre]');
    var image = boite.querySelector('[data-apercu-image]');
    var ouvrir = boite.querySelector('[data-apercu-ouvrir]');
    boite.querySelector('[data-apercu-titre]').textContent = lien.getAttribute('data-nom') || 'Pièce';
    ouvrir.setAttribute('href', lien.getAttribute('href'));
    cadre.classList.toggle('d-none', type !== 'pdf');
    image.classList.toggle('d-none', type !== 'image');
    if (type === 'pdf') { cadre.setAttribute('src', lien.getAttribute('href')); image.removeAttribute('src'); }
    else { image.setAttribute('src', lien.getAttribute('href')); cadre.setAttribute('src', 'about:blank'); }
    window.bootstrap.Modal.getOrCreateInstance(boite).show();
  });
  document.addEventListener('hidden.bs.modal', function (evt) {
    if (!evt.target || evt.target.id !== 'apercu-piece-modal') { return; }
    evt.target.querySelector('[data-apercu-cadre]').setAttribute('src', 'about:blank');
    evt.target.querySelector('[data-apercu-image]').removeAttribute('src');
  });
}());
