"""Documentation retirée de la version publique."""
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date

import pytest

from services.refus_metier import RefusMetier

AUJOURDHUI = date(2025, 12, 1)

class _Curseur:
    def __init__(self, ligne=None, lignes=()):
        self._ligne = ligne
        self._lignes = list(lignes)

    def fetchone(self):
        return self._ligne

    def fetchall(self):
        return self._lignes

def _doit_refuser(appel, fragment, classe=RefusMetier):
    """Documentation retirée de la version publique."""
    with pytest.raises(RefusMetier) as info:
        appel()
    exc = info.value
    assert isinstance(exc, ValueError) and isinstance(exc, classe)
    assert fragment in exc.message_utilisateur, exc.message_utilisateur
    assert exc.message_utilisateur == str(exc)

class _ConnexionIRL:
    def __init__(self, loc, contrat, series, dernier=None):
        self.loc, self.contrat, self.series, self.dernier = loc, contrat, series, dernier

    def execute(self, sql, params=()):
        if 'FROM locataires l LEFT JOIN biens' in sql:
            return _Curseur(self.loc)
        if 'FROM contrats_revision_irl' in sql:
            return _Curseur(self.contrat)
        if 'MAX(date_revision)' in sql:
            return _Curseur((self.dernier,))
        if 'FROM series_irl_verifiees' in sql:
            return _Curseur(self.series.get(params[2]))
        if 'FROM flux_financiers' in sql:
            return _Curseur(lignes=())
        raise AssertionError(f'requête inattendue : {sql[:60]}')

def _loc(**surcharge):
    return {'statut_locataire': 'Actif', 'regime_location': 'Vide', 'indice_revision': 'IRL', 'dpe_classe': 'D',
            'date_entree_bail': '2020-01-01', 'date_dernier_renouvellement': '', 'date_expiration_bail': '',
            'periodicite_revision': 'Annuelle', 'trimestre_irl_ref': 'T2-2024', 'date_derniere_revision': '',
            'loyer_hc_indexe': 0, 'loyer_hc_bail': 50000, 'zone_tendue': 0, 'loyer_reference': 0,
            'loyer_reference_majore': 0, 'complement_loyer': 0, **surcharge}

def _contrat(**surcharge):
    return {'clause': 1, 'territoire': 'continental', 'trimestre': 'T2', 'source_contrat': 'Bail fictif',
            'premiere_echeance': '2025-07-01', 'date_demande': '2025-07-15', 'source_notification': 'Lettre fictive',
            'date_contrat_regime': '2020-01-01', 'premiere_annee_indice': 2025, **surcharge}

def _series():
    return {2024: {'valeur': '140.00', 'verifie': 1, 'source': 'https://www.insee.fr/a', 'publie_le': '2025-01-15'},
            2025: {'valeur': '143.00', 'verifie': 1, 'source': 'https://www.insee.fr/b', 'publie_le': '2025-04-15'}}

def _calcul(loc=None, contrat='defaut', series=None, dernier=None, today=AUJOURDHUI):
    from db.revision_irl import calculer_revision
    contrat = _contrat() if contrat == 'defaut' else contrat
    connexion = _ConnexionIRL(loc or _loc(), contrat, series or _series(), dernier)
    return lambda: calculer_revision(connexion, 'LOC-FICTIF', today)

def _mobilite_texte():
    from db.deduction_loi import MESSAGE_REVISION_MOBILITE
    return MESSAGE_REVISION_MOBILITE

