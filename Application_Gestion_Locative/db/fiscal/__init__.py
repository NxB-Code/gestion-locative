"""Documentation retirée de la version publique."""
import os
import json
import logging
from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from db.core import get_db_context, fetchall, fetchone, execute, BASE_DIR

from db.glossaire_syndic import poste_est_fonds_travaux

from .rentabilite import get_rentabilite_biens

from .regimes_fiscaux import REGIMES_FISCAUX

from .refs_2072 import (
    LIGNES_2072,
    get_synthese_2072,
    points_provisoires_2072,
    _format_euros_fr,
    get_reintegration_copro,
    reintegration_copro_existe,
    enregistrer_reintegration_copro,
    calculer_proposition_reintegration_copro,

    empreinte_acquittement_qp_nr,
    acquitter_qp_nr_nulles,
    revenir_sur_acquittement_qp_nr,
)

from .synthese_2044 import get_synthese_fiscale, get_synthese_2044

from ._commun import (

    _case_pour_categorie,
    _depenses_reelles_par_case,

    _calcul_charges_bien,

    _arrondi_demi_haut,
)
from .par_regime import get_synthese_fiscale_v2, _CHAMPS_FIXES_PAR_CASE

from .tva_lmnp import _libelle_periode_tva, get_tva_collectee_lmnp

from .simulation import simuler_regime_optimal

from .export_fiscal import (
    CASES_2044,
    CASES_2042_FONCIER,
    _societe_pour_export,
    generer_export_fiscal,
)

from .amortissements import (
    COMPOSANTS_AMORTISSEMENT,

    _REGIMES_AMORTISSABLES,
    calculer_amortissements,
    get_reliquat_39c_initial,
    save_reliquat_39c_initial,
    supprimer_reliquat_39c_initial,

    _resultat_avant_amort_bic,
    _premiere_annee_avec_donnees_societe,
    calculer_stock_39c,
    initialiser_amortissements_bien,
    generer_tableau_amortissement,
)

from .associes import (
    get_associes,
    get_associe,
    recalculer_pourcentages,
    COLONNES_ASSOCIE,
    upsert_associe,
    supprimer_associe,
    calculer_repartition_resultat,
    verifier_coherence_societe,
)

from .crl import (
    TAUX_CRL_PCT,
    DUREE_ELIGIBILITE_CRL_ANNEES,
    SEUIL_EXONERATION_CRL_CENTIMES,
    _bien_soumis_tva_crl,
    get_crl_societe,
)
