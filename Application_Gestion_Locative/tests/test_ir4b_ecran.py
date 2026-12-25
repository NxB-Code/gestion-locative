"""Documentation retirée de la version publique."""
import copy
import re

import pytest
from bs4 import BeautifulSoup

from db.fiscal import get_synthese_2072
from db.nature_travaux import NATURE_EXCLUE
from tests.ir4_outils import N, SOC, adresse, bien, depense, rattacher, semer_x, sql
from tests.ir4b_outils import semer_p3, semer_s_ir4b
from tests.test_ir4b_detail import _semer_autre_societe

PROVISOIRES_M5B = ['charges_societe_a_affecter', 'part_fonds_travaux_non_saisie', 'regularisation_copro_sans_immeuble',
                   'fonds_travaux_n1_a_renseigner']
T_F = ("Immeuble prêté gratuitement toute l'année : sa part des charges communes, {montant}, n'est posée sur aucune annexe. "
       "Elle est encore déduite dans le total de la société : le logiciel ne la retire pas pour l'instant. Si une charge ne "
       "concerne pas l'immeuble prêté, choisissez-lui une clé sans cet immeuble.")
T_G = ("Une clé nomme un immeuble qui n'est pas dans la déclaration de {annee} : sa part, {montant}, reste non répartie. "
       "Choisissez une autre clé pour ces charges.")
T_E = ("{libelle} : le détail des charges ne retrouve pas la part de la société (écart {montant}) ; rien n'est réparti sur cette "
       "ligne.")
T_Q = "Conseil : si cet emprunt n'a pas financé tous les immeubles, choisissez-lui une clé."
T_J = ("Une clé donne un pourcentage à chaque immeuble (total 100 %). Une case vide : l'immeuble n'est pas dans la clé. Une clé "
       "déjà utilisée garde ses pourcentages : pour en changer, dupliquez-la.")
T_D = {'regularisation': "Régularisation des provisions de l'année précédente : jamais répartie.",
       'constat': "Charge d'un locataire saisie sans bien : jamais répartie.",
       'autre_societe': "Rattachée au bien d'une autre société : à corriger sur la dépense."}
ROUTES = f'/fiscal/2072/{SOC}'

def _n(texte):
    return re.sub(r'\s+', ' ', texte).strip()

def _cent(texte):
    """Documentation retirée de la version publique."""
    chiffres = re.sub(r'\D', '', texte)
    assert chiffres, texte
    return (-1 if re.search(r'[-−–]', texte) else 1) * int(chiffres)

def _html(reponse):
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _soupe(app):
    return BeautifulSoup(_html(app.get(f'{ROUTES}?annee={N}')), 'html.parser')

def _alertes(source):
    soupe = source if isinstance(source, BeautifulSoup) else BeautifulSoup(source, 'html.parser')
    return [_n(a.get_text(' ')) for a in soupe.select('.alert.alert-dismissible')]

def _donnees(formulaire):
    """Documentation retirée de la version publique."""
    donnees = {}
    for champ in formulaire.select('input, select, textarea'):
        nom = champ.get('name')
        if not nom or champ.get('type') in ('submit', 'button'):
            continue
        if champ.name == 'select':
            choisie = champ.select_one('option[selected]') or champ.select_one('option')
            donnees[nom] = choisie.get('value', '') if choisie else ''
        elif champ.get('type') in ('checkbox', 'radio'):
            if champ.has_attr('checked'):
                donnees[nom] = champ.get('value', 'on')
        else:
            donnees[nom] = champ.get('value', '') if champ.name == 'input' else champ.get_text()
    return donnees

def _poster(app, formulaire, **modifs):
    donnees = _donnees(formulaire)
    donnees.update(modifs)
    return app.post(formulaire['action'], data=donnees)

def _suivre(app, reponse):
    """Documentation retirée de la version publique."""
    assert reponse.status_code == 302, _alertes(reponse.get_data(as_text=True))
    return BeautifulSoup(_html(app.get(reponse.headers['Location'])), 'html.parser')

def _ligne(soupe, ident, origine=None):
    """Documentation retirée de la version publique."""
    filtre = f'[data-origine="{origine}"]' if origine else ''
    lignes = soupe.select(f'tr[data-testid="fiscal-2072-charge"][data-id="{ident}"]{filtre}')
    assert len(lignes) == 1, (ident, origine, len(lignes))
    return lignes[0]