def _cas_calculer_revision():
    return [
        ('l206_locataire_inactif', _calcul(_loc(statut_locataire='Sorti')), 'locataire actif introuvable'),
        ('l209_mobilite', _calcul(_loc(regime_location='Mobilité')), _mobilite_texte()),
        ('l211_regime_hors_habitation', _calcul(_loc(regime_location='Commercial 3-6-9')), 'régime hors habitation IRL'),
        ('l213_indice_discordant', _calcul(_loc(indice_revision='ILC')), 'indice du bien discordant'),
        ('l216_references_absentes', _calcul(contrat=None), 'clause et références contractuelles IRL à compléter'),
        ('l219_clause_absente', _calcul(contrat=_contrat(clause=0)), 'clause de révision absente ou inconnue'),
        ('l221_territoire_inconnu', _calcul(contrat=_contrat(territoire='zzz')), 'territoire inconnu'),
        ('l223_trimestre_absent', _calcul(contrat=_contrat(trimestre='T9')), 'trimestre contractuel ou référence du bail'),
        ('l175_premiere_echeance_illisible', _calcul(contrat=_contrat(premiere_echeance='x')),
         'première échéance contractuelle absent ou invalide'),
        ('l175_demande_illisible', _calcul(contrat=_contrat(date_demande='x')), 'date de demande effective absent ou invalide'),
        ('l227_notification_absente', _calcul(contrat=_contrat(source_notification='')),
         'référence du justificatif de notification absente'),
        ('l231_dates_incoherentes', _calcul(contrat=_contrat(date_demande='2026-01-01')),
         'dates du contrat, échéance ou demande incohérentes'),
        ('l243_renouvellement_avant_entree', _calcul(_loc(date_dernier_renouvellement='2019-01-01')),
         'date de renouvellement connue'),
        ('l248_qualification_perimee', _calcul(_loc(date_dernier_renouvellement='2022-01-01')),
         'qualification IRL périmée'),
        ('l251_periodicite', _calcul(_loc(periodicite_revision='Mensuelle')), 'doit être annuelle'),
        ('l254_annee_indice', _calcul(contrat=_contrat(premiere_annee_indice=2010)), 'de la première échéance incohérente'),
        ('l259_echeance_ancienne', _calcul(today=date(2026, 8, 1)), 'Saisie historique à vérifier'),
        ('l263_revision_deja_enregistree', _calcul(dernier='2025-07-15'), 'déjà été enregistrée pour cette échéance'),
        ('l268_trimestre_fiche', _calcul(_loc(trimestre_irl_ref='T1-2024')), 'trimestre de la fiche discordant avec le bail'),
        ('l275_indice_manquant', _calcul(series={2025: _series()[2025]}), 'manquant ou non vérifié'),
        ('l279_indice_non_publie',
         _calcul(series={2024: _series()[2024], 2025: dict(_series()[2025], publie_le='2026-01-01')}),
         'indice non publié à la date de demande'),
        ('l284_loyer_nul', _calcul(_loc(loyer_hc_indexe=0, loyer_hc_bail=0)), 'loyer ou indices non positifs'),
        ('l300_dpe_inconnu', _calcul(_loc(dpe_classe='Z')), 'classe DPE inconnue'),
    ]

_CAS_CALCUL = _cas_calculer_revision()

@pytest.mark.parametrize('identifiant,appel,fragment', _CAS_CALCUL, ids=[c[0] for c in _CAS_CALCUL])
def test_calculer_revision_chaque_refus_est_un_refus_metier(identifiant, appel, fragment):
    """Documentation retirée de la version publique."""
    _doit_refuser(appel, fragment)

@pytest.mark.parametrize('identifiant,appel,fragment', [
    ('l303_gel_apres_la_loi', _calcul(_loc(dpe_classe='F'), _contrat(date_contrat_regime='2023-01-01')),
     'DPE F dans le champ du gel'),
    ('l306_gel_bail_expire', _calcul(_loc(dpe_classe='F', date_expiration_bail='2024-01-01')),
     'DPE F et le bail a expiré le 2024-01-01'),
], ids=['l303', 'l306'])
def test_calculer_revision_le_gel_dpe_est_un_refus_metier_de_sa_classe(identifiant, appel, fragment):
    """Documentation retirée de la version publique."""
    from db.revision_irl import RefusGelDpe
    _doit_refuser(appel, fragment, classe=RefusGelDpe)

