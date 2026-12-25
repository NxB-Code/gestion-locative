"""Documentation retirée de la version publique."""
import pytest

from db import indexation_garage as ig
from db import revision_irl
from db.alertes import get_toutes_alertes
from db.loyers import generer_flux_mensuels, get_alertes_irl, get_revision_locataires
from tests.test_garage_g2_ecrans import PAGE, SAISIE, VU_LE, _nb, _page, base, client      # noqa: F401 (fixtures)

LETTRE = '/revision/loc_g/lettre'
ICC = {2021: '1821', 2022: '1966', 2023: '2123', 2024: '2205', 2025: '2086', 2026: '2103'}

@pytest.fixture
def garage(base):                                                                          # noqa: F811
    """Documentation retirée de la version publique."""
    base.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC'")
    for annee, valeur in ICC.items():
        base.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie) "
                     "VALUES ('ICC', 'T2', ?, ?, ?, NULL, 'https://www.insee.fr/fictif', 1)", (annee, valeur, f'{annee}-09-20'))
    _fiche(base, date_entree_bail='2021-11-01', charges_bail=0, charges_actuelles=0)
    return base

def _fiche(conn, **champs):
    conn.execute(f"UPDATE locataires SET {', '.join(f'{c} = ?' for c in champs)} WHERE id_locataire = 'loc_g'",
                 tuple(champs.values()))
    conn.commit()

def _saisie(annee, **plus):
    return dict(SAISIE, base_annee=str(annee), base_valeur=ICC[annee], a_partir_du=f'{annee}-11-01', forfait_base='',
                forfait_revise='', **plus)

def _poser(conn, saisie, **plus):
    valeurs = ig.enregistrer_clause(conn, 'loc_g', saisie, aujourd_hui=VU_LE, **plus)
    conn.commit()
    return valeurs

def _appliquer(conn):
    ig.appliquer_garage(conn, 'loc_g', ig.apercu_garage(conn, 'loc_g', VU_LE)['empreinte'], VU_LE)
    conn.commit()

def _mois(conn, mois, loyer, charges=0, statut='Soldé'):
    conn.execute("INSERT INTO flux_financiers (id_locataire, mois_facturation, loyer_hc_appele, charges_appelees, "
                 "statut_paiement) VALUES ('loc_g', ?, ?, ?, ?)", (mois, loyer, charges, statut))
    conn.commit()

def _icc(conn, annee, valeur):
    conn.execute("UPDATE series_ilc_verifiees SET valeur = ? WHERE indice = 'ICC' AND annee = ?", (valeur, annee))
    conn.commit()

def _refus(conn, saisie, **plus):
    with pytest.raises(ig.ReferencesGarageInvalides) as refus:
        ig.enregistrer_clause(conn, 'loc_g', saisie, aujourd_hui=VU_LE, **plus)
    return str(refus.value), refus.value.champ

