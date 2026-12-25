"""Documentation retirée de la version publique."""
import json
import re
import sqlite3
from html import unescape

import pytest

from tests.test_lot_b6_sauvegarde_avant_migration import (   # noqa: F401  (fixtures importees)
    _a_la_table, _avant_migration, _ids_traces, _sql, base, dest,
)

SOC = 'SOC-E1'
AUTRE_SOC = 'SOC-E2'
BIEN = 'BIEN-E1'
BIEN_AUTRE = 'BIEN-E2'

EN_TETE_S1 = 'Date\tÉchéance\tIntérêts\tCapital amorti\tAssurance\tCapital restant dû\tTaux'
LIGNES_S1 = (
    '05/01/2026\t2 318,46\t412,35\t1 881,11\t25,00\t98 118,89\t4,18',
    '05/02/2026\t2 318,46\t409,66\t1 883,80\t25,00\t96 235,09\t4,18',
    '05/03/2026\t2 318,46\t406,68\t1 886,78\t25,00\t94 348,31\t4,18',
)

def _tsv(*lignes):
    return '\n'.join(lignes)

def _semer(db):
    conn = sqlite3.connect(db)
    for id_soc in (SOC, AUTRE_SOC):
        conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
                     "VALUES (?, ?, 'IR', 0)", (id_soc, 'SCI ' + id_soc))
    for id_bien, id_soc in ((BIEN, SOC), (BIEN_AUTRE, AUTRE_SOC)):
        conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, "
                     "charges_base, surface_m2, statut_bien, archive) VALUES (?, ?, ?, 70000, 6000, 45.0, "
                     "'Loué', 0)", (id_bien, id_soc, '1 rue ' + id_bien))
    conn.commit()
    conn.close()

@pytest.fixture
def env(app_test, db_test):
    _semer(db_test)
    return app_test

def _nb(db, table='emprunt_echeances'):
    return _sql(db, f'SELECT COUNT(*) FROM {table}')[0][0]

def _creer(client, libelle='Prêt test', capital='100000,00', id_bien='', societe=SOC, preteur='Banque test'):
    r = client.post('/emprunts/creer', data={'societe': societe, 'libelle': libelle, 'capital': capital,
                                              'id_bien': id_bien, 'preteur': preteur})
    assert r.status_code == 302, r.get_data(as_text=True)[:500]
    return int(re.search(r'/emprunts/(\d+)$', r.headers['Location']).group(1))

def _coller(client, id_emprunt, texte):
    return client.post(f'/emprunts/{id_emprunt}/tableau', data={'collage': texte})

def _detail(client, id_emprunt):
    r = client.get(f'/emprunts/{id_emprunt}')
    assert r.status_code == 200
    return r.get_data(as_text=True)

def _erreur(reponse):
    m = re.search(r'data-testid="emprunt-erreur">(.*?)</div>', reponse.get_data(as_text=True), re.S)
    assert m, 'aucun bloc d\'erreur dans la page'
    return unescape(m.group(1)).replace(' ', ' ')

def _codes(html):
    return re.findall(r'data-avertissement="(W\d)"', html)

def _texte(html, code):
    """Documentation retirée de la version publique."""
    (texte, *_) = [unescape(t).replace(' ', ' ') for t in
                   re.findall(r'data-avertissement="%s">(.*?)</div>' % code, html, re.S)]
    return texte

def _etat(html):
    return re.search(r'data-testid="pastille-emprunt" data-etat="(\w+)"', html).group(1)

def _lignes(db, id_emprunt):
    return _sql(db, 'SELECT date_echeance, capital, interets, assurance, restant_du FROM emprunt_echeances '
                    'WHERE id_emprunt=? ORDER BY date_echeance', (id_emprunt,))

@pytest.mark.parametrize('titre,role', [
    ('Date', 'date'), ('DATE D\'ÉCHÉANCE', 'date'), ('Échéance du', 'date'),
    ('Capital amorti', 'capital'), ('Amortissement', 'capital'), ('Capital remboursé', 'capital'),
    ('  capital  ', 'capital'),
    ('Capital restant dû', 'restant_du'), ('CRD', 'restant_du'), ('Capital dû', 'restant_du'),
    ('Intérêts', 'interets'), ('INTERETS', 'interets'),
    ('Assurance', 'assurance'), ('Assurance emprunteur', 'assurance'),
    ('Échéance', 'total'), ('Mensualité', 'total'), ('Total', 'total'),
    ('Échéance hors assurance', 'total_hors_assurance'), ('Échéance sans assurance', 'total_hors_assurance'),
    ('Échéance avec assurance', 'total'), ('Mensualité TTC', 'total'),
    ('Échéance (capital + intérêts)', 'total'), ("Capital et intérêts de l'échéance", 'total'),
    ("Intérêts de l'échéance", 'interets'), ("Capital de l'échéance", 'capital'),
    ('N° échéance', None), ('Échéance n°', None), ('Rang', None), ("Nb d'échéances", None),
    ('N°', None), ('Taux', None), ('', None),
])
def test_role_des_colonnes_par_leurs_mots(titre, role):
    from db.emprunts import role_colonne
    assert role_colonne(titre) == role

@pytest.mark.parametrize('saisie,centimes', [
    ('2 318,46', 231846), ('2318.46', 231846), ('2 318,46 €', 231846),
    ('2 318,46 €', 231846), ('2 318,46', 231846), ('1.234,56', 123456),
    ('0', 0), ('25,00', 2500), ('-5,00', -500),
    ('12,3a', None), ('', None), ('abc', None), ('1e3', None), ('nan', None),
    ('1.2.3', None), ('1,2,3', None),
    ('-', 0), ('–', 0), ('—', 0), (' - ', 0),
    ('1.234,567', None), ('1,234,567.891', None), ('1.234,5', 123450), ('1,234.56', 123456),
    ('1.234,', None),
    ('1.234', None),
])
def test_montants_francais_lus_ou_refuses(saisie, centimes):
    from db.emprunts import montant_saisi_en_centimes
    assert montant_saisi_en_centimes(saisie) == centimes

def test_s1_en_tete_dans_le_desordre_capital_interets_assurance_restant_ranges_par_leur_titre(env, db_test):
    id_e = _creer(env, capital='100000,00')

    r = env.post(f'/emprunts/{id_e}/tableau', data={'collage': _tsv(EN_TETE_S1, *LIGNES_S1)},
                 follow_redirects=True)

    assert r.status_code == 200
    assert _lignes(db_test, id_e) == [
        ('2026-01-05', 188111, 41235, 2500, 9811889),
        ('2026-02-05', 188380, 40966, 2500, 9623509),
        ('2026-03-05', 188678, 40668, 2500, 9434831),
    ]
    page = unescape(r.get_data(as_text=True)).replace(' ', ' ')
    assert 'Colonne(s) ignorée(s) : Taux.' in page
    assert 'Pas de colonne assurance' not in page

