"""Documentation retirée de la version publique."""
import importlib.util
import os
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

_RACINE = Path(__file__).resolve().parents[2]
_GENERATEUR = _RACINE / 'Demo' / 'generer_jeu_demo.py'
DATE_REF = date(2026, 10, 11)
MOIS_REF = '2026-10'
BANDEAU = 'DÉMONSTRATION — données fictives'

def _charger_generateur():
    spec = importlib.util.spec_from_file_location('generer_jeu_demo', _GENERATEUR)
    module = importlib.util.module_from_spec(spec)
    sys.modules['generer_jeu_demo'] = module
    spec.loader.exec_module(module)
    return module

@pytest.fixture(scope='module')
def gen():
    return _charger_generateur()

@pytest.fixture(scope='module')
def jeu(gen, tmp_path_factory):
    chemin = tmp_path_factory.mktemp('jeu_demo') / 'gestion_demo.db'
    volumes = gen.generer(chemin, aujourdhui=DATE_REF, journal=lambda *_: None)
    return chemin, volumes

@pytest.fixture
def base(jeu):
    c = sqlite3.connect(str(jeu[0]))
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON')
    yield c
    c.close()

def _un(base, sql, params=()):
    return base.execute(sql, params).fetchone()[0]

def test_volumes_du_jeu(jeu, base):
    _, v = jeu
    assert v['entites'] == 5
    assert v['biens'] == 16
    assert 12 <= v['locataires_actifs'] <= 15
    assert v['locataires_sortis'] == 2
    assert v['baux'] == v['locataires']
    assert v['flux'] >= 250
    assert v['depenses'] >= 150
    assert v['fournisseurs'] >= 5 and v['contrats'] >= 5
    assert v['travaux'] >= 6
    assert v['releve_bancaire'] >= 30
    assert v['rapproches'] >= 10

    assert _un(base, "SELECT COUNT(*) FROM releve_bancaire WHERE statut LIKE 'Non rapproch%'") >= 5

def test_cinq_entites_et_leurs_regimes_fiscaux(base):
    regimes = [r[0] for r in base.execute(
        "SELECT regime_fiscal_2026 FROM societes ORDER BY regime_fiscal_2026")]
    assert regimes.count('2072-IR') == 2
    assert regimes.count('2065-IS') == 1
    assert regimes.count('LMNP-BIC') == 1
    assert regimes.count('mixte-BIC-2044') == 1
    is_tva = base.execute(
        "SELECT assujetti_tva FROM societes WHERE regime_fiscal_2026='2065-IS'").fetchone()[0]
    assert is_tva == 1
    assert _un(base, "SELECT COUNT(*) FROM associes") >= 5

    for (soc,) in base.execute("SELECT id_societe FROM associes GROUP BY id_societe"):
        total = _un(base, "SELECT ROUND(SUM(pourcentage), 2) FROM associes WHERE id_societe=?", (soc,))
        assert abs(total - 100.0) < 0.05, (soc, total)

def test_typologie_des_biens(base):
    def n(sql):
        return _un(base, sql)
    assert n("SELECT COUNT(*) FROM biens WHERE regime_location='Meublé'") == 2
    assert n("SELECT COUNT(*) FROM biens WHERE regime_location='Commercial 3-6-9'") >= 2
    assert n("SELECT COUNT(*) FROM biens WHERE type_lot='Parking'") == 2
    assert n("SELECT COUNT(*) FROM biens WHERE gestion_deleguee=1") == 1
    assert n("SELECT COUNT(*) FROM biens WHERE statut_bien='Vacant'") == 1
    assert n("SELECT COUNT(*) FROM biens WHERE statut_bien='En travaux'") == 1
    assert n("SELECT COUNT(*) FROM biens WHERE zone_tendue=1") >= 3
    assert n("SELECT COUNT(*) FROM biens WHERE zone_tendue=0") >= 3
    assert n("SELECT COUNT(DISTINCT dpe_classe) FROM biens WHERE dpe_classe<>''") >= 4
    assert n("SELECT COUNT(*) FROM biens WHERE dpe_classe='G'") >= 1