def test_contrat_jamais_revise(garage, client):                                            # noqa: F811
    _poser(garage, _saisie(2021))
    assert [e['loyer_apres'] for e in ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances']] == [8097, 8744, 9082, 8592, 8662]
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert ("Vous régliez jusqu'ici 75,00 € par mois. La révision prévue au contrat n'avait pas été appliquée depuis le 01/11/2022 : "
            "elle est calculée année par année. À partir du prochain mois appelé, le total est de 86,62 € par mois. Cette lettre ne "
            "porte pas sur les mois déjà appelés.") in page
    assert 'Loyer après la révision du 01/11/2025' in page and 'Loyer en vigueur' not in page and 'passe de' not in page

def test_loyer_deja_revise_depart_au_contrat_refuse(garage):
    _fiche(garage, loyer_hc_indexe=8662, date_derniere_revision='2026-11-01')
    message, champ = _refus(garage, _saisie(2021, loyer_base='86,62'))
    assert champ == 'a_partir_du' and message == (
        'Selon la fiche, le loyer a déjà été révisé le 01/11/2026 : avec cette date de départ, il le serait deux fois. Mettez dans '
        '« À partir du » l’anniversaire du contrat où cette révision a commencé et, en indice de base, celui utilisé alors.')
    assert _refus(garage, _saisie(2025, loyer_base='86,62')) == (message, champ)
    assert _nb(garage) == 0
    valeurs = _poser(garage, _saisie(2026, loyer_base='86,62'))
    assert ig.premiere_echeance(valeurs).isoformat() == '2027-11-01'

def test_loyer_change_sans_date_de_revision_refuse(garage):
    _fiche(garage, loyer_hc_indexe=8662)
    message, champ = _refus(garage, _saisie(2021, loyer_base='86,62'))
    assert champ == 'a_partir_du' and message == (
        'Le loyer de la fiche (86,62 €) n’est plus celui du bail (75,00 €). Un accord écrit l’a fixé : mettez la date de cet accord '
        'dans « À partir du ». Une révision l’a changé : remplissez d’abord « Date dernière révision » sur la fiche.')
    accord = _saisie(2023, loyer_base='86,62')
    assert _refus(garage, accord) == (
        'Le loyer de la fiche (86,62 €) n’est plus celui du bail (75,00 €). Nommez dans « Article ou référence du contrat » l’accord '
        'écrit qui l’a fixé à cette date. Si une révision l’a changé, remplissez d’abord « Date dernière révision » sur la fiche.',
        'reference_contrat')
    assert _nb(garage) == 0
    _poser(garage, dict(accord, reference_contrat='avenant du 01/11/2023'))
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances'][0]['loyer_avant'] == 8662

@pytest.mark.parametrize('premieres_deja_posees', [False, True])
def test_une_revision_de_l_historique_compte_meme_absente_de_la_fiche(garage, premieres_deja_posees):
    if premieres_deja_posees:
        _poser(garage, _saisie(2021))
    garage.execute("INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, variation_pct, "
                   "indice) VALUES ('loc_g', '2025-11-01', 7500, 8592, 14.56, 'MANUEL')")
    _fiche(garage, loyer_hc_indexe=8592)
    message, champ = _refus(garage, _saisie(2021, loyer_base='85,92'))
    assert champ == 'a_partir_du' and message.startswith('Selon la fiche, le loyer a déjà été révisé le 01/11/2025')
    _poser(garage, _saisie(2025, loyer_base='85,92'), jeu='2021-11-01' if premieres_deja_posees else '')
    assert _nb(garage) == 1
    assert [e['loyer_apres'] for e in ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances']] == [8662]

def test_hausse_appliquee_en_retard(garage):
    _fiche(garage, loyer_hc_indexe=8592, date_derniere_revision='2025-12-15')
    valeurs = _poser(garage, _saisie(2025, loyer_base='85,92'))
    assert ig.premiere_echeance(valeurs).isoformat() == '2026-11-01'

@pytest.mark.parametrize('notee,refusee', [('2025-09-23', True), ('2025-05-01', True), ('2025-04-30', False)])
def test_date_de_la_lettre_notee_a_la_place_de_la_date_d_effet(garage, notee, refusee):
    """Documentation retirée de la version publique."""
    _fiche(garage, loyer_hc_indexe=8592, date_derniere_revision=notee)
    if not refusee:
        _poser(garage, _saisie(2024, loyer_base='85,92'))
        return
    message, champ = _refus(garage, _saisie(2024, loyer_base='85,92'))
    jour = '/'.join(reversed(notee.split('-')))
    assert champ == 'a_partir_du' and message == (
        f'Selon la fiche, le loyer a été révisé le {jour}, et ces références le réviseraient dès le 01/11/2025 : ce serait deux fois '
        f'la même révision. Si le {jour} n’est pas sa date d’effet mais celle de la lettre ou du premier paiement, corrigez d’abord '
        '« Date dernière révision » sur la fiche ; mettez ensuite cette date d’effet dans « À partir du » et, en indice de base, '
        'celui utilisé alors.')
    assert _nb(garage) == 0
    _fiche(garage, date_derniere_revision='2025-11-01')
    _poser(garage, _saisie(2025, loyer_base='85,92'))
    assert [e['loyer_apres'] for e in ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances']] == [8662]

def test_revision_notee_le_jour_meme_de_l_echeance(garage):
    _fiche(garage, loyer_hc_indexe=8592, date_derniere_revision='2025-11-01')
    message, champ = _refus(garage, _saisie(2024, loyer_base='85,92'))
    assert champ == 'a_partir_du' and message.startswith('Selon la fiche, le loyer a déjà été révisé le 01/11/2025 :')

@pytest.mark.parametrize('notee', ['2021-11-01', '2021-06-01'])
def test_revision_notee_a_l_entree_n_explique_pas_un_autre_loyer(garage, notee):
    _fiche(garage, loyer_hc_indexe=8662, date_derniere_revision=notee)
    message, champ = _refus(garage, _saisie(2021, loyer_base='86,62'))
    assert champ == 'a_partir_du' and message.startswith('Le loyer de la fiche (86,62 €) n’est plus celui du bail (75,00 €).')
    _fiche(garage, loyer_hc_indexe=7500)
    _poser(garage, _saisie(2021))
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances'][-1]['loyer_apres'] == 8662

def test_la_fiche_demande_la_date_d_effet(garage, client):                                # noqa: F811
    assert ('Si le loyer a été révisé hors logiciel : la date d’effet de la révision, pas celle de la lettre.'
            in _page(client, '/locataires/loc_g/modifier'))

def test_hausse_appliquee_avec_neuf_mois_de_retard(garage):
    """Documentation retirée de la version publique."""
    _fiche(garage, loyer_hc_indexe=8592, date_derniere_revision='2026-08-15')
    assert 'réviseraient dès le 01/11/2026' in _refus(garage, _saisie(2025, loyer_base='85,92'))[0]
    _fiche(garage, date_derniere_revision='2025-11-01')
    assert ig.premiere_echeance(_poser(garage, _saisie(2025, loyer_base='85,92'))).isoformat() == '2026-11-01'

def test_hausse_en_retard_notee_dans_l_historique(garage):
    """Documentation retirée de la version publique."""
    garage.execute("INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, variation_pct, "
                   "indice, notes) VALUES ('loc_g', '2025-12-15', 7500, 8592, 14.56, 'MANUEL', 'Rattrapage fictif')")
    _fiche(garage, loyer_hc_indexe=8592, date_derniere_revision='2025-12-15')
    _poser(garage, _saisie(2025, loyer_base='85,92'))
    assert [(e['date_effet'], e['loyer_apres']) for e in ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances']] == [
        ('2026-11-01', 8662)]

def _renouveler(conn, jour, ancien, nouveau):
    conn.execute("INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, variation_pct, "
                 "indice, notes) VALUES ('loc_g', ?, ?, ?, 0, 'Renouvellement', '')", (jour, ancien, nouveau))
    _fiche(conn, loyer_hc_bail=nouveau, loyer_hc_indexe=nouveau)

@pytest.mark.parametrize('renouvele,depart,revise', [(2024, 2021, ''), (2025, 2023, '2023-11-01')])
def test_bail_renouvele_a_un_nouveau_loyer(garage, renouvele, depart, revise):
    """Documentation retirée de la version publique."""
    _renouveler(garage, f'{renouvele}-11-01', 7500, 9000)
    _fiche(garage, date_derniere_revision=revise)
    assert _refus(garage, _saisie(depart, loyer_base='90,00')) == (
        f'Le bail a été renouvelé le 01/11/{renouvele} à un nouveau loyer : mettez cette date dans « À partir du ».', 'a_partir_du')
    assert _nb(garage) == 0
    _poser(garage, _saisie(renouvele, loyer_base='90,00'))

    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances'][-1]['loyer_apres'] == {2024: 8583, 2025: 9073}[renouvele]

def test_bail_renouvele_au_meme_loyer(garage):
    _renouveler(garage, '2024-11-01', 7500, 7500)
    _poser(garage, _saisie(2021))
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances'][-1]['loyer_apres'] == 8662

def test_fiche_corrigee_apres_les_references(garage):
    """Documentation retirée de la version publique."""
    _fiche(garage, loyer_hc_bail=8662, loyer_hc_indexe=8662)
    _poser(garage, _saisie(2021, loyer_base='86,62'))
    _fiche(garage, loyer_hc_bail=7500, date_derniere_revision='2026-11-01')
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert apercu['refus'].startswith('Selon la fiche, le loyer a déjà été révisé le 01/11/2026 : avec cette date de départ, il le')
    with pytest.raises(ig.RefusMetier):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], VU_LE)
    _poser(garage, _saisie(2026, loyer_base='86,62'), jeu='2021-11-01')
    assert not ig.apercu_garage(garage, 'loc_g', VU_LE)['refus']

def test_loyer_du_jour_tape_comme_loyer_du_bail_puis_corrige(garage):
    """Documentation retirée de la version publique."""
    _fiche(garage, loyer_hc_bail=8592, loyer_hc_indexe=8592)
    _poser(garage, _saisie(2021, loyer_base='85,92'))
    _fiche(garage, loyer_hc_bail=7500)
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert apercu['refus'] == (
        'Le loyer de la fiche (85,92 €) n’est plus celui du bail (75,00 €). Un accord écrit l’a fixé : mettez la date de cet accord '
        'dans « À partir du ». Une révision l’a changé : remplissez d’abord « Date dernière révision » sur la fiche.')
    with pytest.raises(ig.RefusMetier):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], VU_LE)
    assert _nb(garage, 'historique_revisions') == 0
    _fiche(garage, date_derniere_revision='2025-11-01')
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'].startswith('Selon la fiche, le loyer a déjà été révisé le 01/11/2025 :')
    _poser(garage, _saisie(2025, loyer_base='85,92'), jeu='2021-11-01')
    _appliquer(garage)
    assert garage.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire = 'loc_g'").fetchone()[0] == 8662

@pytest.mark.parametrize('depart,attendu', [('initial', 8662), ('accord nomme', 8580), ('hausse en retard', 8662),
                                            ('bail renouvele', 8583), ('ancien indice', 8662), ('loyer convenu ensuite', 8065)])
def test_fiche_inchangee_aucun_refus_nouveau(garage, depart, attendu):
    """Documentation retirée de la version publique."""
    if depart == 'accord nomme':
        _fiche(garage, loyer_hc_indexe=8662)
        _poser(garage, _saisie(2023, loyer_base='86,62', reference_contrat='avenant du 01/11/2023'))
    elif depart == 'hausse en retard':
        _fiche(garage, loyer_hc_indexe=8592, date_derniere_revision='2025-12-15')
        _poser(garage, _saisie(2025, loyer_base='85,92'))
    elif depart == 'bail renouvele':
        _renouveler(garage, '2024-11-01', 7500, 9000)
        _poser(garage, _saisie(2024, loyer_base='90,00'))
    elif depart == 'loyer convenu ensuite':
        _fiche(garage, date_entree_bail='2024-11-01')
        _poser(garage, _saisie(2024))
        _fiche(garage, loyer_hc_indexe=8000)
        _poser(garage, _saisie(2025, loyer_base='80,00', depart='convenu'))
    else:
        _poser(garage, _saisie(2021))
        if depart == 'ancien indice':
            _poser(garage, _saisie(2025, depart='ancien_indice'))
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'] == ''
    _appliquer(garage)
    assert garage.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire = 'loc_g'").fetchone()[0] == attendu