def test_s1_sans_colonne_assurance_ni_restant_les_defauts_sont_dits(env, db_test):
    id_e = _creer(env)

    r = env.post(f'/emprunts/{id_e}/tableau', data={'collage': _tsv('Date;Capital;Intérêts',
                                                                     '05/01/2026;1 881,11;412,35')},
                 follow_redirects=True)

    assert _lignes(db_test, id_e) == [('2026-01-05', 188111, 41235, 0, None)]
    assert 'Pas de colonne assurance' in r.get_data(as_text=True)

def test_s1_cellule_assurance_vide_vaut_zero_et_dates_iso_acceptees(env, db_test):
    id_e = _creer(env)

    _coller(env, id_e, _tsv('Date\tCapital\tIntérêts\tAssurance', '2026-01-05\t1 881,11\t412,35\t'))

    assert _lignes(db_test, id_e) == [('2026-01-05', 188111, 41235, 0, None)]

def test_s1_titre_colonne_n_echeance_est_ignore_et_ne_sert_pas_de_controle(env, db_test):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv('N° échéance\tDate\tCapital\tIntérêts', '1\t05/01/2026\t1 881,11\t412,35'))

    assert r.status_code == 302
    assert _lignes(db_test, id_e) == [('2026-01-05', 188111, 41235, 0, None)]

EN_TETE_TOTAL = 'Date\tCapital\tIntérêts\tAssurance\tÉchéance'

@pytest.mark.parametrize('total', ['2 318,47', '2 318,45', '2 318,46'], ids=['plus_1c', 'moins_1c', 'exact'])
def test_s2_ecart_de_un_centime_accepte(env, db_test, total):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv(EN_TETE_TOTAL, '05/01/2026\t1 881,11\t412,35\t25,00\t' + total))

    assert r.status_code == 302 and _nb(db_test) == 1

@pytest.mark.parametrize('total', ['2 318,48', '2 318,44'], ids=['plus_2c', 'moins_2c'])
def test_s2_ecart_de_deux_centimes_refuse_avec_le_numero_de_ligne(env, db_test, total):
    id_e = _creer(env)

    texte = '\n' + _tsv(EN_TETE_TOTAL, '05/01/2026\t1 881,11\t412,35\t25,00\t2 318,46', '',
                        '05/02/2026\t1 883,80\t409,66\t25,00\t' + total)
    r = _coller(env, id_e, texte)

    assert r.status_code == 422
    assert 'Ligne 5' in _erreur(r) and 'colonnes décalées' in _erreur(r)
    assert _nb(db_test) == 0

TITRES = 'Date\tCapital\tIntérêts'

def _avec_une_echeance_existante(env, db_test):
    id_e = _creer(env)
    _coller(env, id_e, _tsv(TITRES, '05/12/2025\t1 000,00\t300,00'))
    assert _nb(db_test) == 1
    return id_e

@pytest.mark.parametrize('lignes,attendu', [
    (('05/01/2026\t1 881,11\t412,35', '05/02/2026\t12,3a\t409,66', '05/03/2026\t1 886,78\t406,68'),
     ('Ligne 3', 'montant illisible')),
    (('05/01/2026\t1 881,11\t412,35', '05/02/2026\t1.2.3\t409,66', '05/03/2026\t1 886,78\t406,68'),
     ('Ligne 3', 'montant illisible')),
    (('05/01/2026\t1 881,11\t412,35', '31/02/2026\t1 883,80\t409,66', '05/03/2026\t1 886,78\t406,68'),
     ('Ligne 3', 'date illisible ou inexistante')),
    (('05/01/2026\t1 881,11\t412,35', '05/12/2025\t1 883,80\t409,66', '05/03/2026\t1 886,78\t406,68'),
     ('Ligne 3', 'existe déjà')),
    (('05/01/2026\t1 881,11\t412,35', '05/02/2026\t1 883,80\t409,66', '05/01/2026\t1 886,78\t406,68'),
     ('Ligne 4', 'figure déjà ligne 2')),
    (('05/01/2026\t1 881,11\t412,35', '05/02/2026\t-1,00\t409,66'),
     ('Ligne 3', 'montant négatif')),
    (('05/01/2026\t1 881,11\t412,35', '05/02/2026\t\t409,66'),
     ('Ligne 3', 'montant illisible')),
], ids=['montant_illisible', 'montant_1_2_3', 'date_31_fevrier', 'date_deja_presente', 'date_en_double_dans_le_collage',
        'montant_negatif', 'capital_vide'])
def test_s3_une_seule_ligne_fautive_refuse_tout_et_n_ecrit_rien(env, db_test, lignes, attendu):
    id_e = _avec_une_echeance_existante(env, db_test)
    avant = _lignes(db_test, id_e)

    r = _coller(env, id_e, _tsv(TITRES, *lignes))

    assert r.status_code == 422
    message = _erreur(r)
    for fragment in attendu:
        assert fragment in message, message
    assert _nb(db_test) == 1 and _lignes(db_test, id_e) == avant

    zone = unescape(re.search(r'<textarea[^>]*>(.*?)</textarea>', r.get_data(as_text=True), re.S).group(1))
    assert zone.strip() == _tsv(TITRES, *lignes)

@pytest.mark.parametrize('collage,fragment', [
    ('', 'vide'),
    ('   \n  \n', 'vide'),
    ('Date\tCapital', 'obligatoire'),
    ('Date\tCapital\tIntérêts', 'aucune échéance'),
    ('Date\tCapital\tCapital amorti\tIntérêts\n05/01/2026\t1\t2\t3', 'même rôle'),
    ('Date Capital Intérêts\n05/01/2026 1 2', 'séparateur'),
    ('Date\tCapital\tIntérêts\n05/01/2026\t1,00\t2,00\t9,00', 'colonnes pour'),
], ids=['vide', 'blancs', 'sans_interets', 'sans_ligne', 'deux_capitaux', 'sans_separateur', 'cellule_en_trop'])
def test_s3_refus_du_collage_entier_pour_un_defaut_d_entete_ou_de_forme(env, db_test, collage, fragment):
    id_e = _creer(env)

    r = _coller(env, id_e, collage)

    assert r.status_code == 422 and fragment in _erreur(r)
    assert _nb(db_test) == 0

def test_s3_plus_de_600_lignes_refuse_et_600_lignes_acceptees(env, db_test):
    id_e = _creer(env)
    from datetime import date, timedelta
    def table(n):
        return _tsv(TITRES, *(f'{(date(2026, 1, 1) + timedelta(days=i)).strftime("%d/%m/%Y")}\t1,00\t2,00'
                             for i in range(n)))

    refus = _coller(env, id_e, table(601))
    assert refus.status_code == 422 and '601 lignes' in _erreur(refus) and _nb(db_test) == 0

    assert _coller(env, id_e, table(600)).status_code == 302 and _nb(db_test) == 600

def test_s3_ecriture_atomique_en_base_une_echeance_hors_limites_annule_les_precedentes(env, db_test):
    """Documentation retirée de la version publique."""
    from db.emprunts import RefusEmprunt, ajouter_echeances
    id_e = _creer(env)
    lignes = [{'date': '2026-01-05', 'capital': 100, 'interets': 10, 'assurance': 0, 'restant_du': None},
              {'date': '2026-02-05', 'capital': 100, 'interets': 10, 'assurance': 0, 'restant_du': None},
              {'date': '2026-03-05', 'capital': -1, 'interets': 10, 'assurance': 0, 'restant_du': None}]

    with pytest.raises(RefusEmprunt):
        ajouter_echeances(id_e, lignes)

    assert _nb(db_test) == 0

