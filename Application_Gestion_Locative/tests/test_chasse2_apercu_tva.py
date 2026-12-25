"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

import db.fiscal.tva_echeance as te
from db.loyers import generer_flux_mensuels, preview_flux_mensuels
from tests.test_tvaloy_l4a_generation import _semer, _sql, _texte
from tests.test_tvaloy_l7t2a1_reste import _generer, _regler, _trimestriel

MARS = '2026-03'
BIEN = 'bien_l4a'
RAISON_REGULARISATION = "le bail ne dit pas si les provisions sur charges sont régularisées chaque année"
RAISON_IMPOTS = "la part d'impôts refacturés n'est pas renseignée dans le bail (mettez 0 s'il n'y en a pas)"
RAISON_INCOHERENTS = "la part d'impôts refacturés du bail dépasse les provisions sur charges, ou elle est négative"
RAISON_NATURE = "la fiche du bien ne dit pas si le loyer est saisi hors taxe ou TVA comprise"
RAISON_TAUX = "le taux de TVA n'est pas renseigné sur la fiche du bien"
RAISON_CONTRADICTION = "les réglages de TVA de la fiche du bien se contredisent"
RAISON_TAUX_ILLISIBLE = "le taux de TVA de la fiche du bien est illisible"
RAISON_TTC_FORFAIT = "le loyer est saisi TVA comprise avec des charges au forfait, un cas que le logiciel ne calcule pas"
RAISON_TTC_CHARGES = ("le loyer est saisi TVA comprise avec des charges ou des impôts refacturés, un cas que le logiciel ne "
                      "calcule pas")
RAISON_ILLISIBLE = "un réglage de TVA du bail est illisible"
AVERTISSEMENT = "SANS la TVA"

def _local(db, suffixe='', **reglages):
    """Documentation retirée de la version publique."""
    cas = dict(loyer=150000, charges=20000, regularisees='oui', impots=0)
    cas.update(reglages)
    return _semer(db, suffixe, **cas)

def _apercu(mois=MARS):
    return {ligne['id_locataire']: ligne for ligne in preview_flux_mensuels(mois)[0]}

def _page_apercu(client, mois=MARS):
    reponse = client.get(f'/flux/generer?mois={mois}')
    assert reponse.status_code == 200
    return reponse.data.decode('utf-8')

def _generer_par_la_page(client, mois=MARS):
    reponse = client.post('/flux/generer', data={'mois': mois}, follow_redirects=True)
    assert reponse.status_code == 200
    return reponse.data.decode('utf-8')

def _total_a_generer(page):
    return _texte(page).split('Total à générer :', 1)[1].split('€', 1)[0].strip()

def _cree(db, mois=MARS):
    """Documentation retirée de la version publique."""
    (total, tva), = _sql(db, "SELECT SUM(loyer_hc_appele + charges_appelees + COALESCE(tva_appelee, 0)), "
                             "SUM(COALESCE(tva_appelee, 0)) FROM flux_financiers WHERE mois_facturation = ?", (mois,))
    return total, tva

def _trois_montants(ligne):
    return ligne['tva'], ligne['total_affiche'], ligne.get('tva_raison')

def test_apercu_tva_en_sus_egale_a_la_creation(db_test, app_test):
    loc = _local(db_test)
    assert _trois_montants(_apercu()[loc]) == (15000, 185000, None)
    page = _page_apercu(app_test)
    assert '<th>TVA</th>' in page
    assert _total_a_generer(page) == '1 850,00'
    apres = _texte(_generer_par_la_page(app_test))
    assert AVERTISSEMENT not in apres
    assert _cree(db_test) == (185000, 15000)

def test_apercu_mois_d_entree_au_prorata(db_test):
    loc = _local(db_test, entree='2026-03-20')
    ligne = _apercu()[loc]
    _generer(MARS)
    assert ligne['prorata']['appliquer'] is True and ligne['tva'] > 0
    assert (ligne['total_affiche'], ligne['tva']) == _cree(db_test)

def test_apercu_troisieme_mois_d_un_avis_trimestriel(db_test):

    loc = _local(db_test, loyer=100005, charges=0)
    _trimestriel(db_test, loc)
    _generer('2026-01')
    _generer('2026-02')
    assert _cree(db_test, '2026-02')[1] == 10001
    ligne = _apercu()[loc]
    assert (ligne['tva'], ligne['total_affiche']) == (10000, 110005)
    _generer(MARS)
    assert _cree(db_test) == (110005, 10000)

