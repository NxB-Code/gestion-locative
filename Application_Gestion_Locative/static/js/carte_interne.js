(function () {
  "use strict";

  const courante = new URL(document.baseURI);
  const origine = courante.origin;
  const retour = document.body.dataset.carteInterneRetour === "1";
  let soumissionEnCours = false;
  const suivis = new Map();
  let formulaireSoumis = null;
  let actionSoumise = null;
  let controlesVerrouilles = new Map();
  let revisionSaisie = 0;
  const formulairesAVerifier = new WeakSet();
  function valeurs(formulaire) {
    return JSON.stringify(Array.from(formulaire.elements).filter(function (champ) {
      return champ.name && !['submit', 'button', 'reset', 'hidden'].includes(champ.type);
    }).map(function (champ) {
      return [champ.name, champ.type, champ.type === 'file'
        ? Array.from(champ.files || []).map(function (f) { return [f.name, f.size, f.lastModified]; })
        : champ.options ? Array.from(champ.options).filter(function (o) { return o.selected; }).map(function (o) { return o.value; })
        : ['checkbox', 'radio'].includes(champ.type) ? [champ.checked, champ.value] : champ.value];
    }));
  }
  function initialiserSuivi() {
    document.querySelectorAll('form[data-carte-formulaire]').forEach(function (formulaire) {
      if (!suivis.has(formulaire)) {
        const signature = valeurs(formulaire);
        const fichiers = fichiersFormulaire(formulaire);
        suivis.set(formulaire, { initial: signature, derniere: signature, force: false,
          fichiersInitiaux: fichiers, fichiers: fichiers, revision: ++revisionSaisie });
      }
    });
  }
  function fichiersFormulaire(formulaire) {
    return Array.from(formulaire.elements).flatMap(function (champ) { return Array.from(champ.files || []); });
  }
  function memesFichiers(avant, apres) {
    return avant.length === apres.length && avant.every(function (f, i) { return f === apres[i]; });
  }
  window.carteInterneEtatSaisie = function (formulaireIgnore) {
    initialiserSuivi();
    let modifiee = false;
    const revisions = [];
    suivis.forEach(function (suivi, formulaire) {
      if (!formulaire.isConnected) return;
      const signature = valeurs(formulaire);
      const fichiers = fichiersFormulaire(formulaire);
      if (signature !== suivi.derniere || !memesFichiers(fichiers, suivi.fichiers)) {
        suivi.derniere = signature; suivi.fichiers = fichiers; suivi.revision = ++revisionSaisie;
      }
      if (formulaire === formulaireIgnore) return;
      revisions.push(suivi.revision);
      modifiee = modifiee || suivi.force || formulairesAVerifier.has(formulaire) || ['refus', 'confirmation', 'a_verifier'].includes(formulaire.dataset.carteEtatSaisie)
        || signature !== suivi.initial || !memesFichiers(fichiers, suivi.fichiersInitiaux);
    });
    return { modifiee: modifiee, enCours: soumissionEnCours, revision: revisions.join(':') };
  };
  window.carteInterneMarquerSaisieModifiee = function (formulaire) {
    initialiserSuivi();
    const suivi = suivis.get(formulaire);
    if (suivi) { suivi.force = true; suivi.revision = ++revisionSaisie; }
  };
  function ouvrirSections(champ) {
    for (let parent = champ.parentElement; parent; parent = parent.parentElement) {
      if (parent.tagName === 'DETAILS') parent.open = true;
      if (parent.classList.contains('collapse') || parent.classList.contains('collapsing')) {
        parent.classList.remove('collapsing');
        parent.classList.add('collapse', 'show');
        parent.style.height = '';
        if (parent.id) document.querySelectorAll('[aria-controls="' + CSS.escape(parent.id) + '"]').forEach(function (bouton) {
          bouton.setAttribute('aria-expanded', 'true'); bouton.classList.remove('collapsed');
        });
      }
    }
  }
  document.addEventListener('invalid', function (event) { ouvrirSections(event.target); }, true);
  if (document.readyState === 'complete') initialiserSuivi();
  else window.addEventListener('load', initialiserSuivi, { once: true });

  function actionCanonique(brut, base) {
    const action = new URL(brut, base);
    for (const cle of ['carte_interne', 'origine', 'carte_etat', 'carte_noeud', 'carte_actualiser', 'vue_fiche', 'carte_refus']) action.searchParams.delete(cle);
    action.searchParams.sort(); action.hash = '';
    return action.href;
  }
  function bloquerSoumissions(formulaire) {
    Array.from(formulaire.elements).forEach(function (champ) {
      if (['submit', 'image'].includes(champ.type)) champ.disabled = true;
    });
  }
  window.carteInterneRecevoirVerification = function (donnees, url) {
    const resultat = donnees && donnees.carte_verification;
    const consultation = resultat && resultat.verification;
    if (!formulaireSoumis || !formulaireSoumis.dataset.carteFormulaire || !resultat || resultat.version !== 1
        || resultat.etat !== 'a_verifier' || resultat.formulaire !== formulaireSoumis.dataset.carteFormulaire
        || typeof resultat.action !== 'string' || !resultat.action.trim()
        || typeof resultat.message !== 'string' || !resultat.message.trim()
        || !consultation || typeof consultation.url !== 'string' || !consultation.url.trim()
        || typeof consultation.libelle !== 'string' || !consultation.libelle.trim()) return false;
    const lienUrl = new URL(consultation.url, url);
    if (new URL(url).origin !== origine || new URL(resultat.action, url).origin !== origine || lienUrl.origin !== origine
        || actionCanonique(resultat.action, url) !== actionCanonique(actionSoumise, document.baseURI)) return false;
    lienUrl.searchParams.delete('carte_interne'); lienUrl.searchParams.delete('carte_actualiser');
    const formulaire = formulaireSoumis;
    formulaire.querySelectorAll('[data-carte-message-serveur]').forEach(function (e) { e.remove(); });
    const bloc = document.createElement('div');
    bloc.dataset.carteVerification = '1'; bloc.dataset.carteMessageServeur = '1';
    bloc.className = 'alert alert-warning'; bloc.setAttribute('role', 'alert'); bloc.tabIndex = -1;
    const message = document.createElement('p'); message.textContent = resultat.message;
    const suite = document.createElement('p');
    suite.textContent = 'Cet envoi ne peut pas être répété depuis ce formulaire. Consultez le résultat avant de commencer une nouvelle saisie.';
    const lien = document.createElement('a'); lien.href = lienUrl.href; lien.textContent = consultation.libelle;
    lien.target = '_blank'; lien.rel = 'noopener noreferrer';
    bloc.append(message, suite, lien); formulaire.prepend(bloc);
    formulairesAVerifier.add(formulaire); formulaire.dataset.carteEtatSaisie = 'a_verifier';
    window.carteInterneMarquerSaisieModifiee(formulaire);
    bloquerSoumissions(formulaire);
    ouvrirSections(bloc); bloc.focus(); bloc.scrollIntoView({ block: 'nearest' });
    return true;
  };
  window.carteInterneRecevoirRefusExplicite = function (donnees, url) {
    const refus = donnees && donnees.carte_refus;
    if (!formulaireSoumis || !formulaireSoumis.dataset.carteFormulaire || !refus || refus.version !== 1
        || refus.formulaire !== formulaireSoumis.dataset.carteFormulaire
        || typeof refus.action !== 'string' || !refus.action.trim()
        || typeof refus.message !== 'string' || !refus.message.trim()) return false;
    if (new URL(url).origin !== origine || new URL(refus.action, url).origin !== origine
        || actionCanonique(refus.action, url) !== actionCanonique(actionSoumise, document.baseURI)) return false;

    document.querySelectorAll('[data-carte-message-serveur]').forEach(function (e) { e.remove(); });
    const message = document.createElement('div');
    message.dataset.carteRetourServeur = '1'; message.dataset.carteMessageServeur = '1';
    message.className = 'alert alert-warning';
    message.setAttribute('role', 'alert'); message.tabIndex = -1;
    message.textContent = refus.message;
    formulaireSoumis.prepend(message);
    formulaireSoumis.dataset.carteEtatSaisie = 'refus';
    formulaireSoumis.querySelectorAll('input, select, textarea').forEach(ouvrirSections);
    message.focus(); message.scrollIntoView({ block: 'nearest' });
    return true;
  };
  window.carteInterneRecevoirRefus = function (html, url) {
    if (!formulaireSoumis || !formulaireSoumis.dataset.carteFormulaire) return false;
    const reponse = new DOMParser().parseFromString(html, 'text/html');
    const cible = Array.from(reponse.querySelectorAll('form[data-carte-formulaire]')).find(function (f) {
      return f.dataset.carteFormulaire === formulaireSoumis.dataset.carteFormulaire
        && ['refus', 'confirmation'].includes(f.dataset.carteEtatSaisie);
    });
    if (!cible) return false;
    if (actionCanonique(actionSoumise, document.baseURI) !== actionCanonique(cible.getAttribute('action') || url, url)) {
      throw new Error('La cible du refus a changé. Vérifiez le dossier ; votre saisie est conservée.');
    }
    formulaireSoumis.dataset.carteEtatSaisie = cible.dataset.carteEtatSaisie;
    cible.querySelectorAll('input[data-carte-resynchroniser], select[data-carte-resynchroniser], textarea[data-carte-resynchroniser]').forEach(function (serveur) {
      if (!serveur.name || serveur.type === 'file') return;
      const champs = Array.from(formulaireSoumis.elements).filter(function (c) { return c.name === serveur.name && c.type === serveur.type; });
      const pairs = Array.from(cible.elements).filter(function (c) { return c.name === serveur.name && c.type === serveur.type; });
      const champ = champs[pairs.indexOf(serveur)];
      if (!champ) return;
      if (champ.tagName === 'SELECT') champ.replaceChildren(...Array.from(serveur.children).map(function (o) { return document.importNode(o, true); }));
      champ.value = serveur.value; champ.checked = serveur.checked;
      champ.required = serveur.required;
      if (controlesVerrouilles.has(champ)) controlesVerrouilles.set(champ, serveur.disabled);
      else champ.disabled = serveur.disabled;
    });
    document.querySelectorAll('[data-carte-retour-serveur]').forEach(function (e) { e.remove(); });
    const messages = document.createElement('div');
    messages.dataset.carteRetourServeur = '1'; messages.dataset.carteMessageServeur = '1'; messages.setAttribute('role', 'alert');
    const alertes = reponse.querySelectorAll('.alert, [data-carte-erreur]');
    alertes.forEach(function (alerte) {

      const ligne = document.createElement('p'); ligne.className = 'alert alert-warning';
      ligne.textContent = alerte.textContent; messages.appendChild(ligne);
    });
    if (!alertes.length) messages.textContent = 'Enregistrement non effectué. Corrigez les informations indiquées.';
    formulaireSoumis.prepend(messages);
    cible.querySelectorAll('details[open], .collapse.show').forEach(function (section) {
      const vivante = section.id && document.getElementById(section.id);
      if (!vivante || !formulaireSoumis.contains(vivante)) return;
      if (vivante.tagName === 'DETAILS') vivante.open = true;
      else { vivante.classList.add('show'); vivante.style.height = ''; }
      ouvrirSections(vivante);
    });
    if (!cible.querySelector('.invalid-feedback')) formulaireSoumis.querySelectorAll('input, select, textarea').forEach(ouvrirSections);
    cible.querySelectorAll('.invalid-feedback').forEach(function (erreur) {
      const voisin = erreur.parentElement.querySelector('[name]');
      if (!voisin) return;
      const champ = Array.from(formulaireSoumis.elements).find(function (c) { return c.name === voisin.name; });
      if (!champ) return;
      const feedback = document.createElement('div'); feedback.className = 'invalid-feedback d-block';
      feedback.dataset.carteRetourServeur = '1'; feedback.dataset.carteMessageServeur = '1'; feedback.textContent = erreur.textContent;
      champ.parentElement.appendChild(feedback); champ.classList.add('is-invalid'); ouvrirSections(champ);
    });

    cible.querySelectorAll('[data-carte-confirmation]').forEach(function (bloc) {
      const copie = document.importNode(bloc, true); copie.dataset.carteRetourServeur = '1';
      formulaireSoumis.prepend(copie);
    });
    formulaireSoumis.dispatchEvent(new CustomEvent('carte:saisie-resynchronisee', { bubbles: true }));
    messages.scrollIntoView({ block: 'nearest' });
    return true;
  };
  function signaler() {
    if (window.parent === window) return;
    const url = new URL(document.baseURI);
    url.searchParams.delete("carte_interne");
    const message = { type: retour ? "carte-interne-retour" : "carte-interne-navigation",
      url: url.href, titre: document.title,
      actualiser: document.body.dataset.carteInterneActualiser === "1",
      contexte: !!document.querySelector('[data-fiche-contexte]'),
      retourContexte: !!document.querySelector('[data-fiche-retour]'),
      retourCarte: !!document.querySelector('[data-fiche-retour-carte]') };
    window.parent.postMessage(message, origine);
  }
  if (retour) {
    signaler();
    return;
  }
  const contexte = { carte_interne: "1" };
  for (const cle of ["origine", "carte_etat", "carte_noeud", "carte_actualiser"]) {
    const champ = document.querySelector('input[name="' + cle + '"]');
    const valeur = champ ? champ.value : courante.searchParams.get(cle);
    if (valeur) contexte[cle] = valeur;
  }
  function fichier(url) {
    return /\/(?:export[^/]*|telecharger[^/]*|download[^/]*|imprimer[^/]*|apercu|pdf)(?:\/|$)/i.test(url.pathname)
      || /\.(?:pdf|csv|xlsx?|docx?|zip|png|jpe?g|svg|xml|ods|qif)$/i.test(url.pathname);
  }
  function integrer(brut) {
    const url = new URL(brut, document.baseURI);
    if (url.origin !== origine || fichier(url)) return null;
    for (const [cle, valeur] of Object.entries(contexte)) {
      if (cle === "carte_interne" || !url.searchParams.has(cle)) url.searchParams.set(cle, valeur);
    }
    return url;
  }
  function transporter(url, options, ajouterHistorique, formulaire) {
    if (window.parent === window || typeof window.parent.transporterFicheCarte !== "function") return null;
    return window.parent.transporterFicheCarte(window, url.href, options, ajouterHistorique, formulaire);
  }
  function erreurReseau() {

  }
  window.carteInterneNaviguer = function (brut) {
    const url = integrer(brut);
    if (!url) return false;
    const promesse = transporter(url, { method: "GET" }, true);
    if (!promesse) return false;
    promesse.catch(erreurReseau);
    return true;
  };
  window.carteInterneRecharger = function () {
    const url = integrer(document.baseURI);
    const promesse = url && transporter(url, { method: "GET", actualiser: true }, false);
    if (!promesse) return false;
    promesse.catch(erreurReseau);
    return true;
  };
  function preparerOuvertureOrdinaire(lien) {
    if (!lien) return;
    try {
      const url = new URL(lien.href, document.baseURI);
      if (url.origin !== origine) return;
      url.searchParams.delete("carte_interne");
      url.searchParams.delete("carte_actualiser");
      lien.href = url.href;
    } catch (_) {}
  }
  function defilerVersFragment(fragment) {
    let id;
    try { id = decodeURIComponent(fragment.slice(1)); } catch (_) { return; }
    const cible = id ? document.getElementById(id) : document.documentElement;
    if (cible) cible.scrollIntoView({ block: "start" });
  }
  document.addEventListener("auxclick", function (event) {
    if (event.button === 1) preparerOuvertureOrdinaire(event.target.closest("a[href]"));
  });
  document.addEventListener("click", function (event) {
    if (event.defaultPrevented) return;
    const lien = event.target.closest("a[href]");
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || (lien && lien.target === "_blank")) {
      preparerOuvertureOrdinaire(lien);
      return;
    }
    if (!lien || lien.hasAttribute("download") || (lien.target && lien.target !== "_self")) return;
    const href = lien.getAttribute("href");
    if (href.startsWith("#")) {

      event.preventDefault();
      defilerVersFragment(href);
      return;
    }
    let url;
    try { url = integrer(lien.href); } catch (_) { return; }
    if (!url) return;
    const promesse = transporter(url, { method: "GET" }, true);
    if (promesse) {
      event.preventDefault();
      promesse.catch(erreurReseau);
    }
  });
  function envoyer(formulaire, submitter) {
    if (formulairesAVerifier.has(formulaire)) {
      bloquerSoumissions(formulaire);
      const verification = formulaire.querySelector('[data-carte-verification]');
      if (verification) verification.focus();
      return true;
    }
    const cible = submitter && submitter.getAttribute("formtarget") || formulaire.target;
    if (cible && cible !== "_self") return false;
    let url;
    try {
      url = integrer(submitter && submitter.getAttribute("formaction") || formulaire.getAttribute('action') || document.baseURI);
    } catch (_) { return false; }
    if (!url) return false;
    const methode = (submitter && submitter.getAttribute("formmethod") || formulaire.method || "get").toUpperCase();
    if (!["GET", "POST"].includes(methode)) return false;
    if (soumissionEnCours) return true;

    const donnees = new FormData(formulaire, submitter || undefined);
    for (const [cle, valeur] of Object.entries(contexte)) if (!donnees.has(cle)) donnees.append(cle, valeur);
    const texte = function (valeur) { return typeof valeur === "string" ? valeur : valeur.name; };
    const options = { method: methode };
    if (methode === "GET") {
      url.search = "";
      for (const [cle, valeur] of donnees) url.searchParams.append(cle, texte(valeur));
    } else {
      const encodage = submitter && submitter.getAttribute("formenctype") || formulaire.enctype || "application/x-www-form-urlencoded";
      if (encodage === "multipart/form-data") options.body = donnees;
      else if (encodage === "text/plain") {
        options.headers = { "Content-Type": "text/plain" };
        options.body = Array.from(donnees, function (paire) { return paire[0] + "=" + texte(paire[1]); }).join("\r\n") + "\r\n";
      } else {
        options.body = new URLSearchParams(Array.from(donnees, function (paire) { return [paire[0], texte(paire[1])]; }));
      }
    }
    if (methode === 'POST') { formulaireSoumis = formulaire; actionSoumise = url.href; }
    const promesse = transporter(url, options, methode === "GET", methode === 'POST' ? formulaire : null);
    if (!promesse) return false;
    soumissionEnCours = true;
    const boutons = methode === 'POST' ? Array.from(formulaire.elements) : Array.from(formulaire.querySelectorAll('button[type="submit"], input[type="submit"]'));
    const etats = boutons.map(function (bouton) { return bouton.disabled; });
    controlesVerrouilles = new Map(boutons.map(function (bouton, i) { return [bouton, etats[i]]; }));
    boutons.forEach(function (bouton) { bouton.disabled = true; });
    promesse.catch(erreurReseau).finally(function () {
      soumissionEnCours = false;
      boutons.forEach(function (bouton, i) { bouton.disabled = controlesVerrouilles.has(bouton) ? controlesVerrouilles.get(bouton) : etats[i]; });
      controlesVerrouilles.clear();
      if (formulairesAVerifier.has(formulaire)) bloquerSoumissions(formulaire);

      const cadre = window.frameElement;
      if (cadre && cadre.isConnected && cadre.contentWindow === window && cadre.contentDocument === document
          && formulaire.ownerDocument === document && formulaire.isConnected) {
        formulaire.dispatchEvent(new CustomEvent('carte:soumission-terminee', { bubbles: true }));
      }
    });
    return true;
  }

  document.addEventListener('submit', function (event) {
    if (formulairesAVerifier.has(event.target)) {
      event.preventDefault(); event.stopImmediatePropagation(); bloquerSoumissions(event.target);
    }

    const alerte = event.target.dataset.navAlerte;
    if (alerte) event.target.dataset.navPerte = window.carteInterneEtatSaisie(event.target).modifiee ? alerte + '\n' : '';
  }, true);
  document.addEventListener("submit", function (event) {
    if (!event.defaultPrevented && event.target.matches('form[data-nav-voisin]')
        && window.carteInterneEtatSaisie(event.target).modifiee && !window.confirm(event.target.dataset.navVoisin)) {
      event.preventDefault(); return;
    }
    if (!event.defaultPrevented && envoyer(event.target, event.submitter)) event.preventDefault();
  });

  const soumettreNativement = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    if (!envoyer(this, null)) return soumettreNativement.call(this);
  };
  signaler();
  if (courante.hash) {
    if (document.readyState === "complete") defilerVersFragment(courante.hash);
    else window.addEventListener("load", function () { defilerVersFragment(courante.hash); }, { once: true });
  }
})();
