'use strict';

const fs = require('fs');
const vm = require('vm');

const cas = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));

function creerElement(balise) {
  const element = {
    tagName: String(balise || '').toUpperCase(),
    children: [],
    style: {},
    className: '',
    textContent: '',
    title: '',
    parentNode: { insertBefore() {} },
    dataset: {},
    classList: { add(nom) { element.className = (element.className ? element.className + ' ' : '') + nom; }, remove() {} },
    appendChild(enfant) { this.children.push(enfant); return enfant; },
    prepend() {},
    insertBefore() {},
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    contains() { return false; },
    focus() {},
    querySelectorAll() { return []; },

    cloneNode() {
      const copie = creerElement(this.tagName);
      copie.textContent = this.textContent;
      copie.title = this.title;
      copie.dataset = Object.assign({}, this.dataset);
      if (Object.prototype.hasOwnProperty.call(this, 'href')) copie.href = this.href;
      crees.push(copie);
      return copie;
    },
  };
  return element;
}

function creerModeles(modeles) {
  const elements = modeles.map((m) => {
    const a = creerElement('a');
    a.textContent = m.libelle || '';
    if (m.href !== undefined) a.href = m.href;
    if (m.fonctions !== undefined) { a.dataset = { unGroupe: m.groupe, unFonctions: m.fonctions }; }
    else { a.dataset = { unGroupe: m.groupe, unLien: m.lien }; }
    return a;
  });
  return {
    content: {
      querySelectorAll(selecteur) {
        if (selecteur.indexOf('data-un-fonctions') !== -1) return elements.filter((e) => e.dataset.unFonctions !== undefined);
        if (selecteur.indexOf('data-un-lien') !== -1) return elements.filter((e) => e.dataset.unLien !== undefined);
        return elements;
      },
    },
  };
}

const crees = [];
const assignations = [];
const remplacements = [];

const document = {
  documentElement: creerElement('html'),
  getElementById(id) {
    if (id === 'navigation-liens-modeles') return cas.modeles ? creerModeles(cas.modeles) : null;
    if (cas.elements && cas.elements[id]) return { textContent: cas.elements[id] };
    return cas.valeur === undefined ? null : { value: cas.valeur };
  },
  querySelector(selecteur) {
    if (selecteur === '.un-espaces') return cas.barre ? barre : null;
    if (selecteur === '.un-vue-ensemble') return creerElement('div');
    return null;
  },
  createElement(balise) { const element = creerElement(balise); crees.push(element); return element; },
};

const onglet = creerElement('a');
onglet.textContent = cas.titre_onglet || '';
const barre = creerElement('nav');
barre.querySelectorAll = function () { return [onglet]; };

const contexte = vm.createContext({
  document,
  window: { location: { assign(adresse) { assignations.push(adresse); }, reload() {} } },
  location: {
    hash: cas.hash || '',
    href: 'http://localhost/page',
    origin: 'http://localhost',
    pathname: cas.pathname || '/page',
    replace(adresse) { remplacements.push(adresse); },
  },
  localStorage: { getItem() { return null; }, setItem() {} },
  URL,
  URLSearchParams,
  console,
});

try {
  if (cas.tete) vm.runInContext(cas.tete, contexte, { filename: 'base.tete.js' });
  if (cas.scenario === 'adresse') {
    const sorties = cas.entrees.map((entree) => contexte.adresseLocaleSure(entree));
    process.stdout.write(JSON.stringify({ sorties }));
  } else if (cas.scenario === 'fiche') {
    cas.entrees.forEach((entree) => contexte.naviguerDepuisFiche(entree));
    process.stdout.write(JSON.stringify({ assignations }));
  } else if (cas.scenario === 'attribut') {

    contexte.alert = function () {};
    contexte.__ceci = { value: cas.valeur };
    vm.runInContext('(function () { ' + cas.code + ' }).call(__ceci);', contexte, { filename: 'attribut.js' });
    process.stdout.write(JSON.stringify({ assignations }));
  } else if (cas.scenario === 'menus') {
    vm.runInContext(cas.script, contexte, { filename: 'menus_espaces.js' });
    const liens = {};
    crees.filter((element) => element.tagName === 'A').forEach((element) => {
      liens[element.textContent] = Object.prototype.hasOwnProperty.call(element, 'href') ? element.href : null;
    });
    process.stdout.write(JSON.stringify({ liens }));
  } else if (cas.scenario === 'vue') {
    vm.runInContext(cas.script, contexte, { filename: 'vue_ensemble_unifiee.js' });
    process.stdout.write(JSON.stringify({ remplacements }));
  } else {
    throw new Error('scenario inconnu : ' + cas.scenario);
  }
} catch (erreur) {
  process.stdout.write(JSON.stringify({ erreur: String((erreur && erreur.stack) || erreur) }));
  process.exit(3);
}
