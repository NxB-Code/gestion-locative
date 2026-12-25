"""Documentation retirée de la version publique."""
import json
import re
import sqlite3

from tests.test_revision_irl_serie import contrat  # noqa: F401

def _page(app_test):
    return app_test.get('/revision/manuelle').get_data(as_text=True)

def test_la_page_connait_les_clauses_presentes(contrat, app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET clause=0 WHERE id_locataire='LB'")
    page = _page(app_test)
    clauses = json.loads(re.search(r'const clausesPresentes = (\{.*?\});', page).group(1))
    assert clauses == {'LA': True}

def test_la_page_porte_les_avertissements_et_le_texte_de_la_date(contrat, app_test):
    page = _page(app_test)
    assert 'Peut être rétroactive' not in page
    assert 'Une date passée sert à noter une révision déjà faite.' in page
    assert 'data-trimestre="T2" data-annee="2025"' in page
    assert 'id="avertissementsSaisie"' in page and 'onclick="return demanderConfirmation()"' in page
    for texte in ("ne sont pas à un an d", 'sans clause, pas de révision', 'ne prend pas effet avant votre demande'):
        assert texte in page, texte

def test_la_lettre_d_une_saisie_manuelle_dit_avant_et_apres(contrat, app_test):
    reponse = app_test.post('/revision/manuelle', data={
        'id_locataire': 'LA', 'nouveau_loyer': '1040', 'date_revision': '2026-09-15', 'soumission_revision': 'a' * 32})
    assert reponse.status_code == 302
    lettre = app_test.get(reponse.location).get_data(as_text=True).replace('\xa0', ' ')
    assert 'Loyer mensuel hors charges enregistré' in lettre and 'passera donc' not in lettre
    assert '1 000,00 €</strong> avant' in lettre and '1 040,00 €</strong> après' in lettre
