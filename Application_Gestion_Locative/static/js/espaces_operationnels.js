(function () {
  'use strict';
  const choix = document.querySelector('[data-eo-theme]');
  const root = document.documentElement;
  if (!choix) return;
  function synchroniser() { choix.value = root.dataset.theme === 'light' ? 'light' : 'dark'; }
  synchroniser();
  new MutationObserver(synchroniser).observe(root, {attributes:true, attributeFilter:['data-theme']});
  choix.addEventListener('change', function () {
    if (root.dataset.theme !== choix.value) document.querySelector('[data-theme-toggle]')?.click();
  });
})();
