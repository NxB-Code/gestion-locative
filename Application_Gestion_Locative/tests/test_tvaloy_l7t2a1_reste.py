"""Documentation retirée de la version publique."""
import sqlite3

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels
from tests.test_tvaloy_l4a_generation import _semer, _sql, _texte, _triplet
from tests.test_tvaloy_l4b_saisie import _formulaire
from tests.test_tvaloy_l4b_saisie import _semer as _semer_l4b
from tests.test_tvaloy_l4b_saisie import _triplet as _triplet_l4b

MOIS3 = ('2026-01', '2026-02', '2026-03')
JAN, FEV, MARS = MOIS3

def _regler(db, requete, params=()):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    try:
        curseur = c.execute(requete, params)
        assert curseur.rowcount == 1, f"_regler : {curseur.rowcount} ligne(s) touchée(s) par « {requete} » avec {params}, attendu 1"
        c.commit()
    finally:
        c.close()

def _trimestriel(db, loc):
    """Documentation retirée de la version publique."""
    _regler(db, "UPDATE locataires SET periodicite_avis = 'trimestriel' WHERE id_locataire = ?", (loc,))

def _generer(mois, attendu=1):
    crees = generer_flux_mensuels(mois)[0]
    assert crees == attendu, f"génération de {mois} : {crees} échéance(s) créée(s), attendu {attendu}"

def _generer_trimestre(mois=MOIS3, attendu=1):
    for m in mois:
        _generer(m, attendu)

def _payer(db, loc, mois):
    """Documentation retirée de la version publique."""
    id_t = f'Q-{mois}-{loc}'
    lignes = _sql(db, "SELECT loyer_hc_appele, charges_appelees, tva_appelee FROM flux_financiers WHERE id_transaction = ?", (id_t,))
    assert len(lignes) == 1, f"{id_t} : {len(lignes)} échéance(s) en base, attendu 1"
    loyer, charges, tva = lignes[0]
    ajouter_paiement_detail(id_t, f'{mois}-15', loyer + charges + (tva or 0), 'Virement', 'REF-L7T2A1', '', autoriser_trop_percu=True,
                            autoriser_date_future=True)

def _colonnes_figees(db, id_t):
    """Documentation retirée de la version publique."""
    noms = ('loyer_hc_appele', 'charges_appelees', 'taux_tva_pdm', 'tva_appelee', 'tva_base_ht', 'remise_base', 'remise_taxe')
    lignes = _sql(db, f"SELECT {', '.join(noms)} FROM flux_financiers WHERE id_transaction = ?", (id_t,))
    assert len(lignes) == 1, f"{id_t} : {len(lignes)} échéance(s) en base, attendu 1"
    return dict(zip(noms, lignes[0]))

def _confronter(conn, ligne, loc, **mots_cles):
    """Documentation retirée de la version publique."""
    import db.fiscal.tva_echeance as te
    from db.ventilation_loyers import remise_flux
    contexte = te.contexte_tva_du_bien(conn, 'bien_l4a' + loc[len('loc_l4a'):])
    return te.confrontation_tva(te.tva_du_flux(ligne), contexte, ligne['loyer_hc_appele'], ligne['charges_appelees'], remise_flux(ligne),
                                'avis', **te.parametres_bail_tva(conn, loc, ligne['charges_appelees']), **mots_cles)

def test_p1_tva_du_dernier_mois_est_la_tva_du_total_moins_les_autres_mois():
    from db.fiscal.tva_echeance import tva_du_dernier_mois

    assert tva_du_dernier_mois([(61237, 6124), (61237, 6124)], 61237, 1000) == 6123

    assert tva_du_dernier_mois([(187644, 18764), (187644, 18764)], 187644, 1000) == 18765

    assert tva_du_dernier_mois([(61237, 6124)], 61237, 1000) == 6123

    assert tva_du_dernier_mois([], 61237, 1000) is None

