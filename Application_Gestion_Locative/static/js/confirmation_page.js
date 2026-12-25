

(function () {
  'use strict';
  var natif = window.confirm;
  var autorisation = false;
  var action = null;
  var confirme = false;

  function modale() { return document.getElementById('confirmation-page-modale'); }

  function cible(evt) {
    if (evt.type === 'submit') {
      return { form: evt.target, submitter: evt.submitter || null };
    }
    var t = evt.target;
    if (!t || !t.closest) return null;
    var el = t.closest('a, button, input[type=submit], input[type=button], [onclick]');
    return el ? { element: el } : null;
  }

  function rejouer(a) {
    autorisation = true;
    try {
      if (a.form) {
        if (a.form.requestSubmit) a.form.requestSubmit(a.submitter || undefined);
        else a.form.submit();
      } else if (a.element && a.element.isConnected) {
        a.element.click();
      }
    } finally {
      autorisation = false;
    }
  }

  function confirmerPage(message) {
    if (autorisation) return true;
    var evt = window.event;
    var m = modale();
    if (!evt || (evt.type !== 'submit' && evt.type !== 'click') || !m || !window.bootstrap || !bootstrap.Modal) {
      return natif.apply(window, arguments);
    }
    var a = cible(evt);
    if (!a) return natif.apply(window, arguments);
    action = a;
    confirme = false;
    m.querySelector('[data-confirmation-message]').textContent = message == null ? '' : String(message);
    bootstrap.Modal.getOrCreateInstance(m).show();
    return false;
  }

  function init() {
    var m = modale();
    if (!m) return;
    m.querySelector('[data-confirmation-ok]').addEventListener('click', function () {
      var a = action;
      action = null;
      confirme = true;
      bootstrap.Modal.getOrCreateInstance(m).hide();
      if (a) rejouer(a);
    });
    m.addEventListener('shown.bs.modal', function () {
      var annuler = m.querySelector('[data-confirmation-annuler]');
      if (annuler) annuler.focus();
    });
    m.addEventListener('hidden.bs.modal', function () {
      if (!confirme) action = null;
      confirme = false;
    });
  }

  window.confirm = confirmerPage;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
