"""Documentation retirée de la version publique."""
import html
import io
import random
import re
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_chasse_import_type import (  # noqa: F401  (fixtures et gestes partagés)
    client_app, db_import, imports, lignes, sauvegarder,
)

LIMITE = 4093
PERIMEE = "Demande d'import expirée ou inconnue. Rouvrez le formulaire."

class Navigateur:
    """Documentation retirée de la version publique."""

    def __init__(self, client):
        self.client, self.db_path, self.rang, self.plus_gros = client, client.db_path, 0, 0

    def _controler(self, reponse):
        for entete in reponse.headers.getlist('Set-Cookie'):
            if entete.startswith('session='):
                self.plus_gros = max(self.plus_gros, len(entete))
                assert len(entete) <= LIMITE, (f"cookie de {len(entete)} octets refusé : premier refus à l'import "
                                               f"de rang {self.rang}")
        return reponse

    def get(self, *args, **kwargs):
        return self._controler(self.client.get(*args, **kwargs))

    def post(self, *args, **kwargs):
        return self._controler(self.client.post(*args, **kwargs))

    def session(self, prefixe):
        with self.client.session_transaction() as contenu:
            return {cle[len(prefixe):] for cle in contenu if cle.startswith(prefixe)}

def ouvrir(navigateur):
    """Documentation retirée de la version publique."""
    page = navigateur.get('/documents/importer')
    assert page.status_code == 200
    return re.search(rb'name="import_demande" value="([0-9a-f]+)"', page.data).group(1).decode()

def envoyer(navigateur, jeton, numero, **champs):
    contenu = f'%PDF-1.4\n%piece fictive du cookie {numero}\n%%EOF\n'.encode()
    return navigateur.post('/documents/importer/analyser', content_type='multipart/form-data',
                           data={'import_demande': jeton, 'bien': 'bien_imp_A',
                                 'fichier': (io.BytesIO(contenu), 'piece fictive numero %d.pdf' % numero), **champs})

def mener(navigateur, numero):
    """Documentation retirée de la version publique."""
    navigateur.rang = numero
    reponse = envoyer(navigateur, ouvrir(navigateur), numero)
    adresse = reponse.headers.get('Location', '')
    assert reponse.status_code == 302 and '/documents/importer/preview/' in adresse, (numero, reponse.status_code)
    assert navigateur.get(adresse).status_code == 200, numero
    return adresse

def enregistrer(navigateur, adresse):
    reponse = sauvegarder(navigateur, adresse, type_document='Autre', id_bien='bien_imp_A')
    assert reponse.status_code == 302, navigateur.rang
    assert navigateur.get(reponse.headers['Location']).status_code == 200

def nombre(navigateur):
    return lignes(navigateur, "SELECT COUNT(*) AS n FROM documents")[0]['n']

def test_quatre_vingts_imports_abandonnes_puis_quatre_vingts_enregistres(imports):  # noqa: F811
    navigateur = Navigateur(imports)
    for numero in range(1, 81):
        mener(navigateur, numero)
    for numero in range(81, 161):
        enregistrer(navigateur, mener(navigateur, numero))
    assert nombre(navigateur) == 80
    assert 0 < navigateur.plus_gros <= LIMITE

def test_deux_imports_ouverts_dans_deux_onglets_aboutissent(imports):  # noqa: F811
    navigateur = Navigateur(imports)
    premier, second = ouvrir(navigateur), ouvrir(navigateur)
    adresses = [envoyer(navigateur, jeton, n).headers['Location'] for n, jeton in enumerate((premier, second), 1)]
    for adresse in adresses:
        enregistrer(navigateur, adresse)
    assert nombre(navigateur) == 2

def test_le_double_envoi_d_une_demande_ne_fait_qu_un_document(imports):  # noqa: F811
    navigateur = Navigateur(imports)
    jeton = ouvrir(navigateur)
    adresse = envoyer(navigateur, jeton, 1).headers['Location']
    ouvrir(navigateur), ouvrir(navigateur), ouvrir(navigateur)
    second = envoyer(navigateur, jeton, 2)
    assert second.status_code == 302 and '/preview/' not in second.headers['Location']
    enregistrer(navigateur, adresse)
    sauvegarder(navigateur, adresse, type_document='Autre', id_bien='bien_imp_A')
    assert nombre(navigateur) == 1

