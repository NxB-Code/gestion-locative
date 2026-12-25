"""Documentation retirée de la version publique."""
import ast
import html
import os
import re
import sqlite3
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pytest
from flask import url_for

import db.backup as backup
import db.recovery_bundle as rb
from db import core
from services.refus_metier import RefusMetier

LUNDI, MARDI, MERCREDI = datetime(2027, 1, 4, 9, 30), datetime(2027, 1, 5, 9, 0), datetime(2027, 1, 6, 9, 0)

def _derniere(db_path, valeur):
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("DELETE FROM parametres WHERE cle = 'derniere_sauvegarde_auto'")
        if valeur is not None:
            conn.execute("INSERT INTO parametres (cle, valeur) VALUES ('derniere_sauvegarde_auto', ?)", (valeur,))
        conn.commit()

@pytest.fixture
def copies(db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(core, 'BACKUP_DIR', str(tmp_path / 'copies'))
    _derniere(db_test, None)
    backup.reset_backup_auto_garde_fou_pour_tests()

    def pages(*instants):
        faites = 0
        for instant in instants:
            if instant is None:
                backup.reset_backup_auto_garde_fou_pour_tests()
                continue
            monkeypatch.setattr(backup, 'heure_sauvegarde', lambda valeur=instant: valeur)
            faites += backup.backup_db_auto(intervalle_secondes=86400) is not None
        return faites

    yield pages
    backup.reset_backup_auto_garde_fou_pour_tests()

@pytest.mark.parametrize('instants, attendu', [
    ((LUNDI, MARDI), 2),
    ((datetime(2027, 1, 4, 9, 0), datetime(2027, 1, 4, 23, 30)), 1),
    ((LUNDI, MARDI, MERCREDI), 3),
    ((datetime(2027, 1, 4, 18, 0), None, datetime(2027, 1, 5, 8, 0)), 2),
    ((datetime(2027, 1, 4, 8, 0), None, datetime(2027, 1, 4, 19, 0)), 1),
], ids=['lendemain', 'meme_jour', 'trois_jours', 'rouvert_le_lendemain', 'rouvert_le_meme_jour'])
def test_d1_une_copie_par_jour_d_utilisation(copies, instants, attendu):
    assert copies(*instants) == attendu

@pytest.mark.parametrize('en_base', ['illisible', datetime(2027, 1, 6, 8, 0).isoformat()],
                         ids=['date_illisible', 'horloge_reculee'])
def test_d1_date_inattendue_en_base_une_seule_copie(copies, db_test, en_base):
    _derniere(db_test, en_base)
    assert copies(MARDI, MARDI, MARDI) == 1

def test_d1_cinquante_pages_en_meme_temps_apres_minuit(copies, db_test, monkeypatch):
    _derniere(db_test, LUNDI.isoformat())
    monkeypatch.setattr(backup, 'heure_sauvegarde', lambda: datetime(2027, 1, 5, 0, 1))
    faites = []
    fils = [threading.Thread(target=lambda: faites.append(backup.backup_db_auto())) for _ in range(50)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join()
    assert len(faites) == 50 and len([f for f in faites if f is not None]) == 1

def _page_sauvegardes(app_test):
    with app_test.application.test_request_context():
        adresse = url_for('parametres.backup')
    return html.unescape(app_test.get(adresse).get_data(as_text=True))

@pytest.mark.parametrize('derniere, a_jour', [(datetime(2027, 1, 5, 0, 5), True), (datetime(2027, 1, 4, 23, 0), False)],
                         ids=['aujourd_hui', 'hier_soir'])
def test_d1_bandeau_selon_le_jour_sans_heure_prevue(app_test, db_test, monkeypatch, derniere, a_jour):
    _derniere(db_test, derniere.isoformat())
    monkeypatch.setattr(backup, 'heure_sauvegarde', lambda: datetime(2027, 1, 5, 9, 0))
    page = _page_sauvegardes(app_test)
    assert ('Sauvegarde automatique à jour.' in page) is a_jour
    assert 'Prochaine sauvegarde' not in page and '24 heures' not in page
    assert 'une copie par jour d' in page

CLE = 'cle-fictive-chasse3'
CITES = ['Application_Gestion_Locative/services/modele.xyz', 'services/autre.abc', '../hors.txt', '/racine/x.txt',
         'C:/x.txt', 'données/gestion.db', 'donnees/note.txt', 'uploads/p.bin', '.env', '.secret_key', 'services/absent.xyz',
         'REPRENDRE.txt', 'MANIFESTE.txt', 'db/__pycache__/x.pyc']
ATTENDUS = {'app.py', 'bareme.csv', 'db/calendrier.csv', 'services/modele.xyz', 'services/autre.abc'}

def _manifeste(cites):
    return ('sha: fictif\ndate: 2027-01-04 09:00:00\nfichiers: %d\n---\n' % len(cites)
            + ''.join('%s  %s\n' % ('0' * 64, nom) for nom in cites)).encode('utf-8')

def _logiciel(dossier, manifeste):
    for nom in ('app.py', 'bareme.csv', 'db/calendrier.csv', 'services/modele.xyz', 'services/autre.abc',
                'services/non_cite.xyz', 'données/gestion.db', 'donnees/note.txt', 'uploads/p.bin', 'REPRENDRE.txt',
                'db/__pycache__/x.pyc'):
        chemin = dossier / nom
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(b'fictif ' + nom.encode('utf-8'))
    (dossier / '.secret_key').write_bytes(CLE.encode('utf-8'))
    (dossier.parent / 'hors.txt').write_bytes(b'hors du logiciel')
    if manifeste is not None:
        (dossier / 'MANIFESTE.txt').write_bytes(manifeste)
    return dossier

def _retenus(dossier):
    return {p.relative_to(dossier).as_posix() for p in rb._code_files(dossier)}

def test_d2_csv_et_fichiers_cites_par_le_manifeste_avec_les_garde_fous(tmp_path):
    assert _retenus(_logiciel(tmp_path / 'logiciel', _manifeste(CITES))) == ATTENDUS

@pytest.mark.parametrize('manifeste', [None, b'\xff\xfe illisible', b'sans la ligne de separation\n'],
                         ids=['sans', 'octets_illisibles', 'sans_separation'])
def test_d2_sans_manifeste_lisible_la_regle_et_les_csv(tmp_path, manifeste):
    assert _retenus(_logiciel(tmp_path / 'logiciel', manifeste)) == {'app.py', 'bareme.csv', 'db/calendrier.csv'}

@pytest.fixture
def sauvegarde(tmp_path, db_test, monkeypatch):
    origine = _logiciel(tmp_path / 'origine', _manifeste(CITES))
    autorisee = tmp_path / 'autorisee'
    autorisee.mkdir()
    monkeypatch.setattr(rb, '_racine_restauration', lambda: os.path.realpath(autorisee))
    monkeypatch.setattr(core, 'BASE_DIR', str(origine))
    return origine, autorisee, rb.creer_ensemble(tmp_path / 'sauvegardes', secret_key=CLE)

def test_d2_le_dossier_restaure_a_les_memes_fichiers(sauvegarde):
    origine, autorisee, archive = sauvegarde
    neuf = Path(rb.restaurer_ensemble(archive, autorisee / 'neuf'))
    for nom in ATTENDUS | {'MANIFESTE.txt'}:
        assert (neuf / nom).read_bytes() == (origine / nom).read_bytes(), nom

def test_d2_un_csv_modifie_fait_refuser_la_restauration(sauvegarde):
    origine, autorisee, archive = sauvegarde
    (origine / 'db' / 'calendrier.csv').write_bytes(b'une autre date')
    with pytest.raises(RefusMetier, match="Réinstallez d'abord la version"):
        rb.restaurer_ensemble(archive, autorisee / 'neuf')
    assert list(autorisee.iterdir()) == []

VERSION_N, VERSION_N1 = 'aaaa1111' * 5, 'bbbb2222' * 5

def _installer_version(dossier, version, code):
    """Documentation retirée de la version publique."""
    (dossier / 'app.py').write_bytes(code)
    if version is None:
        (dossier / 'VERSION_LIVREE.txt').unlink(missing_ok=True)
    else:
        (dossier / 'VERSION_LIVREE.txt').write_text(version + '\n', encoding='utf-8')

@pytest.mark.parametrize('voulue, installee, phrases', [
    (VERSION_N, VERSION_N1, ['avec la version aaaa1111', 'a la version bbbb2222', '« MiseAJour_aaaa1111.zip »', 'clé USB']),
    (VERSION_N, None, ['avec la version aaaa1111', 'a une autre version', '« MiseAJour_aaaa1111.zip »']),
    (None, VERSION_N1, ["Réinstallez d'abord la version qui l'a faite"]),
    (VERSION_N, VERSION_N, ['même version (aaaa1111)', "un fichier du logiciel n'est plus le même"]),
], ids=['n_puis_n_plus_1', 'version_inconnue_ici', 'ancien_ensemble', 'fichier_modifie'])
def test_d2_une_sauvegarde_ne_se_rouvre_qu_avec_sa_version_et_le_refus_la_nomme(tmp_path, db_test, monkeypatch, voulue, installee,
                                                                               phrases):
    logiciel = _logiciel(tmp_path / 'logiciel', _manifeste(CITES))
    autorisee = tmp_path / 'autorisee'
    autorisee.mkdir()
    monkeypatch.setattr(rb, '_racine_restauration', lambda: os.path.realpath(autorisee))
    monkeypatch.setattr(core, 'BASE_DIR', str(logiciel))
    _installer_version(logiciel, voulue, b'code de la sauvegarde')
    archive = rb.creer_ensemble(tmp_path / 'sauvegardes', secret_key=CLE)
    _installer_version(logiciel, installee, b'autre code')
    with pytest.raises(RefusMetier) as refus:
        rb.restaurer_ensemble(archive, autorisee / 'neuf')
    texte = str(refus.value)
    assert [p for p in phrases if p not in texte] == [], texte
    assert ('MiseAJour' in texte) == (voulue is not None and voulue != installee) and list(autorisee.iterdir()) == []
    _installer_version(logiciel, voulue, b'code de la sauvegarde')
    assert (Path(rb.restaurer_ensemble(archive, autorisee / 'neuf')) / 'app.py').read_bytes() == b'code de la sauvegarde'

def test_d2_une_version_fantaisiste_dans_l_ensemble_n_est_jamais_affichee():
    assert [rb._version_courte(v) for v in (None, '', 'abc', '<b>aaaa1111', 12345678901, VERSION_N)] == ['', '', '', '', '12345678', 'aaaa1111']

def test_d2_l_ecran_dit_que_la_version_compte(app_test, db_test):
    page = _page_sauvegardes(app_test)
    assert 'ne se rouvre qu’avec la version du logiciel qui l’a fait' in page and 'chaque fichier « MiseAJour » reçu' in page

@pytest.mark.parametrize('dossiers, attendu', [
    (['Documents'], 'Documents/GL2027_Restauree'),
    (['Documents/GL2027_Restauree'], 'Documents/GL2027_Restauree_2'),
    (['Documents/GL2027_Restauree', 'Documents/GL2027_Restauree_2'], 'Documents/GL2027_Restauree_3'),
    (['OneDrive/Documents'], 'OneDrive/Documents/GL2027_Restauree'),
    ([], ''),
], ids=['documents', 'deja_pris', 'deux_fois_pris', 'onedrive', 'sans_documents'])
def test_d3_le_dossier_propose_est_accepte_et_n_existe_pas(app_test, tmp_path, monkeypatch, dossiers, attendu):
    maison = tmp_path / 'maison'
    maison.mkdir()
    for nom in dossiers:
        (maison / nom).mkdir(parents=True)
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: maison))
    monkeypatch.delenv('OneDrive', raising=False)
    propose = rb.dossier_propose()
    if attendu:
        assert Path(propose) == Path(os.path.realpath(maison)) / attendu
        assert rb._nouveau_dossier_autorise(propose) == Path(propose) and not Path(propose).exists()
    else:
        assert propose == ''
    page = _page_sauvegardes(app_test)
    champ = page.split('name="nouveau_dossier"', 1)[1].split('>', 1)[0]
    assert f'value="{propose}"' in champ and 'placeholder' not in champ
    assert 'Dans votre dossier Documents. Il ne doit pas exister encore.' in page