def test_revision_notee_apres_un_loyer_convenu(garage):
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    _fiche(garage, loyer_hc_indexe=8000)
    _poser(garage, _saisie(2025, loyer_base='80,00', depart='convenu'))
    _fiche(garage, date_derniere_revision='2026-11-01')
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'].startswith('Selon la fiche, le loyer a déjà été révisé le 01/11/2026 :')

def test_references_corrigees_apres_nos_propres_revisions(garage):
    """Documentation retirée de la version publique."""
    _poser(garage, _saisie(2021))
    _appliquer(garage)
    _poser(garage, _saisie(2021, reference_contrat='article 4'), jeu='2021-11-01')
    assert ig.lire_clauses(garage, 'loc_g')[0]['reference_contrat'] == 'article 4'

@pytest.mark.parametrize('depart,attendu', [('2021-11-01', '2e trimestre 2021 (1821)'), ('2026-11-01', '2e trimestre 2026 (2103)')])
def test_trimestre_propose_a_la_date_de_depart(garage, client, depart, attendu):           # noqa: F811
    page = _page(client, PAGE, method='POST', data=dict(_saisie(2021), a_partir_du=depart, operation='apercu'))
    assert f'Indice proposé : {attendu}' in page

def test_lettre_apres_deux_annees_forfait_revise(garage, client):                          # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01', charges_bail=1350, charges_actuelles=1350)
    _poser(garage, dict(_saisie(2024), forfait_base='13,50', forfait_revise='1'))
    assert [e['loyer_apres'] + e['forfait_apres'] for e in ig.apercu_garage(garage, 'loc_g', VU_LE)['echeances']] == [8372, 8440]
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert "Vous régliez jusqu'ici 88,50 € par mois." in page and 'depuis le 01/11/2025' in page
    assert 'le total est de 84,40 € par mois' in page
    assert 'Montants par mois après la révision du 01/11/2025' in page and 'avant la révision' not in page

def test_lettre_apres_trois_annees(garage, client):                                        # noqa: F811
    _fiche(garage, date_entree_bail='2023-11-01')
    _poser(garage, _saisie(2023))
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert "Vous régliez jusqu'ici 75,00 € par mois." in page and 'depuis le 01/11/2024' in page
    assert 'le total est de 74,30 € par mois' in page and '73,70 €' in page and 'passe de' not in page

@pytest.mark.parametrize('appele', [False, True])
def test_lettres_quand_un_indice_manque_au_milieu(garage, client, appele):                 # noqa: F811
    garage.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC' AND annee = 2023")
    _poser(garage, _saisie(2021))
    _appliquer(garage)
    assert 'passe de 75,00 € à 80,97 € par mois' in _page(client, LETTRE)
    garage.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie) "
                   "VALUES ('ICC', 'T2', 2023, '2123', '2023-09-20', NULL, 'https://www.insee.fr/fictif', 1)")
    if appele:
        _mois(garage, '2026-12', 8097)
    _appliquer(garage)
    page = _page(client, LETTRE)
    paye, depuis = ('80,97', '2023') if appele else ('75,00', '2022')
    assert f"Vous régliez jusqu'ici {paye} € par mois." in page and f'depuis le 01/11/{depuis}' in page
    assert 'le total est de 86,62 € par mois' in page and 'Loyer après la révision du 01/11/2025' in page

def test_lettre_d_une_seule_annee_ajoutee_a_une_chaine_jamais_appelee(garage, client):     # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01')
    garage.execute("UPDATE series_ilc_verifiees SET verifie = 0 WHERE indice = 'ICC' AND annee = 2026")
    _poser(garage, _saisie(2024))
    _appliquer(garage)
    garage.execute("UPDATE series_ilc_verifiees SET verifie = 1 WHERE indice = 'ICC' AND annee = 2026")
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert "Vous régliez jusqu'ici 75,00 € par mois." in page and 'depuis le 01/11/2025' in page
    assert 'le total est de 71,53 € par mois' in page and 'Loyer après la révision du 01/11/2025' in page

def test_forfait_coche_par_erreur_corrige_le_jour_meme(garage, client):                    # noqa: F811
    _fiche(garage, date_entree_bail='2025-11-01', charges_bail=1350, charges_actuelles=1350)
    _poser(garage, dict(_saisie(2025), forfait_base='13,50', forfait_revise='1'))
    _appliquer(garage)
    _poser(garage, dict(_saisie(2025), forfait_base='13,50', forfait_revise='0'), jeu='2025-11-01')
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert 'le total à régler chaque mois passe de 88,50 € à 89,11 €. Le forfait de charges ne change pas.' in page
    assert 'régliez' not in page and '89,22 €' not in page

def test_forfait_coche_par_erreur_corrige_apres_un_mois_appele(garage, client):            # noqa: F811
    _fiche(garage, date_entree_bail='2025-11-01', charges_bail=1350, charges_actuelles=1350)
    _poser(garage, dict(_saisie(2025), forfait_base='13,50', forfait_revise='1'))
    _appliquer(garage)
    _mois(garage, '2026-12', 7561, 1361)
    _poser(garage, dict(_saisie(2025), forfait_base='13,50', forfait_revise='0'), jeu='2025-11-01')
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert ("Vous régliez jusqu'ici 89,22 € par mois. Le calcul de la révision a été corrigé : à partir du prochain mois appelé, le "
            'total est de 89,11 € par mois. Cette lettre ne porte pas') in page
    assert 'ne change pas' not in page

@pytest.mark.parametrize('appele', [False, True])
def test_deux_annees_refaites(garage, client, appele):                                     # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01')
    _icc(garage, 2026, '2503')
    _poser(garage, _saisie(2024))
    _appliquer(garage)
    _mois(garage, '2026-12', 8513, statut='Soldé' if appele else 'Annulé')
    _icc(garage, 2026, '2103')
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert 'le total est de 71,53 € par mois' in page
    if appele:
        assert "Vous régliez jusqu'ici 85,13 € par mois. Le calcul de la révision a été corrigé" in page
    else:
        assert "Vous régliez jusqu'ici 75,00 € par mois." in page and "n'avait pas été appliquée depuis le 01/11/2025" in page
        assert '85,13 €' not in page

def test_lettre_quand_le_contrat_cesse_de_reviser_le_forfait(garage, client):              # noqa: F811
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01', charges_bail=1350, charges_actuelles=1350)
    _poser(garage, dict(_saisie(2024), forfait_base='13,50', forfait_revise='1'))
    _poser(garage, dict(_saisie(2025, depart='ancien_indice'), forfait_revise='0'))
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert "Vous régliez jusqu'ici 88,50 € par mois." in page and 'le total est de 84,30 € par mois' in page
    assert 'ne change pas' not in page

def test_lettre_apres_une_date_de_depart_corrigee(garage, client):                         # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, dict(_saisie(2024), a_partir_du='2024-11-10'))
    _poser(garage, _saisie(2024), jeu='2024-11-10')
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert "Vous régliez jusqu'ici 75,00 € par mois." in page and 'depuis le 01/11/2025' in page
    assert 'le total est de 71,53 € par mois' in page

def test_lettre_de_deux_annees_avec_des_charges_changees_entre_temps(garage, client):      # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01', charges_bail=1350, charges_actuelles=1350)
    _poser(garage, dict(_saisie(2024), forfait_base='13,50', forfait_revise='0'))
    _fiche(garage, charges_actuelles=1500)
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert "Vous régliez jusqu'ici 90,00 € par mois." in page and 'le total est de 86,53 € par mois' in page
    assert 'Le forfait de charges ne change pas.' in page and 'Montants par mois après la révision du 01/11/2025' in page
    assert '13,50 €' not in page

