'use strict';

const fs = require('fs');
const vm = require('vm');

const VOIDS = new Set(['input', 'br', 'img', 'hr', 'meta', 'link']);

function camel(n) { return n.replace(/-([a-z])/g, (_, c) => c.toUpperCase()); }

class ClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set(String(this.el.attrs['class'] || '').split(/\s+/).filter(Boolean)); }
  add(...c) { const s = this._set(); c.forEach(x => s.add(x)); this.el.attrs['class'] = [...s].join(' '); }
  remove(...c) { const s = this._set(); c.forEach(x => s.delete(x)); this.el.attrs['class'] = [...s].join(' '); }
  contains(c) { return this._set().has(c); }
}

class Ev {
  constructor(type, opts) { this.type = type; this.bubbles = !!(opts && opts.bubbles); this.defaultPrevented = false; this.target = null; this.currentTarget = null; }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() {}
}

class El {
  constructor(tag, attrs) {
    this.tag = tag.toLowerCase(); this.tagName = tag.toUpperCase();
    this.attrs = Object.assign({}, attrs || {});
    this.children = []; this.parentNode = null; this.style = {}; this.listeners = {};
    this._text = ''; this._html = '';
    this.classList = new ClassList(this);
    this._valeur = this.attrs.value !== undefined ? this.attrs.value : null;
    this._checked = ('checked' in this.attrs);
    this._selected = ('selected' in this.attrs);
    this.defaultSelected = ('selected' in this.attrs);
    if (this.attrs.style) {
      this.attrs.style.split(';').forEach(p => { const i = p.indexOf(':'); if (i > 0) this.style[camel(p.slice(0, i).trim())] = p.slice(i + 1).trim(); });
    }
  }
  get dataset() {
    const d = {};
    Object.keys(this.attrs).forEach(k => { if (k.startsWith('data-')) d[camel(k.slice(5))] = this.attrs[k]; });
    return d;
  }
  get id() { return this.attrs.id || ''; }
  set id(v) { this.attrs.id = String(v); }
  get name() { return this.attrs.name || ''; }
  get type() { return (this.attrs.type || (this.tag === 'input' ? 'text' : '')).toLowerCase(); }
  get disabled() { return 'disabled' in this.attrs; }
  get parentElement() { return this.parentNode; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set textContent(t) { this._text = String(t); this.children = []; }
  get innerHTML() { return this._html; }
  set innerHTML(v) { this._html = String(v); }
  get options() { return this.all().filter(e => e.tag === 'option'); }
  get defaultValue() { return this.attrs.value !== undefined ? this.attrs.value : (this.tag === 'textarea' ? this.textContent : ''); }
  get selectedIndex() {
    const o = this.options; const i = o.findIndex(x => x._selected);
    return i >= 0 ? i : (o.length ? 0 : -1);
  }
  get value() {
    if (this.tag === 'select') { const o = this.options[this.selectedIndex]; return o ? o.value : ''; }
    if (this.tag === 'option') return this.attrs.value !== undefined ? this.attrs.value : this.textContent.trim();
    if (this.tag === 'textarea') return this._valeur !== null ? this._valeur : this.textContent;
    return this._valeur !== null ? this._valeur : (this.type === 'checkbox' || this.type === 'radio' ? 'on' : '');
  }
  set value(v) {
    if (this.tag === 'select') {
      const opts = this.options; const i = opts.findIndex(x => x.value === String(v));
      opts.forEach((x, k) => { x._selected = (k === i); });
      return;
    }
    this._valeur = String(v);
  }
  get checked() { return this._checked; }
  set checked(v) { this._checked = !!v; }
  get selected() { return this._selected; }
  set selected(v) { this._selected = !!v; }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  all() { const r = []; (function walk(n) { n.children.forEach(c => { r.push(c); walk(c); }); })(this); return r; }
  getAttribute(n) { return this.attrs[n] === undefined ? null : this.attrs[n]; }
  setAttribute(n, v) { this.attrs[n] = String(v); }
  removeAttribute(n) { delete this.attrs[n]; }
  addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); }
  removeEventListener() {}
  dispatchEvent(ev) {
    ev.target = this; ev.currentTarget = this;
    (this.listeners[ev.type] || []).forEach(fn => fn.call(this, ev));
    return !ev.defaultPrevented;
  }
  scrollIntoView() {}
  closest(sel) {
    let n = this;
    while (n) { if (n.matches && n.matches(sel)) return n; n = n.parentNode; }
    return null;
  }
  matches(sel) { return etape(this, parseEtape(sel)); }
  querySelectorAll(sel) { return interroger(this, sel); }
  querySelector(sel) { return interroger(this, sel)[0] || null; }
}

function dejoindre(s) { return s.replace(/\\(.)/g, '$1'); }