def test_calculer_revision_le_cas_nominal_ne_leve_aucun_refus():
    """Documentation retirée de la version publique."""
    try:
        resultat = _calcul()()
    except RefusMetier as exc:                                            # pragma: no cover - montage à corriger
        pytest.fail(f'montage nominal refusé : {exc.message_utilisateur}')
    assert resultat['nouveau_loyer'] > 0

def _dates(entree='', ancien_renouv='', ancienne_exp='', nouveau_renouv='', nouvelle_exp=''):
    from db.revision_irl import valider_dates_bail
    return lambda: valider_dates_bail(entree, ancien_renouv, ancienne_exp, nouveau_renouv, nouvelle_exp, AUJOURDHUI)

@pytest.mark.parametrize('identifiant,appel,fragment', [
    ('l140_renouvellement_illisible', _dates(nouveau_renouv='pas-une-date'), 'Dernière reconduction ou dernier renouvellement'),
    ('l143_renouvellement_avant_entree', _dates(entree='2020-01-01', nouveau_renouv='2019-01-01'), 'précède l’entrée'),
    ('l146_renouvellement_futur', _dates(nouveau_renouv='2030-01-01'), 'est postérieur à aujourd’hui'),
    ('l150_expiration_videe', _dates(ancienne_exp='2026-01-01'), 'ne peut pas être vidée ici'),
    ('l153_expiration_illisible', _dates(nouvelle_exp='pas-une-date'), 'Date d’expiration du bail'),
    ('l155_expiration_avant_entree', _dates(entree='2020-01-01', nouvelle_exp='2019-06-01'), 'doit suivre l’entrée'),
    ('l160_expiration_avant_renouvellement', _dates(nouveau_renouv='2024-01-01', nouvelle_exp='2023-01-01'),
     'doit suivre « Dernière reconduction'),
    ('c3_expiration_avec_suffixe', _dates(nouvelle_exp='2027-01-15xyz'), 'Date d’expiration du bail'),
    ('c3_expiration_avec_heure', _dates(nouvelle_exp='2027-01-15T00:00'), 'Date d’expiration du bail'),
    ('c3_renouvellement_avec_suffixe', _dates(nouveau_renouv='2024-01-15xyz'), 'Dernière reconduction ou dernier renouvellement'),

    ('r1_expiration_compacte', _dates(nouvelle_exp='20270115'), 'Date d’expiration du bail'),
    ('r1_expiration_semaine_iso', _dates(nouvelle_exp='2027-W03-5'), 'Date d’expiration du bail'),
    ('r1_renouvellement_compact', _dates(nouveau_renouv='20240115'), 'Dernière reconduction ou dernier renouvellement'),
])
def test_valider_dates_bail_chaque_refus_est_un_refus_metier(identifiant, appel, fragment):
    """Documentation retirée de la version publique."""
    _doit_refuser(appel, fragment)

def test_valider_dates_bail_une_date_complete_est_acceptee():
    """Documentation retirée de la version publique."""
    _dates(entree='2020-01-01', nouveau_renouv='2024-01-15', nouvelle_exp='2027-01-15')()

class _ConnexionRevision:
    def __init__(self, loc=None, precedente=None, dernier=None):
        self.loc, self.precedente, self.dernier = loc, precedente, dernier

    def execute(self, sql, params=()):
        if 'FROM soumissions_revision WHERE' in sql:
            return _Curseur(self.precedente)
        if 'FROM locataires l LEFT JOIN biens' in sql:
            return _Curseur(self.loc)
        if 'MAX(date_revision)' in sql:
            return _Curseur((self.dernier,))
        return _Curseur()

def _atomique(monkeypatch, connexion, nouveau=45000, indice='MANUEL', jour='2026-12-01', soumission=None):
    import routes.locatif.revisions as revisions

    @contextmanager
    def _contexte(**kwargs):
        yield connexion

    monkeypatch.setattr(revisions, 'get_db_context', _contexte)
    valeurs = ('LOC-FICTIF', jour, 0, nouveau, 0.0, indice, '', 0, '', 0, 0, 0)
    return lambda: revisions._enregistrer_revision_atomique(valeurs, soumission=soumission)