@pytest.mark.parametrize('deja_revise', [False, True])
def test_forfait_devenu_provision_n_est_plus_revise(garage, deja_revise):
    _fiche(garage, date_entree_bail='2024-11-01', charges_bail=1350, charges_actuelles=1350)
    revise = dict(_saisie(2024), forfait_base='13,50', forfait_revise='1')
    if deja_revise:
        garage.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC' AND annee = 2026")
    _poser(garage, revise)
    if deja_revise:
        _appliquer(garage)
        garage.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, "
                       "verifie) VALUES ('ICC', 'T2', 2026, '2103', '2026-09-20', NULL, 'https://www.insee.fr/fictif', 1)")
    _fiche(garage, type_charges='Provision')
    avant = garage.execute('SELECT loyer_hc_indexe, charges_actuelles FROM locataires').fetchall(), _nb(garage, 'historique_revisions')
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert apercu['refus'] == ('La fiche dit maintenant une provision pour charges, qui n’est pas révisée. Mettez les références à '
                               'jour avant d’enregistrer.')
    with pytest.raises(ig.RefusMetier):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], VU_LE)
    assert avant == (garage.execute('SELECT loyer_hc_indexe, charges_actuelles FROM locataires').fetchall(),
                     _nb(garage, 'historique_revisions'))
    _poser(garage, dict(revise, forfait_revise='0'), jeu='2024-11-01')
    _appliquer(garage)
    assert garage.execute("SELECT loyer_hc_indexe, charges_actuelles FROM locataires WHERE id_locataire = 'loc_g'"
                          ).fetchone() == (7153, 1350)

def test_le_code_de_la_lettre_porte_le_loyer_paye(garage, client, monkeypatch):            # noqa: F811
    from db import quittances_presentation as qp
    vus, vrai = [], qp.qr_et_code_quittance
    monkeypatch.setattr(qp, 'qr_et_code_quittance', lambda s, donnees, *a: vus.append(donnees) or vrai(s, donnees, *a))
    _poser(garage, _saisie(2021))
    _appliquer(garage)
    _page(client, LETTRE)
    assert [(d['ancien_loyer'], d['nouveau_loyer']) for d in vus] == [(7500, 8662)]

def test_lettre_d_une_seule_annee_inchangee(garage, client):                               # noqa: F811
    _fiche(garage, date_entree_bail='2025-11-01')
    _poser(garage, _saisie(2025))
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert 'passe de 75,00 € à 75,61 € par mois' in page and 'régliez' not in page and 'Loyer en vigueur' in page

def test_lettre_refaite_apres_un_indice_corrige(garage, client):                           # noqa: F811
    _fiche(garage, date_entree_bail='2025-11-01')
    garage.execute("UPDATE series_ilc_verifiees SET valeur = '2503' WHERE indice = 'ICC' AND annee = 2026")
    _poser(garage, _saisie(2025))
    _appliquer(garage)
    _mois(garage, '2026-12', 8999)
    garage.execute("UPDATE series_ilc_verifiees SET valeur = '2103' WHERE indice = 'ICC' AND annee = 2026")
    _appliquer(garage)
    page = _page(client, LETTRE)
    assert ("Vous régliez jusqu'ici 89,99 € par mois. Le calcul de la révision a été corrigé : à partir du prochain mois appelé, le "
            'total est de 75,61 € par mois. Cette lettre ne porte pas sur les mois déjà appelés.') in page
    assert "n'avait pas été appliquée" not in page
    assert 'Loyer avant la révision' in page and 'Loyer en vigueur' not in page

def test_lettre_quand_le_total_paye_ne_change_pas(garage, client):                         # noqa: F811
    _fiche(garage, date_entree_bail='2025-11-01')
    garage.execute("UPDATE series_ilc_verifiees SET valeur = '2503' WHERE indice = 'ICC' AND annee = 2026")
    _poser(garage, _saisie(2025))
    _appliquer(garage)
    garage.execute("UPDATE series_ilc_verifiees SET valeur = '2103' WHERE indice = 'ICC' AND annee = 2026")
    _fiche(garage, loyer_hc_indexe=7561)
    _mois(garage, '2026-12', 7561)
    _appliquer(garage)
    assert 'Vous réglez déjà 75,61 € par mois : ce total ne change pas.' in _page(client, LETTRE)

def test_lettre_quand_seul_le_montant_faux_a_ete_appele(garage, client):                   # noqa: F811
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2025-11-01')
    _icc(garage, 2026, '2503')
    _poser(garage, _saisie(2025))
    _appliquer(garage)
    _mois(garage, '2026-12', 8999)
    _fiche(garage, loyer_hc_indexe=7561)
    attendu = "Vous régliez jusqu'ici 89,99 € par mois. Le calcul de la révision a été corrigé"
    for valeur in ('2103', '2203'):
        _icc(garage, 2026, valeur)
        _appliquer(garage)
        assert attendu in _page(client, LETTRE)
    assert 'le total est de 79,21 € par mois' in _page(client, LETTRE)

@pytest.mark.parametrize('faux,juste', [('2024-11-10', '2024-11-01'), ('2024-11-01', '2024-11-10')])
def test_une_date_mal_tapee_se_corrige_par_l_ecran(garage, client, faux, juste):           # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, dict(_saisie(2024), a_partir_du=faux))
    page = _page(client, PAGE)
    assert f'name="jeu" value="{faux}"' in page
    envoi = dict(_saisie(2024), a_partir_du=juste, jeu=faux)
    apercu = _page(client, PAGE, method='POST', data=dict(envoi, operation='apercu'))
    assert 'value="enregistrer"' in apercu and f'name="jeu" value="{faux}"' in apercu
    assert [c['a_partir_du'] for c in ig.lire_clauses(garage, 'loc_g')] == [faux]
    _page(client, PAGE, method='POST', data=dict(envoi, operation='enregistrer'), follow_redirects=True)
    clauses = ig.lire_clauses(garage, 'loc_g')
    assert [(c['a_partir_du'], c['depart']) for c in clauses] == [(juste, 'initial')]

def test_date_figee_apres_une_revision(garage):
    _poser(garage, _saisie(2024))
    _appliquer(garage)
    assert _refus(garage, dict(_saisie(2024), a_partir_du='2024-11-10'), jeu='2024-11-01') == (
        'Une révision est déjà enregistrée avec ces références : leur date ne se change plus ici.', 'a_partir_du')
    assert _nb(garage) == 1

def test_une_date_corrigee_n_ecrase_jamais_les_references_d_avant(garage):
    _poser(garage, _saisie(2024))
    _poser(garage, _saisie(2025, depart='convenu'))
    message, champ = _refus(garage, dict(_saisie(2024, depart='convenu')), jeu='2025-11-01')
    assert champ == 'a_partir_du' and 'partent après les précédentes' in message
    assert [c['a_partir_du'] for c in ig.lire_clauses(garage, 'loc_g')] == ['2024-11-01', '2025-11-01']

def test_de_nouvelles_references_ne_remplacent_pas_les_anciennes(garage, client):          # noqa: F811
    _poser(garage, _saisie(2024))
    page = _page(client, PAGE + '?nouvelles=1')
    assert 'name="nouvelles" value="1"' in page and 'name="jeu"' not in page
    _page(client, PAGE, method='POST', data=dict(_saisie(2025, depart='convenu'), nouvelles='1', operation='enregistrer'),
          follow_redirects=True)
    assert _nb(garage) == 2