def test_chaque_bail_a_un_locataire_et_un_bien(base):
    orphelins = base.execute(
        """SELECT ba.id_bail FROM baux ba
           LEFT JOIN locataires l ON l.id_locataire = ba.id_locataire
           LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
           WHERE l.id_locataire IS NULL OR b.id_bien IS NULL""").fetchall()
    assert orphelins == []

    sans_bail = base.execute(
        "SELECT l.id_locataire FROM locataires l LEFT JOIN baux ba ON ba.id_locataire=l.id_locataire "
        "WHERE ba.id_bail IS NULL").fetchall()
    assert sans_bail == []

def test_chaque_flux_a_un_locataire_et_un_bail(base):
    sans = base.execute(
        """SELECT f.id_transaction FROM flux_financiers f
           LEFT JOIN locataires l ON l.id_locataire = f.id_locataire
           LEFT JOIN baux ba ON ba.id_locataire = f.id_locataire
           WHERE l.id_locataire IS NULL OR ba.id_bail IS NULL""").fetchall()
    assert sans == []

def test_integrite_referentielle_complete(base):
    assert base.execute("PRAGMA foreign_key_check").fetchall() == []
    assert base.execute("PRAGMA integrity_check").fetchone()[0] == 'ok'

def test_chaque_bien_a_une_entite_et_chaque_depense_une_entite_existante(base):
    assert _un(base, "SELECT COUNT(*) FROM biens b LEFT JOIN societes s ON s.id_societe=b.id_societe "
                     "WHERE s.id_societe IS NULL") == 0
    assert _un(base, "SELECT COUNT(*) FROM depenses d LEFT JOIN societes s ON s.id_societe=d.id_societe "
                     "WHERE s.id_societe IS NULL") == 0

    assert _un(base, "SELECT COUNT(*) FROM depenses d JOIN biens b ON b.id_bien=d.id_bien "
                     "WHERE d.id_bien<>'' AND b.id_societe<>d.id_societe") == 0

COLONNES_MONTANT = [
    ('flux_financiers', c) for c in ('loyer_hc_appele', 'charges_appelees', 'total_appele',
                                     'total_encaisse_reel', 'solde_comptable')
] + [
    ('flux_paiements_details', 'montant_paye'), ('depenses', 'montant'),
    ('travaux', 'montant_ht'), ('travaux', 'montant_ttc'),
    ('biens', 'loyer_hc_base'), ('biens', 'charges_base'), ('biens', 'valeur_achat'),
    ('biens', 'taxe_fonciere'), ('biens', 'assurance_annuelle'),
    ('locataires', 'loyer_hc_bail'), ('locataires', 'charges_bail'), ('locataires', 'depot_garantie'),
    ('locataires', 'loyer_hc_indexe'), ('locataires', 'solde_report'),
    ('releve_bancaire', 'montant'), ('amortissements', 'valeur_origine'),
    ('historique_revisions', 'ancien_loyer'), ('historique_revisions', 'nouveau_loyer'),
    ('regularisations_charges', 'charges_appelees'), ('regularisations_charges', 'charges_reelles'),
    ('restitutions_dg', 'montant_restitue'), ('versements_gestionnaire', 'montant_net_recu'),
    ('contrats_fournisseurs', 'montant_annuel_cents'),
]

@pytest.mark.parametrize('table,colonne', COLONNES_MONTANT, ids=[f'{t}-{c}' for t, c in COLONNES_MONTANT])
def test_montants_en_centimes_entiers(base, table, colonne):

    types = {r[0] for r in base.execute(f"SELECT DISTINCT typeof({colonne}) FROM {table}")}
    assert types <= {'integer'}, (table, colonne, types)
    assert _un(base, f"SELECT COUNT(*) FROM {table}") > 0, (table, 'vide')

def test_un_flux_solde_est_integralement_paye_par_ses_paiements(base):
    ecarts = base.execute(
        """SELECT f.id_transaction FROM flux_financiers f
           WHERE f.statut_paiement IN ('Soldé','Trop-perçu','Partiel')
             AND f.total_encaisse_reel <>
                 (SELECT COALESCE(SUM(montant_paye),0) FROM flux_paiements_details d
                  WHERE d.id_transaction=f.id_transaction)""").fetchall()
    assert ecarts == []

    assert _un(base, "SELECT COUNT(*) FROM flux_financiers WHERE statut_paiement='Soldé' "
                     "AND total_encaisse_reel < total_appele") == 0
    assert _un(base, "SELECT COUNT(*) FROM flux_financiers WHERE statut_paiement='En attente' "
                     "AND total_encaisse_reel <> 0") == 0