def test_g1_trimestriel_le_dernier_mois_porte_le_reste(db_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    assert _triplet(db_test, loc, JAN) == (1000, 6124, 61237)
    assert _triplet(db_test, loc, FEV) == (1000, 6124, 61237)
    assert _triplet(db_test, loc, MARS) == (1000, 6123, 61237), "le dernier mois doit porter 6 123 (TVA du total 18 371 moins 2 x 6 124)"

def test_g2_trimestriel_loyer_de_1876_44(db_test):
    loc = _semer(db_test, loyer=187644, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    assert _triplet(db_test, loc, JAN) == (1000, 18764, 187644)
    assert _triplet(db_test, loc, FEV) == (1000, 18764, 187644)
    assert _triplet(db_test, loc, MARS) == (1000, 18765, 187644), "le dernier mois doit porter 18 765 (TVA du total 56 293 moins 2 x 18 764)"

def test_g3_mensuel_trois_mois_identiques(db_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _generer_trimestre()
    for mois in MOIS3:
        assert _triplet(db_test, loc, mois) == (1000, 6124, 61237), f"bail « Chaque mois » : le mois {mois} ne doit jamais porter un reste"

def test_g4_entree_en_cours_de_trimestre(db_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0, entree='2026-02-01')
    _trimestriel(db_test, loc)
    _generer(FEV)
    _generer(MARS)
    assert _triplet(db_test, loc, FEV) == (1000, 6124, 61237)
    assert _triplet(db_test, loc, MARS) == (1000, 6123, 61237), "entrée le 01/02 : mars porte 6 123 (TVA de 122 474 = 12 247, moins 6 124)"

def test_g5_fin_du_bail_en_fevrier_le_reste_va_au_dernier_mois_present(db_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _regler(db_test, "UPDATE biens SET regime_location = 'Précaire' WHERE id_bien = ?", ('bien_l4a',))
    _regler(db_test, "UPDATE locataires SET date_expiration_bail = '2026-02-28' WHERE id_locataire = ?", (loc,))
    _generer(JAN)
    _generer(FEV)
    janvier = _triplet(db_test, loc, JAN)
    assert janvier[1] > 0, f"janvier doit porter une TVA > 0 (le statut de TVA ne dépend pas du régime de location) ; lu : {janvier}"
    assert janvier == (1000, 6124, 61237)
    assert _triplet(db_test, loc, FEV) == (1000, 6123, 61237), "bail qui finit en février : février est le dernier mois présent, il porte le reste"

def test_g6_mars_seul_sans_frere_garde_sa_tva(db_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer(MARS)
    assert _triplet(db_test, loc, MARS) == (1000, 6124, 61237), "aucun autre mois du trimestre : pas de reste, la TVA du mois (6 124)"

def test_g7_taux_different_pas_de_reste(db_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer(JAN)
    _generer(FEV)
    _regler(db_test, "UPDATE biens SET taux_tva = 20 WHERE id_bien = ?", ('bien_l4a',))
    _generer(MARS)
    assert _triplet(db_test, loc, MARS) == (2000, 12247, 61237), "mars au taux 20 % : sa TVA propre (61 237 x 20 % = 12 247,4), jamais un reste"

def test_g8_loyer_tva_comprise_aucun_reste(db_test):
    a = _semer(db_test, 'a', nature='ttc', loyer=61237, regularisees='oui', impots=0)
    b = _semer(db_test, 'b', nature='ttc', loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, a)
    _generer_trimestre(attendu=2)
    for mois in MOIS3:
        assert _triplet(db_test, a, mois) == _triplet(db_test, b, mois), f"{mois} : le bail réglé « trimestriel » diffère du bail « mensuel » en TVA comprise"

def test_g9_mois_genere_apres_coup_ne_reecrit_pas_le_dernier(db_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer(FEV)
    _generer(MARS)
    _generer(JAN)
    assert _triplet(db_test, loc, FEV) == (1000, 6124, 61237)
    assert _triplet(db_test, loc, MARS) == (1000, 6123, 61237), "mars, relu APRÈS la génération de janvier, doit rester inchangé (garde-fou : T2a2)"
    assert _triplet(db_test, loc, JAN) == (1000, 6124, 61237)

def test_g10_forfait_dans_la_base(db_test):
    loc = _semer(db_test, loyer=61237, forfait=True, charges=8000, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    assert _triplet(db_test, loc, JAN) == (1000, 6924, 69237)
    assert _triplet(db_test, loc, FEV) == (1000, 6924, 69237)
    assert _triplet(db_test, loc, MARS) == (1000, 6923, 69237), "forfait de 80,00 dans la base : 207 711 -> 20 771, moins 2 x 6 924 = 6 923"

def test_g11_mois_archive_ne_compte_pas(db_test):
    loc = _semer(db_test, loyer=61232, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer(JAN)
    _generer(FEV)
    _regler(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (f'Q-{FEV}-{loc}',))
    _generer(MARS)
    assert _triplet(db_test, loc, JAN) == (1000, 6123, 61232)
    assert _triplet(db_test, loc, MARS) == (1000, 6123, 61232), "février archivé : 122 464 -> 12 246, moins 6 123 = 6 123 (février compté ferait 6 124)"

def _ajouter_mars(app, loc, loyer='612.37', charges='80.00'):
    id_t = f'Q-{MARS}-{loc}'
    reponse = app.post('/flux/ajouter', data=_formulaire(id_t, loc, loyer, charges, mois=MARS))
    assert reponse.status_code in (200, 302), f"saisie de mars : statut {reponse.status_code}"
    return id_t

def _modifier_mars(app, loc, loyer='612.37', charges='80.00', notes=''):
    id_t = f'Q-{MARS}-{loc}'
    reponse = app.post(f'/flux/{id_t}/modifier', data=_formulaire(id_t, loc, loyer, charges, mois=MARS, notes=notes))
    assert reponse.status_code in (200, 302), f"modification de mars : statut {reponse.status_code}"
    return id_t

def _lignes_tva_au_journal(db):
    return _sql(db, "SELECT COUNT(*) FROM journal_audit WHERE description LIKE 'TVA%'")[0][0]

def test_s1_ajouter_mars_porte_le_reste(db_test, app_test):
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer(JAN)
    _generer(FEV)
    _ajouter_mars(app_test, loc)
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6123, 61237), "mars AJOUTÉ à l'écran doit porter 6 123"

def test_s2_modifier_les_notes_de_mars_laisse_le_reste(db_test, app_test):
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6123, 61237)
    avant = _lignes_tva_au_journal(db_test)
    _modifier_mars(app_test, loc, notes='note neuve')
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6123, 61237), "notes seules : le triplet de mars (reste compris) doit rester inchangé"
    assert _lignes_tva_au_journal(db_test) == avant, "notes seules : aucune ligne de journal de TVA neuve"

def test_s3_modifier_le_loyer_de_mars_refait_le_reste(db_test, app_test):
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    _modifier_mars(app_test, loc, loyer='700.00')

    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6999, 70000)

def test_s4_bail_chaque_mois_mars_ajoute_garde_sa_tva(db_test, app_test):
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _generer(JAN)
    _generer(FEV)
    avant = _lignes_tva_au_journal(db_test)
    _ajouter_mars(app_test, loc)
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6124, 61237)
    assert _lignes_tva_au_journal(db_test) == avant, "bail « Chaque mois » : aucune ligne de journal de TVA neuve"

def test_c1_avis_et_quittance_du_trimestre_reste_juste_aucun_signal(db_test, app_test):
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    for mois in MOIS3:
        _generer(mois)
        _payer(db_test, loc, mois)
    assert [_triplet(db_test, loc, mois) for mois in MOIS3] == [(1000, 6124, 61237), (1000, 6124, 61237), (1000, 6123, 61237)]
    for adresse in (f'/avis/{loc}/trimestre?annee=2026&trimestre=1', f'/quittances/trimestrielle/{loc}?annee=2026&trimestre=1'):
        reponse = app_test.get(adresse)
        assert reponse.status_code == 200, f"{adresse} : statut {reponse.status_code}, attendu 200"
        texte = _texte(reponse.get_data(as_text=True))
        assert '183,71' in texte, f"{adresse} : TVA du trimestre 183,71 absente ; lu : {texte[:900]}"
        assert 'TVA figée à la création' not in texte, f"{adresse} : signal « TVA figée à la création » présent ; lu : {texte[:900]}"
        assert 'Mois concernés' not in texte, f"{adresse} : « Mois concernés » présent ; lu : {texte[:900]}"

def test_c2_confrontation_reconnait_le_reste_donne_par_l_appelant(db_test):
    from db.core import get_db_context
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    ligne = _colonnes_figees(db_test, f'Q-{MARS}-{loc}')
    with get_db_context() as conn:
        avec = _confronter(conn, ligne, loc, tva_reste=6123)
        sans = _confronter(conn, ligne, loc)
    assert (avec.cas, avec.message) == ('F3xV4', None), f"avec tva_reste=6123 : cas {avec.cas}, message {avec.message!r}"
    assert sans.cas == 'F3xV4_diff', f"sans le mot-clé : cas {sans.cas}, attendu F3xV4_diff (rendu d'avant, K106)"

def test_c3_confrontation_egalite_stricte_aucune_tolerance(db_test):
    from db.core import get_db_context
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    ligne = _colonnes_figees(db_test, f'Q-{MARS}-{loc}')
    with get_db_context() as conn:
        proche = _confronter(conn, ligne, loc, tva_reste=6122)
    assert proche.cas == 'F3xV4_diff', f"tva_reste=6122 (un centime de moins que le figé 6 123) : cas {proche.cas}, attendu F3xV4_diff"

def test_c4_tva_reste_du_flux_ne_rend_que_le_reste(db_test):
    from db.core import get_db_context
    from db.tva_saisie import tva_reste_du_flux
    a = _semer(db_test, 'a', loyer=61237, regularisees='oui', impots=0)
    b = _semer(db_test, 'b', loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, a)
    _generer_trimestre(attendu=2)
    with get_db_context() as conn:
        assert tva_reste_du_flux(conn, f'Q-{MARS}-{a}') == 6123, "mars du bail trimestriel : le reste 6 123"
        assert tva_reste_du_flux(conn, f'Q-{JAN}-{a}') is None, "janvier du bail trimestriel : pas de reste"
        assert tva_reste_du_flux(conn, f'Q-{MARS}-{b}') is None, "mars du bail « Chaque mois » : pas de reste"

def test_c5_tva_reste_du_flux_ne_rend_jamais_la_tva_figee_d_un_mois_sans_reste(db_test):
    from db.core import get_db_context
    from db.tva_saisie import tva_reste_du_flux
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    _regler(db_test, "UPDATE flux_financiers SET tva_appelee = 6125 WHERE id_transaction = ?", (f'Q-{JAN}-{loc}',))
    ligne = _colonnes_figees(db_test, f'Q-{JAN}-{loc}')
    with get_db_context() as conn:
        reste = tva_reste_du_flux(conn, f'Q-{JAN}-{loc}')
        assert reste is None, f"janvier (mois sans reste) : tva_reste_du_flux rend {reste}, attendu None"
        confrontation = _confronter(conn, ligne, loc, tva_reste=reste)
    assert confrontation.cas == 'F3xV4_diff', f"janvier à 6 125 (faux) : cas {confrontation.cas}, attendu F3xV4_diff"

def test_c6_relance_du_mois_porteur_du_reste_sans_signal(db_test):
    from db.core import get_db_context
    from db.relances_tva import garde_relances
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    with get_db_context() as conn:
        garde = garde_relances(conn, {loc: [('Mars 2026', f'Q-{MARS}-{loc}')]})[loc]
    assert garde['signal'] is None, f"relance de mars : signal {garde['signal']!r}, attendu None"
    assert not garde['bloquant'], "relance de mars : bloquante, attendu non bloquante"

def _modifier_mois(app, loc, mois, loyer):
    """Documentation retirée de la version publique."""
    id_t = f'Q-{mois}-{loc}'
    reponse = app.post(f'/flux/{id_t}/modifier', data=_formulaire(id_t, loc, loyer, '80.00', mois=mois))
    assert reponse.status_code in (200, 302), f"modification de {mois} à {loyer} : statut {reponse.status_code}"

def _confronter_l4b(db, loc):
    """Documentation retirée de la version publique."""
    import db.fiscal.tva_echeance as te
    from db.core import get_db_context
    from db.tva_saisie import tva_reste_du_flux
    from db.ventilation_loyers import remise_flux
    ligne = _colonnes_figees(db, f'Q-{MARS}-{loc}')
    with get_db_context() as conn:
        reste = tva_reste_du_flux(conn, f'Q-{MARS}-{loc}')
        contexte = te.contexte_tva_du_bien(conn, 'bien_l4b')
        confrontation = te.confrontation_tva(te.tva_du_flux(ligne), contexte, ligne['loyer_hc_appele'], ligne['charges_appelees'],
                                             remise_flux(ligne), 'avis', **te.parametres_bail_tva(conn, loc, ligne['charges_appelees']),
                                             tva_reste=reste)
    return confrontation, reste

def _texte_attendu(taux_fige, tva_figee, tva_jour, taux_jour):
    """Documentation retirée de la version publique."""
    import db.fiscal.tva_echeance as te
    return te.TEXTE_M_DIFF.format(taux_fige=te.libelle_taux(taux_fige), tva_figee=te.format_euros(tva_figee),
                                  tva_jour=te.format_euros(tva_jour), taux_jour=te.libelle_taux(taux_jour))

def _garde_relance_de_mars(loc):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.relances_tva import garde_relances
    with get_db_context() as conn:
        return garde_relances(conn, {loc: [('Mars 2026', f'Q-{MARS}-{loc}')]})[loc]

def test_e1_janvier_modifie_le_reste_du_jour_differe_du_fige_signal(db_test, app_test):
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6123, 61237)
    _modifier_mois(app_test, loc, JAN, '612.32')
    assert _triplet_l4b(db_test, loc, JAN) == (1000, 6123, 61232), "janvier modifié à 612,32 : TVA propre 6 123"
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6123, 61237), "mars ne bouge pas à la modification de janvier"
    confrontation, reste = _confronter_l4b(db_test, loc)
    assert reste == 6124, f"reste du jour de mars : {reste}, attendu 6 124 (183 706 -> 18 371, moins 6 123, moins 6 124)"
    assert confrontation.cas == 'F3xV4_diff', f"mars figé 6 123, reste du jour 6 124 : cas {confrontation.cas}, attendu F3xV4_diff"
    assert confrontation.message == _texte_attendu(1000, 6123, 6124, 1000), f"texte lu : {confrontation.message!r}"
    garde = _garde_relance_de_mars(loc)
    assert garde['signal'] is not None, "relance de mars : aucun signal, attendu un signal (écart d'un centime avec le reste du jour)"

def test_e2_mars_fige_egal_a_sa_tva_propre_mais_le_reste_du_jour_differe_signal(db_test, app_test):
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer(JAN)
    _modifier_mois(app_test, loc, JAN, '612.32')
    _generer(FEV)
    _generer(MARS)
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6124, 61237), "mars généré après la modification de janvier : 18 371 - 6 123 - 6 124 = 6 124"
    _modifier_mois(app_test, loc, JAN, '612.37')
    assert _triplet_l4b(db_test, loc, JAN) == (1000, 6124, 61237), "janvier remis à 612,37 : TVA propre 6 124"
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6124, 61237), "mars ne bouge pas à la seconde modification de janvier"
    confrontation, reste = _confronter_l4b(db_test, loc)
    assert reste == 6123, f"reste du jour de mars : {reste}, attendu 6 123 (18 371 - 6 124 - 6 124)"
    assert confrontation.cas == 'F3xV4_diff', (f"mars figé 6 124 (sa TVA propre), reste du jour 6 123 : cas {confrontation.cas}, attendu F3xV4_diff "
                                               f"(un silence ferait porter 183,72 au lieu de 183,71 à l'avis du trimestre)")
    assert confrontation.message == _texte_attendu(1000, 6124, 6123, 1000), f"texte lu : {confrontation.message!r}"
    garde = _garde_relance_de_mars(loc)
    assert garde['signal'] is not None, "relance de mars : aucun signal, attendu un signal (jamais un centime faux sans un mot)"

