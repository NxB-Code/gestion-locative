"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from tests.test_vc02_operations_contextuelles import operations, rendu  # noqa: F401  (fixture importée nommément)

TITRE = 'Répartition par catégorie'
TITRE_RESTREINT = 'Répartition par catégorie (tous biens et catégories)'

def _mots(element):
    return ' '.join(element.get_text(' ').split())

def _lire(client, adresse):
    """Documentation retirée de la version publique."""
    with rendu(client) as captures:
        reponse = client.get(adresse)
    assert reponse.status_code == 200
    soupe = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    total, nombre, repartition = soupe.select('[data-ux-section="secondary-kpi"] .card-body')
    return (_mots(total.select_one('.fw-bold')), _mots(nombre.select_one('.fw-bold')),
            _mots(repartition.select_one('.text-muted')), [_mots(b) for b in repartition.select('.badge')],
            soupe, captures[-1][1])

@pytest.mark.parametrize('adresse, total, nombre', [
    ('/depenses', '440,35', '3'),
    ('/depenses?id_societe=VC-S1', '193,45', '2'),
    ('/depenses?annee=2026', '440,35', '3'),
    ('/depenses?id_societe=VC-S1&annee=2026', '193,45', '2'),
])
def test_sans_autre_filtre_l_ecran_montre_les_memes_nombres_qu_avant(operations, adresse, total, nombre):
    client, _ = operations
    vu_total, vu_nombre, titre, _, _, contexte = _lire(client, adresse)
    assert vu_total.startswith(total) and vu_nombre == nombre
    assert titre == TITRE
    assert contexte['total_filtre'] == contexte['stats']['total_montant']
    assert contexte['nb_filtre'] == contexte['stats']['nb_depenses']

@pytest.mark.parametrize('filtre, total, nombre', [
    ('id_bien=VC-B1', '123,45', '1'),
    ('categorie=Honoraires', '70,00', '1'),
    ('sans_bien=1', '70,00', '1'),
    ('q=fictive+1', '123,45', '1'),
    ('q=introuvable', '0,00', '0'),
    ('a_faire=nature_travaux&annee=2026', '123,45', '1'),
])
def test_un_filtre_change_le_total_et_le_nombre_pas_la_repartition(operations, filtre, total, nombre):
    client, _ = operations
    pastilles_sans_filtre = _lire(client, '/depenses?id_societe=VC-S1')[3]
    vu_total, vu_nombre, titre, pastilles, _, _ = _lire(client, f'/depenses?id_societe=VC-S1&{filtre}')
    assert vu_total.startswith(total) and vu_nombre == nombre
    assert titre == TITRE_RESTREINT
    assert pastilles == pastilles_sans_filtre and len(pastilles) == 2

def test_le_volet_de_la_carte_ne_promet_pas_tous_les_biens_sous_un_filtre(operations):
    client, _ = operations

    def volet(adresse):
        soupe = _lire(client, adresse)[4]
        return next(_mots(s) for s in soupe.select('summary') if _mots(s).startswith('Analyse '))

    base = '/depenses?carte_interne=1&id_societe=VC-S1'
    assert volet(base) == 'Analyse Société fictive 1 · toutes années — tous biens, catégories et recherches'
    assert volet(base + '&id_bien=VC-B1') == 'Analyse Société fictive 1 · toutes années'