@pytest.mark.parametrize('charges', [0, 1350])
def test_la_consigne_ne_touche_pas_aux_mois_payes(garage, charges):
    _fiche(garage, date_entree_bail='2025-11-01', charges_bail=charges, charges_actuelles=charges)
    garage.execute("INSERT INTO flux_financiers (id_locataire, mois_facturation, loyer_hc_appele, charges_appelees, "
                   "statut_paiement) VALUES ('loc_g', '2026-11', 7500, ?, 'Soldé')", (charges,))
    _poser(garage, dict(_saisie(2025), forfait_base='13,50' if charges else '', forfait_revise='0' if charges else ''))
    texte = ig.apercu_garage(garage, 'loc_g', VU_LE)['mois_appeles']
    suite = ' et les charges attendues dans « Charges appelées »' if charges else ''
    assert ('À faire, seulement pour un mois ni payé ni quittancé : dans « Loyers & paiements », « Modifier », mettez le loyer '
            f'attendu dans « Loyer HC appelé »{suite}. Ne changez pas les autres mois.') in texte
    assert 'chacun de ces loyers' not in texte

@pytest.mark.parametrize('revise', ['0', '1'])
def test_la_consigne_apres_un_loyer_convenu(garage, revise):
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01', charges_bail=1350, charges_actuelles=1350)
    _poser(garage, dict(_saisie(2024), forfait_base='13,50', forfait_revise=revise))
    _poser(garage, dict(_saisie(2026, depart='convenu'), forfait_base='13,50', forfait_revise=revise))
    _mois(garage, '2026-12', 7500, 1500)
    assert ('12/2026' in ig.apercu_garage(garage, 'loc_g', VU_LE)['mois_appeles']) == (revise == '1')

def _alertes_g():
    return [a['action_recommandee'] for a in get_alertes_irl() if a['id_locataire'] == 'loc_g']

@pytest.mark.parametrize('geste,calcule', [
    ('bail corrige et date', '100,04'), ('bail corrige sans date', '100,04'),
    ('bail et loyer corriges', '99,23'),
    ('forfait devenu provision', '13,61'),
    ('loyer change avant de refaire', '87,03'),
    ('loyer autre que celui de l accord', '85,92')])
def test_une_revision_refusee_ne_dicte_aucun_montant(garage, client, geste, calcule):      # noqa: F811
    """Documentation retirée de la version publique."""
    saisie, du_mois = _saisie(2021), (8662, 0)
    if geste == 'loyer change avant de refaire':
        _poser(garage, _saisie(2021))
        _appliquer(garage)
        _icc(garage, 2026, '2113')
        _fiche(garage, loyer_hc_indexe=9000)
    elif 'accord' in geste:
        _poser(garage, _saisie(2021))
        _fiche(garage, loyer_hc_indexe=8000)
        _poser(garage, _saisie(2026, loyer_base='80,00', depart='convenu'))
        _fiche(garage, loyer_hc_indexe=9000)
    elif geste == 'forfait devenu provision':
        saisie, du_mois = dict(_saisie(2025), forfait_base='13,50', forfait_revise='1'), (7500, 1350)
        _fiche(garage, date_entree_bail='2025-11-01', charges_bail=1350, charges_actuelles=1350)
        _poser(garage, saisie)
        _fiche(garage, type_charges='Provision')
    elif geste == 'bail et loyer corriges':
        saisie, du_mois = _saisie(2021, loyer_base='85,92'), (7500, 0)
        _fiche(garage, loyer_hc_bail=8592, loyer_hc_indexe=8592)
        _poser(garage, saisie)
        _fiche(garage, loyer_hc_bail=7500, loyer_hc_indexe=7500)
    else:
        _fiche(garage, loyer_hc_bail=8662, loyer_hc_indexe=8662)
        _poser(garage, _saisie(2021, loyer_base='86,62'))
        _fiche(garage, loyer_hc_bail=7500, date_derniere_revision='2026-11-01' if geste == 'bail corrige et date' else None)
    _mois(garage, '2026-12', *du_mois, statut='En attente')
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert apercu['refus'] and apercu['mois_appeles'] == ''
    references = _page(client, PAGE, method='POST', data=dict(saisie, jeu=saisie['a_partir_du'], operation='apercu'))
    assert 'mois-appeles' not in references and calcule not in references
    if geste == 'loyer change avant de refaire':
        assert apercu['refus'] in references.split('data-testid="apercu-garage"')[1]
    assert 'garage_apres' not in _ligne('loc_g')
    bloc = _page(client, '/revision').split('data-testid="bloc-garages"')[1]
    assert apercu['refus'] in bloc and 'À corriger d’abord' in bloc
    assert calcule not in bloc and 'Mois appelés à un autre montant' not in bloc and 'Rien à appliquer' not in bloc
    attendu = 'Révision du garage de Preneur fictif G en attente d’une correction. ' + apercu['refus']
    assert _alertes_g() == [attendu]
    assert [a['message'] for a in get_toutes_alertes()
            if a.get('id_locataire') == 'loc_g' and a.get('type_signal') == 'loyer'] == [attendu]
    a_faire = _page(client, '/a-traiter')
    assert 'Révision du garage de Preneur fictif G en attente d’une correction.' in a_faire
    assert 'garage de Preneur fictif G à appliquer' not in a_faire

M_ACCORD_90 = ('La fiche porte 75,00 € de loyer ; le dernier accord saisi ici est de 90,00 € à partir du 01/12/2026. Si un accord ou '
               'un renouvellement plus récent l’a changé, ajoutez-le par « Nouvelles références à partir du… ». Sinon, remettez '
               '90,00 € sur la fiche.')

def _accord(conn, du='2026-12-01', annee=2026, loyer='90,00', **plus):
    """Documentation retirée de la version publique."""
    _fiche(conn, loyer_hc_indexe=int(loyer.replace(',', '')))
    _poser(conn, dict(_saisie(annee, loyer_base=loyer, depart='convenu'), a_partir_du=du, **plus))

def _loyer(conn):
    return conn.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire = 'loc_g'").fetchone()[0]

def _mois_cree(conn, mois):
    generer_flux_mensuels(mois)
    return conn.execute("SELECT loyer_hc_appele FROM flux_financiers WHERE id_locataire = 'loc_g' AND mois_facturation = ?",
                        (mois,)).fetchone()[0]

@pytest.mark.parametrize('deja', [[], [2025]])
def test_un_accord_recent_remplace_les_revisions_jamais_appliquees(garage, client, deja):  # noqa: F811
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    if deja:
        garage.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC' AND annee = 2026")
        _appliquer(garage)
        garage.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie) "
                       "VALUES ('ICC', 'T2', 2026, '2103', '2026-09-20', NULL, 'https://www.insee.fr/fictif', 1)")
        garage.commit()
        assert _loyer(garage) == 7095
    _accord(garage)
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert (apercu['refus'], apercu['a_enregistrer'], apercu['a_refaire'], apercu['mois_appeles']) == ('', [], [], '')
    bloc = _page(client, '/revision').split('data-testid="bloc-garages"')[1]
    assert 'Rien à appliquer' in bloc and 'Total 90,00' in bloc and '71,53' not in bloc and 'appliquer-garage' not in bloc
    assert _alertes_g() == []
    with pytest.raises(ig.RefusMetier):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], VU_LE)
    lettre = _page(client, LETTRE, follow_redirects=True)
    assert '71,53' not in lettre and ('70,95' in lettre if deja else 'Aucune lettre à ouvrir' in lettre)
    assert (_mois_cree(garage, '2027-02'), _loyer(garage)) == (9000, 9000)

def test_la_fiche_remise_a_l_ancien_loyer_apres_un_accord(garage, client):                 # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    _accord(garage)
    _fiche(garage, loyer_hc_indexe=7500)
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert (apercu['refus'], apercu['mois_appeles']) == (M_ACCORD_90, '')
    with pytest.raises(ig.RefusMetier, match='90,00 €'):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], VU_LE)
    page = _page(client, '/revision')
    assert M_ACCORD_90 in page and 'appliquer-garage' not in page and '71,53' not in page and '70,95' not in page
    assert _alertes_g() == ['Révision du garage de Preneur fictif G en attente d’une correction. ' + M_ACCORD_90]
    assert (_loyer(garage), _nb(garage, 'historique_revisions')) == (7500, 0)
    _fiche(garage, loyer_hc_indexe=9000)
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'] == '' and _alertes_g() == []
    assert _mois_cree(garage, '2027-02') == 9000