def test_le_mois_courant_a_ses_loyers_appeles_et_aucun_flux_futur(base):
    assert _un(base, "SELECT MAX(mois_facturation) FROM flux_financiers") == MOIS_REF
    assert _un(base, "SELECT MIN(mois_facturation) FROM flux_financiers") == '2025-01'

    n_attendus = _un(base, "SELECT COUNT(*) FROM locataires l JOIN biens b ON b.id_bien=l.id_bien_affecte "
                           "WHERE l.statut_locataire='Actif' AND b.gestion_deleguee=0")
    assert _un(base, "SELECT COUNT(*) FROM flux_financiers WHERE mois_facturation=?", (MOIS_REF,)) == n_attendus

    assert _un(base, "SELECT COUNT(*) FROM flux_paiements_details WHERE date_paiement > ?",
               (DATE_REF.isoformat(),)) == 0

    assert _un(base, "SELECT COUNT(*) FROM flux_financiers f JOIN locataires l ON l.id_locataire=f.id_locataire "
                     "WHERE l.statut_locataire='Sorti' AND f.mois_facturation > substr(l.date_expiration_bail,1,7)") == 0

def test_impaye_ancien_retards_et_trop_percu(base):

    ancien = base.execute(
        "SELECT id_locataire, MIN(mois_facturation) m FROM flux_financiers "
        "WHERE statut_paiement='En attente' GROUP BY id_locataire HAVING m <= '2026-07'").fetchall()
    assert len(ancien) == 1

    retards = {r[0]: r[1] for r in base.execute(
        "SELECT id_locataire, COUNT(*) FROM flux_financiers "
        "WHERE statut_paiement='En attente' AND mois_facturation >= '2026-09' GROUP BY id_locataire")}
    assert sorted(set(retards.values())) == [1, 2] or {1, 2} <= set(retards.values())

    tp = base.execute("SELECT solde_comptable FROM flux_financiers WHERE statut_paiement='Trop-perçu'").fetchall()
    assert len(tp) >= 1 and all(r[0] < 0 for r in tp)

    assert _un(base, "SELECT COUNT(*) FROM flux_financiers WHERE statut_paiement='Partiel'") >= 1
    deux_fois = _un(base, "SELECT COUNT(*) FROM (SELECT id_transaction FROM flux_paiements_details "
                          "GROUP BY id_transaction HAVING COUNT(*) >= 2)")
    assert deux_fois >= 2

    solde = _un(base, "SELECT COUNT(*) FROM flux_financiers WHERE statut_paiement='Soldé'")
    total = _un(base, "SELECT COUNT(*) FROM flux_financiers")
    assert solde / total > 0.9

def test_la_dette_du_locataire_en_contentieux_est_celle_de_ses_flux(base):
    dette = _un(base, "SELECT SUM(loyer_hc_appele+charges_appelees-total_encaisse_reel) FROM flux_financiers "
                      "WHERE id_locataire='LOC-ORM-A3'")
    assert _un(base, "SELECT solde_report FROM locataires WHERE id_locataire='LOC-ORM-A3'") == dette
    ct = base.execute("SELECT montant_initial FROM contentieux WHERE id_locataire='LOC-ORM-A3'").fetchone()
    assert ct is not None and ct[0] == dette

def test_revisions_irl_et_ilc_appliquees_a_leur_date_anniversaire(base):
    revs = base.execute(
        "SELECT r.*, l.date_entree_bail FROM historique_revisions r "
        "JOIN locataires l ON l.id_locataire=r.id_locataire").fetchall()
    assert any(r['indice'] == 'IRL' for r in revs)

    assert not any(r['indice'] == 'ILC' for r in revs)
    annees = {r['date_revision'][:4] for r in revs}
    assert {'2025', '2026'} <= annees
    for r in revs:

        assert r['date_revision'][5:] == r['date_entree_bail'][5:], (r['id_locataire'], r['date_revision'])

        assert r['nouveau_loyer'] > r['ancien_loyer'] > 0
        assert r['variation_pct'] <= 3.5 + 1e-9

    for (loc,) in base.execute("SELECT DISTINCT id_locataire FROM historique_revisions"):
        dernier = _un(base, "SELECT nouveau_loyer FROM historique_revisions WHERE id_locataire=? "
                            "ORDER BY date_revision DESC, id_revision DESC LIMIT 1", (loc,))
        assert _un(base, "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire=?", (loc,)) == dernier