def test_s3_le_collage_s_ajoute_aux_echeances_existantes(env, db_test):
    id_e = _creer(env)
    _coller(env, id_e, _tsv(TITRES, '05/01/2026\t1 881,11\t412,35'))

    r = _coller(env, id_e, _tsv(TITRES, '05/02/2026\t1 883,80\t409,66'))

    assert r.status_code == 302
    assert [l[0] for l in _lignes(db_test, id_e)] == ['2026-01-05', '2026-02-05']

ENT_RESTANT = 'Date\tCapital\tIntérêts\tCapital restant dû'

def test_s4_w1_s_eteint_en_collant_la_suite_w2_s_allume_et_s_eteint_avec_le_capital(env, db_test):
    id_e = _creer(env, capital='3000,00')
    _coller(env, id_e, _tsv(ENT_RESTANT, '05/01/2026\t1 000,00\t30,00\t2 000,00',
                            '05/02/2026\t1 000,00\t20,00\t1 000,00'))

    html = _detail(env, id_e)
    assert _codes(html) == ['W1'] and _etat(html) == 'orange'
    assert _texte(html, 'W1') == "Le tableau s'arrête au 05/02/2026 avec 1 000,00 € restant dus : collez la suite (ou, si le prêt a été soldé, collez la ligne de solde : capital = restant dû, restant 0)."

    assert _coller(env, id_e, _tsv(ENT_RESTANT, '05/03/2026\t1 000,00\t10,00\t0,00')).status_code == 302
    html = _detail(env, id_e)
    assert _codes(html) == [] and _etat(html) == 'vert'

    r = env.post(f'/emprunts/{id_e}/modifier', data={'libelle': 'Prêt test', 'preteur': 'B', 'id_bien': '',
                                                      'capital': '3001,00'})
    assert r.status_code == 302
    html = _detail(env, id_e)
    assert _codes(html) == ['W2'] and _etat(html) == 'orange'
    assert 'Capital remboursé 3 000,00 € ≠ capital emprunté 3 001,00 €' in _texte(html, 'W2')

    env.post(f'/emprunts/{id_e}/modifier', data={'libelle': 'Prêt test', 'preteur': 'B', 'id_bien': '',
                                                  'capital': '3000,00'})
    assert _codes(_detail(env, id_e)) == []

def test_s4_w2_n_apparait_pas_tant_que_le_tableau_n_est_pas_termine(env):
    id_e = _creer(env, capital='3000,00')
    _coller(env, id_e, _tsv(ENT_RESTANT, '05/01/2026\t1 000,00\t30,00\t2 000,00'))

    assert 'W2' not in _codes(_detail(env, id_e))

def test_s4_sans_restant_du_information_complétude_non_verifiable_et_pastille_grise(env):
    id_e = _creer(env)
    assert _etat(_detail(env, id_e)) == 'gris'

    _coller(env, id_e, _tsv(TITRES, '05/01/2026\t1 000,00\t30,00'))

    html = _detail(env, id_e)
    assert 'Complétude non vérifiable' in html and _codes(html) == [] and _etat(html) == 'gris'

def test_s5_w3_derive_de_un_centime_toleree_deux_centimes_signalee(env):
    id_1 = _creer(env, libelle='Derive 1 centime')
    _coller(env, id_1, _tsv(ENT_RESTANT, '05/01/2026\t1 000,00\t30,00\t2 000,00',
                            '05/02/2026\t1 000,00\t20,00\t1 000,01', '05/03/2026\t1 000,00\t10,00\t0,01'))
    assert 'W3' not in _codes(_detail(env, id_1))

    id_2 = _creer(env, libelle='Derive 2 centimes')
    _coller(env, id_2, _tsv(ENT_RESTANT, '05/01/2026\t1 000,00\t30,00\t2 000,00',
                            '05/02/2026\t1 000,00\t20,00\t1 000,02', '05/03/2026\t1 000,00\t10,00\t0,02'))
    html = _detail(env, id_2)
    assert _codes(html).count('W3') == 1
    assert 'Échéance du 05/02/2026 : le restant dû ne suit pas le capital remboursé.' in _texte(html, 'W3')

def _table_mensuelle(mois):
    return _tsv(TITRES, *(f'05/{m:02d}/2026\t1 000,00\t10,00' for m in mois))

def test_s5_w4_mois_manquant_signale_puis_eteint_en_collant_le_mois(env):
    id_e = _creer(env)
    _coller(env, id_e, _table_mensuelle([1, 2, 4, 5, 6]))
    html = _detail(env, id_e)
    assert _codes(html) == ['W4']
    assert _texte(html, 'W4') == ('Il manque probablement des échéances entre le 05/02/2026 et le 05/04/2026 : '
                                  'collez-les.')

    assert _coller(env, id_e, _table_mensuelle([3])).status_code == 302
    assert _codes(_detail(env, id_e)) == []

def test_s5_echeances_trimestrielles_regulieres_aucun_w4(env):
    id_e = _creer(env)
    _coller(env, id_e, _tsv(TITRES, '05/01/2026\t3 000,00\t30,00', '05/04/2026\t3 000,00\t20,00',
                            '05/07/2026\t3 000,00\t10,00', '05/10/2026\t3 000,00\t5,00'))

    assert _codes(_detail(env, id_e)) == []

def test_s5_deux_echeances_seulement_pas_de_w4(env):
    id_e = _creer(env)
    _coller(env, id_e, _tsv(TITRES, '05/01/2026\t1 000,00\t30,00', '05/09/2026\t1 000,00\t20,00'))

    assert _codes(_detail(env, id_e)) == []

def test_s6_creation_avec_un_bien_d_une_autre_societe_refusee_par_la_route(env, db_test):
    r = env.post('/emprunts/creer', data={'societe': SOC, 'libelle': 'Prêt', 'capital': '1000,00',
                                           'id_bien': BIEN_AUTRE})

    assert r.status_code == 422
    assert "Ce bien n'appartient pas à cette société" in _erreur(r)
    assert _nb(db_test, 'emprunts') == 0
    assert 'value="Prêt"' in r.get_data(as_text=True)

def test_s6_modification_avec_un_bien_d_une_autre_societe_refusee_par_la_route(env, db_test):
    id_e = _creer(env, id_bien=BIEN)

    r = env.post(f'/emprunts/{id_e}/modifier', data={'libelle': 'Prêt', 'preteur': '', 'capital': '1000,00',
                                                      'id_bien': BIEN_AUTRE})

    assert r.status_code == 422 and "Ce bien n'appartient pas à cette société" in _erreur(r)
    assert _sql(db_test, 'SELECT id_bien FROM emprunts WHERE id_emprunt=?', (id_e,)) == [(BIEN,)]

