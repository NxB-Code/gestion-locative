# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DOCUMENTS_AVIS = ('routes/locatif/avis.py', 'templates/avis_apercu.html', 'templates/avis_liste.html', 'templates/avis_envoyer_mois.html', 'app.py')

def _lire(chemin):
    return (RACINE / chemin).read_text(encoding='utf-8')

def test_plus_de_declencheur_type_activite_ni_tva_loyer_imprimee_dans_les_documents_d_avis():
    for chemin in DOCUMENTS_AVIS:
        texte = _lire(chemin)
        assert 'type_activite_lmnp' not in texte.replace('`type_activite_lmnp`', ''), chemin
        assert 'tva_loyer_imprimee' not in texte, chemin

def test_aucune_phrase_pied_en_dur_dans_les_gabarits_d_avis():
    for chemin in DOCUMENTS_AVIS[1:4]:
        texte = _lire(chemin)
        assert 'ne vaut pas facture' not in texte, chemin
        assert "Ce document n'est pas une facture." not in texte, chemin

def test_la_mention_p4_a_disparu_de_l_apercu():
    assert 'TVA collect' not in _lire('templates/avis_apercu.html')

def test_le_module_de_l_avis_n_importe_pas_tva_loyers():
    texte = _lire('db/avis_tva.py')
    assert 'db.tva_loyers' not in texte.replace("n'importe PAS `db.tva_loyers`", '') and 'from db import tva_loyers' not in texte
    assert 'tva_loyers' not in [ligne.split()[1] for ligne in texte.splitlines() if ligne.startswith('from ') or ligne.startswith('import ')]
