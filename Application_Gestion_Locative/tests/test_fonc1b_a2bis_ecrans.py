"""Documentation retirée de la version publique."""
import html as html_lib
import sqlite3

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_formulaire_bien_g3 import FormesHTML5
from tests.test_mode_suivi_ui_surfaces import _seed_modes

SOCIETE = 'ui_soc_complete'
AUTRE_SOCIETE = 'ui_soc_autre_a2b5'
BIEN = 'ui_bien_complete'
LOCATAIRE = 'ui_loc_complete'

LIBELLE_BIEN = 'Identifiant fiscal du local'
AIDE_BIEN = 'Facultatif. Imprimé sous « Bien loué » sur les quittances.'
LIBELLE_LOCATAIRE = 'Libellé des provisions sur la quittance'
AIDE_LOCATAIRE = 'Facultatif. Laissé vide, la quittance garde le libellé habituel.'
LIBELLE_QR = 'Imprimer un QR code de vérification en bas des quittances et des reçus'

@pytest.fixture
def donnees(db_test):
    _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE biens SET annee_construction=0, adresse_numero_rue='24 rue Fictive' WHERE id_bien=?", (BIEN,))
        conn.execute("UPDATE locataires SET date_expiration_bail='2029-01-01' WHERE id_locataire=?", (LOCATAIRE,))
        conn.execute("INSERT INTO baux (id_locataire, version, statut) VALUES (?, 1, 'Signé')", (LOCATAIRE,))
    return db_test

def _alertes(reponse):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return ' || '.join(a.get_text(' ', strip=True)[:200] for a in soupe.select('.alert, .invalid-feedback, [role=alert]'))[:900]

def _sql(db, requete, params=()):
    with sqlite3.connect(db) as conn:
        return conn.execute(requete, params).fetchall()

def _formulaire(client, url, champ_repere):
    page = client.get(url)
    assert page.status_code == 200
    dom = FormesHTML5(page.get_data(as_text=True))
    principal = dom.owner(next(el for el in dom.root.iter('input') if el.get('name') == champ_repere))
    return dom.data(principal)

def _page(client, url):
    reponse = client.get(url)
    assert reponse.status_code == 200
    return html_lib.unescape(reponse.get_data(as_text=True))

def _champ(client, url, nom):
    return BeautifulSoup(_page(client, url), 'html.parser').find(attrs={'name': nom})

def _societe_active(client, id_societe):
    with client.session_transaction() as session:
        session['id_societe'] = id_societe

def _poster_bien(client, **modifs):
    url = f'/biens/{BIEN}/modifier'
    reponse = client.post(url, data={**_formulaire(client, url, 'id_bien'), **modifs})
    assert reponse.status_code == 302, _alertes(reponse)
    return url

def test_bien_la_valeur_saisie_est_enregistree_et_relue(app_test, donnees):
    url = _poster_bien(app_test, identifiant_fiscal_local='ID-FICTIF-0001')
    assert _sql(donnees, "SELECT identifiant_fiscal_local FROM biens WHERE id_bien=?", (BIEN,)) == [('ID-FICTIF-0001',)]
    assert _champ(app_test, url, 'identifiant_fiscal_local').get('value') == 'ID-FICTIF-0001'

def test_bien_le_vide_est_accepte_et_efface(app_test, donnees):
    _poster_bien(app_test, identifiant_fiscal_local='ID-FICTIF-0001')
    assert _sql(donnees, "SELECT identifiant_fiscal_local FROM biens WHERE id_bien=?", (BIEN,)) == [('ID-FICTIF-0001',)]
    _poster_bien(app_test, identifiant_fiscal_local='')
    assert _sql(donnees, "SELECT identifiant_fiscal_local FROM biens WHERE id_bien=?", (BIEN,)) == [('',)]

@pytest.mark.parametrize('valeur', ['ID-FICTIF-0001', 'x', 'àé 12 / ?? -- ZZ ' + 'a' * 60])
def test_bien_aucun_controle_de_format(app_test, donnees, valeur):
    _poster_bien(app_test, identifiant_fiscal_local=valeur)
    assert _sql(donnees, "SELECT identifiant_fiscal_local FROM biens WHERE id_bien=?", (BIEN,)) == [(valeur.strip(),)]