def _lue(ligne):
    """Documentation retirée de la version publique."""
    cellules = ligne.find_all('td', recursive=False)
    parts = {c['data-immeuble']: c.get_text(strip=True) for c in ligne.select('[data-testid="fiscal-2072-charge-part"]')}
    na = ligne.select_one('[data-testid="fiscal-2072-charge-non-attribue"]')
    return (_n(cellules[0].get_text()), _cent(ligne.select_one('[data-testid="fiscal-2072-charge-montant"]').get_text()),
            _n(ligne.select_one('[data-testid="fiscal-2072-charge-cle"]').get_text(' ')),
            {i: _cent(t) for i, t in parts.items() if t}, _cent(na.get_text()) if na and na.get_text(strip=True) else None)

def _formulaire_creation(soupe):
    return soupe.select_one('form[data-testid="fiscal-2072-cle-creation"]')

def _creer(app, nom, note='', **parts):
    formulaire = _formulaire_creation(_soupe(app))
    return _poster(app, formulaire, nom=nom, note=note, **{f'part_{b}': v for b, v in parts.items()})

def _ligne_cle(soupe, nom):
    for ligne in soupe.select('tr[data-testid="fiscal-2072-cle"]'):
        if ligne.select_one('input[name="nom"]')['value'] == nom:
            return ligne
    raise AssertionError(nom)

def _geste(app, soupe, nom, geste):
    if geste == 'dupliquer':
        return app.get(_ligne_cle(soupe, nom).select_one('a[data-testid="fiscal-2072-cle-dupliquer"]')['href'])
    return _poster(app, _ligne_cle(soupe, nom).select_one(f'form[data-testid="fiscal-2072-cle-{geste}"]'))

def _fragment_cartes(source):
    return ' '.join(re.findall(r'<!-- IR-4b debut -->(.*?)<!-- IR-4b fin -->', source, re.S))

def test_c17_la_carte_charges_communes_cellule_par_cellule(app_test, db_test):
    semer_s_ir4b(db_test)
    soupe = _soupe(app_test)
    carte = soupe.select_one('[data-testid="fiscal-2072-charges-communes"]')
    assert _n(carte.select_one('.card-header').get_text()) == 'Charges communes'
    entetes = [_n(th.get_text()) for th in carte.select('thead th')]
    assert entetes == ['Date', 'Charge', 'Montant', 'Clé appliquée', 'IV-1', 'IV-2', 'IV-3', 'IV-4', 'Non attribué', '']
    assert carte.select_one('[data-testid="fiscal-2072-charge-en-attente"]') is None
    attendu = {
        'D-TF-COM': (f'16/10/{N}', 120000, {'B2': 30000, 'B3': 0, 'GAR': 30000, 'LOG': 30000}, 30000),
        'D-HON-COM': (f'01/09/{N}', 60000, {'B2': 15000, 'B3': 0, 'GAR': 15000, 'LOG': 15000}, 15000),
        'D-PNO-COM': (f'01/02/{N}', 30000, {'B2': 7500, 'B3': 0, 'GAR': 7500, 'LOG': 7500}, 7500),
        'D-LOG-COM': (f'15/06/{N}', 10001, {'B2': 2501, 'B3': 0, 'GAR': 2500, 'LOG': 2500}, 2500),
    }
    for ident, (date, montant, parts, reste) in attendu.items():
        ligne = _ligne(soupe, ident)
        lue = _lue(ligne)
        assert lue == (date, montant, 'Parts égales', parts, reste), ident
        assert sum(lue[3].values()) + lue[4] == lue[1], ident
    assert _n(_ligne(soupe, 'D-PNO-COM').find_all('td', recursive=False)[1].select_one('small').get_text()) == "Primes d'assurance"
    assert _n(_ligne(soupe, 'D-TF-COM').find_all('td', recursive=False)[1].select_one('small').get_text()) == (
        "Impositions (y compris la CRL payée au titre de l'année)")
    assert len(carte.select('tr[data-testid="fiscal-2072-charge"]')) == 5
    for ligne in carte.select('tr'):
        cellules = ligne.find_all(['td', 'th'], recursive=False)
        assert [c for c in cellules if 'no-print' in c.get('class', [])] == [cellules[-1]]
        assert all(not c.select('.no-print') for c in cellules[:-1])