RACINE = Path(rb.__file__).resolve().parent.parent
DOCUMENTS_REMIS = [f'templates/{nom}.html' for nom in (
    '_quittance_blocs', 'quittance_pdf', 'quittance_apercu', 'quittance_trimestrielle', 'quittance_annuelle', 'avis_apercu',
    'avis_emis_copie', 'bail_apercu', 'acte_reconduction_tacite_apercu', 'regularisation_notice',
    'regularisation_decompte_locataire_pdf', '_mention_art23_decompte', 'dg_lettre_restitution', 'dg_restitution_apercu',
    'revision_lettre', 'relance_pdf', 'relance_apercu', 'locataire_sortie_bilan_pdf', 'edl_pdf')]
DOCUMENTS_REMIS.append('services/generation_bail.py')
EXCEPTION = "{{ lg['notes'] or '' }}"

@pytest.mark.parametrize('chemin', DOCUMENTS_REMIS)
def test_n_aucun_document_remis_ne_lit_un_champ_de_notes(chemin):
    source = (RACINE / chemin).read_text(encoding='utf-8').replace(EXCEPTION, '')
    if chemin.endswith('.py'):
        source = ast.unparse(ast.parse(source))
    assert re.findall(r"""(?:\[|get\()\s*['"]notes['"]|\.notes\b""", source) == []

