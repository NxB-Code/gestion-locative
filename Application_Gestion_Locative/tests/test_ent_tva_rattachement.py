"""Documentation retirée de la version publique."""
import re
from datetime import date
from pathlib import Path

import pytest

from tests.ec1a_outils import lecture, regler_calendrier, societe as semer_societe, sql

RACINE = Path(__file__).resolve().parent.parent
JOUR = date(2027, 3, 1)

JOURS_SIMULES = [date(2026, 6, 15), date(2026, 12, 15), date(2027, 1, 15)]

@pytest.fixture(params=JOURS_SIMULES, ids=['milieu_d_annee', 'decembre', 'janvier'])
def jour_simule(request, monkeypatch):
    monkeypatch.setitem(globals(), 'JOUR', request.param)
    return request.param
LIBRE = 'SOC-LIBRE-A'
MESSAGE = ("Assujettissement à la TVA à vérifier : le référentiel dit cette société redevable de la TVA, "
           "la case de la fiche n'est pas cochée.")

FICHE = {
    'TAMARIX': ('SCI', '2072-IR'),
    'SAULE': ('SCI', 'IS'),
    'LMNP': ('Entreprise individuelle', 'LMNP'),
}

def _rattachee(db, ident, cle, case=0):
    """Documentation retirée de la version publique."""
    forme, regime_2026 = FICHE[cle]
    semer_societe(db, ident, regime_2026=regime_2026, forme=forme)
    regler_calendrier(db, ident, cle)
    sql(db, "UPDATE societes SET assujetti_tva = ? WHERE id_societe = ?", (case, ident))

def _sans_reglage(db, ident, cle='SAULE', case=0):
    """Documentation retirée de la version publique."""
    forme, regime_2026 = FICHE[cle]
    semer_societe(db, ident, regime_2026=regime_2026, forme=forme)
    sql(db, "UPDATE societes SET assujetti_tva = ? WHERE id_societe = ?", (case, ident))

def _concernee(ident, case):
    from db.tva_exigibilite import societe_concernee_tva
    return societe_concernee_tva({'id_societe': ident, 'assujetti_tva': case})

def _alertes(id_societe=None):
    from db.alertes import get_toutes_alertes, vider_cache_alertes
    vider_cache_alertes()
    return [a for a in get_toutes_alertes(id_societe=id_societe, aujourd_hui=JOUR)
            if a.get('type_signal') == 'assujettissement_tva']

def _case(db, ident):
    return sql(db, "SELECT assujetti_tva FROM societes WHERE id_societe = ?", (ident,))[0][0]

def test_la_liste_des_redevables_est_des_cles_du_referentiel():
    from db.rattachement_referentiel import cles_admises
    from db.tva_periodicite import ENTITES_REDEVABLES_REFERENTIEL, PERIODICITES_PROPOSEES
    assert ENTITES_REDEVABLES_REFERENTIEL == ('SAULE', 'LMNP')
    assert set(ENTITES_REDEVABLES_REFERENTIEL) <= set(cles_admises())
    assert set(ENTITES_REDEVABLES_REFERENTIEL) == set(PERIODICITES_PROPOSEES)

@pytest.mark.parametrize('cle', ['LMNP', 'SAULE'])
def test_concernee_par_le_rattachement(db_test, cle):
    _rattachee(db_test, LIBRE, cle, case=0)
    _sans_reglage(db_test, 'SOC-LIBRE-B', case=0)
    _rattachee(db_test, 'SOC-LIBRE-C', 'TAMARIX', case=0)
    _rattachee(db_test, 'SOC-LIBRE-D', 'SAULE' if cle == 'LMNP' else 'LMNP', case=1)
    _sans_reglage(db_test, 'SOC-LIBRE-E', case=1)
    assert _concernee(LIBRE, 0) is True
    assert _concernee('SOC-LIBRE-B', 0) is False
    assert _concernee('SOC-LIBRE-C', 0) is False
    assert _concernee('SOC-LIBRE-D', 1) is True
    assert _concernee('SOC-LIBRE-E', 1) is True
    assert _concernee('SOC-LIBRE-C', 1) is True

def test_identifiant_d_origine_sans_reglage_non_concerne(db_test):
    _sans_reglage(db_test, 'BIC', 'LMNP', case=0)
    _sans_reglage(db_test, 'Le Saule', 'SAULE', case=0)
    assert _concernee('BIC', 0) is False
    assert _concernee('Le Saule', 0) is False
    assert _concernee('BIC', 1) is True

def test_rattachement_non_retenu_ne_concerne_pas(db_test, jour_simule):

    semer_societe(db_test, 'SOC-DISCORDANTE', regime_2026='2072-IR', forme='SCI')
    regler_calendrier(db_test, 'SOC-DISCORDANTE', 'SAULE')

    _rattachee(db_test, 'SOC-DOUBLON-1', 'LMNP')
    _rattachee(db_test, 'SOC-DOUBLON-2', 'LMNP')

    _sans_reglage(db_test, 'SOC-AUCUN')
    regler_calendrier(db_test, 'SOC-AUCUN', 'aucun')
    for ident in ('SOC-DISCORDANTE', 'SOC-DOUBLON-1', 'SOC-DOUBLON-2', 'SOC-AUCUN'):
        assert _concernee(ident, 0) is False, ident
    assert [a['id_societe'] for a in _alertes()] == []

