"""Documentation retirée de la version publique."""
import shutil
import sqlite3
from pathlib import Path

import pytest

from tests.ec1a_outils import lecture, sql

RACINE_APP = Path(__file__).resolve().parent.parent
TABLES = RACINE_APP / 'db' / 'echeances_tables'
AUJOURDHUI = '2026-11-12'

FICHE = {
    'TAMARIX': ('SCI', '2072-IR'),
    'ORMAIE': ('SCI', '2072-IR'),
    'SAULE': ('SCI', 'IS'),
    'LMNP': ('Entreprise individuelle', 'LMNP'),
}

def _societe(db, ident, forme='SCI', regime_2026='2072-IR', regime=''):
    sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, regime_fiscal_2026, forme_juridique, "
            "date_cloture_exercice, archive) VALUES (?, ?, ?, ?, ?, ?, 0)",
        (ident, f'Nom de {ident}', regime, regime_2026, forme, '31/12'))

def _regler(db, ident, valeur):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import ecrire_reglage
    conn = sqlite3.connect(db)
    try:
        ecrire_reglage(conn, ident, valeur)
        conn.commit()
    finally:
        conn.close()

def _rattachee(db, ident, cle):
    """Documentation retirée de la version publique."""
    forme, regime_2026 = FICHE[cle]
    _societe(db, ident, forme=forme, regime_2026=regime_2026)
    _regler(db, ident, cle)

def _dossier_avec_attestation_ormaie(tmp_path):
    """Documentation retirée de la version publique."""
    for millesime in (2025, 2026):
        shutil.copyfile(TABLES / f'echeances_{millesime}.csv', tmp_path / f'echeances_{millesime}.csv')
    (tmp_path / 'depots_attestes.csv').write_text(
        "entite;formulaire;millesime;date_envoi;source;degre;ref_depot;ref_date;periode_fin\n"
        "ORMAIE;2072;2025;2026-05-15;essai — envoyé le 15/05/2026;certain;"
        "entites.csv|ORMAIE|autre;echeances.csv|E-024|preuve_depot;\n", encoding='utf-8', newline='')
    return tmp_path

def _entites(donnees):
    return {e['cle']: e for e in donnees['entites']}

def test_la_table_des_entites_ne_porte_plus_d_identifiant():
    from db import echeances
    assert echeances.ENTITES_REFERENTIEL == (
        ('TAMARIX', "SCI à l'impôt sur le revenu (déclaration 2072)"),
        ('LMNP', 'Location meublée au régime réel (déclaration 2031)'),
        ('SAULE', "SCI à l'impôt sur les sociétés, exercice clos le 30 juin (déclaration 2065)"),
        ('ORMAIE', "SCI à l'impôt sur le revenu, avec comptes courants d'associés et copropriété (déclaration 2072)"),
        ('PPH', 'Biens détenus en nom propre'))

def test_calendrier_societe_a_identifiant_libre_rattachee(db_test):
    _rattachee(db_test, 'SOC-LIBRE-A', 'TAMARIX')
    _societe(db_test, 'SOC-LIBRE-B')
    conn = lecture(db_test)
    try:
        from db import echeances
        donnees = echeances.calendrier(conn, 2026, AUJOURDHUI)
    finally:
        conn.close()
    entites = _entites(donnees)

    assert [e['cle'] for e in donnees['entites']] == ['TAMARIX']
    assert (entites['TAMARIX']['id_societe'], entites['TAMARIX']['nom']) == ('SOC-LIBRE-A', 'Nom de SOC-LIBRE-A')
    assert len(entites['TAMARIX']['lignes']) == 7 and entites['TAMARIX']['lignes'][0]['date']
    assert 'presente' not in entites['TAMARIX'] and 'hors_base' not in entites['TAMARIX'] and 'hors_referentiel' not in donnees
    assert donnees['sans_calendrier'] == [{'id_societe': 'SOC-LIBRE-B', 'nom': 'Nom de SOC-LIBRE-B', 'motif': 'a_renseigner',
                                           'texte_motif': "le calendrier à appliquer est à renseigner sur sa fiche"}]
    assert donnees['nb_societes_actives'] == 2

def test_calendrier_identifiant_d_origine_sans_reglage_n_est_pas_rattache(db_test):
    _societe(db_test, 'Tamarix')
    _societe(db_test, 'BIC', forme='Entreprise individuelle', regime_2026='LMNP')
    conn = lecture(db_test)
    try:
        from db import echeances
        donnees = echeances.calendrier(conn, 2026, AUJOURDHUI)
    finally:
        conn.close()
    assert donnees['entites'] == []
    assert [(s['id_societe'], s['motif']) for s in donnees['sans_calendrier']] == [('BIC', 'a_renseigner'),
                                                                                  ('Tamarix', 'a_renseigner')]