def test_n_les_ecrans_disent_ce_qui_s_imprime():
    def lire(nom):
        return (RACINE / 'templates' / nom).read_text(encoding='utf-8')

    assert 'Jamais imprimées.' in lire('bail_modifier_brouillon.html') and 'Jamais imprimées.' in lire('locataires_form.html')
    assert 'Imprimée sur le décompte' in lire('regularisation_form.html')
    assert EXCEPTION in lire('regularisation_decompte_locataire_pdf.html')
    bloc = lire('locataire_sortie_bilan.html').split("{% if rest['notes'] %}", 1)[1].split('{% endif %}', 1)[0]
    assert 'd-print-none' in bloc and 'Notes internes' in bloc

@pytest.mark.parametrize('ouverture, paye_fevrier, mois_jour, attendu', [
    (0, 0, '2027-01', 0), (0, 0, '2027-02', 70000), (10000, 0, '2027-01', 10000), (10000, 0, '2027-02', 80000),
    (0, 5000, '2027-01', -5000),
    (0, 70000, '2027-01', -70000), (0, 70000, '2027-02', 0),
], ids=['janvier', 'fevrier', 'arriere_janvier', 'arriere_fevrier', 'trop_percu', 'avance_janvier', 'avance_fevrier'])
def test_a4_l_apercu_ne_reclame_pas_un_loyer_a_venir(ouverture, paye_fevrier, mois_jour, attendu):
    from types import SimpleNamespace
    from db.ventilation_loyers import document_du_mois

    def ligne(rang, paye):
        return SimpleNamespace(id_transaction=f'T{rang}', mois=f'2027-0{rang}', impute=paye, reste_loyer=70000 - paye,
                               appele_propre=70000, impute_ouverture=0, versement_ouverture=0, reste_remboursement=0,
                               encaisse_rattache=paye, remise=0, date_remise='')

    mois = [ligne(1, 70000), ligne(2, paye_fevrier), ligne(3, 0)]
    ventilation = SimpleNamespace(mois=mois, solde_net=ouverture + sum(m.reste_loyer for m in mois), credit=0)
    assert document_du_mois(ventilation, 'T1', mois_jour=mois_jour)['solde_compte'] == attendu