def _ligne(**surcharge):
    return {'loyer_hc_indexe': 50000, 'loyer_hc_bail': 50000, 'dpe_classe': 'D', 'regime_location': 'Vide', **surcharge}

def test_atomique_soumission_deja_enregistree_avec_d_autres_donnees(monkeypatch):
    """Documentation retirée de la version publique."""
    from routes.locatif.revisions import RefusSoumissionRevision
    connexion = _ConnexionRevision(precedente={'contenu': 'autre contenu', 'id_revision': 1})
    _doit_refuser(_atomique(monkeypatch, connexion, soumission='a' * 32), 'déjà enregistrée avec d’autres données',
                  classe=RefusSoumissionRevision)

def test_atomique_bail_commercial(monkeypatch):
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import MOTIF_REFUS_REVISION, RefusRevisionCommerciale
    connexion = _ConnexionRevision(loc=_ligne(regime_location='Commercial 3-6-9'))
    _doit_refuser(_atomique(monkeypatch, connexion), MOTIF_REFUS_REVISION, classe=RefusRevisionCommerciale)

def test_atomique_bail_mobilite(monkeypatch):
    """Documentation retirée de la version publique."""
    connexion = _ConnexionRevision(loc=_ligne(regime_location='Mobilité'))
    _doit_refuser(_atomique(monkeypatch, connexion), _mobilite_texte())

def test_atomique_gel_dpe(monkeypatch):
    """Documentation retirée de la version publique."""
    from db.loyers import DPE_GEL_TEXTE
    connexion = _ConnexionRevision(loc=_ligne(dpe_classe='F'))
    _doit_refuser(_atomique(monkeypatch, connexion, nouveau=60000), f'Révision à la hausse refusée : DPE F. {DPE_GEL_TEXTE}')

def test_atomique_revision_non_manuelle_hors_apercu(monkeypatch):
    """Documentation retirée de la version publique."""
    connexion = _ConnexionRevision(loc=_ligne())
    _doit_refuser(_atomique(monkeypatch, connexion, nouveau=55000, indice='IRL'), 'utilisez l’aperçu IRL habitation')

def test_atomique_revision_deja_existante(monkeypatch):
    """Documentation retirée de la version publique."""
    connexion = _ConnexionRevision(loc=_ligne(), dernier='2026-12-02')
    _doit_refuser(_atomique(monkeypatch, connexion), 'Une révision existe déjà à cette date ou à une date ultérieure.')

class _ConnexionIC:
    def __init__(self, integrite=False):
        self.integrite = integrite

    def execute(self, sql, params=()):
        if self.integrite and 'INSERT INTO series_ilc_verifiees' in sql:
            raise sqlite3.IntegrityError('UNIQUE constraint failed: détail interne fictif')
        return _Curseur()

def _indice(integrite=False, **surcharge):
    from db import indexation_commerciale as ic
    formulaire = {'verifie': '1', 'indice': 'ILC', 'trimestre': 'T1', 'annee': '2020', 'valeur': '130.5',
                  'publie_le': '2020-09-01', 'source': 'https://www.insee.fr/fr/fictif', **surcharge}
    return lambda: ic.enregistrer_indice_verifie(_ConnexionIC(integrite), formulaire, '', date(2026, 12, 1))