def test_e3_taux_du_jour_change_le_reste_ne_prime_pas(db_test):
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6123, 61237)
    _regler(db_test, "UPDATE biens SET taux_tva = 20 WHERE id_bien = ?", ('bien_l4b',))
    confrontation, _ = _confronter_l4b(db_test, loc)
    assert confrontation.cas == 'F3xV4_diff', f"taux du jour 20 % : cas {confrontation.cas}, attendu F3xV4_diff"
    assert confrontation.message == _texte_attendu(1000, 6123, 12247, 2000), (
        f"attendu figé 61,23 € à 10 % et jour 122,47 € à 20 % (jamais 61,23 € au taux de 20 %) ; texte lu : {confrontation.message!r}")
    assert _garde_relance_de_mars(loc)['signal'] is not None, "relance de mars : aucun signal, attendu un signal (le taux du jour a changé)"

def test_e4_base_du_jour_change_signal_avec_la_tva_propre_du_jour(db_test):

    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    assert _triplet_l4b(db_test, loc, MARS) == (1000, 6123, 61237)
    _regler(db_test, "UPDATE locataires SET impots_refactures = 3000 WHERE id_locataire = ?", (loc,))
    confrontation, _ = _confronter_l4b(db_test, loc)
    assert confrontation.cas == 'F3xV4_diff', f"base du jour 64 237 : cas {confrontation.cas}, attendu F3xV4_diff (jamais un silence)"
    assert confrontation.message == _texte_attendu(1000, 6123, 6424, 1000), (
        f"attendu figé 61,23 € et jour 64,24 € (TVA propre du mois au jour) ; texte lu : {confrontation.message!r}")
    assert _garde_relance_de_mars(loc)['signal'] is not None, "relance de mars : aucun signal, attendu un signal (la base du jour a changé)"