def test_c17_t_f_s_affiche_sans_marque_provisoire(app_test, db_test):
    semer_x(db_test, saisie_230=120000)
    page = _html(app_test.get(f'{ROUTES}?annee={N}'))
    soupe = BeautifulSoup(page, 'html.parser')
    t_f = soupe.select_one('[data-testid="fiscal-2072-part-immeuble-prete"]')
    assert _n(t_f.get_text()) == T_F.format(montant='525,00 €')
    assert [a['code'] for a in get_synthese_2072(SOC, N)['alertes_provisoires']] == PROVISOIRES_M5B
    neuf = _fragment_cartes(page)
    assert 'provisoire' not in neuf.lower() and 'badge' not in neuf and 'alert' not in neuf
    carte = soupe.select_one('[data-testid="fiscal-2072-charges-communes"]')
    assert carte.select('.badge, .alert') == []

def test_c17_la_carte_n_existe_que_s_il_y_a_une_charge_et_la_carte_des_cles_des_deux_immeubles(app_test, db_test):
    semer_x(db_test, commun=False, avec_regul=False, saisie_230=None)
    soupe = _soupe(app_test)
    assert soupe.select_one('[data-testid="fiscal-2072-charges-communes"]') is None
    assert soupe.select_one('[data-testid="fiscal-2072-cles"]') is not None
    assert 'no-print' in soupe.select_one('[data-testid="fiscal-2072-cles"]')['class']
    assert _n(soupe.select_one('[data-testid="fiscal-2072-cles-aide"]').get_text()) == T_J

def test_c17_le_lien_de_pied_gerer_les_cles_et_la_carte_des_cles(app_test, db_test):
    semer_s_ir4b(db_test)
    soupe = _soupe(app_test)
    liens = [a for a in soupe.select('[data-testid="fiscal-2072-charges-communes"] a') if a.get_text(strip=True) == 'Gérer les clés de répartition']
    assert len(liens) == 1 and liens[0]['href'] == '#fiscal-2072-cles' and 'no-print' in liens[0].parent['class']
    assert soupe.select_one('#fiscal-2072-cles') is not None
    champs = {c['name'] for c in _formulaire_creation(soupe).select('input') if c.get('name', '').startswith('part_')}
    assert champs == {'part_B2', 'part_B3', 'part_GAR', 'part_LOG'}
    assert _formulaire_creation(soupe).select_one('button').get_text(strip=True) == 'Enregistrer la clé'

def test_c19_lignes_non_repartissables_motif_sans_menu(app_test, db_test):
    _semer_autre_societe(db_test)
    sql(db_test, "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
                 "date_evenement, montant, date_saisie) VALUES (?, '', NULL, ?, 'vacance', ?, 1800, ?)",
        (SOC, N, f'{N}-12-31', f'{N}-12-31'))
    depense(db_test, 'D-TRV-CONS', 'Travaux / Entretien', 250000, f'{N}-03-03', SOC, None)
    sql(db_test, "UPDATE depenses SET nature_travaux = ? WHERE id_depense = 'D-TRV-CONS'", (NATURE_EXCLUE,))
    soupe = _soupe(app_test)
    attendu = {('regularisation', f'{SOC}|{N}'): ('regularisation', 70000), ('constat', '1'): ('autre_societe', 2500),
               ('constat', '2'): ('constat', 1800), ('depense', 'D-AUT-ASS'): ('autre_societe', 5000)}
    for (origine, ident), (motif, montant) in attendu.items():
        ligne = _ligne(soupe, ident, origine)
        _date, lu, cle, parts, na = _lue(ligne)
        assert (lu, parts, na) == (montant, {}, None) and cle.startswith(T_D[motif]), (ident, cle)
        assert ligne.select('form, select') == []
        liens = [a for a in ligne.select('a') if a.get_text(strip=True) == 'Voir les dépenses']
        assert len(liens) == (1 if motif == 'autre_societe' else 0)
        for lien in liens:
            assert 'no-print' in lien['class'] and lien['href'] == f'/depenses?id_societe={SOC}&annee={N}'
    assert soupe.select('tr[data-testid="fiscal-2072-charge"][data-id="D-TRV-CONS"]') == []
    assert soupe.select('tr[data-testid="fiscal-2072-charge"][data-id="D-AUT-AME"]') == []
    assert len(soupe.select('tr[data-testid="fiscal-2072-charge"] form')) == 3

