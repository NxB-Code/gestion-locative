"""Documentation retirée de la version publique."""
import json
import shutil
import sqlite3
import subprocess
from html import unescape

import pytest
from bs4 import BeautifulSoup

from helpers import montant_fr

ANNEE = 2026
SOC = 'SOC-V11'
MARTIN, DURAND, PETIT = 'LOC-V11-MARTIN', 'LOC-V11-DURAND', 'LOC-V11-PETIT'
NOMS = {MARTIN: 'MARTIN', DURAND: 'DURAND', PETIT: 'PETIT'}
REG_M, REG_D, REG_P = (f'REG-{ANNEE}-{loc}' for loc in (MARTIN, DURAND, PETIT))

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        lignes = [dict(r) for r in c.execute(requete, params).fetchall()]
        c.commit()
        return lignes
    finally:
        c.close()

def _dossier(db, id_reg):
    lignes = _sql(db, 'SELECT * FROM regularisations_charges WHERE id_reg = ?', (id_reg,))
    return lignes[0] if lignes else None

def _nb_dossiers(db, loc):
    return _sql(db, 'SELECT COUNT(*) AS n FROM regularisations_charges WHERE id_locataire = ?', (loc,))[0]['n']

def _locataire(db, loc, mois, provision):
    """Documentation retirée de la version publique."""
    bien = f'BIEN-{loc}'
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Fictive V11', 0)", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
             "statut_bien, archive) VALUES (?, ?, '1 rue Fictive', 70000, ?, 40.0, 'Loué', 0)", (bien, SOC, provision))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, charges_actuelles, loyer_hc_indexe, "
             "depot_garantie, quote_part_charges) VALUES (?, ?, ?, '2024-01-01', '', 'Actif', 70000, ?, ?, 70000, "
             "70000, 1.0)", (loc, NOMS[loc], bien, provision, provision))
    for m in range(1, mois + 1):
        _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) VALUES (?, ?, ?, 70000, ?, ?, "
                 "?, 'Soldé')", (f'TX-{loc}-{m:02d}', f'{ANNEE}-{m:02d}', loc, provision, 70000 + provision,
                                 70000 + provision))

def _dossier_saisi(db, loc, appelees, reelles, statut='A régulariser', date_reg='', notes='', repere=0,
                   date_envoi='', rapprochement='non_rapproche'):
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
             "ecart, statut, date_reg, notes, charges_appelees_modifiee_manuellement, date_envoi_decompte, "
             "statut_rapprochement, archive) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
         (f'REG-{ANNEE}-{loc}', ANNEE, loc, appelees, reelles, reelles - appelees, statut, date_reg, notes, repere,
          date_envoi, rapprochement))

def _martin_corrige(db):
    """Documentation retirée de la version publique."""
    _locataire(db, MARTIN, 11, 12000)
    _dossier_saisi(db, MARTIN, 144000, 150000, 'Régularisé', date_reg=f'{ANNEE + 1}-02-01',
                   notes='Note MARTIN\nsur deux lignes', repere=1, date_envoi=f'{ANNEE + 1}-02-10',
                   rapprochement='rapproche_total')

def _page(client):
    return client.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)

def _champs(html, id_formulaire='form-regularisation-guide', contient=None):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(html, 'html.parser')
    if contient:
        formulaire = next(f for f in soupe.find_all('form') if f.find(attrs={'name': contient}))
    else:
        formulaire = soupe.find('form', id=id_formulaire)
    champs = {}
    for balise in formulaire.find_all(['input', 'select', 'textarea']):
        nom = balise.get('name')
        if not nom or balise.has_attr('disabled'):
            continue
        if balise.name == 'input':
            genre = balise.get('type', 'text')
            if genre in ('submit', 'button', 'file') or (genre in ('checkbox', 'radio') and not balise.has_attr('checked')):
                continue
            valeur = balise.get('value', 'on' if genre == 'checkbox' else '')
        elif balise.name == 'select':
            options = balise.find_all('option')
            if not options:
                continue
            choisie = next((o for o in options if o.has_attr('selected')), options[0])
            valeur = choisie.get('value', choisie.get_text().strip())
        else:
            valeur = balise.get_text().replace('\r\n', '\n').replace('\n', '\r\n')
        champs.setdefault(nom, []).append(valeur)
    return champs

def _poster(client, champs, **changements):
    data = dict(champs)
    data.update(changements)
    reponse = client.post('/regularisation/guide', data=data, follow_redirects=True)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _texte(html):
    return unescape(html)

