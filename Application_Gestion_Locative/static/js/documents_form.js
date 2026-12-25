

(function () {
  'use strict';

  function readJSON(elemId, defaut) {
    var elem = document.getElementById(elemId);
    if (!elem) return defaut;
    try {
      return JSON.parse(elem.textContent || elem.innerText || '{}');
    } catch (e) {
      return defaut;
    }
  }

  var SOCIETES_BIENS   = readJSON('dataSocietesBiens', {});
  var BIENS_LOCATAIRES = readJSON('dataBiensLocataires', {});

  var BIEN_TO_SOCIETE = {};
  Object.keys(SOCIETES_BIENS).forEach(function (idSoc) {
    (SOCIETES_BIENS[idSoc] || []).forEach(function (idBien) {
      BIEN_TO_SOCIETE[idBien] = idSoc;
    });
  });
  var LOCATAIRE_TO_BIEN = {};
  Object.keys(BIENS_LOCATAIRES).forEach(function (idBien) {
    (BIENS_LOCATAIRES[idBien] || []).forEach(function (idLoc) {
      LOCATAIRE_TO_BIEN[idLoc] = idBien;
    });
  });

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  function getSocietesSelectionnees() {

    var checkMulti = $('#checkSocieteMulti');
    if (checkMulti && checkMulti.checked) {
      return $$('input[name="societes_selection"]:checked').map(function (c) { return c.value; });
    }
    var sel = $('#societeSimple');
    if (sel && sel.value) return [sel.value];
    return [];
  }

  function getBiensCoches() {
    return $$('input[name="biens_lies"]:checked').map(function (c) { return c.value; });
  }

  function getLocatairesCoches() {
    return $$('input[name="locataires_lies"]:checked').map(function (c) { return c.value; });
  }

  function appliquerCascadeBiens(geste) {
    geste = geste !== false;
    var societesSel = getSocietesSelectionnees();
    var rootBiens   = $('#listeBiensLies');
    if (!rootBiens) return;
    $$('input[name="biens_lies"]', rootBiens).forEach(function (cb) {
      var idSoc = cb.dataset.societeId || '';
      var wrapper = cb.closest('.form-check') || cb.parentElement;
      if (societesSel.length === 0) {

        if (wrapper) wrapper.style.display = '';
      } else {
        var visible = societesSel.indexOf(idSoc) !== -1 || (!geste && cb.checked);
        if (wrapper) wrapper.style.display = visible ? '' : 'none';
        if (!visible && cb.checked) {
          cb.checked = false;

          (BIENS_LOCATAIRES[cb.value] || []).forEach(function (idLoc) {
            var cbLoc = document.querySelector('input[name="locataires_lies"][value="' + CSS.escape(idLoc) + '"]');
            if (cbLoc) cbLoc.checked = false;
          });
        }
      }
    });
    appliquerCascadeLocataires(geste);
  }

  function appliquerCascadeLocataires(geste) {
    geste = geste !== false;
    var biensVisibles = $$('input[name="biens_lies"]').filter(function (cb) {
      var wrapper = cb.closest('.form-check') || cb.parentElement;
      return !wrapper || wrapper.style.display !== 'none';
    }).map(function (cb) { return cb.value; });

    var rootLoc = $('#listeLocatairesLies');
    if (!rootLoc) return;
    $$('input[name="locataires_lies"]', rootLoc).forEach(function (cb) {
      var idBien = cb.dataset.bienId || '';
      var wrapper = cb.closest('.form-check') || cb.parentElement;

      if (getSocietesSelectionnees().length === 0) {
        if (wrapper) wrapper.style.display = '';
      } else {
        var visible = biensVisibles.indexOf(idBien) !== -1 || (!geste && cb.checked);
        if (wrapper) wrapper.style.display = visible ? '' : 'none';
        if (!visible && cb.checked) cb.checked = false;
      }
    });
  }

  function assurerSocieteCochee(idSoc) {
    if (!idSoc) return;
    var checkMulti = $('#checkSocieteMulti');
    if (checkMulti && checkMulti.checked) {
      var cb = document.querySelector('input[name="societes_selection"][value="' + CSS.escape(idSoc) + '"]');
      if (cb && !cb.checked) cb.checked = true;
    } else {
      var sel = $('#societeSimple');
      if (sel && sel.value !== idSoc) sel.value = idSoc;
    }
  }

  function assurerBienCoche(idBien) {
    if (!idBien) return;
    var cb = document.querySelector('input[name="biens_lies"][value="' + CSS.escape(idBien) + '"]');
    if (cb && !cb.checked) cb.checked = true;
  }

  function onBienChange(evt) {
    var cb = evt.target;
    if (!cb.checked) return;
    var idSoc = cb.dataset.societeId || BIEN_TO_SOCIETE[cb.value];
    assurerSocieteCochee(idSoc);
    appliquerCascadeBiens();
  }

  function onLocataireChange(evt) {
    var cb = evt.target;
    if (!cb.checked) return;
    var idBien = cb.dataset.bienId || LOCATAIRE_TO_BIEN[cb.value];
    assurerBienCoche(idBien);
    var idSoc = idBien ? BIEN_TO_SOCIETE[idBien] : null;
    assurerSocieteCochee(idSoc);
    appliquerCascadeBiens();
  }

  function mettreAJourBandeau() {
    var bandeau = $('#docResumeBandeau');
    if (!bandeau) return;
    var contexteInitial = $('#documentContexteInitial');

    function ouSuggestion(champ, formater) {
      if (champ && champ.value) return formater ? formater(champ.value) : champ.value;
      var s = champ ? champ.getAttribute('data-suggestion') : null;
      if (!s) return '—';
      return 'suggestion : ' + (formater ? formater(s) : s);
    }
    var typeDoc = $('#typeDoc');
    var valType = ouSuggestion(typeDoc);
    var dateEm  = document.querySelector('input[name="date_emission"]');
    var valDate = ouSuggestion(dateEm);
    var montantIn = document.querySelector('input[name="montant_euros"]');
    var valMont = ouSuggestion(montantIn, function (v) { return parseFloat(v).toFixed(2) + ' €'; });

    var societesSel = getSocietesSelectionnees();
    var nomsSocietes = societesSel.map(function (id) {
      var opt = document.querySelector('[data-societe-nom-id="' + CSS.escape(id) + '"]');
      return opt ? opt.dataset.societeNom : id;
    });
    var valSoc = nomsSocietes.length ? nomsSocietes.join(', ') :
      (contexteInitial && contexteInitial.dataset.contextSociete ? contexteInitial.dataset.contextSociete : '—');

    var biensCoches = getBiensCoches();
    var valBiens = biensCoches.length ? biensCoches.join(', ') :
      (contexteInitial && contexteInitial.dataset.contextBien ? contexteInitial.dataset.contextBien : '—');

    var locCoches = getLocatairesCoches();
    var valLoc = locCoches.length ? locCoches.join(', ') :
      (contexteInitial && contexteInitial.dataset.contextLocataire ? contexteInitial.dataset.contextLocataire : '—');

    var set = function (id, val) {
      var el = document.getElementById(id);
      if (el) el.textContent = val;
    };
    set('resumeType',       valType);
    set('resumeDate',       valDate);
    set('resumeMontant',    valMont);
    set('resumeSociete',    valSoc);
    set('resumeBien',       valBiens);
    set('resumeLocataire',  valLoc);
  }

  function validerFormulaire(evt) {
    var erreurs = [];

    var societesSel = getSocietesSelectionnees();
    var biensCoches = getBiensCoches();

    var biensTouches = $$('input[name="biens_lies"]').some(function (c) { return c.checked !== c.defaultChecked; });
    if (biensCoches.length && societesSel.length === 0 && biensTouches) {
      erreurs.push('Au moins un bien est coché mais aucune société n\'est sélectionnée.');
    }

    var dateEm = document.querySelector('input[name="date_emission"]');
    var dateEx = document.getElementById('dateExp');
    if (dateEm && dateEm.value && dateEx && dateEx.value) {
      if (dateEx.value < dateEm.value) {
        erreurs.push('La date d\'expiration est antérieure à la date d\'émission.');
      }
    }

    var mont = document.querySelector('input[name="montant_euros"]');
    if (mont && mont.value !== '') {
      var num = parseFloat(mont.value.replace(',', '.'));
      if (!isNaN(num) && num < 0) {
        erreurs.push('Le montant ne peut pas être négatif.');
      }
    }
    if (erreurs.length) {
      if (evt) { evt.preventDefault(); evt.stopPropagation(); }
      var zoneErr = $('#zoneErreursClient');
      if (zoneErr) {
        zoneErr.innerHTML = '<div class="alert alert-danger"><strong>Formulaire invalide :</strong><ul class="mb-0">' +
          erreurs.map(function (e) { return '<li>' + e + '</li>'; }).join('') +
          '</ul></div>';
        zoneErr.scrollIntoView({ behavior: 'smooth', block: 'center' });
      } else {
        alert('Formulaire invalide :\n- ' + erreurs.join('\n- '));
      }
      return false;
    }
    return true;
  }

  function appliquerSuggestion(evt) {
    if (evt && evt.preventDefault) evt.preventDefault();
    var bouton = evt.currentTarget;
    var nom = bouton.getAttribute('data-appliquer-suggestion');
    var valeur = bouton.getAttribute('data-valeur') || '';
    if (nom === 'societe') {

      var multi = $('#checkSocieteMulti');
      var societes = [valeur];
      $$('input[name="biens_lies"]:checked').forEach(function (c) {
        var s = c.dataset.societeId;
        if (s && societes.indexOf(s) === -1) societes.push(s);
      });
      if (societes.length > 1 || (multi && multi.checked)) {
        if (multi && !multi.checked) {
          multi.checked = true;
          multi.dispatchEvent(new Event('change', { bubbles: true }));
        }

        var derniere = null;
        societes.forEach(function (idSoc) {
          var caseSoc = document.querySelector('input[name="societes_selection"][value="' + CSS.escape(idSoc) + '"]');
          if (caseSoc) { caseSoc.checked = true; derniere = caseSoc; }
        });
        if (derniere) derniere.dispatchEvent(new Event('change', { bubbles: true }));
      } else {
        var selSoc = $('#societeSimple');
        if (selSoc) { selSoc.value = valeur; selSoc.dispatchEvent(new Event('change', { bubbles: true })); }
      }
      return;
    }
    var champ = document.querySelector('[data-form-document] [name="' + nom + '"]');
    if (!champ) return;
    champ.value = valeur;
    champ.setAttribute('data-auto-filled', '1');
    champ.dispatchEvent(new Event('input', { bubbles: true }));
    champ.dispatchEvent(new Event('change', { bubbles: true }));
    mettreAJourBandeau();
    if (window.carteInterneMarquerSaisieModifiee) {
      window.carteInterneMarquerSaisieModifiee(document.querySelector('[data-form-document]'));
    }
  }

  function resetAutoFill() {
    var modifie = false;
    $$('[data-auto-filled="1"]').forEach(function (el) {
      if (el.tagName === 'SELECT') {
        var options = Array.prototype.slice.call(el.options);
        var parDefaut = options.filter(function (o) { return o.defaultSelected; });
        var cible = parDefaut.length ? parDefaut[parDefaut.length - 1] : options[0];
        if (cible && el.value !== cible.value) modifie = true;
        options.forEach(function (o) { o.selected = (o === cible); });
      } else if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
        if (el.value !== el.defaultValue) modifie = true;
        el.value = el.defaultValue;
      }
      el.removeAttribute('data-auto-filled');
    });
    mettreAJourBandeau();
    if (modifie && window.carteInterneMarquerSaisieModifiee) {
      window.carteInterneMarquerSaisieModifiee(document.querySelector('[data-form-document]'));
    }
  }

  var _GEMMA_HIGHLIGHT_CLASS = 'gemma-filled';
  (function _injecterStyleGemma() {
    if (document.getElementById('gemmaFilledStyle')) return;
    var style = document.createElement('style');
    style.id = 'gemmaFilledStyle';
    style.textContent =
      '.gemma-filled { outline: 2px solid #0dcaf0; outline-offset: 2px; ' +
      'background-color: #f0feff !important; transition: outline 0.3s; }';
    document.head.appendChild(style);
  }());

  function _surligner(el) {
    if (el) el.classList.add(_GEMMA_HIGHLIGHT_CLASS);
  }
  function _desurligner(el) {
    if (el) el.classList.remove(_GEMMA_HIGHLIGHT_CLASS);
  }

  function _appliquerExtractionGemma(extraction) {
    var champs = ['#typeDoc', '[name="date_emission"]', '[name="montant_euros"]', '[name="numero_piece"]'];
    var avant = champs.map(function (sel) { var el = document.querySelector(sel); return el ? el.value : null; });

    var selType = $('#typeDoc');
    if (extraction.type && selType) {
      selType.value = extraction.type;
      _surligner(selType);
    }

    var inputDate = document.querySelector('input[name="date_emission"]');
    if (extraction.date && inputDate) {
      inputDate.value = extraction.date;
      _surligner(inputDate);
    }

    var inputMontant = document.querySelector('input[name="montant_euros"]');
    if (extraction.montant_cents != null && inputMontant) {
      inputMontant.value = (extraction.montant_cents / 100).toFixed(2);
      _surligner(inputMontant);
    }

    var inputPiece = document.querySelector('input[name="numero_piece"]');
    if (extraction.numero_piece && inputPiece) {
      inputPiece.value = extraction.numero_piece;
      _surligner(inputPiece);
    }

    mettreAJourBandeau();
    if (window.carteInterneMarquerSaisieModifiee && champs.some(function (sel, i) {
      var el = document.querySelector(sel); return el && el.value !== avant[i];
    })) {
      window.carteInterneMarquerSaisieModifiee(document.querySelector('[data-form-document]'));
    }
  }

  function onClickBoutonGemma(evt) {
    evt.preventDefault();
    var btn = evt.currentTarget;
    var idDoc = btn.dataset.documentId || '';
    if (!idDoc) return;

    var icone = btn.querySelector('i.bi');
    var zone = $('#zoneGemmaMessage');

    if (icone) {
      icone.classList.remove('bi-robot');
      icone.classList.add('bi-hourglass-split');
    }
    btn.disabled = true;
    if (zone) zone.innerHTML = '';

    var csrfInput = document.querySelector('input[name="csrf_token"]');
    var csrfToken = csrfInput ? csrfInput.value : '';

    fetch('/documents/' + encodeURIComponent(idDoc) + '/analyser_gemma', {
      method: 'POST',
      headers: {
        'X-CSRFToken': csrfToken,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({}),
    })
      .then(function (resp) { return resp.json(); })
      .then(function (data) {
        if (icone) {
          icone.classList.remove('bi-hourglass-split');
          icone.classList.add('bi-robot');
        }
        btn.disabled = false;

        if (data.statut === 'ok' && data.extraction) {
          _appliquerExtractionGemma(data.extraction);
          var moteurTxt = data.moteur ? ' (' + data.moteur + ')' : '';
          var dureeTxt = data.duree_s != null ? ' en ' + data.duree_s + ' s' : '';
          if (zone) {
            zone.innerHTML =
              '<div class="alert alert-success small mb-0">' +
              '<i class="bi bi-check-circle me-1"></i>' +
              'Analyse Gemma réussie' + dureeTxt + moteurTxt +
              ' — vérifiez les champs surlignés.' +
              '</div>';
          }
        } else {
          var detail = (data.detail || data.message || 'Erreur inconnue');
          if (zone) {
            zone.innerHTML =
              '<div class="alert alert-warning small mb-0">' +
              '<i class="bi bi-exclamation-triangle me-1"></i>' +
              'IA non disponible — ' + detail +
              ' Saisie manuelle requise.' +
              '</div>';
          }
        }
      })
      .catch(function (err) {
        if (icone) {
          icone.classList.remove('bi-hourglass-split');
          icone.classList.add('bi-robot');
        }
        btn.disabled = false;
        if (zone) {
          zone.innerHTML =
            '<div class="alert alert-danger small mb-0">' +
            '<i class="bi bi-wifi-off me-1"></i>' +
            'Connexion au serveur impossible. Vérifiez que l\'application est démarrée.' +
            '</div>';
        }
      });
  }

  function init() {

    var selSimple = $('#societeSimple');
    if (selSimple) {
      selSimple.addEventListener('change', function () {
        appliquerCascadeBiens();
        mettreAJourBandeau();
      });
    }
    $$('input[name="societes_selection"]').forEach(function (cb) {
      cb.addEventListener('change', function () {
        appliquerCascadeBiens();
        mettreAJourBandeau();
      });
    });
    var checkMulti = $('#checkSocieteMulti');
    if (checkMulti) {
      checkMulti.addEventListener('change', function () {
        var zoneSimple = $('#zoneSocieteSimple');
        var zoneMulti  = $('#zoneSocieteMulti');
        if (zoneSimple) zoneSimple.style.display = checkMulti.checked ? 'none' : '';
        if (zoneMulti)  zoneMulti.style.display  = checkMulti.checked ? '' : 'none';
        appliquerCascadeBiens();
        mettreAJourBandeau();
      });
    }
    $$('input[name="biens_lies"]').forEach(function (cb) {
      cb.addEventListener('change', function (evt) {
        onBienChange(evt);
        mettreAJourBandeau();
      });
    });
    $$('input[name="locataires_lies"]').forEach(function (cb) {
      cb.addEventListener('change', function (evt) {
        onLocataireChange(evt);
        mettreAJourBandeau();
      });
    });

    ['typeDoc'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.addEventListener('change', mettreAJourBandeau);
    });
    ['date_emission', 'montant_euros'].forEach(function (nom) {
      var el = document.querySelector('[name="' + nom + '"]');
      if (el) el.addEventListener('input', mettreAJourBandeau);
    });

    $$('[data-appliquer-suggestion]').forEach(function (bouton) {
      bouton.addEventListener('click', appliquerSuggestion);
    });
    var btnReset = $('#btnResetAutoFill');
    if (btnReset) btnReset.addEventListener('click', function (e) {
      e.preventDefault();
      resetAutoFill();
    });

    var btnGemma = $('#btnAnalyserGemma');
    if (btnGemma) btnGemma.addEventListener('click', onClickBoutonGemma);

    var form = document.querySelector('form[data-form-document="1"]');
    if (form) form.addEventListener('submit', validerFormulaire);

    appliquerCascadeBiens(false);
    mettreAJourBandeau();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  function configurerBoutonExtractionPure(opts) {
    opts = opts || {};
    var selType = document.getElementById(opts.selectTypeId || 'type_document_selectionne');
    var btn = document.getElementById(opts.buttonId || 'btnAnalyserIA');
    var labelSpan = document.getElementById(opts.labelSpanId || 'btnAnalyserIALabel');
    if (!btn || !selType) return false;

    var tooltipDesactive = opts.tooltipDesactive ||
      "Selectionnez d'abord le type de document pour activer l'extraction IA ciblee";
    var prefixLabelActif = opts.prefixLabelActif || 'Analyser avec IA (extraction ';
    var labelDefaut = opts.labelDefaut || 'Analyser avec IA';

    function maj() {
      var typeChoisi = (selType.value || '').trim();
      if (typeChoisi) {
        btn.disabled = false;
        btn.removeAttribute('title');
        if (labelSpan) {
          labelSpan.textContent = prefixLabelActif + typeChoisi + ')';
        }
      } else {
        btn.disabled = true;
        btn.setAttribute('title', tooltipDesactive);
        if (labelSpan) labelSpan.textContent = labelDefaut;
      }
    }

    selType.addEventListener('change', maj);
    maj();
    return true;
  }

  window.DocumentsForm = {
    mettreAJourBandeau: mettreAJourBandeau,
    appliquerCascadeBiens: appliquerCascadeBiens,
    validerFormulaire: validerFormulaire,
    resetAutoFill: resetAutoFill,
    appliquerSuggestion: appliquerSuggestion,
    appliquerExtractionGemma: _appliquerExtractionGemma,

    configurerBoutonExtractionPure: configurerBoutonExtractionPure,
  };
})();
