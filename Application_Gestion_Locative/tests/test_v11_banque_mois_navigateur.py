"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import urlsplit

import pytest

from tests.test_vc01_concurrence import browser  # noqa: F401
from tests.test_vc02_operations_contextuelles import operations  # noqa: F401
from tests.test_vc05_navigateur import banque  # noqa: F401

@pytest.mark.parametrize('ecran', ['releve', 'recapitulatif'])
@pytest.mark.parametrize('mois, doute', [('2026-07', True), ('2026-08', False)], ids=['loyer_de_juillet', 'loyer_d_aout'])
def test_nav_une_question_se_montre_sans_etoile_et_dit_le_loyer_attendu(banque, mois, doute, ecran):  # noqa: F811
    _, frame, path, events = banque
    with sqlite3.connect(path) as db:
        db.execute("UPDATE flux_financiers SET mois_facturation = ? WHERE id_transaction = 'VC-F1'", (mois,))
        db.execute("INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement) "
                   "VALUES ('VC-F1', '2026-07-30', 10000, 'Espèces')")
        db.execute("UPDATE releve_bancaire SET id_import = 'IMP-BM', date_operation = '2026-08-04', libelle = 'VIR ' || (SELECT l.identite_complete FROM locataires l "
                   "JOIN flux_financiers f ON f.id_locataire = l.id_locataire WHERE f.id_transaction = 'VC-F1') WHERE id_ligne = 'VC05-R1'")
        db.execute("INSERT INTO import_rapports (id_import, id_societe, resume_json) VALUES ('IMP-BM', 'VC-S1', '{}')")
    if ecran == 'recapitulatif':
        adresse = urlsplit(frame.url)
        frame.goto(f'{adresse.scheme}://{adresse.netloc}/rapprochement/import/IMP-BM?carte_interne=1', wait_until='networkidle')
    frame.locator('button[data-id="VC05-R1"].btn-suggestions').click()
    zone = frame.locator('#sugg_results')
    zone.locator('button', has_text="C'est ce paiement").wait_for(state='visible')
    boutons = [b.strip() for b in zone.locator('button').all_inner_texts()]
    assert boutons == (["C'est un autre paiement", "C'est ce paiement"] if doute
                       else ["C'est ce paiement", "C'est un autre paiement"])
    texte = zone.inner_text()
    assert texte.count("Ce virement paie peut-être un autre loyer : celui de 08/2026 n'est pas encore créé (à créer s'il est dû).") == int(doute)
    assert 'plus de 10 jours' not in texte
    assert '⭐' not in texte and '100%' not in texte and zone.locator('.badge.bg-success').count() == 0
    assert not [e for e in events if e['method'] == 'POST']