def test_s6_bien_de_la_meme_societe_et_toute_la_societe_acceptes(env, db_test):
    _creer(env, libelle='Un bien', id_bien=BIEN)
    _creer(env, libelle='Toute la société', id_bien='')

    assert _sql(db_test, 'SELECT libelle, id_bien FROM emprunts ORDER BY id_emprunt') == [
        ('Un bien', BIEN), ('Toute la société', None)]

def test_s6_le_declencheur_refuse_aussi_un_insert_direct_et_une_mise_a_jour_directe(env, db_test):
    id_e = _creer(env, id_bien=BIEN)
    conn = sqlite3.connect(db_test)
    try:
        with pytest.raises(sqlite3.IntegrityError, match='Garde base'):
            conn.execute("INSERT INTO emprunts (id_societe, id_bien, libelle, capital_emprunte) "
                         "VALUES (?, ?, 'X', 100)", (SOC, BIEN_AUTRE))
        with pytest.raises(sqlite3.IntegrityError, match='Garde base'):
            conn.execute("UPDATE emprunts SET id_bien=? WHERE id_emprunt=?", (BIEN_AUTRE, id_e))
        with pytest.raises(sqlite3.IntegrityError, match='Garde base'):
            conn.execute("UPDATE emprunts SET id_societe=? WHERE id_emprunt=?", (AUTRE_SOC, id_e))
        conn.execute("INSERT INTO emprunts (id_societe, id_bien, libelle, capital_emprunte) "
                     "VALUES (?, ?, 'Témoin', 100)", (SOC, BIEN))
        conn.commit()
    finally:
        conn.close()
    assert _nb(db_test, 'emprunts') == 2

@pytest.mark.parametrize('capital', ['', 'abc', '0', '-5', '0,00'])
def test_s6_capital_illisible_nul_ou_negatif_refuse(env, db_test, capital):
    r = env.post('/emprunts/creer', data={'societe': SOC, 'libelle': 'Prêt', 'capital': capital})

    assert r.status_code == 422 and 'apital' in _erreur(r)
    assert _nb(db_test, 'emprunts') == 0

def test_s6_libelle_vide_refuse(env, db_test):
    r = env.post('/emprunts/creer', data={'societe': SOC, 'libelle': '  ', 'capital': '100,00'})

    assert r.status_code == 422 and 'libellé' in _erreur(r)
    assert _nb(db_test, 'emprunts') == 0

def test_s6_societe_absente_ou_inconnue_404(env):
    assert env.get('/emprunts').status_code == 404
    assert env.get('/emprunts?societe=INCONNUE').status_code == 404
    assert env.get(f'/emprunts?societe={SOC}&bien=INCONNU').status_code == 404
    assert env.get(f'/emprunts?societe={SOC}&bien={BIEN_AUTRE}').status_code == 404
    assert env.post('/emprunts/creer', data={'societe': 'INCONNUE', 'libelle': 'x', 'capital': '1'}) \
        .status_code == 404
    assert env.get('/emprunts/999').status_code == 404

def _traces(db):
    return _sql(db, "SELECT type_action, entite_type, entite_id, description, id_societe FROM journal_audit "
                    "WHERE entite_type='emprunt'")

def test_s7_supprimer_l_emprunt_avec_echeances_refuse(env, db_test):
    id_e = _creer(env)
    _coller(env, id_e, _tsv(TITRES, '05/01/2026\t1 881,11\t412,35'))

    r = env.post(f'/emprunts/{id_e}/supprimer')

    assert r.status_code == 422 and "Supprimez d'abord le tableau" in _erreur(r)
    assert _nb(db_test, 'emprunts') == 1 and _nb(db_test) == 1 and _traces(db_test) == []

def test_s7_supprimer_le_tableau_sans_la_case_refuse_avec_la_case_accepte_et_trace(env, db_test):
    id_e = _creer(env)
    _coller(env, id_e, _tsv(TITRES, '05/01/2026\t1 881,11\t412,35', '05/02/2026\t1 883,80\t409,66'))

    sans = env.post(f'/emprunts/{id_e}/tableau/supprimer', data={})
    assert sans.status_code == 422 and 'Cochez la case' in _erreur(sans)
    assert _nb(db_test) == 2 and _traces(db_test) == []

    avec = env.post(f'/emprunts/{id_e}/tableau/supprimer', data={'confirmer': '1'})
    assert avec.status_code == 302
    assert _nb(db_test) == 0
    (trace,) = _traces(db_test)
    assert trace[:3] == ('suppression', 'emprunt', str(id_e)) and trace[4] == SOC
    assert '2 échéance(s) du 05/01/2026 au 05/02/2026' in trace[3]
    detail = json.loads(_sql(db_test, "SELECT detail_avant FROM journal_audit WHERE entite_type='emprunt'")[0][0])
    assert detail['nb_echeances'] == 2 and detail['capital'] == 188111 + 188380 and detail['interets'] == 41235 + 40966

    fin = env.post(f'/emprunts/{id_e}/supprimer')
    assert fin.status_code == 302 and fin.headers['Location'].endswith(f'/emprunts?societe={SOC}')
    assert _nb(db_test, 'emprunts') == 0
    assert [t[0:2] for t in _traces(db_test)] == [('suppression', 'emprunt')] * 2

def test_s7_supprimer_un_tableau_deja_vide_refuse_sans_trace(env, db_test):
    id_e = _creer(env)

    r = env.post(f'/emprunts/{id_e}/tableau/supprimer', data={'confirmer': '1'})

    assert r.status_code == 422 and 'déjà vide' in _erreur(r) and _traces(db_test) == []

def test_s7_la_base_refuse_aussi_de_supprimer_un_emprunt_qui_a_des_echeances(env, db_test):
    id_e = _creer(env)
    _coller(env, id_e, _tsv(TITRES, '05/01/2026\t1 881,11\t412,35'))
    conn = sqlite3.connect(db_test)
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute('DELETE FROM emprunts WHERE id_emprunt=?', (id_e,))
    finally:
        conn.close()
    assert _nb(db_test, 'emprunts') == 1

def test_ecran_detail_totaux_par_annee_part_deductible_et_dates_en_francais(env):
    id_e = _creer(env, libelle='Prêt acquisition', capital='100000,00', id_bien=BIEN)
    _coller(env, id_e, _tsv(EN_TETE_S1, *LIGNES_S1,
                            '05/01/2027\t2 318,46\t400,00\t1 893,46\t25,00\t92 454,85\t4,18'))

    html = _detail(env, id_e)

    lignes = {m.group(1): [unescape(c).replace(' ', ' ') for c in re.findall(r'<td[^>]*>(.*?)</td>', m.group(0))]
              for m in re.finditer(r'<tr data-annee="(\d+)">.*?</tr>', html, re.S)}
    assert lignes['2026'] == ['2026', '3', '5 651,69 €', '1 228,69 €', '75,00 €', '1 303,69 €']
    assert lignes['2027'] == ['2027', '1', '1 893,46 €', '400,00 €', '25,00 €', '425,00 €']
    assert 'Part déductible (intérêts + assurance)' in html

    assert 'reprise en ligne 250 de la 2044 et en ligne 3 de la 2072' in html
    assert 'pas encore reprise' not in html
    assert '05/01/2026' in html and '05/03/2026' in html and '2026-01-05' not in html
    assert '1 rue ' + BIEN in html

