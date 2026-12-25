
(function () {
  var barre = document.querySelector('.un-espaces');
  var brutGroupes = document.getElementById('navigation-unifiee-data');
  var brutMenus = document.getElementById('navigation-menus-data');
  if (!barre || !brutGroupes || !brutMenus) return;
  var groupes, menus;
  try { groupes = JSON.parse(brutGroupes.textContent); menus = JSON.parse(brutMenus.textContent); } catch (e) { return; }

  var modeles = document.getElementById('navigation-liens-modeles');
  var contenu = modeles && modeles.content ? modeles.content : null;
  var modelesLiens = contenu ? Array.prototype.slice.call(contenu.querySelectorAll('a[data-un-lien]')) : [];
  var modelesFonctions = contenu ? Array.prototype.slice.call(contenu.querySelectorAll('a[data-un-fonctions]')) : [];
  var cloner = function (candidats, convient, classe) {
    for (var i = 0; i < candidats.length; i++) {
      if (convient(candidats[i].dataset)) {
        var a = candidats[i].cloneNode(true);
        if (classe) a.classList.add(classe);
        return a;
      }
    }
    return null;
  };
  var lien = function (groupeId, lienId) {
    return cloner(modelesLiens, function (d) { return d.unGroupe === groupeId && d.unLien === lienId; });
  };
  var lienFonctions = function (groupeId, classe) {
    return cloner(modelesFonctions, function (d) { return d.unGroupe === groupeId && d.unFonctions === groupeId; }, classe);
  };

  var onglets = barre.querySelectorAll(':scope > a:not(.un-gerer)');
  groupes.forEach(function (groupe, rang) {
    var onglet = onglets[rang];
    if (!onglet || onglet.textContent.trim() !== groupe.titre) return;
    var index = {};
    groupe.liens.forEach(function (l) { index[l.id] = l; });

    var menu = document.createElement('div');
    menu.className = 'un-menu';
    menu.setAttribute('aria-label', 'Sous-menus de ' + groupe.titre);
    var colonnes = document.createElement('div');
    colonnes.className = 'un-menu-colonnes';
    (menus.rubriques[groupe.id] || []).forEach(function (rubrique) {
      var bloc = document.createElement('section');
      var titre = document.createElement('p');
      titre.className = 'un-menu-titre';
      titre.textContent = rubrique[0];
      bloc.appendChild(titre);
      rubrique[1].forEach(function (cle) {
        if (!index[cle]) return;
        var a = lien(groupe.id, index[cle].id);
        if (a) bloc.appendChild(a);
      });
      if (bloc.children.length > 1) colonnes.appendChild(bloc);
    });

    if (!colonnes.children.length) return;
    menu.appendChild(colonnes);
    var tout = lienFonctions(groupe.id, 'un-menu-tout');
    if (tout) menu.appendChild(tout);

    var cadre = document.createElement('div');
    cadre.className = 'un-onglet';
    onglet.parentNode.insertBefore(cadre, onglet);
    cadre.appendChild(onglet);
    cadre.appendChild(menu);
    onglet.setAttribute('aria-haspopup', 'true');

    var placer = function () {
      menu.style.left = '0px';
      var largeur = menu.offsetWidth, gauche = cadre.getBoundingClientRect().left;
      var maxi = document.documentElement.clientWidth - 16;
      var decalage = Math.min(0, maxi - (gauche + largeur));
      menu.style.left = Math.max(decalage, 16 - gauche) + 'px';
    };
    cadre.addEventListener('mouseenter', placer);
    cadre.addEventListener('focusin', placer);
    cadre.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { onglet.focus(); cadre.classList.add('un-menu-ferme'); }
    });
    cadre.addEventListener('mouseleave', function () { cadre.classList.remove('un-menu-ferme'); });
    cadre.addEventListener('focusout', function (e) { if (!cadre.contains(e.relatedTarget)) cadre.classList.remove('un-menu-ferme'); });
  });
})();