function parseEtape(s) {
  const e = { tag: null, id: null, classes: [], attrs: [], checked: false };
  let m = s.match(/^([a-zA-Z][a-zA-Z0-9]*)/);
  if (m) { e.tag = m[1].toLowerCase(); s = s.slice(m[0].length); }
  while (s.length) {
    if ((m = s.match(/^#((?:\\.|[^.\[:#\\])+)/))) { e.id = dejoindre(m[1]); }
    else if ((m = s.match(/^\.((?:\\.|[^.\[:#\\])+)/))) { e.classes.push(dejoindre(m[1])); }
    else if ((m = s.match(/^\[([a-zA-Z0-9_-]+)(?:="((?:\\.|[^"\\])*)")?\]/))) { e.attrs.push([m[1], m[2] === undefined ? null : dejoindre(m[2])]); }
    else if ((m = s.match(/^:checked/))) { e.checked = true; }
    else throw new Error('selecteur non gere : ' + s);
    s = s.slice(m[0].length);
  }
  return e;
}

function etape(el, e) {
  if (e.tag && el.tag !== e.tag) return false;
  if (e.id !== null && el.id !== e.id) return false;
  if (!e.classes.every(c => el.classList.contains(c))) return false;
  if (!e.attrs.every(([n, v]) => (v === null ? (n in el.attrs) : el.attrs[n] === v))) return false;
  if (e.checked && !(el._checked && (el.type === 'checkbox' || el.type === 'radio'))) return false;
  return true;
}

function decouper(sel) {
  const parts = []; let cur = ''; let q = false; let b = 0;
  for (let i = 0; i < sel.length; i++) {
    const c = sel[i];
    if (c === '\\') { cur += c + sel[++i]; continue; }
    if (c === '"') q = !q;
    if (!q && c === '[') b++;
    if (!q && c === ']') b--;
    if (!q && b === 0 && c === ' ') { if (cur) parts.push(cur); cur = ''; continue; }
    cur += c;
  }
  if (cur) parts.push(cur);
  return parts;
}

function interroger(racine, sel) {
  return sel.split(',').map(s => s.trim()).filter(Boolean).reduce((acc, s) => {
    const etapes = decouper(s).map(parseEtape);
    racine.all().forEach(el => {
      if (!etape(el, etapes[etapes.length - 1])) return;
      let n = el.parentNode; let k = etapes.length - 2;
      while (k >= 0 && n) { if (n.matches && etape(n, etapes[k])) k--; n = n.parentNode; }
      if (k < 0 && acc.indexOf(el) < 0) acc.push(el);
    });
    return acc;
  }, []);
}

function construire(noeud, parent) {
  const e = new El(noeud.t, noeud.a || {});
  if (noeud.x) e._text = noeud.x;
  if (parent) parent.appendChild(e);
  (noeud.c || []).forEach(c => construire(c, e));
  return e;
}

function lancer(sc) {
  const racine = new El('html', {});
  const body = construire(sc.arbre, racine);
  const head = new El('head', {});
  const doc = {
    readyState: 'complete', head, listeners: {},
    getElementById(id) { return racine.querySelector('#' + id.replace(/([^a-zA-Z0-9_-])/g, '\\$1')); },
    querySelector(s) { return racine.querySelector(s); },
    querySelectorAll(s) { return racine.querySelectorAll(s); },
    createElement(t) { return new El(t, {}); },
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
  };
  const ctx = vm.createContext({
    document: doc, window: {}, console, Event: Ev, setTimeout() {}, fetch() { throw new Error('fetch interdit'); },
    CSS: { escape: v => String(v).replace(/([^a-zA-Z0-9_-])/g, '\\$1') }, bootstrap: undefined, alert() {},
  });
  vm.runInContext(sc.script, ctx);
  const sortie = { etapes: {} };
  const observer = nom => {
    const o = {};
    (sc.observer || []).forEach(sel => {
      o[sel] = racine.querySelectorAll(sel).map(e => ({
        valeur: e.value, texte: e.textContent, coche: e.checked, display: e.style.display === undefined ? '' : e.style.display,
        auto: e.attrs['data-auto-filled'] || null,
        parent_display: e.parentNode && e.parentNode.style ? (e.parentNode.style.display || '') : '',
      }));
    });
    o.__erreurs = (racine.querySelector('#zoneErreursClient') || { innerHTML: '' }).innerHTML;
    sortie.etapes[nom] = o;
  };
  (sc.etapes || []).forEach(et => {
    let ev = null;
    if (et.regler) { const e = racine.querySelector(et.regler.sel); e.value = et.regler.valeur; }
    if (et.cocher) { const e = racine.querySelector(et.cocher.sel); e.checked = et.cocher.etat; }
    if (et.evenement) {
      const e = racine.querySelector(et.evenement.sel);
      if (!e) throw new Error('element introuvable : ' + et.evenement.sel);
      ev = new Ev(et.evenement.type, { bubbles: true });
      e.dispatchEvent(ev);
    }
    observer(et.nom);
    if (ev) sortie.etapes[et.nom].__defaut_empeche = ev.defaultPrevented;
  });
  return sortie;
}

const entree = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const resultat = {};
Object.keys(entree).forEach(nom => { resultat[nom] = lancer(entree[nom]); });
process.stdout.write(JSON.stringify(resultat));