def test_ecran_liste_une_carte_par_emprunt_avec_pastille_et_filtre_par_bien(env):
    complet = _creer(env, libelle='Prêt complet', capital='1000,00', id_bien=BIEN)
    _coller(env, complet, _tsv(ENT_RESTANT, '05/01/2026\t1 000,00\t30,00\t0,00'))
    _creer(env, libelle='Prêt vide', capital='5000,00')
    _creer(env, libelle='Prêt autre société', capital='7000,00', societe=AUTRE_SOC)

    page = env.get(f'/emprunts?societe={SOC}').get_data(as_text=True)
    assert 'Prêt complet' in page and 'Prêt vide' in page and 'Prêt autre société' not in page
    assert re.findall(r'data-etat="(\w+)"', page) == ['vert', 'gris']
    assert 'Toute la société' in page and '1 rue ' + BIEN in page

    filtre = env.get(f'/emprunts?societe={SOC}&bien={BIEN}').get_data(as_text=True)
    assert 'Prêt complet' in filtre and 'Prêt vide' not in filtre

def test_ecran_acces_depuis_la_fiche_du_bien_et_la_fiche_de_la_societe(env):
    fiche_bien = env.get(f'/biens/{BIEN}/modifier?vue_fiche=lecture')
    assert fiche_bien.status_code == 200
    liens = [unescape(h) for h in re.findall(r'href="([^"]*/emprunts\?[^"]*)"', fiche_bien.get_data(as_text=True))]
    assert any(f'societe={SOC}' in l and f'bien={BIEN}' in l for l in liens), liens

    fiche_soc = env.get(f'/societes/{SOC}/modifier?vue_fiche=lecture')
    assert fiche_soc.status_code == 200
    liens = [unescape(h) for h in re.findall(r'href="([^"]*/emprunts\?[^"]*)"', fiche_soc.get_data(as_text=True))]
    assert any(f'societe={SOC}' in l and 'bien=' not in l for l in liens), liens

def test_ecran_les_liens_de_la_liste_menent_au_detail_par_la_vraie_route(env):
    id_e = _creer(env, libelle='Prêt cliquable')
    page = env.get(f'/emprunts?societe={SOC}').get_data(as_text=True)

    lien = re.search(r'href="(/emprunts/\d+)" data-testid="carte-emprunt"', page) \
        or re.search(r'data-testid="carte-emprunt"[^>]*href="(/emprunts/\d+)"', page) \
        or re.search(r'<a class="card[^"]*" href="(/emprunts/\d+)"', page)
    assert lien and lien.group(1) == f'/emprunts/{id_e}'
    assert env.get(lien.group(1)).status_code == 200

def test_modifier_l_emprunt_met_a_jour_libelle_preteur_bien_et_capital(env, db_test):
    id_e = _creer(env)

    r = env.post(f'/emprunts/{id_e}/modifier', data={'libelle': 'Renommé', 'preteur': 'Autre banque',
                                                      'id_bien': BIEN, 'capital': '12 345,67 €'})

    assert r.status_code == 302
    assert _sql(db_test, 'SELECT libelle, preteur, id_bien, capital_emprunte FROM emprunts') == [
        ('Renommé', 'Autre banque', BIEN, 1234567)]

TABLES_EMPRUNT = ('emprunt_echeances', 'emprunts')

def _rendre_emprunts_en_attente(db_path):
    for table in TABLES_EMPRUNT:
        _sql(db_path, f'DROP TABLE "{table}"')
    _sql(db_path, "DELETE FROM schema_migrations WHERE id='20261020_emprunts'")
    assert '20261020_emprunts' not in _ids_traces(db_path)
    assert not any(_a_la_table(db_path, t) for t in TABLES_EMPRUNT)

def test_s8_la_migration_est_inscrite_au_registre_apres_les_migrations_irl_et_non_tolerante():
    from db.schema import MIGRATIONS_VERSIONNEES
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]

    assert '20261020_emprunts' in ids and len(ids) == len(set(ids))
    assert ids.index('20261012_corrige_graine_indices_irl') < ids.index('20261020_emprunts')
    (entree,) = [m for m in MIGRATIONS_VERSIONNEES if m[0] == '20261020_emprunts']
    assert entree[2] is False

def test_s8_base_d_avant_sauvegarde_nommee_puis_tables_creees_vides_et_tracees(base, dest, monkeypatch):
    import database
    from db import schema
    _rendre_emprunts_en_attente(base)
    avant = {t: _sql(base, f'SELECT COUNT(*) FROM {t}')[0][0] for t in ('societes', 'biens', 'depenses', 'locataires')}
    vu = {}
    vraies = schema._appliquer_migrations_versionnees

    def espion(conn):
        vu['fichiers'] = _avant_migration(dest)
        vu['tables'] = [_a_la_table(base, t) for t in TABLES_EMPRUNT]
        return vraies(conn)

    monkeypatch.setattr(schema, '_appliquer_migrations_versionnees', espion)

    database.init_db()

    assert len(vu['fichiers']) == 1 and vu['tables'] == [False, False]
    (nom,) = _avant_migration(dest)
    import os
    assert '_avant_migration_20261020_empru_' in nom and re.search(r'_[0-9a-f]{6}\.db$', nom), nom
    copie = os.path.join(dest, nom)
    assert not any(_a_la_table(copie, t) for t in TABLES_EMPRUNT) and '20261020_emprunts' not in _ids_traces(copie)
    assert '20261020_emprunts' in _ids_traces(base) and all(_a_la_table(base, t) for t in TABLES_EMPRUNT)
    assert _nb(base, 'emprunts') == 0 and _nb(base) == 0
    assert {t: _sql(base, f'SELECT COUNT(*) FROM {t}')[0][0] for t in avant} == avant

def test_s8_un_second_init_db_ne_refait_rien(base, dest):
    import database
    _rendre_emprunts_en_attente(base)
    database.init_db()
    assert len(_avant_migration(dest)) == 1
    schema_1 = sorted(_sql(base, "SELECT type, name, sql FROM sqlite_master WHERE name LIKE '%emprunt%'"))
    trace_1 = _sql(base, "SELECT id, applique_le FROM schema_migrations WHERE id='20261020_emprunts'")

    database.init_db()

    assert len(_avant_migration(dest)) == 1
    assert sorted(_sql(base, "SELECT type, name, sql FROM sqlite_master WHERE name LIKE '%emprunt%'")) == schema_1
    assert _sql(base, "SELECT id, applique_le FROM schema_migrations WHERE id='20261020_emprunts'") == trace_1

