"""Documentation retirée de la version publique."""
import sqlite3

from db.documents import initialiser_modeles_courrier_defaut

REGULARISATION = "Avis de régularisation de charges"
MISE_EN_DEMEURE = "Mise en demeure (3ème relance)"

def _contenu(db_path, nom):
    c = sqlite3.connect(db_path)
    lignes = c.execute("SELECT contenu_template FROM modeles_courrier WHERE nom = ?", (nom,)).fetchall()
    c.close()
    assert len(lignes) == 1
    return lignes[0][0]

def test_base_neuve_dit_provisions_appelees(db_test):
    contenu = _contenu(db_test, REGULARISATION)
    assert "versées" not in contenu, "somme appelée annoncée comme versée"
    assert "Provisions appelées\u00a0: {charges_appelees}\u00a0€\n" in contenu

def test_base_neuve_dit_six_mois_a_compter_de_l_envoi(db_test):
    contenu = _contenu(db_test, REGULARISATION)
    assert "pendant un mois" not in contenu, "délai faux : la loi dit six mois"
    assert "Les justificatifs sont à votre disposition pendant six mois à compter de l'envoi du décompte.\n" in contenu

def test_base_neuve_dit_commissaire_de_justice(db_test):
    contenu = _contenu(db_test, MISE_EN_DEMEURE)
    assert "huissier" not in contenu, "profession remplacée par celle de commissaire de justice"
    assert "faire délivrer un commandement de payer par commissaire de justice, conformément à l'article\u00a024" in contenu

def test_modele_deja_enregistre_n_est_pas_reecrit(db_test):
    texte = "Texte modifié par le bailleur. Provisions versées : {charges_appelees} €"
    c = sqlite3.connect(db_test)
    c.execute("UPDATE modeles_courrier SET contenu_template = ? WHERE nom = ?", (texte, REGULARISATION))
    c.commit()
    c.close()
    initialiser_modeles_courrier_defaut()
    assert _contenu(db_test, REGULARISATION) == texte