def _trimestriel(db_test, ident='loc_tri'):
    """Documentation retirée de la version publique."""
    _executer_sql = [
        ("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_tri', 'SCI TRI', 0)", ()),
        ("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)"
         " VALUES ('bien_tri', 'soc_tri', 'Adresse fictive A', 40.0, 0)", ()),
        ("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire,"
         " loyer_hc_bail, charges_bail, archive, periodicite_quittance)"
         " VALUES (?, 'bien_tri', 'Fictif tri', '2025-01-01', 'Actif', 70000, 0, 0, 'Trimestrielle')", (ident,))]
    for mois in ('2026-01', '2026-02'):
        _executer_sql.append((
            "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
            " total_appele, total_encaisse_reel, date_encaissement, statut_paiement, type_document, archive)"
            " VALUES (?, ?, ?, 70000, 0, 70000, 70000, ?, 'Soldé', 'Quittance', 0)",
            (f'Q-{mois}', mois, ident, f'{mois}-05')))
    with closing(sqlite3.connect(db_test)) as conn:
        for sql, params in _executer_sql:
            conn.execute(sql, params)
        conn.commit()
    return ident

def test_a3_pas_de_quittance_d_un_trimestre_incomplet(app_test, db_test):
    ident = _trimestriel(db_test)
    for adresse in (f'/quittances/trimestrielle/{ident}?annee=2026&trimestre=1',
                    f'/quittances/trimestrielle/{ident}/pdf?annee=2026&trimestre=1'):
        reponse = app_test.get(adresse, follow_redirects=True)
        page = html.unescape(reponse.get_data(as_text=True))
        assert reponse.mimetype == 'text/html' and 'Aucun document pour ce trimestre' in page and 'mars 2026' in page
        assert 'Générer les loyers' in page

