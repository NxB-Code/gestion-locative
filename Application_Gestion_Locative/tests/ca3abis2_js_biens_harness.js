'use strict';

const fs = require('fs');
const vm = require('vm');

class ClassList {
  constructor(el) { this.el = el; this.s = new Set(String(el.attrs.class || '').split(/\s+/).filter(Boolean)); }
  add(...c) { c.forEach(x => this.s.add(x)); this.el.attrs.class = [...this.s].join(' '); }
  remove(...c) { c.forEach(x => this.s.delete(x)); this.el.attrs.class = [...this.s].join(' '); }
  contains(c) { return this.s.has(c); }
  toggle(c, force) { const f = force === undefined ? !this.s.has(c) : !!force; if (f) this.add(c); else this.remove(c); return f; }
}

class El {
  constructor(tag, attrs) {
    this.tag = tag; this.attrs = Object.assign({}, attrs || {});
    this.children = []; this.parentNode = null; this.style = {}; this.dataset = Object.assign({}, this.attrs.dataset || {});
    this.listeners = {}; this._text = ''; this.disabled = !!this.attrs.disabled; this.hidden = false;
    this.id = this.attrs.id || ''; this.name = this.attrs.name || ''; this.type = this.attrs.type || ''; this.checked = false;
    this.className = ''; this._selected = !!this.attrs.selected; this._value = this.attrs.value;
    this.form = { addEventListener() {}, removeEventListener() {} };
    this.classList = new ClassList(this);
  }
  get textContent() { return this._text; }
  set textContent(t) { this._text = String(t); }
  get text() { return this._text; }
  set innerHTML(v) { if (v === '') { this.children.forEach(c => { c.parentNode = null; }); this.children = []; } else { this._html = String(v); } }
  get innerHTML() { return this._html || ''; }
  get options() { return this.children.filter(c => c.tag === 'option'); }
  get nextElementSibling() {
    if (!this.parentNode) return null;
    const i = this.parentNode.children.indexOf(this);
    return this.parentNode.children[i + 1] || null;
  }
  get selectedIndex() {
    const o = this.options;
    const i = o.findIndex(x => x._selected);
    if (i >= 0) return i;
    return o.findIndex(x => !x.disabled);
  }
  set selectedIndex(i) { this.options.forEach((o, k) => { o._selected = (k === i); }); }
  get value() {
    if (this.tag === 'select') { const o = this.options[this.selectedIndex]; return o ? o.value : ''; }
    if (this.tag === 'option') return this._value !== undefined ? this._value : this._text;
    return this._value === undefined ? '' : this._value;
  }
  set value(v) {
    if (this.tag === 'select') {
      const o = this.options; const i = o.findIndex(x => x.value === String(v));
      o.forEach((x, k) => { x._selected = (k === i); });
      return;
    }
    this._value = String(v);
  }
  get selected() { return this._selected; }
  set selected(v) { this._selected = !!v; }
  add(opt, index) { opt.parentNode = this; if (index === undefined || index === null) this.children.push(opt); else this.children.splice(index, 0, opt); }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  insertBefore(n, ref) {
    n.parentNode = this;
    const i = ref ? this.children.indexOf(ref) : -1;
    if (i < 0) this.children.push(n); else this.children.splice(i, 0, n);
    return n;
  }
  insertAdjacentElement(pos, n) { if (pos === 'afterend' && this.parentNode) { const i = this.parentNode.children.indexOf(this); n.parentNode = this.parentNode; this.parentNode.children.splice(i + 1, 0, n); } return n; }
  remove() { if (this.parentNode) { this.parentNode.children = this.parentNode.children.filter(c => c !== this); this.parentNode = null; } }
  getAttribute(n) { if (n === 'data-regime') return this.dataset.regime !== undefined ? this.dataset.regime : null; return this.attrs[n] === undefined ? null : this.attrs[n]; }
  setAttribute(n, v) { this.attrs[n] = v; }
  removeAttribute(n) { delete this.attrs[n]; }
  addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); }
  removeEventListener() {}
  dispatch(t) { (this.listeners[t] || []).forEach(fn => fn.call(this, { target: this, currentTarget: this, type: t })); }
  closest() { return { style: {} }; }
  matches(sel) {
    return sel.split(',').map(s => s.trim()).some(s => {
      if (s.startsWith('.')) return this.classList.contains(s.slice(1));
      if (s.startsWith('#')) return this.id === s.slice(1);
      const m = s.match(/^([a-z]*)\[name="([^"]+)"\]$/);
      if (m) return (!m[1] || this.tag === m[1]) && this.name === m[2];
      return this.tag === s;
    });
  }
  all() { const r = []; (function walk(n) { n.children.forEach(c => { r.push(c); walk(c); }); })(this); return r; }
  querySelectorAll(sel) { return this.all().filter(e => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

function envoye(sel) {
  const o = sel.options[sel.selectedIndex];
  return (!o || o.disabled) ? null : o.value;
}

function construire(fixture) {
  const racine = new El('body', {});
  const reg = {};
  function ajouter(parent, d) {
    const e = new El(d.tag, Object.assign({ id: d.id, name: d.name, class: d.class }, d.attrs || {}));
    if (d.dataset) e.dataset = Object.assign({}, d.dataset);
    if (d.text !== undefined) e.textContent = d.text;
    if (d.display) e.style.display = d.display;
    parent.appendChild(e);
    if (d.id) reg[d.id] = e;
    (d.options || []).forEach(o => {
      const op = new El('option', { value: o.value, selected: o.selected, disabled: o.disabled, dataset: o.dataset });
      op.textContent = o.text !== undefined ? o.text : o.value;
      if (o.dataset) op.dataset = Object.assign({}, o.dataset);
      op._value = o.value;
      e.add(op);
    });
    (d.children || []).forEach(c => ajouter(e, c));
    return e;
  }
  (fixture.elements || []).forEach(d => ajouter(racine, d));
  return { racine, reg };
}

function etat(el) {
  return { envoye: envoye(el), options: el.options.map(o => ({ v: o.value, t: o.textContent, d: !!o.disabled, s: !!o._selected })) };
}

function lancer(sc) {
  const { racine, reg } = construire(sc.fixture);
  const auto = {};
  const doc = {
    listeners: {},
    getElementById(id) { return reg[id] || auto[id] || (auto[id] = new El('div', { id })); },
    querySelector(sel) { return racine.querySelector(sel); },
    querySelectorAll(sel) { return racine.querySelectorAll(sel); },
    createElement(tag) { return new El(tag, {}); },
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
    fire(t) { (this.listeners[t] || []).forEach(fn => fn.call(doc, { type: t })); },
  };
  const win = { setTimeout() {}, verifierZoneTendueCP() {} };
  const ctx = vm.createContext({
    document: doc, window: win, console, setTimeout() {}, Option: function (t, v) { const o = new El('option', { value: v }); o.textContent = t; o._value = v; return o; },
    plafondDG() { return 1; }, calcDG() {}, bootstrap: undefined,
  });
  sc.scripts.forEach(src => vm.runInContext(src, ctx));
  const sortie = { etapes: {} };
  const observer = nom => {
    const o = { selects: {}, champs: {}, avertissements: [] };
    (sc.observer || []).forEach(id => { o.selects[id] = etat(reg[id]); });
    (sc.observer_champs || []).forEach(id => {
      const e = reg[id];
      o.champs[id] = { valeur: e.value, masque: e.classList.contains('d-none') || e.style.display === 'none' };
    });
    racine.all().concat(Object.values(auto)).forEach(e => {
      if (e.tag === 'small' && e.textContent) o.avertissements.push(e.textContent);
    });
    sortie.etapes[nom] = o;
  };
  (sc.etapes || []).forEach(et => {
    if (et.js) vm.runInContext(et.js, ctx);
    if (et.fire) doc.fire(et.fire);
    if (et.valeur) reg[et.valeur.id].value = et.valeur.v;
    if (et.dispatch) reg[et.dispatch.id].dispatch(et.dispatch.type);
    observer(et.nom);
  });
  return sortie;
}

const entree = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const resultat = {};
Object.keys(entree).forEach(nom => { resultat[nom] = lancer(entree[nom]); });
process.stdout.write(JSON.stringify(resultat));
