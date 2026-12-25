"""Documentation retirée de la version publique."""
import sqlite3

from tests.test_revision_irl_serie import calc, contrat  # noqa: F401

def test_la_lettre_d_un_forfait_ne_dit_pas_provisions(contrat, app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE locataires SET loyer_hc_bail=50000, loyer_hc_indexe=50000, charges_bail=4000, "
                  "charges_actuelles=4000 WHERE id_locataire='LA'")
        c.execute("UPDATE series_irl_verifiees SET valeur='102' WHERE territoire='continental' AND trimestre='T2' "
                  "AND annee=2026")
    p = calc(contrat)
    assert p['nouveau_loyer'] == 51000
    reponse = app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']})
    lettre = app_test.get(reponse.location).get_data(as_text=True)
    assert 'Le montant de vos charges ne change pas à ce stade.' in lettre
    assert 'provisions' not in lettre.lower()