@pytest.mark.parametrize('identifiant,appel,fragment', [
    ('l204_verification_absente', _indice(verifie=''), 'confirmez que vous avez vérifié'),
    ('l208_indice_hors_liste', _indice(indice='XXX'), 'choisissez ILC, ILAT ou ICC'),
    ('l210_trimestre_hors_liste', _indice(trimestre='T9'), 'choisissez le trimestre (T1 à T4)'),
    ('l214_annee_illisible', _indice(annee='abc'), 'année illisible'),
    ('l216_annee_hors_bornes', _indice(annee='1999'), 'l\'année doit être comprise entre 2000 et 2026'),
    ('l220_valeur_illisible', _indice(valeur='abc'), 'Valeur : valeur illisible'),
    ('l224_publication_illisible', _indice(publie_le='pas-une-date'), 'la date de publication INSEE est obligatoire'),
    ('l226_publication_future', _indice(publie_le='2027-01-01'), 'ne peut pas être future'),
    ('l228_publication_avant_fin_trimestre', _indice(publie_le='2020-03-01'), 'après la fin de son trimestre'),
    ('l232_lien_hors_insee', _indice(source='https://example.org/x'), 'le lien de la publication INSEE'),
    ('l232_lien_a_crochets', _indice(source='https://[www.insee.fr'), 'le lien de la publication INSEE'),
    ('r4_lien_http', _indice(source='http://www.insee.fr/fr/fictif'), 'le lien de la publication INSEE'),
    ('l238_indice_deja_verifie', _indice(integrite=True), 'est déjà vérifié'),
])
def test_indice_commercial_chaque_refus_est_un_indice_refuse(identifiant, appel, fragment):
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import IndiceRefuse
    _doit_refuser(appel, fragment, classe=IndiceRefuse)

def _references(**surcharge):
    from db import indexation_commerciale as ic
    formulaire = {'type_indexation': 'echelle_mobile', 'indice': 'ILC', 'trimestre': 'T1', 'base_trimestre': 'T1',
                  'base_annee': '2020', 'base_valeur': '100', 'jour_indexation': '15', 'mois_indexation': '3',
                  'de_plein_droit': 'oui', 'unite_loyer': 'mois', 'loyer_base': '1000', 'plafond_contractuel_pct': '',
                  'reference_bail': '', **surcharge}
    return lambda: ic.valider_references(formulaire, date(2026, 12, 1))

@pytest.mark.parametrize('identifiant,appel,fragment', [
    ('type_hors_liste', _references(type_indexation='zzz'), 'Type d\'indexation : choisissez dans la liste'),
    ('indice_hors_liste', _references(indice='XXX'), 'Indice : choisissez ILC, ILAT ou ICC'),
    ('trimestre_hors_liste', _references(trimestre='T9'), 'Trimestre de l\'indice : choisissez T1 à T4'),
    ('base_trimestre_hors_liste', _references(base_trimestre='T9'), 'Indice de base : choisissez son trimestre'),
    ('base_annee_illisible', _references(base_annee='abc'), 'Indice de base : année illisible'),
    ('base_annee_hors_bornes', _references(base_annee='1980'), 'comprise entre 1990 et 2026'),
    ('base_valeur_illisible', _references(base_valeur='abc'), 'Indice de base : valeur illisible'),
    ('jour_mois_illisibles', _references(jour_indexation='x'), 'choisissez le jour et le mois'),
    ('vingt_neuf_fevrier', _references(jour_indexation='29', mois_indexation='2'), 'le 29/02 n\'existe pas chaque année'),
    ('date_inexistante', _references(jour_indexation='31', mois_indexation='2'), 'n\'est pas une date valide'),
    ('r1_mois_demesure', _references(mois_indexation='99999999999'), 'n\'est pas une date valide'),
    ('r1_jour_demesure', _references(jour_indexation='99999999999'), 'n\'est pas une date valide'),
    ('de_plein_droit_absent', _references(de_plein_droit=''), 'De plein droit : choisissez oui ou non'),
    ('unite_hors_liste', _references(unite_loyer='zzz'), 'Unité du loyer de base'),
    ('loyer_illisible', _references(loyer_base='douze'),
     'Loyer de base HT : saisissez un montant positif (exemple : 1 250,00).'),
    ('loyer_nul', _references(loyer_base='0'), 'Loyer de base HT : saisissez un montant positif'),
    ('loyer_trois_decimales', _references(loyer_base='12,345'), 'Loyer de base HT : deux chiffres au plus après la virgule.'),
    ('loyer_exposant_illisible', _references(loyer_base='1e300'),
     'Loyer de base HT : saisissez un montant positif (exemple : 1 250,00).'),
    ('r1_loyer_trop_grand', _references(loyer_base='99999999999'), 'Loyer de base HT : montant trop grand.'),
    ('plafond_illisible', _references(plafond_contractuel_pct='abc'), 'Plafond contractuel de hausse : valeur illisible'),
    ('plafond_trop_grand', _references(plafond_contractuel_pct='101'), 'un pourcentage de 100 au plus'),
    ('reference_trop_longue', _references(reference_bail='x' * 501), 'Référence du bail : 500 caractères au plus'),
])
def test_references_commerciales_chaque_refus_est_une_references_invalides(identifiant, appel, fragment):
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import ReferencesInvalides
    _doit_refuser(appel, fragment, classe=ReferencesInvalides)