def test_g1_un_autre_locataire_enregistre_martin_reste_identique(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_corrige(db_test)
    _locataire(db_test, DURAND, 12, 10000)
    avant = _dossier(db_test, REG_M)
    champs = _champs(_page(app_test))
    html = _poster(app_test, champs, **{f'cr_{DURAND}': '1300.00'})
    assert _dossier(db_test, REG_M) == avant
    assert (_dossier(db_test, REG_D)['charges_appelees'], _dossier(db_test, REG_D)['ecart']) == (120000, 10000)
    assert f'1 régularisation(s) créée(s), 0 mise(s) à jour pour {ANNEE}.' in _texte(html)
    assert 'Inchangée' in html

def test_g2_un_loyer_change_apres_coup_le_dossier_garde_ses_provisions(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 12000)
    _dossier_saisi(db_test, MARTIN, 144000, 150000)
    _sql(db_test, 'UPDATE flux_financiers SET charges_appelees = 13000 WHERE id_transaction = ?', (f'TX-{MARTIN}-12',))
    avant = _dossier(db_test, REG_M)
    page = _page(app_test)
    attendu = (f"Le dossier est enregistré avec {montant_fr(144000)}. Les loyers donnent aujourd'hui "
               f"{montant_fr(145000)} : ce montant sera repris si vous modifiez cette ligne.")
    assert attendu in _texte(page)
    assert f'/regularisation/ajouter?locataire={MARTIN}' in _texte(page)
    champs = _champs(page)
    assert champs[f'ca_{MARTIN}'] == ['145000']
    _poster(app_test, champs)
    assert _dossier(db_test, REG_M) == avant

def test_g3_montant_reel_change_les_provisions_enregistrees_restent(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_corrige(db_test)
    _poster(app_test, _champs(_page(app_test)), **{f'cr_{MARTIN}': '1520.00'})
    ligne = _dossier(db_test, REG_M)
    assert (ligne['charges_appelees'], ligne['charges_reelles'], ligne['ecart']) == (144000, 152000, 8000)
    assert ligne['charges_appelees_modifiee_manuellement'] == 1
    assert ligne['statut_rapprochement'] == 'ecart_a_verifier'

def test_g4_provisions_forgees_ignorees_pour_un_dossier_existant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_corrige(db_test)
    _poster(app_test, {'annee': str(ANNEE), 'id_locataire': MARTIN, f'ca_{MARTIN}': '132000', f'cr_{MARTIN}': '1520.00',
                       f'statut_{MARTIN}': 'Régularisé', f'id_reg_{MARTIN}': REG_M})
    ligne = _dossier(db_test, REG_M)
    assert (ligne['charges_appelees'], ligne['ecart']) == (144000, 8000)
    assert ligne['notes'] == 'Note MARTIN\nsur deux lignes', 'champ Notes absent du POST : notes gardées'

MODIFIE_AILLEURS = ("Dossier modifié ailleurs depuis l'ouverture du guide pour : MARTIN. Rien n'a été enregistré pour "
                    "ce dossier ; rouvrez le guide pour voir les valeurs enregistrées.")

def _martin_passe_a_1530_par_la_fiche(client, db):
    fiche = _champs(client.get(f'/regularisation/ajouter?locataire={MARTIN}&annee={ANNEE}').get_data(as_text=True),
                    contient='charges_reelles')
    data = dict(fiche, charges_reelles='1530.00', confirmer_ecrasement='1')
    assert client.post('/regularisation/ajouter', data=data, follow_redirects=True).status_code == 200
    apres = _dossier(db, REG_M)
    assert apres['charges_reelles'] == 153000, 'semis : la fiche doit avoir écrit 1 530,00'
    return apres

def test_g5_ligne_non_touchee_d_un_dossier_modifie_ailleurs_sans_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_corrige(db_test)
    _locataire(db_test, DURAND, 12, 10000)
    champs = _champs(_page(app_test))
    apres_fiche = _martin_passe_a_1530_par_la_fiche(app_test, db_test)
    html = _poster(app_test, champs, **{f'cr_{DURAND}': '1300.00'})
    assert _dossier(db_test, REG_M) == apres_fiche
    assert 'Dossier modifié ailleurs' not in _texte(html) and 'Inchangée' in html
    assert _dossier(db_test, REG_D)['charges_reelles'] == 130000

def test_g5_bis_ligne_touchee_d_un_dossier_modifie_ailleurs_refusee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_corrige(db_test)
    champs = _champs(_page(app_test))
    apres_fiche = _martin_passe_a_1530_par_la_fiche(app_test, db_test)
    html = _texte(_poster(app_test, champs, **{f'cr_{MARTIN}': '1520.00'}))
    assert _dossier(db_test, REG_M) == apres_fiche
    assert MODIFIE_AILLEURS in html

def test_g20_champ_jamais_touche_dossier_cree_ailleurs_aucun_message(app_test, db_test):
    """Documentation retirée de la version publique."""
    _petit(db_test)
    champs = _champs(_page(app_test))
    _dossier_saisi(db_test, PETIT, 0, 30000)
    avant = _dossier(db_test, REG_P)
    html = _texte(_poster(app_test, champs, **{f'cr_{DURAND}': '1300.00'}))
    assert _dossier(db_test, REG_P) == avant
    assert 'PETIT' not in html
    assert _dossier(db_test, REG_D)['charges_reelles'] == 130000

def _poste(db, montant, ordre):
    _sql(db, "INSERT INTO regularisation_lignes (id_reg, poste, quote_part_locataire, montant_total_syndic, "
             "recuperable, ordre) VALUES (?, 'ascenseur', ?, ?, 1, ?)", (REG_M, montant, montant, ordre))

def test_g21_postes_remplaces_ailleurs_la_case_cochee_ne_les_efface_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 90000)
    _poste(db_test, 90000, 0)
    champs = _champs(_page(app_test))
    _sql(db_test, 'DELETE FROM regularisation_lignes WHERE id_reg = ?', (REG_M,))
    _poste(db_test, 50000, 0)
    _poste(db_test, 40000, 1)
    avant, lignes = _dossier(db_test, REG_M), _lignes_ventilation(db_test)
    html = _texte(_poster(app_test, champs, **{f'cr_{MARTIN}': '5000.00', f'remplacer_ventilation_{MARTIN}': '1'}))
    assert _dossier(db_test, REG_M) == avant and _lignes_ventilation(db_test) == lignes and len(lignes) == 2
    assert MODIFIE_AILLEURS in html

def test_g22_date_d_envoi_enregistree_ailleurs_montant_change_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 90000)
    champs = _champs(_page(app_test))
    _sql(db_test, 'UPDATE regularisations_charges SET date_envoi_decompte = ? WHERE id_reg = ?',
         (f'{ANNEE + 1}-02-20', REG_M))
    avant = _dossier(db_test, REG_M)
    html = _texte(_poster(app_test, champs, **{f'cr_{MARTIN}': '950.00'}))
    assert _dossier(db_test, REG_M) == avant
    assert MODIFIE_AILLEURS in html

