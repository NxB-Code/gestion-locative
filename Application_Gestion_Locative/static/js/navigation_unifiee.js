(function () {
  'use strict';
  if (document.body.classList.contains('layout-carte-interne')) return;
  const suivis = new Map();
  let sortieConfirmee = false;
  function fichiers(form) { return Array.from(form.elements).flatMap(c => Array.from(c.files || [])); }
  function signature(form) {
    return JSON.stringify(Array.from(form.elements).filter(c => c.name && !['hidden','submit','button','reset'].includes(c.type)).map(c =>
      [c.name, c.type, c.type === 'file' ? Array.from(c.files || []).map(f => [f.name,f.size,f.lastModified]) : c.options ? Array.from(c.selectedOptions || []).map(o => o.value) : ['checkbox','radio'].includes(c.type) ? [c.checked,c.value] : c.value]));
  }
  function suivre(form) {
    if (!suivis.has(form)) suivis.set(form, { initial: signature(form), files: fichiers(form), force: false, pending: false,
      done: false, uncertain: form.dataset.carteEtatSaisie === 'a_verifier' || form.dataset.navEtat === 'a_verifier' });
    return suivis.get(form);
  }
  function modifie(form, suivi) {
    const actuels = fichiers(form);
    return suivi.force || suivi.uncertain || signature(form) !== suivi.initial || actuels.length !== suivi.files.length || actuels.some((f,i) => f !== suivi.files[i]);
  }
  function initialiser() { document.querySelectorAll('form[data-nav-formulaire], form[data-nav-voisin]').forEach(suivre); }
  initialiser();
  function ouvrirSection(champ) {
    for (let parent=champ.parentElement; parent; parent=parent.parentElement) {
      if (parent.tagName==='DETAILS') parent.open=true;
      if (parent.classList.contains('collapse') || parent.classList.contains('collapsing')) {
        parent.classList.remove('collapsing'); parent.classList.add('collapse','show'); parent.style.height='';
        if (parent.id) document.querySelectorAll('[aria-controls="'+CSS.escape(parent.id)+'"]').forEach(b=>{b.setAttribute('aria-expanded','true');b.classList.remove('collapsed');});
      }
    }
  }
  document.addEventListener('invalid',event=>ouvrirSection(event.target),true);
  document.addEventListener('input', event => { const form = event.target.form; if (form && form.hasAttribute('data-nav-formulaire')) suivre(form).force = true; });
  document.addEventListener('change', event => { const form = event.target.form; if (form && form.hasAttribute('data-nav-formulaire')) suivre(form).force = true; });
  function controles(form, disabled) {
    Array.from(form.elements).filter(c => ['submit','image'].includes(c.type)).forEach(c => {
      if (disabled) { c.dataset.navDisabledAvant = String(c.disabled); c.disabled = true; }
      else if (c.dataset.navDisabledAvant !== undefined) { c.disabled = c.dataset.navDisabledAvant === 'true'; delete c.dataset.navDisabledAvant; }
    });
  }
  function message(form, etat, lignes, destination) {
    form.querySelectorAll('[data-nav-message]').forEach(n => n.remove());
    const bloc = document.createElement('div'); bloc.className = 'un-form-message'; bloc.dataset.navMessage = '1'; bloc.setAttribute('role','alert');
    const titre = document.createElement('p');
    titre.textContent = etat === 'a_verifier' ? 'Résultat à vérifier — cet envoi ne peut pas être répété.' : etat === 'succes' ? 'Enregistrement confirmé — des changements locaux restent non enregistrés.' : etat === 'confirmation' ? 'Confirmation nécessaire avant enregistrement.' : 'Enregistrement refusé — votre saisie et vos pièces sont conservées.';
    bloc.appendChild(titre);
    (lignes || []).forEach(texte => { const p = document.createElement('p'); p.textContent = texte; bloc.appendChild(p); });
    if (destination && ['a_verifier','succes'].includes(etat)) {
      const lien = document.createElement('a'); lien.href = destination; lien.target = '_blank'; lien.rel = 'noopener noreferrer'; lien.textContent = 'Vérifier le résultat'; bloc.appendChild(lien);
    }
    form.prepend(bloc); ouvrirSection(bloc); bloc.scrollIntoView({block:'nearest'});
  }
  function locale(brut) {
    try { const url = new URL(brut, document.baseURI); return url.origin === location.origin && ['http:','https:'].includes(url.protocol) ? url : null; } catch (_) { return null; }
  }
  function patchConfirmation(form, html, id, actionEnvoyee) {
    if (!html) return;
    const reponse = new DOMParser().parseFromString(html, 'text/html');
    const source = Array.from(reponse.querySelectorAll('form')).find(f => (f.dataset.navFormulaire || f.dataset.carteFormulaire || f.id) === id);
    if (!source) throw new Error('Le formulaire de confirmation ne correspond pas à cet envoi.');
    const actionSource = locale(source.getAttribute('action') || document.baseURI);
    const actionVivante = actionEnvoyee || locale(form.getAttribute('action') || document.baseURI);
    if (!actionSource || !actionVivante || actionSource.pathname !== actionVivante.pathname) throw new Error('La cible de confirmation a changé.');
    const blocs = Array.from(source.querySelectorAll('[data-carte-confirmation]'));
    if (blocs.some(b => b.querySelector('input[type="file"], form, script, iframe')) || Array.from(form.querySelectorAll('[data-carte-confirmation]')).some(b => b.querySelector('input[type="file"]'))) throw new Error('Bloc de confirmation invalide.');

    source.querySelectorAll('[data-carte-resynchroniser]').forEach(champ => {
      if (!['INPUT','SELECT','TEXTAREA'].includes(champ.tagName) || champ.type === 'file' || !champ.name) return;
      const pairs = Array.from(source.elements).filter(c => c.name === champ.name && c.type === champ.type);
      const vivant = Array.from(form.elements).filter(c => c.name === champ.name && c.type === champ.type && c.type !== 'file')[pairs.indexOf(champ)];
      if (vivant) {
        if (vivant.tagName === 'SELECT') vivant.replaceChildren(...Array.from(champ.children).map(o => document.importNode(o,true)));
        if (vivant.tagName === 'SELECT' && vivant.multiple) Array.from(vivant.options).forEach((o,i) => { o.selected = !!(champ.options[i] && champ.options[i].selected); });
        else vivant.value = champ.value;
        vivant.checked = champ.checked; vivant.required = champ.required; vivant.disabled = champ.disabled;
      }
    });
    form.querySelectorAll('[data-nav-confirmation-ajoutee], [data-carte-confirmation]').forEach(n => n.remove());
    blocs.forEach(bloc => {

      const copie = document.importNode(bloc, true); copie.dataset.navConfirmationAjoutee = '1'; form.prepend(copie);
    });
    form.dispatchEvent(new CustomEvent('carte:saisie-resynchronisee', {bubbles:true}));
  }
  async function transmettre(form, submitter) {
    const suivi = suivre(form);
    if (suivi.pending || suivi.uncertain || suivi.done) return;
    const url = locale(submitter && submitter.getAttribute('formaction') || form.getAttribute('action') || document.baseURI);
    if (!url) return;
    const methode = (submitter && submitter.getAttribute('formmethod') || form.method || 'get').toUpperCase();
    const enctype = submitter && submitter.getAttribute('formenctype') || form.enctype || 'application/x-www-form-urlencoded';
    const id = form.dataset.navFormulaire || form.dataset.carteFormulaire || form.id || location.pathname + ':' + Array.from(document.forms).indexOf(form);
    const requete = globalThis.crypto && crypto.randomUUID ? crypto.randomUUID() : Date.now() + '-' + Math.random();
    const donnees = new FormData(form, submitter || undefined);
    const signatureEnvoyee = signature(form), fichiersEnvoyes = fichiers(form);
    const voisinsEnvoyes = new Map(Array.from(suivis).filter(([f]) => f !== form && f.isConnected).map(([f]) => [f, {signature: signature(f), fichiers: fichiers(f)}]));
    donnees.set('nav_formulaire', id);
    const headers = {'X-Navigation-Unifiee':'1','X-Nav-Requete':requete,'X-Nav-Formulaire':id};
    let body = donnees;
    if (enctype === 'application/x-www-form-urlencoded') body = new URLSearchParams(Array.from(donnees, ([k,v]) => [k, typeof v === 'string' ? v : v.name]));
    else if (enctype === 'text/plain') { body = Array.from(donnees, ([k,v]) => k + '=' + (typeof v === 'string' ? v : v.name)).join('\r\n') + '\r\n'; headers['Content-Type'] = 'text/plain'; }
    suivi.pending = true; controles(form, true);
    try {
      const response = await fetch(url.href, {method:methode,body,headers,credentials:'same-origin',redirect:'follow'});
      const resultat = await response.json();

      const valide = resultat && resultat.navigation_unifiee === 1 && resultat.formulaire === id && resultat.requete === requete && resultat.action === decodeURIComponent(url.pathname) && resultat.methode === methode;
      if (!valide) throw new Error('La réponse ne permet pas de confirmer cet enregistrement.');
      const courants = fichiers(form);
      const changeDepuisEnvoi = signature(form) !== signatureEnvoyee || courants.length !== fichiersEnvoyes.length || courants.some((f,i) => f !== fichiersEnvoyes[i]);
      const voisinChange = Array.from(suivis).some(([f,s]) => {
        if (f === form || !f.isConnected) return false;
        const avant = voisinsEnvoyes.get(f), apres = fichiers(f);
        return avant ? signature(f) !== avant.signature || apres.length !== avant.fichiers.length || apres.some((piece,i) => piece !== avant.fichiers[i]) : modifie(f,s);
      });
      const destination = resultat.destination ? locale(resultat.destination) : null;
      if (resultat.etat === 'succes' && response.status === 200 && destination) {
        if (changeDepuisEnvoi || voisinChange) {
          suivi.pending = false; suivi.done = true; suivi.force = changeDepuisEnvoi;
          if (!changeDepuisEnvoi) { suivi.initial = signature(form); suivi.files = fichiers(form); }
          message(form, 'succes', [...(Array.isArray(resultat.messages) ? resultat.messages : []), 'Les valeurs envoyées ont été enregistrées. Vos modifications plus récentes restent ici ; consultez le dossier avant une nouvelle modification.'], destination.href);
          return;
        }
        suivi.pending = false; suivi.force = false; suivi.initial = signature(form); suivi.files = fichiers(form); sortieConfirmee = true;

        if (destination.hash && location.href && destination.href.split('#')[0] === location.href.split('#')[0]) {
          history.replaceState(null, '', destination.href); location.reload(); return;
        }
        location.assign(destination.href); return;
      }
      if ((resultat.etat === 'refus' && response.status === 422) || (resultat.etat === 'confirmation' && response.status === 200)) {
        if (changeDepuisEnvoi) {
          suivi.pending = false; suivi.force = true; controles(form, false);
          message(form, 'refus', ['La saisie a changé pendant la vérification. Vos dernières valeurs sont conservées ; soumettez-les pour les vérifier.']);
          return;
        }
        patchConfirmation(form, resultat.formulaire_html, id, url);
        suivi.pending = false; suivi.force = true; controles(form, false);
        message(form, resultat.etat, resultat.messages); return;
      }
      if (resultat.etat !== 'a_verifier' || response.status !== 500) throw new Error('La réponse reçue doit être vérifiée.');
      suivi.pending = false; suivi.uncertain = true;
      message(form, 'a_verifier', resultat.messages, destination && destination.href);
    } catch (erreur) {
      suivi.pending = false; suivi.uncertain = true;
      message(form, 'a_verifier', ['Une modification a pu être enregistrée. Consultez le dossier avant une nouvelle saisie.']);
    }
  }
  function voisinModifie(form) { return Array.from(suivis).some(([f,s]) => f !== form && f.isConnected && (s.pending || modifie(f,s))); }

  document.addEventListener('submit', function (event) {
    const form = event.target;
    if (form.dataset.navAlerte) form.dataset.navPerte = voisinModifie(form) ? form.dataset.navAlerte + '\n' : '';
  }, true);
  document.addEventListener('submit', function (event) {
    const form = event.target, bouton = event.submitter;

    if (form.matches('form[data-nav-voisin]:not([data-nav-formulaire])') && !event.defaultPrevented) {
      if (voisinModifie(form) && !window.confirm(form.dataset.navVoisin)) { event.preventDefault(); return; }
      sortieConfirmee = true; return;
    }
    if (!form.matches('form[data-nav-formulaire]') || event.defaultPrevented) return;
    const methode = (bouton && bouton.getAttribute('formmethod') || form.method || 'get').toUpperCase();
    const target = bouton && bouton.getAttribute('formtarget') || form.target;
    const url = locale(bouton && bouton.getAttribute('formaction') || form.getAttribute('action') || document.baseURI);
    if (methode !== 'POST' || target && target !== '_self' || !url) return;
    const suivi = suivre(form);
    if (suivi.pending || suivi.uncertain || suivi.done || Array.from(suivis.values()).some(s => s.pending)) { event.preventDefault(); return; }
    const voisins = Array.from(suivis).some(([f,s]) => f !== form && f.isConnected && modifie(f,s));
    if (voisins && !window.confirm('D’autres saisies ne sont pas enregistrées. Continuer cet enregistrement et quitter la page ?')) { event.preventDefault(); return; }

    const original = event.preventDefault.bind(event); let annuleMetier = false;
    event.preventDefault = function () { annuleMetier = true; original(); };
    original();
    queueMicrotask(function () { event.preventDefault = original; if (!annuleMetier) transmettre(form,bouton); });
  });
  document.addEventListener('click', function (event) {
    const lien = event.target.closest('a[href]');
    if (!lien || event.defaultPrevented || event.button > 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || lien.target === '_blank' || lien.hasAttribute('download') || lien.getAttribute('href').startsWith('#')) return;
    initialiser();
    if (Array.from(suivis.values()).some(s => s.pending)) { event.preventDefault(); event.stopImmediatePropagation(); return; }
    if (Array.from(suivis).some(([f,s]) => f.isConnected && modifie(f,s))) {
      if (!window.confirm('Quitter cette saisie ? Les informations non enregistrées seront abandonnées.')) { event.preventDefault(); event.stopImmediatePropagation(); return; }
      sortieConfirmee = true;
    }
  }, true);
  window.addEventListener('beforeunload', function (event) {
    if (!sortieConfirmee && Array.from(suivis).some(([f,s]) => f.isConnected && (s.pending || modifie(f,s)))) { event.preventDefault(); event.returnValue = ''; }
  });

  const modeles = document.getElementById('navigation-liens-modeles');
  if (modeles && modeles.content) {
    const liensModeles = Array.from(modeles.content.querySelectorAll('a[data-un-lien]'));
    let favoris;
    try { favoris = JSON.parse(localStorage.getItem('navFavs')); } catch (_) {}
    if (!Array.isArray(favoris)) favoris = ['locataires','flux','quittances','revision'];
    function afficherFavoris() {
      const nav = document.getElementById('un-favoris-liens'); if (!nav) return;
      nav.replaceChildren();
      favoris.forEach(id => { const modele = liensModeles.find(m => m.dataset.unLien === id); if (!modele) return; const a=modele.cloneNode(true);a.removeAttribute('title');nav.appendChild(a); });
      if (!nav.childElementCount) nav.textContent='Ajoutez des favoris depuis les espaces.';
      document.querySelectorAll('[data-un-favori]').forEach(b => { const present=favoris.includes(b.dataset.unFavori);b.textContent=present?'★':'☆';b.setAttribute('aria-pressed',String(present)); });
    }
    window.navToggleFav = function (id,event) { if(event){event.preventDefault();event.stopPropagation();} favoris=favoris.includes(id)?favoris.filter(f=>f!==id):favoris.concat(id);try{localStorage.setItem('navFavs',JSON.stringify(favoris));}catch(_){}afficherFavoris(); };
    document.querySelectorAll('[data-un-favori]').forEach(b=>b.addEventListener('click',e=>window.navToggleFav(b.dataset.unFavori,e)));
    afficherFavoris();
  }
})();