@pytest.mark.parametrize('loyer,centimes', [('12,50', 1250), ('1 200', 120000), ('1 234,56', 123456), ('1.234,56', 123456)])
def test_references_commerciales_le_loyer_lit_les_formes_francaises(loyer, centimes):
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import lire_montant_euros
    assert lire_montant_euros(loyer, 'Loyer de base HT') == centimes

    assert _references(loyer_base=loyer)()['loyer_base'] == centimes

def _pme(**surcharge):
    from db import indexation_commerciale as ic
    statut = sorted(ic.STATUTS_PME)[0]
    formulaire = {'pme_statut__2026-01-01': statut, **surcharge}
    return lambda: ic.enregistrer_pme(_ConnexionIC(), 'LOC-FICTIF', [{'date': '2026-01-01'}], formulaire)

@pytest.mark.parametrize('identifiant,appel,fragment', [
    ('pme_statut_hors_liste', _pme(**{'pme_statut__2026-01-01': 'zzz'}), 'Statut PME : choisissez'),
    ('pme_piece_hors_dossier', _pme(**{'pme_piece__2026-01-01': 'DOC-FICTIF'}), 'Pièce du statut PME'),
    ('pme_note_trop_longue', _pme(**{'pme_note__2026-01-01': 'x' * 501}), 'Note du statut PME : 500 caractères au plus'),
])
def test_pme_chaque_refus_est_une_references_invalides(identifiant, appel, fragment):
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import ReferencesInvalides
    _doit_refuser(appel, fragment, classe=ReferencesInvalides)

def test_decimal_exact_la_branche_invalidoperation_est_inatteignable():
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    nd = [chr(i) for i in range(0x110000) if unicodedata.category(chr(i)) == 'Nd']
    assert len(nd) > 400
    refuses = []
    for chiffre in nd:
        try:
            ic._decimal_exact(chiffre + '1', 'Nom fictif')
        except RefusMetier:
            refuses.append(f'U+{ord(chiffre):04X}')
    assert refuses == []

@pytest.mark.parametrize('saisie', ['130 5', '1 305,5', '1 305.5'])
def test_decimal_exact_lit_les_espaces_comme_les_montants(saisie):
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    assert ic._decimal_exact(saisie, 'Nom fictif') == ic.Decimal(saisie.replace(' ', '').replace(' ', '')
                                                                  .replace(' ', '').replace(',', '.'))

def _page(reponse):
    import html
    return html.unescape(reponse.get_data(as_text=True))

def test_indices_commerciaux_un_refus_garde_son_texte_a_l_ecran(app_test):
    """Documentation retirée de la version publique."""
    reponse = app_test.post('/indices-commerciaux/verifie', data={'indice': 'ILC'})
    assert reponse.status_code == 200
    assert 'Indice refusé : confirmez que vous avez vérifié la valeur et la publication auprès de l\'INSEE.' in _page(reponse)

def test_indices_commerciaux_une_adresse_a_crochets_est_un_refus_nomme(app_test):
    """Documentation retirée de la version publique."""
    donnees = {'verifie': '1', 'indice': 'ILC', 'trimestre': 'T1', 'annee': '2020', 'valeur': '130.5',
               'publie_le': '2020-09-01', 'source': 'https://[www.insee.fr'}
    reponse = app_test.post('/indices-commerciaux/verifie', data=donnees)
    assert reponse.status_code == 200
    page = _page(reponse)
    assert 'le lien de la publication INSEE' in page
    assert 'Une erreur interne est survenue' not in page

