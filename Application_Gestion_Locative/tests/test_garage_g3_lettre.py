"""Documentation retirée de la version publique."""
import pytest

from db import indexation_garage as ig
from tests.test_garage_g2_ecrans import PAGE, SAISIE, VU_LE, _page, base, client      # noqa: F401 (fixtures)

LETTRE = '/revision/loc_g/lettre'
INTERDITS = ('1989', '17-1', 'Code de commerce', 'DPE', 'IRL', 'référence des loyers')

def _revisee(conn, **plus):
    ig.enregistrer_clause(conn, 'loc_g', dict(SAISIE, base_valeur='2000', **plus), aujourd_hui=VU_LE)
    ig.appliquer_garage(conn, 'loc_g', ig.apercu_garage(conn, 'loc_g', VU_LE)['empreinte'], VU_LE)
    conn.commit()

def test_la_lettre_dit_les_indices_et_les_montants_de_la_derniere_revision(client, base):
    _revisee(base)
    page = _page(client, LETTRE)
    for attendu in ('Votre contrat prévoit la révision annuelle selon l', 'indice du coût de la construction',
                    '2e trimestre 2025', '2075', '2e trimestre 2026', '2050', '− 1,20 %', '91,82 €', '90,71 €',
                    '01/11/2026'):
        assert attendu in page, attendu
    for interdit in INTERDITS:
        assert interdit not in page, interdit

def test_la_lettre_lit_la_preuve_pas_un_nouveau_calcul(client, base):
    _revisee(base)
    base.execute("UPDATE series_ilc_verifiees SET valeur = '2500' WHERE indice = 'ICC' AND annee = 2026")
    base.commit()
    page = _page(client, LETTRE)
    assert '90,71 €' in page and '2500' not in page

def test_forfait_non_revise(client, base):
    _revisee(base, forfait_revise='0')
    page = _page(client, LETTRE)
    assert 'Le forfait de charges ne change pas.' in page and '91,31 €' in page and '90,37 €' in page

def _charges(conn, centimes):
    conn.execute("UPDATE locataires SET charges_actuelles = ? WHERE id_locataire = 'loc_g'", (centimes,))
    conn.commit()

def test_forfait_non_revise_mais_change_depuis_les_references(client, base):
    """Documentation retirée de la version publique."""
    ig.enregistrer_clause(base, 'loc_g', dict(SAISIE, base_valeur='2000', forfait_revise='0'), aujourd_hui=VU_LE)
    _charges(base, 1200)
    apercu = ig.apercu_garage(base, 'loc_g', VU_LE)
    assert [(e['forfait_avant'], e['forfait_apres']) for e in apercu['echeances']] == [(1200, 1200)] * 2
    ig.appliquer_garage(base, 'loc_g', apercu['empreinte'], VU_LE)
    base.commit()
    page = _page(client, LETTRE)
    assert '12,00 €' in page and '89,81 €' in page and '88,87 €' in page
    assert '13,50 €' not in page and '90,37 €' not in page

    _charges(base, 1500)
    apercu = ig.apercu_garage(base, 'loc_g', VU_LE)
    assert (apercu['discordant'], apercu['a_refaire'], apercu['a_enregistrer']) == (False, [], [])
    assert [e['forfait_apres'] for e in apercu['echeances']] == [1200, 1200]
    assert '88,87 €' in _page(client, LETTRE)

def test_une_provision_n_est_jamais_dite_forfait(client, base):
    base.execute("UPDATE locataires SET type_charges = 'Provision' WHERE id_locataire = 'loc_g'")
    base.commit()
    page = _page(client, PAGE)
    assert 'Provision pour charges par mois' in page and 'Le contrat révise-t-il aussi la provision' in page
    _revisee(base, forfait_revise='0')
    page = _page(client, LETTRE)
    assert 'Provision pour charges' in page and 'La provision pour charges ne change pas.' in page
    assert 'orfait' not in page

def test_toutes_charges_comprises_une_seule_ligne(client, base):
    base.execute("UPDATE locataires SET loyer_hc_bail = 9000, loyer_hc_indexe = 9000, charges_bail = 0, "
                 "charges_actuelles = 0 WHERE id_locataire = 'loc_g'")
    _revisee(base, loyer_base='90,00', forfait_base='', forfait_revise='')
    page = _page(client, LETTRE)
    assert "Vous régliez jusqu'ici 90,00 € par mois." in page and 'le total est de 92,25 € par mois' in page
    assert 'Loyer révisé' in page and 'orfait' not in page

def test_l_ancienne_echeance_garde_sa_lettre_et_l_historique_y_mene(client, base):
    _revisee(base)
    premiere = base.execute('SELECT MIN(id_revision) FROM historique_revisions').fetchone()[0]
    assert '91,82 €' in _page(client, f'{LETTRE}?id_revision={premiere}')
    assert f'id_revision={premiere}' in _page(client, '/locataires/loc_g/modifier')
    assert 'data-testid="lettre-garage"' in _page(client, '/revision')

@pytest.mark.parametrize('suite', ['', '?id_revision=999999'])
def test_sans_preuve_aucune_lettre_de_logement(client, base, suite):
    ig.enregistrer_clause(base, 'loc_g', dict(SAISIE, base_valeur='2000'), aujourd_hui=VU_LE)
    base.commit()
    page = _page(client, LETTRE + suite, follow_redirects=True)
    assert 'la lettre de révision du logement ne s’applique pas' in page
