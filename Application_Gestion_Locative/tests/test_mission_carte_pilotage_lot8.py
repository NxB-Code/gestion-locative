"""Documentation retirée de la version publique."""

from __future__ import annotations

from tests._verrous_navigation_carte import verifier_verrous_navigation_carte

import os

import services.taches_a_faire  # noqa: E402,F401

CHEMIN_JS = os.path.join(os.path.dirname(__file__), "..", "static", "js", "cartographie_patrimoine.js")
CHEMIN_COMPOSANT = os.path.join(os.path.dirname(__file__), "..", "templates", "_carte_patrimoine.html")

def _code_js() -> str:
    with open(CHEMIN_JS, encoding="utf-8") as f:
        return f.read()

def _code_composant() -> str:
    with open(CHEMIN_COMPOSANT, encoding="utf-8") as f:
        return f.read()

def _isoler_corps(code: str, motif_debut: str) -> str:
    """Documentation retirée de la version publique."""
    debut = code.index(motif_debut)
    ouverture = code.index("{", debut)
    profondeur = 0
    i = ouverture
    while i < len(code):
        if code[i] == "{":
            profondeur += 1
        elif code[i] == "}":
            profondeur -= 1
            if profondeur == 0:
                return code[ouverture + 1 : i]
        i += 1
    raise AssertionError(f"accolade fermante introuvable pour {motif_debut!r}")

def _isoler_tableau(code: str, motif_debut: str) -> str:
    """Documentation retirée de la version publique."""
    debut = code.index(motif_debut)
    fin = code.index("function ", debut)
    return code[debut:fin]

def test_composant_markup_recherche_present():
    """Documentation retirée de la version publique."""
    code = _code_composant()

    assert 'id="carto-recherche-input"' in code
    assert 'placeholder="Rechercher un bien, un locataire, une adresse' in code
    assert 'id="carto-recherche-effacer"' in code
    assert "&times;" in code

    for filtre in ("tous", "occupe", "vacant", "anomalie"):
        assert f'data-filtre="{filtre}"' in code, f"puce de filtre {filtre} absente"

    assert code.count('class="carto-filtre-puce') == 5, "exactement 5 puces de filtre attendues"
    assert ('{% if carte.synthese.nb_famille|default(0) %}<button type="button" class="carto-filtre-puce" data-filtre="famille"'
            ' aria-pressed="false">Famille</button>{% endif %}') in code
    assert 'class="carto-filtre-puce is-active" data-filtre="tous"' in code, "Tous doit être actif par défaut"

    assert 'id="carto-recherche-message"' in code
    assert 'aria-live="polite"' in code

    for classe in (
        ".carto-recherche", ".carto-recherche-champ", ".carto-recherche-icone",
        ".carto-recherche-input", ".carto-recherche-effacer", ".carto-recherche-filtres",
        ".carto-filtre-puce", ".carto-recherche-message",
        ".carto-noeud-correspondance", ".carto-noeud-estompe",
    ):
        assert classe in code, f"classe CSS {classe} absente du composant"

    assert code.count("<script") == 2, "aucune nouvelle balise <script> ne doit être introduite"

    import re
    assert len(re.findall(r'<script\b[^>]*\bsrc="[^"]*cartographie_patrimoine\.js', code)) == 1
    assert re.sub(r'\{#.*?#\}', '', code, flags=re.S).count("cartographie_patrimoine.js") == 1

def test_composant_position_avant_pastilles_hors_conditionnel():
    """Documentation retirée de la version publique."""
    code = _code_composant()
    idx_recherche = code.index('class="carto-recherche"')
    idx_view_societe = code.index('id="carto-view-societe"')
    assert idx_recherche < idx_view_societe

    idx_endif_toggle = code.rindex("{% endif %}", 0, idx_recherche)
    idx_toggle_bar = code.index('class="carto-toggle-bar"')
    assert idx_toggle_bar < idx_endif_toggle < idx_recherche

def test_js_normaliser_texte_nfd_diacritiques():
    code_js = _code_js()
    corps = _isoler_corps(code_js, "function normaliserTexte(")
    assert '.normalize("NFD")' in corps
    assert ".toLowerCase()" in corps

    assert "u0300" in corps and "u036f" in corps

def test_js_index_construit_depuis_maps_existantes():
    code_js = _code_js()
    bloc = _isoler_tableau(code_js, "const indexRechercheCarte = [];")
    assert "of societeById" in bloc, "index doit itérer societeById (déjà construite), pas re-parser le payload"
    assert "of bienById" in bloc
    assert "of locataireById" in bloc
    assert "indexRechercheCarte.push(" in bloc

