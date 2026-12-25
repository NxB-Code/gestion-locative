'use strict';

const fs = require('fs');
const vm = require('vm');

const VOID = new Set(['input', 'br', 'img', 'hr', 'meta', 'link', 'source', 'area', 'base', 'col', 'embed', 'wbr']);
const BRUT = new Set(['script', 'style', 'textarea']);

function desechapper(s) {
  return String(s).replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
}

class ClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set(String(this.el.attrs['class'] || '').split(/\s+/).filter(Boolean)); }
  _ecrire(s) { this.el.attrs['class'] = [...s].join(' '); }
  add(...c) { const s = this._set(); c.forEach(x => s.add(x)); this._ecrire(s); }
  remove(...c) { const s = this._set(); c.forEach(x => s.delete(x)); this._ecrire(s); }
  contains(c) { return this._set().has(c); }
  toggle(c, force) { const f = force === undefined ? !this.contains(c) : !!force; if (f) this.add(c); else this.remove(c); return f; }
}

class El {
  constructor(tag, attrs) {
    this.tag = tag; this.attrs = Object.assign({}, attrs || {});
    this.children = []; this.parentNode = null; this.style = {}; this.dataset = {};
    this.listeners = {}; this._text = ''; this.classList = new ClassList(this);
    this.disabled = 'disabled' in this.attrs; this.checked = 'checked' in this.attrs;
    this._value = this.attrs.value; this._selected = 'selected' in this.attrs;
  }
  get id() { return this.attrs.id || ''; }
  get name() { return this.attrs.name || ''; }
  get type() { return this.attrs.type || ''; }
  get className() { return this.attrs['class'] || ''; }
  set className(v) { this.attrs['class'] = String(v); }
  set title(v) { this.attrs.title = String(v); }
  get title() { return this.attrs.title || ''; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set textContent(t) { this._text = String(t); this.children = []; }
  get firstChild() { return this.children[0] || null; }
  get lastElementChild() { return this.children[this.children.length - 1] || null; }
  get options() { return this.children.filter(c => c.tag === 'option'); }
  get form() { let n = this.parentNode; while (n && n.tag !== 'form') n = n.parentNode; return n; }
  set innerHTML(v) {
    this.children.forEach(c => { c.parentNode = null; }); this.children = []; this._html = String(v);
    analyser(String(v), this);
  }
  get innerHTML() { return this._html || ''; }
  get selectedIndex() {
    const o = this.options; const i = o.findIndex(x => x._selected);
    return i >= 0 ? i : (o.length ? 0 : -1);
  }
  get value() {
    if (this.tag === 'select') { const o = this.options[this.selectedIndex]; return o ? o.value : ''; }
    if (this.tag === 'option') return this._value !== undefined ? this._value : this.textContent;
    if (this.tag === 'textarea') return this._value !== undefined ? this._value : this._text;
    return this._value === undefined ? '' : this._value;
  }
  set value(v) {
    if (this.tag === 'select') { const o = this.options; const i = o.findIndex(x => x.value === String(v)); o.forEach((x, k) => { x._selected = (k === i); }); return; }
    this._value = String(v);
  }
  appendChild(c) { if (c.parentNode) c.remove(); c.parentNode = this; this.children.push(c); return c; }
  replaceChildren(...n) { this.children.forEach(c => { c.parentNode = null; }); this.children = []; n.forEach(c => this.appendChild(c)); }
  insertBefore(n, ref) {
    if (n.parentNode) n.remove();
    n.parentNode = this; const i = ref ? this.children.indexOf(ref) : -1;
    if (i < 0) this.children.push(n); else this.children.splice(i, 0, n); return n;
  }
  remove() { if (this.parentNode) { this.parentNode.children = this.parentNode.children.filter(c => c !== this); this.parentNode = null; } }
  getAttribute(n) { return this.attrs[n] === undefined ? null : this.attrs[n]; }
  setAttribute(n, v) { this.attrs[n] = String(v); if (n === 'disabled') this.disabled = true; }
  removeAttribute(n) { delete this.attrs[n]; if (n === 'disabled') this.disabled = false; }
  hasAttribute(n) { return n in this.attrs; }
  addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); }
  removeEventListener() {}
  closest(sel) { let n = this; while (n) { if (n.matches && n.matches(sel)) return n; n = n.parentNode; } return null; }
  matches(sel) { return sel.split(',').some(s => correspond(this, s.trim())); }
  tous() { const r = []; (function marche(n) { n.children.forEach(c => { r.push(c); marche(c); }); })(this); return r; }
  querySelectorAll(sel) { return this.tous().filter(e => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

function compose(sel) {
  const re = /^([a-zA-Z][\w-]*)?((?:\.[\w-]+|#[\w-]+|\[[^\]]+\])*)$/; const m = sel.match(re);
  if (!m) return null;
  const parts = [...m[2].matchAll(/\.([\w-]+)|#([\w-]+)|\[([\w:-]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]*)))?\]/g)];
  return { tag: m[1] || null, tests: parts.map(p => ({ cls: p[1], id: p[2], attr: p[3], val: p[4] !== undefined ? p[4] : (p[5] !== undefined ? p[5] : p[6]) })) };
}
function composeOk(el, c) {
  if (!c) return false;
  if (c.tag && el.tag !== c.tag) return false;
  return c.tests.every(t => {
    if (t.cls) return el.classList.contains(t.cls);
    if (t.id) return el.id === t.id;
    if (t.attr) return t.val === undefined ? (t.attr in el.attrs) : (el.attrs[t.attr] === t.val);
    return true;
  });
}
function correspond(el, sel) {
  const jetons = sel.split(/\s+/).filter(Boolean);
  if (!composeOk(el, compose(jetons[jetons.length - 1]))) return false;
  let n = el.parentNode;
  for (let k = jetons.length - 2; k >= 0; k--) {
    while (n && !(n.tag && composeOk(n, compose(jetons[k])))) n = n.parentNode;
    if (!n) return false; n = n.parentNode;
  }
  return true;
}

function analyser(html, racine) {
  const pile = [racine]; let i = 0;
  while (i < html.length) {
    if (html.startsWith('<!--', i)) { const j = html.indexOf('-->', i + 4); i = j < 0 ? html.length : j + 3; continue; }
    if (html[i] === '<' && html[i + 1] === '!') { const j = html.indexOf('>', i); i = j < 0 ? html.length : j + 1; continue; }
    if (html[i] === '<' && html[i + 1] === '/') {
      const j = html.indexOf('>', i); const tag = html.slice(i + 2, j).trim().toLowerCase();
      for (let k = pile.length - 1; k > 0; k--) if (pile[k].tag === tag) { pile.length = k; break; }
      i = j + 1; continue;
    }
    if (html[i] === '<' && /[a-zA-Z]/.test(html[i + 1] || '')) {
      let j = i + 1; while (j < html.length && /[\w-]/.test(html[j])) j++;
      const tag = html.slice(i + 1, j).toLowerCase(); const attrs = {};
      for (;;) {
        while (j < html.length && /\s/.test(html[j])) j++;
        if (html[j] === '>' ) { j++; break; }
        if (html[j] === '/' && html[j + 1] === '>') { j += 2; break; }
        if (j >= html.length) break;
        let d = j; while (j < html.length && !/[\s=>\/]/.test(html[j])) j++;
        const nom = html.slice(d, j); let val = '';
        while (j < html.length && /\s/.test(html[j])) j++;
        if (html[j] === '=') {
          j++; while (j < html.length && /\s/.test(html[j])) j++;
          if (html[j] === '"' || html[j] === "'") { const q = html[j]; const f = html.indexOf(q, j + 1); val = html.slice(j + 1, f); j = f + 1; }
          else { d = j; while (j < html.length && !/[\s>]/.test(html[j])) j++; val = html.slice(d, j); }
        }
        if (nom) attrs[nom] = desechapper(val);
      }
      const el = new El(tag, attrs); const parent = pile[pile.length - 1]; el.parentNode = parent; parent.children.push(el);
      if (BRUT.has(tag)) {
        const f = html.toLowerCase().indexOf('</' + tag, j); const fin = f < 0 ? html.length : f;
        el._text = html.slice(j, fin); if (tag === 'textarea') el._value = desechapper(el._text);
        const g = html.indexOf('>', fin); i = g < 0 ? html.length : g + 1; continue;
      }
      if (!VOID.has(tag) && html[j - 2] !== '/') pile.push(el);
      i = j; continue;
    }
    const j = html.indexOf('<', i + 1); const fin = j < 0 ? html.length : j;
    const haut = pile[pile.length - 1]; haut._text += desechapper(html.slice(i, fin)); i = fin;
  }
}

function lancer(sc) {
  const racine = new El('body', {}); analyser(sc.html, racine);
  const auto = {};
  const doc = {
    listeners: {},
    getElementById(id) { return racine.tous().find(e => e.id === id) || auto[id] || (auto[id] = new El('div', { id })); },
    querySelector(sel) { return racine.querySelector(sel); },
    querySelectorAll(sel) { return racine.querySelectorAll(sel); },
    createElement(tag) { return new El(tag, {}); },
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
    fire(t, cible) { const erreurs = []; (this.listeners[t] || []).forEach(fn => { try { fn.call(doc, { type: t, target: cible || doc }); } catch (e) { erreurs.push(String(e && e.message || e)); } }); return erreurs; },
  };
  const ctx = vm.createContext({ document: doc, window: {}, console, setTimeout() {}, Option: function () {},
    bootstrap: { Tooltip: function () {}, Modal: function () {}, Collapse: function () {}, Dropdown: function () {} },
    localStorage: { getItem() { return null; }, setItem() {} }, alert() {}, confirm() { return true; }, navigator: {}, FormData: function () {} });
  const erreursScripts = [];
  sc.scripts.forEach((src, k) => { try { vm.runInContext(src, ctx); } catch (e) { erreursScripts.push({ script: k, message: String(e && e.message || e) }); } });
  const lignes = () => doc.getElementById('lignes-container').children.filter(c => c.classList.contains('ligne-ventilation'));
  const releve = () => lignes().map(r => {
    const choix = r.querySelector('select.ligne-nature-fiscale-choix'), cache = r.querySelector('input[name="ligne_nature_fiscale"]');
    const rec = r.querySelector('input[name="ligne_recuperable"]'), case_ = r.querySelector('input.ligne-recuperable-toggle');
    const aide = r.querySelector('.ligne-nature-aide'), titre = r.querySelector('.ligne-nature-libelle');
    return { libelle: (r.querySelector('input[name="ligne_libelle"]') || { value: null }).value, recuperable: rec && rec.value,
      nature_postee: cache && cache.value, nb_champs_nature: r.querySelectorAll('input[name="ligne_nature_fiscale"]').length,
      choix: choix && choix.value, choix_desactive: choix && choix.disabled, choix_sans_name: choix ? !('name' in choix.attrs) : null,
      case_cochee: case_ && case_.checked, aide_cachee: aide && aide.classList.contains('d-none'),
      titre_colonne: titre ? titre.textContent.trim() : null,
      libelle_option_nd: choix && choix.querySelector('option[value="non_deductible"]') ? choix.querySelector('option[value="non_deductible"]').textContent.trim() : null,
      aide_texte: aide ? aide.textContent.trim() : null,
      infobulle: r.querySelector('.ligne-nature-fiscale') ? r.querySelector('.ligne-nature-fiscale').getAttribute('title') : null };
  });
  const sortie = { erreurs_scripts: erreursScripts, erreurs_etapes: {}, etapes: {} };
  const inline = (el, evt) => {
    const code = el.attrs['on' + evt];
    if (!code) return;
    vm.runInContext('(function(){' + code + '\n})', ctx).call(el);
  };
  (sc.etapes || []).forEach(et => {
    let erreurs = [];
    try {
      if (et.op === 'charger') erreurs = doc.fire('DOMContentLoaded');
      else if (et.op === 'select') { const s = lignes()[et.ligne].querySelector('select.ligne-nature-fiscale-choix'); s.value = et.valeur; inline(s, 'change'); }
      else if (et.op === 'cocher') { const c = lignes()[et.ligne].querySelector('input.ligne-recuperable-toggle'); c.checked = !!et.coche; inline(c, 'change'); }
      else if (et.op === 'resync') {
        const source = racine.querySelector('[name="vc02_ventilation_serveur"]');
        source.value = JSON.stringify({ rejouer: true, lignes: et.lignes, locataire: '', annee: '2027' });
        erreurs = doc.fire('carte:saisie-resynchronisee', source.form);
      } else if (et.op === 'libre') vm.runInContext('ajouterPosteLibre()', ctx);
    } catch (e) { erreurs = [String(e && e.message || e)]; }
    sortie.erreurs_etapes[et.nom] = erreurs; sortie.etapes[et.nom] = releve();
  });
  return sortie;
}

const entree = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const resultat = {};
Object.keys(entree).forEach(nom => { resultat[nom] = lancer(entree[nom]); });
process.stdout.write(JSON.stringify(resultat));
