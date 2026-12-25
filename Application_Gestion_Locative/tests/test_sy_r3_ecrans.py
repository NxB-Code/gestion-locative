# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re

import pytest

from db import copro_controle as cc
from db.copro_controle import CoproInvalide
from tests.test_sy2_ecrans import cellule, corps, ouvrir, semer, tables, texte_cellule
from tests.test_sy_r2_ecrans import _copro, base, conn  # noqa: F401  (fixtures et semis communs)
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

@pytest.mark.parametrize('date', ['1989-12-31', '2101-01-01', '9999-12-31', '0001-01-01', '0000-01-01'])
def test_r24_une_date_hors_de_1990_2100_est_refusee_en_francais(conn, date):
    s = _copro(conn)
    with pytest.raises(CoproInvalide) as exc:
        cc.creer_releve(conn, id_lot=s[1], date_arrete=date, solde_annonce_centimes=0)
    assert 'année' in str(exc.value) or 'inexistante' in str(exc.value)
    with pytest.raises(CoproInvalide):
        cc.creer_exercice(conn, id_copro=s[0], date_debut=date, date_fin='2100-12-31')

@pytest.mark.parametrize('date', ['1990-01-01', '2100-12-31'])
def test_r24_les_bornes_elles_memes_sont_acceptees(conn, date):
    s = _copro(conn)
    cc.creer_releve(conn, id_lot=s[1], date_arrete=date, solde_annonce_centimes=0)

def test_r24_route_creation_d_un_exercice_9999_donne_422_pas_de_page_cassee(base):
    client, db, ids = base
    avant = (tables(db, False), tables(db, True))
    r = client.post('/copro/creer/exercice', data={'id_copro': ids['copro'], 'date_debut': '9999-01-01', 'date_fin': '9999-12-31',
                                                    'statut_budget': 'vote', 'nb_appels': '4'})
    assert r.status_code == 422 and 'hors des bornes' in corps(r)
    assert (tables(db, False), tables(db, True)) == avant
    assert client.get('/copro/').status_code == 200