def test_les_six_messages_la_cle_choisie_la_trace_et_le_menu(app_test, db_test):
    semer_s_ir4b(db_test)
    soupe = _soupe(app_test)
    assert _alertes(_suivre(app_test, _creer(app_test, 'Surfaces', 'Deux immeubles', B2='50', LOG='50'))) == ['Clé enregistrée.']
    soupe = _soupe(app_test)
    ligne_cle = _ligne_cle(soupe, 'Surfaces')
    assert _n(ligne_cle.select_one('[data-testid="fiscal-2072-cle-emplois"]').get_text()) == 'a servi à 0 charge(s)'
    assert [_n(s.get_text()) for s in ligne_cle.select('[data-testid="fiscal-2072-cle-part"]')] == [
        f'IV-1 {_adresse(soupe, "B2")} : 50,00 %', f'IV-4 {_adresse(soupe, "LOG")} : 50,00 %']
    taxe = _ligne(soupe, 'D-TF-COM')
    options = [(o['value'], _n(o.get_text())) for o in taxe.select('select option')]
    assert options[0] == ('', 'Parts égales') and options[1][1] == 'Surfaces'
    suite = _suivre(app_test, _poster(app_test, taxe.select_one('form'), id_cle=options[1][0]))
    assert _alertes(suite) == ['Répartition de la charge mise à jour.']
    ligne = _ligne(suite, 'D-TF-COM')
    assert _lue(ligne) == (f'16/10/{N}', 120000, 'Surfaces', {'B2': 60000, 'B3': 0, 'GAR': 0, 'LOG': 60000}, 0)
    assert ligne.select_one('[data-testid="fiscal-2072-charge-cle"] span')['title'] == 'Deux immeubles'
    assert [o['value'] for o in ligne.select('select option[selected]')] == [options[1][0]]
    assert _n(suite.select_one('[data-testid="fiscal-2072-part-immeuble-prete"]').get_text()) == T_F.format(montant='250,00 €')
    assert _n(suite.select_one('tr[data-testid="fiscal-2072-cle"] [data-testid="fiscal-2072-cle-emplois"]').get_text()) == 'a servi à 1 charge(s)'
    journal = [r[0] for r in sql(db_test, "SELECT description FROM journal_audit WHERE entite_type = 'cle_repartition' ORDER BY id_action")]
    assert journal[-1].endswith(f'({N}) : Parts égales → Surfaces') and journal[-1].startswith('Clé de répartition de ')
    assert journal[0] == 'Clé de répartition « Surfaces » créée'
    suite = _suivre(app_test, _poster(app_test, _ligne(suite, 'D-TF-COM').select_one('form')))
    assert _alertes(suite) == ['Rien à changer : cette clé est déjà appliquée.']
    assert len(sql(db_test, "SELECT 1 FROM charges_communes_cles")) == 1
    suite = _suivre(app_test, _poster(app_test, _ligne_cle(suite, 'Surfaces').select_one('form[data-testid="fiscal-2072-cle-renommer"]'),
                                      nom='Surfaces B2-LOG', note='Note 2'))
    assert _alertes(suite) == ['Clé modifiée.'] and _ligne_cle(suite, 'Surfaces B2-LOG').select_one('input[name="note"]')['value'] == 'Note 2'
    suite = _suivre(app_test, _geste(app_test, suite, 'Surfaces B2-LOG', 'archiver'))
    assert _alertes(suite) == ['Clé archivée.']
    ligne_cle = _ligne_cle(suite, 'Surfaces B2-LOG')
    assert ligne_cle['data-archive'] == '1' and ligne_cle.select_one('[data-testid="fiscal-2072-cle-reactiver"] button').get_text(strip=True) == 'Réactiver'
    assert [_n(o.get_text()) for o in _ligne(suite, 'D-TF-COM').select('select option')][1:] == ['Surfaces B2-LOG (archivée)']
    assert [_n(o.get_text()) for o in _ligne(suite, 'D-LOG-COM').select('select option')] == ['Parts égales']
    assert 'archivée' in _lue(_ligne(suite, 'D-TF-COM'))[2]
    assert _alertes(_suivre(app_test, _geste(app_test, suite, 'Surfaces B2-LOG', 'reactiver'))) == ['Clé réactivée.']