def test_g23_modifie_ailleurs_dit_aussi_quand_le_formulaire_revient_avant_la_sauvegarde(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_corrige(db_test)
    _locataire(db_test, DURAND, 12, 10000)
    champs = _champs(_page(app_test))
    _martin_passe_a_1530_par_la_fiche(app_test, db_test)
    html = _texte(_poster(app_test, champs, date_reg='', **{
        f'cr_{MARTIN}': '1520.00', f'cr_{DURAND}': '900.00', f'statut_{DURAND}': 'Régularisé'}))
    assert 'Le statut « Régularisé » demande une date' in html
    assert MODIFIE_AILLEURS in html
    assert _nb_dossiers(db_test, DURAND) == 0

def test_g24_ligne_regularisee_sans_date_recoit_la_date_et_le_dit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 130000, 'Régularisé', notes='à garder')
    page = _page(app_test)
    assert 'Sans date' in page
    assert ("S'applique aux lignes qui passent à « Régularisé », et à celles qui le sont déjà sans date. Une ligne déjà "
            "datée garde sa date.") in _texte(page)
    avant = _dossier(db_test, REG_M)
    html = _texte(_poster(app_test, _champs(page), date_reg=f'{ANNEE + 1}-06-10'))
    assert _dossier(db_test, REG_M) == dict(avant, date_reg=f'{ANNEE + 1}-06-10')
    assert f'Date du 10/06/{ANNEE + 1} ajoutée à : MARTIN.' in html

