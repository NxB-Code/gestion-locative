"""Documentation retirée de la version publique."""
import re
import sqlite3

def _seed_societe(db_path, id_societe='SOC-MASQ-CT'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (id_societe, 'SCI Test Masquage Cave-Terrain'),
    )
    conn.commit()
    conn.close()

def _seed_bien(db_path, id_bien, type_lot, id_societe='SOC-MASQ-CT'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, archive
        ) VALUES (?, ?, ?, ?, 'Vide', 12.0, 0, 0, 0)
        """,
        (id_bien, id_societe, '3 rue du Test', type_lot),
    )
    conn.commit()
    conn.close()

def _decoder_echappements_js(texte):
    """Documentation retirée de la version publique."""
    return re.sub(
        r'\\u([0-9a-fA-F]{4})',
        lambda m: chr(int(m.group(1), 16)),
        texte,
    )

def _extraire_regle(html, type_lot):
    """Documentation retirée de la version publique."""
    motif = re.compile(
        r"'" + re.escape(type_lot) + r"':\s*\{\s*masquer:\s*\[([^\]]*)\],\s*"
        r"regimes_autorises:\s*\[([^\]]*)\]\s*\}"
    )
    match = motif.search(html)
    return match

def test_regle_cave_presente_dans_le_html_rendu(app_test):
    resp = app_test.get('/biens/ajouter')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    match = _extraire_regle(html, 'Cave')
    assert match, "regle reglesTypeLot['Cave'] introuvable dans le HTML rendu"
    masquer = match.group(1)
    regimes = _decoder_echappements_js(match.group(2))
    for champ in ('bloc-nb-pieces', 'bloc-annee-construction', 'bloc-dpe',
                  'section-encadrement', 'bloc-gli'):
        assert champ in masquer, f"{champ} devrait etre masque pour Cave"

    assert 'bloc-gestion-deleguee' not in masquer
    assert 'Vide' in regimes
    assert 'Précaire' in regimes
    assert 'Meubl' not in regimes
    assert 'Mobilit' not in regimes
    assert 'Commercial' not in regimes

def test_regle_terrain_presente_dans_le_html_rendu(app_test):
    resp = app_test.get('/biens/ajouter')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    match = _extraire_regle(html, 'Terrain')
    assert match, "regle reglesTypeLot['Terrain'] introuvable dans le HTML rendu"
    masquer = match.group(1)
    regimes = _decoder_echappements_js(match.group(2))
    for champ in ('bloc-nb-pieces', 'bloc-annee-construction', 'bloc-dpe',
                  'section-encadrement', 'bloc-gli'):
        assert champ in masquer, f"{champ} devrait etre masque pour Terrain"
    assert 'bloc-gestion-deleguee' not in masquer
    assert 'Vide' in regimes
    assert 'Précaire' in regimes
    assert 'Meubl' not in regimes
    assert 'Mobilit' not in regimes
    assert 'Commercial' not in regimes

def test_zone_tendue_exclut_cave_et_terrain_de_lencadrement(app_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/biens/ajouter')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    ligne = re.search(r"var estHabitation = ([^;]+);", html)
    assert ligne, "condition estHabitation introuvable dans le HTML rendu"
    condition = ligne.group(1)
    assert "'Cave'" in condition
    assert "'Terrain'" in condition
    assert "'Parking'" in condition

def test_formulaire_biens_ajouter_se_rend_en_200(app_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/biens/ajouter')
    assert resp.status_code == 200

def test_modifier_bien_cave_reapplique_les_regles_au_chargement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien(db_test, 'BIEN-MASQ-CAVE', 'Cave')
    resp = app_test.get('/biens/BIEN-MASQ-CAVE/modifier')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200

    assert re.search(r'<option\s+value="Cave"\s+selected>Cave</option>', html), \
        "l'option Cave devrait etre presente et selectionnee"
    match = _extraire_regle(html, 'Cave')
    assert match, "regle reglesTypeLot['Cave'] absente de la page de modification"

def test_modifier_bien_terrain_reapplique_les_regles_au_chargement(app_test, db_test):
    _seed_societe(db_test)
    _seed_bien(db_test, 'BIEN-MASQ-TERRAIN', 'Terrain')
    resp = app_test.get('/biens/BIEN-MASQ-TERRAIN/modifier')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert re.search(r'<option\s+value="Terrain"\s+selected>Terrain</option>', html), \
        "l'option Terrain devrait etre presente et selectionnee"
    match = _extraire_regle(html, 'Terrain')
    assert match, "regle reglesTypeLot['Terrain'] absente de la page de modification"
