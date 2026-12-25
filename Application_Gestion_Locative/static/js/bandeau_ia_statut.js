
(function () {
  'use strict';

  var POLL_INTERVAL_MS = 30000;

  var INCONNU_STOP_DELAY_MS = 2 * 60 * 1000;
  var URL_STATUT = '/api/ia/statut';

  var LS_FERME = 'bandeau_ia_ferme';

  var premiereApparitionInconnu = null;
  var pollTimerId = null;

  function elem(id) { return document.getElementById(id); }

  function estBandeauFerme() {
    try { return localStorage.getItem(LS_FERME) === '1'; } catch (e) { return false; }
  }
  function marquerBandeauFerme() {
    try { localStorage.setItem(LS_FERME, '1'); } catch (e) {}
  }
  function effacerBandeauFerme() {
    try { localStorage.removeItem(LS_FERME); } catch (e) {}
  }

  function estSurPageIA() {
    var path = window.location.pathname.toLowerCase();
    return path.indexOf('importer') !== -1
        || path.indexOf('analyser') !== -1
        || path.indexOf('ocr') !== -1
        || path.indexOf('/ia') !== -1;
  }

  function assurerBoutonFermer() {
    var b = elem('bandeau-ia-statut');
    if (!b) return;
    if (b.querySelector('#bandeau-ia-btn-fermer')) return;
    var btn = document.createElement('button');
    btn.id = 'bandeau-ia-btn-fermer';
    btn.type = 'button';
    btn.setAttribute('aria-label', 'Fermer le bandeau IA');
    btn.setAttribute('data-bandeau-close', '1');
    btn.style.cssText = 'margin-left:auto;background:none;border:none;cursor:pointer;'
      + 'font-size:1.1rem;line-height:1;padding:0 .25rem;opacity:.65;color:inherit;flex-shrink:0;';
    btn.textContent = '×';  
    btn.onclick = function () {
      marquerBandeauFerme();
      masquerBandeau();

      if (pollTimerId) { clearInterval(pollTimerId); pollTimerId = null; }
    };

    var contenu = elem('bandeau-ia-contenu');
    if (contenu) contenu.appendChild(btn);
  }

  function masquerBandeau() {
    var b = elem('bandeau-ia-statut');
    if (b) b.style.display = 'none';
  }

  function afficherBandeau(etat) {
    var b = elem('bandeau-ia-statut');
    var contenu = elem('bandeau-ia-contenu');
    var icon = elem('bandeau-ia-icon');
    var message = elem('bandeau-ia-message');
    var progressWrap = elem('bandeau-ia-progress-wrap');
    var progressBar = elem('bandeau-ia-progress');
    var progressText = elem('bandeau-ia-progress-text');
    if (!b || !contenu || !icon || !message) return;

    var statut = etat.statut || 'inconnu';
    var texte = etat.message || '';
    var afficherProgression = false;
    var iconClass = 'bi-hourglass-split';
    var alertClass = 'alert-info';

    if (statut === 'pulling' || statut === 'verification') {

      effacerBandeauFerme();
      alertClass = 'alert-warning';
      iconClass = 'bi-cloud-arrow-down';
      afficherProgression = (statut === 'pulling');
      if (!texte) {
        texte = 'Telechargement du modele IA en cours...';
      }
    } else if (statut === 'fallback_gemma') {

      effacerBandeauFerme();
      alertClass = 'alert-danger';
      iconClass = 'bi-exclamation-triangle-fill';
      if (!texte) {
        texte = 'Modele IA principal indisponible — mode degrade Gemma actif.';
      }
    } else if (statut === 'critique') {

      effacerBandeauFerme();
      alertClass = 'alert-danger';
      iconClass = 'bi-x-octagon-fill';
      if (!texte) {
        texte = 'Service IA indisponible — ouvrez Ollama.';
      }
    } else if (statut === 'inconnu') {

      if (estBandeauFerme() || !estSurPageIA()) {
        masquerBandeau();
        return;
      }
      alertClass = 'alert-secondary';
      iconClass = 'bi-question-circle';
      if (!texte) {
        texte = 'Service IA non démarré — Démarrer Ollama si vous voulez utiliser l\'OCR/import IA.';
      }
    } else {

      masquerBandeau();
      return;
    }

    contenu.className = 'alert mb-0 py-2 px-3';
    contenu.style.borderRadius = '0';
    contenu.style.display = 'flex';
    contenu.style.alignItems = 'center';
    contenu.style.gap = '.5rem';

    contenu.classList.add(alertClass);
    icon.className = 'bi ' + iconClass;
    message.textContent = texte;

    assurerBoutonFermer();

    if (afficherProgression && typeof etat.progression_pct === 'number') {
      var pct = Math.max(0, Math.min(100, etat.progression_pct));
      if (progressWrap && progressBar && progressText) {
        progressWrap.style.display = '';
        progressText.style.display = '';
        progressBar.style.width = pct + '%';
        progressText.textContent = pct + '%';
      }
    } else {
      if (progressWrap) progressWrap.style.display = 'none';
      if (progressText) progressText.style.display = 'none';
    }

    b.style.display = '';
  }

  function doitContinuerPolling(statut) {
    return statut === 'pulling' || statut === 'verification'
        || statut === 'inconnu' || statut === 'fallback_gemma'
        || statut === 'critique';
  }

  function interrogerStatut() {
    fetch(URL_STATUT, { headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (etat) {
        if (!etat) {

          _traiterStatut('inconnu');
          return;
        }
        _traiterStatut(etat.statut || 'inconnu', etat);
      })
      .catch(function () {

        masquerBandeau();
      });
  }

  function _traiterStatut(statut, etat) {
    etat = etat || { statut: statut };

    if (statut === 'inconnu') {

      if (premiereApparitionInconnu === null) {
        premiereApparitionInconnu = Date.now();
      }

      if (Date.now() - premiereApparitionInconnu >= INCONNU_STOP_DELAY_MS) {
        if (pollTimerId) { clearInterval(pollTimerId); pollTimerId = null; }
        masquerBandeau();
        return;
      }
    } else {

      premiereApparitionInconnu = null;
    }

    if (statut === 'present') {
      masquerBandeau();
      if (pollTimerId) { clearInterval(pollTimerId); pollTimerId = null; }
      return;
    }

    afficherBandeau(etat);
    if (!pollTimerId && doitContinuerPolling(statut)) {
      pollTimerId = setInterval(interrogerStatut, POLL_INTERVAL_MS);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', interrogerStatut);
  } else {
    interrogerStatut();
  }
})();