@pytest.mark.parametrize('pdf', ['', '/pdf'], ids=['ecran', 'pdf'])
@pytest.mark.parametrize('trimestre, lien', [(1, True), (3, False)], ids=['deux_mois_sur_trois', 'aucun_loyer'])
def test_a3_un_trimestre_sans_aucun_loyer_ne_propose_pas_d_en_creer(app_test, db_test, trimestre, lien, pdf):
    """Documentation retirée de la version publique."""
    ident = _trimestriel(db_test)
    reponse = app_test.get(f'/quittances/trimestrielle/{ident}{pdf}?annee=2026&trimestre={trimestre}')
    with app_test.session_transaction() as session:
        ((_, message),) = session['_flashes']
    message = html.unescape(str(message))
    assert reponse.status_code == 302 and ('/flux/generer' in message) is lien
    assert ("Aucun loyer pour ce trimestre : vérifiez le trimestre et l'année choisis." == message) is not lien

@pytest.mark.parametrize('depart, statut', [('2026-02-10', 200), ('2026-03-05', 302)], ids=['parti_en_fevrier', 'parti_en_mars'])
def test_a3_un_mois_d_apres_le_depart_ne_bloque_pas(app_test, db_test, depart, statut):
    """Documentation retirée de la version publique."""
    ident = _trimestriel(db_test)
    with closing(sqlite3.connect(db_test)) as conn:
        conn.execute("UPDATE locataires SET statut_locataire='Sorti', date_conge_locataire='2026-01-10', "
                     "date_expiration_bail='2028-12-31' WHERE id_locataire=?", (ident,))
        conn.execute("INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) "
                     "VALUES ('bien_tri', ?, '2025-01-01', ?)", (ident, depart))
        conn.commit()
    from db.quittances_periodicite import quittances_du_trimestre
    reponse, incomplets = app_test.get(f'/quittances/trimestrielle/{ident}?annee=2026&trimestre=1'), []
    lignes = quittances_du_trimestre(2026, 1, ident, incomplets)
    assert reponse.status_code == statut and (len(lignes), len(incomplets)) == ((1, 0) if statut == 200 else (0, 1))

@pytest.mark.parametrize('demande, titre', [('2027-01', 'Avis de janvier 2027'), ('2027-13', None), ('abc', None)],
                         ids=['mois_choisi', 'mois_13', 'illisible'])
def test_a1_la_liste_suit_le_mois_choisi(app_test, demande, titre):
    reponse = app_test.get(f'/avis?mois={demande}')
    page = html.unescape(reponse.get_data(as_text=True))
    assert reponse.status_code == 200 and 'Avis de ' in page
    if titre:
        assert titre in page
    else:
        sans_mois = html.unescape(app_test.get('/avis').get_data(as_text=True))
        titres = [re.findall(r'Avis de (.*) — locataires', p) for p in (page, sans_mois)]
        assert titres[0] == titres[1] and re.fullmatch(r'\w+ \d{4}', titres[1][0])
    assert demande == '2027-01' or demande not in page

