"""Documentation retirée de la version publique."""
import re
import sqlite3
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

import pytest
from bs4 import BeautifulSoup
from werkzeug.exceptions import HTTPException

GABARITS = Path(__file__).resolve().parent.parent / 'templates'

EXCEPTIONS = {
    'depense_exercice_declare.html': "bloc de confirmation recopié dans le formulaire de la dépense, jamais envoyé seul",
    'flux_exercice_declare.html': "bloc de confirmation recopié dans le formulaire du loyer, jamais envoyé seul",
    '_navigation_refus_lien.html': "message de refus avec un lien, lu par le script, jamais envoyé",
}

class _Formulaires(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.formulaires, self.externes, self._ouvert = [], set(), None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            self._ouvert = None
            if (a.get('method') or '').strip().lower() == 'post':
                self._ouvert = {'ligne': self.getpos()[0], 'id': a.get('id'), 'jeton': False}
                self.formulaires.append(self._ouvert)
        elif tag == 'input' and a.get('name') == 'csrf_token':
            if a.get('form'):
                self.externes.add(a['form'])
            elif self._ouvert is not None:
                self._ouvert['jeton'] = True

    def handle_endtag(self, tag):
        if tag == 'form':
            self._ouvert = None

def lignes_sans_jeton(source):
    """Documentation retirée de la version publique."""
    lecteur = _Formulaires()
    lecteur.feed(re.sub(r'\{#.*?#\}', lambda m: '\n' * m.group(0).count('\n'), source, flags=re.S))
    lecteur.close()
    return [f['ligne'] for f in lecteur.formulaires if not f['jeton'] and f['id'] not in lecteur.externes]

def releve(dossier):
    fautifs = {}
    for chemin in sorted(Path(dossier).rglob('*.html')):
        lignes = lignes_sans_jeton(chemin.read_text(encoding='utf-8-sig'))
        if lignes:
            fautifs[chemin.relative_to(dossier).as_posix()] = lignes
    return fautifs

def test_tous_les_formulaires_post_des_gabarits_portent_le_jeton():
    fautifs = releve(GABARITS)
    en_trop = {nom: lignes for nom, lignes in fautifs.items() if nom not in EXCEPTIONS}
    assert not en_trop, f"Formulaires `post` sans jeton (gabarit : lignes) : {en_trop}"
    inutiles = sorted(set(EXCEPTIONS) - set(fautifs))
    assert not inutiles, f"Exception qui ne sert plus, à retirer : {inutiles}"

def test_le_verrou_voit_un_gabarit_fautif_fabrique(tmp_path):
    (tmp_path / 'fautif.html').write_text(
        '<form METHOD="Post" action="/a">\n<input name="x">\n</form>\n'
        '<form method="get"><input name="q"></form>\n'
        '<input type="hidden" name="csrf_token">\n'
        '{# <form method="post"> en commentaire #}\n'
        '<form method="post" id="f-ext"></form><input form="f-ext" type="hidden" name="csrf_token">\n'
        '<form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token() }}"></form>\n'
        '<form method="post" action="/b"></form>\n', encoding='utf-8')
    assert releve(tmp_path) == {'fautif.html': [1, 9]}

def _semer(db):
    c = sqlite3.connect(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('CH7-SOC', 'SCI Fictive Sept', 0)")
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
              "VALUES ('CH7-BIEN', 'CH7-SOC', '7 rue Fictive', 30.0, 0)")
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire) "
              "VALUES ('CH7-LOC', 'Locataire Fictif Sept', 'CH7-BIEN', '2026-01-01', 'Actif')")
    c.execute("INSERT INTO quittances_importees (id_quittance_importee, id_bien, id_locataire, mois_couvert, fichier_pdf_chemin, "
              "fichier_pdf_nom_affiche) VALUES ('CH7-QI', 'CH7-BIEN', 'CH7-LOC', '2026-02', '', 'quittance-fictive.pdf')")
    c.commit()
    c.close()

def _champs(formulaire):
    """Documentation retirée de la version publique."""
    donnees = {}
    for champ in formulaire.select('input[name], select[name], textarea[name]'):
        if champ.has_attr('disabled') or champ.get('type') in ('file', 'submit', 'button'):
            continue
        if champ.get('type') in ('checkbox', 'radio') and not champ.has_attr('checked'):
            continue
        if champ.name == 'select':
            choisi = champ.select_one('option[selected]') or champ.select_one('option')
            donnees[champ['name']] = choisi.get('value', choisi.text) if choisi else ''
        elif champ.name == 'textarea':
            donnees[champ['name']] = champ.text
        else:
            donnees[champ['name']] = champ.get('value', '')
    return donnees

