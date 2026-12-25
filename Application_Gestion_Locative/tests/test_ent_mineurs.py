"""Documentation retirée de la version publique."""
import html as html_lib
import sqlite3

import pytest

from db import rattachement_referentiel as rr
from tests.ec1a_outils import sql

CHAMP = rr.PARAMETRE
DESCRIPTION_EXIGIBILITE = 'Exigibilité de la TVA modifiée'
DEJA_PORTE = "Ce calendrier est déjà appliqué à la société « %s ». Rien n'a été enregistré."
DISCORDANCE = ("Le régime fiscal ou la forme juridique de cette fiche ne correspond pas au calendrier choisi : "
               "il n'est pas appliqué.")

def _creer(client, ident, nom, forme='SCI', regime='IR', calendrier=None, **autres):
    donnees = {'id_societe': ident, 'nom_societe': nom, 'forme_juridique': forme, 'regime_fiscal': regime}
    if calendrier is not None:
        donnees[CHAMP] = calendrier
    donnees.update(autres)
    return client.post('/societes/ajouter', data=donnees)

def _modifier(client, ident, nom, **champs):
    donnees = {'nom_societe': nom}
    donnees.update(champs)
    return client.post('/societes/%s/modifier' % ident, data=donnees)

def _texte(reponse):
    return html_lib.unescape(reponse.get_data(as_text=True))

def _reglages(db):
    return sql(db, "SELECT valeur, id_societe FROM parametres WHERE cle = ? ORDER BY id_societe", (CHAMP,))

def test_m1_fiche_d_une_archivee_enregistrable_avec_son_propre_calendrier(app_test, db_test):
    assert _creer(app_test, 'SOC-M1-A', 'Société A', calendrier='TAMARIX').status_code == 302
    assert app_test.post('/societes/SOC-M1-A/supprimer').status_code == 302
    assert _creer(app_test, 'SOC-M1-B', 'Société B', calendrier='TAMARIX').status_code == 302
    reponse = _modifier(app_test, 'SOC-M1-A', 'Société A', adresse_siege='1 rue Neuve', **{CHAMP: 'TAMARIX'})
    assert reponse.status_code == 302
    assert sql(db_test, "SELECT adresse_siege FROM societes WHERE id_societe = 'SOC-M1-A'") == [('1 rue Neuve',)]
    assert _reglages(db_test) == [('TAMARIX', 'SOC-M1-A'), ('TAMARIX', 'SOC-M1-B')]

def test_m1_le_refus_v3_reste_quand_la_valeur_change_vers_un_calendrier_porte(app_test, db_test):
    assert _creer(app_test, 'SOC-M1-A', 'Société A', calendrier='TAMARIX').status_code == 302
    assert _creer(app_test, 'SOC-M1-C', 'Société C', calendrier='aucun').status_code == 302
    reponse = _modifier(app_test, 'SOC-M1-C', 'Société C', adresse_siege='2 rue Neuve', **{CHAMP: 'TAMARIX'})
    assert reponse.status_code == 422
    assert DEJA_PORTE % 'Société A' in _texte(reponse)
    assert sql(db_test, "SELECT adresse_siege FROM societes WHERE id_societe = 'SOC-M1-C'") == [('',)]
    assert _reglages(db_test) == [('TAMARIX', 'SOC-M1-A'), ('aucun', 'SOC-M1-C')]

def _exigibilite(db, ident):
    from db.tva_exigibilite import exigibilite_tva
    conn = sqlite3.connect(db)
    try:
        return exigibilite_tva(ident, conn)
    finally:
        conn.close()

def _journal_exigibilite(db):
    return sql(db, "SELECT detail_avant, detail_apres, id_societe FROM journal_audit WHERE description = ? "
                   "ORDER BY id_action", (DESCRIPTION_EXIGIBILITE,))

def test_m2_calendrier_passe_a_aucun_et_exigibilite_changee_dans_la_meme_soumission(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = 'SOC-M2-A'
    assert _creer(app_test, ident, 'Société A', forme='Nom propre', regime='LMNP', calendrier='LMNP').status_code == 302
    assert sql(db_test, "SELECT assujetti_tva FROM societes WHERE id_societe = ?", (ident,)) == [(0,)]
    assert rr.rattachement_de_la_societe(ident) == ('LMNP', None)
    assert _exigibilite(db_test, ident) is None
    reponse = _modifier(app_test, ident, 'Société A', **{CHAMP: 'aucun', 'exigibilite_tva': 'encaissements'})
    assert reponse.status_code == 302
    assert rr.rattachement_de_la_societe(ident) == (None, 'aucun')
    assert _exigibilite(db_test, ident) == 'encaissements'
    assert _journal_exigibilite(db_test) == [(f'societe={ident}; exigibilite_tva=à renseigner',
                                              f'societe={ident}; exigibilite_tva=encaissements', ident)]

def test_m3_societe_a_archive_null_reglee_et_conforme_est_rattachee(db_test):
    """Documentation retirée de la version publique."""
    sql(db_test, "INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                 "VALUES ('SOC-M3-NULL', 'Société à archive NULL', 'SCI', 'IR', NULL)")
    sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, 'TAMARIX', 'SOC-M3-NULL')", (CHAMP,))
    assert sql(db_test, "SELECT archive FROM societes WHERE id_societe = 'SOC-M3-NULL'") == [(None,)]
    conn = sqlite3.connect(db_test)
    try:
        assert rr.rattachement_de_la_societe('SOC-M3-NULL', conn) == ('TAMARIX', None)
        assert rr.societe_de_la_cle('TAMARIX', conn) == 'SOC-M3-NULL'

        conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                     "VALUES ('SOC-M3-ZERO', 'Société à archive 0', 'SCI', 'IR', 0)")
        conn.execute("INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, 'TAMARIX', 'SOC-M3-ZERO')", (CHAMP,))
        assert rr.rattachement_de_la_societe('SOC-M3-NULL', conn) == (None, 'doublon')
        assert rr.rattachement_de_la_societe('SOC-M3-ZERO', conn) == (None, 'doublon')
    finally:
        conn.close()