def test_le_filtre_du_calendrier_passe_par_la_cle_de_la_societe(db_test):
    _rattachee(db_test, 'SOC-LIBRE-A', 'ORMAIE')
    _societe(db_test, 'SOC-LIBRE-B')
    _societe(db_test, 'Ormaie')
    conn = lecture(db_test)
    try:
        from db import echeances
        rattachee = echeances.calendrier(conn, 2026, AUJOURDHUI, id_societe='SOC-LIBRE-A')
        libre = echeances.calendrier(conn, 2026, AUJOURDHUI, id_societe='SOC-LIBRE-B')
        origine = echeances.calendrier(conn, 2026, AUJOURDHUI, id_societe='Ormaie')
    finally:
        conn.close()
    assert [(e['cle'], e['id_societe']) for e in rattachee['entites']] == [('ORMAIE', 'SOC-LIBRE-A')]
    assert libre['entites'] == [] and origine['entites'] == []

def test_calendrier_une_seule_lecture_groupee_des_rattachements(db_test, monkeypatch):
    _rattachee(db_test, 'SOC-LIBRE-A', 'TAMARIX')
    _rattachee(db_test, 'SOC-LIBRE-B', 'SAULE')
    from db import rattachement_referentiel as rr
    from db import echeances
    appels = []
    reel = rr.rattachements_des_societes

    def compte(conn):
        appels.append(1)
        return reel(conn)
    monkeypatch.setattr(rr, 'rattachements_des_societes', compte)
    conn = lecture(db_test)
    try:
        echeances.calendrier(conn, 2026, AUJOURDHUI)
        echeances.calendrier(conn, 2026, AUJOURDHUI, id_societe='SOC-LIBRE-B')
    finally:
        conn.close()
    assert len(appels) == 2

def test_calendrier_societe_discordante_ou_doublon_n_est_pas_presente(db_test):
    _societe(db_test, 'SOC-LIBRE-A', forme='SCI', regime_2026='IS')
    _regler(db_test, 'SOC-LIBRE-A', 'TAMARIX')
    _rattachee(db_test, 'SOC-LIBRE-B', 'SAULE')
    _societe(db_test, 'SOC-LIBRE-C', forme='SCI', regime_2026='IS')
    _regler(db_test, 'SOC-LIBRE-C', 'SAULE')
    conn = lecture(db_test)
    try:
        from db import echeances
        donnees = echeances.calendrier(conn, 2026, AUJOURDHUI)
    finally:
        conn.close()
    assert donnees['entites'] == []
    assert {s['id_societe']: (s['motif'], s['texte_motif']) for s in donnees['sans_calendrier']} == {
        'SOC-LIBRE-A': ('discordant', "le calendrier choisi ne correspond pas à son régime fiscal ou à sa forme juridique"),
        'SOC-LIBRE-B': ('doublon', "le calendrier choisi est aussi appliqué à la société « Nom de SOC-LIBRE-C »"),
        'SOC-LIBRE-C': ('doublon', "le calendrier choisi est aussi appliqué à la société « Nom de SOC-LIBRE-B »")}

def _alertes_2072(db, repertoire, id_societe=None):
    from db import echeances
    conn = lecture(db)
    try:
        return [(a['id_societe'], a['annee']) for a in
                echeances.alertes_2072_a_confirmer(conn, AUJOURDHUI, id_societe=id_societe, repertoire=repertoire)]
    finally:
        conn.close()

def test_alerte_2072_l_attestation_suit_le_rattachement(db_test, tmp_path):
    dossier = _dossier_avec_attestation_ormaie(tmp_path)
    _rattachee(db_test, 'SOC-LIBRE-A', 'ORMAIE')
    _societe(db_test, 'SOC-LIBRE-B')
    _societe(db_test, 'Ormaie')
    assert _alertes_2072(db_test, dossier, 'SOC-LIBRE-A') == []
    assert _alertes_2072(db_test, dossier, 'SOC-LIBRE-B') == [('SOC-LIBRE-B', 2025)]
    assert _alertes_2072(db_test, dossier, 'Ormaie') == [('Ormaie', 2025)]

def test_alerte_2072_une_seule_lecture_groupee_des_rattachements(db_test, tmp_path, monkeypatch):
    dossier = _dossier_avec_attestation_ormaie(tmp_path)
    _rattachee(db_test, 'SOC-LIBRE-A', 'ORMAIE')
    _societe(db_test, 'SOC-LIBRE-B')
    _societe(db_test, 'SOC-LIBRE-C')
    from db import rattachement_referentiel as rr
    appels = []
    reel = rr.rattachements_des_societes

    def compte(conn):
        appels.append(1)
        return reel(conn)
    monkeypatch.setattr(rr, 'rattachements_des_societes', compte)
    assert _alertes_2072(db_test, dossier) == [('SOC-LIBRE-B', 2025), ('SOC-LIBRE-C', 2025)]
    assert len(appels) == 1

