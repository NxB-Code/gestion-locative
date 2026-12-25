"""Documentation retirée de la version publique."""
import html as _html
import re

import pytest

from tests.aides_neutres_224c import _Formulaire
from tests.test_moteur_ir_unique import _bien, _societe, _sql

CAT = 'Honoraires (comptable / avocat)'

@pytest.fixture
def sem(db_test):
    for soc, biens, associes in (('SOC-A', ('BA-1', 'BA-2'), ('AS-1', 'AS-2')), ('SOC-B', ('BB-1',), ('BS-1',))):
        _societe(db_test, soc, 'IS')
        for bien in biens:
            _bien(db_test, bien, soc)
        for associe in associes:
            _sql(db_test, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) "
                          "VALUES (?, ?, ?, 50.0, 'Actif')", (associe, soc, 'Nom ' + associe))
    _depense(db_test, 'D-BIEN', 30000, 'SOC-A', 'BA-1')
    _depense(db_test, 'D-ASSO', 20000, 'SOC-A', 'BA-2', paye_par='associe', id_associe_payeur='AS-1')
    return db_test

def _depense(db, ident, montant, soc, bien, **plus):
    champs = {'id_depense': ident, 'date_depense': '2026-04-10', 'categorie': CAT, 'libelle': 'LIB ' + ident,
              'montant': montant, 'id_societe': soc, 'id_bien': bien, 'recuperable': 0, 'archive': 0, 'notes': '', **plus}
    _sql(db, f"INSERT INTO depenses ({', '.join(champs)}) VALUES ({', '.join('?' * len(champs))})", tuple(champs.values()))

def _ligne(db, ident):
    return _sql(db, "SELECT id_bien, paye_par, id_associe_payeur, notes, montant FROM depenses WHERE id_depense = ?",
                (ident,))[0]

def _archiver(db, bien):
    _sql(db, "UPDATE biens SET archive = 1 WHERE id_bien = ?", (bien,))

def _champs(page, ident):
    lecteur = _Formulaire(f'/depenses/{ident}/modifier')
    lecteur.feed(page)
    assert lecteur.champs, 'formulaire introuvable'
    return dict(lecteur.champs)

def _ouvrir(client, ident):
    return client.get(f'/depenses/{ident}/modifier').get_data(as_text=True)

def _enregistrer(client, ident, champs):
    return client.post(f'/depenses/{ident}/modifier', data=champs)

def _option(page, valeur):
    m = re.search(r'<option value="' + re.escape(valeur) + r'"[^>]*>(.*?)</option>', page, re.S)
    return ' '.join(_html.unescape(m.group(1)).split()) if m else None

def test_une_note_corrigee_garde_le_bien_archive_depuis(sem, app_test):
    _archiver(sem, 'BA-1')
    page = _ouvrir(app_test, 'D-BIEN')
    assert _option(page, 'BA-1') == 'BA-1 — Adresse BA-1 (bien archivé)'
    champs = _champs(page, 'D-BIEN')
    assert champs['id_bien'] == 'BA-1'
    r = _enregistrer(app_test, 'D-BIEN', {**champs, 'notes': 'note corrigée'})
    assert r.status_code == 302
    assert _ligne(sem, 'D-BIEN') == ('BA-1', None, None, 'note corrigée', 30000)

@pytest.mark.parametrize('geste, mention', [
    ("UPDATE associes SET statut = 'Sorti' WHERE id_associe = 'AS-1'", 'Nom AS-1 (sorti)'),
    ("DELETE FROM associes WHERE id_associe = 'AS-1'", 'Associé (supprimé de la société)'),
], ids=['sorti', 'supprime'])
def test_une_note_corrigee_garde_l_associe_parti_depuis(sem, app_test, geste, mention):
    _sql(sem, geste)
    page = _ouvrir(app_test, 'D-ASSO')
    assert _option(page, 'associe:AS-1') == mention
    champs = _champs(page, 'D-ASSO')
    assert champs['paye_par_choix'] == 'associe:AS-1'
    r = _enregistrer(app_test, 'D-ASSO', {**champs, 'notes': 'note corrigée'})
    assert r.status_code == 302
    assert _ligne(sem, 'D-ASSO') == ('BA-2', 'associe', 'AS-1', 'note corrigée', 20000)

def test_apres_un_refus_la_fiche_reaffichee_garde_les_deux_valeurs(sem, app_test):
    _sql(sem, "UPDATE associes SET statut = 'Sorti' WHERE id_associe = 'AS-1'")
    _archiver(sem, 'BA-2')
    champs = _champs(_ouvrir(app_test, 'D-ASSO'), 'D-ASSO')
    refus = _enregistrer(app_test, 'D-ASSO', {**champs, 'montant': '', 'notes': 'note corrigée'}).get_data(as_text=True)
    assert _ligne(sem, 'D-ASSO')[3] == ''
    renvoi = _champs(refus, 'D-ASSO')
    assert (renvoi['id_bien'], renvoi['paye_par_choix']) == ('BA-2', 'associe:AS-1')
    assert _enregistrer(app_test, 'D-ASSO', {**renvoi, 'montant': '200,00'}).status_code == 302
    assert _ligne(sem, 'D-ASSO') == ('BA-2', 'associe', 'AS-1', 'note corrigée', 20000)

