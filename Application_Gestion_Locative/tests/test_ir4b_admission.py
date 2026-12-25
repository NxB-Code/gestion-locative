"""Documentation retirée de la version publique."""
import ast
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from db.cles_repartition import CleRepartitionRefusee, biens_admis_dans_une_cle
from db.fiscal import get_synthese_2072
from tests.ir4_outils import ADRESSE_LOG, N, SOC, adresse, bien, depense, locataire, loyers, rattacher, societe, sql
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import (
    ADRESSE_ZZ, MENTION_HORS_CADRE, _alertes, _cent, _creer, _donnees, _formulaire_creation, _geste, _html, _ligne, _ligne_cle, _lue, _n,
    _poster,_semer_cle_hors_cadre, _soupe, _suivre,
)

ENREGISTREE = ['Clé enregistrée.']
REFUS_RATTACHE = "Un pourcentage se saisit sur l'immeuble, pas sur un bien qui lui est rattaché."
REFUS_INEXISTANT = "Le bien « FANTOME » n'existe plus : retirez sa ligne de la clé (videz sa case), puis enregistrez."
APP = Path(__file__).resolve().parent.parent
MODULE = 'db/cles_repartition.py'
ROUTE = 'routes/fiscal.py'

def _refus(app, nom, **parts):
    """Documentation retirée de la version publique."""
    return _alertes(BeautifulSoup(_html(_creer(app, nom, **parts)), 'html.parser'))

def _nb_cles(db, nom):
    return sql(db, "SELECT COUNT(*) FROM cles_repartition WHERE nom = ?", (nom,))[0][0]

def _semer_autre_societe_seule(db):
    societe(db, 'SOC-AUT')

