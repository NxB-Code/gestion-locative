"""Documentation retirée de la version publique."""
from datetime import date
from html.parser import HTMLParser
import json
import sqlite3
from urllib.parse import unquote, urlsplit

import html5lib
import pytest

from tests.test_mode_suivi_ui_surfaces import _seed_modes

BIEN = 'ui_bien_complete'
URL = f'/biens/{BIEN}/modifier'
ETAT = {'v': 1, 'vue': 'intermediaire', 'alt': 3, 'societe': 'ui_soc_complete',
        'noeud': {'type': 'bien', 'id': BIEN}}

class Imbrications(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.profondeur = 0
        self.imbrications = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'form':
            if self.profondeur:
                self.imbrications.append(dict(attrs))
            self.profondeur += 1

    def handle_endtag(self, tag):
        if tag == 'form':
            self.profondeur = max(0, self.profondeur - 1)

class FormesHTML5:
    """Documentation retirée de la version publique."""
    def __init__(self, html):
        self.root = html5lib.parse(html, namespaceHTMLElements=False)
        self.parents = {child: parent for parent in self.root.iter() for child in parent}
        self.forms = [el for el in self.root.iter('form')]
        self.par_id = {el.get('id'): el for el in self.forms if el.get('id')}

    def owner(self, element):
        if 'form' in element.attrib:
            return self.par_id.get(element.get('form'))
        parent = self.parents.get(element)
        while parent is not None:
            if parent.tag == 'form':
                return parent
            parent = self.parents.get(parent)
        return None

    def controles(self, formulaire):
        return [el for el in self.root.iter()
                if el.tag in ('input', 'select', 'textarea', 'button')
                and self.owner(el) is formulaire]

    def data(self, formulaire):
        data = {}
        for el in self.controles(formulaire):
            nom = el.get('name')
            if not nom or 'disabled' in el.attrib or el.tag == 'button':
                continue
            if el.tag == 'input':
                type_champ = el.get('type', 'text')
                if type_champ in ('file', 'submit', 'button'):
                    continue
                if type_champ in ('radio', 'checkbox') and 'checked' not in el.attrib:
                    continue
                data[nom] = el.get('value', 'on' if type_champ in ('radio', 'checkbox') else '')
            elif el.tag == 'textarea':
                data[nom] = ''.join(el.itertext())
            else:
                options = list(el.iter('option'))
                choix = next((o for o in options if 'selected' in o.attrib), options[0] if options else None)
                data[nom] = choix.get('value', ''.join(choix.itertext()).strip()) if choix is not None else ''
        return data

@pytest.fixture
def donnees_g3(db_test):
    _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE biens SET annee_construction=0 WHERE id_bien=?", (BIEN,))
        conn.execute("INSERT INTO gestionnaires(id_gestionnaire,nom,statut) VALUES ('G3-G','Gestionnaire QA G3','Actif')")
        conn.execute("INSERT INTO syndics(id_syndic,nom,statut) VALUES ('G3-S','Syndic QA G3','Actif')")

def _mandats(db_test, presents):
    with sqlite3.connect(db_test) as conn:
        if presents in ('gestionnaire', 'les_deux'):
            conn.execute("INSERT INTO bien_gestionnaires(id_bien,id_gestionnaire,date_debut_mandat,date_fin_mandat) VALUES (?,'G3-G','2026-01-10','2026-02-01')", (BIEN,))
            conn.execute("INSERT INTO bien_gestionnaires(id_bien,id_gestionnaire,date_debut_mandat,type_mandat) VALUES (?,'G3-G','2026-04-12','recouvrement')", (BIEN,))
        if presents in ('syndic', 'les_deux'):
            conn.execute("INSERT INTO bien_syndics(id_bien,id_syndic,date_debut,date_fin) VALUES (?,'G3-S','2026-01-11','2026-02-02')", (BIEN,))
            conn.execute("INSERT INTO bien_syndics(id_bien,id_syndic,date_debut) VALUES (?,'G3-S','2026-05-16')", (BIEN,))

def _page(client, carte):
    return client.get(URL, query_string={'origine': 'carte', 'carte_etat': json.dumps(ETAT)} if carte else {})

def _etat_mandats(conn):
    return (conn.execute('SELECT * FROM bien_gestionnaires ORDER BY id_bien,id_gestionnaire,date_debut_mandat').fetchall(),
            conn.execute('SELECT * FROM bien_syndics ORDER BY id_bien,id_syndic,date_debut').fetchall())

@pytest.mark.parametrize('presents', ['aucun', 'gestionnaire', 'syndic', 'les_deux'])
@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
def test_modifier_bien_proprietaire_et_mandats_independants(app_test, db_test, donnees_g3, monkeypatch, presents, carte):
    _mandats(db_test, presents)
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    response = _page(app_test, carte)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    dom = FormesHTML5(html)
    modifier = next(b for b in dom.root.iter('button') if ''.join(b.itertext()).strip() == 'Modifier')
    principal = dom.owner(next(el for el in dom.root.iter('input') if el.get('name') == 'id_bien'))
    assert dom.owner(modifier) is principal, 'Le bouton Modifier a perdu son formulaire dans le DOM HTML5'
    assert Imbrications(html).imbrications == []
    assert principal.get('id') and modifier.get('form') == principal.get('id')
    data = dom.data(principal)
    assert data['annee_construction'] == ''
    assert not {'id_gestionnaire', 'date_debut_mandat', 'type_mandat', 'id_syndic', 'date_debut', 'notes_mandat'} & data.keys()
    assert json.loads(data['carte_etat']) == ETAT if carte else 'origine' not in data
    secondaires = [f for f in dom.forms if '/gestionnaires/' in f.get('action', '') or '/syndics/' in f.get('action', '')]
    assert len(secondaires) == 2
    for f in secondaires:
        assert f is not principal and f.get('method').lower() == 'post'
        noms = dom.data(f)
        assert noms['csrf_token']
        assert 'id_bien' not in noms and 'adresse_numero_rue' not in noms
        boutons = [b for b in dom.controles(f) if b.tag == 'button' and b.get('type') == 'submit']
        assert len(boutons) == 1 and boutons[0].get('form') == f.get('id')
        if f.get('action').endswith('/delier'):
            assert f.get('onsubmit', '').startswith('return confirm(')
            assert noms.get('date_debut_mandat') == '2026-04-12' or noms.get('date_debut') == '2026-05-16'
        else:
            for field in dom.controles(f):
                if field.get('name') and field.get('type') != 'hidden':
                    assert field.get('form') == f.get('id')
    with sqlite3.connect(db_test) as conn:
        mandats_avant = _etat_mandats(conn)
    post = app_test.post(URL, data={**data, 'adresse_numero_rue': '24 rue QA G3'})
    assert post.status_code == 302
    if carte:
        assert json.loads(unquote(urlsplit(post.location).fragment.removeprefix('carte='))) == ETAT
    else:
        assert post.location == '/biens'
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT adresse_numero_rue FROM biens WHERE id_bien=?', (BIEN,)).fetchone()[0] == '24 rue QA G3'
        assert _etat_mandats(conn) == mandats_avant

@pytest.mark.parametrize('type_tiers', ['gestionnaire', 'syndic'])
def test_formulaire_mandat_lier_puis_delier_garde_parametres_et_csrf(app_test, db_test, donnees_g3, monkeypatch, type_tiers):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    segment = 'gestionnaires' if type_tiers == 'gestionnaire' else 'syndics'
    table = 'bien_gestionnaires' if type_tiers == 'gestionnaire' else 'bien_syndics'
    cle = 'id_gestionnaire' if type_tiers == 'gestionnaire' else 'id_syndic'
    debut = 'date_debut_mandat' if type_tiers == 'gestionnaire' else 'date_debut'
    fin = 'date_fin_mandat' if type_tiers == 'gestionnaire' else 'date_fin'
    valeur_id = 'G3-G' if type_tiers == 'gestionnaire' else 'G3-S'
    dom = FormesHTML5(_page(app_test, True).get_data(as_text=True))
    liaison = next(f for f in dom.forms if f.get('action') == f'/biens/{BIEN}/{segment}/lier')
    data = {**dom.data(liaison), cle: valeur_id, debut: '2026-06-17'}
    if type_tiers == 'gestionnaire':
        data['type_mandat'] = 'recouvrement'
    else:
        data['notes_mandat'] = 'Mandat QA G3'
    with sqlite3.connect(db_test) as conn:
        bien_avant = conn.execute('SELECT * FROM biens WHERE id_bien=?', (BIEN,)).fetchone()
    sans_csrf = {k: v for k, v in data.items() if k != 'csrf_token'}
    assert app_test.post(liaison.get('action'), data=sans_csrf).status_code == 400
    assert app_test.post(liaison.get('action'), data=data).status_code == 302
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(f'SELECT {debut},{fin} FROM {table} WHERE id_bien=? AND {cle}=?', (BIEN, valeur_id)).fetchone() == ('2026-06-17', '')
        assert conn.execute('SELECT * FROM biens WHERE id_bien=?', (BIEN,)).fetchone() == bien_avant
    dom = FormesHTML5(_page(app_test, True).get_data(as_text=True))
    deliaison = next(f for f in dom.forms if f.get('action') == f'/biens/{BIEN}/{segment}/{valeur_id}/delier')
    data = dom.data(deliaison)
    assert data[debut] == '2026-06-17'
    assert deliaison.get('onsubmit', '').startswith('return confirm(')
    assert app_test.post(deliaison.get('action'), data=data).status_code == 302
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(f'SELECT {debut},{fin} FROM {table} WHERE id_bien=? AND {cle}=?', (BIEN, valeur_id)).fetchone() == ('2026-06-17', date.today().isoformat())
        assert conn.execute('SELECT * FROM biens WHERE id_bien=?', (BIEN,)).fetchone() == bien_avant

@pytest.mark.parametrize('annee,affiche', [(0, ''), (None, ''), (1984, '1984')], ids=['zero_inconnu', 'null_inconnu', 'annee_connue'])
def test_annee_construction_absente_affiche_vide_sans_mutation_get(app_test, db_test, donnees_g3, annee, affiche):
    with sqlite3.connect(db_test) as conn:
        conn.execute('UPDATE biens SET annee_construction=? WHERE id_bien=?', (annee, BIEN))
    dom = FormesHTML5(_page(app_test, True).get_data(as_text=True))
    champ = next(el for el in dom.root.iter('input') if el.get('name') == 'annee_construction')
    assert champ.get('value') == affiche and champ.get('min') == '1800'
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT annee_construction FROM biens WHERE id_bien=?', (BIEN,)).fetchone()[0] == annee

def test_rattachement_document_orphelin_reste_hors_formulaire_bien(app_test, donnees_g3, monkeypatch):

    monkeypatch.setattr('routes.biens.get_documents_orphelins_locataire_pour_bien',
                        lambda id_bien: [{'id_document': 'DOC-G3-ORPHELIN',
                                          'type_document': 'Document QA',
                                          'nom_fichier': 'orphelin-g3.pdf'}])
    html = _page(app_test, True).get_data(as_text=True)
    dom = FormesHTML5(html)
    principal = dom.par_id['formBienEdit']
    rattachement = next(f for f in dom.forms if 'DOC-G3-ORPHELIN' in f.get('action', ''))
    assert Imbrications(html).imbrications == []
    assert rattachement is not principal and 'id_locataire' not in dom.data(principal)
    assert 'id_locataire' in dom.data(rattachement) and dom.data(rattachement)['csrf_token']
    assert dom.data(rattachement)['retour'] == URL