def test_g25_journal_en_echec_la_reprise_est_annulee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 11, 12000)
    _dossier_saisi(db_test, MARTIN, 144000, 150000, date_reg=f'{ANNEE + 1}-03-15', date_envoi=f'{ANNEE + 1}-02-20')
    _sql(db_test, 'UPDATE regularisations_charges SET archive = 1 WHERE id_reg = ?', (REG_M,))
    _sql(db_test, "CREATE TRIGGER panne_journal BEFORE INSERT ON journal_audit WHEN NEW.entite_type = "
                  "'regularisation' BEGIN SELECT RAISE(ABORT, 'journal en panne'); END")
    avant = _dossier(db_test, REG_M)
    champs = _champs(_page(app_test))
    champs[f'cr_{MARTIN}'] = ['1500.00']
    try:
        assert app_test.post('/regularisation/guide', data=champs).status_code == 500
    except sqlite3.DatabaseError:
        pass
    assert _dossier(db_test, REG_M) == avant and avant['archive'] == 1

def test_navigateur_ligne_neuve_non_touchee_ne_bloque_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    resultats = _jouer_navigateur(_page(app_test), [
        {'ligne': MARTIN, 'poser': {}},
        {'ligne': MARTIN, 'poser': {f'cr_{MARTIN}': '0'}},
    ])
    assert [r['envoi'] for r in resultats] == [True, False]

def test_g5_formulaire_reaffiche_montre_la_base_pour_un_dossier_modifie_ailleurs(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_corrige(db_test)
    _locataire(db_test, DURAND, 12, 10000)
    _dossier_saisi(db_test, DURAND, 120000, 90000)
    _sql(db_test, "INSERT INTO regularisation_lignes (id_reg, poste, quote_part_locataire, montant_total_syndic, "
                  "recuperable, ordre) VALUES (?, 'ascenseur', 90000, 90000, 1, 0)", (REG_D,))
    champs = _champs(_page(app_test))
    _sql(db_test, 'UPDATE regularisations_charges SET charges_reelles = 153000, ecart = 9000 WHERE id_reg = ?', (REG_M,))
    html = _poster(app_test, champs, **{f'cr_{DURAND}': '555.00'})
    assert 'Ventilation détaillée non remplacée' in _texte(html)
    assert _champs(html)[f'cr_{MARTIN}'] == ['1530.00']
    assert _dossier(db_test, REG_M)['charges_reelles'] == 153000

def _petit(db):
    _locataire(db, PETIT, 12, 0)
    _locataire(db, DURAND, 12, 10000)
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive) VALUES ('DEP-V11-P', ?, 'Entretien et réparations', 'Chaudière', 30000, ?, ?, 1, 0)",
         (f'{ANNEE}-06-01', SOC, f'BIEN-{PETIT}'))

def test_g6_champ_vide_sans_provision_ne_cree_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _petit(db_test)
    champs = _champs(_page(app_test))
    assert champs[f'cr_{PETIT}'] == ['']
    html = _texte(_poster(app_test, champs, **{f'cr_{DURAND}': '1300.00'}))
    assert _nb_dossiers(db_test, PETIT) == 0
    assert _nb_dossiers(db_test, DURAND) == 1
    assert 'Montant à saisir pour' not in html, 'ni note ni « Régularisé » : rien à dire'

def test_g6_champ_vide_avec_une_note_nomme_le_locataire(app_test, db_test):
    """Documentation retirée de la version publique."""
    _petit(db_test)
    html = _texte(_poster(app_test, _champs(_page(app_test)),
                          **{f'notes_{PETIT}': 'relancer le syndic', f'cr_{DURAND}': '1300.00'}))
    assert "Montant à saisir pour : PETIT. Rien n'a été créé pour ce locataire." in html
    assert _nb_dossiers(db_test, PETIT) == 0 and _nb_dossiers(db_test, DURAND) == 1
    assert 'relancer le syndic' in html, 'la saisie est réaffichée'
    assert f'1 régularisation(s) créée(s), 0 mise(s) à jour pour {ANNEE} — celles-là sont bien enregistrées.' in html

def test_g6_dossier_sans_provision_champ_vide_n_est_pas_mis_a_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    _petit(db_test)
    _dossier_saisi(db_test, PETIT, 0, 30000)
    avant = _dossier(db_test, REG_P)
    html = _texte(_poster(app_test, _champs(_page(app_test)), **{f'cr_{PETIT}': ''}))
    assert _dossier(db_test, REG_P) == avant
    attendu = f"Montant vidé pour : PETIT. Le dossier garde {montant_fr(30000)} ; tapez 0 pour l'enregistrer à 0 €."
    assert attendu in html

def test_g7_zero_tape_est_enregistre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _petit(db_test)
    _poster(app_test, _champs(_page(app_test)), **{f'cr_{PETIT}': '0'})
    ligne = _dossier(db_test, REG_P)
    assert (ligne['charges_appelees'], ligne['charges_reelles']) == (0, 0)

