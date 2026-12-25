"""Documentation retirée de la version publique."""
import copy

import pytest

from tests.ir4_outils import ADRESSE_LOG, N, N1, SOC, semer_variante, sql
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import ROUTES, _alertes, _creer, _geste, _html, _ligne, _ligne_cle, _n, _poster, _soupe, _suivre
from tests.test_ir4b_ecran_vide import _geste as _geste_offre, _repondre, _semer_c22

TABLES_DES_CLES = ('cles_repartition', 'cles_repartition_parts', 'charges_communes_cles')
GESTE_INCONNU = ("Cette action n'est pas reconnue par le logiciel : rien n'a été enregistré. Rechargez la page de la "
                 "déclaration 2072, puis refaites votre choix avec les boutons de la page.")

def _journal(db):
    return sql(db, "SELECT type_action, entite_type, entite_id, description, detail_avant, detail_apres, id_societe "
                   "FROM journal_audit ORDER BY id_action")

def _dernier_id(db):
    return sql(db, "SELECT COALESCE(MAX(id_action), 0) FROM journal_audit")[0][0]

def _amorcer(app, db):
    """Documentation retirée de la version publique."""
    assert app.get(f'{ROUTES}?annee={N}').status_code == 200
    return _dernier_id(db)

class _Suivi:
    """Documentation retirée de la version publique."""

    def __init__(self, db, dernier_id):
        self.db, self.dernier = db, dernier_id

    def nouvelles(self):
        neuves = [ligne for ligne in sql(self.db, "SELECT id_action, type_action, entite_type, entite_id, description, "
                                                  "detail_avant, detail_apres, id_societe FROM journal_audit "
                                                  "WHERE id_action > ? ORDER BY id_action", (self.dernier,))]
        if neuves:
            self.dernier = neuves[-1][0]
        return [tuple(ligne[1:]) for ligne in neuves]

def _etat(db):
    """Documentation retirée de la version publique."""
    return [sql(db, f"SELECT * FROM {table} ORDER BY 1, 2") for table in TABLES_DES_CLES] + [_journal(db)]

