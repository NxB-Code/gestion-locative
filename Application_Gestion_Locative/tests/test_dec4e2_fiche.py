"""Documentation retirée de la version publique."""
import re

import pytest

from db import is_taux_reduit as itr
from db.fiscal.regimes_fiscaux import REGIMES_FISCAUX
from tests.ec1a_outils import societe as semer_societe
from tests.ec1a_outils import sql

IDENT = 'SOC-IS'

def _page(client, ident):
    reponse = client.get(f'/societes/{ident}/modifier')
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _fieldset(html):
    trouve = re.search(r'<fieldset id="capital_libere">.*?</fieldset>', html, re.S)
    return trouve.group(0) if trouve else None

def _radios(champ):
    return [(re.search(r'value="([^"]*)"', i).group(1), bool(re.search(r'\bchecked\b', i)))
            for i in re.findall(r'<input[^>]*type="radio"[^>]*>', champ)]

def _lignes(db):
    return sql(db, "SELECT valeur, id_societe FROM parametres WHERE cle = 'is_capital_libere' ORDER BY id_societe")

def _journal(db):
    return sql(db, "SELECT entite_id FROM journal_audit WHERE type_action = 'capital_libere_enregistre'")

def test_e1_une_societe_a_l_is_montre_trois_boutons_l_aide_et_l_alerte_sous_la_periodicite_tva(app_test, db_test):
    semer_societe(db_test, IDENT, regime_2026='IS', regime='IS', forme='SCI')
    html = _page(app_test, IDENT)
    champ = _fieldset(html)
    assert champ and _radios(champ) == [('', True), ('oui', False), ('non', False)]
    for ident in ('capital_libere_a_renseigner', 'capital_libere_oui', 'capital_libere_non'):
        assert html.count(f'id="{ident}"') == 1 and f'for="{ident}"' in champ
    aide = itr.aide_sans_reponse()
    assert aide.replace("'", '&#39;') in champ or aide in champ
    assert 'id="capital_libere_sans_reponse"' in champ
    entre = html[html.index('<fieldset id="periodicite_tva">'):html.index('<fieldset id="capital_libere">')]
    assert entre.count('<fieldset') == 1

def test_r_outil_8_le_taux_du_texte_d_aide_est_lu_dans_le_referentiel_jamais_ecrit_en_dur(app_test, db_test, monkeypatch):
    monkeypatch.setitem(REGIMES_FISCAUX['IS'], 'taux_is_reduit', 11)
    semer_societe(db_test, IDENT, regime_2026='IS', regime='IS', forme='SCI')
    champ = _fieldset(_page(app_test, IDENT))
    assert 'taux réduit de 11 %' in champ and 'taux réduit de 15 %' not in champ
    assert 'taux réduit de 11 %' in itr.aide_sans_reponse()
    monkeypatch.setitem(REGIMES_FISCAUX['IS'], 'taux_is_reduit', 12.5)
    assert 'taux réduit de 12.5 %' in itr.aide_sans_reponse()

@pytest.mark.parametrize('regime_2026,regime', [('IR', 'IR'), ('LMNP', 'LMNP'), ('Micro-foncier', 'Micro-foncier'), ('', ''),
                                                ('2072-IR', ''), ('IR', 'IS')])
def test_e4_une_societe_hors_is_n_a_ni_le_bloc_ni_l_alerte_ni_le_texte(app_test, db_test, regime_2026, regime):
    """Documentation retirée de la version publique."""
    semer_societe(db_test, 'SOC-X', regime_2026=regime_2026, regime=regime, forme='SCI')
    html = _page(app_test, 'SOC-X')
    assert 'capital_libere' not in html and 'taux réduit' not in html

@pytest.mark.parametrize('regime_2026,regime', [('IS', 'IR'), ('', 'IS'), ('2065-IS', '')])
def test_e5_le_regime_effectif_a_l_is_montre_le_champ_suffixe_is_compris(app_test, db_test, regime_2026, regime):
    """Documentation retirée de la version publique."""
    semer_societe(db_test, IDENT, regime_2026=regime_2026, regime=regime, forme='SCI')
    assert _fieldset(_page(app_test, IDENT))

def test_e9_le_refus_d_un_autre_champ_reaffiche_le_choix_poste_et_l_alerte_reste_car_rien_n_est_enregistre(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_societe(db_test, IDENT, regime_2026='IS', regime='IS', forme='SCI')
    reponse = app_test.post(f'/societes/{IDENT}/modifier', data={'nom_societe': 'SCI RENOMMEE', 'assujetti_tva': '1', 'capital_libere': 'oui',
                                                                'date_cloture_exercice': 'pas une date'})
    assert reponse.status_code == 200
    champ = _fieldset(reponse.get_data(as_text=True))
    assert [v for v, coche in _radios(champ) if coche] == ['oui']
    assert 'capital_libere_sans_reponse' in champ
    assert _lignes(db_test) == [] and _journal(db_test) == []

def test_r_outil_7_une_lecture_en_echec_se_lit_a_renseigner_jamais_oui_et_l_alerte_reste(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    semer_societe(db_test, IDENT, regime_2026='IS', regime='IS', forme='SCI')
    sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('is_capital_libere', 'oui', ?)", (IDENT,))
    assert [v for v, coche in _radios(_fieldset(_page(app_test, IDENT))) if coche] == ['oui']

    def en_echec(*args, **kw):
        raise RuntimeError('base illisible')
    monkeypatch.setattr(itr, 'capital_libere', en_echec)
    champ = _fieldset(_page(app_test, IDENT))
    assert [v for v, coche in _radios(champ) if coche] == [itr.A_RENSEIGNER] and 'capital_libere_sans_reponse' in champ

def test_r_outil_7_une_valeur_none_se_valide_a_renseigner_jamais_oui():
    """Documentation retirée de la version publique."""
    assert itr.valider_capital_libere(None) == itr.A_RENSEIGNER == ''
    assert itr.valider_capital_libere('  OUI ') == 'oui' and itr.valider_capital_libere('') == ''
    assert itr.capital_libere(None) == '' and itr.capital_libere('') == ''
    with pytest.raises(itr.CapitalLibereRefuse):
        itr.valider_capital_libere('peut-être')
