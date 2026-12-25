"""Documentation retirée de la version publique."""
import json
import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from db.revision_irl import (
    TERRITOIRES, appliquer_revision, calcul_ratio, migrer_notification_irl, migrer_revision_irl,
)
from tests.test_lot_b6_sauvegarde_avant_migration import (   # noqa: F401  (fixtures importees)
    _a_la_table, _avant_migration, _ids_traces, _sql, base, dest,
)
from tests.test_revision_irl_serie import calc, contrat, horloge_fixee, snapshot   # noqa: F401

SERIE_ATTENDUE = {
    (2021, 'T1'): ('130.69', '130.69', '130.69'), (2021, 'T2'): ('131.12', '131.12', '131.12'),
    (2021, 'T3'): ('131.67', '131.67', '131.67'), (2021, 'T4'): ('132.62', '132.62', '132.62'),
    (2022, 'T1'): ('133.93', '133.93', '133.93'), (2022, 'T2'): ('135.84', '135.84', '135.84'),
    (2022, 'T3'): ('136.27', '134.30', '134.96'), (2022, 'T4'): ('137.26', '135.27', '135.93'),
    (2023, 'T1'): ('138.61', '136.60', '137.27'), (2023, 'T2'): ('140.59', '138.55', '139.23'),
    (2023, 'T3'): ('141.03', '136.98', '138.33'), (2023, 'T4'): ('142.06', '137.97', '139.32'),
    (2024, 'T1'): ('143.46', '139.33', '140.70'), (2024, 'T2'): ('145.17', '143.07', '143.77'),
    (2024, 'T3'): ('144.51', '140.36', '141.74'), (2024, 'T4'): ('144.64', '140.48', '141.86'),
    (2025, 'T1'): ('145.47', '141.28', '142.67'), (2025, 'T2'): ('146.68', '144.56', '145.27'),

    (2025, 'T3'): ('145.77', '141.58', '142.97'), (2025, 'T4'): ('145.78', '141.59', '142.98'),
    (2026, 'T1'): ('146.60', '142.38', '143.78'), (2026, 'T2'): ('148.37', '146.22', '146.94'),

    (2026, 'T3'): ('148.06', '143.80', '145.21'),
}
CAP_BOUCLIER = {'continental': Decimal('0.035'), 'corse': Decimal('0.02'), 'article73': Decimal('0.025')}
ORDRE = ('continental', 'corse', 'article73')
TRIMESTRES = ('T1', 'T2', 'T3', 'T4')

def _serie(db_path):
    return {(t, q, a): v for t, q, a, v in _sql(
        db_path, "SELECT territoire, trimestre, annee, valeur FROM series_irl_verifiees")}

def test_serie_verifiee_est_exactement_le_tableau_de_controle(db_test):
    attendu = {(territoire, trimestre, annee): valeur
               for (annee, trimestre), valeurs in SERIE_ATTENDUE.items()
               for territoire, valeur in zip(ORDRE, valeurs)}
    assert _serie(db_test) == attendu
    assert len(attendu) == len(SERIE_ATTENDUE) * 3

def test_serie_verifiee_toutes_lignes_marquees_verifiees_et_sourcees_insee(db_test):
    lignes = _sql(db_test, "SELECT verifie, source, publie_le FROM series_irl_verifiees")
    assert len(lignes) == len(SERIE_ATTENDUE) * 3
    assert all(v == 1 and s.startswith('https://www.insee.fr/fr/statistiques/') and p for v, s, p in lignes)

def test_bouclier_la_serie_ne_depasse_jamais_le_plafond_de_son_territoire(db_test):
    """Documentation retirée de la version publique."""
    serie = _serie(db_test)

    def variation(territoire, annee, trimestre):
        return Decimal(serie[(territoire, trimestre, annee)]) / Decimal(serie[(territoire, trimestre, annee - 1)]) - 1

    for territoire in ORDRE:
        for annee, trimestre in [(2022, 'T3'), (2022, 'T4')] + [(2023, q) for q in TRIMESTRES] + [(2024, 'T1')]:
            assert variation(territoire, annee, trimestre) <= CAP_BOUCLIER[territoire], (territoire, annee, trimestre)
    assert variation('corse', 2024, 'T2') > CAP_BOUCLIER['corse']
    assert variation('article73', 2024, 'T2') > CAP_BOUCLIER['article73']
    assert round(variation('continental', 2024, 'T2') * 100, 2) == Decimal('3.26')

def test_les_trois_series_sont_communes_jusqu_au_t2_2022(db_test):
    serie = _serie(db_test)
    for annee, trimestre in [(2021, q) for q in TRIMESTRES] + [(2022, 'T1'), (2022, 'T2')]:
        assert len({serie[(t, trimestre, annee)] for t in ORDRE}) == 1, (annee, trimestre)
    assert len({serie[(t, 'T3', 2022)] for t in ORDRE}) == 3

def test_graine_des_indices_historiques_egale_la_serie_continentale(db_test):
    """Documentation retirée de la version publique."""
    serie = _serie(db_test)
    lignes = _sql(db_test, "SELECT trimestre, annee, valeur FROM indices_irl WHERE type_indice='IRL' AND annee BETWEEN 2022 AND 2025")
    assert len(lignes) == 14
    for trimestre, annee, valeur in lignes:
        assert Decimal(str(valeur)) == Decimal(serie[('continental', trimestre, annee)]), (trimestre, annee)

def _motif(db_path, **kw):
    with pytest.raises(ValueError) as erreur:
        calc(db_path, **kw)
    return str(erreur.value)

@pytest.mark.parametrize('annee_absente', [2025, 2026], ids=['indice_de_reference', 'indice_nouveau'])
def test_trimestre_absent_refuse_en_le_nommant_et_en_donnant_l_issue(contrat, annee_absente):
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=?", (annee_absente,))
    avant = snapshot(contrat)
    motif = _motif(contrat)
    assert f'T2-{annee_absente}' in motif and 'manquant' in motif
    assert TERRITOIRES['continental'][1] in motif
    assert 'INSEE' in motif and 'Références du bail' in motif and 'publication' in motif and 'lien' in motif
    assert snapshot(contrat) == avant

def test_aucun_repli_sur_la_table_modifiable_des_indices(contrat):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
        c.execute("INSERT OR REPLACE INTO indices_irl VALUES ('IRL-T2-2026','IRL','T2',2026,104.0,4.0)")
        c.execute("INSERT OR REPLACE INTO indices_irl VALUES ('IRL-T2-2025','IRL','T2',2025,100.0,1.0)")
    assert 'T2-2026' in _motif(contrat)

def test_aucun_repli_sur_un_indice_non_verifie(contrat):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET verifie=0 WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    assert 'T2-2026' in _motif(contrat)

def test_aucun_repli_sur_un_autre_territoire_ni_un_autre_trimestre(contrat):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM series_irl_verifiees WHERE territoire='corse' AND annee=2026")
        c.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES ('continental','T1',2026,'104','2026-04-15','https://www.insee.fr/x',1)")
        c.execute("UPDATE contrats_revision_irl SET territoire='corse' WHERE id_locataire='LA'")
    assert 'Corse' in _motif(contrat) and 'T2-2026' in _motif(contrat)

def test_le_post_sans_indice_est_refuse_sans_ecriture(contrat, app_test):
    p = calc(contrat)
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    avant = snapshot(contrat)
    reponse = app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']}, follow_redirects=True)
    assert 'T2-2026' in reponse.get_data(as_text=True)
    assert snapshot(contrat) == avant