def test_s8_migrer_emprunts_est_idempotente_et_ne_touche_aucune_donnee(db_test):
    from db.emprunts import migrer_emprunts
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('S', 'SCI S', 0)")
    conn.execute("INSERT INTO emprunts (id_societe, libelle, capital_emprunte) VALUES ('S', 'Prêt', 500)")
    conn.commit()
    avant = sorted(conn.execute("SELECT name, sql FROM sqlite_master WHERE name LIKE '%emprunt%'").fetchall())

    for _ in range(2):
        migrer_emprunts(conn)
    conn.commit()

    assert sorted(conn.execute("SELECT name, sql FROM sqlite_master WHERE name LIKE '%emprunt%'").fetchall()) == avant
    assert conn.execute('SELECT libelle, capital_emprunte FROM emprunts').fetchall() == [('Prêt', 500)]
    conn.close()

def test_s8_les_deux_tables_ont_les_colonnes_et_contraintes_de_la_specification(db_test):
    colonnes = lambda t: {r[1]: (r[2], bool(r[3])) for r in _sql(db_test, f'PRAGMA table_info({t})')}
    assert colonnes('emprunts') == {
        'id_emprunt': ('INTEGER', False), 'id_societe': ('TEXT', True), 'id_bien': ('TEXT', False),
        'libelle': ('TEXT', True), 'preteur': ('TEXT', True), 'capital_emprunte': ('INTEGER', True),
        'cree_le': ('TEXT', True)}
    assert colonnes('emprunt_echeances') == {
        'id_echeance': ('INTEGER', False), 'id_emprunt': ('INTEGER', True), 'date_echeance': ('TEXT', True),
        'capital': ('INTEGER', True), 'interets': ('INTEGER', True), 'assurance': ('INTEGER', True),
        'restant_du': ('INTEGER', False)}
    index = {r[0] for r in _sql(db_test, "SELECT name FROM sqlite_master WHERE type='index'")}
    assert {'idx_emprunts_societe_bien', 'idx_emprunt_echeances_date'} <= index
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO emprunts (id_societe, libelle, capital_emprunte) VALUES (?, 'P', 1)",
                 (_semer_une_societe(conn),))
    for sql in ("INSERT INTO emprunts (id_societe, libelle, capital_emprunte) VALUES ('SOC-DB', ' ', 1)",
                "INSERT INTO emprunts (id_societe, libelle, capital_emprunte) VALUES ('SOC-DB', 'P', 0)",
                "INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets) VALUES (1, '2026/01/05', 1, 1)",
                "INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets) VALUES (1, '2026-01-05', -1, 1)",
                "INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets, restant_du) "
                "VALUES (1, '2026-01-05', 1, 1, -1)"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql)
    conn.execute("INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets) VALUES (1, '2026-01-05', 1, 1)")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets) "
                     "VALUES (1, '2026-01-05', 2, 2)")
    conn.close()

def _semer_une_societe(conn):
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-DB', 'SCI DB', 0)")
    return 'SOC-DB'

def test_s9_aucun_calcul_fiscal_ne_change_apres_creation_d_un_emprunt_avec_son_tableau(env, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072
    conn = sqlite3.connect(db_test)
    for i, (cat, montant, jour) in enumerate((("Intérêts d'emprunt", 231846, '2026-02-05'),
                                              ('Taxe foncière', 91234, '2026-03-10'),
                                              ("Intérêts d'emprunt", 41235, '2026-01-05'))):
        conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, "
                     "id_bien, recuperable, archive) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, 0, 0)",
                     (f'D-S9-{i}', jour, cat, montant, SOC, BIEN))
    conn.commit()
    conn.close()

    avant = get_synthese_2044(SOC, 2026)
    assert avant['lignes']['250']['montant'] == 273081
    assert avant['lignes']['227']['montant'] == 91234

    id_e = _creer(env, id_bien=BIEN)
    _coller(env, id_e, _tsv(EN_TETE_S1, *LIGNES_S1))
    assert _nb(db_test) == 3

    apres = get_synthese_2044(SOC, 2026)

    assert apres['lignes']['250']['montant'] == 122869 + 7500
    assert apres['lignes']['227']['montant'] == 91234
    assert get_synthese_2072(SOC, 2026)['lignes']['3']['montant'] == 130369

def test_s9_bis_un_emprunt_sans_echeance_dans_l_annee_laisse_la_2044_et_la_2072_identiques(env, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072
    conn = sqlite3.connect(db_test)
    for i, (cat, montant, jour) in enumerate((("Intérêts d'emprunt", 231846, '2026-02-05'),
                                              ('Taxe foncière', 91234, '2026-03-10'),
                                              ("Intérêts d'emprunt", 41235, '2026-01-05'))):
        conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, "
                     "id_bien, recuperable, archive) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, 0, 0)",
                     (f'D-S9B-{i}', jour, cat, montant, SOC, BIEN))
    conn.commit()
    conn.close()

    def empreinte():
        return json.dumps([get_synthese_2072(SOC, 2026), get_synthese_2044(SOC, 2026)], sort_keys=True, default=str)

    avant = empreinte()
    assert '273081' in avant and '91234' in avant
    id_e = _creer(env, id_bien=BIEN)
    _coller(env, id_e, _tsv(EN_TETE_S1, *(l.replace('/2026', '/2027') for l in LIGNES_S1)))
    assert _nb(db_test) == 3
    assert empreinte() == avant
    assert get_synthese_2044(SOC, 2027)['lignes']['250']['montant'] != 0

from tests.test_arborescence_modifications_g import form as _form, messages as _messages   # noqa: E402

def _bien_archive(db):
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                 "surface_m2, statut_bien, archive) VALUES ('BIEN-ARCH', ?, '9 rue Archivée', 70000, 6000, 45.0, "
                 "'Vendu', 1)", (SOC,))
    conn.commit()
    conn.close()

def test_bis1_modifier_sans_toucher_au_bien_archive_ne_le_detache_pas(env, db_test):
    _bien_archive(db_test)
    id_e = _creer(env, id_bien='BIEN-ARCH')
    formulaire = _form(_detail(env, id_e), 'capital')['data']
    assert formulaire['id_bien'] == 'BIEN-ARCH'

    r = env.post(f'/emprunts/{id_e}/modifier', data={**formulaire, 'libelle': 'Renommé'})

    assert r.status_code == 302
    assert _sql(db_test, 'SELECT libelle, id_bien FROM emprunts') == [('Renommé', 'BIEN-ARCH')]

def test_bis1_creation_depuis_la_liste_filtree_au_bien_archive_le_rattache_a_ce_bien(env, db_test):
    _bien_archive(db_test)
    page = env.get(f'/emprunts?societe={SOC}&bien=BIEN-ARCH').get_data(as_text=True)
    formulaire = _form(page, 'capital')['data']
    assert formulaire['id_bien'] == 'BIEN-ARCH'

    r = env.post('/emprunts/creer', data={**formulaire, 'libelle': 'Prêt du bien archivé', 'capital': '5000,00'})

    assert r.status_code == 302
    assert _sql(db_test, 'SELECT id_bien FROM emprunts') == [('BIEN-ARCH',)]

def test_bis1_un_autre_bien_archive_n_est_pas_propose(env, db_test):
    _bien_archive(db_test)
    id_e = _creer(env, id_bien=BIEN)

    options = re.findall(r'<option value="([^"]*)"', _detail(env, id_e))

    assert BIEN in options and 'BIEN-ARCH' not in options