def _messages_en_attente(client):
    """Documentation retirée de la version publique."""
    with client.session_transaction() as session:
        return [(categorie, texte) for categorie, texte in session.pop('_flashes', [])]

def test_m6_creation_d_une_fiche_discordante_dit_v4_apres_l_enregistrement(app_test, db_test):
    reponse = _creer(app_test, 'SOC-M6-A', 'Société A', 'SCI', 'IR', 'SAULE')
    assert reponse.status_code == 302
    assert rr.rattachement_de_la_societe('SOC-M6-A') == (None, 'discordant')
    assert ('warning', DISCORDANCE) in _messages_en_attente(app_test)

    assert _creer(app_test, 'SOC-M6-B', 'Société B', 'SCI', 'IR', 'TAMARIX').status_code == 302
    assert [t for _, t in _messages_en_attente(app_test) if t == DISCORDANCE] == []

    reponse = _creer(app_test, 'SOC-M6-C', 'Société C', 'SCI', 'IR', 'LMNP')
    assert reponse.status_code == 302
    assert DISCORDANCE in _texte(app_test.get(reponse.headers['Location']))

def test_m6_modification_vers_une_fiche_discordante_dit_v4_apres_l_enregistrement(app_test, db_test):
    assert _creer(app_test, 'SOC-M6-A', 'Société A', 'SCI', 'IS', 'SAULE').status_code == 302
    assert [t for _, t in _messages_en_attente(app_test) if t == DISCORDANCE] == []
    reponse = _modifier(app_test, 'SOC-M6-A', 'Société A', regime_fiscal='IR')
    assert reponse.status_code == 302
    assert rr.rattachement_de_la_societe('SOC-M6-A') == (None, 'discordant')
    assert ('warning', DISCORDANCE) in _messages_en_attente(app_test)

    assert _creer(app_test, 'SOC-M6-B', 'Société B', 'SCI', 'IR', 'TAMARIX').status_code == 302
    _messages_en_attente(app_test)
    assert _modifier(app_test, 'SOC-M6-B', 'Société B renommée').status_code == 302
    assert [t for _, t in _messages_en_attente(app_test) if t == DISCORDANCE] == []

def test_m4_textes_du_journal_de_la_reprise_et_retour_independant_de_la_description(db_test):
    from db import migration_ent_reprise_rattachement as reprise
    sql(db_test, "INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                 "VALUES ('Tamarix', 'Tamarix', 'SCI', 'IR', 0), ('Le Saule', 'Le Saule', 'SCI', 'IS', 0)")
    conn = sqlite3.connect(db_test)
    try:
        assert reprise.migrer_reprise_rattachement(conn) == 2
        conn.commit()
        lignes = conn.execute("SELECT description, detail_avant, detail_apres, type_action FROM journal_audit "
                              "WHERE type_action = 'reprise_rattachement' ORDER BY id_action").fetchall()
        assert [l[0] for l in lignes] == ["Calendrier à appliquer repris de la version précédente."] * 2

        assert all(reprise.ID_MIGRATION not in ' '.join(str(c) for c in l) for l in lignes)

        conn.execute("UPDATE journal_audit SET description = 'texte quelconque' WHERE type_action = 'reprise_rattachement'")
        conn.commit()
        assert reprise.annuler_reprise(conn) == 2
        conn.commit()
        retours = conn.execute("SELECT description, detail_avant, detail_apres FROM journal_audit "
                               "WHERE type_action = 'annulation_reprise_rattachement' ORDER BY id_action").fetchall()
        assert [r[0] for r in retours] == ["Reprise du calendrier à appliquer annulée."] * 2
        assert all(reprise.ID_MIGRATION not in ' '.join(str(c) for c in r) for r in retours)
        assert conn.execute("SELECT COUNT(*) FROM parametres WHERE cle = ? AND TRIM(valeur) <> ''",
                            (CHAMP,)).fetchone() == (0,)
    finally:
        conn.close()
