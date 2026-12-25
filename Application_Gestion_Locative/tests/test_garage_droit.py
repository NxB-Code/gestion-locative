"""Documentation retirée de la version publique."""
from datetime import date

import pytest

from db import indexation_garage as ig
from db.loyers import generer_flux_mensuels
from tests.test_garage_g2_ecrans import PAGE, SAISIE, VU_LE, _envoyer, _nb, _page, base, client      # noqa: F401

SUITE = 'Vous pouvez convenir par écrit, avec le locataire, d’un nouveau loyer ou de l’ICC.'
REFUS = {
    'IRL': 'L’IRL est prévu pour les logements. Pour un garage loué seul, cette clause est contestable : le logiciel ne '
           'calcule pas. ' + SUITE,
    'ILC': 'L’ILC et l’ILAT sont prévus pour des activités professionnelles. Pour un garage loué à un particulier, le '
           'logiciel ne calcule pas. ' + SUITE,
    'INSEE': 'Le contrat ne dit pas quel indice de l’INSEE : convenez-en par un avenant signé, puis revenez ici. ' + SUITE,
}

@pytest.mark.parametrize('indice', list(REFUS))
def test_les_autres_indices_sont_refuses_curseur_sur_la_question(client, base, indice):
    page = _envoyer(client, 'enregistrer', indice=indice, territoire='')
    assert REFUS[indice] in page and _nb(base) == 0
    premiere = page.split('name="indice" value="ICC"')[1].split('>')[0]
    assert 'autofocus' in premiere and page.count('autofocus') == 1

def test_quatre_reponses_et_rien_de_coche(client):
    page = _page(client, PAGE)
    assert 'Quel indice le contrat nomme-t-il ?' in page and 'Le garage ou la place est-il dans un bâtiment ?' in page
    for reponse in ('ICC : indice du coût de la construction', 'ILC ou ILAT', '« indice INSEE », sans dire lequel'):
        assert reponse in page
    assert page.count('name="indice"') == 4 and ' checked' not in page.split('formulaire-references-garage')[1]

@pytest.mark.parametrize('reponse,texte', [
    ('0', 'Place hors d’un bâtiment : la loi ne garantit pas l’ICC. Le logiciel ne calcule pas ; faites relire la '
          'clause.'),
    ('', 'Dites si le garage ou la place est dans un bâtiment.'),
], ids=['hors_batiment', 'sans_reponse'])
def test_hors_d_un_batiment_ou_sans_reponse_rien_n_est_ecrit(client, base, reponse, texte):
    page = _envoyer(client, 'enregistrer', dans_batiment=reponse)
    assert texte in page and _nb(base) == 0
    assert 'autofocus' in page.split('name="dans_batiment" value="1"')[1].split('>')[0]

def test_la_proposition_part_de_la_signature_si_elle_est_connue(client, base):
    base.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, "
                 "date_signature, loyer_hc_bail, charges_bail) VALUES ('loc_g', 1, 'Initial', 'Signé', '2025-10-15', "
                 "'2024-11-01', '2025-10-15', 7500, 1350)")
    base.commit()
    page = _envoyer(client, 'apercu')
    assert ('Le contrat ne dit pas quel trimestre utiliser. Voici le dernier indice publié à la signature : c’est une '
            'proposition, à confirmer de préférence par un accord écrit avec le locataire.') in page
    assert ('Indice proposé : 2e trimestre 2025 (2075), le dernier enregistré ici : vérifiez sur insee.fr qu’aucun plus '
            'récent n’était publié à cette date.') in page

@pytest.mark.parametrize('entree,propose', [('2025-09-29', '2e trimestre 2024 (2000)'),
                                            ('2025-09-30', '2e trimestre 2025 (2075)')])
def test_sans_date_de_parution_la_proposition_attend_trois_mois(client, base, entree, propose):
    """Documentation retirée de la version publique."""
    base.execute("UPDATE series_ilc_verifiees SET publie_le = NULL WHERE indice = 'ICC'")
    base.execute("UPDATE locataires SET date_entree_bail = ? WHERE id_locataire = 'loc_g'", (entree,))
    base.commit()
    page = _envoyer(client, 'apercu', a_partir_du=entree, base_annee=propose[13:17])
    assert 'Voici le dernier indice publié à l’entrée' in page and f'Indice proposé : {propose}' in page