def _adresse(soupe, bien):
    """Documentation retirée de la version publique."""
    entetes = {_n(th.get_text(' ')).split(' ', 1)[0]: _n(th.get_text(' ')).split(' ', 1)[1]
               for th in soupe.select('[data-testid="fiscal-2072-annexes"] thead th') if _n(th.get_text()).startswith('IV-')}
    numero = {'B2': 'IV-1', 'B3': 'IV-2', 'GAR': 'IV-3', 'LOG': 'IV-4'}[bien]
    return entetes[numero]

def test_dupliquer_rend_le_formulaire_de_creation_prerempli(app_test, db_test):
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', 'Une note', B2='27,43', LOG='72,57'))
    soupe = _soupe(app_test)
    reponse = _geste(app_test, soupe, 'Surfaces', 'dupliquer')
    page = BeautifulSoup(_html(reponse), 'html.parser')
    creation = _formulaire_creation(page)
    assert creation['data-carte-etat-saisie'] == 'refus'
    assert _donnees(creation) | {'csrf_token': ''} == {'csrf_token': '', 'annee': str(N), 'nom': 'Surfaces (copie)', 'note': 'Une note',
                                                        'part_B2': '27,43', 'part_B3': '', 'part_GAR': '', 'part_LOG': '72,57'}
    assert _alertes(_suivre(app_test, _poster(app_test, creation, nom='Surfaces bis'))) == ['Clé enregistrée.']
    assert len(sql(db_test, "SELECT 1 FROM cles_repartition")) == 2

REFUS_C20 = [
    ('nom vide', {'nom': '', 'B2': '100'}, "Donnez un nom à la clé."),
    ('aucun pourcentage', {'nom': 'X'}, "Saisissez au moins un pourcentage."),
    ('illisible', {'nom': 'X', 'B2': 'abc'}, "Le pourcentage « abc » n'est pas lisible."),
    ('négatif', {'nom': 'X', 'B2': '-5', 'LOG': '105'}, "Un pourcentage ne peut pas être négatif."),
    ('trois décimales', {'nom': 'X', 'B2': '33,333', 'LOG': '66,667'}, "Un pourcentage s'écrit avec deux décimales au plus."),
    ('zéro', {'nom': 'X', 'B2': '0', 'LOG': '100'}, "Un pourcentage de 0 % : laissez la case vide pour exclure l'immeuble."),
    ('zéro virgule zéro', {'nom': 'X', 'B2': '0,00', 'LOG': '100'}, "Un pourcentage de 0 % : laissez la case vide pour exclure l'immeuble."),
    ('99,99', {'nom': 'X', 'B2': '49,99', 'LOG': '50'}, "La somme des pourcentages fait 99,99 % : elle doit faire 100 %."),
    ('100,01', {'nom': 'X', 'B2': '50,01', 'LOG': '50'}, "La somme des pourcentages fait 100,01 % : elle doit faire 100 %."),
]

@pytest.mark.parametrize('cas', REFUS_C20, ids=[c[0] for c in REFUS_C20])
def test_c20_refus_de_saisie_message_et_saisie_conservee(app_test, db_test, cas):
    semer_s_ir4b(db_test)
    nom, saisie, message = cas
    reponse = _creer(app_test, saisie['nom'], **{b: v for b, v in saisie.items() if b != 'nom'})
    page = BeautifulSoup(_html(reponse), 'html.parser')
    assert message in _alertes(page)
    creation = _formulaire_creation(page)
    assert _donnees(creation)['nom'] == saisie['nom']
    assert {b: _donnees(creation)[f'part_{b}'] for b in saisie if b != 'nom'} == {b: v for b, v in saisie.items() if b != 'nom'}
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition")[0][0] == 0

def test_c20_cent_pour_cent_sur_un_seul_immeuble_est_permis(app_test, db_test):
    semer_s_ir4b(db_test)
    assert _alertes(_suivre(app_test, _creer(app_test, 'Tout B2', B2='100'))) == ['Clé enregistrée.']

def test_c20_un_bien_rattache_ou_d_une_autre_societe_n_est_pas_un_immeuble(app_test, db_test):
    _semer_autre_societe(db_test)
    rattacher(db_test, 'GAR', 'LOG')
    for bien in ('GAR', 'AUT'):
        page = BeautifulSoup(_html(_creer(app_test, 'X', B2='50', LOG='50', **{bien: '10'})), 'html.parser')
        assert "Un pourcentage se saisit sur l'immeuble, pas sur un bien qui lui est rattaché." in _alertes(page), bien
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition")[0][0] == 0