FIGES_JUSTES = {'2026-01': (1000, 6124), '2026-02': (1000, 6124), '2026-03': (1000, 6123)}

def _ligne_de_la_liste(app_test, mois, identite='Preneur Fictif'):
    """Documentation retirée de la version publique."""
    from bs4 import BeautifulSoup
    reponse = app_test.get(f'/avis?mois={mois}')
    assert reponse.status_code == 200
    lignes = [tr for tr in BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').select('table tbody tr')
              if identite in tr.get_text()]
    assert len(lignes) == 1
    cases = [' '.join(td.get_text(' ').split()) for td in lignes[0].find_all('td')]
    return cases, [a['href'] for a in lignes[0].find_all('a', href=True)]

def _semer_local(db_path, trimestriel, figes=None):
    from tests.test_tvaloy_l2a1_periode import _semer_fictif
    _semer_fictif(db_path, figes or FIGES_JUSTES)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("UPDATE locataires SET jour_limite_paiement = 1, periodicite_avis = ?", ('trimestriel' if trimestriel else 'mensuel',))

        conn.execute("DELETE FROM flux_paiements_details")
        conn.execute("UPDATE flux_financiers SET total_encaisse_reel = 0, statut_paiement = 'En attente', date_encaissement = ''")
        conn.commit()

@pytest.mark.parametrize('mois', ['2026-01', '2026-03'])
def test_a2_bail_au_trimestre_la_ligne_est_celle_de_l_avis_ouvert(app_test, db_test, mois):
    """Documentation retirée de la version publique."""
    _semer_local(db_test, trimestriel=True)
    cases, liens = _ligne_de_la_liste(app_test, mois)
    assert 'Montants du trimestre 1T26' in cases[0]
    assert cases[2:8] == ['1 837,11 €', '240,00 €', '183,71 €', '2 260,82 €', 'Aucun report', '2 260,82 €']
    assert len(liens) == 1 and '/trimestre' in liens[0]
    avis = ' '.join(re.sub('<[^>]+>', ' ', html.unescape(app_test.get(liens[0]).get_data(as_text=True))).split())
    assert '2 260,82 €' in avis and '183,71 €' in avis

def test_a2_bail_au_mois_loyer_charges_et_tva_font_le_sous_total(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_local(db_test, trimestriel=False)
    cases, _ = _ligne_de_la_liste(app_test, '2026-01')
    assert 'Montants du trimestre' not in cases[0]
    assert cases[2:8] == ['612,37 €', '80,00 €', '61,24 €', '753,61 €', 'Aucun report', '753,61 €']

def test_a2_trimestre_incomplet_le_refus_nomme_le_mois_sans_montant(app_test, db_test):
    _semer_local(db_test, trimestriel=True)
    with closing(sqlite3.connect(db_test)) as conn:
        conn.execute("DELETE FROM flux_financiers WHERE mois_facturation = '2026-02'")
        conn.commit()
    cases, liens = _ligne_de_la_liste(app_test, '2026-01')
    assert len(cases) == 4 and 'février 2026' in cases[2] and '€' not in ' '.join(cases)
    assert len(liens) == 1 and '/trimestre' in liens[0]

def test_a2_avis_du_trimestre_deja_emis_avec_d_autres_montants(app_test, db_test, monkeypatch):
    import routes.locatif.avis as avis_module
    _semer_local(db_test, trimestriel=True)
    monkeypatch.setattr(avis_module, '_facture_et_copie', lambda *a: ({'id_societe': 'soc_l2a1'}, {'octets': b''}))
    monkeypatch.setattr(avis_module, 'refus_reedition', lambda facture, *quatre: 'change')
    cases, _ = _ligne_de_la_liste(app_test, '2026-01')
    assert "Avis du 1T26 déjà émis, avec d'autres montants que ceux du jour : ouvrez-le." in cases[2] and '€' not in ' '.join(cases)
    monkeypatch.setattr(avis_module, 'refus_reedition', lambda facture, *quatre: None)
    assert _ligne_de_la_liste(app_test, '2026-01')[0][5] == '2 260,82 €'

def test_a2_logement_a_quittance_trimestrielle_les_montants_sont_ceux_du_mois(app_test, db_test):
    from tests.test_tvaloy_l2a1_periode import _habitation_non_declaree
    _habitation_non_declaree(db_test, 'Vide')
    with closing(sqlite3.connect(db_test)) as conn:
        conn.execute("UPDATE locataires SET periodicite_quittance = 'Trimestrielle'")
        identite, = conn.execute('SELECT identite_complete FROM locataires').fetchone()
        conn.commit()
    cases, liens = _ligne_de_la_liste(app_test, '2026-03', identite)
    assert 'Montants de mars 2026, pas du trimestre' in cases[0] and cases[4] == '—' and len(liens) == 2

SECRET = 'NOTE-SECRETE-7Q'

@pytest.fixture
def notes_partout(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    from tests.test_tvaloy_l2a1_periode import LOC, _semer_fictif
    _semer_fictif(db_test, FIGES_JUSTES)
    with closing(sqlite3.connect(db_test)) as conn:
        conn.execute("UPDATE locataires SET jour_limite_paiement = 1, depot_garantie = 61237, date_expiration_bail = '2034-12-31'")
        conn.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut,"
                     " date_envoi_decompte) VALUES ('REG-N', 2026, ?, 24000, 25000, 1000, 'A régulariser', '2026-04-15')",
                     (LOC,))
        conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, date_remise_cles, date_restitution, depot_initial,"
                     " montant_restitue) VALUES ('REST-N', ?, '2026-03-31', '2026-03-31', 61237, 61237)", (LOC,))
        marquees = set()
        for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            if 'notes' in [c[1] for c in conn.execute(f'PRAGMA table_info("{table}")')]:
                if conn.execute(f'UPDATE "{table}" SET notes = ?', (SECRET,)).rowcount:
                    marquees.add(table)
        conn.commit()
    assert {'locataires', 'regularisations_charges', 'restitutions_dg'} <= marquees
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    return LOC, rendus