def test_js_moteur_correspondance_combine_terme_et_filtre():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    corps = _isoler_corps(code_js, "function appliquerRechercheEtFiltreCarte(")
    assert "respecteTerme && respecteFiltre" in corps
    assert 'entree.type !== "societe"' in corps
    assert "carto-noeud-correspondance" in corps
    assert "carto-noeud-estompe" in corps

def test_js_listener_input_et_echap_presents():
    code_js = _code_js()
    assert "let rechercheAvant = champRecherche.value;" in code_js
    corps_input = _isoler_corps(code_js, "champRecherche.addEventListener('input', function () ")
    garde = "if (!autoriserDepartFiche()) { champRecherche.value = rechercheAvant; return; }"
    memorisation = "rechercheAvant = champRecherche.value;"
    application = "appliquerRechercheEtFiltreCarte();"
    assert garde in corps_input
    assert corps_input.index(garde) < corps_input.index(memorisation) < corps_input.index(application)
    assert corps_input.count(application) == 1
    corps_keydown = _isoler_corps(code_js, 'champRecherche.addEventListener("keydown", function (event) ')
    assert 'event.key === "Escape"' in corps_keydown
    assert "viderRechercheCarte()" in corps_keydown
    assert "if (autoriserDepartFiche()) viderRechercheCarte();" in corps_keydown

    corps_effacer = _isoler_corps(code_js, "boutonEffacerRecherche.addEventListener(\"click\", function () ")
    assert "viderRechercheCarte()" in corps_effacer

def test_js_deployer_societe_reutilisee_sans_duplication():
    code_js = _code_js()
    assert code_js.count("function deployerSociete(") == 1, (
        "deployerSociete ne doit être définie qu'une seule fois (réutilisation, pas de copie)"
    )
    corps_recherche = _isoler_corps(code_js, "function appliquerRechercheEtFiltreCarte(")
    assert "deployerSociete(premiereCorrespondanceSociete)" in corps_recherche

    assert corps_recherche.count("function deployerSociete(") == 0

def test_js_aucune_ecriture_hash_pushstate_replacestate_nouveau_code():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    verifier_verrous_navigation_carte(code_js)

    corps_lot8 = _isoler_corps(code_js, "function appliquerRechercheEtFiltreCarte(")
    assert "location." not in corps_lot8
    assert "history." not in corps_lot8
    corps_vider = _isoler_corps(code_js, "function viderRechercheCarte(")
    assert "location." not in corps_vider
    assert "history." not in corps_vider

def test_js_aucun_nouveau_gate_mode_detail_inline():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    derniere_gate = code_js.rindex('if (modeDetail === "inline") {')
    section = code_js[derniere_gate:]
    assert "appliquerEtatUrl" in section, (
        "le dernier gate modeDetail===inline doit rester celui de la restauration lot 6"
    )

    assert section.count("appliquerRechercheEtFiltreCarte(true);") == 1
    chargement = _isoler_corps(code_js, "function restaurerChargementCarte(")
    assert 'typeof etat.rechercheCarte === "string"' in chargement
    assert 'champRecherche.value = etat.rechercheCarte' in chargement

def test_css_estompage_est_une_classe_opacite_jamais_display_ou_hidden():
    code = _code_composant()
    debut = code.index(".carto-noeud-estompe {")
    fin = code.index("}", debut)
    regle = code[debut : fin + 1]
    assert "opacity:.3" in regle
    assert "display" not in regle
    assert "hidden" not in regle

    assert "!important" in regle, "verrou de spécificité requis face à .is-vacant{opacity:.7}"

    debut_corr = code.index(".carto-noeud-correspondance {")
    fin_corr = code.index("}", debut_corr)
    regle_corr = code[debut_corr : fin_corr + 1]
    assert "outline" in regle_corr
    assert "display" not in regle_corr
    assert "hidden" not in regle_corr

def test_js_estompage_jamais_display_none_ni_hidden():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    corps = _isoler_corps(code_js, "function appliquerRechercheEtFiltreCarte(")
    assert ".hidden = " not in corps
    assert ".style.display" not in corps
    assert "removeChild" not in corps
    assert 'classList.add("carto-noeud-correspondance")' in corps
    assert 'classList.add("carto-noeud-estompe")' in corps

