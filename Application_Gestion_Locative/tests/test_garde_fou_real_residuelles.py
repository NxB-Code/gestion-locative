"""Documentation retirée de la version publique."""

from __future__ import annotations

COLONNES_MONETAIRES_SOUS_RADAR: list[tuple[str, str]] = [

    ("societes", "capital_social"),
    ("societes", "valeur_nominale_part"),

    ("biens", "loyer_hc_base"),
    ("biens", "charges_base"),
    ("biens", "valeur_achat"),
    ("biens", "taxe_fonciere"),
    ("biens", "assurance_annuelle"),
    ("biens", "interet_emprunt"),
    ("biens", "valeur_terrain"),
    ("biens", "valeur_bati"),
    ("biens", "valeur_mobilier"),
    ("biens", "loyer_reference"),
    ("biens", "loyer_reference_majore"),
    ("biens", "complement_loyer"),
    ("biens", "gli_prime_annuelle"),

    ("baux", "loyer_hc_bail"),
    ("baux", "charges_bail"),
    ("baux", "depot_garantie_bail"),

    ("locataires", "loyer_hc_bail"),
    ("locataires", "charges_bail"),
    ("locataires", "depot_garantie"),
    ("locataires", "loyer_hc_indexe"),
    ("locataires", "solde_report"),
    ("locataires", "charges_actuelles"),
    ("locataires", "quote_part_charges"),

    ("flux_financiers", "loyer_hc_appele"),
    ("flux_financiers", "charges_appelees"),
    ("flux_financiers", "total_appele"),
    ("flux_financiers", "total_encaisse_reel"),
    ("flux_financiers", "solde_comptable"),

    ("depenses", "montant"),

    ("releve_bancaire", "montant"),

    ("amortissements", "valeur_origine"),
    ("amortissements", "cumul_amorti"),
    ("contentieux", "montant_initial"),
    ("contentieux", "montant_actuel"),
    ("actions_contentieux", "montant_recouvre"),
    ("entretien_bien", "cout_estime"),
    ("flux_paiements_details", "montant_paye"),
    ("historique_occupation", "loyer_initial"),
    ("historique_revisions", "ancien_loyer"),
    ("historique_revisions", "nouveau_loyer"),
    ("historique_revisions", "loyer_max_legal"),
    ("restitutions_dg", "montant_dg"),
    ("restitutions_dg", "deductions"),
    ("restitutions_dg", "penalite_retard"),
    ("sinistres", "montant_estime"),
    ("sinistres", "montant_indemnise"),
    ("travaux", "montant_ht"),
    ("travaux", "montant_ttc"),
]

def test_radar_perimetre_couvre_50_colonnes() -> None:
    """Documentation retirée de la version publique."""
    assert len(COLONNES_MONETAIRES_SOUS_RADAR) == 50, (
        f"Liste sous radar = {len(COLONNES_MONETAIRES_SOUS_RADAR)} colonnes, "
        "attendu 50. Mettre a jour si une migration REAL -> INTEGER a deja "
        "reduit le perimetre."
    )