def test_la_revision_qui_suit_un_accord_part_de_son_loyer(garage, client):                 # noqa: F811
    """Documentation retirée de la version publique."""
    _fiche(garage, charges_bail=1350, charges_actuelles=1350)
    _poser(garage, dict(_saisie(2021), forfait_base='13,50', forfait_revise='1'))
    _accord(garage, '2025-11-01', 2025, '80,00', forfait_base='13,50', forfait_revise='0')
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'] == ''
    _appliquer(garage)
    assert (_loyer(garage), _nb(garage, 'historique_revisions')) == (8065, 1)
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'] == ''
    assert garage.execute("SELECT charges_actuelles FROM locataires WHERE id_locataire = 'loc_g'").fetchone()[0] == 1350
    lettre = _page(client, LETTRE)
    assert 'le total à régler chaque mois passe de 93,50 € à 94,15 €.' in lettre
    assert "n'avait pas été appliquée" not in lettre and '85,92' not in lettre and '75,00' not in lettre

def test_deux_accords_le_dernier_fait_foi(garage):
    _poser(garage, _saisie(2021))
    _accord(garage, '2025-11-01', 2025, '80,00')
    _accord(garage)
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert (apercu['refus'], apercu['a_enregistrer'], _loyer(garage)) == ('', [], 9000)

def test_bail_renouvele_apres_un_accord(garage):
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    _accord(garage, '2025-12-01', 2025, '80,00')
    _renouveler(garage, '2026-12-01', 8000, 9500)
    refus = ig.apercu_garage(garage, 'loc_g', VU_LE)['refus']
    assert 0 < refus.index('ajoutez-le par « Nouvelles références') < refus.index('Sinon, remettez 80,00 € sur la fiche.')
    assert (_loyer(garage), _mois_cree(garage, '2027-02')) == (9500, 9500)
    _accord(garage, loyer='95,00')
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert (apercu['refus'], apercu['a_enregistrer'], apercu['mois_appeles'], _alertes_g()) == ('', [], '', [])

def test_un_indice_corrige_apres_un_accord_ne_ramene_pas_l_ancien_loyer(garage):
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    _appliquer(garage)
    _accord(garage)
    _icc(garage, 2026, '2113')
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert (apercu['refus'], apercu['a_refaire'], apercu['a_enregistrer'], _alertes_g()) == ('', [], [], [])
    with pytest.raises(ig.RefusMetier):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], VU_LE)
    assert _loyer(garage) == 9000

@pytest.mark.parametrize('avant_l_accord', [False, True])
def test_un_indice_retire_apres_un_accord_revise_ne_ramene_aucun_loyer(garage, avant_l_accord):
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2023-11-01')
    _poser(garage, _saisie(2023))
    if avant_l_accord:
        en_2025 = VU_LE.replace(year=2025, month=10, day=20)
        ig.appliquer_garage(garage, 'loc_g', ig.apercu_garage(garage, 'loc_g', en_2025)['empreinte'], en_2025)
        garage.commit()
    _accord(garage, '2025-11-01', 2025, '80,00')
    _appliquer(garage)
    assert _loyer(garage) == 8065
    garage.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC' AND annee = 2026")
    garage.commit()
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert apercu['refus'].endswith('n’est pas calculée et le loyer ne change pas.') and apercu['mois_appeles'] == ''
    with pytest.raises(ig.RefusMetier):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], VU_LE)
    assert _loyer(garage) == 8065

@pytest.mark.parametrize('contrat_saisi', [True, False])
def test_un_accord_pas_encore_en_vigueur_attend_son_jour(garage, contrat_saisi):
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01')
    if contrat_saisi:
        _poser(garage, _saisie(2024))
    accord = dict(_saisie(2026, loyer_base='90,00', reference_contrat='avenant'), a_partir_du='2027-03-01', depart='convenu')
    attendu = ('Ce loyer commence le 01/03/2027 : saisissez-le à partir de ce jour-là. D’ici là, laissez le loyer actuel sur la fiche.',
               'a_partir_du')
    for loyer in (7500, 9000):
        _fiche(garage, loyer_hc_indexe=loyer)
        assert _refus(garage, accord) == attendu
    _fiche(garage, loyer_hc_indexe=7500)
    if contrat_saisi:
        _appliquer(garage)
    assert _mois_cree(garage, '2027-02') == (7153 if contrat_saisi else 7500)
    ce_jour = VU_LE.replace(year=2027, month=3, day=1)
    _fiche(garage, loyer_hc_indexe=9000)
    ig.enregistrer_clause(garage, 'loc_g', accord, aujourd_hui=ce_jour)
    garage.commit()
    assert (ig.apercu_garage(garage, 'loc_g', ce_jour)['refus'], _mois_cree(garage, '2027-03')) == ('', 9000)

def test_un_accord_a_venir_deja_dans_la_base_n_efface_rien(garage):
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    ce_jour = VU_LE.replace(year=2027, month=2, day=1)
    _fiche(garage, loyer_hc_indexe=9000)
    ig.enregistrer_clause(garage, 'loc_g', dict(_saisie(2026, loyer_base='90,00', depart='convenu'), a_partir_du='2027-02-01'),
                          aujourd_hui=ce_jour)
    garage.commit()
    _fiche(garage, loyer_hc_indexe=7500)
    assert [e['loyer_apres'] for e in ig.apercu_garage(garage, 'loc_g', VU_LE)['a_enregistrer']] == [7095, 7153]
    _appliquer(garage)
    assert _loyer(garage) == 7153
    assert ig.apercu_garage(garage, 'loc_g', ce_jour)['refus'].startswith(
        'La fiche porte 71,53 € de loyer ; le dernier accord saisi ici est de 90,00 € à partir du 01/02/2027.')

def test_l_ecran_refuse_un_accord_a_venir_meme_si_la_fiche_le_porte(garage, client):       # noqa: F811
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    _fiche(garage, loyer_hc_indexe=9000)
    accord = dict(_saisie(2026, loyer_base='90,00', depart='convenu'), a_partir_du='2027-03-01', nouvelles='1')
    for operation in ('apercu', 'enregistrer'):
        page = _page(client, PAGE, method='POST', data=dict(accord, operation=operation), follow_redirects=True)
        assert 'Ce loyer commence le 01/03/2027 : saisissez-le à partir de ce jour-là.' in page and _nb(garage) == 1
        assert 'ils doivent être égaux' not in page

def test_mars_deja_cree_a_l_ancien_loyer_est_nomme(garage, client, monkeypatch):           # noqa: F811
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2026-11-01')
    _poser(garage, _saisie(2026))
    assert (_mois_cree(garage, '2027-02'), _mois_cree(garage, '2027-03')) == (7500, 7500)
    ce_jour = VU_LE.replace(year=2027, month=3, day=1)
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: ce_jour)
    _fiche(garage, loyer_hc_indexe=9000)
    ig.enregistrer_clause(garage, 'loc_g', dict(_saisie(2026, loyer_base='90,00', depart='convenu'), a_partir_du='2027-03-01'),
                          aujourd_hui=ce_jour)
    garage.commit()
    bloc = _page(client, '/revision').split('data-testid="bloc-garages"')[1]
    assert 'Mois appelés à un autre montant : 03/2027 (attendu : loyer 90,00 €). À faire' in bloc and '02/2027' not in bloc
    assert _mois_cree(garage, '2027-04') == 9000

