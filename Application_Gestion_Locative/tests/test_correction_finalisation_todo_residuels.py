"""Documentation retirée de la version publique."""
from __future__ import annotations

def test_k4_pv_conseil_syndical_dans_types_syndic():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_SYNDIC
    assert "PV conseil syndical" in TYPES_DOCS_SYNDIC, (
        f"'PV conseil syndical' absent de TYPES_DOCS_SYNDIC : {TYPES_DOCS_SYNDIC}"
    )

def test_k4_honoraires_syndic_dans_types_syndic():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_SYNDIC
    assert "Honoraires syndic" in TYPES_DOCS_SYNDIC, (
        f"'Honoraires syndic' absent de TYPES_DOCS_SYNDIC : {TYPES_DOCS_SYNDIC}"
    )

def test_k4_contrat_fournisseur_dans_types_syndic():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_SYNDIC
    assert "Contrat fournisseur" in TYPES_DOCS_SYNDIC, (
        f"'Contrat fournisseur' absent de TYPES_DOCS_SYNDIC : {TYPES_DOCS_SYNDIC}"
    )

def test_k4_acte_juridique_dans_types_bien():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_BIEN
    assert "Acte juridique" in TYPES_DOCS_BIEN, (
        f"'Acte juridique' absent de TYPES_DOCS_BIEN : {TYPES_DOCS_BIEN}"
    )

def test_k4_document_technique_dans_types_bien():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_BIEN
    assert "Document technique" in TYPES_DOCS_BIEN, (
        f"'Document technique' absent de TYPES_DOCS_BIEN : {TYPES_DOCS_BIEN}"
    )