def test_bien_un_formulaire_sans_le_champ_ne_touche_pas_la_valeur(app_test, donnees):
    _poster_bien(app_test, identifiant_fiscal_local='ID-FICTIF-0001')
    url = f'/biens/{BIEN}/modifier'
    data = _formulaire(app_test, url, 'id_bien')
    data.pop('identifiant_fiscal_local')
    assert app_test.post(url, data=data).status_code == 302
    assert _sql(donnees, "SELECT identifiant_fiscal_local FROM biens WHERE id_bien=?", (BIEN,)) == [('ID-FICTIF-0001',)]

def _poster_locataire(client, **modifs):
    url = f'/locataires/{LOCATAIRE}/modifier'
    reponse = client.post(url, data={**_formulaire(client, url, 'id_locataire'), **modifs})
    assert reponse.status_code == 302, _alertes(reponse)
    return url

def _libelle_locataire(donnees, id_locataire=LOCATAIRE):
    return _sql(donnees, "SELECT libelle_provisions FROM locataires WHERE id_locataire=?", (id_locataire,))

def test_locataire_le_libelle_saisi_est_enregistre_et_relu(app_test, donnees):
    url = _poster_locataire(app_test, libelle_provisions='Provisions fictives pour charges')
    assert _libelle_locataire(donnees) == [('Provisions fictives pour charges',)]
    assert _champ(app_test, url, 'libelle_provisions').get('value') == 'Provisions fictives pour charges'

def test_locataire_le_vide_est_accepte_et_efface(app_test, donnees):
    _poster_locataire(app_test, libelle_provisions='Provisions fictives')
    assert _libelle_locataire(donnees) == [('Provisions fictives',)]
    _poster_locataire(app_test, libelle_provisions='')
    assert _libelle_locataire(donnees) == [('',)]

@pytest.mark.parametrize('valeur', ['ID-FICTIF-0001', '1', 'àé 12 / ?? -- ZZ ' + 'a' * 60])
def test_locataire_aucun_controle_de_format(app_test, donnees, valeur):
    _poster_locataire(app_test, libelle_provisions=valeur)
    assert _libelle_locataire(donnees) == [(valeur.strip(),)]

def test_locataire_sans_aucune_ligne_dans_baux_la_saisie_est_ecrite_et_relue(app_test, donnees):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(donnees) as conn:
        conn.execute("DELETE FROM baux WHERE id_locataire=?", (LOCATAIRE,))
    assert _sql(donnees, "SELECT COUNT(*) FROM baux WHERE id_locataire=?", (LOCATAIRE,)) == [(0,)]
    assert _champ(app_test, f'/locataires/{LOCATAIRE}/modifier', 'libelle_provisions') is not None
    url = _poster_locataire(app_test, libelle_provisions='Provisions sans bail')
    assert _libelle_locataire(donnees) == [('Provisions sans bail',)]
    assert _champ(app_test, url, 'libelle_provisions').get('value') == 'Provisions sans bail'
    assert _sql(donnees, "SELECT COUNT(*) FROM baux WHERE id_locataire=?", (LOCATAIRE,)) == [(0,)]

def test_locataire_la_saisie_ne_modifie_aucune_ligne_de_baux(app_test, donnees):
    """Documentation retirée de la version publique."""
    avant = _sql(donnees, "SELECT * FROM baux ORDER BY id_bail")
    assert avant
    _poster_locataire(app_test, libelle_provisions='Provisions fictives')
    assert _libelle_locataire(donnees) == [('Provisions fictives',)]
    assert _sql(donnees, "SELECT * FROM baux ORDER BY id_bail") == avant