def test_c20_nom_pris_actif_puis_archive_et_reactiver_rejoue_depuis_le_html(app_test, db_test):
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', B2='50', LOG='50'))
    assert "Une clé porte déjà ce nom : choisissez-en un autre." in _alertes(BeautifulSoup(_html(_creer(app_test, 'Surfaces', B2='100')), 'html.parser'))
    _suivre(app_test, _geste(app_test, _soupe(app_test), 'Surfaces', 'archiver'))
    page = BeautifulSoup(_html(_creer(app_test, 'Surfaces', B2='100')), 'html.parser')
    assert "Une clé archivée porte déjà ce nom : réactivez-la, ou choisissez un autre nom." in _alertes(page)
    reactiver = _ligne_cle(page, 'Surfaces').select_one('[data-testid="fiscal-2072-cle-reactiver"]')
    assert _alertes(_suivre(app_test, _poster(app_test, reactiver))) == ['Clé réactivée.']
    assert sql(db_test, "SELECT archive FROM cles_repartition")[0][0] == 0

@pytest.mark.parametrize('origine, ident', [('regularisation', f'{SOC}|{N}'), ('constat', '1'), ('depense', 'D-AUT-ASS'), ('depense', 'D-TF-B2'),
                                            ('depense', 'D-INCONNUE'), ('immeuble', 'LOG')])
def test_c21_charge_non_admise_refus_et_aucune_ligne_ecrite(app_test, db_test, origine, ident):
    _semer_autre_societe(db_test)
    reponse = app_test.post(f'{ROUTES}/cle-charge', data={'annee': str(N), 'origine': origine, 'id_origine': ident, 'id_cle': ''})
    assert "Cette charge ne se répartit pas." in _alertes(_html(reponse))
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")[0][0] == 0
    assert sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE entite_type = 'cle_repartition'")[0][0] == 0

def test_c21_cle_inconnue_ou_d_une_autre_societe_refusee(app_test, db_test):
    semer_s_ir4b(db_test)
    for brut in ('999', 'abc'):
        reponse = app_test.post(f'{ROUTES}/cle-charge', data={'annee': str(N), 'origine': 'depense', 'id_origine': 'D-TF-COM', 'id_cle': brut})
        assert "Clé inconnue pour cette société." in _alertes(_html(reponse)), brut
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")[0][0] == 0

def test_c26_conseil_emprunt_au_defaut_puis_absent_apres_un_choix(app_test, db_test):
    semer_p3(db_test)
    soupe = _soupe(app_test)
    emprunts = soupe.select('tr[data-testid="fiscal-2072-charge"][data-origine="tableau_emprunt"]')
    assert emprunts
    conseils = soupe.select('[data-testid="fiscal-2072-conseil-cle-emprunt"]')
    assert len(conseils) == len(emprunts) and all(_n(c.get_text()) == T_Q and 'no-print' in c['class'] for c in conseils)
    assert all(c.find_parent('tr') in emprunts for c in conseils)
    assert all(_n(_lue(e)[2]).startswith('Parts égales') for e in emprunts)
    _suivre(app_test, _creer(app_test, 'Moitié', B2='50', LOG='50'))
    soupe = _soupe(app_test)
    identifiant = soupe.select_one('tr[data-testid="fiscal-2072-cle"]')['data-id']
    for ligne in soupe.select('tr[data-testid="fiscal-2072-charge"][data-origine="tableau_emprunt"]'):
        suite = _suivre(app_test, _poster(app_test, ligne.select_one('form'), id_cle=identifiant))
        assert _lue(_ligne(suite, ligne['data-id'], 'tableau_emprunt'))[2] == 'Moitié'
        assert not suite.select(f'tr[data-id="{ligne["data-id"]}"] [data-testid="fiscal-2072-conseil-cle-emprunt"]')
        suite = _suivre(app_test, _poster(app_test, _ligne(suite, ligne['data-id'], 'tableau_emprunt').select_one('form'), id_cle=''))
        assert _lue(_ligne(suite, ligne['data-id'], 'tableau_emprunt'))[2] == 'Parts égales'
        assert not suite.select(f'tr[data-id="{ligne["data-id"]}"] [data-testid="fiscal-2072-conseil-cle-emprunt"]')
    assert soupe.select('tr[data-origine="depense"] [data-testid="fiscal-2072-conseil-cle-emprunt"]') == []