def test_g8_la_date_ne_va_qu_aux_lignes_regularisees(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    premier, second = f'{ANNEE + 1}-03-15', f'{ANNEE + 1}-06-10'
    _poster(app_test, _champs(_page(app_test)), date_reg=premier,
            **{f'cr_{MARTIN}': '1300.00', f'statut_{MARTIN}': 'Régularisé', f'cr_{DURAND}': '900.00'})
    assert _dossier(db_test, REG_M)['date_reg'] == premier
    assert _dossier(db_test, REG_D)['date_reg'] == ''
    page = _page(app_test)
    assert f'Date : 15/03/{ANNEE + 1}' in page
    assert "Une ligne déjà datée garde sa date." in _texte(page)
    martin = _dossier(db_test, REG_M)
    _poster(app_test, _champs(page), date_reg=second, **{f'statut_{DURAND}': 'Régularisé'})
    assert _dossier(db_test, REG_D)['date_reg'] == second
    assert _dossier(db_test, REG_M) == martin

@pytest.mark.parametrize('en_tete, attendue', [(f'{ANNEE + 1}-06-10', f'{ANNEE + 1}-06-10'),
                                               ('', f'{ANNEE + 1}-03-15')])
def test_g9_brouillon_date_qui_devient_regularise(app_test, db_test, en_tete, attendue):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 130000, date_reg=f'{ANNEE + 1}-03-15')
    _poster(app_test, _champs(_page(app_test)), date_reg=en_tete, **{f'statut_{MARTIN}': 'Régularisé'})
    ligne = _dossier(db_test, REG_M)
    assert (ligne['statut'], ligne['date_reg']) == ('Régularisé', attendue)

def test_date_envoyee_reste_apres_un_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    html = _poster(app_test, _champs(_page(app_test)), date_reg=f'{ANNEE + 1}-03-15', **{f'cr_{MARTIN}': '0'})
    assert 'Enregistrement bloqué' in _texte(html)
    assert _champs(html)['date_reg'] == [f'{ANNEE + 1}-03-15']

def _martin_ventile_puis_depense(db, appelees=120000):
    """Documentation retirée de la version publique."""
    _locataire(db, MARTIN, 12, 10000)
    _dossier_saisi(db, MARTIN, appelees, 120000)
    _sql(db, "INSERT INTO regularisation_lignes (id_reg, poste, quote_part_locataire, montant_total_syndic, "
             "recuperable, ordre) VALUES (?, 'ascenseur', 90000, 90000, 1, 0)", (REG_M,))
    for id_dep, montant in (('DEP-V11-1', 30000), ('DEP-V11-2', 10000)):
        _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                 "recuperable, archive) VALUES (?, ?, 'Entretien et réparations', 'Chaudière', ?, ?, ?, 1, 0)",
             (id_dep, f'{ANNEE}-06-01', montant, SOC, f'BIEN-{MARTIN}'))

def _lignes_ventilation(db):
    return _sql(db, 'SELECT * FROM regularisation_lignes WHERE id_reg = ?', (REG_M,))

def test_g10_depense_ajoutee_apres_coup_la_ligne_intacte_n_est_pas_refusee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_ventile_puis_depense(db_test)
    avant, lignes = _dossier(db_test, REG_M), _lignes_ventilation(db_test)
    page = _page(app_test)
    texte = ' '.join(_texte(page).split())
    phrase = f'Le total proposé est maintenant de {montant_fr(130000)} (enregistré : {montant_fr(120000)}).'
    assert ' '.join(phrase.split()) in texte
    wrap = BeautifulSoup(page, 'html.parser').find(id=f'remplacer_ventilation_wrap_{MARTIN}')
    assert 'd-none' in wrap['class']
    html = _texte(_poster(app_test, _champs(page)))
    assert 'Ventilation détaillée non remplacée' not in html
    assert _dossier(db_test, REG_M) == avant and _lignes_ventilation(db_test) == lignes

def test_g11_zero_enregistre_avec_provisions_renvoye_tel_quel(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 0)
    avant = _dossier(db_test, REG_M)
    champs = _champs(_page(app_test))
    assert champs[f'cr_{MARTIN}'] == ['0.00'] and f'confirmer_zero_{MARTIN}' not in champs
    html = _texte(_poster(app_test, champs))
    assert 'Enregistrement bloqué' not in html and 'ignorée(s)' not in html
    assert _dossier(db_test, REG_M) == avant