def test_locataire_une_valeur_null_est_lue_comme_vide(app_test, donnees):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(donnees) as conn:
        conn.execute("UPDATE locataires SET libelle_provisions=NULL WHERE id_locataire=?", (LOCATAIRE,))
    assert _champ(app_test, f'/locataires/{LOCATAIRE}/modifier', 'libelle_provisions').get('value', '') == ''
    from db.champs_quittance import lire_libelle_provisions
    assert lire_libelle_provisions(LOCATAIRE) == ''

def test_locataire_champ_absent_garde_la_valeur(app_test, donnees):
    """Documentation retirée de la version publique."""
    _poster_locataire(app_test, libelle_provisions='Provisions fictives gardées')
    assert _libelle_locataire(donnees) == [('Provisions fictives gardées',)]
    url = f'/locataires/{LOCATAIRE}/modifier'
    data = _formulaire(app_test, url, 'id_locataire')
    data.pop('libelle_provisions', None)
    assert app_test.post(url, data=data).status_code == 302
    assert _libelle_locataire(donnees) == [('Provisions fictives gardées',)]

def _lire(id_societe):
    from db.quittances_presentation import reglage_quittance_qr
    return reglage_quittance_qr(id_societe)

def _poster_reglages(client, **champs):
    reponse = client.post('/parametres', data={'section_quittances': '1', **champs})
    assert reponse.status_code == 302

def test_reglages_cocher_ecrit_pour_la_societe_active_seulement(app_test, donnees):
    _societe_active(app_test, SOCIETE)
    _poster_reglages(app_test, quittance_qr='1')
    assert _lire(SOCIETE) is True
    assert _lire(AUTRE_SOCIETE) is False
    assert _sql(donnees, "SELECT id_societe, valeur FROM parametres WHERE cle='quittance_qr'") == [(SOCIETE, '1')]

def test_reglages_decocher_ecrit_zero(app_test, donnees):
    _societe_active(app_test, SOCIETE)
    _poster_reglages(app_test, quittance_qr='1')
    _poster_reglages(app_test)
    assert _lire(SOCIETE) is False
    assert _sql(donnees, "SELECT valeur FROM parametres WHERE cle='quittance_qr' AND id_societe=?", (SOCIETE,)) == [('0',)]

def test_reglages_un_post_sans_la_section_ne_touche_rien(app_test, donnees):
    _societe_active(app_test, SOCIETE)
    _poster_reglages(app_test, quittance_qr='1')
    assert app_test.post('/parametres', data={'smtp_host': 'smtp.fictif.test'}).status_code == 302
    assert _lire(SOCIETE) is True

def test_reglages_l_ecran_montre_l_etat_de_la_societe_active(app_test, donnees):
    _societe_active(app_test, SOCIETE)
    _poster_reglages(app_test, quittance_qr='1')
    soupe = BeautifulSoup(_page(app_test, '/parametres'), 'html.parser')
    assert soupe.find('input', attrs={'name': 'quittance_qr'}).has_attr('checked')
    _societe_active(app_test, AUTRE_SOCIETE)
    soupe = BeautifulSoup(_page(app_test, '/parametres'), 'html.parser')
    assert not soupe.find('input', attrs={'name': 'quittance_qr'}).has_attr('checked')

def test_textes_de_la_fiche_du_bien(app_test, donnees):
    page = _page(app_test, f'/biens/{BIEN}/modifier')
    assert LIBELLE_BIEN in page
    assert AIDE_BIEN in page

def test_textes_de_la_fiche_locataire(app_test, donnees):
    page = _page(app_test, f'/locataires/{LOCATAIRE}/modifier')
    assert LIBELLE_LOCATAIRE in page
    assert AIDE_LOCATAIRE in page

def test_textes_de_la_section_quittances(app_test, donnees):
    _societe_active(app_test, SOCIETE)
    soupe = BeautifulSoup(_page(app_test, '/parametres'), 'html.parser')
    texte = soupe.get_text(' ', strip=True)
    assert 'Quittances' in [t.get_text(strip=True) for t in soupe.find_all(['h2', 'h3', 'h4', 'h5'])]
    assert LIBELLE_QR in texte
    assert 'Disposition' not in texte
    assert soupe.find('select', attrs={'name': 'quittance_disposition'}) is None
    case = soupe.find('input', attrs={'name': 'quittance_qr'})
    assert case.get('type') == 'checkbox' and case.get('value') == '1' and not case.has_attr('checked')