def _irl(**surcharge):
    from routes.locatif.revisions import _enregistrer_indice_verifie
    formulaire = {'territoire': 'continental', 'trimestre': 'T1', 'annee': '2020', 'valeur': '140,5',
                  'publie_le': '2020-09-01', 'source': 'https://www.insee.fr/fr/fictif', 'verifie': '0', **surcharge}
    return lambda: _enregistrer_indice_verifie(formulaire)

@pytest.mark.parametrize('identifiant,appel,fragment', [
    ('irl_annee_illisible', _irl(annee='abc'), 'Indice refusé : année illisible.'),
    ('irl_annee_hors_bornes', _irl(annee='1999'), 'l\'année doit être comprise entre 2000 et'),
    ('irl_annee_gigantesque', _irl(annee='9' * 5000), 'Indice refusé : année illisible.'),
    ('irl_valeur_illisible', _irl(valeur='douze'), 'Indice refusé : Valeur : valeur illisible.'),
    ('irl_valeur_exposant', _irl(valeur='1e2'), 'Indice refusé : Valeur : valeur illisible.'),
    ('irl_valeur_trois_decimales', _irl(valeur='1.234'), 'au plus 2 décimales'),
    ('irl_publication_illisible', _irl(publie_le='x'), 'la date de publication INSEE est obligatoire'),
    ('irl_lien_a_crochets', _irl(source='https://[www.insee.fr'), 'le lien de la publication INSEE'),
    ('irl_lien_hors_insee', _irl(source='https://example.org/x'), 'le lien de la publication INSEE'),
    ('r4_irl_lien_http', _irl(source='http://www.insee.fr/fr/fictif'), 'le lien de la publication INSEE'),
    ('irl_verification_absente', _irl(), 'complétez territoire, publication et vérification INSEE'),
])
def test_indice_irl_chaque_saisie_a_son_refus_nomme(identifiant, appel, fragment):
    """Documentation retirée de la version publique."""
    _doit_refuser(appel, fragment)

def test_indice_irl_la_valeur_avec_espace_est_lue_comme_l_ilc():
    """Documentation retirée de la version publique."""
    _doit_refuser(_irl(valeur='1 200'), 'complétez territoire, publication et vérification INSEE')

def _poster_manuelle(app_test, monkeypatch, **donnees):
    import db.revision_irl
    import routes.locatif.revisions as revisions
    appels = []

    def _ecrire(valeurs, soumission=None):
        appels.append(valeurs)
        return revisions._ResultatRevision((45000, valeurs[3], 0.0))

    monkeypatch.setattr(revisions, 'get_locataires', lambda *a, **k: [])
    monkeypatch.setattr(revisions, 'get_indices_irl', lambda *a, **k: [])
    monkeypatch.setattr(db.revision_irl, 'indices_pour_saisie_manuelle', lambda *a, **k: [])
    monkeypatch.setattr(revisions, '_bail_commercial', lambda *a: False)
    monkeypatch.setattr(revisions, '_bail_mobilite', lambda *a: False)
    monkeypatch.setattr(revisions, 'fetchone', lambda *a, **k: {'id_revision': 1, 'dpe_classe': 'D', 'regime_location': 'Vide',
                                                                'dr': None})
    monkeypatch.setattr(revisions, 'render_operations', lambda *a, **k: 'page')
    monkeypatch.setattr(revisions, '_enregistrer_revision_atomique', _ecrire)
    formulaire = {'id_locataire': 'LA', 'nouveau_loyer': '450,00', 'date_revision': '2026-12-01',
                  'soumission_revision': 'a' * 32, **donnees}
    app_test.post('/revision/manuelle', data=formulaire)
    return appels

def _annonces(app):
    with app.session_transaction() as session:
        return [texte for _, texte in session.get('_flashes', [])]

