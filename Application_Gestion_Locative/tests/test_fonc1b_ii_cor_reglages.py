"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

from tests.test_portefeuille_visuel import page

RACINE = Path(__file__).resolve().parent.parent

REGLAGES = {
    'smtp_host': 'smtp.fictif.invalid', 'smtp_port': '2525', 'smtp_user': 'envoi@fictif.invalid',
    'smtp_from': 'bailleur@fictif.invalid', 'smtp_mdp': 'mdp-factice-c5', 'smtp_password': 'mdp-factice-c5',
    'alertes_bail_actif': '1', 'alertes_bail_dest': 'alerte@fictif.invalid', 'alertes_bail_jours': '45',
    'auto_quittance_email': '1',
}
ECRAN = '/espace/reglages?section=courriers'

@pytest.fixture
def reglages(app_test, db_test):
    from database import set_parametre
    for cle, valeur in REGLAGES.items():
        set_parametre(cle, valeur)
    return app_test, db_test

def _parametres(db):
    conn = sqlite3.connect(db)
    try:
        return dict(conn.execute("SELECT cle, valeur FROM parametres").fetchall())
    finally:
        conn.close()

def test_l_envoi_est_bien_coupe_dans_ce_semis(reglages):
    from database import get_parametres_smtp
    assert get_parametres_smtp()['smtp_host'] == ''

def test_sous_la_coupure_l_ecran_courriers_ne_montre_aucun_reglage_d_envoi_et_les_garde(reglages):

    client, db = reglages
    soup = page(client, ECRAN)
    assert not soup.select('[name^=smtp_]') and 'mdp-factice-c5' not in str(soup)
    assert {cle: _parametres(db).get(cle) for cle in REGLAGES} == REGLAGES
    from database import set_parametre
    set_parametre('envoi_courriels_actif', '1')
    soup = page(client, ECRAN)
    for cle in ('smtp_host', 'smtp_port', 'smtp_user', 'smtp_from'):
        assert soup.select_one(f'[name={cle}]')['value'] == REGLAGES[cle], cle
    assert 'mdp-factice-c5' not in str(soup)

def test_enregistrer_l_ecran_courriers_tel_que_rendu_ne_change_aucun_reglage(reglages):
    client, db = reglages
    from database import set_parametre
    set_parametre('envoi_courriels_actif', '1')
    avant = _parametres(db)
    soup = page(client, ECRAN)
    form = soup.select_one('.eo-form')
    champs = {e['name']: e.get('value', '') for e in form.select('input[name]')}
    reponse = client.post(form['action'], data=champs)
    assert reponse.status_code == 302
    apres = _parametres(db)

    differences = {k for k in set(avant) | set(apres) if avant.get(k) != apres.get(k)}
    assert differences == set(), {k: (avant.get(k), apres.get(k)) for k in differences}
    assert apres['smtp_host'] == REGLAGES['smtp_host'] and apres['smtp_mdp'] == REGLAGES['smtp_mdp']

def test_aucun_autre_formulaire_d_ecriture_n_est_prerempli_par_le_point_coupe():

    lecteurs = []
    for chemin in list((RACINE / 'routes').rglob('*.py')) + list((RACINE / 'services').rglob('*.py')) + [RACINE / 'helpers.py']:
        source = chemin.read_text(encoding='utf-8', errors='replace')
        for n, ligne in enumerate(source.splitlines(), 1):
            if re.search(r'(?<![\w.])get_parametres_smtp\(\)', ligne):
                lecteurs.append((chemin.relative_to(RACINE).as_posix(), n))
    fichiers = sorted({f for f, _ in lecteurs})
    assert fichiers == ['helpers.py', 'routes/flux.py', 'routes/locatif/avis.py', 'routes/locatif/contentieux.py',
                        'routes/locatif/relances.py'], lecteurs

    assert 'routes/parametres.py' not in fichiers
    parametres = (RACINE / 'routes' / 'parametres.py').read_text(encoding='utf-8')
    assert 'get_parametres_smtp_bruts()' in parametres