def test_l_ecran_dit_quel_trimestre_manque_et_ou_le_saisir(contrat, app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    page = app_test.get('/revision').get_data(as_text=True)
    assert 'IRL Métropole hors Corse T2-2026 manquant' in page
    assert 'Compléter un indice territorial vérifié' in page
    assert '/revision/LA/references' in page
    formulaire = app_test.get('/revision/LA/references').get_data(as_text=True)
    assert 'Compléter un indice territorial vérifié sur l’INSEE' in formulaire and 'name="source"' in formulaire

def _indice(**surcharge):
    donnees = dict(operation='indice', territoire='continental', trimestre='T2', annee='2026', valeur='104',
                   publie_le='2026-07-15', source='https://www.insee.fr/fr/statistiques/fixture', verifie='1')
    donnees.update(surcharge)
    return donnees

def _nb_lignes(db_path):
    return _sql(db_path, "SELECT COUNT(*) FROM series_irl_verifiees")[0][0]

def test_saisir_l_indice_manquant_debloque_la_revision_et_est_journalise(contrat, app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    _motif(contrat)
    reponse = app_test.post('/revision/LA/references', data=_indice())
    assert reponse.status_code == 302
    ligne = _sql(contrat, "SELECT valeur, publie_le, source, verifie FROM series_irl_verifiees "
                          "WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    assert ligne == [('104', '2026-07-15', 'https://www.insee.fr/fr/statistiques/fixture', 1)]
    assert calc(contrat)['nouveau_loyer'] == 104000
    journal = _sql(contrat, "SELECT description, detail_avant, detail_apres FROM journal_audit WHERE type_action='revision_irl_indice'")
    assert len(journal) == 1 and 'T2-2026' in journal[0][0] and 'Remplace' not in journal[0][0]
    assert journal[0][1] == '' and '104' in journal[0][2]

def test_corriger_un_indice_deja_verifie_est_journalise_avec_l_ancienne_valeur(contrat, app_test):
    reponse = app_test.post('/revision/LA/references', data=_indice(valeur='105'))
    assert reponse.status_code == 302
    journal = _sql(contrat, "SELECT description, detail_avant FROM journal_audit WHERE type_action='revision_irl_indice'")
    assert len(journal) == 1 and 'Remplace une valeur déjà vérifiée' in journal[0][0]
    assert journal[0][1].startswith('104 (2026-07-15')

@pytest.mark.parametrize('surcharge', [
    dict(source='https://example.org/insee'), dict(source='http://www.insee.fr/x'), dict(source=''),
    dict(source='https://www.insee.fr.evil.test/x'), dict(verifie=''),
    dict(publie_le='2099-01-01'), dict(publie_le='2026-06-30'), dict(publie_le='2026-04-01'),
    dict(valeur='104.123'), dict(valeur='0'), dict(valeur='-5'), dict(valeur='abc'), dict(valeur=''),
    dict(trimestre='T5'), dict(territoire='mars'), dict(annee='1999'), dict(annee='2099'),
], ids=['hors_insee', 'http', 'source_vide', 'faux_domaine', 'non_verifie', 'publication_future',
        'publication_fin_de_trimestre', 'publication_avant_fin', 'trois_decimales', 'zero', 'negatif',
        'texte', 'valeur_vide', 'trimestre_inconnu', 'territoire_inconnu', 'annee_trop_ancienne', 'annee_future'])
def test_saisie_d_indice_refusee_n_ecrit_rien(contrat, app_test, surcharge):
    """Documentation retirée de la version publique."""
    avant, serie = snapshot(contrat), sorted(_sql(contrat, "SELECT * FROM series_irl_verifiees"))
    reponse = app_test.post('/revision/LA/references', data={**_indice(valeur='777'), **surcharge})
    assert reponse.status_code == 200
    assert sorted(_sql(contrat, "SELECT * FROM series_irl_verifiees")) == serie and snapshot(contrat) == avant
    assert _sql(contrat, "SELECT COUNT(*) FROM journal_audit WHERE type_action='revision_irl_indice'")[0][0] == 0

def test_publication_le_mois_suivant_la_fin_du_trimestre_est_acceptee(contrat, app_test):
    """Documentation retirée de la version publique."""
    assert app_test.post('/revision/LA/references', data=_indice(annee='2025', valeur='100', publie_le='2025-07-01')).status_code == 302
    assert app_test.post('/revision/LA/references', data=_indice(annee='2025', valeur='100', publie_le='2025-06-30')).status_code == 200

@pytest.mark.parametrize('base_cts, ref, nouveau, attendu', [
    (5, 100, 50, 3),
    (15, 100, 50, 8),
    (100001, 100, 104, 104001),
    (100000, 105, 104, 99048),
    (100003, 100, 104, 104003),
    (3, 100, 115, 3),
], ids=['demi_pair', 'demi_impair', 'vers_le_haut', 'vers_le_bas', 'cas_ordinaire', 'sous_le_demi'])
def test_arrondi_au_centime_commercial(base_cts, ref, nouveau, attendu):
    assert calcul_ratio(base_cts, ref, nouveau)[0] == attendu

@pytest.mark.parametrize('ref, nouveau, taux', [('131.67', '136.27', 3.49), ('100', '104', 4.0), ('104', '100', -3.85)],
                         ids=['bouclier_t3_2022', 'hausse', 'baisse'])
def test_variation_en_pourcent_arrondie_a_deux_decimales_et_signee(ref, nouveau, taux):
    assert calcul_ratio(100000, ref, nouveau)[1] == taux

def test_variation_inversee_est_detectee():
    """Documentation retirée de la version publique."""
    assert calcul_ratio(100000, '100', '110')[0] == 110000
    assert calcul_ratio(100000, '110', '100')[0] == 90909

@pytest.mark.parametrize('base_cts, ref, nouveau', [(-1, 100, 104), (100.5, 100, 104), (100000, 0, 104),
                                                    (100000, 100, 0), (100000, 'x', 104), (100000, float('nan'), 104)],
                         ids=['negatif', 'fraction_de_centime', 'ref_zero', 'nouveau_zero', 'texte', 'nan'])
def test_ratio_refuse_les_entrees_invalides(base_cts, ref, nouveau):
    assert calcul_ratio(base_cts, ref, nouveau)[0] is None

def test_le_trimestre_et_l_annee_viennent_du_contrat_et_aucun_autre_ne_sert(contrat):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        for annee in (2024, 2025, 2026, 2027):
            for trimestre in TRIMESTRES:
                if (trimestre, annee) in (('T2', 2025), ('T2', 2026)):
                    continue
                c.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES ('continental',?,?,'999','2024-01-01','https://www.insee.fr/x',1)",
                          (trimestre, annee))
    p = calc(contrat)
    assert (p['trimestre_ref'], p['trimestre_nouveau'], p['irl_ref'], p['irl_nouveau']) == ('T2-2025', 'T2-2026', '100', '104')
    assert p['nouveau_loyer'] == 104000

def test_aucun_second_plafond_de_3_5_pour_cent(contrat):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET valeur='110' WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    p = calc(contrat)
    assert (p['nouveau_loyer'], p['variation_pct'], p['plafonne']) == (110000, 10.0, 0)

def test_l_apercu_d_habitation_ne_garde_rien_du_plafond_herite(contrat):
    """Documentation retirée de la version publique."""
    from db.loyers import get_revision_locataires
    with sqlite3.connect(contrat) as c:
        c.execute("INSERT OR REPLACE INTO indices_irl VALUES ('IRL-T2-2024','IRL','T2',2024,100.0,0)")
    p = calc(contrat)
    ligne = next(x for x in get_revision_locataires() if x['id_locataire'] == 'LA')
    assert ligne['plafonne_irl'] is False
    assert ligne['nouveau_loyer'] == p['nouveau_loyer'] == 104000
    assert ligne['variation_pct'] == p['variation_pct'] == 4.0

def test_ecran_de_renouvellement_ne_cite_plus_le_plafond_de_3_5_pour_cent():
    """Documentation retirée de la version publique."""
    import os
    chemin = os.path.join(os.path.dirname(__file__), '..', 'templates', 'bail_renouveler.html')
    with open(chemin, encoding='utf-8') as f:
        html = f.read()
    assert 'Pas de plafonnement' not in html
    assert 'renouvellement triennal' not in html
    assert 'id="boutonAppliquerLoyerIndexe"' in html

@pytest.mark.parametrize('today, accepte', [(date(2027, 8, 31), True), (date(2027, 9, 1), False), (date(2026, 9, 27), True)],
                         ids=['veille_du_premier_anniversaire', 'jour_du_premier_anniversaire', 'cas_courant'])
def test_non_retroactivite_au_dela_d_un_an_apres_l_echeance(contrat, today, accepte):
    """Documentation retirée de la version publique."""
    if accepte:
        assert calc(contrat, today=today)['date_effet'] == '2026-09-15'
    else:
        assert 'Saisie historique à vérifier' in _motif(contrat, today=today)

def test_la_revision_prend_effet_a_la_demande_pas_a_l_echeance(contrat):
    p = calc(contrat)
    assert p['echeance'] == '2026-09-01' and p['date_effet'] == p['date_demande'] == '2026-09-15'

@pytest.mark.parametrize('demande, accepte', [('2025-09-17', False), ('2025-09-18', True)], ids=['veille_de_l_echeance', 'jour_de_l_echeance'])
def test_la_demande_ne_precede_jamais_la_premiere_echeance(contrat, demande, accepte):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance='2025-09-18',date_demande=? WHERE id_locataire='LA'", (demande,))
    if accepte:
        assert calc(contrat, today=date(2025, 10, 1))['echeance'] == '2025-09-18'
    else:
        assert 'précède l’échéance du 18/09/2025' in _motif(contrat, today=date(2025, 10, 1))

def test_une_demande_future_est_refusee(contrat):
    assert 'futures' in _motif(contrat, today=date(2026, 9, 14))
    assert calc(contrat, today=date(2026, 9, 15))['date_effet'] == '2026-09-15'

def _territoire(db_path, territoire):
    with sqlite3.connect(db_path) as c:
        c.execute("UPDATE contrats_revision_irl SET territoire=? WHERE id_locataire='LA'", (territoire,))
        c.execute("UPDATE series_irl_verifiees SET valeur='100' WHERE territoire=? AND trimestre='T2' AND annee=2025", (territoire,))
        c.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES (?,'T2',2026,'96','2026-07-15','https://www.insee.fr/x',1)", (territoire,))

@pytest.mark.parametrize('territoire, classe, regime, refuse', [
    ('continental', 'F', '2022-08-23', False), ('continental', 'F', '2022-08-24', True),
    ('corse', 'G', '2022-08-23', False), ('corse', 'G', '2022-08-24', True),
    ('article73', 'F', '2024-06-30', False), ('article73', 'F', '2024-07-01', True),
    ('article73', 'G', '2022-08-24', False), ('continental', 'E', '2026-01-01', False),
], ids=['metropole_f_veille', 'metropole_f_jour', 'corse_g_veille', 'corse_g_jour',
        'art73_f_veille', 'art73_f_jour', 'art73_g_ancien_hors_champ', 'classe_e_jamais'])
def test_gel_des_loyers_dpe_f_g_date_selon_le_territoire(contrat, territoire, classe, regime, refuse):
    """Documentation retirée de la version publique."""
    _territoire(contrat, territoire)
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BA'", (classe,))
        c.execute("UPDATE contrats_revision_irl SET date_contrat_regime=? WHERE id_locataire='LA'", (regime,))
    if refuse:
        assert 'Indexation automatique refusée' in _motif(contrat)
    else:
        assert calc(contrat)['nouveau_loyer'] == 96000

def _zone_tendue(db_path, majore):
    with sqlite3.connect(db_path) as c:
        c.execute("UPDATE biens SET zone_tendue=1,loyer_reference=80000,loyer_reference_majore=?,complement_loyer=0 WHERE id_bien='BA'", (majore,))

@pytest.mark.parametrize('majore, avertit', [(104000, False), (103999, True), (104001, False), (90000, True)],
                         ids=['plafond_egal', 'plafond_moins_un', 'plafond_plus_un', 'plafond_bas'])
def test_encadrement_n_a_jamais_plafonne_la_revision_il_avertit_seulement(contrat, majore, avertit):
    """Documentation retirée de la version publique."""
    _zone_tendue(contrat, majore)
    p = calc(contrat)
    assert (p['nouveau_loyer'], p['plafonne'], p['nouveau_loyer_theorique']) == (104000, 0, 104000)
    assert bool(p['avertissement_encadrement']) is avertit
    if avertit:
        assert 'action en diminution' in p['avertissement_encadrement'] and 'renouvellement' in p['avertissement_encadrement']
    assert p['loyer_max_legal'] == majore

@pytest.mark.parametrize('base_cts, attendu', [(100000, 104000), (95000, 98800)],
                         ids=['loyer_1000_plafond_960', 'loyer_950_plafond_960'])
def test_semis_du_relecteur_la_revision_ne_baisse_ni_ne_borne_au_plafond(contrat, app_test, base_cts, attendu):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET zone_tendue=1,loyer_reference=80000,loyer_reference_majore=0,complement_loyer=0")
        c.execute("UPDATE locataires SET loyer_hc_indexe=?,loyer_hc_bail=?", (base_cts, base_cts))
    p = calc(contrat)
    assert p['nouveau_loyer'] == attendu and p['loyer_max_legal'] == 96000
    reponse = app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']})
    historique, (_, indexe, _, _) = _etat_loyer(contrat)
    assert historique == [('2026-09-15', base_cts, attendu)] and indexe == attendu
    assert _sql(contrat, "SELECT plafonne FROM historique_revisions") == [(0,)]
    lettre = app_test.get(reponse.location).get_data(as_text=True)
    import re
    compact = re.sub(r'<[^>]+>|\s|\xa0|&nbsp;|&#8239;| ', '', lettre)
    assert f'{attendu / 100:.2f}'.replace('.', ',') in compact and '960,00' not in compact

@pytest.mark.parametrize('loyer_reference', [0, None], ids=['reference_zero', 'reference_absente'])
def test_zone_tendue_sans_loyer_de_reference_ne_bloque_plus_la_revision(contrat, loyer_reference):
    """Documentation retirée de la version publique."""
    _zone_tendue(contrat, 104000)
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET loyer_reference=? WHERE id_bien='BA'", (loyer_reference,))
    p = calc(contrat)
    assert p['nouveau_loyer'] == 104000 and p['avertissement_encadrement'] == '' and p['loyer_max_legal'] == 0

def test_l_avertissement_d_encadrement_est_visible_et_non_bloquant(contrat, app_test):
    _zone_tendue(contrat, 103999)
    p = calc(contrat)
    assert p['avertissement_encadrement']
    page = app_test.get('/revision').get_data(as_text=True)
    assert 'Loyer au-dessus du plafond d’encadrement' in page
    appliquee = app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']})
    assert appliquee.status_code == 302 and 'id_revision=' in appliquee.location
    assert _etat_loyer(contrat)[0] == [('2026-09-15', 100000, 104000)]

    assert 'plafond d’encadrement' not in app_test.get(appliquee.location).get_data(as_text=True)
    assert 'Loyer au-dessus du plafond d’encadrement' in app_test.get('/revision').get_data(as_text=True)

def test_le_calcul_ne_lit_que_l_horloge_injectee_ou_la_fonction_aujourdhui(contrat, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.revision_irl as module
    vue = []
    monkeypatch.setattr(module, 'aujourdhui', lambda: vue.append(1) or date(2026, 9, 27))
    sans_injection = sqlite3.connect(contrat)
    sans_injection.row_factory = sqlite3.Row
    assert module.calculer_revision(sans_injection, 'LA')['nouveau_loyer'] == 104000
    sans_injection.close()
    assert vue == [1]

def _appliquer(db_path, today, loc='LA'):
    p = calc(db_path, loc, today)
    with sqlite3.connect(db_path) as c:
        c.row_factory = sqlite3.Row
        c.execute('BEGIN IMMEDIATE')
        appliquer_revision(c, loc, p['empreinte'], today)
    return p

def _etat_loyer(db_path):
    historique = _sql(db_path, "SELECT date_revision, ancien_loyer, nouveau_loyer FROM historique_revisions "
                               "WHERE id_locataire='LA' ORDER BY id_revision")
    locataire = _sql(db_path, "SELECT loyer_hc_bail, loyer_hc_indexe, date_derniere_revision, trimestre_irl_ref "
                              "FROM locataires WHERE id_locataire='LA'")[0]
    return historique, locataire

def test_la_revision_ecrit_historique_et_loyer_indexe_de_facon_coherente(contrat, app_test):
    p = calc(contrat)
    assert app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']}).status_code == 302
    historique, (bail, indexe, derniere, trimestre) = _etat_loyer(contrat)
    assert historique == [('2026-09-15', 100000, 104000)]
    assert (bail, indexe, derniere, trimestre) == (100000, 104000, '2026-09-15', 'T2-2026')
    assert historique[-1][2] == indexe and historique[-1][0] == derniere

    from db.loyers import _get_loyer_hc_locataire
    assert _get_loyer_hc_locataire('LA', date(2026, 9, 14)) == 100000
    assert _get_loyer_hc_locataire('LA', date(2026, 9, 15)) == 104000
    assert _get_loyer_hc_locataire('LA', '2027-03-01') == 104000
    assert _get_loyer_hc_locataire('LA') == 104000

def test_la_chaine_des_revisions_ne_se_rompt_pas(contrat):
    _appliquer(contrat, date(2026, 9, 27))
    with sqlite3.connect(contrat) as c:
        c.execute("INSERT INTO series_irl_verifiees VALUES ('continental','T2',2027,'109.2','2027-07-15','https://www.insee.fr/x',1)")
        c.execute("UPDATE contrats_revision_irl SET date_demande='2027-09-15',source_notification='Notification fictive 2027' WHERE id_locataire='LA'")
    p2 = _appliquer(contrat, date(2027, 9, 27))
    assert p2['ancien_loyer'] == 104000 and p2['nouveau_loyer'] == 109200
    historique, (_, indexe, derniere, trimestre) = _etat_loyer(contrat)
    assert historique == [('2026-09-15', 100000, 104000), ('2027-09-15', 104000, 109200)]
    assert historique[1][1] == historique[0][2]
    assert (indexe, derniere, trimestre) == (109200, '2027-09-15', 'T2-2027')
    from db.loyers import _get_loyer_hc_locataire
    assert [_get_loyer_hc_locataire('LA', jour) for jour in ('2026-09-14', '2026-09-15', '2027-09-14', '2027-09-15')] == [100000, 104000, 104000, 109200]

def test_une_revision_refusee_n_ecrit_ni_historique_ni_loyer(contrat):
    avant = _etat_loyer(contrat)
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    with pytest.raises(ValueError):
        _appliquer(contrat, date(2026, 9, 27))
    assert _etat_loyer(contrat) == avant

def test_la_preuve_figee_porte_les_memes_montants_que_l_historique(contrat):
    _appliquer(contrat, date(2026, 9, 27))
    preuve = json.loads(_sql(contrat, "SELECT contenu FROM preuves_revision_irl")[0][0])
    historique, _ = _etat_loyer(contrat)
    assert (preuve['date_effet'], preuve['ancien_loyer'], preuve['nouveau_loyer']) == historique[0]

MIGRATIONS_IRL = ('20260927_revision_irl_series', '20260927_revision_irl_notification')
MIGRATIONS_B8BIS = ('20261012_series_irl_2025T3_2026T2', '20261012_corrige_graine_indices_irl')
TOUTES_MIGRATIONS_IRL = MIGRATIONS_IRL + MIGRATIONS_B8BIS
TABLES_IRL = ('preuves_revision_irl', 'series_irl_verifiees', 'contrats_revision_irl')

NB_LIGNES_SERIE = len(SERIE_ATTENDUE) * 3
ID_OR_C1_INDICES = '20261102_orc1_series_indices'

def _rendre_irl_en_attente(db_path):
    """Documentation retirée de la version publique."""
    for table in TABLES_IRL:
        _sql(db_path, f'DROP TABLE "{table}"')

    for identifiant in TOUTES_MIGRATIONS_IRL + (ID_OR_C1_INDICES,):
        _sql(db_path, "DELETE FROM schema_migrations WHERE id=?", (identifiant,))
    assert not set(TOUTES_MIGRATIONS_IRL) & _ids_traces(db_path)
    assert not any(_a_la_table(db_path, t) for t in TABLES_IRL)

def test_les_quatre_migrations_sont_inscrites_au_registre_dans_l_ordre():
    from db.schema import MIGRATIONS_VERSIONNEES
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    positions = [ids.index(i) for i in TOUTES_MIGRATIONS_IRL]
    assert positions == sorted(positions) and positions == list(range(positions[0], positions[0] + 4))
    assert len(ids) == len(set(ids))

def test_base_au_schema_de_master_sauvegarde_verifiee_puis_migration(base, dest, monkeypatch):
    import database
    from db import schema
    _rendre_irl_en_attente(base)
    vu = {}
    vraies = schema._appliquer_migrations_versionnees

    def espion(conn):
        vu['fichiers'] = _avant_migration(dest)
        vu['tables'] = [_a_la_table(base, t) for t in TABLES_IRL]
        return vraies(conn)

    monkeypatch.setattr(schema, '_appliquer_migrations_versionnees', espion)

    database.init_db()

    assert len(vu['fichiers']) == 1 and vu['tables'] == [False, False, False]
    (nom,) = _avant_migration(dest)
    import os
    import re
    assert '_avant_migration_20260927_revis' in nom and re.search(r'_[0-9a-f]{6}\.db$', nom), nom
    copie = os.path.join(dest, nom)
    assert not any(_a_la_table(copie, t) for t in TABLES_IRL) and not set(TOUTES_MIGRATIONS_IRL) & _ids_traces(copie)

    assert set(TOUTES_MIGRATIONS_IRL) <= _ids_traces(base) and all(_a_la_table(base, t) for t in TABLES_IRL)
    assert _nb_lignes(base) == NB_LIGNES_SERIE
    assert 'source_notification' in {r[1] for r in _sql(base, 'PRAGMA table_info(contrats_revision_irl)')}

def test_base_deja_migree_ne_declenche_aucune_sauvegarde_ni_doublon(base, dest):
    import database
    serie = sorted(_sql(base, "SELECT * FROM series_irl_verifiees"))

    database.init_db()
    database.init_db()

    assert _avant_migration(dest) == []
    assert sorted(_sql(base, "SELECT * FROM series_irl_verifiees")) == serie and len(serie) == NB_LIGNES_SERIE

    _rendre_irl_en_attente(base)
    database.init_db()
    assert len(_avant_migration(dest)) == 1

def _etat_irl(db_path):
    return (sorted(_sql(db_path, "SELECT name, sql FROM sqlite_master WHERE name IN ('contrats_revision_irl','series_irl_verifiees','preuves_revision_irl')")),
            sorted(_sql(db_path, "SELECT * FROM series_irl_verifiees")),
            sorted(_sql(db_path, "SELECT * FROM indices_irl")))

def test_migrations_idempotentes_meme_schema_memes_lignes(db_test):
    from db.revision_irl import migrer_corrige_graine_indices_irl, migrer_series_irl_2025t3_2026t2
    avant = _etat_irl(db_test)
    with sqlite3.connect(db_test) as c:
        for _ in range(2):
            migrer_revision_irl(c)
            migrer_notification_irl(c)
            migrer_series_irl_2025t3_2026t2(c)
            migrer_corrige_graine_indices_irl(c)
    assert _etat_irl(db_test) == avant
    assert _nb_lignes(db_test) == NB_LIGNES_SERIE

def test_la_migration_ne_remplace_ni_ne_supprime_une_ligne_saisie(db_test):
    from db.revision_irl import migrer_series_irl_2025t3_2026t2
    with sqlite3.connect(db_test) as c:

        c.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES ('continental','T3',2026,'999.99','2026-10-15','https://www.insee.fr/saisie',1)")
        c.execute("UPDATE series_irl_verifiees SET valeur='100.00',source='https://www.insee.fr/corrige' WHERE territoire='corse' AND trimestre='T1' AND annee=2021")
        c.execute("UPDATE series_irl_verifiees SET valeur='100.00',source='https://www.insee.fr/corrige' WHERE territoire='corse' AND trimestre='T3' AND annee=2025")
        migrer_revision_irl(c)
        migrer_series_irl_2025t3_2026t2(c)
    assert _sql(db_test, "SELECT valeur,source FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T3' AND annee=2026") == [('999.99', 'https://www.insee.fr/saisie')]
    assert _sql(db_test, "SELECT valeur,source FROM series_irl_verifiees WHERE territoire='corse' AND trimestre='T1' AND annee=2021") == [('100.00', 'https://www.insee.fr/corrige')]

    assert _sql(db_test, "SELECT valeur,source FROM series_irl_verifiees WHERE territoire='corse' AND trimestre='T3' AND annee=2025") == [('100.00', 'https://www.insee.fr/corrige')]

    assert _nb_lignes(db_test) == NB_LIGNES_SERIE

    from db.migration_series_indices import migrer_series_indices
    with sqlite3.connect(db_test) as c:
        migrer_series_indices(c)
    assert _sql(db_test, "SELECT valeur,source FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T3' AND annee=2026") == [('999.99', 'https://www.insee.fr/saisie')]
    assert _nb_lignes(db_test) == NB_LIGNES_SERIE

def test_la_migration_neuve_ajoute_exactement_douze_valeurs_verifiees_avec_leur_source(db_test):
    lignes = _sql(db_test, "SELECT territoire,trimestre,annee,valeur,publie_le,source,verifie FROM series_irl_verifiees "
                           "WHERE (annee=2025 AND trimestre IN ('T3','T4')) OR (annee=2026 AND trimestre IN ('T1','T2')) "
                           "ORDER BY annee,trimestre,territoire")
    assert len(lignes) == 12 and all(l[6] == 1 for l in lignes)
    sources = {(l[2], l[1]): (l[4], l[5]) for l in lignes}
    assert sources == {
        (2025, 'T3'): ('2025-10-15', 'https://www.insee.fr/fr/statistiques/8655863'),
        (2025, 'T4'): ('2026-01-15', 'https://www.insee.fr/fr/statistiques/8725568'),
        (2026, 'T1'): ('2026-04-15', 'https://www.insee.fr/fr/statistiques/8974207'),
        (2026, 'T2'): ('2026-07-10', 'https://www.insee.fr/fr/statistiques/9022797'),
    }

def test_une_revision_2026_se_calcule_sur_la_serie_officielle_sans_saisie(contrat):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET valeur='146.68' WHERE territoire='continental' AND trimestre='T2' AND annee=2025")
        c.execute("UPDATE series_irl_verifiees SET valeur='148.37',publie_le='2026-07-10' WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    p = calc(contrat)
    assert (p['irl_ref'], p['irl_nouveau'], p['nouveau_loyer']) == ('146.68', '148.37', 101152)
    assert p['variation_pct'] == 1.15

ANCIENNE_GRAINE = {
    'IRL-T1-2022': (135.84, 2.48), 'IRL-T2-2022': (136.27, 3.60), 'IRL-T3-2022': (136.27, 3.49),
    'IRL-T4-2022': (138.33, 3.50), 'IRL-T1-2023': (140.59, 3.49), 'IRL-T2-2023': (141.63, 3.94),
    'IRL-T3-2023': (143.31, 5.16), 'IRL-T4-2023': (142.06, 2.69), 'IRL-T1-2024': (143.46, 2.04),
    'IRL-T2-2024': (144.41, 1.96), 'IRL-T3-2024': (145.15, 1.28), 'IRL-T4-2024': (146.13, 2.86),
    'IRL-T1-2025': (146.75, 2.30), 'IRL-T2-2025': (147.43, 2.10),
}
GRAINE_CORRIGEE = {
    'IRL-T1-2022': (133.93, 2.48), 'IRL-T2-2022': (135.84, 3.60), 'IRL-T3-2022': (136.27, 3.49),
    'IRL-T4-2022': (137.26, 3.50), 'IRL-T1-2023': (138.61, 3.49), 'IRL-T2-2023': (140.59, 3.50),
    'IRL-T3-2023': (141.03, 3.49), 'IRL-T4-2023': (142.06, 3.50), 'IRL-T1-2024': (143.46, 3.50),
    'IRL-T2-2024': (145.17, 3.26), 'IRL-T3-2024': (144.51, 2.47), 'IRL-T4-2024': (144.64, 1.82),
    'IRL-T1-2025': (145.47, 1.40), 'IRL-T2-2025': (146.68, 1.04),
}

def _poser_ancienne_graine(db_path):
    with sqlite3.connect(db_path) as c:
        c.execute("DELETE FROM indices_irl")
        for cle, (valeur, variation) in ANCIENNE_GRAINE.items():
            _, trimestre, annee = cle.split('-')
            c.execute("INSERT INTO indices_irl VALUES (?,?,?,?,?,?)", (cle, 'IRL', trimestre, int(annee), valeur, variation))

def _indices(db_path):
    return {cle: (valeur, variation) for cle, valeur, variation in _sql(db_path, "SELECT cle,valeur,variation FROM indices_irl")}

def _journal_graine(db_path):
    return _sql(db_path, "SELECT entite_id, detail_avant, detail_apres FROM journal_audit WHERE type_action='correction_indice_irl' ORDER BY id_action")

def test_la_graine_erronee_est_corrigee_et_chaque_remplacement_est_journalise(db_test):
    from db.revision_irl import migrer_corrige_graine_indices_irl
    _poser_ancienne_graine(db_test)
    with sqlite3.connect(db_test) as c:
        migrer_corrige_graine_indices_irl(c)
    assert _indices(db_test) == GRAINE_CORRIGEE
    journal = _journal_graine(db_test)
    modifies = [cle for cle in ANCIENNE_GRAINE if ANCIENNE_GRAINE[cle] != GRAINE_CORRIGEE[cle]]
    assert [j[0] for j in journal] == modifies and len(modifies) == 13
    avant_t2_2024 = next(j for j in journal if j[0] == 'IRL-T2-2024')
    assert avant_t2_2024[1] == 'valeur 144.41, variation 1.96' and avant_t2_2024[2] == 'valeur 145.17, variation 3.26'

def test_une_valeur_saisie_ou_corrigee_par_le_bailleur_n_est_jamais_touchee(db_test):
    from db.revision_irl import migrer_corrige_graine_indices_irl
    _poser_ancienne_graine(db_test)
    with sqlite3.connect(db_test) as c:
        c.execute("UPDATE indices_irl SET valeur=144.5 WHERE cle='IRL-T2-2024'")
        c.execute("UPDATE indices_irl SET variation=9.99 WHERE cle='IRL-T1-2025'")
        c.execute("UPDATE indices_irl SET valeur=146.68, variation=1.04 WHERE cle='IRL-T2-2025'")
        c.execute("INSERT INTO indices_irl VALUES ('IRL-T3-2025','IRL','T3',2025,777.77,1.0)")
        migrer_corrige_graine_indices_irl(c)
    indices = _indices(db_test)
    assert indices['IRL-T2-2024'] == (144.5, 1.96) and indices['IRL-T1-2025'] == (146.75, 9.99)
    assert indices['IRL-T2-2025'] == (146.68, 1.04) and indices['IRL-T3-2025'] == (777.77, 1.0)
    assert 'IRL-T2-2024' not in [j[0] for j in _journal_graine(db_test)]
    assert 'IRL-T3-2025' not in [j[0] for j in _journal_graine(db_test)]
    assert indices['IRL-T1-2022'] == GRAINE_CORRIGEE['IRL-T1-2022']

def test_deuxieme_passage_de_la_correction_ne_journalise_plus(db_test):
    from db.revision_irl import migrer_corrige_graine_indices_irl
    _poser_ancienne_graine(db_test)
    with sqlite3.connect(db_test) as c:
        migrer_corrige_graine_indices_irl(c)
        migrer_corrige_graine_indices_irl(c)
    assert len(_journal_graine(db_test)) == 13 and _indices(db_test) == GRAINE_CORRIGEE

def test_b6_la_correction_de_graine_en_attente_declenche_la_sauvegarde_puis_corrige(base, dest):
    """Documentation retirée de la version publique."""
    import database
    import os
    _poser_ancienne_graine(base)
    _sql(base, "DELETE FROM schema_migrations WHERE id IN (?,?)", MIGRATIONS_B8BIS)
    _sql(base, "DELETE FROM series_irl_verifiees WHERE (annee=2025 AND trimestre IN ('T3','T4')) OR annee=2026")

    _sql(base, "DELETE FROM schema_migrations WHERE id=?", (ID_OR_C1_INDICES,))
    assert _nb_lignes(base) == 54

    database.init_db()

    (nom,) = _avant_migration(dest)
    copie = os.path.join(dest, nom)
    assert _nb_lignes(copie) == 54 and _indices(copie) == ANCIENNE_GRAINE
    assert not set(MIGRATIONS_B8BIS) & _ids_traces(copie)
    assert _nb_lignes(base) == NB_LIGNES_SERIE and _indices(base) == GRAINE_CORRIGEE
    assert set(MIGRATIONS_B8BIS) <= _ids_traces(base) and len(_journal_graine(base)) == 13
    database.init_db()
    assert len(_avant_migration(dest)) == 1

def test_historique_et_loyer_indexe_portent_le_loyer_applique_meme_en_zone_tendue(contrat):
    """Documentation retirée de la version publique."""
    _zone_tendue(contrat, 103999)
    p = _appliquer(contrat, date(2026, 9, 27))
    assert (p['nouveau_loyer_theorique'], p['nouveau_loyer'], p['plafonne']) == (104000, 104000, 0)
    historique, (_, indexe, _, _) = _etat_loyer(contrat)
    assert historique == [('2026-09-15', 100000, 104000)] and indexe == 104000
    preuve = json.loads(_sql(contrat, "SELECT contenu FROM preuves_revision_irl")[0][0])
    assert preuve['nouveau_loyer'] == 104000 and preuve['plafonne'] == 0
    assert _sql(contrat, "SELECT plafonne, loyer_max_legal FROM historique_revisions") == [(0, 103999)]
    from db.loyers import _get_loyer_hc_locataire
    assert _get_loyer_hc_locataire('LA', date(2026, 12, 1)) == 104000

@pytest.mark.parametrize('classe', ['F', 'G'])
def test_gel_dpe_n_ecrit_aucun_loyer_theorique_dans_l_historique(contrat, classe):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BA'", (classe,))
    avant = _etat_loyer(contrat)
    with pytest.raises(ValueError, match='Indexation automatique refusée'):
        _appliquer(contrat, date(2026, 9, 27))
    assert _etat_loyer(contrat) == avant and avant[0] == []

def test_ratio_egal_a_un_n_ecrit_ni_historique_ni_loyer_et_l_ecran_dit_a_jour(contrat, app_test):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET valeur='100' WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    p = calc(contrat)
    assert p['nouveau_loyer'] == p['ancien_loyer'] == 100000
    avant = snapshot(contrat)
    with pytest.raises(ValueError, match='Aucune variation à appliquer'):
        _appliquer(contrat, date(2026, 9, 27))
    assert snapshot(contrat) == avant
    assert app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']}).status_code == 302
    assert snapshot(contrat) == avant
    from db.loyers import get_revision_locataires
    ligne = next(x for x in get_revision_locataires() if x['id_locataire'] == 'LA')
    assert ligne['a_jour'] is True and ligne['revision_disponible'] is False

def test_plafond_egal_au_loyer_actuel_ne_neutralise_plus_la_revision(contrat):
    """Documentation retirée de la version publique."""
    _zone_tendue(contrat, 100000)
    assert calc(contrat)['nouveau_loyer'] == 104000
    _appliquer(contrat, date(2026, 9, 27))
    assert _etat_loyer(contrat)[0] == [('2026-09-15', 100000, 104000)]

def test_indice_sans_source_est_refuse_comme_un_indice_absent(contrat):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET source='' WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    assert 'T2-2026' in _motif(contrat) and 'manquant ou non vérifié' in _motif(contrat)

def test_saisir_un_indice_deja_present_mais_non_verifie_le_marque_verifie(contrat, app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET verifie=0 WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    _motif(contrat)
    assert app_test.post('/revision/LA/references', data=_indice()).status_code == 302
    assert _sql(contrat, "SELECT verifie FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=2026") == [(1,)]
    assert calc(contrat)['nouveau_loyer'] == 104000

def _bail_reconduit(db_path, classe='F', expiration='2024-01-01', regime='2021-01-01', territoire='continental'):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_path) as c:
        c.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BA'", (classe,))
        c.execute("UPDATE locataires SET date_entree_bail='2021-01-01',date_expiration_bail=?,trimestre_irl_ref='T1-2024' WHERE id_locataire='LA'", (expiration,))
        c.execute("UPDATE contrats_revision_irl SET territoire=?,trimestre='T1',premiere_echeance='2022-01-01',"
                  "premiere_annee_indice=2021,date_contrat_regime=? WHERE id_locataire='LA'", (territoire, regime))

@pytest.mark.parametrize('classe', ['F', 'G'])
@pytest.mark.parametrize('expiration', ['2024-01-01', '2022-01-01'], ids=['vide_echu_2024', 'meuble_echu_2022'])
def test_gel_dpe_bail_echu_sans_reconduction_saisie_est_refuse(contrat, classe, expiration):
    _bail_reconduit(contrat, classe, expiration)
    avant = snapshot(contrat)
    motif = _motif(contrat)
    assert 'Indexation automatique refusée' in motif and f'DPE {classe}' in motif and expiration in motif
    assert snapshot(contrat) == avant

def test_gel_dpe_le_message_ne_nomme_que_le_champ_reel_des_references_du_bail(contrat, app_test):
    """Documentation retirée de la version publique."""
    _bail_reconduit(contrat)
    motif = _motif(contrat)
    assert 'art. 159' in motif and 'art. 160' not in motif
    assert 'Renouvellements tacites' not in motif and 'Gestion locative' not in motif
    assert 'dans « Références du bail / série INSEE »' in motif
    assert 'dans«' not in motif
    assert 'champ « Date de conclusion ou de dernière reconduction / renouvellement du contrat »' in motif
    page = app_test.get('/revision/LA/references').get_data(as_text=True)
    assert 'Date de conclusion ou de dernière reconduction / renouvellement du contrat' in page

@pytest.mark.parametrize('expiration, refuse', [('2026-09-14', True), ('2026-09-15', True), ('2026-09-16', False)],
                         ids=['veille_de_la_demande', 'jour_de_la_demande', 'lendemain_de_la_demande'])
def test_gel_dpe_frontiere_de_l_expiration_par_rapport_a_la_demande(contrat, expiration, refuse):
    """Documentation retirée de la version publique."""
    _bail_reconduit(contrat, 'F', expiration)
    if refuse:
        assert 'sans reconduction ni renouvellement saisi' in _motif(contrat)
    else:
        assert calc(contrat)['nouveau_loyer'] == 101401

@pytest.mark.parametrize('regime, refuse', [('2021-12-31', True), ('2022-01-01', False)],
                         ids=['qualification_veille_de_l_expiration', 'qualification_au_jour_de_l_expiration'])
def test_gel_dpe_la_reconduction_saisie_leve_le_refus(contrat, regime, refuse):
    """Documentation retirée de la version publique."""
    _bail_reconduit(contrat, 'F', '2022-01-01', regime)
    if refuse:
        assert 'sans reconduction ni renouvellement saisi' in _motif(contrat)
    else:
        assert calc(contrat)['nouveau_loyer'] == 101401

@pytest.mark.parametrize('classe', ['D', 'E', 'A'])
def test_gel_dpe_la_regle_de_reconduction_ne_vise_que_les_classes_f_et_g(contrat, classe):
    _bail_reconduit(contrat, classe, '2024-01-01')
    assert calc(contrat)['nouveau_loyer'] == 101401

@pytest.mark.parametrize('expiration', ['', None, 'pas une date'], ids=['vide', 'null', 'texte'])
def test_gel_dpe_expiration_inconnue_ou_invalide_n_est_pas_devinee(contrat, expiration):
    _bail_reconduit(contrat, 'F', expiration)
    assert calc(contrat)['nouveau_loyer'] == 101401

def test_gel_dpe_article_73_meme_regle(contrat):
    _bail_reconduit(contrat, 'G', '2024-01-01', territoire='article73')
    assert 'sans reconduction ni renouvellement saisi' in _motif(contrat)

def test_la_citation_du_gel_est_l_article_159_pas_160():
    """Documentation retirée de la version publique."""
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    for chemin in ('db/loyers.py', 'routes/locatif/revisions.py', 'templates/revision_liste.html', 'templates/revision_appliquer_tous.html'):
        texte = (racine / chemin).read_text(encoding='utf-8')
        assert 'art. 159' in texte.lower() or 'article 159' in texte.lower(), chemin
        assert 'art. 160' not in texte.lower() and 'article 160' not in texte.lower(), chemin

def _alertes(loc='LA'):
    from db.loyers import get_alertes_irl
    return [a for a in get_alertes_irl(jours_horizon=60) if a['id_locataire'] == loc]

def _base_type_reelle(db_path):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_path) as c:
        c.executescript('''INSERT INTO societes(id_societe,nom_societe) VALUES ('A','Fictive A');
            INSERT INTO biens(id_bien,id_societe,dpe_classe,surface_m2,regime_location,indice_revision)
                VALUES ('BA','A','D',50,'vide','IRL');
            INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,
                date_entree_bail,loyer_hc_bail,loyer_hc_indexe,trimestre_irl_ref,periodicite_revision)
                VALUES ('LR','Retard','BA','Actif','2024-06-01',100000,100000,'T1-2024','Annuelle'),
                       ('LF','Forclos','BA','Actif','2023-03-01',100000,100000,'T4-2022','Annuelle');''')

@pytest.mark.parametrize('loc', ['LR', 'LF'])
def test_base_type_reelle_les_alertes_de_master_sont_conservees(db_test, loc):
    """Documentation retirée de la version publique."""
    _base_type_reelle(db_test)
    (alerte,) = _alertes(loc)
    assert alerte['niveau_alerte'] == 'critique'
    assert 'Révision forclose depuis le' in alerte['action_recommandee']
    assert 'Perte estimée' in alerte['action_recommandee']
    assert 'références contractuelles IRL à compléter' in alerte['action_recommandee']

def test_base_type_reelle_premiere_echeance_passee_non_forclose_est_urgente(db_test):
    _base_type_reelle(db_test)
    with sqlite3.connect(db_test) as c:
        c.execute("UPDATE locataires SET date_entree_bail='2025-08-01' WHERE id_locataire='LR'")
    (alerte,) = _alertes('LR')
    assert alerte['niveau_alerte'] == 'urgent' and 'Révision en retard' in alerte['action_recommandee']

def _sans_demande(db_path, premiere):
    with sqlite3.connect(db_path) as c:
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance=?,date_demande='' WHERE id_locataire='LA'", (premiere,))
        c.execute("UPDATE locataires SET date_derniere_revision=''")

@pytest.mark.parametrize('premiere, niveau, texte', [
    ('2025-09-01', 'critique', 'Révision forclose depuis le 2025-09-01'),
    ('2025-09-27', 'urgent', 'Révision en retard de 365 jour(s)'),
    ('2025-09-26', 'critique', 'Révision forclose depuis le 2025-09-26'),
    ('2026-09-01', 'urgent', 'Révision en retard de 26 jour(s)'),
], ids=['forclose', 'retard_limite_aujourd_hui', 'forclose_veille', 'retard_recent'])
def test_retard_et_forclusion_partent_de_la_premiere_echeance_sans_exiger_la_demande(contrat, premiere, niveau, texte):
    _sans_demande(contrat, premiere)
    (alerte,) = _alertes()
    assert alerte['niveau_alerte'] == niveau and texte in alerte['action_recommandee']
    assert 'date de demande' in alerte['action_recommandee']

def test_une_echeance_future_ou_du_jour_n_est_pas_en_retard(contrat):
    _sans_demande(contrat, '2026-09-27')
    assert not [a for a in _alertes() if a['niveau_alerte'] in ('critique',) or 'en retard' in a['action_recommandee']]

def test_apres_application_plus_de_retard_ni_de_forclusion(contrat):
    p = calc(contrat)
    avant = {a['niveau_alerte'] for a in _alertes()}
    assert 'critique' in avant
    _appliquer(contrat, date(2026, 9, 27))
    assert _alertes() == []

def test_revision_calculable_en_retard_propose_de_reviser_plutot_que_le_retard(contrat):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance='2026-09-01',premiere_annee_indice=2026 WHERE id_locataire='LA'")
    (alerte,) = _alertes()
    assert alerte['niveau_alerte'] == 'urgent' and 'Vous pouvez réviser le loyer depuis le 2026-09-01' in alerte['action_recommandee']

@pytest.mark.parametrize('entree, derniere, niveau', [
    ('2023-01-01', '2025-12-31', 'urgent'),
    ('2023-01-01', '2026-01-01', 'info'),
    ('2023-01-01', '2026-09-01', 'info'),
    ('2025-09-27', '2025-09-26', 'urgent'),
    ('2025-09-27', '2026-09-27', 'info'),
    ('2025-09-28', '2024-01-01', 'info'),
    ('2026-03-01', '', 'info'),
], ids=['non_revisee', 'revisee_le_jour_de_l_echeance', 'revisee_apres', 'un_an_exactement_non_revisee',
        'un_an_exactement_revisee', 'un_an_moins_un_jour', 'bail_recent'])
def test_alerte_urgente_seulement_si_l_echeance_courante_n_est_pas_revisee(db_test, entree, derniere, niveau):
    _base_type_reelle(db_test)
    with sqlite3.connect(db_test) as c:
        c.execute("UPDATE locataires SET date_entree_bail=?,date_derniere_revision=? WHERE id_locataire='LR'", (entree, derniere))
    (alerte,) = _alertes('LR')
    texte = alerte['action_recommandee']
    assert alerte['niveau_alerte'] == niveau
    assert 'références contractuelles IRL à compléter' in texte
    if niveau == 'urgent':
        assert 'perdue définitivement' in texte and 'avant le 20' in texte
    else:
        assert 'perdue définitivement' not in texte
    if derniere >= '2026-01-01' and entree == '2023-01-01':
        assert "est déjà enregistrée" in texte and 'prochaine échéance anniversaire indicative : 2027-01-01' in texte

def test_semis_du_relecteur_l1_l2_l3_l4(db_test):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_test) as c:
        c.executescript('''INSERT INTO societes(id_societe,nom_societe) VALUES ('A','Fictive A');
            INSERT INTO biens(id_bien,id_societe,dpe_classe,surface_m2,regime_location,indice_revision)
                VALUES ('BA','A','D',50,'Vide','IRL');
            INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,
                date_entree_bail,loyer_hc_bail,loyer_hc_indexe,trimestre_irl_ref,periodicite_revision,date_derniere_revision)
                VALUES ('L1','R1','BA','Actif','2023-09-01',100000,103000,'T2-2026','Annuelle','2026-09-12'),
                       ('L2','R2','BA','Actif','2022-11-01',100000,103000,'T3-2025','Annuelle','2025-11-05'),
                       ('L3','R3','BA','Actif','2026-04-01',100000,100000,'T4-2025','Annuelle',''),
                       ('L4','R4','BA','Actif','2020-01-01',100000,100000,'','Annuelle','2025-01-10');''')
    niveaux = {loc: (_alertes(loc) or [{'niveau_alerte': None}])[0]['niveau_alerte'] for loc in ('L1', 'L2', 'L3', 'L4')}
    assert niveaux == {'L1': 'info', 'L2': 'info', 'L3': 'info', 'L4': 'urgent'}

def test_l_historique_compte_comme_revision_pour_l_alerte(db_test):
    _base_type_reelle(db_test)
    with sqlite3.connect(db_test) as c:
        c.execute("UPDATE locataires SET date_entree_bail='2023-01-01',date_derniere_revision='2024-01-01' WHERE id_locataire='LR'")
    assert _alertes('LR')[0]['niveau_alerte'] == 'urgent'
    with sqlite3.connect(db_test) as c:
        c.execute("INSERT INTO historique_revisions(id_locataire,date_revision,ancien_loyer,nouveau_loyer) VALUES ('LR','2026-02-01',100000,101000)")
    assert _alertes('LR')[0]['niveau_alerte'] == 'info'

def _flux(db_path, mois, loyer=100000, statut='En attente', notes='', loc='LA'):
    with sqlite3.connect(db_path) as c:
        c.execute("INSERT INTO flux_financiers (id_transaction,mois_facturation,id_locataire,loyer_hc_appele,total_appele,statut_paiement,notes_paiement) "
                  "VALUES (?,?,?,?,?,?,?)", (f'F-{loc}-{mois}-{statut}-{loyer}', mois, loc, loyer, loyer, statut, notes))

def _tous_flux(db_path):
    return sorted(_sql(db_path, "SELECT * FROM flux_financiers"))

def test_rappel_mois_deja_appeles_apres_la_date_d_effet(contrat, app_test):
    """Documentation retirée de la version publique."""
    for mois in ('2026-08', '2026-09', '2026-10', '2026-11'):
        _flux(contrat, mois)
    avant_flux = _tous_flux(contrat)
    p = calc(contrat)
    assert p['rappel']['mois'] == ['2026-10', '2026-11'] and p['rappel']['montant'] == 8000
    assert '2026-10, 2026-11' in p['rappel']['texte'] and '80,00 €' in p['rappel']['texte']
    assert 'mois entier' in p['rappel']['texte'] and 'Aucun rappel n’est enregistré' in p['rappel']['texte']
    assert _tous_flux(contrat) == avant_flux
    assert 'rappel dû : 80,00 €' in app_test.get('/revision').get_data(as_text=True).replace('\xa0', ' ')

def test_rappel_ignore_flux_annules_proratas_autres_locataires_et_flux_deja_au_nouveau_loyer(contrat):
    _flux(contrat, '2026-10', statut='Annulé')
    _flux(contrat, '2026-11', notes='Prorata 12 jours')
    _flux(contrat, '2026-12', loyer=104000)
    _flux(contrat, '2027-01', loc='LB')
    _flux(contrat, '2027-02', loyer=102000)
    p = calc(contrat)
    assert p['rappel']['mois'] == ['2027-02'] and p['rappel']['montant'] == 2000

def test_rappel_sans_flux_apres_l_effet_est_vide(contrat):
    _flux(contrat, '2026-09')
    assert calc(contrat)['rappel'] == {'mois': [], 'montant': 0, 'texte': ''}

@pytest.mark.parametrize('demande, mois, montant', [('2026-09-30', ['2026-10', '2026-11'], 8000), ('2026-10-01', ['2026-10', '2026-11'], 8000)],
                         ids=['effet_fin_septembre', 'effet_debut_octobre'])
def test_rappel_frontiere_du_mois_d_effet(contrat, demande, mois, montant):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET date_demande=? WHERE id_locataire='LA'", (demande,))
    for m in ('2026-09', '2026-10', '2026-11'):
        _flux(contrat, m)
    p = calc(contrat, today=date(2026, 10, 5))
    assert (p['rappel']['mois'], p['rappel']['montant']) == (mois, montant)

def test_rappel_hors_empreinte_aucune_ecriture_et_conserve_dans_la_preuve(contrat, app_test):
    p = calc(contrat)
    _flux(contrat, '2026-10')
    avant_flux = _tous_flux(contrat)
    assert app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']}).status_code == 302
    assert _tous_flux(contrat) == avant_flux
    preuve = json.loads(_sql(contrat, "SELECT contenu FROM preuves_revision_irl")[0][0])
    assert preuve['rappel']['mois'] == ['2026-10'] and preuve['rappel']['montant'] == 4000
    page = app_test.get('/revision').get_data(as_text=True).replace('\xa0', ' ')
    assert 'Rappel à régulariser' in page and '40,00 €' in page

def test_rappel_collectif_affiche_dans_les_resultats(contrat, app_test):
    p = calc(contrat)
    _flux(contrat, '2026-10')
    reponse = app_test.post('/revision/appliquer-tous', data={'ids': ['LA'], 'irl_empreinte_LA': p['empreinte']})
    assert reponse.status_code == 200 and 'Rappel à régulariser' in reponse.get_data(as_text=True)

def test_la_lettre_n_est_pas_modifiee_par_le_rappel(contrat, app_test):
    p = calc(contrat)
    reponse = app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']})
    sans_flux = app_test.get(reponse.location).get_data(as_text=True)
    assert 'Rappel à régulariser' not in sans_flux and 'rappel dû' not in sans_flux

def test_la_modale_ecrit_dans_la_serie_verifiee_et_jamais_dans_indices_irl(contrat, app_test):
    _sql(contrat, "DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T1' AND annee=2026")
    avant_indices = sorted(_sql(contrat, "SELECT * FROM indices_irl"))
    reponse = app_test.post('/revision/indice-verifie', data=_indice(trimestre='T1', annee='2026', publie_le='2026-04-15', valeur='150.01'))
    assert reponse.status_code == 302
    assert _sql(contrat, "SELECT valeur,publie_le,verifie FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T1' AND annee=2026") == [('150.01', '2026-04-15', 1)]
    assert sorted(_sql(contrat, "SELECT * FROM indices_irl")) == avant_indices
    assert _sql(contrat, "SELECT COUNT(*) FROM journal_audit WHERE type_action='revision_irl_indice'")[0][0] == 1

@pytest.mark.parametrize('surcharge', [dict(source='https://example.org/x'), dict(verifie=''), dict(valeur='1.234'),
                                       dict(publie_le='2026-06-30'), dict(territoire='mars'), dict(trimestre='T9')],
                         ids=['hors_insee', 'non_verifie', 'trois_decimales', 'publication_trop_tot', 'territoire', 'trimestre'])
def test_la_modale_applique_les_memes_controles_que_le_formulaire_de_references(contrat, app_test, surcharge):
    serie = sorted(_sql(contrat, "SELECT * FROM series_irl_verifiees"))
    reponse = app_test.post('/revision/indice-verifie', data={**_indice(valeur='777'), **surcharge}, follow_redirects=True)
    assert reponse.status_code == 200 and 'Indice refusé' in reponse.get_data(as_text=True)
    assert sorted(_sql(contrat, "SELECT * FROM series_irl_verifiees")) == serie

def test_les_ecrans_de_revision_n_ont_plus_de_modale_vers_l_ancienne_table(contrat, app_test):
    for chemin in ('/revision', '/revision/manuelle'):
        page = app_test.get(chemin).get_data(as_text=True)
        assert 'action="/revision/indice-verifie"' in page, chemin
        assert 'name="redirect_to"' not in page and 'name="remplacer"' not in page, chemin
        assert 'name="territoire"' in page and 'name="source"' in page and 'name="publie_le"' in page, chemin

@pytest.mark.parametrize('regime, attendu', [('Commercial 3-6-9', True), ('Précaire', True), ('commercial', True), ('Commercial', True),
                                             ('Vide', False), ('Meublé', False), ('', False), (None, False)],
                         ids=['3_6_9', 'precaire', 'minuscule', 'court', 'vide', 'meuble', 'chaine_vide', 'none'])
def test_regimes_commerciaux_reels_sont_reconnus(regime, attendu):
    from db.revision_irl import est_regime_commercial
    assert est_regime_commercial(regime) is attendu

def _revision_atomique_ilc(contrat, regime):
    from routes.locatif.revisions import _enregistrer_revision_atomique
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET regime_location=? WHERE id_bien='BA'", (regime,))
    return _enregistrer_revision_atomique(['LA', '2026-09-15', 0, 104000, 0.0, 'ILC', 'T2-2025', 130.0, 'T2-2026', 135.0, 0, 0])

def test_une_revision_ilc_est_enregistrable_sur_un_bien_commercial_3_6_9(contrat):
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import RefusRevisionCommerciale
    with pytest.raises(RefusRevisionCommerciale, match='avenant signé'):
        _revision_atomique_ilc(contrat, 'Commercial 3-6-9')
    assert _sql(contrat, "SELECT COUNT(*) FROM historique_revisions") == [(0,)]

def test_une_revision_non_manuelle_reste_refusee_sur_un_bien_d_habitation(contrat):
    with pytest.raises(ValueError, match='aperçu IRL habitation'):
        _revision_atomique_ilc(contrat, 'Vide')
    assert _sql(contrat, "SELECT COUNT(*) FROM historique_revisions") == [(0,)]

def test_un_bien_commercial_3_6_9_n_est_pas_route_vers_la_revision_irl_habitation(contrat, app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET regime_location='Commercial 3-6-9' WHERE id_bien='BA'")
    reponse = app_test.post('/revision/LA/appliquer', data={'nouveau_loyer': '1040', 'indice': 'MANUEL'}, follow_redirects=True)
    assert 'aperçu IRL habitation' not in reponse.get_data(as_text=True) and 'À vérifier : régime hors habitation' not in reponse.get_data(as_text=True)

def test_le_montant_applique_est_toujours_le_montant_calcule_sur_l_irl(contrat):
    """Documentation retirée de la version publique."""
    for majore in (0, 90000, 104000, 200000):
        _zone_tendue(contrat, majore)
        p = calc(contrat)
        assert p['nouveau_loyer'] == p['nouveau_loyer_theorique'] == 104000

def test_rappel_vide_quand_la_revision_ne_change_pas_le_loyer(contrat):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET valeur='100' WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
    _flux(contrat, '2026-10', loyer=98000)
    p = calc(contrat)
    assert p['nouveau_loyer'] == p['ancien_loyer'] and p['rappel'] == {'mois': [], 'montant': 0, 'texte': ''}

def test_perte_estimee_de_l_alerte_est_en_euros_pas_en_centimes(db_test):
    """Documentation retirée de la version publique."""
    import re
    from db.loyers import get_revision_locataires
    _base_type_reelle(db_test)
    ligne = next(x for x in get_revision_locataires() if x['id_locataire'] == 'LF')
    assert ligne['perte_mensuelle_estimee'] > 0
    (alerte,) = _alertes('LF')
    montant = float(re.search(r'Perte estimée : ([0-9.]+) €/mois', alerte['action_recommandee']).group(1))
    assert montant == pytest.approx(ligne['perte_mensuelle_estimee'] / 100) and montant < 1000

def test_perte_estimee_avec_contrat_est_en_euros_dans_l_alerte(contrat):
    _sans_demande(contrat, '2024-09-01')
    from db.loyers import get_revision_locataires
    ligne = next(x for x in get_revision_locataires() if x['id_locataire'] == 'LA')
    (alerte,) = _alertes()
    import re
    montant = float(re.search(r'Perte estimée : ([0-9.]+) €/mois', alerte['action_recommandee']).group(1))
    assert montant == pytest.approx(ligne['perte_mensuelle_estimee'] / 100) and montant < 1000

def _flux_r1(db_path):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_path) as c:
        c.execute("UPDATE series_irl_verifiees SET valeur='146.68' WHERE territoire='continental' AND trimestre='T2' AND annee=2025")
        c.execute("UPDATE series_irl_verifiees SET valeur='148.37',publie_le='2026-07-10' WHERE territoire='continental' AND trimestre='T2' AND annee=2026")
        for ident, mois, loyer, statut, notes, archive in [
                ('F08', '2026-08', 100000, 'Soldé', '', 0), ('F09', '2026-09', 100000, 'Soldé', '', 0),
                ('F10', '2026-10', 100000, 'En attente', '', 0),
                ('F12A', '2026-12', 100000, 'Soldé', 'saisie par erreur archivée', 1),
                ('F11', '2026-11', 0, 'En attente', 'franchise de loyer accordée', 0)]:
            c.execute("INSERT INTO flux_financiers(id_transaction,mois_facturation,id_locataire,loyer_hc_appele,statut_paiement,"
                      "notes_paiement,archive) VALUES (?,?,'LA',?,?,?,?)", (ident, mois, loyer, statut, notes, archive))

def test_rappel_exclut_flux_archives_et_mois_a_zero_semis_du_relecteur(contrat):
    _flux_r1(contrat)
    p = calc(contrat)
    assert p['nouveau_loyer'] == 101152
    assert p['rappel']['mois'] == ['2026-10'] and p['rappel']['montant'] == 1152
    assert '11,52 €' in p['rappel']['texte'] and '1034,56' not in p['rappel']['texte']
    assert 'franchise' in p['rappel']['texte'] and '2026-11' in p['rappel']['texte']

def test_rappel_un_flux_archive_seul_ne_declenche_rien(contrat):
    with sqlite3.connect(contrat) as c:
        c.execute("INSERT INTO flux_financiers(id_transaction,mois_facturation,id_locataire,loyer_hc_appele,archive) VALUES ('FA','2026-10','LA',100000,1)")
    assert calc(contrat)['rappel']['mois'] == []

def test_rappel_une_franchise_seule_n_est_pas_un_mois_a_regulariser(contrat):
    _flux(contrat, '2026-10', loyer=0)
    assert calc(contrat)['rappel'] == {'mois': [], 'montant': 0, 'texte': ''}

REGIMES = [('Vide', False), ('Meublé', False), ('Mobilité', False), ('Commercial 3-6-9', True), ('Précaire', True)]
REGIMES_IDS = ['vide', 'meuble', 'mobilite', 'commercial_369', 'precaire']

def _ilc(db_path, trimestre, annee, valeur):
    with sqlite3.connect(db_path) as c:
        c.execute("INSERT OR REPLACE INTO indices_ilc_ilat (type_indice,trimestre,annee,valeur,variation,cle) VALUES ('ILC',?,?,?,0,?)",
                  (trimestre, annee, valeur, f'ILC-{trimestre}-{annee}'))

def _bien_locataire_regime(db_path, regime, dpe='F', indice='IRL'):
    with sqlite3.connect(db_path) as c:
        c.execute("INSERT OR IGNORE INTO societes(id_societe,nom_societe) VALUES ('SM','Societe M')")
        c.execute("INSERT INTO biens(id_bien,id_societe,dpe_classe,surface_m2,regime_location,indice_revision) VALUES ('BM','SM',?,50,?,?)", (dpe, regime, indice))
        c.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,date_entree_bail,"
                  "loyer_hc_bail,loyer_hc_indexe,trimestre_irl_ref,periodicite_revision,indice_type_commercial) "
                  "VALUES ('LM','Locataire M','BM','Actif','2023-04-01',100000,100000,'T1-2024','Annuelle','ILC')")

@pytest.mark.parametrize('regime, commercial', REGIMES, ids=REGIMES_IDS)
def test_le_gel_dpe_f_ne_vise_que_l_habitation_controle_unitaire(db_test, regime, commercial):
    from routes.locatif.revisions import _dpe_bloque_locataire
    _bien_locataire_regime(db_test, regime)
    bloque, dpe = _dpe_bloque_locataire('LM', 3.0)
    assert dpe == 'F' and bloque is (not commercial)

@pytest.mark.parametrize('regime, commercial', REGIMES, ids=REGIMES_IDS)
def test_le_gel_dpe_f_ne_vise_que_l_habitation_enregistrement_atomique(db_test, regime, commercial):
    from routes.locatif.revisions import _enregistrer_revision_atomique
    _bien_locataire_regime(db_test, regime)
    valeurs = ['LM', '2026-04-01', 0, 103000, 0.0, 'MANUEL', '', 0, '', 0, 0, 0]
    if commercial:

        from db.indexation_commerciale import RefusRevisionCommerciale
        with pytest.raises(RefusRevisionCommerciale, match='avenant signé'):
            _enregistrer_revision_atomique(valeurs)
        assert _sql(db_test, "SELECT COUNT(*) FROM historique_revisions") == [(0,)]
    elif regime == 'Mobilité':

        with pytest.raises(ValueError, match='mobilité'):
            _enregistrer_revision_atomique(valeurs)
        assert _sql(db_test, "SELECT COUNT(*) FROM historique_revisions") == [(0,)]
    else:
        with pytest.raises(ValueError, match='DPE F'):
            _enregistrer_revision_atomique(valeurs)
        assert _sql(db_test, "SELECT COUNT(*) FROM historique_revisions") == [(0,)]

@pytest.mark.parametrize('regime, commercial', REGIMES, ids=REGIMES_IDS)
def test_le_gel_dpe_f_ne_vise_que_l_habitation_saisie_manuelle(db_test, app_test, regime, commercial):
    _bien_locataire_regime(db_test, regime)
    reponse = app_test.post('/revision/manuelle', data={
        'id_locataire': 'LM', 'irl_ref_cle': 'IRL-T1-2024', 'irl_nouveau_cle': 'IRL-T4-2024', 'nouveau_loyer': '1030',
        'date_revision': '2026-04-01', 'soumission_revision': 'b' * 32}, follow_redirects=False)
    nb = _sql(db_test, "SELECT COUNT(*) FROM historique_revisions")[0][0]

    assert nb == 0, (regime, reponse.status_code)

@pytest.mark.parametrize('regime, commercial', REGIMES, ids=REGIMES_IDS)
def test_la_liste_lit_l_indice_commercial_pour_un_bail_commercial(db_test, regime, commercial):
    """Documentation retirée de la version publique."""
    from db.loyers import get_revision_locataires
    _bien_locataire_regime(db_test, regime, dpe='C', indice='ILC' if commercial else 'IRL')
    _ilc(db_test, 'T1', 2024, 130.0)
    _ilc(db_test, 'T4', 2025, 133.0)
    if regime == 'Mobilité':

        assert not [x for x in get_revision_locataires() if x['id_locataire'] == 'LM']
        return
    ligne = next(x for x in get_revision_locataires() if x['id_locataire'] == 'LM')
    assert bool(ligne['is_commercial']) is commercial
    if commercial:

        assert (ligne['val_ref'], ligne['val_last']) == (130.0, None) and ligne['nouveau_loyer'] is None
        assert ligne['irl_dernier_cle'] is None
        assert not ligne.get('irl_motif') and ligne['dpe_gel_bloque'] is False
    else:
        assert ligne['val_last'] != 133.0

def _formulaire_locataire(**extra):
    return {'id_locataire': 'LM2', 'identite_complete': 'Locataire créé', 'id_bien_affecte': 'BM', 'date_entree_bail': '2024-01-01',
            'date_expiration_bail': '2033-01-01', 'loyer_hc_bail': '700', 'charges_bail': '50', 'nb_mois_dg': '1',
            'date_derniere_revision': '2025-04-15', 'trimestre_irl_ref': '', 'statut_locataire': 'Actif', 'type_charges': 'Provision', **extra}

@pytest.mark.parametrize('regime, commercial', [r for r in REGIMES if r[0] != 'Mobilité'], ids=[i for i in REGIMES_IDS if i != 'mobilite'])
def test_aucun_trimestre_n_est_deduit_a_la_creation(db_test, app_test, regime, commercial):
    _bien_locataire_regime(db_test, regime, dpe='C', indice='ILC' if commercial else 'IRL')
    _sql(db_test, "DELETE FROM locataires")
    _ilc(db_test, 'T1', 2024, 130.0)

    periodicite = {'periodicite_revision': 'Annuelle'} if commercial else {}
    page = app_test.post('/locataires/ajouter', data=_formulaire_locataire(indice_type_commercial='ILC', **periodicite),
                         follow_redirects=True).get_data(as_text=True)
    ligne = _sql(db_test, "SELECT trimestre_irl_ref FROM locataires WHERE id_locataire='LM2'")

    assert ligne == [('',)] and 'choisissez-le dans la fiche' in page, regime

@pytest.mark.parametrize('regime, commercial', [r for r in REGIMES if r[0] != 'Mobilité'], ids=[i for i in REGIMES_IDS if i != 'mobilite'])
def test_aucun_trimestre_n_est_deduit_a_la_modification(db_test, app_test, regime, commercial):
    _bien_locataire_regime(db_test, regime, dpe='C', indice='ILC' if commercial else 'IRL')
    _ilc(db_test, 'T1', 2024, 130.0)
    _sql(db_test, "UPDATE locataires SET trimestre_irl_ref='T1-2020',date_derniere_revision='2025-01-10' WHERE id_locataire='LM'")
    données = {'id_locataire': 'LM', 'identite_complete': 'Locataire M', 'id_bien_affecte': 'BM', 'date_entree_bail': '2023-04-01',
               'date_expiration_bail': '2032-04-01', 'loyer_hc_bail': '1000', 'charges_bail': '50', 'nb_mois_dg': '1',
               'date_derniere_revision': '2025-04-15', 'trimestre_irl_ref': 'T1-2020', 'indice_type_commercial': 'ILC'}
    app_test.post('/locataires/LM/modifier', data=données)
    ligne = _sql(db_test, "SELECT trimestre_irl_ref FROM locataires WHERE id_locataire='LM'")

    assert ligne == [('T1-2020',)], regime

@pytest.mark.parametrize('regime, attendu', [('Commercial 3-6-9', True), ('Précaire', True), ('Vide', False), ('Meublé', False)],
                         ids=['commercial_369', 'precaire', 'vide', 'meuble'])
def test_la_generation_du_bail_reconnait_le_regime_commercial(regime, attendu):
    from services.generation_bail import construire_contexte_bail
    contexte = construire_contexte_bail({'type_lot': 'Appartement', 'regime_location': regime})
    assert contexte['is_commercial'] is attendu

def _options(page):
    import re
    return re.findall(r'<option value="(IRL-[^"]+)"', page)

def test_un_indice_ajoute_par_la_modale_apparait_dans_la_liste_de_la_revision_manuelle(contrat, app_test):
    _sql(contrat, "DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T1' AND annee=2026")
    assert 'IRL-T1-2026' not in _options(app_test.get('/revision/manuelle').get_data(as_text=True))
    assert app_test.post('/revision/indice-verifie', data=_indice(trimestre='T1', annee='2026', publie_le='2026-04-15', valeur='150.01')).status_code == 302
    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    assert _options(page).count('IRL-T1-2026') == 2 and 'IRL-T1-2026 — 150.01' in page
    assert sorted(_sql(contrat, "SELECT cle FROM indices_irl WHERE cle='IRL-T1-2026'")) == []

def test_la_liste_manuelle_donne_la_priorite_a_la_valeur_verifiee(contrat, app_test):
    _sql(contrat, "UPDATE indices_irl SET valeur=144.41 WHERE cle='IRL-T2-2024'")
    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    assert 'IRL-T2-2024 — 145.17' in page and 'IRL-T2-2024 — 144.41' not in page

def test_la_liste_manuelle_ne_propose_la_corse_que_si_un_locataire_actif_y_est(contrat, app_test):
    assert not [o for o in _options(app_test.get('/revision/manuelle').get_data(as_text=True)) if o.endswith('-corse')]
    _sql(contrat, "UPDATE contrats_revision_irl SET territoire='corse' WHERE id_locataire='LA'")
    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    assert 'IRL-T2-2025-corse' in _options(page) and 'IRL-T2-2025-corse (Corse) —' in page
    assert not [o for o in _options(page) if o.endswith('-article73')]

def test_la_revision_manuelle_accepte_une_cle_de_territoire_et_stocke_le_trimestre_seul(contrat, app_test):
    _sql(contrat, "UPDATE contrats_revision_irl SET territoire='corse' WHERE id_locataire='LA'")
    reponse = app_test.post('/revision/manuelle', data={
        'id_locataire': 'LA', 'irl_ref_cle': 'IRL-T2-2025-corse', 'irl_nouveau_cle': 'IRL-T2-2026-corse', 'nouveau_loyer': '1050',
        'date_revision': '2026-09-20', 'soumission_revision': 'c' * 32}, follow_redirects=False)
    assert reponse.status_code == 302
    ligne = _sql(contrat, "SELECT trimestre_ref, trimestre_nouveau, indice FROM historique_revisions")
    assert ligne == [('T2-2025', 'T2-2026', 'MANUEL')]

def test_la_liste_manuelle_n_expose_pas_une_ligne_non_verifiee(contrat, app_test):
    _sql(contrat, "DELETE FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T1' AND annee=2026")
    _sql(contrat, "INSERT INTO series_irl_verifiees VALUES ('continental','T1',2026,'777.77','2026-04-15','https://www.insee.fr/x',0)")
    assert 'IRL-T1-2026' not in _options(app_test.get('/revision/manuelle').get_data(as_text=True))

def test_la_liste_manuelle_ignore_le_territoire_d_un_locataire_sorti(contrat, app_test):
    _sql(contrat, "UPDATE contrats_revision_irl SET territoire='corse' WHERE id_locataire='LA'")
    _sql(contrat, "UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='LA'")
    assert not [o for o in _options(app_test.get('/revision/manuelle').get_data(as_text=True)) if o.endswith('-corse')]