def test_apercu_loyer_tva_comprise_montre_la_tva_sans_l_ajouter(db_test, app_test):
    loc = _local(db_test, nature='ttc', loyer=165000)
    ligne = _apercu()[loc]
    assert (ligne['tva'], ligne['tva_comprise'], ligne['total_affiche']) == (0, 15000, 185000)
    page = _page_apercu(app_test)
    assert '150,00 € comprise dans le loyer' in _texte(page)
    assert _total_a_generer(page) == '1 850,00'
    _generer(MARS)
    assert _cree(db_test) == (185000, 0)

def test_apercu_loyer_deja_cree_montre_la_meme_tva(db_test):
    loc = _local(db_test)
    _generer(MARS)
    ligne = _apercu()[loc]
    assert ligne['flux_existant'] and _trois_montants(ligne) == (15000, 185000, None)

def test_apercu_n_ecrit_rien_et_lit_les_reglages_une_fois_par_societe(db_test, app_test, monkeypatch):
    loc = _local(db_test, loyer=100005, charges=0)
    _local(db_test, 'b')
    _trimestriel(db_test, loc)
    _generer('2026-01', 2)
    _generer('2026-02', 2)
    avant = (_sql(db_test, "SELECT * FROM flux_financiers ORDER BY id_transaction"),
             _sql(db_test, "SELECT * FROM tva_reste_journal ORDER BY rowid"))
    appels = []
    vrai = te.contextes_tva_societe
    monkeypatch.setattr(te, 'contextes_tva_societe', lambda conn, ident: appels.append(ident) or vrai(conn, ident))
    _apercu()
    assert len(appels) == 1
    _page_apercu(app_test)
    assert (_sql(db_test, "SELECT * FROM flux_financiers ORDER BY id_transaction"),
            _sql(db_test, "SELECT * FROM tva_reste_journal ORDER BY rowid")) == avant

def test_impots_vides_raison_et_lien_puis_avertissement(db_test, app_test):
    loc = _local(db_test, impots=None)
    assert _trois_montants(_apercu()[loc]) == (0, 170000, RAISON_IMPOTS)
    page = _page_apercu(app_test)
    assert f'data-tva-raison="{loc}"' in page and 'TVA non calculée' in page and RAISON_IMPOTS in _texte(page)
    cellule = page.split(f'data-tva-raison="{loc}"', 1)[1].split('</td>', 1)[0]
    assert re.search(rf'href="[^"]*{loc}[^"]*"[^>]*>Fiche</a>', cellule)
    assert '1 flux à créer' in _texte(page) and _total_a_generer(page) == '1 700,00'
    apres = _generer_par_la_page(app_test)
    assert ("1 loyer(s) créé(s) SANS la TVA : P.G. A (la part d'impôts refacturés n'est pas renseignée dans le bail, mettez 0 "
            "s'il n'y en a pas). Complétez la fiche, puis utilisez « Calculer la TVA de cette échéance », sur l'avis du mois."
            ) in _texte(apres)
    assert re.search(rf'<a href="[^"]*{loc}[^"]*">P\.G\. A</a>', apres)
    assert _sql(db_test, "SELECT total_appele, taux_tva_pdm, tva_appelee, tva_base_ht FROM flux_financiers") == [
        (170000, None, 0, None)]

@pytest.mark.parametrize('reglages, raison', [
    ({'regularisees': None}, RAISON_REGULARISATION),
    ({'impots': None}, RAISON_IMPOTS),
    ({'impots': 30000}, RAISON_INCOHERENTS),
    ({'nature': 'ttc', 'forfait': True}, RAISON_TTC_FORFAIT),
    ({'nature': 'ttc', 'impots': 3000}, RAISON_TTC_CHARGES),
], ids=['régularisation', 'impôts vides', 'impôts incohérents', 'comprise et forfait', 'comprise et impôts'])
def test_chaque_refus_du_bail_a_sa_raison_a_l_apercu_et_au_bilan(db_test, reglages, raison):
    loc = _local(db_test, **reglages)
    assert _apercu()[loc]['tva_raison'] == raison
    bilan = {}
    assert generer_flux_mensuels(MARS, bilan=bilan)[0] == 1
    assert bilan['tva_non_calculee'] == [{'id_locataire': loc, 'identite_complete': 'P.G. A', 'raison': raison,
                                          'raison_bien': None}]

@pytest.mark.parametrize('cause, raison', [('bien', RAISON_NATURE), ('locataire', RAISON_IMPOTS)],
                         ids=['nature non déclarée : la fiche du bien', 'impôts vides : la fiche du locataire'])
