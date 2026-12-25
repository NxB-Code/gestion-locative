"""Documentation retirée de la version publique."""
import re

import pytest

from db.avis_facture import avis_tient_lieu_de_facture, ecrire_avis_facture
from db.fiscal.amortissements import get_reliquat_39c_initial, save_reliquat_39c_initial
from db.fiscal.deficits_is import enregistrer_deficits_is_initial, lire_deficits_is_initial
from db.is_taux_reduit import capital_libere, ecrire_capital_libere
from db.tva_exigibilite import ecrire_exigibilite_tva, exigibilite_tva
from db.tva_periodicite import ecrire_periodicite_tva, periodicite_tva
from tests.test_arborescence_modifications_g import Formulaires
from tests.test_chasse2_sortie import _executer, _lire, _texte

SOC = 'soc_v11'
FICHE = f'/societes/{SOC}/modifier'
PLEINE = {'nom_societe': 'SCI Fictive', 'forme_juridique': 'SCI', 'siren': 'FICTIF-A', 'siret': 'FICTIF-B', 'num_tva': 'FICTIF-C',
          'adresse_siege': '1 rue du Test', 'rcs': 'RCS Fictif', 'capital_social': 100000, 'email_gestion': 'fictif@example.test',
          'representant_legal': 'Fictif Gérant', 'regime_fiscal': 'IS', 'objet_social': 'Location', 'date_creation': '2010-03-12',
          'duree_societe': 99, 'date_cloture_exercice': '31/12', 'greffe': 'Greffe fictif', 'code_ape': '6820B', 'nb_parts_total': 100,
          'valeur_nominale_part': 1000, 'assujetti_tva': 1, 'regime_fiscal_2026': 'IS', 'mode_suivi_defaut': 'suivi_bancaire'}
REGLAGES = ('trimestrielle', 'debits', True, 'oui')

def _societe(db_test, **champs):
    valeurs = dict(PLEINE, id_societe=SOC, archive=0, **champs)
    _executer(db_test, f"INSERT INTO societes ({', '.join(valeurs)}) VALUES ({', '.join('?' * len(valeurs))})", tuple(valeurs.values()))
    ecrire_periodicite_tva(SOC, REGLAGES[0])
    ecrire_exigibilite_tva(SOC, REGLAGES[1])
    ecrire_avis_facture(SOC, 'oui')
    if valeurs['regime_fiscal'] == 'IS':
        ecrire_capital_libere(SOC, REGLAGES[3])

def _etat(db_test):
    return (_lire(db_test, 'SELECT * FROM societes WHERE id_societe = ?', (SOC,))[0],
            (periodicite_tva(SOC), exigibilite_tva(SOC), avis_tient_lieu_de_facture(SOC), capital_libere(SOC)))

def _formulaires(html, champ):
    return [f['data'] for f in Formulaires(html).forms if champ in f['champs']]

def _donnees(app_test):
    donnees, = _formulaires(app_test.get(FICHE).get_data(as_text=True), 'adresse_siege')
    return donnees

CHAMPS = sorted(set(PLEINE) - {'assujetti_tva'}) + ['periodicite_tva', 'exigibilite_tva', 'avis_facture', 'capital_libere', 'calendrier']

def test_la_fiche_renvoyee_telle_quelle_ne_change_rien(app_test, db_test):
    _societe(db_test)
    avant = _etat(db_test)
    assert avant[1] == REGLAGES
    donnees = _donnees(app_test)
    assert app_test.post(FICHE, data=donnees).status_code == 302 and _etat(db_test) == avant

@pytest.mark.parametrize('champ', CHAMPS)
def test_un_champ_absent_de_l_envoi_garde_sa_valeur(app_test, db_test, champ):
    from routes.societes import CHAMP_CALENDRIER
    _societe(db_test)
    avant = _etat(db_test)
    donnees = _donnees(app_test)
    del donnees[CHAMP_CALENDRIER if champ == 'calendrier' else champ]
    assert app_test.post(FICHE, data=donnees).status_code == 302
    assert _etat(db_test) == avant

def test_un_envoi_du_seul_nom_ne_change_que_le_nom(app_test, db_test):
    _societe(db_test)
    ligne, reglages = _etat(db_test)
    app_test.post(FICHE, data={'nom_societe': 'SCI Renommée'})
    assert _etat(db_test) == (dict(ligne, nom_societe='SCI Renommée'), reglages)

@pytest.mark.parametrize('case, temoin, attendu', [(True, True, 1), (False, True, 0), (False, False, 1)],
                         ids=['cochee', 'decochee', 'jamais_montree'])