@pytest.mark.parametrize('page, repere', [
    ('/gestion-deleguee/versement/nouveau', 'form[data-nav-formulaire^="versement_gestionnaire_form-"]'),
    ('/quittances/importer', 'form[data-nav-formulaire^="quittance_importee_form-"]'),
    ('/quittances', 'form[action*="/quittances-importees/"]'),
])
def test_envoi_protection_active_non_refuse_pour_le_jeton(db_test, app_test, monkeypatch, page, repere):
    _semer(db_test)
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    rendu = app_test.get(page)
    assert rendu.status_code == 200
    formulaire = BeautifulSoup(rendu.get_data(as_text=True), 'html.parser').select_one(repere)
    assert formulaire is not None, f"{page} : formulaire absent ({repere})"
    reponse = app_test.post(formulaire.get('action') or page, data=_champs(formulaire))
    assert reponse.status_code in (200, 302, 303, 422), f"{page} : envoi refusé (statut {reponse.status_code})"

PAGES = (
    '/societes/ajouter', '/societes/{soc}/modifier', '/biens/ajouter', '/biens/{bien}/modifier',
    '/locataires/ajouter', '/locataires/{loc}/modifier', '/locataire/{loc}/baux/importer', '/locataire/{loc}/bail/renouveler',
    '/flux/ajouter', '/flux/{flux}/paiement', '/flux/generer', '/depenses/ajouter', '/documents', '/documents/ajouter',
    '/copro/{copro}', '/copro/lot/{lot}', '/copro/lot/{lot}/releve/nouveau', '/copro/appel/{appel1}/grille',
    '/comptabilite/socle?id_societe={soc}', '/rapprochement?id_societe={soc}',
)

def _semer_tout(db):
    from tests.ec1a_outils import exercice
    from tests.test_sy2_ecrans import SOC, semer
    ids = dict(semer(db), soc=SOC, bien='BIEN-SY2', loc='CH7-LOC2', flux='CH7-FLUX')
    c = sqlite3.connect(db)
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire) "
              "VALUES (?, 'Locataire Fictif Neuf', ?, '2026-01-01', 'Actif')", (ids['loc'], ids['bien']))
    c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
              "total_appele, total_encaisse_reel, solde_comptable, statut_paiement, type_document) "
              "VALUES (?, '2026-02', ?, 50000, 5000, 55000, 0, 55000, 'Impayé', 'Quittance')", (ids['flux'], ids['loc']))
    c.commit()
    c.close()
    exercice(db, '2026-01-01', '2026-12-31', statut='ouvert', id_societe=SOC)
    return ids

def _envois(page):
    """Documentation retirée de la version publique."""
    for formulaire in page.select('form'):
        if (formulaire.get('method') or '').lower() != 'post':
            continue
        donnees = _champs(formulaire)
        if formulaire.get('id'):
            for champ in page.select(f'input[form="{formulaire["id"]}"][name]'):
                if champ.get('type') not in ('checkbox', 'radio', 'file', 'submit', 'button'):
                    donnees.setdefault(champ['name'], champ.get('value', ''))
        yield formulaire.get('action') or '', donnees

@pytest.mark.parametrize('modele', PAGES)
def test_chaque_formulaire_post_rendu_est_accepte_protection_active(db_test, app_test, monkeypatch, modele):
    ids = _semer_tout(db_test)
    application = app_test.application
    monkeypatch.setitem(application.config, 'WTF_CSRF_ENABLED', True)
    adresse = modele.format(**ids)
    rendu = app_test.get(adresse)
    assert rendu.status_code == 200, f"{adresse} : statut {rendu.status_code}"
    envois = list(_envois(BeautifulSoup(rendu.get_data(as_text=True), 'html.parser')))
    assert envois, f"{adresse} : aucun formulaire post"
    routes = application.url_map.bind('localhost')
    refuses, envoyes = [], []
    with monkeypatch.context() as temoins:
        for nom in list(application.view_functions):
            if nom != 'static':
                temoins.setitem(application.view_functions, nom, lambda **arguments: 'RECU')
        for action, donnees in envois:
            cible = urldefrag(urljoin(adresse, action))[0]
            try:
                routes.match(urlsplit(cible).path, method='POST')
            except HTTPException:
                if not donnees.get('csrf_token'):
                    refuses.append((action, 'sans jeton'))
                continue
            envoyes.append(cible)
            reponse = app_test.post(cible, data=donnees)
            if reponse.get_data(as_text=True) != 'RECU':
                refuses.append((action, reponse.status_code))
        assert envoyes, f"{adresse} : aucun formulaire envoyé"
        sans_jeton = app_test.post(envoyes[0], data={})
    assert not refuses, f"{adresse} : envois refusés (action, statut) {refuses}"
    assert sans_jeton.status_code == 400 and 'page-perimee' in sans_jeton.get_data(as_text=True)