def test_un_trimestre_change_d_avance_ne_change_aucun_montant(garage):
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01')
    _poser(garage, _saisie(2024))
    cles = ('refus', 'a_enregistrer', 'a_refaire', 'mois_appeles', 'loyer', 'forfait', 'forfait_final')
    avant = {c: ig.apercu_garage(garage, 'loc_g', VU_LE)[c] for c in cles}
    _poser(garage, dict(_saisie(2026, depart='ancien_indice'), trimestre='T3', base_valeur='2110', loyer_base='', a_partir_du='2027-03-01'))
    assert {c: ig.apercu_garage(garage, 'loc_g', VU_LE)[c] for c in cles} == avant
    _appliquer(garage)
    assert (_loyer(garage), _mois_cree(garage, '2027-02')) == (7153, 7153)

def test_la_revision_due_apres_un_accord_plus_ancien(garage, client):                      # noqa: F811
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2023-11-01')
    _poser(garage, _saisie(2023))
    _accord(garage, '2025-10-02', 2025)
    for mois in ('2026-10', '2026-11'):
        _mois(garage, mois, 7500, statut='En attente')
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert [(e['date_effet'], e['loyer_avant'], e['loyer_apres']) for e in apercu['a_enregistrer']] == [('2026-11-01', 9000, 9073)]
    assert '10/2026 (attendu : loyer 90,00 €), 11/2026 (attendu : loyer 90,73 €)' in apercu['mois_appeles']
    _appliquer(garage)
    assert 'votre loyer, charges comprises, passe de 90,00 € à 90,73 € par mois.' in _page(client, LETTRE)
    garage.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie) "
                   "VALUES ('ICC', 'T2', 2027, '2150', '2027-09-20', NULL, 'https://www.insee.fr/fictif', 1)")
    un_an_apres = VU_LE.replace(year=2027)
    ig.appliquer_garage(garage, 'loc_g', ig.apercu_garage(garage, 'loc_g', un_an_apres)['empreinte'], un_an_apres)
    garage.commit()
    assert _loyer(garage) == 9276

def test_un_contrat_signe_d_avance_se_saisit(garage):
    _fiche(garage, date_entree_bail='2027-02-01')
    _poser(garage, dict(_saisie(2026), a_partir_du='2027-02-01', jour_indexation='1', mois_indexation='2'))
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'] == ''

@pytest.mark.parametrize('deja_applique', [False, True])
def test_loyer_change_sans_accord_saisi_la_phrase_dit_de_l_ajouter(garage, deja_applique):
    """Documentation retirée de la version publique."""
    _fiche(garage, date_entree_bail='2024-11-01', loyer_hc_bail=0)
    _poser(garage, _saisie(2024))
    if deja_applique:
        _appliquer(garage)
        _icc(garage, 2026, '2113')
    _fiche(garage, loyer_hc_indexe=9000)
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'].endswith(
        ' Si un accord écrit a fixé le loyer de la fiche, ne le changez pas : s’il garde l’ICC, ajoutez-le par « Nouvelles références '
        'à partir du… » ; sinon, n’appliquez rien.')
    _icc(garage, 2026, '2103')
    _accord(garage)
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert (apercu['refus'], apercu['a_enregistrer'], apercu['a_refaire'], _loyer(garage)) == ('', [], [], 9000)

JAMAIS_REVISES = [('2023-11-01', '71,50', 1, 11, 7082, '70,82'), ('2023-10-09', '106,50', 9, 10, 10549, '105,49')]

def _jamais_revise(conn, depuis, loyer, jour, mois):
    centimes = int(loyer.replace(',', ''))
    _fiche(conn, date_entree_bail=depuis, loyer_hc_bail=centimes, loyer_hc_indexe=centimes)
    _poser(conn, dict(_saisie(2023, loyer_base=loyer), a_partir_du=depuis, jour_indexation=str(jour), mois_indexation=str(mois)))

def _avenant_2027(conn, monkeypatch, **plus):
    """Documentation retirée de la version publique."""
    vu = VU_LE.replace(year=2027, month=1, day=4)
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: vu)
    saisie = dict(_saisie(2026), a_partir_du='2027-01-01', jour_indexation='1', mois_indexation='1',
                  reference_contrat='avenant du 01/01/2027')
    if plus.get('indice', 'ICC') != 'ICC':
        with pytest.raises(ig.ReferencesGarageInvalides, match='le logiciel ne calcule pas'):
            ig.enregistrer_clause(conn, 'loc_g', dict(saisie, **plus), aujourd_hui=vu)
    else:
        ig.enregistrer_clause(conn, 'loc_g', dict(saisie, **plus), aujourd_hui=vu)
    conn.commit()
    return vu

@pytest.mark.parametrize('depuis,loyer,jour,mois,revise,ecrit', JAMAIS_REVISES)
def test_contrat_jamais_revise_sans_avenant(garage, client, depuis, loyer, jour, mois, revise, ecrit):       # noqa: F811
    _jamais_revise(garage, depuis, loyer, jour, mois)
    _appliquer(garage)
    assert (_loyer(garage), _mois_cree(garage, '2027-02'), _nb(garage, 'historique_revisions')) == (revise, revise, 3)
    assert (f"Vous régliez jusqu'ici {loyer} € par mois. La révision prévue au contrat n'avait pas été appliquée depuis le "
            f"{jour:02d}/{mois:02d}/2024 : elle est calculée année par année. À partir du prochain mois appelé, le total est de "
            f"{ecrit} € par mois.") in _page(client, LETTRE)

@pytest.mark.parametrize('depuis,loyer,jour,mois,revise,ecrit', JAMAIS_REVISES)
def test_contrat_jamais_revise_puis_avenant_loyer(garage, client, monkeypatch, depuis, loyer, jour, mois, revise, ecrit):   # noqa: F811
    """Documentation retirée de la version publique."""
    _jamais_revise(garage, depuis, loyer, jour, mois)
    _fiche(garage, loyer_hc_indexe=9000)
    vu = _avenant_2027(garage, monkeypatch, loyer_base='90,00', depart='convenu')
    apercu = ig.apercu_garage(garage, 'loc_g', vu)
    assert (apercu['refus'], apercu['a_enregistrer'], apercu['mois_appeles']) == ('', [], '') and _alertes_g() == []
    bloc = _page(client, '/revision').split('data-testid="bloc-garages"')[1]
    assert 'Total 90,00' in bloc and 'Rien à appliquer' in bloc and ecrit not in bloc
    assert 'Aucune lettre à ouvrir' in _page(client, LETTRE, follow_redirects=True)
    assert (_loyer(garage), _mois_cree(garage, '2027-02')) == (9000, 9000)
    garage.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie) "
                   "VALUES ('ICC', 'T2', 2027, '2150', '2027-09-20', NULL, 'https://www.insee.fr/fictif', 1)")
    en_2028 = vu.replace(year=2028)
    ig.appliquer_garage(garage, 'loc_g', ig.apercu_garage(garage, 'loc_g', en_2028)['empreinte'], en_2028)
    garage.commit()
    assert _loyer(garage) == 9201
    assert 'votre loyer, charges comprises, passe de 90,00 € à 92,01 € par mois.' in _page(client, LETTRE)