def test_le_lien_mene_a_la_fiche_qui_se_corrige(db_test, app_test, cause, raison):
    from flask import url_for
    loc = _local(db_test, impots=None if cause == 'locataire' else 0)
    if cause == 'bien':
        _regler(db_test, "DELETE FROM parametres WHERE cle = ?", (f'tva_nature_loyer:{BIEN}',))
    with app_test.application.test_request_context():
        fiches = {'bien': (url_for('biens.biens_modifier', id_bien=BIEN), 'Fiche du bien'),
                  'locataire': (url_for('locataires.locataires_modifier', id_locataire=loc), 'Fiche')}
    adresse, texte = fiches[cause]
    ligne = _apercu()[loc]
    assert (ligne['tva_raison'], ligne['raison_bien']) == (raison, BIEN if cause == 'bien' else None)
    cellule = _page_apercu(app_test).split(f'data-tva-raison="{loc}"', 1)[1].split('</td>', 1)[0]
    assert re.findall(r'<a [^>]*href="([^"]*)"[^>]*>([^<]*)</a>', cellule) == [(adresse, texte)]
    apres = _generer_par_la_page(app_test)
    avertissement = apres.split(AVERTISSEMENT, 1)[1].split('Complétez la fiche', 1)[0]
    assert re.findall(r'<a href="([^"]*)">([^<]*)</a>', avertissement) == [(adresse, 'P.G. A')]

def test_nature_du_loyer_non_declaree(db_test):
    loc = _local(db_test)
    _regler(db_test, "DELETE FROM parametres WHERE cle = ?", (f'tva_nature_loyer:{BIEN}',))
    assert _apercu()[loc]['tva_raison'] == RAISON_NATURE

@pytest.mark.parametrize('motif, raison', [('taux', RAISON_TAUX), ('contradiction', RAISON_CONTRADICTION),
                                           ('taux_illisible', RAISON_TAUX_ILLISIBLE)])
def test_chaque_motif_de_la_fiche_du_bien_a_sa_raison(db_test, monkeypatch, motif, raison):
    loc = _local(db_test)
    contexte = te.CONTEXTE_SANS_BIEN._replace(statut=te.A_RENSEIGNER, motif=motif, carte='IS')
    monkeypatch.setattr(te, 'contextes_tva_societe', lambda conn, ident: {BIEN: contexte})
    assert _apercu()[loc]['tva_raison'] == raison

def test_reglage_illisible_a_sa_raison(db_test, monkeypatch):
    loc = _local(db_test)

    def illisible(conn, id_locataire, charges):
        raise ValueError("réglage illisible (simulé)")

    monkeypatch.setattr(te, 'parametres_bail_tva', illisible)
    assert _apercu()[loc]['tva_raison'] == RAISON_ILLISIBLE
    bilan = {}
    assert generer_flux_mensuels(MARS, bilan=bilan)[0] == 1
    assert [s['raison'] for s in bilan['tva_non_calculee']] == [RAISON_ILLISIBLE]

@pytest.mark.parametrize('reglages', [{'taxe': False, 'impots': None}, {'loyer': 0, 'impots': None}],
                         ids=['bien non soumis', 'franchise'])
def test_pas_de_raison_sans_tva_due(db_test, reglages):
    loc = _local(db_test, **reglages)
    if 'taxe' in reglages:
        _regler(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) SELECT ?, 'non_soumis', id_societe"
                         " FROM biens WHERE id_bien = ?", (f'tva_nature_loyer:{BIEN}', BIEN))
    assert _apercu()[loc].get('tva_raison') is None
    bilan = {}
    generer_flux_mensuels(MARS, bilan=bilan)
    assert bilan['tva_non_calculee'] == []

def test_habitation_seule_ni_colonne_ni_avertissement(db_test, app_test):
    loc = _local(db_test, impots=None)
    _regler(db_test, "UPDATE biens SET type_lot = 'Appartement', regime_location = 'Vide' WHERE id_bien = ?", (BIEN,))
    _regler(db_test, "DELETE FROM parametres WHERE cle = ?", (f'tva_nature_loyer:{BIEN}',))
    assert _trois_montants(_apercu()[loc]) == (0, 170000, None)
    page = _page_apercu(app_test)
    assert '<th>TVA</th>' not in page and 'TVA non calculée' not in page
    assert _total_a_generer(page) == '1 700,00'
    assert AVERTISSEMENT not in _generer_par_la_page(app_test)
    assert _cree(db_test) == (170000, 0)

def test_le_nom_est_echappe(db_test, app_test):
    loc = _local(db_test, impots=None)
    _regler(db_test, "UPDATE locataires SET identite_complete = 'R. <b>TEST</b>' WHERE id_locataire = ?", (loc,))
    apercu = _page_apercu(app_test)
    apres = _generer_par_la_page(app_test)
    for page in (apercu, apres):
        assert '<b>TEST</b>' not in page and '&lt;b&gt;TEST&lt;/b&gt;' in page
    assert AVERTISSEMENT in apres
