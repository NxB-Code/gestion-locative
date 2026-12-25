"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

from db.loyers import ajouter_paiement_detail
from tests.test_ca1_1_quittances_ventilation import (   # noqa: F401  (outils et fixture du document mensuel)
    M1, _generer, _p, _pdf, _seed, _tx, moteur_pdf,
)

def test_deux_versements_de_dates_differentes_la_ligne_d_arriere_ne_porte_aucune_date(db_test, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    for jour, montant in (('05', 30000), ('20', 10000)):
        ajouter_paiement_detail(_tx(1), f'{M1}-{jour}', montant, 'Virement', 'REF-TB4', '',
                                autoriser_trop_percu=True, autoriser_date_future=True)

    _pdf(app_test, moteur_pdf, f'/quittances/{_tx(1)}/pdf')
    brut = moteur_pdf[-1]

    assert _p(brut, 'versement-arriere') == "Versement reçu, imputé sur l'arriéré antérieur : 300,00 €"
    assert BeautifulSoup(brut, 'html.parser').find(id='dernier-versement-le').get_text(strip=True) == 'Dernier versement le 20/01/2026'