def test_g12_double_envoi_de_la_meme_page_de_creation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    champs = _champs(_page(app_test))
    champs[f'cr_{MARTIN}'] = ['1300.00']
    _poster(app_test, champs)
    premier = _dossier(db_test, REG_M)
    html = _poster(app_test, champs)
    assert _nb_dossiers(db_test, MARTIN) == 1 and _dossier(db_test, REG_M) == premier
    assert 'Inchangée' in html
    assert "Aucune ligne modifiée : rien n'a été enregistré." in _texte(html)

def _visible(html):
    return ' '.join(BeautifulSoup(html, 'html.parser').get_text().split())

def test_g13_regularise_refuse_tant_que_le_detail_ne_donne_pas_le_total(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_ventile_puis_depense(db_test)
    _locataire(db_test, DURAND, 12, 10000)
    avant, lignes = _dossier(db_test, REG_M), _lignes_ventilation(db_test)
    html = _poster(app_test, _champs(_page(app_test)), date_reg=f'{ANNEE + 1}-06-10',
                   **{f'statut_{MARTIN}': 'Régularisé', f'cr_{DURAND}': '1300.00'})
    attendu = (f'Statut « Régularisé » refusé pour : MARTIN. Le détail donne {montant_fr(130000)}, le dossier est '
               f'enregistré à {montant_fr(120000)}. Ouvrez la fiche pour mettre le détail à jour.')
    assert ' '.join(attendu.split()) in _visible(html)
    soupe = BeautifulSoup(html, 'html.parser')
    assert any(f'locataire={MARTIN}' in a['href'] and a.get_text() == 'Ouvrez la fiche'
               for a in soupe.find_all('a', href=True))
    assert _dossier(db_test, REG_M) == avant and _lignes_ventilation(db_test) == lignes
    assert _dossier(db_test, REG_D)['charges_reelles'] == 130000

def test_g14_regularise_accepte_quand_le_detail_donne_le_total(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_ventile_puis_depense(db_test)
    _sql(db_test, "DELETE FROM depenses WHERE id_depense = 'DEP-V11-2'")
    _poster(app_test, _champs(_page(app_test)), date_reg=f'{ANNEE + 1}-06-10', **{f'statut_{MARTIN}': 'Régularisé'})
    ligne = _dossier(db_test, REG_M)
    assert (ligne['statut'], ligne['charges_reelles'], ligne['date_reg']) == ('Régularisé', 120000, f'{ANNEE + 1}-06-10')

def test_g19_un_autre_montant_tape_garde_le_refus_de_ventilation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_ventile_puis_depense(db_test)
    _sql(db_test, "DELETE FROM depenses WHERE id_depense = 'DEP-V11-2'")
    avant, lignes = _dossier(db_test, REG_M), _lignes_ventilation(db_test)
    html = _poster(app_test, _champs(_page(app_test)), date_reg=f'{ANNEE + 1}-06-10',
                   **{f'cr_{MARTIN}': '5000.00', f'statut_{MARTIN}': 'Régularisé'})
    assert 'Ventilation détaillée non remplacée' in _texte(html)
    assert 'Statut « Régularisé » refusé' not in _texte(html)
    wrap = BeautifulSoup(html, 'html.parser').find(id=f'remplacer_ventilation_wrap_{MARTIN}')
    assert wrap is not None and 'd-none' not in wrap['class']
    assert _dossier(db_test, REG_M) == avant and _lignes_ventilation(db_test) == lignes

@pytest.mark.parametrize('statut, date_attendue', [('A régulariser', ''), ('Régularisé', f'{ANNEE + 1}-06-10')])
def test_g15_g16_dossier_archive_ressaisi_les_anciennes_dates_sont_effacees_et_dites(app_test, db_test, statut,
                                                                                     date_attendue):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 11, 12000)
    _dossier_saisi(db_test, MARTIN, 144000, 150000, date_reg=f'{ANNEE + 1}-03-15', date_envoi=f'{ANNEE + 1}-02-20')
    _sql(db_test, 'UPDATE regularisations_charges SET archive = 1, delai_legal_respecte = 1 WHERE id_reg = ?', (REG_M,))
    html = _poster(app_test, _champs(_page(app_test)), date_reg=f'{ANNEE + 1}-06-10',
                   **{f'cr_{MARTIN}': '1500.00', f'statut_{MARTIN}': statut})
    ligne = _dossier(db_test, REG_M)
    assert (ligne['date_reg'], ligne['date_envoi_decompte'], ligne['delai_legal_respecte']) == (date_attendue, '', None)
    dates = f'régularisation le 15/03/{ANNEE + 1}, envoi du décompte le 20/02/{ANNEE + 1}'
    assert (f'Dossier supprimé repris pour : MARTIN. Anciennes dates effacées : {dates} (gardées dans le journal des '
            'actions).') in _texte(html)
    journal = _sql(db_test, "SELECT description FROM journal_audit WHERE entite_type = 'regularisation' AND "
                            "entite_id = ? AND type_action = 'REACTIVER'", (REG_M,))
    assert len(journal) == 1
    for attendu in (dates, montant_fr(150000), montant_fr(6000)):
        assert attendu in journal[0]['description']

def test_g17_total_enregistre_inchange_jamais_refuse_pour_la_ventilation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_ventile_puis_depense(db_test)
    lignes = _lignes_ventilation(db_test)
    html = _texte(_poster(app_test, _champs(_page(app_test)), **{f'notes_{MARTIN}': 'vu avec le syndic'}))
    ligne = _dossier(db_test, REG_M)
    assert (ligne['notes'], ligne['charges_reelles'], ligne['statut']) == ('vu avec le syndic', 120000, 'A régulariser')
    assert _lignes_ventilation(db_test) == lignes
    assert 'Ventilation détaillée non remplacée' not in html and 'remplacer_ventilation_' not in html

def test_g18_dossier_archive_date_ressaisi_regularise_sans_date_est_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 11, 12000)
    _dossier_saisi(db_test, MARTIN, 144000, 150000, date_reg=f'{ANNEE + 1}-03-15')
    _sql(db_test, 'UPDATE regularisations_charges SET archive = 1 WHERE id_reg = ?', (REG_M,))
    avant = _dossier(db_test, REG_M)
    html = _poster(app_test, _champs(_page(app_test)), date_reg='',
                   **{f'cr_{MARTIN}': '1500.00', f'statut_{MARTIN}': 'Régularisé'})
    assert 'Le statut « Régularisé » demande une date' in _texte(html)
    assert _dossier(db_test, REG_M) == avant and avant['archive'] == 1

