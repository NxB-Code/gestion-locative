(function () {
  "use strict";

  const STATUTS_FLUX_SOLDES_LABEL = "À jour";
  const STATUTS_FLUX_NON_LABEL = "À vérifier";

  const MESSAGE_MANDAT_NON_REFERENCE =
    "Le bien est marqué en gestion déléguée mais aucun mandat n'est référencé dans le registre des gestionnaires — à régulariser depuis la fiche du bien.";

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function bandeauAnomalieBien(b) {
    if (b.statut_occupation !== "anomalie") {
      return "";
    }
    const bouton = b.url_rattacher_locataire_actif
      ? '<a href="' + escapeHtml(b.url_rattacher_locataire_actif) + '" class="btn btn-sm btn-danger mt-2">Rattacher un locataire actif</a>'
      : "";
    return (
      '<div class="alert alert-danger mb-3" role="alert">' +
      "<strong>Anomalie : bien loué sans locataire actif</strong>" +
      '<div class="small mt-1">Le bien est marqué comme loué mais aucun locataire actif n\'y est rattaché : impossible de générer quittances et flux.</div>' +
      bouton +
      "</div>"
    );
  }

  function formatMontant(cents) {
    const n = Number(cents) || 0;
    const signe = n < 0 ? "-" : "";
    const abs = Math.abs(Math.round(n));
    const entier = Math.floor(abs / 100);
    const decimales = String(abs % 100).padStart(2, "0");
    const entierFormate = String(entier).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
    return signe + entierFormate + "," + decimales + " €";
  }

  function formatDateFr(isoDate) {
    const value = String(isoDate || "").trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
      return value || "—";
    }
    const [annee, mois, jour] = value.split("-");
    return jour + "/" + mois + "/" + annee;
  }

  function formatPourcentageFr(raw) {
    const arrondi = Math.round((Number(raw) || 0) * 100) / 100;
    const texte = Number.isInteger(arrondi) ? String(arrondi) : arrondi.toFixed(2).replace(".", ",");
    return texte + " %";
  }

  function formatMoisAnneeFr(isoDate) {
    const value = String(isoDate || "").trim();
    const match = value.match(/^(\d{4})-(\d{2})/);
    if (!match) {
      return value || "—";
    }
    return match[2] + "/" + match[1];
  }

  let etatUrlApplique = null;
  let etatCarteDisponible = false;

  function normaliserEtatCarte(etat) {
    if (!etat || Array.isArray(etat) || typeof etat !== "object" ||
        Object.keys(etat).sort().join(",") !== "alt,noeud,societe,v,vue") return null;
    if (etat.v !== 1 || !["societe", "intermediaire", "detenteur"].includes(etat.vue) ||
        ![1, 2, 3].includes(etat.alt) || typeof etat.societe !== "string" || etat.societe.length > 255) return null;
    const n = etat.noeud;
    if (n !== null && (!n || Array.isArray(n) || typeof n !== "object" ||
        Object.keys(n).sort().join(",") !== "id,type" ||
        !["societe", "bien", "locataire", "gestionnaire", "syndic", "fournisseur", "detenteur"].includes(n.type) ||
        typeof n.id !== "string" || !n.id || n.id.length > 255)) return null;
    if ((etat.alt === 1 && n !== null) || (etat.alt === 3 && (!n || n.type !== "bien"))) return null;
    return { v: 1, vue: etat.vue, alt: etat.alt, societe: etat.societe,
      noeud: n ? { type: n.type, id: n.id } : null };
  }

  function hashPourEtatCarte(etat) {
    return "#carte=" + encodeURIComponent(JSON.stringify(etat));
  }

  function hashPourSociete(id) {
    return "#societe=" + encodeURIComponent(id);
  }

  function hashPourNoeud(type, id) {
    return "#noeud=" + type + ":" + encodeURIComponent(id);
  }

  function lireEtatUrl() {
    const brut = String(location.hash || "");
    if (brut.length < 2 || brut.charAt(0) !== "#") {
      return null;
    }
    const corps = brut.slice(1);
    const sepEgal = corps.indexOf("=");
    if (sepEgal === -1) {
      return null;
    }
    const cle = corps.slice(0, sepEgal);
    const valeur = corps.slice(sepEgal + 1);
    if (!valeur) {
      return null;
    }
    if (cle === "carte") {
      if (valeur.length > 9000) return null;
      try {
        const etat = normaliserEtatCarte(JSON.parse(decodeURIComponent(valeur)));
        return etat ? { carte: etat } : null;
      } catch (_error) {
        return null;
      }
    }
    if (cle === "societe") {
      try {
        return { societe: decodeURIComponent(valeur) };
      } catch (_error) {
        return null;
      }
    }
    if (cle === "noeud") {
      const sepDeuxPoints = valeur.indexOf(":");
      if (sepDeuxPoints === -1) {
        return null;
      }
      const type = valeur.slice(0, sepDeuxPoints);
      const idBrut = valeur.slice(sepDeuxPoints + 1);
      if (!type || !idBrut) {
        return null;
      }
      try {
        return { noeud: { type: type, id: decodeURIComponent(idBrut) } };
      } catch (_error) {
        return null;
      }
    }

    if (cle === "alt") {
      return valeur === "1" ? { alt: "1" } : null;
    }
    return null;
  }

  function ecrireHashProgramme(hash) {
    if (etatCarteDisponible) hash = hashPourEtatCarte(etatNavigationCarte());
    etatUrlApplique = hash;
    if (location.hash !== hash) ecrireHistorique(null, location.pathname + location.search + hash, true);
  }

  function nettoyerHash() {
    etatUrlApplique = "";
    ecrireHistorique(null, location.pathname + location.search, false);
  }

  function parsePayload() {
    const source = document.getElementById("cartographiePatrimoineData");
    if (!source || !source.textContent) {
      return null;
    }
    try {
      return JSON.parse(source.textContent);
    } catch (_error) {
      return null;
    }
  }

  const payload = parsePayload();
  if (!payload) {
    return;
  }

  const societes = Array.isArray(payload.societes) ? payload.societes : [];
  const intermediaires = payload.intermediaires || {};

  const societeById = new Map(societes.map((s) => [s.id_societe, s]));
  const bienById = new Map();
  const locataireById = new Map();
  function dossiersActifs(bien) {
    return Array.isArray(bien && bien.locataires_actifs)
      ? bien.locataires_actifs : (bien && bien.locataire_actif ? [bien.locataire_actif] : []);
  }
  for (const societe of societes) {
    for (const bien of societe.biens || []) {
      bienById.set(bien.id_bien, Object.assign({}, bien, {
        id_societe: societe.id_societe,
        nom_societe: societe.nom_societe,
      }));
      for (const locataire of dossiersActifs(bien)) {
        locataireById.set(locataire.id_locataire, Object.assign({}, locataire, {
          id_bien: bien.id_bien,
          adresse_complete: bien.adresse_complete,
        }));
      }
    }
  }
  const gestionnaireById = new Map((intermediaires.gestionnaires || []).map((g) => [g.id_gestionnaire, g]));
  const syndicById = new Map((intermediaires.syndics || []).map((s) => [s.id_syndic, s]));

  const fournisseurById = new Map((intermediaires.fournisseurs || []).map((f) => [f.id_fournisseur, f]));

  const detenteurs = payload.detenteurs || { personnes: [], sans_detenteur: { entites: [] } };
  const detenteurById = new Map((detenteurs.personnes || []).map((p) => [p.cle, p]));

  function injecterGroupeSansMandat() {
    const sansMandat = intermediaires.gestion_deleguee_sans_mandat;
    if (!sansMandat || !sansMandat.nb_biens) {
      return;
    }
    const conteneur = document.querySelector("#carto-view-intermediaire .carto-intermediaire-groups");
    if (!conteneur) {
      return;
    }

    const messageVide = conteneur.querySelector(":scope > p.text-muted");
    if (messageVide) {
      messageVide.remove();
    }

    const groupesHtml = (sansMandat.groupes || [])
      .map(function (groupe) {

        const chips = (groupe.biens || [])
          .map(function (b) {
            return (
              '<button type="button" class="carto-chip" data-detail-type="bien" data-detail-id="' +
              escapeHtml(b.id_bien) +
              '"><span class="carto-chip-title">' +
              escapeHtml(b.nom_bien || b.id_bien) +
              '</span><span class="carto-chip-sub">' +
              escapeHtml(b.adresse_complete || "") +
              "</span></button>"
            );
          })
          .join("");
        return (
          '<div class="carto-box-sub mt-2">' + escapeHtml(groupe.gestionnaire_nom) + "</div>" +
          '<div class="carto-inter-biens">' + chips + "</div>"
        );
      })
      .join("");

    const groupeEl = document.createElement("div");
    groupeEl.className = "carto-inter-group";
    groupeEl.innerHTML =
      '<button type="button" class="carto-box carto-box-direct" data-detail-type="mandat_non_reference" data-detail-id="mandat_non_reference">' +
      '<div class="carto-box-title"><i class="bi bi-exclamation-triangle me-1"></i>' +
      escapeHtml(sansMandat.titre || "Gestion déléguée — mandat non référencé") +
      "</div>" +
      '<div class="carto-box-sub">' + sansMandat.nb_biens + " bien(s) — à régulariser</div>" +
      "</button>" +
      groupesHtml;
    conteneur.appendChild(groupeEl);
  }
  injecterGroupeSansMandat();

  for (const el of document.querySelectorAll(".carto-money[data-cents]")) {
    el.textContent = formatMontant(el.getAttribute("data-cents"));
  }

  for (const el of document.querySelectorAll(".carto-date[data-iso]")) {
    el.textContent = formatDateFr(el.getAttribute("data-iso"));
  }

  for (const el of document.querySelectorAll(".carto-det-badge[data-pourcentage]")) {
    el.textContent = formatPourcentageFr(el.getAttribute("data-pourcentage"));
  }

  const racineCarte = document.querySelector("[data-carto-detail-mode]");
  const modeDetail = racineCarte ? racineCarte.getAttribute("data-carto-detail-mode") : "panel";

  let navigationExplorateur = null;
  let videExplorateur = null;
  if (modeDetail === 'inline' && racineCarte && location.pathname === '/cartographie-patrimoine') {
    racineCarte.classList.add('carto-explorateur');
    navigationExplorateur = document.createElement('details');
    navigationExplorateur.className = 'ux-patrimoine';
    navigationExplorateur.open = !matchMedia('(max-width:700px)').matches;
    const titre = document.createElement('summary');
    titre.textContent = 'Patrimoine';
    navigationExplorateur.appendChild(titre);
    const arbre = document.createElement('div');
    arbre.className = 'ux-arbre';
    Array.from(racineCarte.children).forEach(function (child) {
      if (!['SCRIPT', 'STYLE', 'LINK'].includes(child.tagName)) arbre.appendChild(child);
    });
    const commandes = arbre.querySelector('.carto-commandes');
    if (commandes) {
      const vues = document.createElement('details');
      vues.className = 'ux-vues';
      vues.innerHTML = '<summary>Vues du patrimoine</summary>';
      commandes.before(vues);
      vues.appendChild(commandes);
    }
    const generales = arbre.querySelector('#carto-hors-perimetre');
    if (generales) arbre.appendChild(generales);
    navigationExplorateur.appendChild(arbre);
    racineCarte.prepend(navigationExplorateur);
    videExplorateur = document.createElement('section');
    videExplorateur.className = 'ux-dossier-vide';
    videExplorateur.innerHTML = '<span class="ux-surtexte">ESPACE DE TRAVAIL</span><h2>Choisissez un dossier</h2><p>Sélectionnez une société, un bien ou un locataire dans le patrimoine pour consulter son suivi et ses documents.</p>';
    racineCarte.appendChild(videExplorateur);
    const disposition = document.createElement('button');
    disposition.type = 'button';
    disposition.className = 'btn btn-sm btn-outline-secondary ux-disposition';
    disposition.textContent = 'Vue d’ensemble';
    disposition.setAttribute('aria-pressed', 'false');
    racineCarte.before(disposition);
    disposition.addEventListener('click', function () {
      const lateral = racineCarte.classList.toggle('carto-explorateur');
      navigationExplorateur.open = true;
      disposition.textContent = lateral ? 'Vue d’ensemble' : 'Explorateur latéral';
      disposition.setAttribute('aria-pressed', String(!lateral));
      racineCarte.querySelectorAll('[data-societe-org]').forEach(function (org) {
        org.hidden = !lateral && org.getAttribute('data-societe-org') !== societeDeployeeId;
      });
      if (selectedEl && detailContainerInline.parentNode) positionnerDetailInline(selectedEl);
    });
  }

  let detailTitle;
  let detailType;
  let detailBody;
  let detailContainerInline = null;
  let ficheInterne = null;
  let ficheInterneUrl = null;
  let tailleFicheObserver = null;
  function synchroniserThemeFiche() {
    if (!ficheInterne || !ficheInterne.contentDocument) return;
    const racine = ficheInterne.contentDocument.documentElement;
    ['data-theme', 'data-bs-theme'].forEach(function (attribut) {
      const valeur = document.documentElement.getAttribute(attribut);
      if (valeur) racine.setAttribute(attribut, valeur);
    });
  }
  if (typeof MutationObserver !== 'undefined') {
    new MutationObserver(synchroniserThemeFiche).observe(document.documentElement,
      { attributes: true, attributeFilter: ['data-theme', 'data-bs-theme'] });
  }
  let carteDoitActualiser = false;
  let requeteFiche = 0;
  let soumissionFicheEnCours = false;
  let navigationFicheApresPost = null;
  let positionHistorique = Number.isInteger(history.state && history.state.cartePosition) ? history.state.cartePosition : 0;
  let restaurationHistorique = false;
  let navigationHistoriqueFiche = null;
  let navigationAutorisee = false;
  const decisionsGesteCarte = new WeakMap();
  function ecrireHistorique(etat, url, ajouter) {
    if (ajouter && Number.isInteger(history.state && history.state.cartePosition)) positionHistorique = history.state.cartePosition;
    if (ajouter) positionHistorique += 1;
    const precedent = ajouter ? {} : (history.state || {});
    const prochain = Object.assign({}, precedent, etat || {}, { cartePosition: positionHistorique });
    if (!etat || !Object.prototype.hasOwnProperty.call(etat, 'carteFiche')) delete prochain.carteFiche;
    history[ajouter ? 'pushState' : 'replaceState'](prochain, '', url);
  }
  if (modeDetail === 'inline') ecrireHistorique(history.state, location.href, false);
  function etatSaisieFiche(formulaireIgnore) {
    const enfant = ficheInterne && ficheInterne.contentWindow;
    return enfant && typeof enfant.carteInterneEtatSaisie === 'function'
      ? enfant.carteInterneEtatSaisie(formulaireIgnore) : { modifiee: false, enCours: false, revision: '' };
  }
  function autoriserDepartFiche(geste, formulaireIgnore) {
    geste = geste && geste.isTrusted && geste.eventPhase !== 0 ? geste : null;
    const etat = etatSaisieFiche(formulaireIgnore);
    if (restaurationHistorique) {
      afficherErreurFiche({ messageSaisie: 'Restauration de votre emplacement en cours. Attendez la fin du retour avant de naviguer.' });
      return false;
    }
    if (soumissionFicheEnCours || etat.enCours) {
      afficherErreurFiche({ messageSaisie: 'Enregistrement en cours. Attendez la réponse avant de quitter cette saisie.' });
      return false;
    }

    const accord = geste && decisionsGesteCarte.get(geste);
    if (accord && accord.cadre === ficheInterne && accord.revision === etat.revision) return true;
    const autorisee = !etat.modifiee || window.confirm('Quitter cette saisie et poursuivre ?\nOK : quitter le formulaire et poursuivre.\nAnnuler : rester dans le formulaire.');
    if (autorisee && geste) decisionsGesteCarte.set(geste, { cadre: ficheInterne, revision: etat.revision });
    return autorisee;
  }
  function restaurerHistoriqueFiche(navigation) {
    if (!navigation || navigation !== navigationHistoriqueFiche || navigation.cadre !== ficheInterne) return Promise.resolve();
    navigationHistoriqueFiche = null;
    const origine = navigation.origine;
    positionHistorique = origine.position; etatUrlApplique = origine.hash;
    const actuelle = history.state && history.state.cartePosition;
    if (Number.isInteger(actuelle)) {
      const delta = origine.position - actuelle;
      if (delta) return new Promise(function (resolve) {
        restaurationHistorique = { positionVue: origine.positionVue, terminee: resolve };
        history.go(delta);
      });
      window.scrollTo(...origine.positionVue);
    } else {
      ecrireHistorique({ carteFiche: ficheInterneUrl }, location.pathname + location.search + origine.hash, false);
      afficherErreurFiche({ messageSaisie: 'Saisie conservée. Cet ancien emplacement ne possède pas de position de navigation ; poursuivez depuis le panneau.' });
    }
    return Promise.resolve();
  }
  function garderGesteCarte(event) {
    if (!ficheInterne || event.defaultPrevented || event.button > 0) return;
    const cible = event.target.closest('[data-detail-type], [data-carto-view-btn], [data-carto-alt-btn], [data-carto-alt-societe], .carto-pill, .carto-detail-close, .carto-detail-retour, .carto-fiche-retour, .carto-fil-lien, [data-filtre], #carto-recherche-effacer, a[href]');
    if (!cible) return;
    if (cible.tagName === 'A') {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      if (cible.target && cible.target !== '_self' || cible.hasAttribute('download')) return;
      const href = cible.getAttribute('href') || '';
      if (href.startsWith('#') || /\/(?:export[^/]*|telecharger[^/]*|download[^/]*|imprimer[^/]*|apercu|pdf)(?:\/|$)|\.(?:pdf|csv|xlsx?|docx?|zip|png|jpe?g|svg|xml|ods|qif)(?:[?#]|$)/i.test(href)) return;
    }
    if (!autoriserDepartFiche(event)) { event.preventDefault(); event.stopImmediatePropagation(); }
  }

  let detailActionsCol = null;
  let detailGrid = null;

  let detailCaret = null;

  let detailDestinations = null;

  if (modeDetail === "inline") {

    detailContainerInline = document.createElement("div");
    detailContainerInline.className = "carto-detail-panel carto-detail-inline";
    detailContainerInline.innerHTML =

      '<span class="carto-detail-caret" aria-hidden="true"></span>' +
      '<button type="button" class="carto-detail-close" aria-label="Fermer le panneau"><span aria-hidden="true">&times;</span> Fermer</button>' +
      '<button type="button" class="btn btn-sm btn-outline-secondary carto-detail-retour mb-2">Retour à l’arborescence</button>' +
      '<button type="button" class="btn btn-sm btn-outline-secondary carto-fiche-retour mb-2 ms-2" hidden>Retour à la synthèse</button>' +
      '<div class="d-flex justify-content-between align-items-center mb-2 pe-4">' +
      '<strong id="carto-detail-title">Détails</strong>' +
      '<span class="badge text-bg-light text-capitalize" id="carto-detail-type">-</span>' +
      "</div>" +

      '<div class="carto-detail-destinations" id="carto-detail-destinations"></div>' +
      '<div class="carto-detail-grid" id="carto-detail-grid">' +
      '<div id="carto-detail-body"></div>' +
      '<div id="carto-detail-body-actions"></div>' +
      "</div>";
    detailTitle = detailContainerInline.querySelector("#carto-detail-title");
    detailType = detailContainerInline.querySelector("#carto-detail-type");
    detailBody = detailContainerInline.querySelector("#carto-detail-body");
    detailActionsCol = detailContainerInline.querySelector("#carto-detail-body-actions");
    detailGrid = detailContainerInline.querySelector("#carto-detail-grid");
    detailCaret = detailContainerInline.querySelector(".carto-detail-caret");
    detailDestinations = detailContainerInline.querySelector("#carto-detail-destinations");
    detailContainerInline.querySelector(".carto-detail-close").addEventListener("click", function (event) {
      event.stopPropagation();
      fermerDetailInline();

      ecrireHashApresFermeture();
    });
    detailContainerInline.querySelector(".carto-detail-retour").addEventListener("click", function (event) {
      event.stopPropagation();
      fermerDetailInline();
      ecrireHashApresFermeture();
    });
    detailContainerInline.querySelector(".carto-fiche-retour").addEventListener("click", function (event) {
      event.stopPropagation();
      fermerFicheInterne();
      ecrireHistorique(null, location.href, true);
    });
  } else {
    detailTitle = document.getElementById("carto-detail-title");
    detailType = document.getElementById("carto-detail-type");
    detailBody = document.getElementById("carto-detail-body");
  }

  function row(label, value) {
    return (
      '<div class="carto-detail-row">' +
      '<span class="carto-detail-label">' + escapeHtml(label) + "</span>" +
      '<span class="carto-detail-value">' + value + "</span>" +
      "</div>"
    );
  }

  function loyerRows(l) {
    return (
      row("Loyer HC", escapeHtml(formatMontant(l.loyer_hc_cents))) +
      row("Charges", escapeHtml(formatMontant(l.charges_cents))) +
      row("Loyer CC (charges comprises)", escapeHtml(formatMontant(l.loyer_cc_cents)))
    );
  }

  function ficheLink(url, libelle) {
    if (!url) {
      return "";
    }
    return (
      '<a href="' + escapeHtml(url) + '" class="btn btn-sm btn-outline-primary mt-3">' +
      escapeHtml(libelle || "Ouvrir la fiche") +
      "</a>"
    );
  }

  const BADGE_PRIORITE_CLASS = { P0: "bg-danger", P1: "bg-warning text-dark", P2: "bg-secondary" };

  const SEUIL_ACTIONS_DEUX_COLONNES = 10;

  function actionItemHtml(action) {
    const badgeClass = BADGE_PRIORITE_CLASS[action.priorite] || "bg-secondary";
    let html = '<div class="carto-detail-action-item">';
    html += '<span class="badge ' + badgeClass + ' flex-shrink-0">' + escapeHtml(action.priorite || "P2") + "</span>";
    html += '<div class="flex-grow-1 min-w-0">';
    html += '<div class="carto-detail-action-titre">' + escapeHtml(action.titre || "Action à traiter") + "</div>";
    const sousTitreParts = [action.module_label, action.entite_label].filter(Boolean).map(escapeHtml);
    if (sousTitreParts.length) {
      html += '<div class="carto-detail-action-sub">' + sousTitreParts.join(" — ") + "</div>";
    }
    if (action.detail) {
      html += '<div class="carto-detail-action-sub">' + escapeHtml(action.detail) + "</div>";
    }
    html += "</div>";
    if (action.lien) {
      html +=
        '<a href="' + escapeHtml(action.lien) + '" class="btn btn-sm btn-outline-secondary flex-shrink-0" title="Ouvrir"><i class="bi bi-arrow-right"></i></a>';
    }
    html += "</div>";
    return html;
  }

  function ecrireSectionActions(html) {
    if (detailActionsCol) {
      detailActionsCol.innerHTML = html;
      if (navigationExplorateur && html) {
        const titre = detailActionsCol.querySelector('.carto-detail-actions-title');
        const actions = document.createElement('details');
        actions.className = 'ux-actions-dossier';
        const resume = document.createElement('summary');
        resume.textContent = titre ? titre.textContent : 'Actions à traiter';
        const urgentes = Array.from(detailActionsCol.querySelectorAll('.carto-detail-action-item > .badge')).filter(function (badge) { return badge.textContent.trim() === 'P0'; }).length;
        if (urgentes) resume.textContent += ' · ' + urgentes + (urgentes > 1 ? ' urgentes ou bloquantes' : ' urgente ou bloquante');
        actions.appendChild(resume);
        Array.from(detailActionsCol.children).forEach(function (child) { actions.appendChild(child); });
        detailActionsCol.appendChild(actions);
      }
      return "";
    }
    return html;
  }

  function actionsSectionHtml(actions, actionsGenerales) {
    const liste = Array.isArray(actions) ? actions : [];

    const generales = Array.isArray(actionsGenerales) ? actionsGenerales : [];
    const total = liste.length + generales.length;

    const classeMulti = total > SEUIL_ACTIONS_DEUX_COLONNES ? " carto-detail-actions--multi" : "";
    let html = '<div class="carto-detail-actions' + classeMulti + '">';
    html += '<div class="carto-detail-actions-title">Actions à traiter (' + total + ")</div>";
    if (!total) {
      html += '<p class="text-muted small mb-0">Aucune action en attente pour cet élément.</p>';
    } else {
      for (const action of liste) {
        html += actionItemHtml(action);
      }
      if (generales.length) {
        html += '<div class="carto-detail-actions-groupe">Général (' + generales.length + ")</div>";
        for (const action of generales) {
          html += actionItemHtml(action);
        }
      }
    }
    html += "</div>";
    return html;
  }

  function ecrireDestinations(html) {
    if (detailDestinations) {
      detailDestinations.innerHTML = html;
      if (navigationExplorateur) regrouperDestinations();
      return "";
    }
    return html;
  }

  function rubriqueDestination(url, libelle) {
    const chemin = new URL(url, location.href).pathname;
    if (/\/documents|checklist/.test(chemin)) return 'documents';
    if (/\/flux|\/quittances/.test(chemin)) return 'loyers';
    if (/\/locataires|\/baux|\/bail|\/edl/.test(chemin)) return 'bail';
    if (/^Ouvrir la fiche (bien|société)$/.test(libelle || '')) return 'fiche';
    return 'autres';
  }

  function regrouperDestinations() {
    const liens = Array.from(detailDestinations.querySelectorAll('a[href]'));
    if (!liens.length) return;
    const groupes = { loyers: [], bail: [], documents: [], fiche: [], autres: [], creer: [] };
    liens.forEach(function (lien) {
      const libelle = lien.textContent.trim();
      const groupe = /^(Créer|Saisir|Régulariser)/.test(libelle) ? 'creer' : rubriqueDestination(lien.href, libelle);
      lien.dataset.uxRubrique = groupe;
      groupes[groupe].push(lien);
    });
    detailDestinations.replaceChildren();
    const nav = document.createElement('nav');
    nav.className = 'ux-rubriques';
    nav.setAttribute('aria-label', 'Rubriques du dossier');
    const synthese = document.createElement('button');
    synthese.type = 'button';
    synthese.textContent = 'Synthèse';
    synthese.dataset.uxRubrique = 'synthese';
    synthese.addEventListener('click', function (event) {
      if (!autoriserDepartFiche(event)) return;
      fermerFicheInterne();
      ecrireHistorique(null, location.href, true);
    });
    nav.appendChild(synthese);
    [['loyers', 'Loyers et paiements'], ['bail', 'Bail et locataire'], ['documents', 'Documents']].forEach(function (groupe) {
      const candidats = groupes[groupe[0]];
      if (!candidats.length) return;
      const principal = candidats.find(function (l) { return /^(Flux|Documents|Ouvrir la fiche locataire|Dossiers)/.test(l.textContent); }) || candidats[0];
      groupes[groupe[0]] = candidats.filter(function (l) { return l !== principal; });
      principal.textContent = groupe[1];
      nav.appendChild(principal);
    });
    const secondaires = document.createElement('details');
    secondaires.className = 'ux-acces';
    secondaires.innerHTML = '<summary data-ux-rubrique="autres">Autres accès</summary><div class="ux-acces-liens"></div>';
    const liste = secondaires.lastElementChild;
    ['fiche', 'loyers', 'bail', 'documents', 'autres'].forEach(function (groupe) {
      groupes[groupe].forEach(function (lien) { liste.appendChild(lien); });
    });
    if (liste.children.length) nav.appendChild(secondaires);
    detailDestinations.appendChild(nav);
    if (groupes.creer.length) {
      const creations = document.createElement('details');
      creations.className = 'ux-acces ux-creer';
      creations.innerHTML = '<summary>Créer ou enregistrer</summary><div class="ux-acces-liens"></div>';
      groupes.creer.forEach(function (lien) { creations.lastElementChild.appendChild(lien); });
      detailDestinations.appendChild(creations);
    }
    actualiserRubrique(null);
  }

  function actualiserRubrique(url) {
    if (!navigationExplorateur || !detailDestinations) return;
    const rubrique = url ? rubriqueDestination(url) : 'synthese';
    detailDestinations.querySelectorAll('[data-ux-rubrique]').forEach(function (lien) {
      const commandeRubrique = lien.parentElement.classList.contains('ux-rubriques') || lien.tagName === 'SUMMARY';
      if (commandeRubrique && lien.dataset.uxRubrique === rubrique) lien.setAttribute('aria-current', 'page');
      else lien.removeAttribute('aria-current');
    });
    if (url) detailDestinations.querySelectorAll('details').forEach(function (menu) { menu.open = false; });
  }

  function destinationsRowHtml(noeud, urlDom, libelleFicheDefaut) {
    const destinations = Array.isArray(noeud && noeud.destinations) ? noeud.destinations : [];
    if (!destinations.length) {
      return ficheLink((noeud && noeud.url_fiche) || urlDom, libelleFicheDefaut);
    }
    const liens = destinations
      .map(function (d) {
        return (
          '<a href="' + escapeHtml(d.url) + '" class="carto-destination-lien">' +
          escapeHtml(d.libelle) +
          "</a>"
        );
      })
      .join("");
    return '<div class="carto-detail-actions-title">Aller à</div>' + liens;
  }

  function dossiersMultiplesHtml(bien) {
    const dossiers = dossiersActifs(bien);
    let html = '<div class="mt-3" data-testid="carto-dossiers-multiples"><strong>' + dossiers.length + ' dossiers locataires actifs</strong>';
    html += '<p class="small text-muted">Consultez chaque dossier : les montants et le suivi ci-dessous lui sont propres.</p>';
    for (const locataire of dossiers) {
      html += '<section class="border-top pt-2 mt-2" data-dossier-locataire="' + escapeHtml(locataire.id_locataire) + '">';
      html += '<div class="fw-semibold text-break">' + escapeHtml(locataire.identite_complete) + ' — ' + escapeHtml(locataire.id_locataire) + '</div>';
      html += row("Bail", escapeHtml(formatDateFr(locataire.date_entree_bail) + " → " + formatDateFr(locataire.date_expiration_bail)));
      html += '<div class="carto-alt-ind">' + loyerRows(locataire) + row("Dépôt de garantie", escapeHtml(formatMontant(locataire.depot_garantie_cents))) + '</div>';
      html += row("Flux " + (payload.annee_reference || ""), locataire.flux_a_jour ? STATUTS_FLUX_SOLDES_LABEL : STATUTS_FLUX_NON_LABEL);
      html += destinationsRowHtml(locataire, locataire.url_fiche || "", "Ouvrir la fiche locataire");
      html += '</section>';
    }
    return html + '</div>';
  }

  function renderSociete(id, urlDom) {
    const s = societeById.get(id);
    if (!s) {
      detailBody.innerHTML = '<p class="text-muted mb-0">Société introuvable.</p>';
      return;
    }
    detailTitle.textContent = s.nom_societe || id;
    detailType.textContent = "Société";
    let html = "";
    html += row("Régime", escapeHtml(s.regime || "Non renseigné"));

    const nbBiensHorsSuivi = s.nb_biens_hors_suivi || 0;
    const nbBiensVisibles = (s.biens || []).length;
    const labelBiens = nbBiensHorsSuivi > 0
      ? nbBiensVisibles + " (" + nbBiensHorsSuivi + " hors suivi locatif)"
      : String(nbBiensVisibles);
    html += row("Biens", escapeHtml(labelBiens));
    html += row(
      "Loyers " + (s.annee_reference || "") + " encaissés (direct)",
      escapeHtml(formatMontant(s.loyers_directs_encaisses_cents))
    );
    html += row(
      "Net reçu " + (s.annee_reference || "") + " (gestion déléguée)",
      escapeHtml(formatMontant(s.net_gestion_deleguee_cents))
    );

    html += row("Impayés " + (s.annee_reference || "") + " (loyers directs)", escapeHtml(String(s.nb_impayes_annee || 0)));

    const directes = Array.isArray(s.actions_directes) ? s.actions_directes : [];
    const totales = Array.isArray(s.actions) ? s.actions : [];
    const actionsBiens = directes.length ? totales.slice(0, totales.length - directes.length) : totales;
    html += ecrireSectionActions(actionsSectionHtml(actionsBiens, directes));
    detailBody.innerHTML = html + ecrireDestinations(destinationsRowHtml(s, urlDom, "Ouvrir la fiche société"));
  }

  function libelleOccupation(statut) {
    if (statut === "occupe") return "Occupé";
    if (statut === "anomalie") return "Anomalie (loué sans locataire actif)";
    if (statut === "famille") return "Occupé par un membre de la famille";
    return "Vacant";
  }

  function renderBien(id, urlDom) {
    const b = bienById.get(id);
    if (!b) {

      detailTitle.textContent = "Bien";
      detailType.textContent = "Bien";
      detailBody.innerHTML =
        '<p class="text-muted mb-0">Détail complet indisponible pour ce bien.</p>' +
        ficheLink(urlDom, "Ouvrir la fiche bien");
      return;
    }

    detailTitle.textContent = b.nom_bien || id;
    detailType.textContent = "Bien";
    let html = "";
    html += bandeauAnomalieBien(b);
    html += row("Adresse", escapeHtml(b.adresse_complete || "—"));
    if (b.nom_societe) {
      html += row("Société", escapeHtml(b.nom_societe));
    }
    html += row("Type de lot", escapeHtml(b.type_lot || "—"));

    html += row("Surface", escapeHtml(Number(b.surface_m2 || 0) + " m²"));
    html += row("Occupation", escapeHtml(libelleOccupation(b.statut_occupation)));
    html += row(
      "Gestion",
      b.gestion_deleguee
        ? "Déléguée" + (b.gestionnaire_nom ? " — " + escapeHtml(b.gestionnaire_nom) : "")
        : "Directe"
    );
    html += row("Documents", escapeHtml(String(b.nb_documents || 0)));
    html += row("Flux", escapeHtml(String(b.nb_flux || 0)));

    if (dossiersActifs(b).length > 1) {
      html += dossiersMultiplesHtml(b);
    } else if (b.locataire_actif) {
      const l = b.locataire_actif;
      html += '<div class="mt-3 mb-1"><strong>Locataire actif</strong></div>';
      html += row("Nom", escapeHtml(l.identite_complete));

      html += row("Bail", escapeHtml(formatDateFr(l.date_entree_bail) + " → " + formatDateFr(l.date_expiration_bail)));
      html += loyerRows(l);
      html += row("Dépôt de garantie", escapeHtml(formatMontant(l.depot_garantie_cents)));
      html += row("Flux " + (payload.annee_reference || ""), l.flux_a_jour ? STATUTS_FLUX_SOLDES_LABEL : STATUTS_FLUX_NON_LABEL);
      html += row("Documents locataire", escapeHtml(String(l.nb_documents || 0)));
    } else if (b.dernier_occupant_sorti) {
      html +=
        '<div class="mt-3 small text-muted">Dernier occupant : ' +
        escapeHtml(b.dernier_occupant_sorti.identite_complete) +

        ", sorti " + escapeHtml(formatMoisAnneeFr(b.dernier_occupant_sorti.sorti_le)) +
        "</div>";
    }

    html += ecrireSectionActions(actionsSectionHtml(b.actions));
    html += sparklineBlocHtml(b);
    detailBody.innerHTML = html + ecrireDestinations(destinationsRowHtml(
      { destinations: destinationsBienAvecLocataire(b), url_fiche: b.url_fiche },
      urlDom, "Ouvrir la fiche bien"
    ));
  }

  function renderLocataire(id, urlDom) {
    const l = locataireById.get(id);
    if (!l) {
      detailBody.innerHTML = '<p class="text-muted mb-0">Locataire introuvable.</p>';
      return;
    }
    detailTitle.textContent = l.identite_complete || id;
    detailType.textContent = "Locataire";
    let html = "";
    html += row("Bien", escapeHtml(l.adresse_complete || l.id_bien));
    html += row("Bail", escapeHtml(formatDateFr(l.date_entree_bail) + " → " + formatDateFr(l.date_expiration_bail)));
    html += loyerRows(l);
    html += row("Dépôt de garantie", escapeHtml(formatMontant(l.depot_garantie_cents)));
    html += row("Flux " + (payload.annee_reference || ""), l.flux_a_jour ? STATUTS_FLUX_SOLDES_LABEL : STATUTS_FLUX_NON_LABEL);
    html += row("Documents", escapeHtml(String(l.nb_documents || 0)));
    detailBody.innerHTML = html + ecrireDestinations(destinationsRowHtml(l, urlDom, "Ouvrir la fiche locataire"));
  }

  function renderBiensListe(biens) {
    if (!biens || !biens.length) {
      return '<p class="text-muted small mb-0">Aucun bien.</p>';
    }
    return (
      '<ul class="list-unstyled small mb-0 mt-2">' +
      biens
        .map((b) => "<li>" + escapeHtml(b.adresse_complete) + (b.date_debut_mandat ? " — depuis " + formatDateFr(b.date_debut_mandat) : "") + "</li>")
        .join("") +
      "</ul>"
    );
  }

  function renderGestionnaire(id, urlDom) {
    const g = gestionnaireById.get(id);
    if (!g) {
      detailBody.innerHTML = '<p class="text-muted mb-0">Gestionnaire introuvable.</p>';
      return;
    }
    detailTitle.textContent = g.nom || id;
    detailType.textContent = "Gestionnaire";
    let html = "";
    html += row("Contact", escapeHtml(g.contact_principal || "—"));
    html += row("Téléphone", escapeHtml(g.telephone || "—"));
    html += row("Email", escapeHtml(g.email || "—"));
    html += row("Portail", g.portail_url ? '<a href="' + escapeHtml(g.portail_url) + '" target="_blank" rel="noopener">Accéder</a>' : "—");
    html += '<div class="mt-2"><strong>Biens sous mandat</strong></div>';
    html += renderBiensListe(g.biens);
    detailBody.innerHTML = html + ecrireDestinations(destinationsRowHtml(g, urlDom, "Ouvrir la fiche gestionnaire"));
  }

  function renderSyndic(id, urlDom) {
    const s = syndicById.get(id);
    if (!s) {
      detailBody.innerHTML = '<p class="text-muted mb-0">Syndic introuvable.</p>';
      return;
    }
    detailTitle.textContent = s.nom || id;
    detailType.textContent = "Syndic";
    let html = "";
    html += row("Contact", escapeHtml(s.contact_principal || "—"));
    html += row("Téléphone", escapeHtml(s.telephone || "—"));
    html += row("Email", escapeHtml(s.email || "—"));
    html += row("Portail", s.portail_url ? '<a href="' + escapeHtml(s.portail_url) + '" target="_blank" rel="noopener">Accéder</a>' : "—");
    html += '<div class="mt-2"><strong>Biens rattachés</strong></div>';
    html += renderBiensListe(s.biens);
    detailBody.innerHTML = html + ecrireDestinations(destinationsRowHtml(s, urlDom, "Ouvrir la fiche syndic"));
  }

  function renderRattachementsListe(rattachements) {
    if (!rattachements || !rattachements.length) {
      return '<p class="text-muted small mb-0">Aucun contrat actif.</p>';
    }
    return (
      '<ul class="list-unstyled small mb-0 mt-2">' +
      rattachements
        .map(function (r) {
          return (
            "<li>" +
            escapeHtml(r.objet || "Contrat") +
            " — " +
            escapeHtml(r.nom) +
            (r.date_echeance ? " · échéance " + formatDateFr(r.date_echeance) : "") +
            "</li>"
          );
        })
        .join("") +
      "</ul>"
    );
  }

  function renderFournisseur(id, urlDom) {
    const f = fournisseurById.get(id);
    if (!f) {
      detailBody.innerHTML = '<p class="text-muted mb-0">Fournisseur introuvable.</p>';
      return;
    }
    detailTitle.textContent = f.nom || id;
    detailType.textContent = "Fournisseur";
    let html = "";
    html += row("Famille", escapeHtml(f.famille || "—"));
    html += row("Contact", escapeHtml(f.contact_principal || "—"));
    html += row("Téléphone", escapeHtml(f.telephone || "—"));
    html += row("Email", escapeHtml(f.email || "—"));
    html += row("Portail", f.portail_url ? '<a href="' + escapeHtml(f.portail_url) + '" target="_blank" rel="noopener">Accéder</a>' : "—");
    html += '<div class="mt-2"><strong>Contrats actifs</strong></div>';
    html += renderRattachementsListe(f.rattachements);
    detailBody.innerHTML = html + ecrireDestinations(destinationsRowHtml(f, urlDom, "Ouvrir l'écran fournisseurs"));
  }

  function ligneSocieteDetenteur(s) {
    const nbParts = Number(s.nb_parts) || 0;
    return (
      "<li>" +
      escapeHtml(s.nom_societe) +
      " — " +
      escapeHtml(formatPourcentageFr(s.pourcentage)) +
      " (" +
      escapeHtml(s.qualite || "Associé") +
      ", " +
      nbParts +
      (nbParts === 1 ? " part)" : " parts)") +
      "</li>"
    );
  }

  function renderDetenteur(id, urlDom) {
    const p = detenteurById.get(id);
    if (!p) {
      detailBody.innerHTML = '<p class="text-muted mb-0">Détenteur introuvable.</p>';
      return;
    }
    detailTitle.textContent = p.nom || id;
    detailType.textContent = "Détenteur";
    const lignes = (p.societes || []).map(ligneSocieteDetenteur).join("");
    detailBody.innerHTML = lignes
      ? '<ul class="list-unstyled small mb-0">' + lignes + "</ul>"
      : '<p class="text-muted mb-0">Aucune société associée.</p>';
  }

  function renderMandatNonReference() {
    detailTitle.textContent = "Gestion déléguée — mandat non référencé";
    detailType.textContent = "À régulariser";
    detailBody.innerHTML = '<p class="mb-0">' + escapeHtml(MESSAGE_MANDAT_NON_REFERENCE) + "</p>";
  }

  function renderHorsPerimetre() {
    const hp = payload.hors_perimetre || { nb_actions: 0, actions: [] };
    detailTitle.textContent = "Actions générales";
    detailType.textContent = "Général";
    detailBody.innerHTML =
      '<p class="text-muted small">Actions non rattachées à un bien ou une société précise.</p>' +
      ecrireSectionActions(actionsSectionHtml(hp.actions));
  }

  function ficheA3Html(b) {
    let html = "";
    html += bandeauAnomalieBien(b);
    html += row("Adresse", escapeHtml(b.adresse_complete || "—"));
    if (b.nom_societe) {
      html += row("Société", escapeHtml(b.nom_societe));
    }
    html += row("Type de lot", escapeHtml(b.type_lot || "—"));

    html += row("Surface", escapeHtml(Number(b.surface_m2 || 0) + " m²"));
    html += row("Occupation", escapeHtml(libelleOccupation(b.statut_occupation)));
    html += row(
      "Gestion",
      b.gestion_deleguee
        ? "Déléguée" + (b.gestionnaire_nom ? " — " + escapeHtml(b.gestionnaire_nom) : "")
        : "Directe"
    );
    if (dossiersActifs(b).length > 1) {
      html += dossiersMultiplesHtml(b);
    } else if (b.locataire_actif) {
      const l = b.locataire_actif;
      html += '<div class="mt-3 mb-1"><strong>Locataire actif</strong></div>';
      html += row("Locataire", escapeHtml(l.identite_complete));

      html += row("Bail", escapeHtml(formatDateFr(l.date_entree_bail) + " → " + formatDateFr(l.date_expiration_bail)));
      html += '<div class="carto-alt-ind">' + loyerRows(l) + "</div>";
      html +=
        '<div class="carto-alt-ind">' +
        row("Dépôt de garantie", escapeHtml(formatMontant(l.depot_garantie_cents))) +
        "</div>";
      html += row("Flux " + (payload.annee_reference || ""), l.flux_a_jour ? STATUTS_FLUX_SOLDES_LABEL : STATUTS_FLUX_NON_LABEL);
    } else if (b.dernier_occupant_sorti) {
      html +=
        '<div class="mt-3 small text-muted">Dernier occupant : ' +
        escapeHtml(b.dernier_occupant_sorti.identite_complete) +

        ", sorti " + escapeHtml(formatMoisAnneeFr(b.dernier_occupant_sorti.sorti_le)) +
        "</div>";
    }

    html += destinationsRowHtml(
      { destinations: destinationsBienAvecLocataire(b), url_fiche: b.url_fiche },
      b.url_fiche || "",
      "Ouvrir la fiche bien"
    );
    html += sparklineBlocHtml(b);

    html += actionsSectionHtml(b.actions);
    return html;
  }

  function destinationsBienAvecLocataire(b) {
    const destinationsBien = Array.isArray(b.destinations) ? b.destinations.slice() : [];
    if (b.locataire_actif && Array.isArray(b.locataire_actif.destinations)) {
      for (const d of b.locataire_actif.destinations) {
        if (d && ["Ouvrir la fiche locataire", "Bail", "Baux", "Quittances", "Saisir un paiement", "Régulariser les charges", "Régularisations (tous dossiers)"].includes(d.libelle)) {
          destinationsBien.push(d);
        }
      }
    }
    return destinationsBien;
  }

  const SPARKLINE_LARGEUR = 280;
  const SPARKLINE_HAUTEUR = 56;
  const SPARKLINE_MARGE = 4;

  function sparklineSvg(valeurs) {
    const n = valeurs.length;
    const max = Math.max.apply(null, valeurs);
    const min = Math.min.apply(null, valeurs);
    const amplitude = max - min || 1;
    const largeurUtile = SPARKLINE_LARGEUR - 2 * SPARKLINE_MARGE;
    const hauteurUtile = SPARKLINE_HAUTEUR - 2 * SPARKLINE_MARGE;
    const points = valeurs.map(function (v, i) {
      const x = SPARKLINE_MARGE + (n > 1 ? (i * largeurUtile) / (n - 1) : largeurUtile / 2);
      const y = SPARKLINE_MARGE + hauteurUtile - ((v - min) / amplitude) * hauteurUtile;
      return { x: x, y: y };
    });
    const polyline = points.map(function (p) { return p.x.toFixed(1) + "," + p.y.toFixed(1); }).join(" ");
    const dernier = points[points.length - 1];
    return (
      '<svg viewBox="0 0 ' + SPARKLINE_LARGEUR + " " + SPARKLINE_HAUTEUR + '" role="img" aria-label="Évolution des encaissements sur 12 mois">' +
      '<polyline points="' + polyline + '" fill="none" stroke="var(--gl-primary-border)" stroke-width="2"></polyline>' +
      '<circle cx="' + dernier.x.toFixed(1) + '" cy="' + dernier.y.toFixed(1) + '" r="3" fill="var(--gl-primary-border)"></circle>' +
      "</svg>"
    );
  }

  function sparklineBlocHtml(b) {
    if (b.gestion_deleguee) {
      return (
        '<div class="carto-alt-fiche-sparkline-vide small text-muted mt-3">' +
        "Gestion déléguée — flux suivis via les versements du gestionnaire" +
        "</div>"
      );
    }
    const serieA3 = payload.series_a3 || { encaissements_par_bien: {}, mois: [] };
    const mois = Array.isArray(serieA3.mois) ? serieA3.mois : [];
    if (!mois.length) {
      return "";
    }
    const parBien = serieA3.encaissements_par_bien || {};
    const valeurs = Array.isArray(parBien[b.id_bien]) ? parBien[b.id_bien] : mois.map(function () { return 0; });
    const dernierIndex = valeurs.length - 1;
    const libelle = formatMoisAnneeFr(mois[dernierIndex]) + " : " + formatMontant(valeurs[dernierIndex]);
    return (
      '<div class="carto-alt-ind carto-alt-fiche-sparkline mt-3">' +
      sparklineSvg(valeurs) +
      '<div class="carto-alt-fiche-sparkline-libelle small text-muted">' + escapeHtml(libelle) + "</div>" +
      "</div>"
    );
  }

  const RENDERERS = {
    societe: renderSociete,
    bien: renderBien,
    locataire: renderLocataire,
    gestionnaire: renderGestionnaire,
    syndic: renderSyndic,
    detenteur: renderDetenteur,
    fournisseur: renderFournisseur,
    mandat_non_reference: renderMandatNonReference,
    hors_perimetre: renderHorsPerimetre,
  };

  let selectedEl = null;

  let noeudDetailOuvert = null;

  let societeDeployeeId = null;

  function fermerDetailInline() {
    fermerFicheInterne();
    if (detailContainerInline && detailContainerInline.parentNode) {
      detailContainerInline.parentNode.removeChild(detailContainerInline);
    }
    if (selectedEl) {
      selectedEl.classList.remove("is-selected");

      if (typeof selectedEl.focus === "function") {
        selectedEl.focus();
      }
    }
    selectedEl = null;
    noeudDetailOuvert = null;
    if (filBienEl) filBienEl.hidden = true;

    if (racineCarte) {
      racineCarte.style.minHeight = "";
    }
    if (videExplorateur) videExplorateur.hidden = false;
  }

  function offsetDansCarte(el) {
    let top = 0;
    let node = el;
    while (node && node !== racineCarte) {
      top += node.offsetTop;
      node = node.offsetParent;
    }
    return top;
  }

  function offsetGaucheDansCarte(el) {
    let left = 0;
    let node = el;
    while (node && node !== racineCarte) {
      left += node.offsetLeft;
      node = node.offsetParent;
    }
    return left;
  }

  function ouvrirDetailInline(target, type, id, url) {
    const renderer = RENDERERS[type];
    if (!renderer) {
      return;
    }
    fermerFicheInterne();
    if (selectedEl) {
      selectedEl.classList.remove("is-selected");
    }
    target.classList.add("is-selected");
    selectedEl = target;
    if (racineCarte.classList.contains('carto-explorateur')) {
      const societeDuNoeud = target.closest('[data-societe-org]');
      if (societeDuNoeud) societeDeployeeId = societeDuNoeud.getAttribute('data-societe-org');
    }
    noeudDetailOuvert = type + ":" + id;
    if (type === "bien") {
      bienCourantId = id;
      if (btnAlt3) btnAlt3.hidden = false;
    }
    if (filBienEl) {
      filBienEl.hidden = type !== "bien";
      const bien = type === "bien" ? bienById.get(id) : null;
      filBienEl.textContent = bien ? " › " + (bien.nom_bien || id) : "";
    }

    if (detailActionsCol) {
      detailActionsCol.innerHTML = "";
    }

    if (detailDestinations) {
      detailDestinations.innerHTML = "";
    }
    renderer(id, url);
    if (detailGrid) {
      const aDesActions = !!(detailActionsCol && detailActionsCol.innerHTML.trim());
      detailGrid.classList.toggle("carto-detail-grid--sans-actions", !aDesActions);

      const aUneFiche = !!(detailBody && detailBody.querySelector(".carto-detail-row"));
      detailGrid.classList.toggle("carto-detail-grid--sans-fiche", !aUneFiche);
    }

    positionnerDetailInline(target);
  }

  function positionnerDetailInline(target) {
    racineCarte.style.minHeight = "";

    if (detailContainerInline.parentNode !== racineCarte) racineCarte.appendChild(detailContainerInline);
    if (videExplorateur) videExplorateur.hidden = true;
    if (racineCarte.classList.contains('carto-explorateur')) {
      detailContainerInline.style.top = '';
      detailContainerInline.style.left = '';
      return;
    }
    const GAP_ANCRAGE_PX = 8;
    detailContainerInline.style.top = offsetDansCarte(target) + target.offsetHeight + GAP_ANCRAGE_PX + "px";

    const gaucheBloc = offsetGaucheDansCarte(target);
    const largeurCarte = racineCarte.getBoundingClientRect().width;
    const largeurFenetre = detailContainerInline.offsetWidth;
    const gaucheMax = Math.max(0, largeurCarte - largeurFenetre);
    const gaucheFenetre = Math.min(Math.max(gaucheBloc, 0), gaucheMax);
    detailContainerInline.style.left = gaucheFenetre + "px";

    const MARGE_CARET_PX = 10;
    const centreBlocDansFenetre = gaucheBloc + target.offsetWidth / 2 - gaucheFenetre;
    const centreCaretClampe = Math.min(
      Math.max(centreBlocDansFenetre, MARGE_CARET_PX),
      Math.max(largeurFenetre - MARGE_CARET_PX, MARGE_CARET_PX)
    );
    if (detailCaret) {
      detailCaret.style.left = centreCaretClampe + "px";
    }

    const hauteurNaturelleCarte = racineCarte.getBoundingClientRect().height;
    const basDetail = detailContainerInline.offsetTop + detailContainerInline.offsetHeight;
    if (basDetail > hauteurNaturelleCarte) {
      racineCarte.style.minHeight = basDetail + "px";
    }
  }

  function onDetailClick(event) {
    const target = event.target.closest("[data-detail-type]");
    if (!target) {
      return;
    }
    const type = target.getAttribute("data-detail-type");
    const id = target.getAttribute("data-detail-id");
    const url = target.getAttribute("data-detail-url") || "";
    const renderer = RENDERERS[type];
    if (!renderer) {
      return;
    }

    if (modeDetail === "inline") {

      if (selectedEl === target) {
        fermerDetailInline();

        ecrireHashApresFermeture();
        return;
      }

      ouvrirDetailInline(target, type, id, url);

      ecrireHashProgramme(hashPourNoeud(type, id));
      return;
    }

    if (selectedEl) {
      selectedEl.classList.remove("is-selected");
    }
    target.classList.add("is-selected");
    selectedEl = target;
    renderer(id, url);
  }

  document.body.addEventListener("click", onDetailClick);

  const viewSociete = document.getElementById("carto-view-societe");
  const viewIntermediaire = document.getElementById("carto-view-intermediaire");

  const viewDetenteur = document.getElementById("carto-view-detenteur");
  const btnSociete = document.getElementById("carto-toggle-societe");
  const btnIntermediaire = document.getElementById("carto-toggle-intermediaire");
  const btnDetenteur = document.getElementById("carto-toggle-detenteur");
  let vueCourante = "societe";

  function activerVue(nom) {
    vueCourante = nom;

    if (modeDetail === "inline") {
      fermerDetailInline();
    }

    const estSociete = nom === "societe";
    const estIntermediaire = nom === "intermediaire";
    const estDetenteur = nom === "detenteur";
    viewSociete.hidden = !estSociete;
    viewIntermediaire.hidden = !estIntermediaire;
    if (viewDetenteur) {
      viewDetenteur.hidden = !estDetenteur;
    }
    btnSociete.classList.toggle("btn-primary", estSociete);
    btnSociete.classList.toggle("btn-outline-secondary", !estSociete);
    btnIntermediaire.classList.toggle("btn-primary", estIntermediaire);
    btnIntermediaire.classList.toggle("btn-outline-secondary", !estIntermediaire);
    if (btnDetenteur) {
      btnDetenteur.classList.toggle("btn-primary", estDetenteur);
      btnDetenteur.classList.toggle("btn-outline-secondary", !estDetenteur);
    }
  }

  if (btnSociete && btnIntermediaire) {
    btnSociete.addEventListener("click", function () {
      activerVue("societe");

      if (modeDetail === "inline" && societeDeployeeId) {
        ecrireHashProgramme(hashPourSociete(societeDeployeeId));
      }
    });
    btnIntermediaire.addEventListener("click", function () {
      activerVue("intermediaire");

      if (modeDetail === "inline") {
        ecrireHashProgramme(hashPourEtatCarte(etatNavigationCarte()));
      }
    });
  }

  if (btnDetenteur) {
    btnDetenteur.addEventListener("click", function () {
      activerVue("detenteur");
      if (modeDetail === "inline") {
        ecrireHashProgramme(hashPourEtatCarte(etatNavigationCarte()));
      }
    });
  }

  let altitudeCourante = 2;

  let instantaneBlocsA2 = null;
  const altPortefeuille = document.getElementById("carto-alt-portefeuille");
  const btnAlt1 = document.getElementById("carto-alt-toggle-1");
  const btnAlt2 = document.getElementById("carto-alt-toggle-2");
  const filPortefeuilleBtn = document.getElementById("carto-fil-portefeuille");
  const filSocieteEl = document.getElementById("carto-fil-societe");

  const altFiche = document.getElementById("carto-alt-fiche");
  const ficheTitreEl = document.getElementById("carto-alt-fiche-titre");
  const ficheCorpsEl = document.getElementById("carto-alt-fiche-corps");
  const btnAlt3 = document.getElementById("carto-alt-toggle-3");
  const filBienEl = document.getElementById("carto-fil-bien");

  let bienCourantId = null;

  const blocsA2MasquesEnA1 = [
    document.querySelector(".carto-toggle-bar"),
    document.querySelector(".carto-recherche"),

    document.getElementById("carto-societe-pills"),
    document.getElementById("carto-societe-orgs"),
    viewIntermediaire,
    viewDetenteur,

    document.getElementById("carto-hors-perimetre"),

    document.getElementById("carto-societe-vide"),
  ].filter(Boolean);

  function activerAltitude(n) {

    if (modeDetail === "inline") {
      fermerDetailInline();
    }
    altitudeCourante = n;
    const estA1 = n === 1;
    const estA3 = n === 3;
    if (altPortefeuille) {
      altPortefeuille.hidden = !estA1;
    }

    if (altFiche) {
      altFiche.hidden = !estA3;
    }

    if (n !== 2) {
      if (instantaneBlocsA2 === null) {
        instantaneBlocsA2 = blocsA2MasquesEnA1.map((bloc) => bloc.hidden);
      }
      for (const bloc of blocsA2MasquesEnA1) {
        bloc.hidden = true;
      }
    } else if (instantaneBlocsA2 !== null) {
      blocsA2MasquesEnA1.forEach(function (bloc, i) {
        bloc.hidden = instantaneBlocsA2[i];
      });
      instantaneBlocsA2 = null;
    }

    if (btnAlt1 && btnAlt2) {
      btnAlt1.classList.toggle("btn-primary", estA1);
      btnAlt1.classList.toggle("btn-outline-secondary", !estA1);
      btnAlt2.classList.toggle("btn-primary", n === 2);
      btnAlt2.classList.toggle("btn-outline-secondary", n !== 2);
    }

    if (btnAlt3) {
      btnAlt3.classList.toggle("btn-primary", estA3);
      btnAlt3.classList.toggle("btn-outline-secondary", !estA3);
    }

    if (filPortefeuilleBtn) {
      filPortefeuilleBtn.disabled = estA1;
    }
    if (filSocieteEl) {
      filSocieteEl.hidden = estA1;
      filSocieteEl.disabled = n === 2;

      if (n === 2) {
        const societeFil = societeById.get(societeDeployeeId);
        filSocieteEl.textContent = societeFil ? " › " + societeFil.nom_societe : "";
      }
    }
    if (filBienEl) {
      filBienEl.hidden = !estA3;
    }
  }

  function ouvrirBienDansCarte(id) {
    const bien = bienById.get(id);
    if (!bien) return;
    if (altitudeCourante !== 2) activerAltitude(2);
    const vues = { societe: viewSociete, intermediaire: viewIntermediaire, detenteur: viewDetenteur };
    const vue = vues[vueCourante];
    let cible = vue && vue.querySelector('[data-detail-type="bien"][data-detail-id="' + CSS.escape(id) + '"]');
    if (!cible || vueCourante === "societe") {
      if (vueCourante !== "societe") activerVue("societe");
      deployerSociete(bien.id_societe);
      cible = (viewSociete || document).querySelector('[data-detail-type="bien"][data-detail-id="' + CSS.escape(id) + '"]');
    }
    if (cible) ouvrirDetailInline(cible, "bien", id, cible.getAttribute("data-detail-url") || "");
  }

  function monterEnA1() {
    activerAltitude(1);
    if (modeDetail === "inline") {
      ecrireHashProgramme("#alt=1");
    }
  }
  function redescendreEnA2() {
    activerAltitude(2);

    if (modeDetail === "inline") {
      ecrireHashApresFermeture();
    }
  }

  function remonterVersSociete() {
    if (!bienCourantId) {
      return;
    }
    const bien = bienById.get(bienCourantId);
    if (!bien || !bien.id_societe) {
      return;
    }
    activerAltitude(2);
    if ((viewIntermediaire && !viewIntermediaire.hidden) || (viewDetenteur && !viewDetenteur.hidden)) {
      activerVue("societe");
    }
    deployerSociete(bien.id_societe);
    if (modeDetail === "inline") {
      ecrireHashProgramme(hashPourSociete(bien.id_societe));
    }
  }

  function retournerVersFicheBien() {
    if (bienCourantId) {
      ouvrirBienDansCarte(bienCourantId);
      if (modeDetail === "inline") {
        ecrireHashProgramme(hashPourNoeud("bien", bienCourantId));
      }
    }
  }
  if (btnAlt1) {
    btnAlt1.addEventListener("click", monterEnA1);
  }
  if (btnAlt2) {
    btnAlt2.addEventListener("click", redescendreEnA2);
  }
  if (btnAlt3) {
    btnAlt3.addEventListener("click", retournerVersFicheBien);
  }
  if (filPortefeuilleBtn) {
    filPortefeuilleBtn.addEventListener("click", monterEnA1);
  }
  if (filSocieteEl) {
    filSocieteEl.addEventListener("click", remonterVersSociete);
  }

  if (altPortefeuille) {
    altPortefeuille.addEventListener("click", function (event) {
      const target = event.target.closest("[data-carto-alt-societe]");
      if (!target) {
        return;
      }
      const idSociete = target.getAttribute("data-carto-alt-societe");
      activerAltitude(2);

      if ((viewIntermediaire && !viewIntermediaire.hidden) || (viewDetenteur && !viewDetenteur.hidden)) {
        activerVue("societe");
      }
      deployerSociete(idSociete);
      if (modeDetail === "inline") {
        ecrireHashProgramme(hashPourSociete(idSociete));
      }
    });
  }

  const pillsWrap = document.getElementById("carto-societe-pills");
  const orgsWrap = document.getElementById("carto-societe-orgs");

  function deployerSociete(idSociete) {
    if (!orgsWrap || !pillsWrap) {
      return;
    }

    societeDeployeeId = idSociete;

    if (filSocieteEl) {
      const societeCourante = societeById.get(idSociete);
      filSocieteEl.textContent = societeCourante ? " › " + societeCourante.nom_societe : "";
    }

    if (modeDetail === "inline") {
      fermerDetailInline();
    }
    for (const org of orgsWrap.querySelectorAll("[data-societe-org]")) {
      org.hidden = !racineCarte.classList.contains('carto-explorateur') && org.getAttribute("data-societe-org") !== idSociete;
    }

    for (const pill of pillsWrap.querySelectorAll("[data-societe-pill]")) {
      const estActive = pill.getAttribute("data-societe-pill") === idSociete;
      pill.classList.toggle("is-active", estActive);
      pill.setAttribute("aria-pressed", estActive ? "true" : "false");
    }
  }

  function ecrireHashApresFermeture() {
    if (etatCarteDisponible) {
      ecrireHashProgramme(hashPourEtatCarte(etatNavigationCarte()));
      return;
    }

    if (viewDetenteur && !viewDetenteur.hidden) {
      nettoyerHash();
      return;
    }
    if (viewIntermediaire && !viewIntermediaire.hidden) {
      nettoyerHash();
      return;
    }
    if (societeDeployeeId) {
      ecrireHashProgramme(hashPourSociete(societeDeployeeId));
    } else {
      nettoyerHash();
    }
  }

  if (pillsWrap) {
    pillsWrap.addEventListener("click", function (event) {
      const target = event.target.closest("[data-societe-pill]");
      if (!target) {
        return;
      }

      if (target.classList.contains("is-active")) {
        return;
      }
      const idSociete = target.getAttribute("data-societe-pill");
      deployerSociete(idSociete);

      if (modeDetail === "inline") {
        ecrireHashProgramme(hashPourSociete(idSociete));
      }
    });
  }

  const conteneurVueSociete = document.getElementById("carto-view-societe");
  const idParDefaut =
    (conteneurVueSociete && conteneurVueSociete.getAttribute("data-carto-default-societe")) || "";
  const premiereSociete = societes.length ? societes[0].id_societe : "";
  deployerSociete(idParDefaut && societeById.has(idParDefaut) ? idParDefaut : premiereSociete);

  function normaliserTexte(valeur) {
    return String(valeur == null ? "" : valeur)
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  }

  const indexRechercheCarte = [];
  for (const [id, s] of societeById) {
    indexRechercheCarte.push({ type: "societe", id: id, idSociete: id, texte: normaliserTexte(s.nom_societe) });
  }
  for (const [id, b] of bienById) {
    const texteBien = normaliserTexte([b.nom_bien, b.adresse_complete].filter(Boolean).join(" "));
    indexRechercheCarte.push({ type: "bien", id: id, idSociete: b.id_societe, statut: b.statut_occupation, texte: texteBien });
  }
  for (const [id, l] of locataireById) {
    indexRechercheCarte.push({ type: "locataire", id: id, idBien: l.id_bien, texte: normaliserTexte([l.identite_complete, id].filter(Boolean).join(" ")) });
  }

  function noeudPasseLeFiltre(statutOccupation, filtre) {
    return filtre === "tous" || statutOccupation === filtre;
  }

  function elementIndexRecherche(entree) {
    return viewSociete
      ? viewSociete.querySelector('[data-detail-type="' + entree.type + '"][data-detail-id="' + CSS.escape(entree.id) + '"]')
      : null;
  }

  const champRecherche = document.getElementById("carto-recherche-input");
  const boutonEffacerRecherche = document.getElementById("carto-recherche-effacer");
  const messageRecherche = document.getElementById("carto-recherche-message");
  const puceFiltresRecherche = document.querySelectorAll(".carto-filtre-puce");
  let filtreRechercheActif = "tous";

  function appliquerRechercheEtFiltreCarte(conserverPosition) {
    const terme = champRecherche ? normaliserTexte(champRecherche.value.trim()) : "";

    if (viewSociete) {
      for (const el of viewSociete.querySelectorAll(".carto-noeud-correspondance, .carto-noeud-estompe")) {
        el.classList.remove("carto-noeud-correspondance", "carto-noeud-estompe");
      }
    }

    if (!terme && filtreRechercheActif === "tous") {
      if (messageRecherche) {
        messageRecherche.textContent = "";
      }
      return;
    }

    if (
      terme && conserverPosition !== true &&
      ((viewIntermediaire && !viewIntermediaire.hidden) ||
        (viewDetenteur && !viewDetenteur.hidden))
    ) {
      activerVue("societe");
    }

    let premiereCorrespondanceSociete = null;
    let nbCorrespondances = 0;
    const biensACascaderDepuisLocataire = new Set();

    for (const entree of indexRechercheCarte) {
      let statutBien = entree.statut;
      let idSocietePorteuse = entree.idSociete || null;
      if (entree.type === "locataire") {
        const bienDuLocataire = bienById.get(entree.idBien);
        statutBien = bienDuLocataire ? bienDuLocataire.statut_occupation : undefined;
        idSocietePorteuse = bienDuLocataire ? bienDuLocataire.id_societe : null;
      }

      const respecteFiltre = entree.type === "societe" || noeudPasseLeFiltre(statutBien, filtreRechercheActif);
      const respecteTerme = !terme || entree.texte.includes(terme);

      if (terme) {

        if (respecteTerme && respecteFiltre) {
          nbCorrespondances += 1;
          if (premiereCorrespondanceSociete === null && idSocietePorteuse) {
            premiereCorrespondanceSociete = idSocietePorteuse;
          }
          const el = elementIndexRecherche(entree);
          if (el) {
            el.classList.add("carto-noeud-correspondance");
          }
          if (entree.type === "locataire" && entree.idBien) {
            biensACascaderDepuisLocataire.add(entree.idBien);
          }
        } else if (entree.type !== "societe") {
          const el = elementIndexRecherche(entree);
          if (el) {
            el.classList.add("carto-noeud-estompe");
          }
        }
      } else if (entree.type !== "societe" && !respecteFiltre) {

        const el = elementIndexRecherche(entree);
        if (el) {
          el.classList.add("carto-noeud-estompe");
        }
      }
    }

    for (const idBien of biensACascaderDepuisLocataire) {
      const elBien = elementIndexRecherche({ type: "bien", id: idBien });
      if (elBien) {
        elBien.classList.remove("carto-noeud-estompe");
        elBien.classList.add("carto-noeud-correspondance");
      }
    }

    if (terme) {
      if (conserverPosition !== true && premiereCorrespondanceSociete && premiereCorrespondanceSociete !== societeDeployeeId) {
        deployerSociete(premiereCorrespondanceSociete);

        if (modeDetail === "inline") {
          ecrireHashApresFermeture();
        }
      }
      if (messageRecherche) {
        messageRecherche.textContent = nbCorrespondances
          ? nbCorrespondances + " correspondance" + (nbCorrespondances > 1 ? "s" : "")
          : "Aucune correspondance.";
      }
    } else if (messageRecherche) {
      messageRecherche.textContent = "Filtre actif : les nœuds hors filtre sont estompés.";
    }
  }

  function viderRechercheCarte() {
    if (champRecherche) {
      champRecherche.value = "";
    }
    appliquerRechercheEtFiltreCarte();
  }

  if (champRecherche) {
    let rechercheAvant = champRecherche.value;
    champRecherche.addEventListener('input', function () {
      if (!autoriserDepartFiche()) { champRecherche.value = rechercheAvant; return; }
      rechercheAvant = champRecherche.value;
      appliquerRechercheEtFiltreCarte();
    });
    champRecherche.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        if (autoriserDepartFiche()) viderRechercheCarte();
      }
    });
  }
  if (boutonEffacerRecherche) {
    boutonEffacerRecherche.addEventListener("click", function () {
      viderRechercheCarte();
      if (champRecherche) {
        champRecherche.focus();
      }
    });
  }
  if (puceFiltresRecherche.length) {
    for (const puce of puceFiltresRecherche) {
      puce.addEventListener("click", function () {
        filtreRechercheActif = puce.getAttribute("data-filtre") || "tous";
        for (const p of puceFiltresRecherche) {
          const estActive = p === puce;
          p.classList.toggle("is-active", estActive);
          p.setAttribute("aria-pressed", estActive ? "true" : "false");
        }
        appliquerRechercheEtFiltreCarte();
      });
    }
  }

  if (modeDetail === "inline") {
    window.addEventListener("resize", function () {
      if (ficheInterne && selectedEl) {
        positionnerDetailInline(selectedEl);
        return;
      }

      const detailEtaitOuvert = !!(detailContainerInline && detailContainerInline.parentNode);
      fermerDetailInline();

      if (detailEtaitOuvert) {
        ecrireHashApresFermeture();
      }
    });
  }

  function etatNavigationCarte() {
    let noeud = null;
    if (altitudeCourante === 3 && bienCourantId) {
      noeud = { type: "bien", id: bienCourantId };
    } else if (altitudeCourante === 2 && selectedEl) {
      const type = selectedEl.getAttribute("data-detail-type");
      if (["societe", "bien", "locataire", "gestionnaire", "syndic", "fournisseur", "detenteur"].includes(type)) {
        noeud = { type: type, id: selectedEl.getAttribute("data-detail-id") };
      }
    }
    return { v: 1, vue: vueCourante, alt: altitudeCourante,
      societe: societeDeployeeId || "", noeud: noeud };
  }

  function transmettreEtatCarte(event) {
    const lien = event.target.closest("a[href]");
    if (!lien) return;
    let url;
    try { url = new URL(lien.href, location.href); } catch (_error) { return; }
    if (url.origin !== location.origin) return;
    if (url.searchParams.get("origine") !== "carte") {

      if (modeDetail !== "inline" || location.pathname !== "/cartographie-patrimoine"
          || !lien.closest(".carto-detail-action-item") || url.searchParams.has("origine")) return;
      const chemin = url.pathname;
      const navigationSupportee = /^\/(societes|biens|locataires)\/[^/]+\/modifier$/.test(chemin)
        || /^\/(flux|depenses|regularisation)$/.test(chemin)
        || /^\/flux\/[^/]+\/(modifier|paiement)$/.test(chemin)
        || /^\/depenses\/[^/]+\/modifier$/.test(chemin)
        || (chemin === "/regularisation/ajouter" && url.searchParams.get("locataire") && url.searchParams.get("annee"));
      if (!navigationSupportee) return;
      url.searchParams.set("origine", "carte");
    }
    const etat = etatNavigationCarte();
    url.searchParams.set("carte_etat", JSON.stringify(etat));
    lien.href = url.pathname + url.search + url.hash;

    const hash = hashPourEtatCarte(etat);
    etatUrlApplique = hash;
    ecrireHistorique(history.state, location.pathname + location.search + hash, false);
  }

  function urlFicheDansCarte(brut, historique) {
    let url;
    try { url = new URL(brut, location.href); } catch (_error) { return null; }
    if (url.origin !== location.origin || url.pathname === "/cartographie-patrimoine") return null;
    url.searchParams.set("carte_interne", "1");
    url.searchParams.set("origine", "carte");
    if (!historique || !url.searchParams.has('carte_etat')) url.searchParams.set("carte_etat", JSON.stringify(etatNavigationCarte()));
    return url.href;
  }

  function fermerFicheInterne() {
    if (soumissionFicheEnCours) { autoriserDepartFiche(); return false; }
    requeteFiche += 1;
    navigationHistoriqueFiche = null;
    navigationFicheApresPost = null;
    const etaitOuverte = !!ficheInterne;
    if (tailleFicheObserver) { tailleFicheObserver.disconnect(); tailleFicheObserver = null; }
    if (ficheInterne) ficheInterne.remove();
    ficheInterne = null;
    ficheInterneUrl = null;
    if (detailContainerInline) {
      detailContainerInline.classList.remove("carto-detail-inline--fiche", "carto-detail-inline--contextuel");
      detailContainerInline.querySelector(".carto-fiche-retour").hidden = true;
    }
    if (detailGrid) detailGrid.hidden = false;
    if (detailDestinations) detailDestinations.hidden = false;
    actualiserRubrique(null);
    if (etaitOuverte && selectedEl && detailContainerInline.parentNode) positionnerDetailInline(selectedEl);
    if (etaitOuverte && carteDoitActualiser) {

      queueMicrotask(function () {
        if (carteDoitActualiser && !ficheInterne) rafraichirCarte();
      });
    }
  }

  function ouvrirFicheInterne(brut, ajouterHistorique, geste, historique) {
    if (soumissionFicheEnCours) { autoriserDepartFiche(); return; }
    const url = urlFicheDansCarte(brut, !!historique);
    if (!url || !selectedEl || !detailContainerInline) return;
    if (ficheInterneUrl === url && ficheInterne && !historique && !navigationHistoriqueFiche) {
      requeteFiche += 1;
      navigationFicheApresPost = null;
      return;
    }
    chargerFicheInterne(url, {}, ajouterHistorique, { geste: geste, historique: historique }).catch(afficherErreurFiche);
  }

  function mettreDebutFicheEnVue(cadre, selection) {
    if (ficheInterne !== cadre || selectedEl !== selection || !cadre.isConnected) return;
    const saisie = etatSaisieFiche();
    if (saisie.modifiee || saisie.enCours) return;
    const champActif = cadre.contentDocument.activeElement;
    if (champActif && champActif.matches('input, select, textarea, [contenteditable="true"]')) return;
    const debut = (racineCarte.classList.contains('carto-explorateur') ? detailContainerInline : selection).getBoundingClientRect();
    const hautFiche = cadre.getBoundingClientRect().top;
    const marge = 24;
    const hauteurUtile = Math.min(450, window.innerHeight * .55);
    if (debut.top >= marge && hautFiche + hauteurUtile <= window.innerHeight - marge) return;
    window.scrollTo({ top: Math.max(0, window.scrollY + debut.top - marge), behavior: 'instant' });
  }

  function afficherDocumentFiche(html, url, mettreEnVue) {

    if (tailleFicheObserver) { tailleFicheObserver.disconnect(); tailleFicheObserver = null; }
    if (ficheInterne) ficheInterne.remove();
    ficheInterneUrl = url;
    ficheInterne = document.createElement("iframe");
    ficheInterne.className = "carto-fiche-interne";
    ficheInterne.title = "Fiche complète — consultation et modification";
    detailContainerInline.classList.add("carto-detail-inline--fiche");
    detailContainerInline.querySelector(".carto-fiche-retour").hidden = false;
    detailGrid.hidden = true;
    detailDestinations.hidden = !navigationExplorateur;
    actualiserRubrique(url);
    detailContainerInline.appendChild(ficheInterne);
    const cadreDimensionne = ficheInterne;
    cadreDimensionne.addEventListener('load', function () {
      if (ficheInterne !== cadreDimensionne) return;
      synchroniserThemeFiche();
      if (!navigationExplorateur || typeof ResizeObserver === 'undefined') return;
      const documentFiche = cadreDimensionne.contentDocument;
      const style = documentFiche.createElement('style');
      style.textContent = 'html,body,.layout-carte-interne .main-content{min-height:0!important;height:auto!important;}';
      documentFiche.head.appendChild(style);
      const dimensionner = function () {
        if (ficheInterne !== cadreDimensionne) return;

        const hauteur = Math.ceil(documentFiche.body.getBoundingClientRect().height) + 24;
        const hauteurCible = Math.max(360, hauteur) + 'px';
        if (cadreDimensionne.style.height !== hauteurCible) cadreDimensionne.style.height = hauteurCible;
      };
      tailleFicheObserver = new ResizeObserver(dimensionner);
      tailleFicheObserver.observe(documentFiche.body);
      dimensionner();
    }, { once: true });
    positionnerDetailInline(selectedEl);
    if (mettreEnVue) {
      const cadreOuvert = ficheInterne;
      const selectionOuverte = selectedEl;
      cadreOuvert.addEventListener('load', function () {
        requestAnimationFrame(function () {
          mettreDebutFicheEnVue(cadreOuvert, selectionOuverte);
        });
      }, { once: true });
    }
    const base = '<base href="' + escapeHtml(url) + '">';
    const contenu = /<head(?:\s[^>]*)?>/i.test(html)
      ? html.replace(/<head(?:\s[^>]*)?>/i, function (balise) { return balise + base; })
      : base + html;
    const doc = ficheInterne.contentWindow.document;
    doc.open();
    doc.write(contenu);
    doc.close();
  }

  function afficherErreurFiche(cause) {
    let erreur = detailContainerInline && detailContainerInline.querySelector(".carto-fiche-erreur");
    if (!erreur && detailContainerInline) {
      erreur = document.createElement("div");
      erreur.className = "alert alert-danger carto-fiche-erreur";
      erreur.setAttribute("role", "alert");
      detailContainerInline.appendChild(erreur);
    }
    if (erreur) erreur.textContent = cause && cause.messageSaisie ? cause.messageSaisie
      : cause && cause.post ? "Résultat de l’enregistrement à vérifier. Votre saisie est conservée. Vérifiez le dossier avant tout nouvel envoi."
      : cause && cause.statut >= 500
      ? "Le serveur a rencontré une erreur (HTTP " + cause.statut + "). Votre saisie reste disponible. Vérifiez le dossier avant de réessayer."
      : cause && cause.statut
        ? "La requête a été refusée par le serveur (HTTP " + cause.statut + "). Votre saisie reste disponible."
        : "La fiche n’a pas pu être chargée. Votre saisie reste disponible ; réessayez.";
  }

  async function chargerFicheInterne(brut, options, ajouterHistorique, intention) {
    const url = new URL(brut, location.href);
    if (url.origin !== location.origin || !selectedEl) return false;
    const post = (options.method || "GET").toUpperCase() === "POST";
    intention = intention || {};
    if (soumissionFicheEnCours) {
      afficherErreurFiche({ messageSaisie: 'Enregistrement en cours. Attendez la réponse avant de quitter cette saisie.' });
      return false;
    }
    const cadreAvant = ficheInterne;
    const formulaire = post && intention.formulaire && cadreAvant
      && intention.formulaire.ownerDocument === cadreAvant.contentDocument ? intention.formulaire : null;

    if (!autoriserDepartFiche(intention.geste, formulaire)) return false;
    const saisieAvant = etatSaisieFiche(formulaire);
    const ecranAvant = ficheInterneUrl || url.href;
    const numero = ++requeteFiche;

    const retourHistorique = !intention.historique && navigationHistoriqueFiche
      ? restaurerHistoriqueFiche(navigationHistoriqueFiche) : Promise.resolve();
    if (intention.historique) navigationHistoriqueFiche = intention.historique;
    function autoriserReponse() {
      if (numero !== requeteFiche || ficheInterne !== cadreAvant) return false;
      if (intention.historique && (navigationHistoriqueFiche !== intention.historique
          || (history.state && history.state.cartePosition) !== intention.historique.positionCible
          || location.hash !== intention.historique.hashCible)) return false;
      const actuelle = etatSaisieFiche(formulaire);
      if (actuelle.modifiee && actuelle.revision !== saisieAvant.revision
          && !window.confirm('Des modifications ont été faites pendant la requête.\nOK : les abandonner et afficher la réponse.\nAnnuler : continuer la saisie.')) {
        restaurerHistoriqueFiche(intention.historique);
        return false;
      }
      return numero === requeteFiche && ficheInterne === cadreAvant;
    }
    function appliquerContexteHistorique() {
      const navigation = intention.historique;
      if (!navigation || navigationHistoriqueFiche !== navigation) return;
      navigationHistoriqueFiche = null;
      if (Number.isInteger(navigation.positionCible)) positionHistorique = navigation.positionCible;

      if (navigation.hashCible !== etatUrlApplique) appliquerEtatUrl(false);
    }
    if (post) soumissionFicheEnCours = true;
    const erreur = detailContainerInline.querySelector(".carto-fiche-erreur");
    if (erreur) erreur.remove();
    try {
      if (url.pathname === "/cartographie-patrimoine") {
        await retourHistorique;
        if (!autoriserReponse()) return false;
        rafraichirCarte(url, true);
        return true;
      }
      const response = await fetch(url.href, Object.assign({ credentials: "same-origin" }, options));
      await retourHistorique;
      const finale = new URL(response.url || url.href);
      if (finale.origin !== location.origin) throw new Error("Destination extérieure au cadre");
      restaurerFragmentTransporte(finale);
      if (post || options.actualiser) carteDoitActualiser = true;
      if (numero !== requeteFiche) {
        if (!post && carteDoitActualiser && !ficheInterne && !navigationFicheApresPost) rafraichirCarte();
        return false;
      }
      if (!response.ok) {
        if (post && [422, 500].includes(response.status) && /^application\/json(?:\s*;|$)/i.test(response.headers.get('Content-Type') || '')) {
          const donnees = await response.json();
          if (numero !== requeteFiche || ficheInterne !== cadreAvant) return false;
          const enfant = cadreAvant && cadreAvant.contentWindow;
          const recevoir = enfant && (response.status === 422 ? enfant.carteInterneRecevoirRefusExplicite : enfant.carteInterneRecevoirVerification);
          if (typeof recevoir === 'function' && recevoir(donnees, finale.href)) return false;
        }
        const erreur = new Error("Requête refusée");
        erreur.statut = response.status;
        throw erreur;
      }
      if (finale.pathname === "/cartographie-patrimoine") {
        if (!autoriserReponse()) return false;
        appliquerContexteHistorique();
        rafraichirCarte(finale, true);
        return true;
      }
      const disposition = response.headers.get("Content-Disposition") || "";
      if (!/text\/html/i.test(response.headers.get("Content-Type") || "") || /attachment/i.test(disposition)) {
        const fichier = await response.blob();
        const lien = document.createElement("a");
        lien.href = URL.createObjectURL(fichier);
        const nom = /filename="?([^";]+)/i.exec(disposition);
        lien.download = nom ? nom[1] : "document";
        lien.click();
        setTimeout(function () { URL.revokeObjectURL(lien.href); }, 0);
        await restaurerHistoriqueFiche(intention.historique);
        return true;
      }
      const html = await response.text();
      if (numero !== requeteFiche) return false;
      if (post && ficheInterne && typeof ficheInterne.contentWindow.carteInterneRecevoirRefus === 'function'
          && ficheInterne.contentWindow.carteInterneRecevoirRefus(html, finale.href)) return false;
      if (!autoriserReponse()) return false;
      appliquerContexteHistorique();
      afficherDocumentFiche(html, finale.href, !post && ajouterHistorique && !intention.historique);

      const resultatDistinct = post && response.redirected && urlEcranFiche(finale.href) !== urlEcranFiche(ecranAvant);
      if (ajouterHistorique || resultatDistinct) ecrireHistorique({ carteFiche: finale.href }, location.href, true);
      return true;
    } catch (erreur) {
      if (numero !== requeteFiche) return false;
      await restaurerHistoriqueFiche(intention.historique);
      erreur.post = post;
      throw erreur;
    } finally {
      if (post) {
        const attente = detailContainerInline.querySelector('.carto-fiche-erreur');
        if (attente) attente.remove();
        carteDoitActualiser = true;
        soumissionFicheEnCours = false;
        navigationFicheApresPost = null;
        if (!ficheInterne) rafraichirCarte();
      }
    }
  }

  function transporterFicheCarte(source, url, options, ajouterHistorique, formulaire) {
    if (!ficheInterne || source !== ficheInterne.contentWindow) return Promise.resolve(false);
    return chargerFicheInterne(url, options || {}, ajouterHistorique, { formulaire: formulaire }).catch(function (erreur) {
      afficherErreurFiche(erreur);
      throw erreur;
    });
  }

  function urlEcranFiche(brut) {
    const url = new URL(brut, location.href);
    for (const cle of ["carte_interne", "carte_actualiser", "origine", "carte_etat", "carte_noeud"]) url.searchParams.delete(cle);
    url.searchParams.sort();
    return url.href;
  }

  function ouvrirLienDansCarte(event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const lien = event.target.closest("a[href]");
    if (!lien || !lien.closest(".carto-detail-inline") || lien.hasAttribute("download") || lien.target === "_blank") return;
    const url = urlFicheDansCarte(lien.href);
    if (!url) return;
    const chemin = new URL(url).pathname;
    if (/\/(?:export[^/]*|telecharger[^/]*|download[^/]*|imprimer[^/]*|apercu|pdf)(?:\/|$)|\.(?:pdf|csv|xlsx?|docx?|zip|png|jpe?g|svg|xml|ods|qif)$/i.test(chemin)) return;
    event.preventDefault();
    ouvrirFicheInterne(url, true, event);
  }

  function recevoirNavigationFiche(event) {
    if (!ficheInterne || event.origin !== location.origin || event.source !== ficheInterne.contentWindow || !event.data) return;
    let url;
    try { url = new URL(event.data.url, location.href); } catch (_error) { return; }
    if (url.origin !== location.origin) return;
    if (event.data.type === "carte-interne-navigation") {
      actualiserRubrique(url.href);
      if (event.data.contexte !== undefined && detailContainerInline) {
        detailContainerInline.classList.toggle('carto-detail-inline--contextuel', event.data.contexte === true);
        detailContainerInline.querySelector('.carto-fiche-retour').hidden = event.data.retourContexte === true || event.data.retourCarte === true;
      }
      if (event.data.actualiser === true) carteDoitActualiser = true;
      ficheInterneUrl = urlFicheDansCarte(url.href);

      ecrireHistorique({ carteFiche: url.href }, location.href, false);
    } else if (event.data.type === "carte-interne-retour" && url.pathname === "/cartographie-patrimoine") {
      rafraichirCarte(url, true);
    }
  }

  function restaurerFragmentTransporte(url) {
    const fragment = url.searchParams.get("carte_retour_fragment");
    url.searchParams.delete("carte_retour_fragment");
    const valide = fragment && fragment.length <= 9000 && !/[\u0000-\u001f\u007f]/.test(fragment)
      && (url.pathname !== "/cartographie-patrimoine" || /^(carte|noeud|societe|alt)=/.test(fragment));
    if (!url.hash && valide) url.hash = fragment;
  }

  function rafraichirCarte(destination, ajouterHistorique) {
    const url = destination || new URL(location.href);
    restaurerFragmentTransporte(url);
    if (!destination) url.hash = hashPourEtatCarte(etatNavigationCarte());
    url.searchParams.delete("carte_interne");
    url.searchParams.delete("carte_actualiser");
    carteDoitActualiser = false;
    const etat = { rechercheCarte: champRecherche ? champRecherche.value : "", positionCarte: window.scrollY };
    if (ajouterHistorique) ecrireHistorique(etat, url.href, true);
    else ecrireHistorique(etat, url.href, false);
    navigationAutorisee = true;
    location.reload();
  }

  function restaurerEtatCarte(etat) {
    etat = normaliserEtatCarte(etat);
    if (!etat) return false;
    const vues = { societe: viewSociete, intermediaire: viewIntermediaire, detenteur: viewDetenteur };
    const maps = { societe: societeById, bien: bienById, locataire: locataireById,
      gestionnaire: gestionnaireById, syndic: syndicById, fournisseur: fournisseurById, detenteur: detenteurById };
    const vue = vues[etat.vue];
    const n = etat.noeud;
    if (!vue || (etat.societe && !societeById.has(etat.societe)) ||
        (n && (!maps[n.type] || !maps[n.type].has(n.id))) ||
        (etat.alt === 1 && !altPortefeuille)) return false;
    const cible = n && etat.alt !== 1
      ? vue.querySelector('[data-detail-type="' + n.type + '"][data-detail-id="' + CSS.escape(n.id) + '"]') : null;
    if (n && !cible) return false;
    activerAltitude(2);

    let societe = etat.societe;
    if (n && etat.vue === "societe") {
      if (n.type === "societe") societe = n.id;
      else if (n.type === "bien") societe = bienById.get(n.id).id_societe;
      else if (n.type === "locataire") {
        const bien = bienById.get(locataireById.get(n.id).id_bien);
        if (!bien) return false;
        societe = bien.id_societe;
      }
    }
    if (societe) deployerSociete(societe);
    if (viewIntermediaire && btnSociete && btnIntermediaire) activerVue(etat.vue);
    else vueCourante = "societe";
    if (etat.alt === 1) activerAltitude(1);
    else if (cible) ouvrirDetailInline(cible, n.type, n.id, cible.getAttribute("data-detail-url") || "");
    return true;
  }

  if (modeDetail === "inline") {
    document.addEventListener('click', garderGesteCarte, true);
    window.addEventListener('beforeunload', function (event) {
      const etat = etatSaisieFiche();
      if (!navigationAutorisee && (etat.modifiee || etat.enCours || soumissionFicheEnCours)) {
        event.preventDefault(); event.returnValue = '';
      }
    });
    document.body.addEventListener("click", transmettreEtatCarte, true);
    document.body.addEventListener("auxclick", transmettreEtatCarte, true);
    document.body.addEventListener("click", ouvrirLienDansCarte);
    window.addEventListener("message", recevoirNavigationFiche);
    window.transporterFicheCarte = transporterFicheCarte;
  }
  etatCarteDisponible = true;

  if (modeDetail === "inline") {

    function repliSilencieuxUrl() {
      nettoyerHash();
    }

    function surChangementHash(event) {
      const ciblePosition = history.state && history.state.cartePosition;
      if (restaurationHistorique) {
        if (ciblePosition === positionHistorique) {
          const retour = restaurationHistorique;
          restaurationHistorique = false;
          if (retour.positionVue) requestAnimationFrame(function () {
            window.scrollTo(...retour.positionVue);
            retour.terminee();
          });
        }
        else if (event && event.type === 'popstate' && Number.isInteger(ciblePosition)) history.go(positionHistorique - ciblePosition);
        return;
      }

      if (event && event.type === 'hashchange' && ciblePosition === positionHistorique) return;
      if (event && event.type === 'hashchange' && navigationHistoriqueFiche
          && navigationHistoriqueFiche.positionCible === ciblePosition && navigationHistoriqueFiche.hashCible === location.hash) return;
      if (!autoriserDepartFiche(event)) {
        if (navigationHistoriqueFiche) {
          requeteFiche += 1;
          restaurerHistoriqueFiche(navigationHistoriqueFiche);
          return;
        }
        if (Number.isInteger(ciblePosition)) {
          const delta = positionHistorique - ciblePosition;
          if (delta) { restaurationHistorique = true; history.go(delta); }
        } else {

          ecrireHistorique({ carteFiche: ficheInterneUrl }, location.pathname + location.search + etatUrlApplique, false);
          afficherErreurFiche({ messageSaisie: 'Saisie conservée. Cet ancien emplacement ne possède pas de position de navigation ; poursuivez depuis le panneau.' });
        }
        return;
      }
      if (ficheInterne && history.state && history.state.carteFiche) {
        const precedente = navigationHistoriqueFiche;
        const origine = precedente && precedente.cadre === ficheInterne ? precedente.origine
          : { position: positionHistorique, hash: etatUrlApplique, positionVue: [window.scrollX, window.scrollY] };
        ouvrirFicheInterne(history.state.carteFiche, false, event, {
          cadre: ficheInterne, origine: origine, positionCible: ciblePosition, hashCible: location.hash
        });
        return;
      }
      navigationHistoriqueFiche = null;
      if (Number.isInteger(ciblePosition)) positionHistorique = ciblePosition;
      const hashCourant = location.hash || "";
      if (hashCourant === etatUrlApplique) {
        if (history.state && history.state.carteFiche) ouvrirFicheInterne(history.state.carteFiche, false, event);
        else fermerFicheInterne();
        return;
      }
      etatUrlApplique = hashCourant;
      appliquerEtatUrl(false);
      if (history.state && history.state.carteFiche) ouvrirFicheInterne(history.state.carteFiche, false, event);
    }

    function appliquerEtatUrl(initial) {
      const etat = lireEtatUrl();
      etatUrlApplique = location.hash || "";

      if (etat && etat.carte) {
        if (!restaurerEtatCarte(etat.carte)) {
          activerAltitude(2);
          const message = document.getElementById("carto-recherche-message");
          if (message) message.textContent = "L'ancien emplacement n'est plus disponible. Choisissez un autre nœud dans la carte.";
          repliSilencieuxUrl();
        }
        return;
      }

      if (!etat) {
        if (etatUrlApplique && etatUrlApplique.startsWith("#carte=")) {
          activerAltitude(2);
          const message = document.getElementById("carto-recherche-message");
          if (message) message.textContent = "L'état de retour est invalide. Choisissez votre emplacement dans la carte.";
        }

        if (location.hash) {
          repliSilencieuxUrl();
          return;
        }
        if (initial) {

          return;
        }

        if (altitudeCourante !== 2) {
          activerAltitude(2);
        }
        if ((viewIntermediaire && !viewIntermediaire.hidden) || (viewDetenteur && !viewDetenteur.hidden)) {
          activerVue("societe");
        }
        deployerSociete(idParDefaut && societeById.has(idParDefaut) ? idParDefaut : premiereSociete);
        return;
      }

      if (etat.alt !== undefined) {

        if (!altPortefeuille) {
          repliSilencieuxUrl();
          return;
        }
        activerAltitude(1);
        return;
      }

      if (etat.societe !== undefined) {
        if (!societeById.has(etat.societe)) {
          repliSilencieuxUrl();
          return;
        }

        if (altitudeCourante !== 2) {
          activerAltitude(2);
        }
        if ((viewIntermediaire && !viewIntermediaire.hidden) || (viewDetenteur && !viewDetenteur.hidden)) {
          activerVue("societe");
        }
        deployerSociete(etat.societe);
        return;
      }

      const type = etat.noeud.type;
      const id = etat.noeud.id;
      let cible = null;

      if (type === "gestionnaire" || type === "syndic") {

        if (!viewIntermediaire) {
          repliSilencieuxUrl();
          return;
        }
        const map = type === "gestionnaire" ? gestionnaireById : syndicById;
        if (!map.has(id)) {
          repliSilencieuxUrl();
          return;
        }

        if (altitudeCourante !== 2) {
          activerAltitude(2);
        }
        activerVue("intermediaire");
        cible = viewIntermediaire.querySelector(
          '[data-detail-type="' + type + '"][data-detail-id="' + CSS.escape(id) + '"]'
        );
      } else if (type === "detenteur") {

        if (!viewDetenteur) {
          repliSilencieuxUrl();
          return;
        }
        if (!detenteurById.has(id)) {
          repliSilencieuxUrl();
          return;
        }

        if (altitudeCourante !== 2) {
          activerAltitude(2);
        }
        activerVue("detenteur");
        cible = viewDetenteur.querySelector(
          '[data-detail-type="' + type + '"][data-detail-id="' + CSS.escape(id) + '"]'
        );
      } else if (type === "fournisseur") {

        if (!viewIntermediaire) {
          repliSilencieuxUrl();
          return;
        }
        if (!fournisseurById.has(id)) {
          repliSilencieuxUrl();
          return;
        }

        if (altitudeCourante !== 2) {
          activerAltitude(2);
        }
        activerVue("intermediaire");
        cible = viewIntermediaire.querySelector(
          '[data-detail-type="' + type + '"][data-detail-id="' + CSS.escape(id) + '"]'
        );
      } else if (type === "societe" || type === "bien" || type === "locataire") {

        let societePorteuse = null;
        if (type === "societe") {
          societePorteuse = societeById.has(id) ? id : null;
        } else if (type === "bien") {
          const bien = bienById.get(id);
          societePorteuse = bien ? bien.id_societe : null;
        } else {
          const locataire = locataireById.get(id);
          const bien = locataire ? bienById.get(locataire.id_bien) : null;
          societePorteuse = bien ? bien.id_societe : null;
        }
        if (!societePorteuse || !societeById.has(societePorteuse)) {
          repliSilencieuxUrl();
          return;
        }

        if (altitudeCourante !== 2) {
          activerAltitude(2);
        }
        if ((viewIntermediaire && !viewIntermediaire.hidden) || (viewDetenteur && !viewDetenteur.hidden)) {
          activerVue("societe");
        }
        deployerSociete(societePorteuse);

        cible = (viewSociete || document).querySelector(
          '[data-detail-type="' + type + '"][data-detail-id="' + CSS.escape(id) + '"]'
        );
      } else {
        repliSilencieuxUrl();
        return;
      }

      if (!cible) {
        repliSilencieuxUrl();
        return;
      }
      ouvrirDetailInline(cible, type, id, cible.getAttribute("data-detail-url") || "");
    }

    window.addEventListener("hashchange", surChangementHash);
    window.addEventListener("popstate", surChangementHash);

    function restaurerChargementCarte() {
      appliquerEtatUrl(true);

      if (selectedEl) selectedEl.scrollIntoView({ block: "center" });
      const etat = history.state;
      if (etat && typeof etat.rechercheCarte === "string" && champRecherche) {
        champRecherche.value = etat.rechercheCarte;
        appliquerRechercheEtFiltreCarte(true);
        if (Number.isFinite(etat.positionCarte)) window.scrollTo(0, etat.positionCarte);
      }
      if (etat && etat.carteFiche) ouvrirFicheInterne(etat.carteFiche, false);
    }
    if (document.readyState === "complete") {
      restaurerChargementCarte();
    } else {
      window.addEventListener("load", restaurerChargementCarte);
    }
  }
})();
