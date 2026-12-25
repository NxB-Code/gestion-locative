
(function () {
  'use strict';
  var nav = document.querySelector('[data-testid="navigation-arborescence"]');
  if (!nav) return;
  var menus = Array.from(nav.querySelectorAll('details.arbo-menu'));
  menus.forEach(function (menu) {
    menu.addEventListener('toggle', function () {
      if (menu.open) menus.forEach(function (other) { if (other !== menu) other.open = false; });
    });
  });
  document.addEventListener('click', function (event) {
    if (!nav.contains(event.target)) menus.forEach(function (menu) { menu.open = false; });
  });
  nav.addEventListener('keydown', function (event) {
    if (event.key !== 'Escape') return;
    var opened = menus.find(function (menu) { return menu.open && menu.contains(event.target); });
    if (!opened) return;
    event.preventDefault();
    opened.open = false;
    opened.querySelector('summary').focus();
  });
})();