def test_seules_les_plus_recentes_sont_gardees_dans_l_ordre_de_leur_creation(imports):  # noqa: F811
    navigateur = Navigateur(imports)
    jetons = [ouvrir(navigateur) for _ in range(9)]
    assert navigateur.session('import_demande_') == set(jetons[-4:])
    brouillons = [mener(navigateur, n).split('?')[0].rsplit('/', 1)[-1] for n in range(1, 6)]
    assert navigateur.session('import_ia_') == set(brouillons[-2:])

@pytest.mark.parametrize(('envoye', 'reporte'), [
    ({'origine': 'societe', 'id_entite_source': 'soc_imp', 'bien': 'bien_imp_A',
      'type_document_selectionne': 'Liasse fiscale'},
     {'origine': ['societe'], 'id_entite': ['soc_imp'], 'bien': ['bien_imp_A'], 'type_document': ['Liasse fiscale']}),
    ({'origine': 'societe', 'id_entite_source': 'soc_imp', 'bien': 'bien_inconnu'},
     {'origine': ['societe'], 'id_entite': ['soc_imp']}),
    ({'origine': 'societe', 'id_entite_source': 'soc_inconnue', 'bien': ''}, {}),
])
def test_une_demande_sortie_revient_au_formulaire_de_la_meme_origine(imports, envoye, reporte):  # noqa: F811
    navigateur = Navigateur(imports)
    premiere = ouvrir(navigateur)
    for _ in range(4):
        ouvrir(navigateur)
    reponse = envoyer(navigateur, premiere, 1, **envoye)
    assert reponse.status_code == 302
    retour = urlsplit(reponse.headers['Location'])
    parametres = parse_qs(retour.query)
    assert retour.path == '/documents/importer'
    assert {cle: parametres[cle] for cle in ('origine', 'id_entite', 'bien', 'locataire', 'type_document')
            if cle in parametres} == reporte
    page = navigateur.get(reponse.headers['Location'])
    assert page.status_code == 200 and PERIMEE in html.unescape(page.get_data(as_text=True))

def test_deux_brouillons_aux_noms_longs_et_accentues_tiennent_dans_le_cookie(imports):  # noqa: F811
    navigateur = Navigateur(imports)
    ouvrir(navigateur), ouvrir(navigateur)
    noms, adresses = [], []
    for numero in (1, 2):
        tirage = random.Random(numero)
        noms.append(''.join(tirage.choice('éèêëàâäîïôöùûüçÉÈÀÇ') for _ in range(116)) + '.pdf')
        navigateur.rang = numero
        reponse = envoyer(navigateur, ouvrir(navigateur), numero,
                          fichier=(io.BytesIO(b'%%PDF-1.4\n%%nom long %d\n%%%%EOF\n' % numero), noms[-1]))
        adresses.append(reponse.headers['Location'])
        assert navigateur.get(adresses[-1]).status_code == 200
    refus = sauvegarder(navigateur, adresses[0], type_document='Autre', id_bien='bien_imp_A', annee_document='abc')
    assert refus.status_code == 200
    assert len(navigateur.session('import_ia_')) == 2 and 0 < navigateur.plus_gros <= LIMITE
    for adresse in adresses:
        enregistrer(navigateur, adresse)
    assert sorted(d['nom_fichier'] for d in lignes(navigateur, "SELECT nom_fichier FROM documents")) == sorted(noms)

def test_une_demande_ou_un_brouillon_sorti_garde_son_message_sans_page_blanche(imports, tmp_path):  # noqa: F811
    navigateur = Navigateur(imports)
    premiere = ouvrir(navigateur)
    for _ in range(4):
        ouvrir(navigateur)
    reponse = envoyer(navigateur, premiere, 1)
    assert reponse.status_code == 302 and '/documents/importer' in reponse.headers['Location']
    page = navigateur.get(reponse.headers['Location'])
    assert page.status_code == 200 and PERIMEE in html.unescape(page.get_data(as_text=True))
    carte = envoyer(navigateur, premiere, 2, carte_interne='1')
    assert carte.status_code == 422 and carte.json['carte_refus']['formulaire'] == 'import-analyse-' + premiere
    assert not list((tmp_path / 'pieces').rglob('*.pdf')) and nombre(navigateur) == 0

    adresses = [mener(navigateur, n) for n in range(3, 6)]
    perdu = sauvegarder(navigateur, adresses[0], type_document='Autre', id_bien='bien_imp_A')
    assert perdu.status_code == 302
    page = navigateur.get(perdu.headers['Location'])
    assert "Session d'import expiree ou invalide" in html.unescape(page.get_data(as_text=True))
    assert nombre(navigateur) == 0
    assert len(list((tmp_path / 'pieces').rglob('*.pdf'))) == 3