def test_apres_un_refus_les_valeurs_enregistrees_restent_proposees_meme_retirees_de_la_saisie(sem, app_test):
    _sql(sem, "UPDATE associes SET statut = 'Sorti' WHERE id_associe = 'AS-1'")
    _archiver(sem, 'BA-2')
    champs = _champs(_ouvrir(app_test, 'D-ASSO'), 'D-ASSO')
    refus = _enregistrer(app_test, 'D-ASSO', {**champs, 'montant': '', 'id_bien': '', 'paye_par_choix': ''}).get_data(as_text=True)
    assert _option(refus, 'BA-2') == 'BA-2 — Adresse BA-2 (bien archivé)' and _option(refus, 'associe:AS-1') == 'Nom AS-1 (sorti)'
    assert _champs(refus, 'D-ASSO')['id_bien'] == ''

def test_une_depense_liee_a_un_travail_se_reenregistre_quand_son_bien_est_archive(sem, app_test):
    _sql(sem, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, deductible, "
              "archive, date_paiement, amortissable) VALUES ('TRV-1', 'BA-1', '2026-02-01', '2026-03-01', 'Toiture', 40000, "
              "'Terminé', 1, 0, '2026-04-10', 0)")
    _depense(sem, 'D-TRAV', 40000, 'SOC-A', 'BA-1', categorie='Travaux / Entretien', id_travaux='TRV-1')
    _archiver(sem, 'BA-1')
    champs = _champs(_ouvrir(app_test, 'D-TRAV'), 'D-TRAV')
    r = _enregistrer(app_test, 'D-TRAV', {**champs, 'notes': 'note corrigée'})
    assert r.status_code == 302 and _ligne(sem, 'D-TRAV')[3] == 'note corrigée'
    assert _sql(sem, "SELECT id_travaux, id_bien FROM depenses WHERE id_depense = 'D-TRAV'") == [('TRV-1', 'BA-1')]

def test_un_autre_bien_archive_ni_propose_ni_accepte(sem, app_test):
    _archiver(sem, 'BA-1')
    page = _ouvrir(app_test, 'D-ASSO')
    assert _option(page, 'BA-1') is None and _option(page, 'BA-2') == 'BA-2 — Adresse BA-2'
    r = _enregistrer(app_test, 'D-ASSO', {**_champs(page, 'D-ASSO'), 'id_bien': 'BA-1', 'notes': 'forgée'})
    assert "n'appartient pas à la société" in _html.unescape(r.get_data(as_text=True))
    assert _ligne(sem, 'D-ASSO') == ('BA-2', 'associe', 'AS-1', '', 20000)
    ajout = app_test.get('/depenses/ajouter?id_societe=SOC-A').get_data(as_text=True)
    assert _option(ajout, 'BA-1') is None and _option(ajout, 'BA-2')

def test_un_autre_associe_sorti_n_est_pas_propose(sem, app_test):
    _sql(sem, "UPDATE associes SET statut = 'Sorti' WHERE id_associe = 'AS-2'")
    page = _ouvrir(app_test, 'D-ASSO')
    assert _option(page, 'associe:AS-2') is None and _option(page, 'associe:AS-1') == 'Nom AS-1'

def test_changer_de_societe_ne_garde_ni_le_bien_archive_ni_l_associe(sem, app_test):
    _archiver(sem, 'BA-1')
    champs = _champs(_ouvrir(app_test, 'D-BIEN'), 'D-BIEN')
    r = _enregistrer(app_test, 'D-BIEN', {**champs, 'id_societe': 'SOC-B', 'notes': 'x'})
    assert "n'appartient pas à la société" in _html.unescape(r.get_data(as_text=True))
    assert _ligne(sem, 'D-BIEN')[3] == ''
    _sql(sem, "DELETE FROM associes WHERE id_associe = 'AS-1'")
    champs = _champs(_ouvrir(app_test, 'D-ASSO'), 'D-ASSO')
    r = _enregistrer(app_test, 'D-ASSO', {**champs, 'id_societe': 'SOC-B', 'id_bien': 'BB-1', 'notes': 'x'})
    assert 'Choisissez un associé de cette société' in _html.unescape(r.get_data(as_text=True))
    assert _ligne(sem, 'D-ASSO') == ('BA-2', 'associe', 'AS-1', '', 20000)

def test_les_retirer_expres_reste_possible(sem, app_test):
    _archiver(sem, 'BA-2')
    _sql(sem, "UPDATE associes SET statut = 'Sorti' WHERE id_associe = 'AS-1'")
    champs = _champs(_ouvrir(app_test, 'D-ASSO'), 'D-ASSO')
    assert _enregistrer(app_test, 'D-ASSO', {**champs, 'id_bien': '', 'paye_par_choix': ''}).status_code == 302
    assert _ligne(sem, 'D-ASSO')[:3] == ('', None, None)
