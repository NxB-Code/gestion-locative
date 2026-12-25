"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import urlsplit

import pytest

from tests.test_vc01_concurrence import browser
from tests.test_vc02_operations_contextuelles import operations
from tests.test_vc05_navigateur import banque, ouvrir_recherche

def _etat(path):
    with sqlite3.connect(path) as db:
        return {
            'paiements': db.execute("SELECT id_transaction, montant_paye, date_paiement FROM flux_paiements_details "
                                    "ORDER BY id").fetchall(),
            'loyer': db.execute("SELECT total_encaisse_reel, rapproche FROM flux_financiers "
                                "WHERE id_transaction = 'VC-F1'").fetchone(),
            'ligne': db.execute("SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne = 'VC05-R1'").fetchone(),
            'rattachees': db.execute("SELECT COUNT(*) FROM journal_audit WHERE type_action = 'ligne_rattachee'").fetchone()[0]}

@pytest.mark.parametrize('chemin', ['main', 'suggestion'])
@pytest.mark.parametrize('bouton, ajoute', [("C'est ce paiement", False), ("C'est un autre paiement", True)],
                         ids=['deja_saisi', 'autre'])
def test_nav_le_bouton_clique_decide_de_ce_qui_est_ecrit(banque, chemin, bouton, ajoute):
    """Documentation retirée de la version publique."""
    page, frame, path, events = banque
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement) "
                   "VALUES ('VC-F1', '2026-08-05', 10000, 'Espèces')")
    if chemin == 'main':
        ouvrir_recherche(frame)
        frame.locator('#matcher_tbody tr').filter(has_text='Dossier fictif 1').first.click()
        zone = frame.locator('#matcher_apercu')
    else:
        frame.locator('button[data-bs-target="#modalSuggestions"]').first.click()
        zone = frame.locator('#sugg_results')
    cible = zone.locator('button', has_text=bouton)
    cible.wait_for(state='visible')
    assert zone.locator('button').count() == 2
    assert 'Déjà saisi : 100,00' in zone.inner_text() and 'le 05/08/2026 (Espèces)' in zone.inner_text()
    if chemin == 'main':
        assert frame.locator('#matcher_submit').is_hidden()
    with page.expect_response(lambda r: r.request.method == 'POST' and urlsplit(r.url).path.endswith('/matcher'),
                              timeout=60000):
        cible.click()
    assert len([e for e in events if e['method'] == 'POST']) == 1
    saisi = ('VC-F1', 10000, '2026-08-05')
    assert _etat(path) == {
        'paiements': [saisi, ('VC-F1', 10000, '2026-08-20')] if ajoute else [saisi],
        'loyer': (20000 if ajoute else 10000, 1),
        'ligne': ('Rapproché', 'VC-F1'),
        'rattachees': 0 if ajoute else 1}

@pytest.mark.parametrize('chemin', ['main', 'suggestion'])
@pytest.mark.parametrize('jour, ancien', [('2026-08-05', True), ('2026-08-15', False)], ids=['15_jours_avant', '5_jours_avant'])
def test_nav_un_paiement_note_bien_avant_la_banque_est_dit_et_passe_en_second(banque, chemin, jour, ancien):
    """Documentation retirée de la version publique."""
    page, frame, path, events = banque
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement) "
                   "VALUES ('VC-F1', ?, 10000, 'Espèces')", (jour,))
    if chemin == 'main':
        ouvrir_recherche(frame)
        frame.locator('#matcher_tbody tr').filter(has_text='Dossier fictif 1').first.click()
        zone = frame.locator('#matcher_apercu')
    else:
        frame.locator('button[data-bs-target="#modalSuggestions"]').first.click()
        zone = frame.locator('#sugg_results')
    zone.locator('button', has_text="C'est ce paiement").wait_for(state='visible')
    boutons = [b.strip() for b in zone.locator('button').all_inner_texts()]
    assert boutons == (["C'est un autre paiement", "C'est ce paiement"] if ancien
                       else ["C'est ce paiement", "C'est un autre paiement"])
    phrase = ("Ce paiement est noté plus de 10 jours avant le virement. Si le virement paie un autre mois, créez d'abord ce "
              "mois.")
    assert zone.inner_text().count(phrase) == int(ancien)
    assert not [e for e in events if e['method'] == 'POST']

@pytest.mark.parametrize('lente', ['#modalSuggestions .modal-dialog', '.modal-backdrop ~ .modal-backdrop'], ids=['suggestions', 'recherche'])
def test_nav_recherche_manuelle_pendant_l_ouverture_des_suggestions(banque, lente):
    """Documentation retirée de la version publique."""
    page, frame, path, events = banque
    frame.add_style_tag(content=f'{lente} {{ transition-duration: 1s !important; }}')
    frame.evaluate("""() => {
        document.querySelector('button[data-bs-target="#modalSuggestions"]').click();
        document.getElementById('sugg_manual_btn').click();
    }""")
    frame.locator('#modalMatcher.show').wait_for(state='visible')
    frame.locator('#matcher_tbody tr').filter(has_text='Dossier fictif 1').first.click(timeout=8000)
    frame.locator('#modalSuggestions').wait_for(state='hidden')
    assert frame.locator('#modalMatcher').is_visible()