def test_une_revision_est_laissee_a_faire_et_le_dpe_g_la_bloque(base):

    assert _un(base, "SELECT COUNT(*) FROM historique_revisions WHERE id_locataire='LOC-RIV-A1' "
                     "AND date_revision >= '2026-01-01'") == 0

    assert _un(base, "SELECT COUNT(*) FROM historique_revisions WHERE id_locataire='LOC-ORM-A3'") == 0

def test_regularisations_une_faite_une_a_faire(base):
    faite = base.execute("SELECT id_reg, charges_reelles FROM regularisations_charges "
                         "WHERE annee=2025 AND statut='Régularisé'").fetchall()
    a_faire = base.execute("SELECT id_reg FROM regularisations_charges "
                           "WHERE annee=2025 AND statut='A régulariser'").fetchall()
    assert len(faite) >= 3 and len(a_faire) >= 1
    for r in faite:
        recup = _un(base, "SELECT COALESCE(SUM(quote_part_locataire),0) FROM regularisation_lignes "
                          "WHERE id_reg=? AND recuperable=1", (r['id_reg'],))
        assert recup == r['charges_reelles'], r['id_reg']

        assert _un(base, "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg=? AND recuperable=0",
                   (r['id_reg'],)) >= 1

    assert _un(base, "SELECT COUNT(*) FROM regularisations_charges r JOIN locataires l ON l.id_locataire = r.id_locataire "
                     "JOIN biens b ON b.id_bien = l.id_bien_affecte JOIN societes s ON s.id_societe = b.id_societe "
                     "WHERE s.assujetti_tva = 1") == 0

def test_depenses_fournisseurs_travaux_et_amortissements(base):
    cats = {r[0] for r in base.execute("SELECT DISTINCT categorie FROM depenses")}
    assert {'Taxe foncière', 'Assurance', 'Charges de copropriété', 'Travaux / Entretien',
            'Frais de gestion'} <= cats
    annees = {r[0] for r in base.execute("SELECT DISTINCT substr(date_depense,1,4) FROM depenses")}
    assert annees == {'2025', '2026'}
    assert _un(base, "SELECT COUNT(*) FROM depenses WHERE date_depense > ?", (DATE_REF.isoformat(),)) == 0

    noms = {r[0] for r in base.execute("SELECT famille FROM fournisseurs")}
    assert {'Assurance', 'Entretien', 'Autre'} <= noms
    assert _un(base, "SELECT COUNT(*) FROM fournisseurs f LEFT JOIN contrats_fournisseurs c "
                     "ON c.id_fournisseur=f.id_fournisseur WHERE c.id_contrat IS NULL") == 0

    types = {r[0] for r in base.execute("SELECT type_travaux FROM travaux WHERE id_bien='MAR-M1'")}
    assert len(types) == 2
    assert _un(base, "SELECT COUNT(*) FROM travaux WHERE id_bien='MAR-M1' AND amortissable=1") >= 1
    assert _un(base, "SELECT COUNT(*) FROM amortissements a JOIN biens b ON b.id_bien=a.id_bien "
                     "WHERE b.id_societe='P-MARCHETTI'") >= 2

def test_sorties_dont_une_restitution_partielle(base):
    rows = base.execute("SELECT depot_initial, montant_restitue FROM restitutions_dg").fetchall()
    assert len(rows) == 2
    assert sorted(r['montant_restitue'] < r['depot_initial'] for r in rows) == [False, True]
    assert all(r['montant_restitue'] > 0 for r in rows)

def test_gestion_deleguee_sans_flux_locataire_mais_avec_versements(base):
    assert _un(base, "SELECT COUNT(*) FROM flux_financiers WHERE id_locataire='LOC-RIV-A4'") == 0
    assert _un(base, "SELECT COUNT(*) FROM versements_gestionnaire WHERE id_bien='RIV-A4'") >= 12
    assert _un(base, "SELECT COUNT(*) FROM bien_gestionnaires") == 1