def test_t_e_t_g_et_conseil_absent_sur_une_ligne_fermee(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.fiscal as rf
    semer_p3(db_test)
    reel = rf.get_synthese_2072

    def falsifiee(*args, **kwargs):
        synthese = copy.deepcopy(reel(*args, **kwargs))
        cc = synthese['charges_communes']
        for charge in cc['charges']:
            if charge['origine'] == 'tableau_emprunt':
                charge['fermee'] = True
        cc['lignes_fermees'].append({'code': '250', 'libelle': 'Intérêts des emprunts', 'ecart': 1234})
        cc['non_attribue']['absent'] = 4567
        return synthese
    monkeypatch.setattr(rf, 'get_synthese_2072', falsifiee)
    soupe = _soupe(app_test)
    ferme = soupe.select_one('[data-testid="fiscal-2072-ligne-fermee"]')
    assert _n(ferme.get_text(' ')).startswith(T_E.format(libelle='Intérêts des emprunts', montant='12,34 €'))
    lien = ferme.select_one('a')
    assert lien.get_text(strip=True) == 'Voir les dépenses' and 'no-print' in lien['class']
    assert _n(soupe.select_one('[data-testid="fiscal-2072-part-immeuble-absent"]').get_text()) == T_G.format(annee=N, montant='45,67 €')
    for ligne in soupe.select('tr[data-testid="fiscal-2072-charge"][data-origine="tableau_emprunt"]'):
        assert _lue(ligne)[2] == 'Non répartie (voir plus bas)' and ligne.select('form') == []
        assert ligne.select('[data-testid="fiscal-2072-conseil-cle-emprunt"]') == []

def test_csrf_actif_le_jeton_du_html_suffit_et_sans_lui_le_post_est_refuse(app_test, db_test, monkeypatch):
    semer_s_ir4b(db_test)
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    page = BeautifulSoup(_html(app_test.get(f'{ROUTES}?annee={N}')), 'html.parser')
    formulaire = _formulaire_creation(page)
    assert _donnees(formulaire)['csrf_token']
    assert app_test.post(formulaire['action'], data={'annee': str(N), 'nom': 'X', 'part_B2': '100'}).status_code == 400
    assert _poster(app_test, formulaire, nom='X', part_B2='100').status_code == 302
    taxe = _ligne(page, 'D-TF-COM').select_one('form')
    assert _donnees(taxe)['csrf_token'] and 'csrf_token' in _donnees(_formulaire_creation(page))

def test_journal_en_echec_le_choix_est_enregistre_quand_meme(app_test, db_test, monkeypatch):
    import routes.fiscal as rf
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', B2='50', LOG='50'))

    def en_echec(*args, **kwargs):
        raise RuntimeError('journal indisponible')
    monkeypatch.setattr(rf, 'enregistrer_action', en_echec)
    soupe = _soupe(app_test)
    taxe = _ligne(soupe, 'D-TF-COM')
    identifiant = soupe.select_one('tr[data-testid="fiscal-2072-cle"]')['data-id']
    suite = _suivre(app_test, _poster(app_test, taxe.select_one('form'), id_cle=identifiant))
    assert _alertes(suite) == ['Répartition de la charge mise à jour.']
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")[0][0] == 1

MENTION_HORS_CADRE = "hors de la déclaration de l'année"
ADRESSE_ZZ = '99 rue Z 99100 Villefictive'

def _semer_cle_hors_cadre(app, db):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db)
    bien(db, 'ZZ', SOC, 'Appartement', 'Disponible')
    adresse(db, 'ZZ', ADRESSE_ZZ)
    assert _alertes(_suivre(app, _creer(app, 'Hors cadre', 'Une note', B2='60', ZZ='40'))) == ['Clé enregistrée.']
    sql(db, "UPDATE biens SET archive = 1 WHERE id_bien = 'ZZ'")
    return _soupe(app)

def _pourcentages_affiches(ligne_cle):
    return [_n(s.get_text()) for s in ligne_cle.select('[data-testid="fiscal-2072-cle-part"]')]