def _poster_bien(env, id_bien, **modifs):
    page = env.get(f'/biens/{id_bien}/modifier').get_data(as_text=True)
    donnees = _form(page, 'adresse_numero_rue')['data']
    for champ, valeur in (('adresse_numero_rue', '1 rue Test'), ('adresse_code_postal', '75001'),
                          ('adresse_ville', 'Paris')):
        donnees[champ] = donnees.get(champ) or valeur
    donnees.update(modifs)
    return env.post(f'/biens/{id_bien}/modifier', data=donnees)

def test_bis2_temoin_le_formulaire_du_bien_change_de_societe_quand_aucun_emprunt(env, db_test):
    r = _poster_bien(env, BIEN, id_societe=AUTRE_SOC)

    assert r.status_code == 302, _messages(r)
    assert _sql(db_test, 'SELECT id_societe FROM biens WHERE id_bien=?', (BIEN,)) == [(AUTRE_SOC,)]

def test_bis2_modifier_un_bien_qui_porte_un_emprunt_sans_changer_de_societe_reste_possible(env, db_test):
    _creer(env, id_bien=BIEN)

    r = _poster_bien(env, BIEN, adresse_numero_rue='12 rue Inchangée')

    assert r.status_code == 302, _messages(r)

def test_bis2_changer_la_societe_d_un_bien_avec_emprunt_est_refuse_lisiblement(env, db_test):
    id_e = _creer(env, id_bien=BIEN)

    r = _poster_bien(env, BIEN, id_societe=AUTRE_SOC, adresse_numero_rue='99 rue Refusée')

    assert r.status_code == 200
    message = unescape(' '.join(m for m in _messages(r) if 'Impossible de changer la société' in m))
    assert 'ce bien porte un emprunt' in message and "Rattachez d'abord l'emprunt à toute la société" in message
    assert 'Garde base' not in message and 'Détail technique' not in message
    assert _sql(db_test, 'SELECT id_societe FROM biens WHERE id_bien=?', (BIEN,)) == [(SOC,)]
    assert _sql(db_test, 'SELECT adresse_numero_rue FROM biens WHERE id_bien=?', (BIEN,)) != [('99 rue Refusée',)]

    formulaire = _form(_detail(env, id_e), 'capital')['data']
    assert env.post(f'/emprunts/{id_e}/modifier', data={**formulaire, 'id_bien': ''}).status_code == 302
    assert _poster_bien(env, BIEN, id_societe=AUTRE_SOC).status_code == 302
    assert _sql(db_test, 'SELECT id_societe FROM biens WHERE id_bien=?', (BIEN,)) == [(AUTRE_SOC,)]

def test_bis2_le_declencheur_de_la_base_refuse_le_transfert_d_un_bien_avec_emprunt(env, db_test):
    _creer(env, id_bien=BIEN, libelle='Sur le bien')
    conn = sqlite3.connect(db_test)
    try:
        with pytest.raises(sqlite3.IntegrityError, match='ce bien porte un emprunt'):
            conn.execute("UPDATE biens SET id_societe=? WHERE id_bien=?", (AUTRE_SOC, BIEN))
        conn.execute("UPDATE biens SET id_societe=? WHERE id_bien=?", (SOC, BIEN))
        conn.execute("UPDATE biens SET id_societe=? WHERE id_bien=?", (SOC, BIEN_AUTRE))
        conn.commit()
    finally:
        conn.close()
    assert _sql(db_test, 'SELECT id_societe FROM biens WHERE id_bien IN (?, ?) ORDER BY id_bien',
                (BIEN, BIEN_AUTRE)) == [(SOC,), (SOC,)]

def test_ter_bien_remis_sans_societe_est_refuse_comme_un_transfert(env, db_test):
    """Documentation retirée de la version publique."""
    _creer(env, id_bien=BIEN)
    conn = sqlite3.connect(db_test)
    try:
        with pytest.raises(sqlite3.IntegrityError, match='ce bien porte un emprunt'):
            conn.execute("UPDATE biens SET id_societe=NULL WHERE id_bien=?", (BIEN,))
    finally:
        conn.close()
    assert _sql(db_test, 'SELECT id_societe FROM biens WHERE id_bien=?', (BIEN,)) == [(SOC,)]

def test_bis2_un_emprunt_de_toute_la_societe_ne_retient_aucun_bien(env, db_test):
    _creer(env, id_bien='', libelle='Toute la société')

    conn = sqlite3.connect(db_test)
    try:
        conn.execute("UPDATE biens SET id_societe=? WHERE id_bien=?", (AUTRE_SOC, BIEN))
        conn.commit()
    finally:
        conn.close()
    assert _sql(db_test, 'SELECT id_societe FROM biens WHERE id_bien=?', (BIEN,)) == [(AUTRE_SOC,)]

def test_bis2_le_declencheur_est_cree_par_la_migration(db_test):
    assert _sql(db_test, "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'trg_biens_societe%'") \
        == [('trg_biens_societe_avec_emprunt',)]

def _table_dates(env, intervalles, debut='2026-01-01'):
    """Documentation retirée de la version publique."""
    from datetime import date, timedelta
    courant = date.fromisoformat(debut)
    dates = [courant]
    for jours in intervalles:
        courant += timedelta(days=jours)
        dates.append(courant)
    id_e = _creer(env, libelle='Dates ' + '-'.join(map(str, intervalles)))
    assert _coller(env, id_e, _tsv(TITRES, *(f'{d.isoformat()}\t1,00\t2,00' for d in dates))).status_code == 302
    return id_e

@pytest.mark.parametrize('trou,alerte', [(36, False), (45, False), (46, True), (48, True)],
                         ids=['1_2_fois_la_mediane', 'pile_1_5', '1_5_plus_un_jour', '1_6_fois'])
def test_bis3_w4_frontiere_du_rapport_a_la_mediane(env, trou, alerte):
    id_e = _table_dates(env, [30, 30, trou, 30, 30])

    assert ('W4' in _codes(_detail(env, id_e))) is alerte

def test_bis3_w4_premiere_echeance_decalee_est_une_donnee_juste(env):
    id_e = _table_dates(env, [47, 30, 30, 30])

    assert _codes(_detail(env, id_e)) == []

def test_bis3_w4_un_trou_au_deuxieme_intervalle_est_encore_vu(env):
    id_e = _table_dates(env, [30, 60, 30, 30])

    assert _codes(_detail(env, id_e)) == ['W4']

def test_bis3_w4_la_mediane_et_non_le_minimum(env):
    """Documentation retirée de la version publique."""
    id_e = _table_dates(env, [30, 20, 30, 30, 40, 30])

    assert _codes(_detail(env, id_e)) == []

def test_bis4_deblocage_progressif_capital_zero_et_restant_qui_monte_ni_w3_ni_w2_mais_information(env):
    id_e = _creer(env, capital='1000,00')
    _coller(env, id_e, _tsv(ENT_RESTANT, '05/01/2026\t0,00\t10,00\t1 000,00', '05/02/2026\t0,00\t10,00\t1 500,00',
                            '05/03/2026\t1 500,00\t10,00\t0,00'))

    html = _detail(env, id_e)

    assert _codes(html) == []
    assert 'Tableau avec déblocages ou intérêts capitalisés : capital remboursé non contrôlé.' in html