RIEN = "Aucune ligne modifiée : rien n'a été enregistré."

def test_g26_la_date_en_tete_ne_va_pas_a_un_dossier_que_la_page_ne_montrait_plus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 130000, 'Régularisé')
    champs = _champs(_page(app_test))
    _sql(db_test, 'UPDATE regularisations_charges SET charges_reelles = 135000, ecart = 15000 WHERE id_reg = ?', (REG_M,))
    avant = _dossier(db_test, REG_M)
    _poster(app_test, champs, date_reg=f'{ANNEE + 1}-06-10',
            **{f'cr_{DURAND}': '900.00', f'statut_{DURAND}': 'Régularisé'})
    assert _dossier(db_test, REG_M) == avant and avant['date_reg'] == ''
    assert _dossier(db_test, REG_D)['date_reg'] == f'{ANNEE + 1}-06-10'

def test_g27_un_envoi_qui_ne_change_rien_le_dit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    html = _texte(_poster(app_test, _champs(_page(app_test))))
    assert RIEN in html
    assert _nb_dossiers(db_test, MARTIN) == 0
    temoin = _texte(_poster(app_test, _champs(_page(app_test)), **{f'cr_{MARTIN}': '1300.00'}))
    assert RIEN not in temoin and _nb_dossiers(db_test, MARTIN) == 1

PAS_DE_MONTANT = 'Pas encore de montant pour : '

def test_g28_un_locataire_laisse_sans_montant_est_nomme(app_test, db_test):
    """Documentation retirée de la version publique."""
    _petit(db_test)
    _locataire(db_test, MARTIN, 12, 10000)
    visible = _visible(_poster(app_test, _champs(_page(app_test)), **{f'cr_{DURAND}': '1300.00'}))
    assert f"{PAS_DE_MONTANT}MARTIN. Rien n'a été enregistré pour ce locataire." in visible
    assert visible.count(PAS_DE_MONTANT) == 1
    assert _nb_dossiers(db_test, DURAND) == 1
    assert (_nb_dossiers(db_test, MARTIN), _nb_dossiers(db_test, PETIT)) == (0, 0)