def test_la_case_tva_decochee_se_distingue_de_la_case_absente(app_test, db_test, case, temoin, attendu):
    _societe(db_test)
    donnees = _donnees(app_test)
    assert (donnees['assujetti_tva'], donnees['assujetti_tva_affiche']) == ('1', '1')
    if not case:
        del donnees['assujetti_tva']
    if not temoin:
        del donnees['assujetti_tva_affiche']
    app_test.post(FICHE, data=donnees)
    assert _etat(db_test)[0]['assujetti_tva'] == attendu

def test_un_champ_vide_expres_se_vide(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    vides = ('adresse_siege', 'objet_social', 'siren', 'num_tva', 'date_creation', 'date_cloture_exercice', 'duree_societe', 'nb_parts_total')
    app_test.post(FICHE, data=dict(_donnees(app_test), **dict.fromkeys(vides, ''), periodicite_tva=''))
    ligne, reglages = _etat(db_test)
    assert [ligne[c] for c in vides] == ['', '', '', '', '', '', None, None] and reglages[0] is None

@pytest.mark.parametrize('faux', [{'date_cloture_exercice': '99/99'}, {'periodicite_tva': 'jamais'}, {'siret': 'douze'},
                                  {'mode_suivi_defaut': 'inconnu'}], ids=lambda f: next(iter(f)))
def test_un_envoi_refuse_se_reaffiche_entier(app_test, db_test, faux):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    ligne, reglages = _etat(db_test)
    refus = app_test.post(FICHE, data={'nom_societe': 'SCI Renommée', **faux})
    assert refus.status_code == 200 and _etat(db_test) == (ligne, reglages)
    donnees, = _formulaires(refus.get_data(as_text=True), 'adresse_siege')
    champ, = faux
    donnees[champ] = reglages[0] if champ == 'periodicite_tva' else ligne[champ]
    app_test.post(FICHE, data=donnees)
    assert _etat(db_test) == (dict(ligne, nom_societe='SCI Renommée'), reglages)

def test_un_calendrier_refuse_se_reaffiche_entier(app_test, db_test):
    from routes.societes import CHAMP_CALENDRIER
    _societe(db_test)
    refus = app_test.post(FICHE, data={'nom_societe': 'SCI Renommée', CHAMP_CALENDRIER: 'hors-liste'})
    assert refus.status_code == 422
    assert _formulaires(refus.get_data(as_text=True), 'adresse_siege')[0]['adresse_siege'] == '1 rue du Test'

def test_la_case_decochee_reste_decochee_apres_un_refus(app_test, db_test):
    _societe(db_test)
    donnees = dict(_donnees(app_test), date_cloture_exercice='99/99')
    del donnees['assujetti_tva']
    refus = app_test.post(FICHE, data=donnees)
    assert 'assujetti_tva' not in _formulaires(refus.get_data(as_text=True), 'adresse_siege')[0]

@pytest.mark.parametrize('en_base, type_attendu', [('2010-03-12', 'date'), ('', 'date'), ('12/03/2010', 'text'), ('2010-02-30', 'text')])
def test_une_date_que_le_navigateur_ne_lirait_pas_se_montre_en_texte(app_test, db_test, en_base, type_attendu):
    """Documentation retirée de la version publique."""
    _societe(db_test, date_creation=en_base)
    _executer(db_test, "INSERT INTO associes (id_associe, id_societe, nom_complet, qualite, nb_parts, statut, date_entree, date_sortie)"
                       " VALUES ('ass_v11', ?, 'Fictif Associé', 'Associe', 10, 'Actif', ?, ?)", (SOC, en_base, en_base))
    formulaires = Formulaires(app_test.get(FICHE).get_data(as_text=True))
    fiche = next(f for f in formulaires.forms if 'adresse_siege' in f['champs'])
    assert (fiche['champs']['date_creation'].get('type'), fiche['data']['date_creation']) == (type_attendu, en_base)
    html = app_test.get(FICHE).get_data(as_text=True)
    for nom in ('entree', 'sortie'):
        assert re.search(rf'id="{nom}-ass_v11"[^>]*type="{type_attendu}"[^>]*value="{re.escape(en_base)}"', html), nom

def test_un_associe_garde_les_champs_absents_de_l_envoi(app_test, db_test):
    _societe(db_test)
    _executer(db_test, "INSERT INTO associes (id_associe, id_societe, nom_complet, qualite, nb_parts, statut, date_entree, date_sortie, adresse,"
                       " email, telephone, notes) VALUES ('ass_v11', ?, 'Fictif Associé', 'Gérant associé', 10, 'Sorti', '2010-03-12', '2020-01-31',"
                       " '2 rue du Test', 'a@example.test', '0000000000', 'note')", (SOC,))
    lire = "SELECT nom_complet, qualite, nb_parts, statut, date_entree, date_sortie, adresse, email, telephone, notes FROM associes"
    avant, = _lire(db_test, lire)
    app_test.post(f'/societes/{SOC}/associes/enregistrer', data={'id_associe': 'ass_v11', 'nb_parts': '20'})
    assert _lire(db_test, lire) == [dict(avant, nb_parts=20)]
    app_test.post(f'/societes/{SOC}/associes/enregistrer', data=dict(avant, id_associe='ass_v11', adresse='', date_sortie=''))
    assert _lire(db_test, lire) == [dict(avant, adresse='', date_sortie='')]

STOCKS = {
    'deficits': ('IS', 'deficits_is', 'deficits_is_montant', lambda: enregistrer_deficits_is_initial(SOC, 2024, 12345, 'note'),
                 lambda: lire_deficits_is_initial(SOC)),
    'reliquat': ('LMNP', 'reliquat_39c', 'reliquat_39c_montant', lambda: save_reliquat_39c_initial(SOC, 2024, 12345, 'note'),
                 lambda: get_reliquat_39c_initial(SOC)),
}

@pytest.mark.parametrize('stock', STOCKS)
def test_un_stock_ne_se_supprime_que_si_on_le_demande(app_test, db_test, stock):
    regime, route, champ, ecrire, lire = STOCKS[stock]
    adresse = f'/societes/{SOC}/{route}/enregistrer'
    _societe(db_test, regime_fiscal=regime)
    rien = "Aucun montant saisi : rien n'a été enregistré ni supprimé."

    page = _texte(app_test.post(adresse, data={champ: ''}, follow_redirects=True))
    assert rien in page and 'supprimés :' not in page and 'supprimé.' not in page.replace(rien, '')
    ecrire()
    garde = lire()
    assert garde['montant_centimes'] == 12345
    assert rien in _texte(app_test.post(adresse, data={}, follow_redirects=True)) and lire() == garde
    supprimer, = _formulaires(app_test.get(FICHE).get_data(as_text=True), 'supprimer')
    assert champ not in supprimer
    app_test.post(adresse, data=supprimer)
    assert lire() is None
    ecrire()
    app_test.post(adresse, data={champ: ''})
    assert lire() is None

def test_enregistrer_les_deficits_ne_touche_pas_a_la_fiche(app_test, db_test):
    _societe(db_test)
    avant = _etat(db_test)
    app_test.post(f'/societes/{SOC}/deficits_is/enregistrer', data={'deficits_is_montant': '10,00', 'deficits_is_exercice': '2024'})
    assert lire_deficits_is_initial(SOC)['montant_centimes'] == 1000 and _etat(db_test) == avant

@pytest.mark.parametrize('regime, bouton', [('IS', 'Enregistrer les déficits'), ('LMNP', 'Enregistrer le stock')])
def test_chaque_bouton_dit_ce_qu_il_enregistre(app_test, db_test, regime, bouton):
    _societe(db_test, regime_fiscal=regime)
    page = app_test.get(FICHE).get_data(as_text=True)
    assert re.findall(r'</i>(Enregistrer[^<]*)</button>', page.split('id="associes"')[0]) == ['Enregistrer la société']
    assert f'</i>{bouton}</button>' in page and '</i>Enregistrer</button>' not in page.split('id="associes"')[1].split('Documents société')[0]
    voisins = [f for f in Formulaires(page).forms if '/associes/' in (f['attrs'].get('action') or '') or f"{SOC}/{'deficits_is' if regime == 'IS' else 'reliquat_39c'}" in (
        f['attrs'].get('action') or '')]
    assert len(voisins) >= 2 and all('réponses non enregistrées' in f['attrs']['data-nav-voisin'] for f in voisins)

@pytest.mark.parametrize('stock', STOCKS)
def test_chaque_suppression_annonce_la_perte_dans_sa_question(app_test, db_test, stock):
    _societe(db_test, regime_fiscal=STOCKS[stock][0])
    STOCKS[stock][3]()
    app_test.post(f'/societes/{SOC}/associes/enregistrer', data={'nom_complet': 'Fictif Associé', 'nb_parts': '10'})
    demandes = [f['attrs'] for f in Formulaires(app_test.get(FICHE).get_data(as_text=True)).forms if 'confirm(' in (f['attrs'].get('onsubmit') or '')
                and 'data-nav-voisin' in f['attrs']]
    assert len(demandes) == 2
    for attrs in demandes:
        assert attrs['data-nav-alerte'].endswith('elles seront perdues.') and "confirm((this.dataset.navPerte || '') + 'Supprimer" in attrs['onsubmit']