@pytest.mark.parametrize('depuis,loyer,jour,mois,revise,ecrit', JAMAIS_REVISES)
def test_contrat_jamais_revise_puis_avenant_indice_et_loyer(garage, client, monkeypatch, depuis, loyer, jour, mois, revise,  # noqa: F811
                                                            ecrit):
    """Documentation retirée de la version publique."""
    _jamais_revise(garage, depuis, loyer, jour, mois)
    _fiche(garage, loyer_hc_indexe=9000)
    vu = _avenant_2027(garage, monkeypatch, indice='IRL', territoire='continental', loyer_base='90,00', depart='convenu')
    apercu = ig.apercu_garage(garage, 'loc_g', vu)
    assert apercu['refus'].startswith(f'Le loyer de la fiche (90,00 €) n’est plus celui du bail ({loyer} €). Un accord écrit l’a fixé : ')
    assert (apercu['mois_appeles'], _alertes_g()) == ('', [
        'Révision du garage de Preneur fictif G en attente d’une correction. ' + apercu['refus']])
    bloc = _page(client, '/revision').split('data-testid="bloc-garages"')[1]
    assert 'Total 90,00' in bloc and 'appliquer-garage' not in bloc and ecrit not in bloc
    with pytest.raises(ig.RefusMetier):
        ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], vu)
    assert 'Aucune lettre à ouvrir' in _page(client, LETTRE, follow_redirects=True)
    assert (_loyer(garage), _mois_cree(garage, '2027-02')) == (9000, 9000)

    ig.enregistrer_clause(garage, 'loc_g', dict(_saisie(2026, loyer_base='90,00', reference_contrat='avenant du 01/01/2027'),
                                                a_partir_du='2027-01-01'), aujourd_hui=vu, jeu=depuis)
    garage.commit()
    apercu = ig.apercu_garage(garage, 'loc_g', vu)
    assert (apercu['refus'], apercu['a_enregistrer'], _loyer(garage), _alertes_g()) == ('', [], 9000, [])

@pytest.mark.parametrize('depuis,loyer,jour,mois,revise,ecrit', JAMAIS_REVISES)
def test_contrat_jamais_revise_puis_avenant_indice_seul(garage, client, monkeypatch, depuis, loyer, jour, mois, revise,      # noqa: F811
                                                        ecrit):
    """Documentation retirée de la version publique."""
    _jamais_revise(garage, depuis, loyer, jour, mois)
    vu = _avenant_2027(garage, monkeypatch, trimestre='T1', base_valeur='2100', loyer_base='', depart='ancien_indice')
    apercu = ig.apercu_garage(garage, 'loc_g', vu)
    assert apercu['refus'] == '' and [e['loyer_apres'] for e in apercu['a_enregistrer']][-1] == revise
    ig.appliquer_garage(garage, 'loc_g', apercu['empreinte'], vu)
    garage.commit()
    assert (_loyer(garage), _mois_cree(garage, '2027-02')) == (revise, revise)
    lettre = _page(client, LETTRE)
    assert f"Vous régliez jusqu'ici {loyer} € par mois." in lettre and f'le total est de {ecrit} € par mois.' in lettre
    assert ig.apercu_garage(garage, 'loc_g', vu)['a_enregistrer'] == [] and _alertes_g() == []

def test_le_calcul_d_une_revision_refusee_n_est_pas_montre(garage, client):                # noqa: F811
    _fiche(garage, loyer_hc_bail=8662, loyer_hc_indexe=8662)
    _poser(garage, _saisie(2021, loyer_base='86,62'))
    nouvelles = dict(_saisie(2026, depart='ancien_indice'), nouvelles='1', operation='apercu')

    def calcul():
        return _page(client, PAGE, method='POST', data=nouvelles).split('data-testid="apercu-garage"')[1].split('</section>')[0]
    assert '100,04' in calcul()
    _fiche(garage, loyer_hc_bail=7500, date_derniere_revision='2026-11-01')
    bloc = calcul()
    assert 'Selon la fiche, le loyer a déjà été révisé le 01/11/2026 :' in bloc
    assert '100,04' not in bloc and '→' not in bloc and 'Aucune échéance' not in bloc

def test_la_phrase_du_refus_suivie_remet_tout_juste(garage, client):                       # noqa: F811
    """Documentation retirée de la version publique."""
    _fiche(garage, loyer_hc_bail=8662, loyer_hc_indexe=8662)
    _poser(garage, _saisie(2021, loyer_base='86,62'))
    _mois(garage, '2026-12', 8662, statut='En attente')
    assert '100,04' in ig.apercu_garage(garage, 'loc_g', VU_LE)['mois_appeles']
    _fiche(garage, loyer_hc_bail=7500, date_derniere_revision='2026-11-01')
    assert ig.apercu_garage(garage, 'loc_g', VU_LE)['refus'].startswith('Selon la fiche, le loyer a déjà été révisé le 01/11/2026 :')
    _poser(garage, _saisie(2026, loyer_base='86,62'), jeu='2021-11-01')
    apercu = ig.apercu_garage(garage, 'loc_g', VU_LE)
    assert (apercu['refus'], apercu['mois_appeles'], apercu['a_enregistrer'], apercu['loyer']) == ('', '', [], 8662)
    bloc = _page(client, '/revision').split('data-testid="bloc-garages"')[1]
    assert 'Rien à appliquer' in bloc and '86,62' in bloc and '100,04' not in bloc
    assert _alertes_g() == []

def _ligne(id_locataire):
    return next(l for l in get_revision_locataires() if l['id_locataire'] == id_locataire)

@pytest.mark.parametrize('id_bien,id_locataire', [('bien_g', 'loc_g'), ('bien_a', 'loc_a')])
def test_bien_a_aucun_ni_retard_ni_alerte(garage, client, id_bien, id_locataire):          # noqa: F811
    garage.execute("UPDATE biens SET indice_revision = 'Aucun' WHERE id_bien = ?", (id_bien,))
    garage.commit()
    ligne = _ligne(id_locataire)
    assert ligne['sans_indice'] and not (ligne['revision_en_retard'] or ligne['revision_forclose'] or ligne['irl_motif'])
    assert id_locataire not in [a['id_locataire'] for a in get_alertes_irl()]
    assert 'Pas de révision : la fiche du bien porte « Aucun ».' in _page(client, '/revision')

def test_garage_sans_references_une_alerte_simple(garage):
    attendu = 'Garage de Preneur fictif G : renseignez l’indice du contrat dans « Références de la révision du garage ».'
    assert [(a['niveau_alerte'], a['action_recommandee']) for a in get_alertes_irl() if a['id_locataire'] == 'loc_g'] == [
        ('info', attendu)]
    assert not _ligne('loc_g')['revision_en_retard']
    alertes = [a for a in get_toutes_alertes() if a.get('id_locataire') == 'loc_g' and a.get('type_signal') == 'loyer']
    assert [a['message'] for a in alertes] == [attendu]

def test_logement_a_l_irl_garde_son_alerte(garage):
    assert 'loc_a' in [a['id_locataire'] for a in get_alertes_irl()] and _ligne('loc_a')['revision_en_retard']

@pytest.mark.parametrize('indice_bien,type_indice,etat', [('Aucun', '', 'sans_clause'), ('Aucun', 'ILC', 'references_a_completer'),
                                                        ('ILC', '', 'references_a_completer')])
def test_bail_commercial_sans_clause(garage, client, indice_bien, type_indice, etat):      # noqa: F811
    garage.execute("UPDATE biens SET regime_location = 'Commercial 3-6-9', type_lot = 'Local commercial', indice_revision = ? "
                   "WHERE id_bien = 'bien_a'", (indice_bien,))
    garage.execute("UPDATE locataires SET indice_type_commercial = ? WHERE id_locataire = 'loc_a'", (type_indice,))
    garage.commit()
    assert _ligne('loc_a')['etat_commercial'] == etat
    muet = etat == 'sans_clause'
    assert ('loc_a' not in [a['id_locataire'] for a in get_alertes_irl()]) == muet
    page = _page(client, '/revision')
    assert ('Bail sans clause d’indexation : le loyer ne change pas chaque année.' in page) == muet
    assert ('Références du bail à compléter' in page) != muet