def test_alertes_naturelles_presentes(base):
    dans_60j = (DATE_REF + timedelta(days=60)).isoformat()

    assert _un(base, "SELECT COUNT(*) FROM locataires WHERE statut_locataire='Actif' "
                     "AND date_expiration_bail BETWEEN ? AND ?", (DATE_REF.isoformat(), dans_60j)) >= 1

    assert _un(base, "SELECT COUNT(*) FROM locataires WHERE statut_locataire='Actif' "
                     "AND assurance_attestation_ok=0 AND assurance_nom='' AND id_bien_affecte "
                     "IN (SELECT id_bien FROM biens WHERE type_lot<>'Parking')") >= 1

    assert _un(base, "SELECT COUNT(*) FROM locataires WHERE assurance_date_fin<>'' "
                     "AND assurance_date_fin < ?", (DATE_REF.isoformat(),)) >= 1

    assert _un(base, "SELECT COUNT(*) FROM documents WHERE type_document='diagnostic_dpe' "
                     "AND date_expiration BETWEEN ? AND ?", (DATE_REF.isoformat(), dans_60j)) >= 1

    assert _un(base, "SELECT COUNT(*) FROM contrats_fournisseurs WHERE date_echeance BETWEEN ? AND ?",
               (DATE_REF.isoformat(), (DATE_REF + timedelta(days=100)).isoformat())) >= 1

def test_donnees_fictives_aucune_coordonnee_reelle(base):
    mails = [r[0] for r in base.execute("SELECT email_contact FROM locataires")]
    assert mails and all(m.endswith('@exemple.test') for m in mails)
    mails_f = [r[0] for r in base.execute("SELECT email FROM fournisseurs")]
    assert all(m.endswith('@exemple.test') for m in mails_f)
    for (tel,) in base.execute("SELECT telephone FROM locataires"):
        assert tel.split(' ')[1] == '00', tel

def test_meme_jour_meme_base(gen, jeu, tmp_path):
    autre = tmp_path / 'autre.db'
    gen.generer(autre, aujourdhui=DATE_REF, journal=lambda *_: None)

    def empreinte(chemin):
        c = sqlite3.connect(str(chemin))
        out = {}
        requetes = {
            'flux': "SELECT * FROM flux_financiers ORDER BY id_transaction",
            'paiements': "SELECT id_transaction,date_paiement,montant_paye,mode_paiement "
                         "FROM flux_paiements_details ORDER BY id_transaction,date_paiement,montant_paye",
            'locataires': "SELECT * FROM locataires ORDER BY id_locataire",
            'depenses': "SELECT * FROM depenses ORDER BY id_depense",
            'revisions': "SELECT id_locataire,date_revision,ancien_loyer,nouveau_loyer FROM historique_revisions "
                         "ORDER BY id_locataire,date_revision",
            'fournisseurs': "SELECT * FROM fournisseurs ORDER BY id_fournisseur",
            'contrats': "SELECT * FROM contrats_fournisseurs ORDER BY id_contrat",
            'releve': "SELECT id_ligne,date_operation,libelle,montant,statut FROM releve_bancaire ORDER BY id_ligne",
        }
        for cle, sql in requetes.items():
            out[cle] = c.execute(sql).fetchall()
        c.close()
        return out

    a, b = empreinte(jeu[0]), empreinte(autre)
    for cle in a:
        assert a[cle] == b[cle], f'{cle} differe entre deux generations du meme jour'
        assert a[cle], f'{cle} vide'

def test_le_jeu_repond_comme_le_bailleur_aux_declarations_deja_faites(base):

    def lignes_reponse(reponse):
        return _un(base, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse' "
                         "AND instr(description, ?) > 0", (f'Réponse « {reponse} »',))

    assert lignes_reponse('pas_deposee') == 0
    assert lignes_reponse('plus_exacte') == 0

    assert lignes_reponse('deja_compte') > 0

    soldes = _un(base, "SELECT COUNT(*) FROM flux_financiers WHERE mois_facturation LIKE '2025-%' "
                       "AND statut_paiement = 'Soldé' AND total_appele > 0")
    assert soldes > 0
    sans_detail = base.execute(
        """SELECT f.id_transaction FROM flux_financiers f
           WHERE f.mois_facturation LIKE '2025-%' AND f.statut_paiement = 'Soldé' AND f.total_appele > 0
             AND NOT EXISTS (SELECT 1 FROM flux_paiements_details d WHERE d.id_transaction = f.id_transaction)"""
    ).fetchall()
    assert sans_detail == []