def test_revision_manuelle_un_loyer_illisible_nomme_son_champ(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    appels = _poster_manuelle(app_test, monkeypatch, nouveau_loyer='douze')
    annonces = _annonces(app_test)
    assert appels == []
    assert any(a.startswith('Nouveau loyer') for a in annonces), annonces
    assert not any('supérieur à zéro' in a for a in annonces), annonces

@pytest.mark.parametrize('saisie,centimes', [('12,50', 1250), ('1 200', 120000), ('450.00', 45000)])
def test_revision_manuelle_un_loyer_lisible_est_ecrit_en_centimes(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    appels = _poster_manuelle(app_test, monkeypatch, nouveau_loyer=saisie)
    assert [valeurs[3] for valeurs in appels] == [centimes]

def test_revision_manuelle_un_loyer_nul_garde_son_refus(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    appels = _poster_manuelle(app_test, monkeypatch, nouveau_loyer='0')
    assert appels == []
    assert 'Le nouveau loyer doit être supérieur à zéro.' in _annonces(app_test)

@pytest.mark.parametrize('saisie,texte', [
    ('12,345', 'Nouveau loyer : deux chiffres au plus après la virgule.'),
    ('1e300', 'Nouveau loyer : saisissez un montant positif (exemple : 1 250,00).'),
    ('-5', 'Nouveau loyer : saisissez un montant positif (exemple : 1 250,00).'),
    ('99999999999', 'Nouveau loyer : montant trop grand.'),
])
def test_revision_manuelle_un_loyer_hors_forme_est_refuse_par_son_champ(app_test, monkeypatch, saisie, texte):
    """Documentation retirée de la version publique."""
    appels = _poster_manuelle(app_test, monkeypatch, nouveau_loyer=saisie)
    assert appels == []
    assert texte in _annonces(app_test)

@pytest.mark.parametrize('jour', ['20261201', '2026-W49-2'])
def test_revision_manuelle_une_date_non_canonique_est_refusee(app_test, monkeypatch, jour):
    """Documentation retirée de la version publique."""
    appels = _poster_manuelle(app_test, monkeypatch, date_revision=jour)
    assert appels == []
    assert 'Date de la révision : saisissez une date valide (AAAA-MM-JJ).' in _annonces(app_test)

def test_revision_manuelle_une_date_illisible_nomme_son_champ(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    appels = _poster_manuelle(app_test, monkeypatch, date_revision='pas-une-date')
    annonces = _annonces(app_test)
    assert appels == []
    assert any(a.startswith('Date de la révision') for a in annonces), annonces

def test_revision_manuelle_un_refus_du_dernier_verrou_est_montre(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.locatif.revisions as revisions
    texte = 'Révision à la hausse refusée : refus fictif du dernier verrou.'

    def _refuser(valeurs, soumission=None):
        raise RefusMetier(texte)

    _poster_manuelle(app_test, monkeypatch)
    monkeypatch.setattr(revisions, '_enregistrer_revision_atomique', _refuser)
    app_test.post('/revision/manuelle', data={'id_locataire': 'LA', 'nouveau_loyer': '450,00',
                                              'date_revision': '2026-12-01', 'soumission_revision': 'b' * 32})
    assert texte in _annonces(app_test)

def test_references_irl_une_annee_hors_bornes_nomme_son_champ(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.locatif.revisions as revisions
    monkeypatch.setattr(revisions, 'get_locataire_pour_avis', lambda *a: {'id_locataire': 'LA', 'date_dernier_renouvellement': '',
                                                                          'date_expiration_bail': '', 'date_entree_bail': ''})
    monkeypatch.setattr(revisions, '_est_habitation_irl', lambda *a: True)
    monkeypatch.setattr(revisions, 'render_template', lambda *a, **k: 'page')
    app_test.post('/revision/LA/references', data={'premiere_annee_indice': '12345678901234567890'})
    annonces = _annonces(app_test)
    assert len(annonces) == 1 and 'Année du nouvel indice pour cette première échéance' in annonces[0]
