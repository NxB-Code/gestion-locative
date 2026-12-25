"""Documentation retirée de la version publique."""
import html
import re
import sqlite3
from contextlib import closing

import pytest
from flask import url_for

def _page_sauvegardes(app_test):
    with app_test.application.test_request_context():
        adresse = url_for('parametres.backup')
    return html.unescape(app_test.get(adresse).get_data(as_text=True))

def test_c4_2_la_copie_rapide_dit_qu_elle_est_sans_les_documents(app_test, db_test):
    page = ' '.join(re.sub('<[^>]+>', ' ', _page_sauvegardes(app_test)).split())
    bouton = page.split('Sauvegarder maintenant', 1)[1].split('Lancer la sauvegarde', 1)[0]
    assert 'sans les documents' in bouton and 'ensemble complet' in bouton
    assert page.count('sans les documents') == 2 and 'copie complète de la base' not in page

@pytest.mark.parametrize('mois, archive, attendue', [
    ('2027-01', 0, False), ('2026-12', 0, False), (None, 0, True), ('2027-01', 1, True),
], ids=['base_neuve_2027', 'loyer_de_2026', 'aucun_loyer', 'loyer_archive'])
def test_c4_1_les_loyers_ne_sont_reclames_qu_a_un_locataire_qui_n_en_a_aucun(app_test, db_test, mois, archive, attendue):
    with closing(sqlite3.connect(db_test)) as conn:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_c4', 'SCI C4', 0)")
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive,"
                     " gestion_deleguee)"
                     " VALUES ('bien_c4', 'soc_c4', 'Adresse fictive A', 'Appartement', 40.0, 'Loué', 0, 0)")
        conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire,"
                     " loyer_hc_bail, archive) VALUES ('loc_c4', 'bien_c4', 'Fictif C4', '2025-01-01', 'Actif', 70000, 0)")
        if mois:
            conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, total_appele,"
                         " archive) VALUES ('T-C4', ?, 'loc_c4', 70000, 70000, ?)", (mois, archive))
        conn.commit()
        conn.row_factory = sqlite3.Row
        from services.saisie_guidee import construire_parcours_saisie
        actions = {a['libelle']: a['memo'] for a in construire_parcours_saisie(conn)['actions_enrichies']}
    assert ('Créer les loyers du mois' in actions) is attendue
    assert not [libelle for libelle in actions if 'flux' in libelle.lower()]
    if attendue:
        assert 'premier mois suivi dans cette base' in actions['Créer les loyers du mois']

def test_c4_memo_du_dpe_dit_la_regle_de_l_article_6():
    """Documentation retirée de la version publique."""
    from services.saisie_guidee import _trouver_memo
    memo = _trouver_memo('Rattacher un DPE au bien B1')
    assert re.search('Classé G : [^.]*depuis le 01/01/2025', memo) and re.search('Classé F : [^.]*01/01/2028', memo)