def test_le_generateur_marche_a_la_vraie_date_du_jour(gen, tmp_path):

    jour = date.today()
    chemin = tmp_path / 'jour.db'
    volumes = gen.generer(chemin, aujourdhui=jour, journal=lambda *_: None)
    assert chemin.exists()
    assert volumes['flux'] > 0
    assert volumes['paiements'] > 0
    c = sqlite3.connect(str(chemin))
    try:
        assert c.execute("SELECT COUNT(*) FROM flux_paiements_details WHERE date_paiement > ?",
                         (jour.isoformat(),)).fetchone()[0] == 0
    finally:
        c.close()

CAS_PRORATA_DEMO = [
    (date(2026, 12, 13), '10/31 jours', 17419, 1935),
    (date(2026, 12, 15), '8/31 jours', 13935, 1548),
    (date(2026, 12, 16), '7/31 jours', 12194, 1355),
]

def _chaines_perimees(chemin):
    """Documentation retirée de la version publique."""
    from db.loyers import flux_a_recaler  # noqa: PLC0415
    c = sqlite3.connect(str(chemin))
    c.row_factory = sqlite3.Row
    try:
        ids = [r[0] for r in c.execute("SELECT id_locataire FROM locataires ORDER BY id_locataire")]
        assert ids
        perimes = {i: flux_a_recaler(c, i) for i in ids}
        return {i: f for i, f in perimes.items() if f}
    finally:
        c.close()

def test_le_jeu_de_reference_a_toutes_ses_chaines_a_jour(jeu):
    assert _chaines_perimees(jeu[0]) == {}

@pytest.mark.parametrize('jour,jours,loyer,charges', CAS_PRORATA_DEMO, ids=[c[0].isoformat() for c in CAS_PRORATA_DEMO])
def test_le_premier_mois_au_prorata_est_juste_au_centime(gen, tmp_path, jour, jours, loyer, charges):
    chemin = tmp_path / 'prorata.db'
    gen.generer(chemin, aujourdhui=jour, journal=lambda *_: None)
    c = sqlite3.connect(str(chemin))
    c.row_factory = sqlite3.Row
    try:
        f = c.execute("SELECT * FROM flux_financiers WHERE id_transaction = 'Q-2025-01-LOC-MAR-M1'").fetchone()
    finally:
        c.close()
    assert f is not None
    assert jours in f['notes_paiement'], f['notes_paiement']
    assert (f['loyer_hc_appele'], f['charges_appelees']) == (loyer, charges)
    assert f['total_appele'] == loyer + charges + f['report_mois_precedent']

    assert f['total_encaisse_reel'] == f['total_appele']
    assert f['statut_paiement'] == 'Soldé'
    assert _chaines_perimees(chemin) == {}

REFUS_BASE_DU_LOGICIEL = 'base reelle du logiciel'
REFUS_BASE_DU_DOSSIER_VALIDE = "celui d'une base du dossier"

@pytest.mark.parametrize('dossier', ['données', 'donnees'])
def test_refuse_la_base_reelle(gen, dossier, tmp_path):
    """Documentation retirée de la version publique."""
    chemin = (tmp_path / 'Gestion locative (principal)'
              / 'Application_Gestion_Locative' / dossier / 'gestion.db')

    with pytest.raises(gen.RefusCheminReel, match=REFUS_BASE_DU_DOSSIER_VALIDE):
        gen.verifier_chemin_cible(chemin)
    with pytest.raises(gen.RefusCheminReel, match=REFUS_BASE_DU_DOSSIER_VALIDE):
        gen.verifier_chemin_cible(chemin, remplacer=True)

def test_refuse_la_base_de_sa_propre_arborescence(gen):
    app_dir = Path(gen.APP_DIR)
    for dossier in ('données', 'donnees'):
        cible = app_dir / dossier / 'gestion.db'
        avant = cible.exists()
        with pytest.raises(gen.RefusCheminReel):
            gen.generer(cible, aujourdhui=DATE_REF, remplacer=True, journal=lambda *_: None)
        assert cible.exists() == avant

def test_refuse_un_fichier_existant_sauf_remplacer(gen, tmp_path):
    cible = tmp_path / 'deja.db'
    cible.write_bytes(b'contenu a ne pas ecraser')
    with pytest.raises(gen.RefusCheminReel, match='existe deja'):
        gen.verifier_chemin_cible(cible)
    assert cible.read_bytes() == b'contenu a ne pas ecraser'
    assert gen.verifier_chemin_cible(cible, remplacer=True) == cible.resolve()