def test_bis4_un_restant_qui_monte_avec_un_capital_non_nul_reste_une_faute_w3(env):
    id_e = _creer(env, capital='1000,00')
    _coller(env, id_e, _tsv(ENT_RESTANT, '05/01/2026\t0,00\t10,00\t1 000,00', '05/02/2026\t100,00\t10,00\t1 500,00',
                            '05/03/2026\t1 500,00\t10,00\t0,00'))

    html = _detail(env, id_e)

    assert _codes(html) == ['W3'] and 'Échéance du 05/02/2026' in _texte(html, 'W3')

@pytest.mark.parametrize('capital,alerte', [('3000,03', False), ('3000,04', True), ('2999,97', False),
                                             ('2999,96', True)],
                         ids=['3_centimes_en_moins', '4_centimes_en_moins', '3_centimes_en_plus',
                              '4_centimes_en_plus'])
def test_bis4_w2_tolere_un_centime_par_echeance_dans_les_deux_sens(env, capital, alerte):
    id_e = _creer(env, capital=capital)
    _coller(env, id_e, _tsv(ENT_RESTANT, '05/01/2026\t1 000,00\t30,00\t2 000,00',
                            '05/02/2026\t1 000,00\t20,00\t1 000,00', '05/03/2026\t1 000,00\t10,00\t0,00'))

    assert ('W2' in _codes(_detail(env, id_e))) is alerte

EN_TETE_BANQUE = ("N°\tDate d'échéance\tÉchéance hors assurance\tAssurance\tÉchéance avec assurance\tIntérêts\t"
                  "Capital amorti\tCapital restant dû")
LIGNE_BANQUE = '1\t05/01/2026\t2 293,46\t25,00\t2 318,46\t412,35\t1 881,11\t98 118,89'

def test_bis5_tableau_bancaire_type_accepte_chaque_montant_a_sa_place_et_n_nomme_ignore(env, db_test):
    id_e = _creer(env)

    r = env.post(f'/emprunts/{id_e}/tableau', data={'collage': _tsv(EN_TETE_BANQUE, LIGNE_BANQUE)},
                 follow_redirects=True)

    assert _lignes(db_test, id_e) == [('2026-01-05', 188111, 41235, 2500, 9811889)]
    assert 'Colonne(s) ignorée(s) : N°.' in unescape(r.get_data(as_text=True))

def test_bis5_hors_assurance_decale_refuse_comme_un_total_decale(env, db_test):
    id_e = _creer(env)
    ligne = LIGNE_BANQUE.replace('2 293,46', '2 293,48')

    r = _coller(env, id_e, _tsv(EN_TETE_BANQUE, ligne))

    assert r.status_code == 422 and 'Ligne 2' in _erreur(r) and 'hors assurance' in _erreur(r)
    assert 'colonnes décalées' in _erreur(r) and _nb(db_test) == 0

def test_bis5_hors_assurance_a_un_centime_accepte(env, db_test):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv(EN_TETE_BANQUE, LIGNE_BANQUE.replace('2 293,46', '2 293,47')))

    assert r.status_code == 302 and _nb(db_test) == 1

def test_bis5_echeance_capital_plus_interets_n_est_plus_lue_comme_les_interets(env, db_test):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv('Date\tÉchéance (capital + intérêts)\tCapital\tAssurance',
                                '05/01/2026\t2 293,46\t1 881,11\t25,00'))

    assert r.status_code == 422 and 'intérêts' in _erreur(r) and 'obligatoire' in _erreur(r)
    assert _nb(db_test) == 0

def test_bis5_echeance_n_degre_est_ignoree_et_nommee(env, db_test):
    id_e = _creer(env)

    r = env.post(f'/emprunts/{id_e}/tableau', data={'collage': _tsv('Date\tÉchéance n°\tCapital\tIntérêts',
                                                                   '05/01/2026\t1\t1 881,11\t412,35')},
                 follow_redirects=True)

    assert _lignes(db_test, id_e) == [('2026-01-05', 188111, 41235, 0, None)]
    assert 'Colonne(s) ignorée(s) : Échéance n°.' in unescape(r.get_data(as_text=True))

def test_bis5_colonne_date_introuvable_le_message_dit_comment_la_renommer(env):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv('Jour\tCapital\tIntérêts', '05/01/2026\t1,00\t2,00'))

    assert r.status_code == 422 and "Renommez la colonne des dates en « Date »" in _erreur(r)

def test_bis5_deux_colonnes_de_meme_role_le_message_dit_de_renommer_ou_retirer(env):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv('Date\tCapital\tCapital amorti\tIntérêts', '05/01/2026\t1,00\t1,00\t2,00'))

    assert r.status_code == 422 and "Renommez ou retirez l'une des deux" in _erreur(r)

def test_bis6_tiret_seul_vaut_zero_dans_toute_colonne_de_montant(env, db_test):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv('Date\tCapital\tIntérêts\tAssurance\tCapital restant dû',
                                '05/01/2026\t-\t412,35\t–\t1 000,00', '05/02/2026\t1 000,00\t—\t-\t0,00'))

    assert r.status_code == 302
    assert _lignes(db_test, id_e) == [('2026-01-05', 0, 41235, 0, 100000), ('2026-02-05', 100000, 0, 0, 0)]

@pytest.mark.parametrize('montant', ['1.234,567', '1,234,567.891'])
def test_bis6_deux_separateurs_decimale_a_trois_chiffres_refusee_dans_un_collage(env, db_test, montant):
    id_e = _creer(env)

    r = _coller(env, id_e, _tsv(TITRES, f'05/01/2026\t{montant}\t2,00'))

    assert r.status_code == 422 and 'montant illisible' in _erreur(r) and _nb(db_test) == 0

def test_bis7_creation_avec_un_bien_inexistant_dit_bien_inconnu_et_non_le_message_du_declencheur(env, db_test):
    r = env.post('/emprunts/creer', data={'societe': SOC, 'libelle': 'Prêt', 'capital': '1000,00',
                                           'id_bien': 'BIEN-FANTOME'})

    assert r.status_code == 422
    assert 'Bien inconnu' in _erreur(r) and 'Garde base' not in _erreur(r)
    assert _nb(db_test, 'emprunts') == 0

def test_bis7_libelle_et_preteur_sont_nettoyes_a_la_creation_et_a_la_modification(env, db_test):
    id_e = _creer(env, libelle='  Prêt acquisition  ', preteur='  Banque test ')
    assert _sql(db_test, 'SELECT libelle, preteur FROM emprunts') == [('Prêt acquisition', 'Banque test')]

    env.post(f'/emprunts/{id_e}/modifier', data={'libelle': '  Renommé  ', 'preteur': ' Autre  ', 'id_bien': '',
                                                  'capital': '1000,00'})

    assert _sql(db_test, 'SELECT libelle, preteur FROM emprunts') == [('Renommé', 'Autre')]