def test_e5_taux_du_locataire_ne_change_pas_le_reste_du_flux(db_test):
    from db.core import get_db_context
    from db.tva_saisie import tva_reste_du_flux
    loc = _semer_l4b(db_test, loyer=61237, impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    _regler(db_test, "UPDATE locataires SET taux_tva_pdm = 2000 WHERE id_locataire = ?", (loc,))
    with get_db_context() as conn:
        reste = tva_reste_du_flux(conn, f'Q-{MARS}-{loc}')
    assert reste == 6123, f"reste de mars : {reste}, attendu 6 123 (le taux du FLUX, 1000, jamais le `taux_tva_pdm` 2000 de la fiche du locataire)"

def _nature(db, nature):
    """Documentation retirée de la version publique."""
    _regler(db, "UPDATE parametres SET valeur = ? WHERE cle = ?", (nature, 'tva_nature_loyer:bien_l4a'))

def test_f1_reste_nul_n_est_pas_un_reste():

    from db.fiscal.tva_echeance import tva_du_dernier_mois

    reste = tva_du_dernier_mois([(5, 1)], 5, 1000)
    assert reste is None, f"reste nul : {reste!r}, attendu None (jamais une TVA de 0 écrite à la place de la TVA propre du mois)"

def test_f2_trimestre_mele_un_autre_mois_tva_comprise_pas_de_reste(db_test):

    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer(JAN)
    _nature(db_test, 'ttc')
    _generer(FEV)
    _nature(db_test, 'ht')
    _generer(MARS)
    assert _triplet(db_test, loc, FEV) == (1000, 0, None), "février doit être figé « TVA comprise » (semis du trimestre mêlé)"

    assert _triplet(db_test, loc, MARS) == (1000, 6124, 61237), "trimestre mêlé : mars garde sa TVA propre (6 124), jamais un reste"

def test_f2b_autre_mois_a_tva_negative_pas_de_reste(db_test):

    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer(JAN)
    _generer(FEV)
    _regler(db_test, "UPDATE flux_financiers SET loyer_hc_appele = ?, tva_appelee = ?, tva_base_ht = ? WHERE id_transaction = ?",
            (-30000, -3000, -30000, f'Q-{FEV}-{loc}'))
    _generer(MARS)

    assert _triplet(db_test, loc, MARS) == (1000, 6124, 61237), "février à TVA négative : mars garde sa TVA propre (6 124), jamais un reste"

def test_f3_trimestre_mele_mars_tva_comprise_aucun_reste_lu(db_test):

    from db.core import get_db_context
    from db.tva_saisie import tva_reste_du_flux
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer(JAN)
    _generer(FEV)
    _nature(db_test, 'ttc')
    _generer(MARS)
    assert _triplet(db_test, loc, MARS) == (1000, 0, None), "mars doit être figé « TVA comprise » (semis du trimestre mêlé)"
    with get_db_context() as conn:
        reste = tva_reste_du_flux(conn, f'Q-{MARS}-{loc}')

    assert reste is None, f"mars TVA comprise : tva_reste_du_flux rend {reste!r}, attendu None (un loyer TVA comprise ne porte jamais un reste)"

def test_f4_triplet_trace_qui_porte_le_reste_garde_sa_ligne_de_journal(db_test):

    from db.core import get_db_context
    from db.tva_saisie import JOURNAL_CHANGEMENT_DE_BIEN, _Triplet, ecrire_tva_figee
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    id_t = f'Q-{MARS}-{loc}'
    requete = "SELECT description FROM journal_audit WHERE entite_type = 'flux' AND entite_id = ? ORDER BY id_action"
    avant = _sql(db_test, requete, (id_t,))
    with get_db_context(commit=True) as conn:
        ecrire_tva_figee(conn, id_t, _Triplet((1000, 6124, 61237), avant=(1000, 6123, 61237)))
    assert _triplet(db_test, loc, MARS) == (1000, 6123, 61237), "mars porte le reste (6 123) même quand le triplet est tracé"
    apres = _sql(db_test, requete, (id_t,))
    assert len(apres) == len(avant) + 1, f"journal de mars : {len(apres) - len(avant)} ligne(s) neuve(s), attendu 1 (la trace du changement de bien)"
    assert apres[-1][0] == JOURNAL_CHANGEMENT_DE_BIEN, f"ligne du journal : {apres[-1][0]!r}, attendu le texte du changement de bien"

def test_f5_avis_du_mois_porteur_du_reste_sans_signal(db_test):

    from db.avis_tva import tva_avis
    from db.core import get_db_context
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    with get_db_context() as conn:
        tva = tva_avis(conn, loc, f'Q-{MARS}-{loc}')
    assert tva and tva['echeance'] is not None and tva['echeance'].tva_en_sus == 6123, "l'avis de mars doit lire le figé de mars (6 123)"
    c = tva['confrontation']
    assert (c.cas, c.message) == ('F3xV4', None), f"avis du mois de mars : cas {c.cas}, signal {c.message!r} ; attendu F3xV4 sans signal"
    assert tva['doc_tva']['message'] is None, f"avis du mois de mars : signal affiché {tva['doc_tva']['message']!r}, attendu aucun"

def test_f6_document_du_flux_porteur_du_reste_sans_signal(db_test):

    from db.core import get_db_context
    from db.quittances_tva import tva_document_flux
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    _generer_trimestre()
    with get_db_context() as conn:
        lu = tva_document_flux(conn, {'id_transaction': f'Q-{MARS}-{loc}', 'id_locataire': loc}, {'code': 'quittance'})
    assert lu and lu['echeance_tva'] is not None and lu['echeance_tva'].tva_en_sus == 6123, "le document de mars doit lire le figé de mars"
    c = lu['confrontation_tva']
    assert (c.cas, c.message) == ('F3xV4', None), f"document du flux de mars : cas {c.cas}, signal {c.message!r} ; attendu F3xV4 sans signal"
    assert lu['doc_tva']['message'] is None, f"document du flux de mars : signal {lu['doc_tva']['message']!r}, attendu aucun"

def test_f7_lecture_de_la_periode_sans_signal(db_test):

    from db.loyers import get_quittance_trimestrielle
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0)
    _trimestriel(db_test, loc)
    for mois in MOIS3:
        _generer(mois)
        _payer(db_test, loc, mois)
    _, data = get_quittance_trimestrielle(loc, 2026, 1)
    assert data and data.get('doc_tva'), "quittance du 1er trimestre 2026 : aucune lecture de TVA, attendu une lecture"
    assert data['doc_tva']['message'] is None, f"période : signal {data['doc_tva']['message']!r}, attendu aucun (mars porte le reste du jour)"
    assert not data['doc_tva']['bloquant'], "période : bloquante, attendu non bloquante"