def test_2d2_la_carte_des_cles_montre_la_part_d_un_bien_hors_du_cadre_iv_et_le_total_fait_100(app_test, db_test):
    soupe = _semer_cle_hors_cadre(app_test, db_test)
    assert ADRESSE_ZZ not in soupe.select_one('[data-testid="fiscal-2072-annexes"]').get_text(' ')
    ligne_cle = _ligne_cle(soupe, 'Hors cadre')
    affiches = _pourcentages_affiches(ligne_cle)
    assert affiches == [f'IV-1 {_adresse(soupe, "B2")} : 60,00 %', f'{ADRESSE_ZZ} ({MENTION_HORS_CADRE}) : 40,00 %']
    hors = ligne_cle.select('[data-testid="fiscal-2072-cle-part"][data-hors-cadre="1"]')
    assert [(s['data-immeuble'], _n(s.get_text())) for s in hors] == [
        ('ZZ', f'{ADRESSE_ZZ} ({MENTION_HORS_CADRE}) : 40,00 %')]
    assert sum(int(e) * 100 + int(c) for e, c in (re.findall(r'(\d+),(\d\d) %$', t)[0] for t in affiches)) == 10000
    assert sql(db_test, "SELECT id_bien, part FROM cles_repartition_parts ORDER BY id_bien") == [('B2', 6000), ('ZZ', 4000)]

def test_2d2_dupliquer_rend_une_copie_complete_qui_s_enregistre_sans_refus(app_test, db_test):
    soupe = _semer_cle_hors_cadre(app_test, db_test)
    page = BeautifulSoup(_html(_geste(app_test, soupe, 'Hors cadre', 'dupliquer')), 'html.parser')
    creation = _formulaire_creation(page)
    envoye = _donnees(creation)
    assert envoye | {'csrf_token': ''} == {'csrf_token': '', 'annee': str(N), 'nom': 'Hors cadre (copie)', 'note': 'Une note',
                                            'part_B2': '60,00', 'part_B3': '', 'part_GAR': '', 'part_LOG': '', 'part_ZZ': '40,00'}
    champ = creation.select_one('input[name="part_ZZ"]')
    assert MENTION_HORS_CADRE in _n(creation.select_one(f'label[for="{champ["id"]}"]').get_text())
    suite = _suivre(app_test, _poster(app_test, creation, nom='Hors cadre bis'))
    assert _alertes(suite) == ['Clé enregistrée.']
    assert sql(db_test, "SELECT p.id_bien, p.part FROM cles_repartition_parts p JOIN cles_repartition c ON c.id_cle = p.id_cle "
                        "WHERE c.nom = 'Hors cadre bis' ORDER BY p.id_bien") == [('B2', 6000), ('ZZ', 4000)]
    copie = _ligne_cle(suite, 'Hors cadre bis')
    assert _pourcentages_affiches(copie) == _pourcentages_affiches(_ligne_cle(suite, 'Hors cadre'))

def test_2d3_t_g_sur_un_semis_reel_texte_entier_et_montant_calcule_a_la_main(app_test, db_test):
    """Documentation retirée de la version publique."""
    soupe = _semer_cle_hors_cadre(app_test, db_test)
    assert not soupe.select('[data-testid="fiscal-2072-part-immeuble-absent"]')
    identifiant = _ligne_cle(soupe, 'Hors cadre')['data-id']
    suite = _suivre(app_test, _poster(app_test, _ligne(soupe, 'D-TF-COM').select_one('form'), id_cle=identifiant))
    ligne = _lue(_ligne(suite, 'D-TF-COM'))
    assert ligne[1] == 120000 and ligne[2] == 'Hors cadre' and ligne[3]['B2'] == 72000 and ligne[4] == 48000, ligne
    textes = suite.select('[data-testid="fiscal-2072-part-immeuble-absent"]')
    assert len(textes) == 1
    assert _n(textes[0].get_text()) == T_G.format(annee=N, montant='480,00 €')
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")[0][0] == 1

def test_2d2_un_bien_archive_jamais_nomme_par_une_cle_reste_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_cle_hors_cadre(app_test, db_test)
    bien(db_test, 'YY', SOC, 'Appartement', 'Disponible')
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'YY'")
    page = BeautifulSoup(_html(_creer(app_test, 'Neuve', B2='60', YY='40')), 'html.parser')
    assert "Un pourcentage se saisit sur l'immeuble, pas sur un bien qui lui est rattaché." in _alertes(page)
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition WHERE nom = 'Neuve'")[0][0] == 0