def test_les_phrases_de_la_page(client):
    assert ('La révision joue à la hausse et à la baisse, chaque année. Une clause qui joue tous les trois ans n’est pas '
            'calculée par le logiciel. Si le contrat demande une lettre pour réviser, la révision part de cette '
            'lettre.') in _page(client, PAGE)
    apercu = _envoyer(client, 'apercu')
    assert ('Le loyer est recalculé année par année depuis le dernier loyer fixé par écrit. Les sommes des mois passés '
            'ne sont pas ajoutées : le délai pour les réclamer dépend du cas.') in apercu
    _envoyer(client, 'enregistrer')
    nouvelles = _page(client, PAGE + '?nouvelles=1')
    assert ('L’indice ou le trimestre ne change qu’avec l’accord du locataire. Indiquez la date de l’avenant ou du '
            'nouveau contrat signé ; sans lui, le contrat reste inchangé.') in nouvelles
    assert ('Loyer convenu : créez d’abord les mois d’avant cette date. Un mois créé après prendrait le nouveau '
            'loyer.') in nouvelles
    for page in (apercu, nouvelles):
        assert 'cinq ans' not in page.lower() and '5 ans' not in page

def test_provision(client, base):
    base.execute("UPDATE locataires SET type_charges = 'Provision' WHERE id_locataire = 'loc_g'")
    base.commit()
    assert ('Le logiciel ne révise pas une provision : elle se règle sur les dépenses réelles. Corrigez la fiche si le '
            'contrat prévoit un forfait.') in _envoyer(client, 'apercu')

AU_DESSUS = 'Pour les mois appelés au-dessus du montant attendu, le locataire peut demander la différence.'

def _poser_et_appliquer(conn, jour):
    ig.enregistrer_clause(conn, 'loc_g', dict(SAISIE, base_valeur='2000'), aujourd_hui=jour)
    ig.appliquer_garage(conn, 'loc_g', ig.apercu_garage(conn, 'loc_g', jour)['empreinte'], jour)
    conn.commit()

def test_un_mois_appele_en_dessous_ne_dit_rien_de_la_difference(base):
    generer_flux_mensuels('2026-11')
    ig.enregistrer_clause(base, 'loc_g', dict(SAISIE, base_valeur='2000'), aujourd_hui=VU_LE)
    base.commit()
    mois = ig.apercu_garage(base, 'loc_g', VU_LE)['mois_appeles']
    assert '11/2026' in mois and 'la différence' not in mois

def test_apres_une_baisse_la_phrase_dit_depuis_quand(base):
    _poser_et_appliquer(base, date(2025, 11, 15))
    generer_flux_mensuels('2026-11')
    mois = ig.apercu_garage(base, 'loc_g', VU_LE)['mois_appeles']
    assert ('L’indice a baissé : le loyer dû est plus bas que le loyer demandé depuis le 01/11/2026. Le locataire peut '
            'demander la différence.') in mois
    assert AU_DESSUS not in mois

def test_apres_un_indice_tape_trop_haut_la_phrase_generale(base):
    base.execute("UPDATE series_ilc_verifiees SET valeur = '2500' WHERE indice = 'ICC' AND annee = 2025")
    base.commit()
    _poser_et_appliquer(base, date(2025, 11, 15))
    generer_flux_mensuels('2026-01')
    base.execute("UPDATE series_ilc_verifiees SET valeur = '2075' WHERE indice = 'ICC' AND annee = 2025")
    base.commit()
    mois = ig.apercu_garage(base, 'loc_g', date(2026, 1, 20))['mois_appeles']
    assert AU_DESSUS in mois and 'a baissé' not in mois

def test_de_nouvelles_references_demandent_la_date_de_l_avenant(client):
    libelle = 'À partir du (date d’effet de l’avenant ou du nouveau contrat signé)'
    assert libelle not in _page(client, PAGE)
    _envoyer(client, 'enregistrer')
    assert libelle in _page(client, PAGE + '?nouvelles=1')

@pytest.mark.parametrize('avec_references', [True, False])
def test_saisie_manuelle_refusee_pour_un_garage_a_references_seulement(client, base, avec_references):
    if avec_references:
        _envoyer(client, 'enregistrer')
    reponse = client.post('/revision/manuelle', data={'id_locataire': 'loc_g', 'nouveau_loyer': '80,00',
                                                      'date_revision': '2026-01-15', 'soumission_revision': 'a' * 32})
    refus = 'Ce garage a ses propres références : appliquez sa révision depuis la liste des révisions.'
    assert (refus in reponse.get_data(as_text=True)) is avec_references
    assert _nb(base, 'historique_revisions') == (0 if avec_references else 1)
    assert base.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire = 'loc_g'").fetchone() == (
        (7500,) if avec_references else (8000,))

def test_la_liste_dit_que_l_irl_est_contestable_sur_un_garage_seulement(client):
    liste = _page(client, '/revision')
    phrase = 'L’IRL est prévu pour les logements : pour un garage loué seul, cette clause est contestable.'
    assert liste.count(phrase) == 1