def test_g28_bis_plusieurs_noms_et_pas_celui_dont_le_dossier_est_ne_ailleurs(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    champs = _champs(_page(app_test))
    visible = _visible(_poster(app_test, champs))
    assert f"{PAS_DE_MONTANT}DURAND, MARTIN. Rien n'a été enregistré pour ces locataires." in visible
    _dossier_saisi(db_test, MARTIN, 120000, 130000)
    visible = _visible(_poster(app_test, champs))
    assert f"{PAS_DE_MONTANT}DURAND. Rien n'a été enregistré pour ce locataire." in visible

def test_g28_ter_pas_au_reaffichage_apres_un_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    visible = _visible(_poster(app_test, _champs(_page(app_test)), date_reg='',
                               **{f'cr_{DURAND}': '1300.00', f'statut_{DURAND}': 'Régularisé'}))
    assert PAS_DE_MONTANT not in visible and _nb_dossiers(db_test, DURAND) == 0

_FAUX_DOM = r"""
const entree = JSON.parse(require('fs').readFileSync(0, 'utf8'));
function classes(initiales) {
  const s = new Set(initiales);
  return {add: c => s.add(c), remove: c => s.delete(c), contains: c => s.has(c)};
}
const elements = {};
for (const [id, e] of Object.entries(entree.elements)) {
  elements[id] = {value: e.value, checked: e.checked, classList: classes(e.classes), textContent: '',
                  getAttribute: n => (n in e.attributs ? e.attributs[n] : null),
                  focus() {}, scrollIntoView() {}};
}
global.document = {
  getElementById: id => elements[id] || null,
  querySelectorAll: () => entree.montants.map(id => elements[id]),
  addEventListener() {},
};
(0, eval)(entree.script);
const resultats = [];
for (const geste of entree.gestes) {
  for (const [id, valeur] of Object.entries(geste.poser)) elements[id].value = valeur;
  toggleRemplacerVentilation(geste.ligne);
  const caseVentilation = elements['remplacer_ventilation_wrap_' + geste.ligne];
  resultats.push({envoi: validerAvantEnvoi({preventDefault() {}}),
                  cachee: caseVentilation ? caseVentilation.classList.contains('d-none') : null});
}
process.stdout.write(JSON.stringify(resultats));
"""

def _jouer_navigateur(html, gestes):
    node = shutil.which('node')
    assert node, 'Node est introuvable : ce verrou exécute le JavaScript réellement rendu.'
    soupe = BeautifulSoup(html, 'html.parser')
    elements = {}
    for balise in soupe.find_all(id=True):
        if balise.name == 'select':
            choisie = next((o for o in balise.find_all('option') if o.has_attr('selected')), balise.find('option'))
            valeur = choisie['value']
        elif balise.name == 'textarea':
            valeur = balise.get_text()
        else:
            valeur = balise.get('value', '')
        attributs = {n: v for n, v in balise.attrs.items() if isinstance(v, str)}
        elements[balise['id']] = {'value': valeur, 'checked': balise.has_attr('checked'),
                                  'classes': balise.get('class', []), 'attributs': attributs}
    montants = [i['id'] for i in soupe.select('input.charges-reelles')]
    script = next(s.string for s in soupe.find_all('script') if 'function validerAvantEnvoi' in (s.string or ''))
    entree = {'elements': elements, 'montants': montants, 'script': script, 'gestes': gestes}
    sortie = subprocess.run([node, '-e', _FAUX_DOM], input=json.dumps(entree), capture_output=True, encoding='utf-8',
                            timeout=60)
    assert sortie.returncode == 0, sortie.stderr
    return json.loads(sortie.stdout)

def test_navigateur_ligne_enregistree_a_zero_et_laissee_telle_quelle(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 0)
    resultats = _jouer_navigateur(_page(app_test), [
        {'ligne': MARTIN, 'poser': {}},
        {'ligne': MARTIN, 'poser': {f'notes_{MARTIN}': 'changée'}},
        {'ligne': MARTIN, 'poser': {f'notes_{MARTIN}': '', f'statut_{MARTIN}': 'Régularisé'}},
    ])
    assert [r['envoi'] for r in resultats] == [True, False, False]

def test_navigateur_case_de_remplacement_cachee_au_montant_enregistre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_ventile_puis_depense(db_test)
    resultats = _jouer_navigateur(_page(app_test), [
        {'ligne': MARTIN, 'poser': {}},
        {'ligne': MARTIN, 'poser': {f'statut_{MARTIN}': 'Régularisé'}},
        {'ligne': MARTIN, 'poser': {f'statut_{MARTIN}': 'A régulariser'}},
        {'ligne': MARTIN, 'poser': {f'cr_{MARTIN}': '1250.00'}},
        {'ligne': MARTIN, 'poser': {f'cr_{MARTIN}': '1300.00'}},
    ])
    assert [r['cachee'] for r in resultats] == [True, True, True, False, True]