def test_redevable_au_referentiel_accepte_une_connexion_et_les_valeurs_vides(db_test):
    from db.tva_periodicite import redevable_au_referentiel
    _rattachee(db_test, LIBRE, 'SAULE')
    _sans_reglage(db_test, 'SOC-LIBRE-B')
    conn = lecture(db_test)
    try:
        assert redevable_au_referentiel(LIBRE, conn) is True
        assert redevable_au_referentiel('SOC-LIBRE-B', conn) is False
        assert redevable_au_referentiel('SOC-INCONNUE', conn) is False
    finally:
        conn.close()
    assert redevable_au_referentiel(LIBRE) is True
    assert redevable_au_referentiel('') is False and redevable_au_referentiel(None) is False

def test_alerte_assujettissement_suit_le_rattachement(db_test, jour_simule):
    _rattachee(db_test, LIBRE, 'LMNP', case=0)
    _sans_reglage(db_test, 'SOC-LIBRE-B', case=0)
    _sans_reglage(db_test, 'BIC', 'LMNP', case=0)
    _sans_reglage(db_test, 'Le Saule', 'SAULE', case=0)
    _rattachee(db_test, 'SOC-LIBRE-C', 'TAMARIX', case=0)
    _rattachee(db_test, 'SOC-LIBRE-D', 'SAULE', case=1)
    alertes = _alertes()
    assert [a['id_societe'] for a in alertes] == [LIBRE]
    a = alertes[0]
    assert (a['severite'], a['categorie'], a['message'], a['lien']) == (
        'avertissement', 'conformite', MESSAGE, f'/societes/{LIBRE}/modifier#assujetti_tva')
    assert [x['id_societe'] for x in _alertes(LIBRE)] == [LIBRE]
    assert _alertes('SOC-LIBRE-B') == [] and _alertes('BIC') == []
    from db.alertes import get_alertes_assujettissement_tva
    brut = get_alertes_assujettissement_tva()
    assert [(x['id_societe'], x['type'], x['severite'], x['message']) for x in brut] == [
        (LIBRE, 'assujettissement_a_verifier', 'avertissement', MESSAGE)]
    assert get_alertes_assujettissement_tva('BIC') == []

    sql(db_test, "UPDATE societes SET assujetti_tva = 1 WHERE id_societe = ?", (LIBRE,))
    assert _alertes() == []
    sql(db_test, "UPDATE societes SET assujetti_tva = 0 WHERE id_societe = ?", (LIBRE,))
    assert [a['id_societe'] for a in _alertes()] == [LIBRE]
    regler_calendrier(db_test, LIBRE, '')
    assert _alertes() == []

FICHIERS_DU_LOT = ('db/tva_periodicite.py', 'db/tva_exigibilite.py', 'db/alertes.py',
                   'db/rattachement_referentiel.py', 'db/migration_ent_reprise_rattachement.py')

def test_la_case_n_est_jamais_ecrite_par_le_lot():
    for chemin in FICHIERS_DU_LOT:
        source = (RACINE / chemin).read_text(encoding='utf-8')
        assert not re.search(r"(UPDATE\s+societes\s+SET[^;\"']*\bassujetti_tva\b)", source, re.IGNORECASE | re.DOTALL), chemin
        assert not re.search(r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+societes\b[^;]{0,800}?\bassujetti_tva\b", source,
                             re.IGNORECASE | re.DOTALL), chemin
        assert not re.search(r"\bassujetti_tva\s*=\s*\?", source, re.IGNORECASE), chemin

    source = (RACINE / 'db/alertes.py').read_text(encoding='utf-8')
    assert 'COALESCE(assujetti_tva, 0) = 0' in source

def test_aucun_calcul_ne_change(db_test, jour_simule):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import societe_assujettie
    _sans_reglage(db_test, LIBRE, 'SAULE', case=0)
    _sans_reglage(db_test, 'SOC-LIBRE-B', 'LMNP', case=1)
    _sans_reglage(db_test, 'SOC-LIBRE-C', 'TAMARIX', case=None)

    def calculs():
        conn = lecture(db_test)
        try:
            return {i: societe_assujettie(conn, i) for i in (LIBRE, 'SOC-LIBRE-B', 'SOC-LIBRE-C', 'SOC-INCONNUE')}
        finally:
            conn.close()

    avant = calculs()
    assert avant == {LIBRE: False, 'SOC-LIBRE-B': True, 'SOC-LIBRE-C': False, 'SOC-INCONNUE': False}
    assert _concernee(LIBRE, 0) is False
    regler_calendrier(db_test, LIBRE, 'SAULE')
    regler_calendrier(db_test, 'SOC-LIBRE-B', 'LMNP')
    regler_calendrier(db_test, 'SOC-LIBRE-C', 'TAMARIX')
    assert _concernee(LIBRE, 0) is True
    assert [a['id_societe'] for a in _alertes()] == [LIBRE]
    assert calculs() == avant
    assert (_case(db_test, LIBRE), _case(db_test, 'SOC-LIBRE-B'), _case(db_test, 'SOC-LIBRE-C')) == (0, 1, None)
