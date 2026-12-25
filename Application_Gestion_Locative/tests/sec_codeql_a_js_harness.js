'use strict';

const fs = require('fs');
const vm = require('vm');

const [, , cheminScript, cheminCandidats, modeDemande] = process.argv;

const MODE_FONCTION = modeDemande === 'fonction';
let sortiesFonction = null;
const source = fs.readFileSync(cheminScript, 'utf8');
const candidats = JSON.parse(fs.readFileSync(cheminCandidats, 'utf8'));

function echapper(texte) {
  return String(texte).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function creerElement(id) {
  const base = {
    id: id || '',
    value: '',
    disabled: false,
    style: {},
    dataset: {},
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    _texte: '',
    _html: '',
    appendChild(enfant) { return enfant; },
    addEventListener() {},
    setAttribute() {},
    getAttribute() { return null; },
  };
  Object.defineProperty(base, 'textContent', {
    enumerable: true,
    get() { return this._texte; },
    set(valeur) { this._texte = valeur == null ? '' : String(valeur); this._html = null; },
  });
  Object.defineProperty(base, 'innerHTML', {
    enumerable: true,
    get() { return this._html === null ? echapper(this._texte) : this._html; },
    set(valeur) { this._html = valeur == null ? '' : String(valeur); },
  });
  return new Proxy(base, {
    get(cible, nom) {
      if (nom in cible) return cible[nom];
      if (typeof nom === 'symbol' || nom === 'then') return undefined;
      return function () { return creerElement(''); };
    },
    set(cible, nom, valeur) { cible[nom] = valeur; return true; },
  });
}

const elements = {};
const document = {
  baseURI: 'http://localhost/',
  getElementById(id) { if (!elements[id]) elements[id] = creerElement(id); return elements[id]; },
  querySelector(selecteur) { const element = creerElement(''); if (process.env.JETON_CSRF_FICTIF !== undefined && String(selecteur).includes('csrf_token')) { element.value = process.env.JETON_CSRF_FICTIF; } return element; },
  querySelectorAll() { return []; },
  createElement(balise) { return creerElement(balise); },
  addEventListener() {},
};

const contexte = vm.createContext({
  document,
  window: {},
  console,
  URL,
  X: '',
  fetch() {
    return Promise.resolve({ ok: true, json() { return Promise.resolve({ candidats }); } });
  },
});

try {
  vm.runInContext(source, contexte, { filename: 'regularisation_rapprochement.script.js' });
  if (MODE_FONCTION) {

    sortiesFonction = candidats.entrees.map((entree) => String(contexte[candidats.nom](entree)));
  } else {
    contexte.proposerAuto();
  }
} catch (erreur) {
  process.stdout.write(JSON.stringify({ erreur: String(erreur && erreur.stack || erreur) }));
  process.exit(3);
}

setTimeout(() => {
  if (MODE_FONCTION) {
    process.stdout.write(JSON.stringify({ sorties: sortiesFonction }));
    return;
  }
  const conteneur = elements['candidats-container'];
  process.stdout.write(JSON.stringify({
    html: conteneur ? String(conteneur.innerHTML) : null,
    statut: elements['proposer-status'] ? String(elements['proposer-status'].textContent) : null,
  }));
}, 80);