def test_les_gestes_sur_une_cle_ecrivent_chacun_une_ligne_de_journal_exacte(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    suivi = _Suivi(db_test, _amorcer(app_test, db_test))
    _suivre(app_test, _creer(app_test, 'Surfaces', 'Deux immeubles', B2='50', LOG='50'))
    id_cle = str(sql(db_test, "SELECT id_cle FROM cles_repartition")[0][0])
    assert suivi.nouvelles() == [('creation', 'cle_repartition', id_cle, "Clé de répartition « Surfaces » créée", '',
                                  'B2 50 %, LOG 50 %', SOC)]
    soupe = _soupe(app_test)
    renommer = _ligne_cle(soupe, 'Surfaces').select_one('form[data-testid="fiscal-2072-cle-renommer"]')
    _suivre(app_test, _poster(app_test, renommer, nom='Surfaces B2-LOG', note='Note 2'))
    assert suivi.nouvelles() == [('modification', 'cle_repartition', id_cle, "Clé de répartition « Surfaces » modifiée",
                                  'nom : Surfaces ; note : Deux immeubles', 'nom : Surfaces B2-LOG ; note : Note 2', SOC)]
    soupe = _soupe(app_test)
    memes = _ligne_cle(soupe, 'Surfaces B2-LOG').select_one('form[data-testid="fiscal-2072-cle-renommer"]')
    assert _alertes(_suivre(app_test, _poster(app_test, memes))) == ['Clé modifiée.']
    assert suivi.nouvelles() == []
    _suivre(app_test, _geste(app_test, soupe, 'Surfaces B2-LOG', 'archiver'))
    assert suivi.nouvelles() == [('modification', 'cle_repartition', id_cle, "Clé de répartition « Surfaces B2-LOG » archivée",
                                  '', '', SOC)]
    _suivre(app_test, _geste(app_test, _soupe(app_test), 'Surfaces B2-LOG', 'reactiver'))
    assert suivi.nouvelles() == [('modification', 'cle_repartition', id_cle, "Clé de répartition « Surfaces B2-LOG » réactivée",
                                  '', '', SOC)]
    soupe = _soupe(app_test)
    taxe = _ligne(soupe, 'D-TF-COM').select_one('form')
    choisie = next(o['value'] for o in taxe.select('select option') if _n(o.get_text()) == 'Surfaces B2-LOG')
    _suivre(app_test, _poster(app_test, taxe, id_cle=choisie))
    assert suivi.nouvelles() == [('modification', 'cle_repartition', 'D-TF-COM',
                                  f"Clé de répartition de Libelle ({N}) : Parts égales → Surfaces B2-LOG",
                                  'Parts égales', 'Surfaces B2-LOG', SOC)]
    soupe = _soupe(app_test)
    _suivre(app_test, _poster(app_test, _ligne(soupe, 'D-TF-COM').select_one('form'), id_cle=''))
    assert suivi.nouvelles() == [('modification', 'cle_repartition', 'D-TF-COM',
                                  f"Clé de répartition de Libelle ({N}) : Surfaces B2-LOG → Parts égales",
                                  'Surfaces B2-LOG', 'Parts égales', SOC)]
    soupe = _soupe(app_test)
    suite = _suivre(app_test, _poster(app_test, _ligne(soupe, 'D-TF-COM').select_one('form'), id_cle=''))
    assert _alertes(suite) == ['Rien à changer : cette clé est déjà appliquée.'] and suivi.nouvelles() == []

def test_la_reponse_sur_un_immeuble_vide_est_journalisee_en_entite_bien_sur_le_bien_principal(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_c22(db_test)
    suivi = _Suivi(db_test, _amorcer(app_test, db_test))
    _suivre(app_test, _repondre(app_test, 'GAR0', 'offert'))
    assert suivi.nouvelles() == [('modification', 'bien', 'GAR0',
                                  f"Immeuble {ADRESSE_LOG} : offert à la location en {N} (déclaré par le bailleur)",
                                  '', 'offert', SOC)]
    suite = _soupe(app_test)
    _suivre(app_test, _poster(app_test, _geste_offre(suite, 'GAR0', ''), offre=''))
    assert suivi.nouvelles() == [('modification', 'bien', 'GAR0',
                                  f"Immeuble {ADRESSE_LOG} : réponse retirée en {N} (déclaré par le bailleur)",
                                  'offert', '', SOC)]
    _suivre(app_test, _repondre(app_test, 'GAR0', 'non_offert'))
    assert suivi.nouvelles() == [('modification', 'bien', 'GAR0',
                                  f"Immeuble {ADRESSE_LOG} : non offert à la location en {N} (déclaré par le bailleur)",
                                  '', 'non_offert', SOC)]
    meme = _suivre(app_test, _poster(app_test, _geste_offre(_soupe(app_test), 'GAR0', ''), offre='non_offert'))
    assert _alertes(meme) == ['Rien à changer : cette réponse est déjà enregistrée.'] and suivi.nouvelles() == []
    _suivre(app_test, _poster(app_test, _geste_offre(_soupe(app_test), 'GAR0', ''), offre=''))
    assert suivi.nouvelles() == [('modification', 'bien', 'GAR0',
                                  f"Immeuble {ADRESSE_LOG} : réponse retirée en {N} (déclaré par le bailleur)",
                                  'non_offert', '', SOC)]

def test_un_refus_n_ecrit_aucune_ligne_de_journal_ni_de_choix(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_c22(db_test)
    _amorcer(app_test, db_test)
    avant = _etat(db_test)
    formulaire = _geste_offre(_soupe(app_test), 'GAR0', 'offert')
    refus = [
        (_poster(app_test, formulaire, id_bien='B2'), f"Cet immeuble n'est pas vide toute l'année {N} : il n'y a rien à déclarer."),
        (_poster(app_test, formulaire, offre='peut-etre'), "Réponse inconnue : rien n'a été enregistré."),
        (_creer(app_test, '', B2='100'), "Donnez un nom à la clé."),
        (_creer(app_test, 'X', B2='abc'), "Le pourcentage « abc » n'est pas lisible."),
        (app_test.post(f'{ROUTES}/cle-charge', data={'annee': str(N), 'origine': 'depense', 'id_origine': 'D-INCONNUE', 'id_cle': ''}),
         "Cette charge ne se répartit pas."),
        (app_test.post(f'{ROUTES}/cle-charge', data={'annee': str(N), 'origine': 'depense', 'id_origine': 'D-TF-COM', 'id_cle': '999'}),
         "Clé inconnue pour cette société."),
        (app_test.post(f'{ROUTES}/cles/999', data={'annee': str(N), 'action': 'archiver'}), "Clé inconnue pour cette société."),
    ]
    for reponse, message in refus:
        assert reponse.status_code == 200 and message in _alertes(_html(reponse)), message
    assert _etat(db_test) == avant

@pytest.mark.parametrize('donnees', [{'action': 'xyz'}, {'action': ''}, {}], ids=['xyz', 'vide', 'absente'])
def test_geste_inconnu_message_entier_et_rien_d_ecrit(app_test, db_test, donnees):
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', B2='50', LOG='50'))
    id_cle = sql(db_test, "SELECT id_cle FROM cles_repartition")[0][0]
    avant = _etat(db_test)
    reponse = app_test.post(f'{ROUTES}/cles/{id_cle}', data={'annee': str(N), **donnees}, follow_redirects=True)
    assert GESTE_INCONNU in _alertes(_html(reponse))
    assert _etat(db_test) == avant
    assert sql(db_test, "SELECT nom, archive FROM cles_repartition") == [('Surfaces', 0)]

CORPS = {
    'cle-charge': {'origine': 'depense', 'id_origine': 'D-TF-COM', 'id_cle': ''},
    'cles': {'nom': 'X', 'part_B2': '100'},
    'cles/1': {'action': 'archiver'},
    'immeuble-offre': {'id_bien': 'GAR0', 'offre': 'non_offert'},
}

def _devenir_is(db):
    sql(db, "UPDATE societes SET regime_fiscal = 'IS' WHERE id_societe = ?", (SOC,))

def _devenir_indivision(db):
    sql(db, "UPDATE societes SET forme_juridique = 'Indivision' WHERE id_societe = ?", (SOC,))

GARDES = [
    ('societe_is', _devenir_is, SOC, str(N), "La déclaration 2072 ne concerne que les sociétés au régime IR."),
    ('indivision', _devenir_indivision, SOC, str(N), "Les clés de répartition ne concernent que la déclaration 2072."),
    ('sous_le_plancher', None, SOC, str(N1 - 1),
     f"La répartition de {N1 - 1} ne peut pas être modifiée : le logiciel ne contient pas de données avant le 01/01/{N1}."),
    ('annee_illisible', None, SOC, 'abc', "Année invalide."),
    ('societe_inconnue', None, 'SOC-INCONNUE', str(N), "Société introuvable."),
]

@pytest.mark.parametrize('route', sorted(CORPS))
@pytest.mark.parametrize('cas', GARDES, ids=[g[0] for g in GARDES])
def test_garde_de_chaque_route_message_entier_et_rien_d_ecrit(app_test, db_test, route, cas):
    """Documentation retirée de la version publique."""
    _semer_c22(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', B2='50', LOG='50'))
    _nom, preparer, id_societe, annee, message = cas
    if preparer:
        preparer(db_test)
    avant = _etat(db_test)
    reponse = app_test.post(f'/fiscal/2072/{id_societe}/{route}', data={'annee': annee, **CORPS[route]}, follow_redirects=True)
    assert message in _alertes(_html(reponse)), (route, _nom)
    assert _etat(db_test) == avant
    assert sql(db_test, "SELECT archive FROM cles_repartition") == [(0,)]

def test_post_force_sur_une_charge_d_une_ligne_fermee_refuse_comme_une_charge_non_admise(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.fiscal as rf
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', B2='50', LOG='50'))
    id_cle = str(sql(db_test, "SELECT id_cle FROM cles_repartition")[0][0])
    reel = rf.get_synthese_2072

    def falsifiee(*args, **kwargs):
        synthese = copy.deepcopy(reel(*args, **kwargs))
        for charge in synthese['charges_communes']['charges']:
            if (charge['origine'], str(charge['id'])) == ('depense', 'D-TF-COM'):
                charge['fermee'] = True
        return synthese
    monkeypatch.setattr(rf, 'get_synthese_2072', falsifiee)
    avant = _etat(db_test)
    reponse = app_test.post(f'{ROUTES}/cle-charge', data={'annee': str(N), 'origine': 'depense', 'id_origine': 'D-TF-COM', 'id_cle': id_cle})
    assert "Cette charge ne se répartit pas." in _alertes(_html(reponse))
    assert _etat(db_test) == avant and sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles") == [(0,)]