def test_2d7_la_carte_n_affiche_pas_la_mention_hors_declaration_pour_un_bien_rattache(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    assert _alertes(_suivre(app_test, _creer(app_test, 'Logement et parking', '', LOG='60', GAR='40'))) == ENREGISTREE
    rattacher(db_test, 'GAR', 'LOG')
    soupe = _soupe(app_test)
    ligne_cle = _ligne_cle(soupe, 'Logement et parking')
    parts = ligne_cle.select('[data-testid="fiscal-2072-cle-part"]')
    assert {s['data-immeuble'] for s in parts} == {'LOG', 'GAR'}
    gar = next(s for s in parts if s['data-immeuble'] == 'GAR')
    assert _n(gar.get_text()) == f'{ADRESSE_LOG} : 40,00 %'
    assert MENTION_HORS_CADRE not in _n(gar.get_text()) and gar.get('data-hors-cadre') is None
    assert ligne_cle.select('[data-testid="fiscal-2072-cle-part"][data-hors-cadre="1"]') == []

def test_2d7_un_bien_archive_hors_du_cadre_garde_la_mention_a_cote_d_un_rattache(app_test, db_test):
    semer_s_ir4b(db_test)
    bien(db_test, 'ZZ', SOC, 'Appartement', 'Disponible')
    adresse(db_test, 'ZZ', ADRESSE_ZZ)
    assert _alertes(_suivre(app_test, _creer(app_test, 'Mixte', '', LOG='50', GAR='30', ZZ='20'))) == ENREGISTREE
    rattacher(db_test, 'GAR', 'LOG')
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'ZZ'")
    ligne_cle = _ligne_cle(_soupe(app_test), 'Mixte')
    hors = ligne_cle.select('[data-testid="fiscal-2072-cle-part"][data-hors-cadre="1"]')
    assert [(s['data-immeuble'], _n(s.get_text())) for s in hors] == [('ZZ', f'{ADRESSE_ZZ} ({MENTION_HORS_CADRE}) : 20,00 %')]
    rattaches = ligne_cle.select('[data-testid="fiscal-2072-cle-part"][data-rattache="1"]')
    assert [(s['data-immeuble'], _n(s.get_text())) for s in rattaches] == [('GAR', f'{ADRESSE_LOG} : 30,00 %')]

def test_2d7_a_un_archive_deja_nomme_par_une_cle_de_la_societe_la_copie_s_enregistre(app_test, db_test):
    soupe = _semer_cle_hors_cadre(app_test, db_test)
    copie = BeautifulSoup(_html(_geste(app_test, soupe, 'Hors cadre', 'dupliquer')), 'html.parser')
    suite = _suivre(app_test, _poster(app_test, _formulaire_creation(copie), nom='Copie archive'))
    assert _alertes(suite) == ENREGISTREE
    assert sql(db_test, "SELECT p.id_bien, p.part FROM cles_repartition_parts p JOIN cles_repartition c ON c.id_cle = p.id_cle "
                        "WHERE c.nom = 'Copie archive' ORDER BY p.id_bien") == [('B2', 6000), ('ZZ', 4000)]

def test_2d7_b_un_rattache_deja_nomme_par_une_cle_de_la_societe_la_copie_s_enregistre(app_test, db_test):
    semer_s_ir4b(db_test)
    assert _alertes(_suivre(app_test, _creer(app_test, 'Base', '', LOG='60', GAR='40'))) == ENREGISTREE
    rattacher(db_test, 'GAR', 'LOG')
    soupe = _soupe(app_test)
    copie = BeautifulSoup(_html(_geste(app_test, soupe, 'Base', 'dupliquer')), 'html.parser')
    creation = _formulaire_creation(copie)
    assert _donnees(creation)['part_GAR'] == '40,00'
    assert _alertes(_suivre(app_test, _poster(app_test, creation, nom='Base bis'))) == ENREGISTREE
    assert sql(db_test, "SELECT p.id_bien, p.part FROM cles_repartition_parts p JOIN cles_repartition c ON c.id_cle = p.id_cle "
                        "WHERE c.nom = 'Base bis' ORDER BY p.id_bien") == [('GAR', 4000), ('LOG', 6000)]

def test_2d7_c_un_rattache_jamais_nomme_par_une_cle_est_refuse(app_test, db_test):
    semer_s_ir4b(db_test)
    rattacher(db_test, 'GAR', 'LOG')
    assert REFUS_RATTACHE in _refus(app_test, 'Neuve', B2='60', GAR='40')
    assert _nb_cles(db_test, 'Neuve') == 0

def test_2d7_d_un_archive_jamais_nomme_par_une_cle_est_refuse(app_test, db_test):
    semer_s_ir4b(db_test)
    bien(db_test, 'YY', SOC, 'Appartement', 'Disponible')
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'YY'")
    assert REFUS_RATTACHE in _refus(app_test, 'Neuve', B2='60', YY='40')
    assert _nb_cles(db_test, 'Neuve') == 0

def test_2d7_e_un_bien_nomme_seulement_par_une_cle_d_une_autre_societe_est_refuse(app_test, db_test):
    semer_s_ir4b(db_test)
    _semer_autre_societe_seule(db_test)
    bien(db_test, 'ZA', SOC, 'Appartement', 'Disponible')
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'ZA'")
    sql(db_test, "INSERT INTO cles_repartition (id_societe, nom, note, archive, cree_le) VALUES ('SOC-AUT', 'Autre', '', 0, '2026-01-01T00:00:00')")
    sql(db_test, "INSERT INTO cles_repartition_parts (id_cle, id_bien, part) SELECT id_cle, 'ZA', 10000 FROM cles_repartition WHERE nom = 'Autre'")
    assert REFUS_RATTACHE in _refus(app_test, 'Neuve', B2='60', ZA='40')
    assert _nb_cles(db_test, 'Neuve') == 0

def test_2d7_f_un_identifiant_inexistant_est_refuse_avec_son_motif(app_test, db_test):
    semer_s_ir4b(db_test)
    assert REFUS_INEXISTANT in _refus(app_test, 'Neuve', B2='60', FANTOME='40')
    assert _nb_cles(db_test, 'Neuve') == 0

def test_2d8_le_refus_d_un_bien_disparu_nomme_l_adresse_gardee_au_journal(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    sql(db_test, "INSERT INTO journal_audit (type_action, entite_type, entite_id, description) "
                 "VALUES ('creation', 'bien', 'FANTOME', 'Bien « 12 rue des Lilas 99300 Port-Exemple » créé')")
    _soupe(app_test)
    dernier = sql(db_test, "SELECT COALESCE(MAX(id_action), 0) FROM journal_audit")[0][0]
    attendu = "Le bien « 12 rue des Lilas 99300 Port-Exemple » n'existe plus : retirez sa ligne de la clé (videz sa case), puis enregistrez."
    assert attendu in _refus(app_test, 'Neuve', B2='60', FANTOME='40')
    assert _nb_cles(db_test, 'Neuve') == 0
    assert sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE id_action > ?", (dernier,))[0][0] == 0
    sql(db_test, "DELETE FROM journal_audit WHERE entite_id = 'FANTOME'")
    sql(db_test, "INSERT INTO journal_audit (type_action, entite_type, entite_id, description) VALUES "
                 "('modification', 'bien', 'FANTOME', 'Immeuble 7 rue Exemple 99300 Port-Exemple : non offert à la location en 2025 (déclaré par le bailleur)')")
    assert "Le bien « 7 rue Exemple 99300 Port-Exemple » n'existe plus" in ' '.join(_refus(app_test, 'Neuve', B2='60', FANTOME='40'))

def test_2d7_g_un_bien_passe_a_une_autre_societe_deja_nomme_par_une_cle_est_admis(app_test, db_test):
    semer_s_ir4b(db_test)
    _semer_autre_societe_seule(db_test)
    bien(db_test, 'MV', SOC, 'Appartement', 'Disponible')
    adresse(db_test, 'MV', '5 rue V 99100 Villefictive')
    assert _alertes(_suivre(app_test, _creer(app_test, 'Passe', '', B2='60', MV='40'))) == ENREGISTREE
    sql(db_test, "UPDATE biens SET id_societe = 'SOC-AUT' WHERE id_bien = 'MV'")
    soupe = _soupe(app_test)
    copie = BeautifulSoup(_html(_geste(app_test, soupe, 'Passe', 'dupliquer')), 'html.parser')
    assert _alertes(_suivre(app_test, _poster(app_test, _formulaire_creation(copie), nom='Passe bis'))) == ENREGISTREE
    assert sql(db_test, "SELECT p.id_bien, p.part FROM cles_repartition_parts p JOIN cles_repartition c ON c.id_cle = p.id_cle "
                        "WHERE c.nom = 'Passe bis' ORDER BY p.id_bien") == [('B2', 6000), ('MV', 4000)]

def test_2d7_h_une_cle_qui_nomme_un_bien_disparu_s_affiche_sans_erreur_et_se_corrige(app_test, db_test):
    semer_s_ir4b(db_test)
    sql(db_test, "INSERT INTO cles_repartition (id_societe, nom, note, archive, cree_le) VALUES (?, 'Orpheline', '', 0, '2026-01-01T00:00:00')", (SOC,))
    sql(db_test, "INSERT INTO cles_repartition_parts (id_cle, id_bien, part) SELECT id_cle, 'FANTOME', 4000 FROM cles_repartition WHERE nom = 'Orpheline'")
    sql(db_test, "INSERT INTO cles_repartition_parts (id_cle, id_bien, part) SELECT id_cle, 'B2', 6000 FROM cles_repartition WHERE nom = 'Orpheline'")
    soupe = _soupe(app_test)
    assert [_n(s.get_text()) for s in _ligne_cle(soupe, 'Orpheline').select('[data-testid="fiscal-2072-cle-part"]')][-1] == \
        f"FANTOME ({MENTION_HORS_CADRE}) : 40,00 %"
    copie = BeautifulSoup(_html(_geste(app_test, soupe, 'Orpheline', 'dupliquer')), 'html.parser')
    creation = _formulaire_creation(copie)
    assert REFUS_INEXISTANT in _alertes(BeautifulSoup(_html(_poster(app_test, creation, nom='Orpheline bis')), 'html.parser'))
    corrigee = _poster(app_test, creation, nom='Orpheline bis', part_FANTOME='', part_B2='100')
    assert _alertes(_suivre(app_test, corrigee)) == ENREGISTREE

def test_2d7_a5_tout_bien_propose_par_le_formulaire_est_admis_a_l_enregistrement(app_test, db_test):
    semer_s_ir4b(db_test)
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'B2'")
    formulaire = _formulaire_creation(_soupe(app_test))
    champs = [nom for nom in _donnees(formulaire) if nom.startswith('part_')]
    assert 'part_B2' in champs and len(champs) >= 4
    vides = {champ: '' for champ in champs}
    for rang, champ in enumerate(champs):
        reponse = _poster(app_test, formulaire, nom=f'Solo {rang}', **vides | {champ: '100'})
        assert _alertes(_suivre(app_test, reponse)) == ENREGISTREE, champ
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition WHERE nom LIKE 'Solo %'")[0][0] == len(champs)

def test_2d7_a5_le_principal_archive_du_cadre_n_est_plus_refuse_comme_rattache(app_test, db_test):
    semer_s_ir4b(db_test)
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'B2'")
    suite = _suivre(app_test, _creer(app_test, 'Vendu', '', B2='50', LOG='50'))
    assert _alertes(suite) == ENREGISTREE
    assert not any('rattaché' in texte for texte in _alertes(suite))

def test_2d7_a5_de_bout_en_bout_la_part_du_bien_sorti_est_posee_sur_sa_ligne_d_annexe(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'B2'")
    soupe = _suivre(app_test, _creer(app_test, 'Moitie', '', B2='50', LOG='50'))
    identifiant = _ligne_cle(soupe, 'Moitie')['data-id']
    suite = _suivre(app_test, _poster(app_test, _ligne(soupe, 'D-TF-COM').select_one('form'), id_cle=identifiant))
    ligne = _lue(_ligne(suite, 'D-TF-COM'))
    assert ligne[1] == 120000 and ligne[2] == 'Moitie' and ligne[3]['B2'] == 60000 and ligne[3]['LOG'] == 60000, ligne
    synthese = get_synthese_2072(SOC, N)
    b2 = next(i for i in synthese['immeubles'] if i['id_bien'] == 'B2')
    assert b2['lignes']['227'] == 50000 + 60000
    charge = next(c for c in synthese['charges_communes']['charges'] if c['id'] == 'D-TF-COM')
    assert charge['parts'] == {'B2': 60000, 'LOG': 60000} and charge['reste'] == 0

def test_2d7_a5_un_archive_a_renseigner_nomme_par_la_cle_garde_sa_part_non_repartie(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    bien(db_test, 'ARC', SOC, 'Appartement', 'Disponible')
    adresse(db_test, 'ARC', '40 rue D 99100 Villefictive')
    depense(db_test, 'D-ARC-TF', 'Taxe foncière', 15000, f'{N}-10-15', SOC, 'ARC', part_teom=0)
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'ARC'")
    soupe = _suivre(app_test, _creer(app_test, 'Reste', '', B2='50', ARC='50'))
    identifiant = _ligne_cle(soupe, 'Reste')['data-id']
    suite = _suivre(app_test, _poster(app_test, _ligne(soupe, 'D-TF-COM').select_one('form'), id_cle=identifiant))
    charge = next(c for c in get_synthese_2072(SOC, N)['charges_communes']['charges'] if c['id'] == 'D-TF-COM')
    assert charge['parts'] == {'B2': 60000} and charge['reste'] == 60000, charge
    assert charge['motifs_reste'] == ['a_renseigner'] and charge['restes'] == {'a_renseigner': 60000}
    assert charge['en_attente'] == 60000
    attente = _ligne(suite, 'D-TF-COM').select_one('[data-testid="fiscal-2072-charge-en-attente"]')
    assert attente is not None and _cent(attente.get_text()) == 60000

def _production(extensions=('.py',)):
    for chemin in sorted(APP.rglob('*')):
        rel = chemin.relative_to(APP).as_posix()
        if chemin.suffix in extensions and chemin.is_file() and not rel.startswith(('tests/', 'Verifications/', '.venv')) \
                and '/.venv' not in rel:
            yield rel, chemin.read_text(encoding='utf-8-sig', errors='replace')

def _fonction(source, nom):
    arbre = ast.parse(source)
    return next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == nom)

def _appels(noeud, nom):
    return [n for n in ast.walk(noeud) if isinstance(n, ast.Call)
            and (getattr(n.func, 'id', None) == nom or getattr(n.func, 'attr', None) == nom)]

APPEL = 'biens_admis_dans_une_cle(conn, id_societe, annee_int, parts, noms_connus=_noms_connus_des_biens(conn, parts))'

def _admission_dans_la_route(source):
    """Documentation retirée de la version publique."""
    route = _fonction(source, 'fiscal_2072_cles')
    affectations = [n for n in ast.walk(route) if isinstance(n, ast.Assign) and _appels(n.value, 'biens_admis_dans_une_cle')]
    appels = _appels(route, 'creer_cle')
    if not (len(affectations) == 1 and len(appels) == 1 and len(appels[0].args) == 6 and isinstance(appels[0].args[5], ast.Name)
            and [t.id for t in affectations[0].targets] == [appels[0].args[5].id]):
        return False
    appel = affectations[0].value
    if not (isinstance(appel, ast.Call) and getattr(appel.func, 'id', None) == 'biens_admis_dans_une_cle'):
        return False
    noms = [ast.unparse(a) for a in appel.args], [(k.arg, ast.unparse(k.value)) for k in appel.keywords]
    attendu = (['conn', 'id_societe', 'annee_int', 'parts'], [('noms_connus', '_noms_connus_des_biens(conn, parts)')])
    return noms == attendu and len(_appels(ast.parse(source), 'biens_admis_dans_une_cle')) == 1

def test_2d7_verrou_les_appelants_de_la_fonction_d_admission_forment_une_liste_fermee():
    appelants = {rel for rel, texte in _production() if re.search(r'\bbiens_admis_dans_une_cle\s*\(', texte)}
    assert MODULE in appelants
    assert appelants == {MODULE, ROUTE}, sorted(appelants)
    creeurs = {rel for rel, texte in _production() if re.search(r'\bcreer_cle\s*\(', texte)}
    assert creeurs == {MODULE, ROUTE}, sorted(creeurs)

def test_2d7_verrou_la_route_ne_decide_rien_de_l_admission():
    source = (APP / ROUTE).read_text(encoding='utf-8-sig')
    assert _admission_dans_la_route(source)
    route = ast.get_source_segment(source, _fonction(source, 'fiscal_2072_cles'))
    for interdit in ('biens_hors_cadre_des_cles', 'id_bien_principal', 'archive', 'principaux', 'normaliser_rattachement',
                     'get_synthese_2072(id_societe, annee_int) or'):
        assert interdit not in route, interdit
    assert APPEL in source
    mutations = {
        'cadre = list(parts)': source.replace(APPEL, 'biens_admis_dans_une_cle(conn, id_societe, list(parts), parts, '
                                                     'noms_connus=_noms_connus_des_biens(conn, parts))'),
        'résultat + list(parts)': source.replace(APPEL, APPEL + ' + list(parts)'),
        'admis = list(parts)': source.replace('creer_cle(conn, id_societe, nom, note, parts, admis)',
                                              'creer_cle(conn, id_societe, nom, note, parts, list(parts))'),
        'année voisine': source.replace(APPEL, APPEL.replace('annee_int,', 'annee_int + 1,')),
        'argument en plus': source.replace(APPEL, APPEL.replace('parts, noms', 'parts, [], noms')),
    }
    for nom, falsifiee in mutations.items():
        assert falsifiee != source and not _admission_dans_la_route(falsifiee), nom

def test_2d9_verrou_un_seul_appel_dans_toute_la_route_et_dans_tout_le_depot():
    source = (APP / ROUTE).read_text(encoding='utf-8-sig')
    assert len(_appels(ast.parse(source), 'biens_admis_dans_une_cle')) == 1
    seconde = source + "\n\ndef _second_appel(conn, id_societe, annee_int, parts):\n    return " + APPEL + "\n"
    assert not _admission_dans_la_route(seconde)
    appels = {rel: len(_appels(ast.parse(texte), 'biens_admis_dans_une_cle')) for rel, texte in _production()
              if re.search(r'\bbiens_admis_dans_une_cle\s*\(', texte)}
    assert appels == {MODULE: 0, ROUTE: 1}, appels

def test_2d9_verrou_la_signature_ne_prend_ni_principaux_ni_cadre():
    source = (APP / MODULE).read_text(encoding='utf-8-sig')
    arguments = [a.arg for a in _fonction(source, 'biens_admis_dans_une_cle').args.args]
    assert arguments == ['conn', 'id_societe', 'annee', 'parts', 'noms_connus'], arguments

def test_2d9_verrou_seule_la_fonction_d_admission_lit_la_fiche_et_l_archivage_des_biens():
    source = (APP / MODULE).read_text(encoding='utf-8-sig')
    admission = ast.get_source_segment(source, _fonction(source, 'biens_admis_dans_une_cle'))
    assert 'id_bien_principal' not in source
    assert 'FROM biens' not in admission and 'normaliser_rattachement' not in source
    assert source.count('fiche_du_bien') == admission.count('fiche_du_bien') >= 2
    assert 'get_synthese_2072(id_societe, annee)' in admission
    hors_admission = source.replace(admission, '')
    assert re.findall(r'archive\s*==\s*1', hors_admission) == []

def _admis(app, annee, societe_id=SOC, parts=None):
    from db.core import get_db_context
    with get_db_context() as conn:
        return biens_admis_dans_une_cle(conn, societe_id, annee, parts)

def test_2d9_un_cadre_vide_est_refuse(app_test, db_test):
    semer_s_ir4b(db_test)
    societe(db_test, 'SOC-VIDE')
    with pytest.raises(CleRepartitionRefusee) as exc:
        _admis(app_test, N, 'SOC-VIDE')
    assert "Aucun immeuble n'est déclaré au cadre IV" in str(exc.value)

def test_2d9_la_fonction_lit_le_cadre_de_l_annee_recue_et_pas_d_une_voisine(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    bien(db_test, 'ZN', SOC, 'Appartement', 'Disponible')
    adresse(db_test, 'ZN', '9 rue Z 99100 Villefictive')
    locataire(db_test, 'L-ZN', 'ZN', entree=f'{N}-01-01')
    loyers(db_test, 'L-ZN', range(1, 13), loyer=30000, annee=N)
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'ZN'")
    cadre = {n: {i['id_bien'] for i in get_synthese_2072(SOC, n)['immeubles']} for n in (N - 1, N, N + 1)}
    assert 'ZN' in cadre[N] and 'ZN' not in cadre[N - 1] and 'ZN' not in cadre[N + 1], cadre
    assert 'ZN' in _admis(app_test, N)
    assert 'ZN' not in _admis(app_test, N - 1) and 'ZN' not in _admis(app_test, N + 1)
    for principal in cadre[N]:
        assert principal in _admis(app_test, N)