def test_refuse_un_depot_git_et_un_dossier_de_sauvegardes(gen, tmp_path):
    depot = tmp_path / 'depot'
    (depot / '.git').mkdir(parents=True)
    with pytest.raises(gen.RefusCheminReel, match='depot git'):
        gen.verifier_chemin_cible(depot / 'x.db', remplacer=True)
    sauv = tmp_path / 'Sauvegardes gestion locative'
    sauv.mkdir()
    with pytest.raises(gen.RefusCheminReel, match='sauvegardes'):
        gen.verifier_chemin_cible(sauv / 'x.db', remplacer=True)

def test_installation_dans_l_application_exige_le_marqueur_demo(gen, tmp_path):
    base = tmp_path / 'b.db'
    base.write_bytes(b'x')
    marqueur = Path(gen.RACINE) / 'EST_UN_DOSSIER_DEMO.txt'
    assert not marqueur.exists()
    with pytest.raises(gen.RefusCheminReel, match='marqueur'):
        gen.installer_dans_application_demo(base)

def test_les_sauvegardes_de_la_demo_restent_dans_le_dossier_demo(gen, jeu, monkeypatch):
    import database
    from db import core
    from db.backup import (PARAM_CLE_DESTINATION_BACKUP, destination_backup_defaut,
                           resoudre_destination_backup)
    chemin = str(jeu[0])
    c = sqlite3.connect(chemin)
    param = c.execute("SELECT valeur FROM parametres WHERE cle=?", (PARAM_CLE_DESTINATION_BACKUP,)).fetchone()
    c.close()
    assert param and param[0], "la base demo doit fixer backup_destination"
    assert Path(param[0]).resolve() == Path(gen.DOSSIER_SAUVEGARDES_DEMO).resolve()

    assert Path(param[0]).resolve().parent == Path(gen.RACINE).resolve()
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    effectif = resoudre_destination_backup()
    assert Path(effectif).resolve() == Path(param[0]).resolve()

    derive = destination_backup_defaut()
    assert os.path.basename(derive) == 'Sauvegardes gestion locative'
    assert Path(effectif).resolve() != Path(derive).resolve()
    assert 'sauvegardes gestion locative' not in str(effectif).lower()

def test_port_configurable_defaut_5000(monkeypatch):
    import app as app_module
    monkeypatch.delenv('GESTION_LOCATIVE_PORT', raising=False)
    assert app_module._get_flask_run_port() == 5000
    monkeypatch.setenv('GESTION_LOCATIVE_PORT', '5050')
    assert app_module._get_flask_run_port() == 5050
    monkeypatch.setenv('GESTION_LOCATIVE_PORT', '')
    assert app_module._get_flask_run_port() == 5000
    for invalide in ('abc', '80', '70000', '50 50'):
        monkeypatch.setenv('GESTION_LOCATIVE_PORT', invalide)
        with pytest.raises(RuntimeError, match='GESTION_LOCATIVE_PORT'):
            app_module._get_flask_run_port()

def test_bandeau_demo_present_avec_la_variable(app_test, monkeypatch):
    monkeypatch.setenv('GESTION_LOCATIVE_DEMO', '1')
    page = app_test.get('/aujourdhui', follow_redirects=True)
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert BANDEAU in html
    assert 'class="bandeau-demo"' in html

def test_bandeau_demo_absent_sans_la_variable(app_test, monkeypatch):
    monkeypatch.delenv('GESTION_LOCATIVE_DEMO', raising=False)
    page = app_test.get('/aujourdhui', follow_redirects=True)
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'bandeau-demo' not in html
    assert 'DÉMONSTRATION' not in html

@pytest.mark.parametrize('valeur', ['0', '', 'oui', 'true'])
def test_bandeau_demo_absent_pour_toute_autre_valeur(app_test, monkeypatch, valeur):

    monkeypatch.setenv('GESTION_LOCATIVE_DEMO', valeur)
    html = app_test.get('/aujourdhui', follow_redirects=True).get_data(as_text=True)
    assert 'bandeau-demo' not in html

def test_le_bandeau_figure_dans_le_gabarit_commun():
    base_html = (_RACINE / 'Application_Gestion_Locative' / 'templates' / 'base.html').read_text(encoding='utf-8')
    assert 'mode_demo' in base_html and BANDEAU in base_html