def test_r24_base_modifiee_a_la_main_les_pages_repondent_200_et_disent_date_invalide(base, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = base
    c = ouvrir(db)
    c.execute("INSERT INTO copro_exercices (id_copro, date_debut, date_fin, nb_appels, date_ag_budget) VALUES (?, '9999-01-01', '9999-12-31', 4, '9999-06-01')",
              (ids['copro'],))
    c.execute("INSERT INTO copro_exercices (id_copro, date_debut, date_fin, nb_appels, date_ag_budget) VALUES (?, '0001-01-01', '0001-12-31', 4, '0001-06-01')",
              (ids['copro'],))
    e9, e0 = [r[0] for r in c.execute("SELECT id_exercice FROM copro_exercices WHERE date_debut IN ('9999-01-01', '0001-01-01') ORDER BY date_debut DESC")]
    for exo, jour in ((e9, '9999-06-01'), (e0, '0001-02-01')):
        c.execute("INSERT INTO copro_appels (id_lot, id_exercice, rang, date_exigibilite, total_annonce_centimes) VALUES (?, ?, 1, ?, 100)",
                  (ids['lot'], exo, jour))
    c.execute("INSERT INTO copro_releves (id_lot, date_arrete, solde_annonce_centimes) VALUES (?, '9999-12-31', 0)", (ids['lot'],))
    c.execute("INSERT INTO copro_paiements (id_lot, date_paiement, montant_centimes) VALUES (?, '0001-03-01', 100)", (ids['lot'],))
    c.commit()
    c.close()
    monkeypatch.setitem(client.application.config, 'PROPAGATE_EXCEPTIONS', True)
    for url in ('/copro/', f"/copro/lot/{ids['lot']}", f"/copro/lot/{ids['lot']}?exercice=tous", f"/copro/lot/{ids['lot']}?exercice={e9}",
                f"/copro/{ids['copro']}"):
        r = client.get(url)
        assert r.status_code == 200, url
    monkeypatch.setitem(client.application.config, 'PROPAGATE_EXCEPTIONS', False)
    page = corps(client.get(f"/copro/lot/{ids['lot']}?exercice=tous"))
    assert page.count('date invalide') >= 2
    assert 'data-statut="BASE_MANQUANTE"' in page

    assert texte_cellule(cellule(page, f"recu-appel-{ids['appel1']}")) == '285,00 €'

def _select_exercice_regularise(page, id_appel):
    bloc = re.search(r'id="sy-ligne-%d-id_exercice_regularise".*?</select>' % id_appel, page, re.S).group(0)
    return re.search(r'<option value="(\d*)"[^>]*selected>([^<]*)', bloc)

def test_r21_le_formulaire_ne_propose_pas_un_exercice_non_contigu(base):
    client, db, ids = base
    c = ouvrir(db)
    e27 = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2027-01-01', date_fin='2027-12-31')
    a = cc.creer_appel(c, id_lot=ids['lot'], id_exercice=e27, rang=1, date_exigibilite='2027-01-01', total_annonce_centimes=0)
    c.commit()
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={e27}"))

    choisi = _select_exercice_regularise(page, a)
    assert choisi is None or choisi.group(1) == ''
    c = ouvrir(db)
    e26 = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2026-01-01', date_fin='2026-12-31')
    c.commit()
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={e27}"))
    assert _select_exercice_regularise(page, a).group(1) == str(e26)

def test_r21_ligne_de_regularisation_sans_exercice_contigu_est_signalee_a_l_ecran(base):
    client, db, ids = base
    c = ouvrir(db)
    a = cc.creer_appel(c, id_lot=ids['lot'], id_exercice=ids['exo'], rang=3, date_exigibilite='2025-07-01', total_annonce_centimes=100)
    cc.creer_appel_ligne(c, id_appel=a, nature='regularisation', libelle='Régul. N-1', montant_centimes=100)
    c.commit()
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert 'data-code="exercice_regularise_non_saisi"' in page
    assert 'exercice régularisé non saisi' in page

def test_r211_la_pastille_d_un_ecart_provisionnel_du_tableau_du_compte_est_en_attention(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    tableau = page[page.index('data-testid="table-compte"'):]
    tableau = tableau[:tableau.index('</table>')]
    lignes = re.findall(r'<tr><td>(\d\d/\d\d/\d{4})</td>(.*?)</tr>', tableau, re.S)
    par_date = {d: reste for d, reste in lignes}
    assert 'sy-pastille-verifier' in par_date['01/01/2025'] and 'sy-pastille-ecart' not in par_date['01/01/2025']
    assert 'sy-pastille-ecart' in par_date['01/04/2025'] and 'sy-pastille-verifier' not in par_date['01/04/2025']

def _boutons_pleins(fragment):
    return re.findall(r'class="[^"]*\bbtn-primary\b[^"]*"[^>]*>([^<]*)<', fragment)

def test_r211_une_action_principale_pleine_et_une_seule_par_zone_sur_le_controle(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    debut = page.index('data-testid="bloc-saisie"')
    zone = page[debut:page.index('<script>', debut)]
    assert _boutons_pleins(zone) == ['Saisir un appel']
    assert 'data-testid="action-principale"' in zone
    haut = page[page.index('id="contenu-principal"'):page.index('data-testid="bloc-saisie"')]
    assert _boutons_pleins(haut) == []

    assert 'Enregistrer l’appel</button>' in zone and 'btn-outline-secondary" type="submit">Enregistrer l’appel' in zone

def test_r211_une_action_principale_pleine_par_zone_sur_la_base_de_calcul_et_la_synthese(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/{ids['copro']}"))
    marques = ['data-testid="bloc-tantiemes"', 'data-testid="bloc-exercices"', 'data-testid="bloc-travaux"']
    fin = page.index('data-confirmation-annuler')
    bornes = [page.index(m) for m in marques] + [fin]
    zones = [page[bornes[i]:bornes[i + 1]] for i in range(3)]
    assert [_boutons_pleins(z) for z in zones] == [['Enregistrer les tantièmes'], ['Nouvel exercice'], ['Nouveaux travaux votés']]
    synthese = corps(client.get('/copro/'))
    zone = synthese[synthese.index('id="contenu-principal"'):synthese.index('data-confirmation-annuler')]
    assert _boutons_pleins(zone) == ['Nouvelle copropriété']

def test_r211_en_sombre_la_barre_base_de_calcul_et_exercices_suit_les_roles_gl(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    barre = re.search(r'<div class="[^"]*\bsy-barre\b[^"]*" data-testid="barre-exercice">(.*?)</div>', page, re.S).group(1)
    assert 'Base de calcul' in barre and '>Tous<' in barre
    style = (RACINE / 'templates' / 'copro' / '_style.html').read_text(encoding='utf-8')
    for classe, role_fond in (('.btn-outline-secondary', None), ('.btn-secondary', '--bs-btn-bg:var(--gl-surface-variante)')):
        regle = re.search(r'html\[data-theme\] \.sy-barre ' + re.escape(classe) + r' \{([^}]*)\}', style)
        assert regle, classe
        assert '--bs-btn-color:var(--gl-text)' in regle.group(1) and '--bs-btn-border-color:var(--gl-' in regle.group(1)
        if role_fond:
            assert role_fond in regle.group(1)
        assert not re.search(r'#[0-9a-fA-F]{3,8}\b|rgba?\(', regle.group(1))