SOCIETE_NEUVE = 'ui_soc_neuve_a2b5b'
BIEN_NEUF = 'ui_bien_neuf_a2b5b'

def test_reglages_la_section_est_dans_le_formulaire_unique_sans_bouton_enregistrer(app_test, donnees):
    """Documentation retirée de la version publique."""

    _sql(donnees, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('envoi_courriels_actif', '1', '')")
    _societe_active(app_test, SOCIETE)
    soupe = BeautifulSoup(_page(app_test, '/parametres'), 'html.parser')
    formulaires = [f for f in soupe.find_all('form') if f.find('input', attrs={'name': 'section_quittances'})]
    assert len(formulaires) == 1 and formulaires[0].find('input', attrs={'name': 'smtp_host'})
    assert 'Enregistrer' not in [b.get_text(strip=True) for b in soupe.find_all('button')]

def test_reglages_sans_societe_active_rien_n_est_ecrit_et_la_section_est_absente(app_test, donnees):
    """Documentation retirée de la version publique."""
    with app_test.session_transaction() as session:
        session.pop('id_societe', None)
    _poster_reglages(app_test, quittance_qr='1')
    assert _sql(donnees, "SELECT cle FROM parametres WHERE cle='quittance_qr'") == []
    soupe = BeautifulSoup(_page(app_test, '/parametres'), 'html.parser')
    assert soupe.find('input', attrs={'name': 'quittance_qr'}) is None

def test_reglages_societe_creee_par_la_route_de_creation_a_le_qr_decoche(app_test, donnees):
    """Documentation retirée de la version publique."""
    donnees_form = _formulaire(app_test, '/societes/ajouter', 'id_societe')
    donnees_form.update({'id_societe': SOCIETE_NEUVE, 'nom_societe': 'Société fictive neuve',
                         'forme_juridique': 'SCI', 'regime_fiscal': 'IR'})
    reponse = app_test.post('/societes/ajouter', data=donnees_form)
    assert reponse.status_code == 302, _alertes(reponse)
    assert _sql(donnees, "SELECT id_societe FROM societes WHERE id_societe=?", (SOCIETE_NEUVE,)) == [(SOCIETE_NEUVE,)]
    _societe_active(app_test, SOCIETE_NEUVE)
    assert _sql(donnees, "SELECT id_societe FROM parametres WHERE cle='quittance_qr'") == []
    assert _lire(SOCIETE_NEUVE) is False
    case = BeautifulSoup(_page(app_test, '/parametres'), 'html.parser').find('input', attrs={'name': 'quittance_qr'})
    assert case is not None and not case.has_attr('checked')

def test_bien_la_creation_enregistre_l_identifiant_fiscal(app_test, donnees):
    """Documentation retirée de la version publique."""
    donnees_form = _formulaire(app_test, f'/biens/{BIEN}/modifier', 'id_bien')

    from db.choix_formulaire import STATUTS_BIEN
    donnees_form.update({'id_bien': BIEN_NEUF, 'identifiant_fiscal_local': 'ID-FICTIF-0002', 'statut_bien': STATUTS_BIEN[1]})
    reponse = app_test.post('/biens/ajouter', data=donnees_form)
    assert reponse.status_code == 302, _alertes(reponse)
    assert _sql(donnees, "SELECT identifiant_fiscal_local FROM biens WHERE id_bien=?", (BIEN_NEUF,)) == [('ID-FICTIF-0002',)]
    assert _champ(app_test, f'/biens/{BIEN_NEUF}/modifier', 'identifiant_fiscal_local').get('value') == 'ID-FICTIF-0002'

LOCATAIRE_NEUF = 'ui_loc_neuf_a2b5c'

def test_locataire_le_champ_est_affiche_a_la_creation_du_locataire(app_test, donnees):
    """Documentation retirée de la version publique."""
    assert _champ(app_test, '/locataires/ajouter', 'libelle_provisions') is not None
    page = _page(app_test, '/locataires/ajouter')
    assert LIBELLE_LOCATAIRE in page and AIDE_LOCATAIRE in page

def test_locataire_la_creation_ecrit_le_libelle_saisi_et_le_relit(app_test, donnees):
    """Documentation retirée de la version publique."""
    avant = _sql(donnees, "SELECT * FROM baux ORDER BY id_bail")
    donnees_form = _formulaire(app_test, '/locataires/ajouter', 'id_locataire')

    donnees_form.update({'id_bien_affecte': BIEN, 'nb_mois_dg': '0'})
    donnees_form.update({'id_locataire': LOCATAIRE_NEUF, 'identite_complete': 'Locataire fictif neuf',
                         'libelle_provisions': 'Provisions fictives à la création',
                         'statut_locataire': 'Actif', 'type_charges': 'Provision', 'periodicite_revision': 'Annuelle'})
    reponse = app_test.post('/locataires/ajouter', data=donnees_form)
    assert reponse.status_code == 302, _alertes(reponse)
    assert _libelle_locataire(donnees, LOCATAIRE_NEUF) == [('Provisions fictives à la création',)]
    assert _champ(app_test, f'/locataires/{LOCATAIRE_NEUF}/modifier', 'libelle_provisions').get('value') == 'Provisions fictives à la création'
    assert _sql(donnees, "SELECT * FROM baux ORDER BY id_bail") == avant

def _ecritures_du_libelle(monkeypatch, action):
    """Documentation retirée de la version publique."""
    import db.core as core
    vues = []
    vrai_get_db = core.get_db

    def get_db_enregistre():
        conn = vrai_get_db()
        conn.set_trace_callback(vues.append)
        return conn

    monkeypatch.setattr(core, 'get_db', get_db_enregistre)
    action()
    return [s for s in vues if 'libelle_provisions' in s and s.lstrip().upper().startswith(('INSERT', 'UPDATE'))]

def test_locataire_la_creation_ecrit_le_libelle_par_l_insert_de_la_fiche_et_une_seule_fois(app_test, donnees, monkeypatch):
    """Documentation retirée de la version publique."""
    donnees_form = _formulaire(app_test, '/locataires/ajouter', 'id_locataire')
    donnees_form.update({'id_bien_affecte': BIEN, 'nb_mois_dg': '0', 'id_locataire': 'ui_loc_atomique_creation',
                         'identite_complete': 'Locataire fictif atomique', 'libelle_provisions': 'Provisions atomiques création',
                         'statut_locataire': 'Actif', 'type_charges': 'Provision', 'periodicite_revision': 'Annuelle'})

    def poster():
        reponse = app_test.post('/locataires/ajouter', data=donnees_form)
        assert reponse.status_code == 302, _alertes(reponse)

    ecritures = _ecritures_du_libelle(monkeypatch, poster)
    assert _libelle_locataire(donnees, 'ui_loc_atomique_creation') == [('Provisions atomiques création',)]
    distinctes = set(ecritures)
    assert len(distinctes) == 1, distinctes
    principale = next(iter(distinctes))
    assert principale.lstrip().upper().startswith('INSERT INTO LOCATAIRES'), distinctes
    assert 'identite_complete' in principale, distinctes

def test_locataire_la_modification_ecrit_le_libelle_par_l_update_de_la_fiche_et_une_seule_fois(app_test, donnees, monkeypatch):
    """Documentation retirée de la version publique."""
    def poster():
        _poster_locataire(app_test, libelle_provisions='Provisions atomiques modification')

    ecritures = _ecritures_du_libelle(monkeypatch, poster)
    assert _libelle_locataire(donnees) == [('Provisions atomiques modification',)]
    distinctes = set(ecritures)
    assert len(distinctes) == 1, distinctes
    principale = next(iter(distinctes))
    assert principale.lstrip().upper().startswith('UPDATE LOCATAIRES'), distinctes
    assert 'identite_complete' in principale, distinctes
    assert 'garant_nom' in principale and 'type_charges' in principale, distinctes