def test_das2_la_cle_suit_le_rattachement(db_test):
    _rattachee(db_test, 'SOC-LIBRE-A', 'SAULE')
    _societe(db_test, 'SOC-LIBRE-B')
    _societe(db_test, 'Le Saule', regime_2026='IS')
    from db import das2
    conn = lecture(db_test)
    try:
        assert das2._cle_referentiel('SOC-LIBRE-A', conn) == 'SAULE'
        assert das2._cle_referentiel('SOC-LIBRE-A') == 'SAULE'
        assert das2._cle_referentiel('SOC-LIBRE-B', conn) is None
        assert das2._cle_referentiel('Le Saule', conn) is None
        cles = {e['id_societe']: e['cle'] for e in das2.cumul_das2(conn, 2025, AUJOURDHUI)['entites']}
    finally:
        conn.close()
    assert cles == {'Le Saule': None, 'SOC-LIBRE-A': 'SAULE', 'SOC-LIBRE-B': None}

def test_fonds_travaux_l_attestation_de_l_entite_suit_le_rattachement(db_test, tmp_path):
    dossier = _dossier_avec_attestation_ormaie(tmp_path)
    _rattachee(db_test, 'SOC-LIBRE-A', 'ORMAIE')
    _societe(db_test, 'SOC-LIBRE-B')
    _societe(db_test, 'Ormaie')
    from db.fonds_travaux_copro import etat_depot_fonds
    conn = lecture(db_test)
    try:
        def etat(ident):
            return etat_depot_fonds(conn, ident, 2025, True, '2026-05-16', dossier)
        rattachee, libre, origine = etat('SOC-LIBRE-A'), etat('SOC-LIBRE-B'), etat('Ormaie')
    finally:
        conn.close()
    assert (rattachee['code'], rattachee['motif']) == ('a_confirmer', 'atteste')
    assert (libre['code'], libre['motif']) == ('non_depose', None)
    assert (origine['code'], origine['motif']) == ('non_depose', None)

def test_delai_statuts_suit_le_rattachement(db_test):
    _rattachee(db_test, 'SOC-LIBRE-A', 'TAMARIX')
    _rattachee(db_test, 'SOC-LIBRE-B', 'ORMAIE')
    _societe(db_test, 'SOC-LIBRE-C')
    _societe(db_test, 'Tamarix')
    from db.fiscal.associes import renvoi_statuts_approbation, DELAIS_STATUTS_CONNUS
    assert DELAIS_STATUTS_CONNUS == {'TAMARIX': 'six mois après la clôture'}
    connu = ("délai d'approbation fixé par les statuts : six mois après la clôture", True)
    inconnu = ("délai d'approbation : selon les statuts (à vérifier)", False)
    assert renvoi_statuts_approbation('SOC-LIBRE-A') == connu
    conn = lecture(db_test)
    try:
        assert renvoi_statuts_approbation('SOC-LIBRE-A', conn) == connu
        assert renvoi_statuts_approbation('SOC-LIBRE-B', conn) == inconnu
        assert renvoi_statuts_approbation('SOC-LIBRE-C', conn) == inconnu
        assert renvoi_statuts_approbation('Tamarix', conn) == inconnu
    finally:
        conn.close()
    assert renvoi_statuts_approbation('') == inconnu and renvoi_statuts_approbation(None) == inconnu

def test_proposition_de_periodicite_suit_le_rattachement(db_test):
    _rattachee(db_test, 'SOC-LIBRE-A', 'SAULE')
    _rattachee(db_test, 'SOC-LIBRE-B', 'LMNP')
    _rattachee(db_test, 'SOC-LIBRE-C', 'TAMARIX')
    _societe(db_test, 'SOC-LIBRE-D')
    _societe(db_test, 'Le Saule', regime_2026='IS')
    _societe(db_test, 'BIC', forme='Entreprise individuelle', regime_2026='LMNP')
    from db.tva_periodicite import periodicite_proposee, PERIODICITES_PROPOSEES
    assert PERIODICITES_PROPOSEES == {'SAULE': 'mensuelle', 'LMNP': 'trimestrielle'}
    assert periodicite_proposee('SOC-LIBRE-A') == 'mensuelle'
    conn = lecture(db_test)
    try:
        assert periodicite_proposee('SOC-LIBRE-A', conn) == 'mensuelle'
        assert periodicite_proposee('SOC-LIBRE-B', conn) == 'trimestrielle'
        assert periodicite_proposee('SOC-LIBRE-C', conn) is None
        assert periodicite_proposee('SOC-LIBRE-D', conn) is None
        assert periodicite_proposee('Le Saule', conn) is None and periodicite_proposee('BIC', conn) is None
    finally:
        conn.close()
    assert periodicite_proposee('') is None and periodicite_proposee(None) is None

def test_la_liste_des_redevables_est_des_cles_du_referentiel():
    """Documentation retirée de la version publique."""
    from db.tva_periodicite import ENTITES_REDEVABLES_REFERENTIEL
    assert ENTITES_REDEVABLES_REFERENTIEL == ('SAULE', 'LMNP')