@pytest.mark.parametrize('adresse, en_pdf, phrase', [
    ('/bail/{loc}', False, 'Ce contrat se lit dans le fichier Word'),
    ('/regularisation/REG-N/notice', False, 'Modalités de règlement'),
    ('/locataires/{loc}/sortie/bilan/pdf', True, '612,37'),
    ('/dg/{loc}/lettre', False, '612,37'),
    ('/dg/{loc}/lettre/pdf', True, '612,37'),
    ('/quittances/Q-2026-01-{loc}/pdf', True, '612,37'),
    ('/quittances/trimestrielle/{loc}/pdf?annee=2026&trimestre=1', True, '612,37'),
    ('/quittances/annuelle/{loc}/pdf?annee=2026', True, '2026'),
    ('/avis/{loc}?mois=2026-01', False, '612,37'),
    ('/avis/{loc}/trimestre/pdf?annee=2026&trimestre=1', True, '612,37'),
], ids=['bail', 'notice', 'bilan', 'depot', 'depot_pdf', 'quittance', 'trimestre', 'annee', 'avis', 'avis_trimestre'])
def test_n_la_note_n_est_sur_aucun_document_rendu(app_test, notes_partout, adresse, en_pdf, phrase):
    loc, rendus = notes_partout
    reponse = app_test.get(adresse.format(loc=loc))
    assert reponse.status_code == 200 and len(rendus) == int(en_pdf), (reponse.status_code, len(rendus))
    page = html.unescape(rendus[0] if en_pdf else reponse.get_data(as_text=True))
    assert phrase in page and SECRET not in page

def test_n_la_note_n_est_pas_dans_le_contrat_telecharge():
    import io
    import zipfile
    from services.generation_bail import generer_docx_bail
    from tests.test_correction_audit6_service_generation_bail import _loc_minimal
    contrat, _ = generer_docx_bail(_loc_minimal(notes=SECRET), {'zone_tendue': 0}, 'A-TEST', base_url='', secret_key='cle')
    with zipfile.ZipFile(io.BytesIO(contrat.getvalue())) as archive:
        texte = ' '.join(archive.read(n).decode('utf-8') for n in archive.namelist() if n.endswith('.xml'))
    assert 'Clauses particulières' in texte and SECRET not in texte
