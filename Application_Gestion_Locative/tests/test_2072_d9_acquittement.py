"""Documentation retirée de la version publique."""
import sqlite3

from tests.test_2072_q3_q4_orphelins_ventilation import (  # noqa: E402
    ANNEE_DECLARATION,
    ANNEE_EXERCICE,
    TESTID_QP_PARTIELLES,
    _bloc_testid,
    _divergence_neutralisee,
    _ecran,
    _enregistrer_saisie,
    _proposition,
    _seed_p229,
    _seed_qp,
    _seed_regularisation,
    _seed_societe,
    _synthese_2072,
)

TESTID_ACQUITTEES = 'fiscal-2072-qp-partielles-acquittees'
TESTID_ACTIONS = 'fiscal-2072-qp-partielles-actions'
URL_ACQ = '/fiscal/2072/{}/qp-nr-acquittement'

def _lignes(db_path, id_reg):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute(
        "SELECT id_ligne, ordre, poste, poste_libre, poste_parent, recuperable,"
        " montant_total_syndic, quote_part_locataire, notes"
        " FROM regularisation_lignes WHERE id_reg = ? ORDER BY id_ligne",
        (id_reg,))]
    conn.close()
    return rows

def _reecrire_lignes(db_path, id_reg, lignes):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM regularisation_lignes WHERE id_reg = ?", (id_reg,))
    for ordre, lg in enumerate(lignes):
        conn.execute(
            "INSERT INTO regularisation_lignes (id_reg, ordre, poste,"
            " poste_libre, poste_parent, recuperable, montant_total_syndic,"
            " quote_part_locataire, notes) VALUES (?,?,?,?,?,?,?,?,?)",
            (id_reg, ordre, lg['poste'], lg['poste_libre'],
             lg.get('poste_parent') or '', lg['recuperable'],
             lg['montant_total_syndic'], lg['quote_part_locataire'],
             lg.get('notes') or ''))
    conn.commit()
    conn.close()

def _maj_ligne(db_path, id_reg, poste, **champs):
    sets = ', '.join(f"{k} = ?" for k in champs)
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        f"UPDATE regularisation_lignes SET {sets} WHERE id_reg = ? AND poste = ?",
        (*champs.values(), id_reg, poste))
    assert cur.rowcount == 1, (
        f"le semis n'a pas mute ce qu'il croyait : poste {poste!r} de {id_reg} "
        f"touche {cur.rowcount} fois"
    )
    conn.commit()
    conn.close()

def _acquittement_en_base(db_path, id_reg):
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT qp_nr_zero_acquittee_empreinte, qp_nr_zero_acquittee_le"
        " FROM regularisations_charges WHERE id_reg = ?", (id_reg,)).fetchone()
    conn.close()
    return (row[0] or '', row[1] or '') if row else ('', '')

def _forcer_colonne_reg(db_path, id_reg, **champs):
    sets = ', '.join(f"{k} = ?" for k in champs)
    conn = sqlite3.connect(db_path)
    conn.execute(f"UPDATE regularisations_charges SET {sets} WHERE id_reg = ?",
                 (*champs.values(), id_reg))
    conn.commit()
    conn.close()

def _empreinte_courante(id_reg):
    from db.fiscal.refs_2072 import empreinte_acquittement_qp_nr
    return empreinte_acquittement_qp_nr(id_reg)

def _poster(app_test, id_societe, annee, action, id_reg='__ABSENT__',
            empreinte_vue='__COURANTE__'):
    data = {'annee': str(annee), 'action': action}
    if id_reg != '__ABSENT__':
        data['id_reg'] = id_reg
    if empreinte_vue == '__COURANTE__':
        data['empreinte_vue'] = _empreinte_courante(id_reg)
    elif empreinte_vue is not None:
        data['empreinte_vue'] = empreinte_vue
    return app_test.post(URL_ACQ.format(id_societe), data=data,
                         follow_redirects=False)

def _acquitter(app_test, id_societe, id_reg, annee=ANNEE_DECLARATION):
    """Documentation retirée de la version publique."""
    return _poster(app_test, id_societe, annee, 'acquitter', id_reg)

def _partielles(id_societe, annee=ANNEE_DECLARATION):
    res = _proposition(id_societe, annee)
    return (res['rnr_quote_parts_partielles'],
            res['rnr_quote_parts_partielles_acquittees'])

def _semis_d9(db_test, id_societe, suffixe='D9A', nom='Acquit Anne',
              quotes=(50000, 0, 0)):
    """Documentation retirée de la version publique."""
    _seed_qp(db_test, id_societe, suffixe, nom, list(quotes))
    return f'REG-{ANNEE_EXERCICE}-LOC-REG-{suffixe}'

def test_acq01_le_bandeau_D9_se_referme_enfin(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-01'
    id_reg = _semis_d9(db_test, id_societe)

    alerte, acquittees = _partielles(id_societe)
    assert len(alerte) == 1 and not acquittees, "le semis n'allume pas D9"
    assert TESTID_QP_PARTIELLES in _ecran(app_test, id_societe, ANNEE_DECLARATION)

    resp = _acquitter(app_test, id_societe, id_reg)
    assert resp.status_code == 302, "la route d'acquittement n'a pas redirige"

    alerte, acquittees = _partielles(id_societe)
    assert not alerte, f"le bandeau D9 alerte encore apres acquittement : {alerte}"
    assert len(acquittees) == 1, (
        f"la regularisation acquittee a DISPARU au lieu de changer de "
        f"statut : {acquittees}"
    )
    assert acquittees[0]['id_reg'] == id_reg
    assert acquittees[0]['acquittee_le'], "aucune date d'acquittement enregistree"

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_QP_PARTIELLES not in html, "le bandeau est encore a l'ecran"
    assert TESTID_ACQUITTEES in html, (
        "rien ne dit a l'ecran que ces quotes-parts ont ete verifiees : un "
        "acquittement invisible ne se remet pas en cause"
    )

def test_acq02_il_se_REARME_seul_quand_la_ventilation_acquittee_change(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-02'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)
    assert not _partielles(id_societe)[0], "l'acquittement n'a pas pris"

    _maj_ligne(db_test, id_reg, 'Toiture', quote_part_locataire=20000)

    alerte, acquittees = _partielles(id_societe)
    assert len(alerte) == 1, (
        "L'ACQUITTEMENT A SURVECU AU CHANGEMENT DE LA DONNEE QU'IL "
        "CERTIFIAIT — c'est exactement le defaut de "
        "locataires.assurance_attestation_ok, reproduit ici."
    )
    assert not acquittees, f"encore reputee acquittee : {acquittees}"

    empreinte, date_acq = _acquittement_en_base(db_test, id_reg)
    assert empreinte and date_acq, (
        "l'acquittement perime a ete EFFACE ; il doit rester en base et "
        "cesser de S'APPLIQUER — sinon un retour a l'etat acquitte ne le "
        "retrouverait pas"
    )

def test_acq03_revenir_a_l_etat_acquitte_reeteint_le_bandeau(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-03'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)

    _maj_ligne(db_test, id_reg, 'Toiture', quote_part_locataire=20000)
    assert _partielles(id_societe)[0], "le rearmement n'a pas eu lieu"

    _maj_ligne(db_test, id_reg, 'Toiture', quote_part_locataire=0)
    alerte, acquittees = _partielles(id_societe)
    assert not alerte and len(acquittees) == 1, (
        "le retour a l'etat EXACTEMENT acquitte ne rend pas l'acquittement "
        "applicable : il a ete detruit au lieu d'etre compare"
    )

def test_acq04_empreinte_une_quote_part_NON_nulle_qui_change_ne_casse_RIEN(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-04'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)

    _maj_ligne(db_test, id_reg, 'Ravalement (art. 606)',
               quote_part_locataire=70000)

    alerte, acquittees = _partielles(id_societe)
    assert not alerte and len(acquittees) == 1, (
        "l'acquittement est tombe alors que SEULE une quote-part NON nulle a "
        "bouge : l'empreinte porte sur (A) toutes les lignes retenues, alors "
        "que ce qui est certifie ne concerne que les lignes NULLES"
    )

    assert _proposition(id_societe, ANNEE_DECLARATION)['rnr'] == 70000, (
        "le semis ne separe rien : la quote-part non nulle n'a pas bouge"
    )

def test_acq05_empreinte_un_zero_REMPLACE_par_un_autre_zero_casse_l_acquittement(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-05'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)

    avant = _proposition(id_societe, ANNEE_DECLARATION)
    lignes = _lignes(db_test, id_reg)
    remplacees = [dict(lg) for lg in lignes]
    cibles = [lg for lg in remplacees if lg['quote_part_locataire'] == 0]
    assert len(cibles) == 2, "le semis n'a pas deux lignes a zero"
    cibles[0]['poste'] = 'Honoraires de syndic'
    _reecrire_lignes(db_test, id_reg, remplacees)

    apres = _proposition(id_societe, ANNEE_DECLARATION)

    entree_avant = avant['rnr_quote_parts_partielles_acquittees'][0]
    entree_apres = (apres['rnr_quote_parts_partielles']
                    or apres['rnr_quote_parts_partielles_acquittees'])[0]
    assert (entree_avant['nb_lignes'], entree_avant['nb_renseignees']) == \
           (entree_apres['nb_lignes'], entree_apres['nb_renseignees']), (
        "le semis ne separe pas (M) de (B) : les comptes ont bouge, donc (M) "
        "aurait aussi fait tomber l'acquittement"
    )
    assert apres['rnr'] == avant['rnr'], "le semis a change le rnr"

    assert len(apres['rnr_quote_parts_partielles']) == 1, (
        "un poste a 0 a ete REMPLACE par un autre poste a 0 et l'acquittement "
        "a tenu : le bailleur certifie un poste qu'il n'a jamais vu"
    )
    assert not apres['rnr_quote_parts_partielles_acquittees']

def test_acq06_empreinte_le_montant_total_syndic_EN_FAIT_partie(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-06'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)

    avant = _proposition(id_societe, ANNEE_DECLARATION)
    _maj_ligne(db_test, id_reg, 'Toiture', montant_total_syndic=300000)
    apres = _proposition(id_societe, ANNEE_DECLARATION)

    assert apres['rnr'] == avant['rnr'], "le semis a change le rnr"
    entree = (apres['rnr_quote_parts_partielles']
              or apres['rnr_quote_parts_partielles_acquittees'])[0]
    ref = avant['rnr_quote_parts_partielles_acquittees'][0]
    assert (entree['nb_lignes'], entree['nb_renseignees']) == \
           (ref['nb_lignes'], ref['nb_renseignees']), (
        "le semis ne separe rien : les comptes du temoin ont bouge"
    )

    assert len(apres['rnr_quote_parts_partielles']) == 1, (
        "le syndic porte desormais 3 000 EUR sur un poste non recuperable "
        "dont la part bailleur reste a 0, et l'acquittement tient : "
        "montant_total_syndic est sorti de l'empreinte"
    )

def test_acq07_empreinte_TRIEE_permuter_deux_postes_ne_casse_rien(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-07'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)

    lignes = _lignes(db_test, id_reg)
    postes_avant = [lg['poste'] for lg in lignes]
    _reecrire_lignes(db_test, id_reg, list(reversed(lignes)))
    postes_apres = [lg['poste'] for lg in _lignes(db_test, id_reg)]
    assert postes_apres == list(reversed(postes_avant)), (
        "le semis n'a pas permute l'ordre de lecture : il ne separe rien"
    )

    alerte, acquittees = _partielles(id_societe)
    assert not alerte and len(acquittees) == 1, (
        "une simple permutation des lignes a fait tomber l'acquittement : "
        "l'empreinte depend de l'ordre alors que le temoin, non"
    )

def test_acq08_empreinte_survit_au_DELETE_INSERT_du_formulaire(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-08'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)

    ids_avant = [lg['id_ligne'] for lg in _lignes(db_test, id_reg)]
    _reecrire_lignes(db_test, id_reg, _lignes(db_test, id_reg))
    ids_apres = [lg['id_ligne'] for lg in _lignes(db_test, id_reg)]
    assert set(ids_avant).isdisjoint(ids_apres), (
        f"le semis ne separe rien : les id_ligne n'ont pas change "
        f"({ids_avant} -> {ids_apres})"
    )

    alerte, acquittees = _partielles(id_societe)
    assert not alerte and len(acquittees) == 1, (
        "un simple re-enregistrement du formulaire, sans aucune modification, "
        "a fait tomber l'acquittement : l'empreinte s'appuie sur id_ligne"
    )

def test_acq09_la_chaine_VIDE_n_est_pas_une_empreinte(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.refs_2072 import _empreinte_qp_nr_nulles

    assert _empreinte_qp_nr_nulles([]) == ''
    assert _empreinte_qp_nr_nulles([
        {'poste': 'Toiture', 'poste_libre': False, 'quote_part_locataire': 500,
         'exclu_fonds_travaux': False, 'montant_total_syndic': 5000},
    ]) == '', "une ligne NON nulle a produit une empreinte"

    assert _empreinte_qp_nr_nulles([
        {'poste': 'Fonds travaux', 'poste_libre': False,
         'quote_part_locataire': 0, 'exclu_fonds_travaux': True,
         'montant_total_syndic': 0},
    ]) == '', "une ligne EXCLUE du temoin a produit une empreinte"

    reelle = _empreinte_qp_nr_nulles([
        {'poste': 'Toiture', 'poste_libre': False, 'quote_part_locataire': 0,
         'exclu_fonds_travaux': False, 'montant_total_syndic': 0},
    ])
    assert reelle, "aucune empreinte pour un etat pourtant acquittable"

    from db.fiscal.refs_2072 import acquitter_qp_nr_nulles
    id_societe = 'SOC-ACQ-09'
    id_reg = _semis_d9(db_test, id_societe)
    assert acquitter_qp_nr_nulles(id_reg, id_societe, ANNEE_EXERCICE, '') is False, (
        "une empreinte VIDE a ete acceptee : elle vaut « jamais acquitte »"
    )
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), "rien ne devait etre ecrit"

def test_acq10_un_libelle_libre_ne_peut_pas_falsifier_l_empreinte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.refs_2072 import _empreinte_qp_nr_nulles

    def _l(poste):
        return {'poste': poste, 'poste_libre': True, 'quote_part_locataire': 0,
                'exclu_fonds_travaux': False, 'montant_total_syndic': 0}

    def _plat(postes, sep_champ, sep_ligne):
        return str(len(postes)) + sep_ligne.join(
            sep_champ.join([p, '1', '0']) for p in sorted(postes))

    familles = [

        (',', ',', (['a,1,0,b', 'c'], ['a', 'b,1,0,c'])),
        ('\x1f', '|', (['a\x1f1\x1f0|b', 'c'], ['a', 'b\x1f1\x1f0|c'])),
        (';', ',', (['a;1;0,b', 'c'], ['a', 'b;1;0,c'])),
        ('\x1f', '\x1f', (['a\x1f1\x1f0\x1fb', 'c'], ['a', 'b\x1f1\x1f0\x1fc'])),
    ]
    for sep_champ, sep_ligne, (gauche, droite) in familles:
        assert _plat(gauche, sep_champ, sep_ligne) \
            == _plat(droite, sep_champ, sep_ligne), (
            f"le semis ne separe rien pour la canonisation "
            f"({sep_champ!r}, {sep_ligne!r}) : elle distingue deja ces deux "
            f"etats, donc le couple ne prouve pas ce que JSON apporte"
        )
        assert _empreinte_qp_nr_nulles([_l(p) for p in gauche]) \
            != _empreinte_qp_nr_nulles([_l(p) for p in droite]), (
            f"deux ventilations DIFFERENTES ont la meme empreinte : un "
            f"libelle libre imite la canonisation ({sep_champ!r}, "
            f"{sep_ligne!r}) et fait tenir un acquittement qui devrait tomber"
        )

    for g, d in [(['X\x1fY'], ['X', 'Y']),
                 (['["Toiture",1,0]'], ['Toiture']),
                 (['A"'], ['A']),
                 (['a"],["b'], ['a', 'b'])]:
        assert _empreinte_qp_nr_nulles([_l(p) for p in g]) \
            != _empreinte_qp_nr_nulles([_l(p) for p in d]), (
            f"collision d'empreinte entre {g!r} et {d!r}"
        )

def test_acq11_la_portee_est_PAR_REGULARISATION_et_non_par_exercice(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-11'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A11A', 'Aline Un', ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    _seed_regularisation(db_test, id_societe, 'A11B', 'Bruno Deux', ANNEE_EXERCICE,
                         lignes=[('Toiture', 30000, 0), ('Facade', 0, 0)])
    id_reg_a = f'REG-{ANNEE_EXERCICE}-LOC-REG-A11A'
    id_reg_b = f'REG-{ANNEE_EXERCICE}-LOC-REG-A11B'

    assert len(_partielles(id_societe)[0]) == 2, "le semis n'allume pas D9 deux fois"

    _acquitter(app_test, id_societe, id_reg_a)

    alerte, acquittees = _partielles(id_societe)
    assert [e['id_reg'] for e in alerte] == [id_reg_b], (
        f"acquitter UNE regularisation a fait taire l'AUTRE : la portee est "
        f"a l'exercice, pas a la regularisation. Restent : {alerte}"
    )
    assert [e['id_reg'] for e in acquittees] == [id_reg_a]

def test_acq12_une_regularisation_d_une_AUTRE_societe_n_est_pas_acquittable(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test, 'SOC-ACQ-12A')
    _seed_societe(db_test, 'SOC-ACQ-12B')
    _seed_p229(db_test, 'SOC-ACQ-12A', 500000, ANNEE_EXERCICE,
               id_depense='DEP-12A')
    _seed_p229(db_test, 'SOC-ACQ-12B', 500000, ANNEE_EXERCICE,
               id_depense='DEP-12B')
    _seed_regularisation(db_test, 'SOC-ACQ-12A', 'A12A', 'Alpha', ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    _seed_regularisation(db_test, 'SOC-ACQ-12B', 'A12B', 'Beta', ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_reg_b = f'REG-{ANNEE_EXERCICE}-LOC-REG-A12B'

    resp = _poster(app_test, 'SOC-ACQ-12A', ANNEE_DECLARATION, 'acquitter',
                   id_reg_b)
    assert resp.status_code == 302

    assert _acquittement_en_base(db_test, id_reg_b) == ('', ''), (
        "la regularisation d'une AUTRE societe a ete acquittee depuis "
        "l'ecran 2072 de la premiere"
    )
    assert len(_partielles('SOC-ACQ-12B')[0]) == 1, "le bandeau de B s'est tu"

def test_acq13_l_annee_acquittee_est_A_MOINS_UN_et_non_l_annee_declaree(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-13'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A13', 'Annee Anna', ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_reg_exercice = f'REG-{ANNEE_EXERCICE}-LOC-REG-A13'

    id_reg_declaration = f'REG-{ANNEE_DECLARATION}-LOC-REG-A13'
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO regularisations_charges (id_reg, annee, id_locataire,"
        " charges_appelees, charges_reelles, ecart, statut, notes, archive,"
        " total_decompte_syndic) VALUES (?, ?, 'LOC-REG-A13', 0, 0, 0,"
        " 'Régularisé', '', 0, 0)",
        (id_reg_declaration, ANNEE_DECLARATION))
    for ordre, (poste, qp) in enumerate([('Toiture', 50000), ('Facade', 0)]):
        conn.execute(
            "INSERT INTO regularisation_lignes (id_reg, ordre, poste,"
            " poste_libre, poste_parent, recuperable, montant_total_syndic,"
            " quote_part_locataire, notes) VALUES (?,?,?,0,'',0,?,?,'')",
            (id_reg_declaration, ordre, poste, qp * 10, qp))
    conn.commit()
    conn.close()
    assert _empreinte_courante(id_reg_declaration), (
        "le semis ne separe rien : la regularisation de l'annee declaree n'a "
        "pas d'empreinte, elle serait refusee sans que la garde d'annee joue"
    )

    _acquitter(app_test, id_societe, id_reg_exercice, annee=ANNEE_DECLARATION)
    assert _acquittement_en_base(db_test, id_reg_exercice)[0], (
        "la regularisation de A-1 — la seule que le bandeau nomme — n'a pas "
        "ete acquittee : l'ecran a lu son annee comme une annee d'exercice"
    )

    resp = _acquitter(app_test, id_societe, id_reg_declaration,
                      annee=ANNEE_DECLARATION)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg_declaration) == ('', ''), (
        "une regularisation de l'annee DECLAREE a ete acquittee depuis "
        "l'ecran de cette annee : le -1 a saute"
    )

def test_acq14_une_empreinte_VUE_perimee_est_refusee_et_le_refus_est_LEVABLE(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-14'
    id_reg = _semis_d9(db_test, id_societe)
    empreinte_vue = _empreinte_courante(id_reg)

    _maj_ligne(db_test, id_reg, 'Toiture', montant_total_syndic=999900)

    resp = _poster(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                   id_reg, empreinte_vue=empreinte_vue)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "un etat que le bailleur n'a pas vu a ete acquitte"
    )

    resp = _acquitter(app_test, id_societe, id_reg)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg)[0], (
        "APRES rechargement, l'acquittement echoue encore : le refus n'est "
        "pas levable, et le lot serait a refuser"
    )
    assert not _partielles(id_societe)[0]

def test_acq15_ce_qui_est_ECRIT_est_l_empreinte_du_SERVEUR(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-15'
    id_reg = _semis_d9(db_test, id_societe)

    _poster(app_test, id_societe, ANNEE_DECLARATION, 'acquitter', id_reg,
            empreinte_vue='f' * 64)
    stockee, _ = _acquittement_en_base(db_test, id_reg)
    assert stockee == '', (
        f"quelque chose a ete ecrit malgre une empreinte fabriquee : {stockee!r}"
    )

    _acquitter(app_test, id_societe, id_reg)
    stockee, _ = _acquittement_en_base(db_test, id_reg)
    assert stockee == _empreinte_courante(id_reg), (
        f"la valeur ecrite n'est pas l'empreinte calculee par le serveur : "
        f"{stockee!r} != {_empreinte_courante(id_reg)!r}"
    )
    assert len(stockee) == 64, (
        f"l'empreinte ecrite n'a pas la forme d'un SHA-256 : {stockee!r}"
    )

def test_acq16_le_retour_en_arriere_rallume_le_bandeau(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-16'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)
    assert not _partielles(id_societe)[0]

    resp = _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_reg,
                   empreinte_vue=None)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "l'empreinte n'a pas ete effacee par le retour"
    )
    alerte, acquittees = _partielles(id_societe)
    assert len(alerte) == 1 and not acquittees, "le bandeau ne s'est pas rallume"
    assert TESTID_QP_PARTIELLES in _ecran(app_test, id_societe, ANNEE_DECLARATION)

def test_acq17_on_peut_TOUJOURS_revenir_meme_hors_du_perimetre_d_acquittement(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-17'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)
    assert _acquittement_en_base(db_test, id_reg)[0]

    _forcer_colonne_reg(db_test, id_reg, archive=1, statut='A régulariser')

    resp = _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_reg,
                   empreinte_vue=None)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "une regularisation archivee ou de statut change garde son "
        "acquittement pour toujours : le retour a herite des gardes de "
        "l'aller, et le bailleur est enferme"
    )

def test_acq18_une_action_inconnue_ou_un_id_absent_n_ecrivent_RIEN(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-18'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A18A', 'Cible Cyril',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    _seed_regularisation(db_test, id_societe, 'A18T', 'Temoin Theo',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A18A'
    id_temoin = f'REG-{ANNEE_EXERCICE}-LOC-REG-A18T'

    for description, kwargs in [
        ('action inconnue', dict(action='supprimer', id_reg=id_reg)),
        ('action vide', dict(action='', id_reg=id_reg)),
        ('id_reg absent', dict(action='acquitter')),
        ('id_reg vide', dict(action='acquitter', id_reg='')),
        ('id_reg inconnu', dict(action='acquitter', id_reg='REG-INEXISTANTE',
                                empreinte_vue='x')),
    ]:
        resp = _poster(app_test, id_societe, ANNEE_DECLARATION, **kwargs)
        assert resp.status_code == 302, f"{description} : pas de redirection"
        assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
            f"{description} : la regularisation ciblee a ete acquittee"
        )
        assert _acquittement_en_base(db_test, id_temoin) == ('', ''), (
            f"{description} : une AUTRE regularisation a ete acquittee"
        )
    assert len(_partielles(id_societe)[0]) == 2

    _acquitter(app_test, id_societe, id_reg)
    assert _acquittement_en_base(db_test, id_reg)[0], (
        "aucun acquittement ne passe : les cinq refus ci-dessus ne prouvent "
        "rien, ils constatent une route inerte"
    )
    assert _acquittement_en_base(db_test, id_temoin) == ('', ''), (
        "acquitter une regularisation en a acquitte une autre"
    )

    _seed_regularisation(db_test, id_societe, 'A18B', 'Borne Bernard', 2100,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_reg_borne = 'REG-2100-LOC-REG-A18B'
    assert _empreinte_courante(id_reg_borne), (
        "le semis ne separe rien : la regularisation de 2100 n'a pas "
        "d'empreinte, elle serait refusee sans que la borne joue"
    )
    resp = _acquitter(app_test, id_societe, id_reg_borne, annee=2101)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg_borne) == ('', ''), (
        "une annee de declaration hors de la plage de vraisemblance "
        "(2000-2100) a permis d'acquitter : la borne HAUTE ne mord pas"
    )

    _seed_regularisation(db_test, id_societe, 'A18C', 'Basse Barbara', 1998,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_reg_basse = 'REG-1998-LOC-REG-A18C'
    assert _empreinte_courante(id_reg_basse), (
        "le semis ne separe rien : la regularisation de 1998 n'a pas "
        "d'empreinte, elle serait refusee sans que la borne joue"
    )
    resp = _acquitter(app_test, id_societe, id_reg_basse, annee=1999)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg_basse) == ('', ''), (
        "une annee de declaration SOUS la plage de vraisemblance (2000) a "
        "permis d'acquitter : la borne BASSE ne mord pas"
    )

    for annee in ('', 'mille', '20 26'):
        resp = app_test.post(URL_ACQ.format(id_societe),
                             data={'annee': annee, 'action': 'acquitter',
                                   'id_reg': id_reg_borne,
                                   'empreinte_vue': _empreinte_courante(id_reg_borne)})
        assert resp.status_code == 302, f"annee {annee!r} : pas de redirection"
        assert _acquittement_en_base(db_test, id_reg_borne) == ('', ''), (
            f"annee {annee!r} : quelque chose a ete ecrit"
        )

def test_acq19_une_societe_hors_IR_ne_peut_pas_acquitter(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-19'
    id_reg = _semis_d9(db_test, id_societe)

    empreinte_juste = _empreinte_courante(id_reg)
    assert empreinte_juste, "le semis n'a pas d'empreinte : rien ne separerait"

    resp = _poster(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                   id_reg, empreinte_vue=empreinte_juste)
    assert _acquittement_en_base(db_test, id_reg)[0], (
        "le semis ne separe rien : ces arguments ne passent meme pas au "
        "regime IR, donc le refus a l'IS ne prouvera pas le gate"
    )
    _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_reg,
            empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg) == ('', '')

    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE societes SET regime_fiscal = 'IS' WHERE id_societe = ?",
                 (id_societe,))
    conn.commit()
    conn.close()

    resp = _poster(app_test, id_societe, ANNEE_DECLARATION, 'acquitter', id_reg,
                   empreinte_vue=empreinte_juste)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "une societe a l'IS a pu acquitter sur un ecran qui ne la concerne "
        "pas : le gate IR ne mord pas"
    )

    _forcer_colonne_reg(db_test, id_reg,
                        qp_nr_zero_acquittee_empreinte=empreinte_juste,
                        qp_nr_zero_acquittee_le='2026-08-04T00:00:00')
    _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_reg,
            empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg)[0] == empreinte_juste, (
        "une societe a l'IS a pu lever un acquittement : le gate IR ne "
        "couvre pas le chemin de retour"
    )

def test_acq20_acquitter_ne_bouge_AUCUN_montant(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-20'
    id_reg = _semis_d9(db_test, id_societe)

    avant = _proposition(id_societe, ANNEE_DECLARATION)
    _acquitter(app_test, id_societe, id_reg)
    apres = _proposition(id_societe, ANNEE_DECLARATION)

    for cle in ('p229', 'rnr', 'proposition'):
        assert avant[cle] == apres[cle], (
            f"{cle} a bouge a l'acquittement : {avant[cle]} -> {apres[cle]}"
        )
    assert apres['proposition'] == 450000, "le semis a change"

def test_acq21_acquitter_ne_NEUTRALISE_pas_l_alerte_de_divergence(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-21'
    id_reg = _semis_d9(db_test, id_societe)
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    avant = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert avant['lignes']['2h']['montant'] == 300000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(avant), (
        "le semis ne separe rien : la divergence est deja neutralisee AVANT"
    )

    _acquitter(app_test, id_societe, id_reg)

    apres = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert not _divergence_neutralisee(apres), (
        "l'acquittement a neutralise la divergence : il s'est "
        "mis a NEUTRALISER, ce qui n'est pas la decision de conception de D9"
    )
    assert apres['lignes']['2h']['montant'] == 300000, "la saisie a bouge"

def test_acq22_le_temoin_GLOBAL_tout_a_zero_masque_les_DEUX_listes(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-22'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(db_test, id_societe, 'A22A', 'Acquittee Ada',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 0, 0), ('Facade', 0, 0)])

    _seed_regularisation(db_test, id_societe, 'A22B', 'Renseignee Remi',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 40000, 0), ('Facade', 30000, 0)])
    id_reg_a = f'REG-{ANNEE_EXERCICE}-LOC-REG-A22A'
    id_reg_b = f'REG-{ANNEE_EXERCICE}-LOC-REG-A22B'

    _acquitter(app_test, id_societe, id_reg_a)
    assert [e['id_reg'] for e in _partielles(id_societe)[1]] == [id_reg_a]
    empreinte_acquittee = _acquittement_en_base(db_test, id_reg_a)[0]

    _maj_ligne(db_test, id_reg_b, 'Toiture', quote_part_locataire=0)
    _maj_ligne(db_test, id_reg_b, 'Facade', quote_part_locataire=0)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True, "le semis n'allume pas rnr-zero"

    assert _empreinte_courante(id_reg_a) == empreinte_acquittee, (
        "le semis a modifie la regularisation acquittee : il ne separe plus "
        "le masquage D9b d'un simple rearmement d'empreinte"
    )
    assert not res['rnr_quote_parts_partielles'], "D9 parle sous rnr-zero"
    assert not res['rnr_quote_parts_partielles_acquittees'], (
        "la liste des acquittees s'affiche sous le bandeau rnr-zero, qui vient "
        "d'annoncer que TOUTES les quotes-parts sont a 0"
    )
    assert _acquittement_en_base(db_test, id_reg_a)[0] == empreinte_acquittee, (
        "l'acquittement a ete EFFACE alors qu'il est seulement masque"
    )

    _maj_ligne(db_test, id_reg_b, 'Toiture', quote_part_locataire=40000)
    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is False
    assert [e['id_reg'] for e in res['rnr_quote_parts_partielles_acquittees']] \
        == [id_reg_a], "l'acquittement masque n'est pas reapparu"

def test_acq23_le_bandeau_D9_n_imbrique_AUCUN_div(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-23'
    _semis_d9(db_test, id_societe)
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = _bloc_testid(html, TESTID_QP_PARTIELLES)

    interieur = bloc[bloc.index('>') + 1:]
    assert '<div' not in interieur, (
        "un <div> a ete imbrique dans le bandeau D9 : _bloc_testid le tronque, "
        "et les assertions NEGATIVES des verrous D9 voisins ne mordent plus"
    )

    plat = ' '.join(bloc.split())
    assert (f'Complétez les quotes-parts manquantes depuis le menu « Régularisation des charges » '
            f'(exercice {ANNEE_EXERCICE}).') in plat, (
        "le bloc lu s'arrete avant la fin du bandeau : il est deja tronque"
    )
    assert 'ne le fait pas taire' not in plat, "le bandeau redit une phrase retiree de l'ecran"
    assert TESTID_ACTIONS in bloc, (
        "la zone d'acquittement est hors du bloc lu par les verrous"
    )

    assert 'ajustez le montant' not in plat
    assert 'ne vous sera pas signalé' not in plat

def test_acq24_le_gabarit_porte_bien_le_jeton_csrf(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-24'
    id_reg = _semis_d9(db_test, id_societe)
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    zone = html[html.index(TESTID_ACTIONS):]
    zone = zone[:zone.index('</span>')]
    assert 'name="csrf_token"' in zone, (
        "le formulaire d'acquittement n'a pas de jeton CSRF : il sera rejete "
        "400 en production, et aucun test fonctionnel ne peut le voir"
    )
    assert 'name="empreinte_vue"' in zone, "l'empreinte vue n'est pas transmise"

    _acquitter(app_test, id_societe, id_reg)
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    zone = html[html.index(TESTID_ACQUITTEES):]
    zone = zone[:zone.index('</div>')]
    assert 'name="csrf_token"' in zone, (
        "le formulaire de retour n'a pas de jeton CSRF"
    )

def test_acq25_les_deux_chemins_de_retour_ont_le_MEME_contrat(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-25'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] is None, "le semis a des regularisations"
    assert res['rnr_quote_parts_partielles'] == []
    assert res['rnr_quote_parts_partielles_acquittees'] == []

def test_acq26_l_ecran_reste_lisible_quand_les_deux_listes_coexistent(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-26'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A26A', 'Acquittee Alice',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    _seed_regularisation(db_test, id_societe, 'A26B', 'Restante Robert',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 30000, 0), ('Facade', 0, 0)])
    _acquitter(app_test, id_societe, f'REG-{ANNEE_EXERCICE}-LOC-REG-A26A')

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    alerte = ' '.join(_bloc_testid(html, TESTID_QP_PARTIELLES).split())
    acquittees = ' '.join(_bloc_testid(html, TESTID_ACQUITTEES).split())

    assert 'Restante Robert' in alerte and 'Acquittee Alice' not in alerte, (
        f"le bandeau d'alerte nomme une regularisation acquittee : {alerte!r}"
    )
    assert 'Acquittee Alice' in acquittees and 'Restante Robert' not in acquittees, (
        f"le bloc des acquittees nomme une regularisation qui alerte : "
        f"{acquittees!r}"
    )
    assert 'vérifiées comme telles' in acquittees

def test_acq27_la_trace_des_acquittees_s_IMPRIME_les_boutons_non(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    import re
    id_societe = 'SOC-ACQ-27'
    id_reg = _semis_d9(db_test, id_societe)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    balise_actions = html[html.rfind('<', 0, html.index(TESTID_ACTIONS)):
                          html.index('>', html.index(TESTID_ACTIONS)) + 1]
    assert 'no-print' in balise_actions, (
        f"la zone d'acquittement s'imprimera : {balise_actions!r}"
    )

    _acquitter(app_test, id_societe, id_reg)
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    balise_trace = html[html.rfind('<', 0, html.index(TESTID_ACQUITTEES)):
                        html.index('>', html.index(TESTID_ACQUITTEES)) + 1]
    assert 'no-print' not in balise_trace, (
        f"la trace des quotes-parts verifiees ne s'imprimera pas : "
        f"{balise_trace!r}"
    )
    assert 'alert' not in balise_trace, (
        "le bloc des acquittees porte la classe `alert` : il entre alors dans "
        "l'inventaire fige des blocs force-print, qui exige une decision "
        "explicite et un increment qu'aucune ligne de ce lot ne fournit"
    )

    from pathlib import Path
    source = (Path(__file__).resolve().parents[1]
              / 'templates' / 'fiscal_2072.html').read_text(encoding='utf-8')
    blocs = re.findall(r'<div[^>]*class="([^"]*\balert\b[^"]*)"', source)
    sans_decision = [c for c in blocs
                     if 'force-print' not in c and 'no-print' not in c]
    assert not sans_decision, (
        f"un bloc .alert du gabarit 2072 ne choisit pas explicitement son "
        f"sort a l'impression : {sans_decision}"
    )

def _flash_html(app_test, id_societe, annee, action, id_reg,
                empreinte_vue='__COURANTE__'):
    """Documentation retirée de la version publique."""
    data = {'annee': str(annee), 'action': action, 'id_reg': id_reg}
    if empreinte_vue == '__COURANTE__':
        data['empreinte_vue'] = _empreinte_courante(id_reg)
    elif empreinte_vue is not None:
        data['empreinte_vue'] = empreinte_vue
    resp = app_test.post(URL_ACQ.format(id_societe), data=data,
                         follow_redirects=True)
    assert resp.status_code == 200
    return ' '.join(resp.get_data(as_text=True).split())

def test_acq28_revenir_ne_touche_PAS_la_regularisation_d_une_AUTRE_societe(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    for suffixe, soc in (('A28A', 'SOC-ACQ-28A'), ('A28B', 'SOC-ACQ-28B')):
        _seed_societe(db_test, soc)
        _seed_p229(db_test, soc, 500000, ANNEE_EXERCICE,
                   id_depense=f'DEP-{suffixe}')
        _seed_regularisation(db_test, soc, suffixe, f'Loc {suffixe}',
                             ANNEE_EXERCICE,
                             lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_reg_b = f'REG-{ANNEE_EXERCICE}-LOC-REG-A28B'

    _acquitter(app_test, 'SOC-ACQ-28B', id_reg_b)
    empreinte = _acquittement_en_base(db_test, id_reg_b)[0]
    assert empreinte, "le semis ne separe rien : B n'est pas acquittee"

    _poster(app_test, 'SOC-ACQ-28A', ANNEE_DECLARATION, 'revenir', id_reg_b,
            empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg_b)[0] == empreinte, (
        "l'acquittement d'une AUTRE societe a ete leve depuis cet ecran : "
        "le retour n'a pas de garde d'appartenance"
    )

    _poster(app_test, 'SOC-ACQ-28B', ANNEE_DECLARATION, 'revenir', id_reg_b,
            empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg_b) == ('', '')

def test_acq29_revenir_ne_leve_QU_UNE_regularisation(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-29'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    for suffixe, nom in (('A29A', 'Alpha Anne'), ('A29B', 'Beta Bruno')):
        _seed_regularisation(db_test, id_societe, suffixe, nom, ANNEE_EXERCICE,
                             lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_a = f'REG-{ANNEE_EXERCICE}-LOC-REG-A29A'
    id_b = f'REG-{ANNEE_EXERCICE}-LOC-REG-A29B'

    _acquitter(app_test, id_societe, id_a)
    _acquitter(app_test, id_societe, id_b)
    empreinte_b = _acquittement_en_base(db_test, id_b)[0]
    assert len(_partielles(id_societe)[1]) == 2, "le semis n'acquitte pas les deux"

    _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_a,
            empreinte_vue=None)

    assert _acquittement_en_base(db_test, id_a) == ('', ''), "A n'a pas ete levee"
    assert _acquittement_en_base(db_test, id_b)[0] == empreinte_b, (
        "revenir sur UNE regularisation a leve l'acquittement de l'AUTRE : "
        "le retour ecrit sur toute la societe"
    )
    assert [e['id_reg'] for e in _partielles(id_societe)[1]] == [id_b]

def test_acq30_acquitter_refuse_hors_du_perimetre_VISIBLE(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-30'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    for suffixe, mutation in (('A30S', {'statut': 'A régulariser'}),
                              ('A30A', {'archive': 1})):
        _seed_regularisation(db_test, id_societe, suffixe, f'Loc {suffixe}',
                             ANNEE_EXERCICE,
                             lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
        id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-{suffixe}'
        empreinte = _empreinte_courante(id_reg)
        assert empreinte, f"{suffixe} : le semis n'a pas d'empreinte"

        _forcer_colonne_reg(db_test, id_reg, **mutation)

        html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                           id_reg, empreinte_vue=empreinte)
        assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
            f"une regularisation {mutation!r} — invisible sur l'ecran 2072 — a "
            f"ete acquittee"
        )
        assert 'Acquitté' not in html, (
            f"la route annonce un acquittement qui n'a pas eu lieu "
            f"({mutation!r}) : le bailleur croit avoir verifie"
        )

        assert 'pas signalée sur cet écran' in html, (
            f"la route ne dit pas POURQUOI elle refuse ({mutation!r})"
        )

        from db.fiscal.refs_2072 import acquitter_qp_nr_nulles
        assert acquitter_qp_nr_nulles(id_reg, id_societe, ANNEE_EXERCICE,
                                      empreinte) is False, (
            f"la clause {list(mutation)[0]!r} de l'UPDATE ne mord pas : une "
            f"regularisation hors du perimetre visible peut etre acquittee "
            f"par un appel direct"
        )
        assert _acquittement_en_base(db_test, id_reg) == ('', '')

        _forcer_colonne_reg(db_test, id_reg, statut='Régularisé', archive=0)
        html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                           id_reg, empreinte_vue=empreinte)
        assert _acquittement_en_base(db_test, id_reg)[0] == empreinte, (
            f"{suffixe} : le semis ne separe rien, ces arguments ne passent "
            f"meme pas dans le perimetre"
        )
        assert 'Acquitté' in html, (
            f"{suffixe} : un acquittement REUSSI n'est pas annonce"
        )

def test_acq31_l_empreinte_ignore_les_lignes_RECUPERABLES(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-31'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A31', 'Melange Marc',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0),
                                 ('Facade', 0, 0),
                                 ('Eau froide', 0, 1)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A31'

    alerte, _ = _partielles(id_societe)
    assert len(alerte) == 1, "le semis n'allume pas D9"
    assert alerte[0]['nb_lignes'] == 2, (
        f"la ligne RECUPERABLE est comptee par le temoin : "
        f"nb_lignes = {alerte[0]['nb_lignes']} au lieu de 2"
    )
    _acquitter(app_test, id_societe, id_reg)
    assert len(_partielles(id_societe)[1]) == 1

    _maj_ligne(db_test, id_reg, 'Eau froide', montant_total_syndic=777777)

    alerte, acquittees = _partielles(id_societe)
    assert not alerte and len(acquittees) == 1, (
        "une ligne RECUPERABLE a fait tomber l'acquittement : l'empreinte "
        "deborde du perimetre non recuperable dont parle le bandeau"
    )

def test_acq32_un_avoir_syndic_NEGATIF_n_est_pas_une_quote_part_a_zero(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-32'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A32', 'Avoir Adele',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0),
                                 ('Facade', 0, 0),
                                 ('Ravalement (art. 606)', -50000, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A32'

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 0, f"le semis a change : rnr = {res['rnr']}"
    entree = res['rnr_quote_parts_partielles'][0]
    assert (entree['nb_lignes'], entree['nb_renseignees']) == (3, 2), (
        f"le temoin ne compte pas l'avoir comme RENSEIGNE : {entree}"
    )

    from db.fiscal.refs_2072 import (_empreinte_qp_nr_nulles,
                                     _ventiler_lignes_non_recuperables)
    lignes_nr = [lg for lg in _lignes(db_test, id_reg) if lg['recuperable'] == 0]
    _, detail, _, _ = _ventiler_lignes_non_recuperables(lignes_nr)
    nulles = [lg for lg in detail
              if not lg['exclu_fonds_travaux']
              and int(lg['quote_part_locataire'] or 0) == 0]
    negatives = [lg for lg in detail if int(lg['quote_part_locataire'] or 0) < 0]
    assert len(nulles) == 1 and len(negatives) == 1, (
        f"le semis ne separe rien : nulles={len(nulles)} negatives={len(negatives)}"
    )

    def _avec_montant(predicat, valeur):
        """Documentation retirée de la version publique."""
        copie = [dict(lg) for lg in detail]
        touchees = 0
        for lg in copie:
            if predicat(lg):
                lg['montant_total_syndic'] = valeur
                touchees += 1
        assert touchees == 1, f"le semis touche {touchees} lignes au lieu d'une"
        return copie

    negative = _avec_montant(
        lambda lg: int(lg['quote_part_locataire'] or 0) < 0, 12345678)
    a_zero = _avec_montant(
        lambda lg: (not lg['exclu_fonds_travaux']
                    and int(lg['quote_part_locataire'] or 0) == 0), 12345678)
    assert _empreinte_qp_nr_nulles(negative) == _empreinte_qp_nr_nulles(detail), (
        "muter le montant syndic de l'AVOIR NEGATIF change l'empreinte : il "
        "est entre dans le lot certifie"
    )
    assert _empreinte_qp_nr_nulles(a_zero) != _empreinte_qp_nr_nulles(detail), (
        "le semis ne separe rien : muter le montant syndic ne change "
        "l'empreinte sur AUCUNE ligne, donc l'egalite ci-dessus ne prouve pas "
        "que la ligne negative est hors du perimetre"
    )

    _acquitter(app_test, id_societe, id_reg)
    assert len(_partielles(id_societe)[1]) == 1

    _maj_ligne(db_test, id_reg, 'Ravalement (art. 606)',
               montant_total_syndic=999999)

    alerte, acquittees = _partielles(id_societe)
    assert not alerte and len(acquittees) == 1, (
        "un avoir syndic NEGATIF a ete traite comme une quote-part a 0 : le "
        "bailleur a certifie « c'est bien 0 » sur un montant qui ne l'est pas"
    )

    _maj_ligne(db_test, id_reg, 'Facade', montant_total_syndic=999999)
    assert len(_partielles(id_societe)[0]) == 1, (
        "le semis ne separe rien : muter montant_total_syndic ne casse "
        "l'acquittement sur AUCUNE ligne, donc l'absence de rupture sur la "
        "ligne negative ne prouve pas qu'elle est hors du perimetre"
    )

def test_acq33_les_champs_REELLEMENT_RENDUS_suffisent_a_acquitter(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    import re
    id_societe = 'SOC-ACQ-33'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(db_test, id_societe, 'A33A', 'Rendue Rita',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    _seed_regularisation(db_test, id_societe, 'A33B', 'Rendu Remi',
                         ANNEE_EXERCICE,
                         lignes=[('Chaudiere', 70000, 0),
                                 ('Ravalement (art. 606)', 0, 0),
                                 ('Eau chaude', 0, 0)])
    ids = [f'REG-{ANNEE_EXERCICE}-LOC-REG-A33A',
           f'REG-{ANNEE_EXERCICE}-LOC-REG-A33B']
    assert _empreinte_courante(ids[0]) != _empreinte_courante(ids[1]), (
        "le semis ne separe rien : les deux regularisations ont la MEME "
        "empreinte, donc poster celle de l'une pour l'autre est invisible"
    )

    def _formulaires(html, testid, fermeture):
        """Documentation retirée de la version publique."""
        zone = html[html.index(testid):]
        zone = zone[:zone.index(fermeture)]
        return [dict(re.findall(
                    r'<input type="hidden" name="([^"]+)" value="([^"]*)"', f))
                for f in zone.split('<form')[1:]]

    formulaires = _formulaires(_ecran(app_test, id_societe, ANNEE_DECLARATION),
                               TESTID_ACTIONS, '</span>')
    assert len(formulaires) == 2, (
        f"le semis ne separe rien : {len(formulaires)} formulaire(s) rendu(s) "
        f"au lieu de 2"
    )
    assert {c.get('id_reg') for c in formulaires} == set(ids), (
        f"les formulaires rendus ne visent pas les deux regularisations : "
        f"{[c.get('id_reg') for c in formulaires]}"
    )

    html_boutons = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    zone_boutons = html_boutons[html_boutons.index(TESTID_ACTIONS):]
    zone_boutons = zone_boutons[:zone_boutons.index('</span>')]
    libelles = [' '.join(b.split('>')[1].split())
                for b in zone_boutons.split('<button')[1:]]
    assert len(libelles) == 2 and libelles[0] != libelles[1], (
        f"les deux boutons d'acquittement portent le meme libelle : le "
        f"bailleur ne sait pas lequel il clique. {libelles}"
    )
    assert 'Rendue Rita' in ' '.join(libelles) and 'Rendu Remi' in ' '.join(libelles)

    for champs in formulaires:
        assert champs.get('action') == 'acquitter', (
            f"formulaire sans son action : {champs}"
        )
        assert champs.get('empreinte_vue'), (
            f"formulaire postant une empreinte VIDE : {champs}"
        )
        resp = app_test.post(URL_ACQ.format(id_societe), data=champs)
        assert resp.status_code == 302
        assert _acquittement_en_base(db_test, champs['id_reg'])[0], (
            f"le formulaire TEL QUE RENDU n'acquitte rien — champs : {champs}"
        )

    for id_attendu in ids:
        assert _acquittement_en_base(db_test, id_attendu)[0], (
            f"{id_attendu} n'a pas ete acquittee : un formulaire rendu vise "
            f"une AUTRE regularisation que la sienne"
        )

    formulaires = _formulaires(_ecran(app_test, id_societe, ANNEE_DECLARATION),
                               TESTID_ACQUITTEES, '</div>')
    assert len(formulaires) == 2, (
        f"{len(formulaires)} formulaire(s) de retour rendu(s) au lieu de 2"
    )
    for champs in formulaires:
        assert champs.get('action') == 'revenir', (
            f"formulaire de retour sans son action : {champs}"
        )
        resp = app_test.post(URL_ACQ.format(id_societe), data=champs)
        assert resp.status_code == 302
        assert _acquittement_en_base(db_test, champs['id_reg']) == ('', ''), (
            f"le formulaire de retour TEL QUE RENDU ne leve rien : {champs}"
        )
    for id_attendu in ids:
        assert _acquittement_en_base(db_test, id_attendu) == ('', ''), (
            f"{id_attendu} est restee acquittee : un formulaire de retour "
            f"rendu vise une AUTRE regularisation que la sienne"
        )

def test_acq34_le_bouton_de_RETOUR_existe_a_l_ecran(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-34'
    id_reg = _semis_d9(db_test, id_societe)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert 'fiscal-2072-qp-partielles-acquitter' in html, (
        "aucun bouton d'acquittement a l'ecran : le bandeau D9 ne se referme "
        "toujours pas"
    )
    assert 'fiscal-2072-qp-partielles-revenir' not in html, (
        "un bouton de retour s'affiche alors que rien n'est acquitte"
    )

    _acquitter(app_test, id_societe, id_reg)
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert 'fiscal-2072-qp-partielles-revenir' in html, (
        "AUCUN bouton ne permet de revenir sur l'acquittement : celui-ci est "
        "un aller simple, et ce lot cree le refus non levable qu'il interdit"
    )

def test_acq35_le_bloc_des_acquittees_dit_le_BON_exercice_et_les_BONS_comptes(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-35'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(db_test, id_societe, 'A35', 'Compte Camille',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0),
                                 ('Chaudiere', 0, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A35'
    _acquitter(app_test, id_societe, id_reg)

    bloc = ' '.join(_bloc_testid(
        _ecran(app_test, id_societe, ANNEE_DECLARATION), TESTID_ACQUITTEES).split())

    assert f'régularisation(s) de {ANNEE_EXERCICE}' in bloc, (
        f"le bloc ne nomme pas l'exercice {ANNEE_EXERCICE} (A-1) : {bloc!r}"
    )
    assert f'de {ANNEE_DECLARATION}' not in bloc, (
        f"le bloc nomme l'annee de DECLARATION : les regularisations citees "
        f"sont celles de A-1. {bloc!r}"
    )
    assert '1 poste(s) renseigné(s) sur 3' in bloc, (
        f"les compteurs sont faux ou inverses : {bloc!r}"
    )
    assert 'vérifié le' in bloc, (
        f"la date de verification a disparu : un acquittement sans date ne se "
        f"situe plus dans le temps. {bloc!r}"
    )
    date_base = _acquittement_en_base(db_test, id_reg)[1]
    assert date_base[:10] in bloc, (
        f"la date affichee n'est pas celle enregistree ({date_base!r}) : {bloc!r}"
    )

    from datetime import date as _date
    assert date_base[:4] == str(_date.today().year), (
        f"la date d'acquittement enregistree n'est pas de cette annee "
        f"({date_base!r}) : elle est figee quelque part"
    )

def test_acq36_le_bloc_des_acquittees_n_imbrique_AUCUN_div(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-36'
    id_reg = _semis_d9(db_test, id_societe)
    _acquitter(app_test, id_societe, id_reg)

    bloc = _bloc_testid(_ecran(app_test, id_societe, ANNEE_DECLARATION),
                        TESTID_ACQUITTEES)
    interieur = bloc[bloc.index('>') + 1:]
    assert '<div' not in interieur, (
        "un <div> a ete imbrique dans le bloc des acquittees : _bloc_testid "
        "le tronque, et acq26 comme acq35 cessent de lire ce qu'ils croient"
    )

    assert 'fiscal-2072-qp-partielles-revenir' in bloc, (
        "le bloc lu s'arrete avant le bouton de retour : il est deja tronque"
    )

def test_acq37_revenir_sur_RIEN_n_annonce_pas_un_succes(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-37'
    id_reg = _semis_d9(db_test, id_societe)

    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'revenir',
                       id_reg, empreinte_vue=None)
    assert 'Acquittement retiré' not in html, (
        "la route annonce avoir retire un acquittement qui n'existait pas"
    )
    assert 'Aucune vérification' in html, (
        "la route ne dit pas ce qui s'est reellement passe"
    )

    _acquitter(app_test, id_societe, id_reg)
    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'revenir',
                       id_reg, empreinte_vue=None)
    assert 'Acquittement retiré' in html, (
        "un retour REEL n'est pas annonce au bailleur"
    )
    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'revenir',
                       id_reg, empreinte_vue=None)
    assert 'Acquittement retiré' not in html, (
        "rejouer le POST (double-clic, F5, retour arriere) re-annonce un "
        "retrait qui n'a pas eu lieu"
    )
    assert 'Aucune vérification' in html

    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                       id_reg)
    assert 'Acquitté' in html, "un acquittement reussi n'est pas annonce"

def test_acq38_CARACTERISATION_l_acquittement_suit_la_regularisation(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test, 'SOC-ACQ-38A')
    _seed_societe(db_test, 'SOC-ACQ-38B')
    for soc in ('SOC-ACQ-38A', 'SOC-ACQ-38B'):
        _seed_p229(db_test, soc, 500000, ANNEE_EXERCICE, id_depense=f'DEP-{soc}')
    _seed_regularisation(db_test, 'SOC-ACQ-38A', 'A38', 'Mobile Mona',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])

    _seed_regularisation(db_test, 'SOC-ACQ-38A', 'A38T', 'Restee Rita',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A38'
    id_restee = f'REG-{ANNEE_EXERCICE}-LOC-REG-A38T'

    _acquitter(app_test, 'SOC-ACQ-38A', id_reg)
    assert [e['id_reg'] for e in _partielles('SOC-ACQ-38A')[1]] == [id_reg]

    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE biens SET id_societe = 'SOC-ACQ-38B' WHERE id_bien = ?",
                 ('BIEN-REG-A38',))
    conn.commit()
    conn.close()

    alerte_a, acq_a = _partielles('SOC-ACQ-38A')
    alerte_b, acq_b = _partielles('SOC-ACQ-38B')

    assert _proposition('SOC-ACQ-38A', ANNEE_DECLARATION)['proposition'] is not None, (
        "le semis ne separe rien : A est passee au retour anticipe, ses deux "
        "listes valent [] quoi qu'il arrive a l'acquittement"
    )
    assert [e['id_reg'] for e in alerte_a] == [id_restee], (
        f"A ne voit plus la regularisation restee : {alerte_a}"
    )
    assert not acq_a, "la regularisation acquittee n'a pas quitte A"
    assert not alerte_b and len(acq_b) == 1, (
        "COMPORTEMENT CHANGE : la regularisation n'apparait plus acquittee "
        "chez sa nouvelle societe. Si c'est voulu — l'acquittement est "
        "desormais porte par la societe qui l'a donne — CE VERROU DOIT "
        "TOMBER et il faut le remplacer par son symetrique."
    )

    _poster(app_test, 'SOC-ACQ-38B', ANNEE_DECLARATION, 'revenir', id_reg,
            empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "la nouvelle societe voit un acquittement qu'elle ne peut pas lever"
    )

def test_acq39_CARACTERISATION_poste_libre_est_dans_l_empreinte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-39'
    id_reg = _semis_d9(db_test, id_societe)

    import re

    def _bandeau_normalise():
        bloc = _bloc_testid(_ecran(app_test, id_societe, ANNEE_DECLARATION),
                            TESTID_QP_PARTIELLES)
        bloc = re.sub(r'value="[0-9a-f]{64}"', 'value="EMPREINTE"', bloc)
        bloc = re.sub(r'name="csrf_token" value="[^"]*"',
                      'name="csrf_token" value="JETON"', bloc)
        return ' '.join(bloc.split())

    bandeau_avant = _bandeau_normalise()
    _acquitter(app_test, id_societe, id_reg)

    avant = _proposition(id_societe, ANNEE_DECLARATION)
    _maj_ligne(db_test, id_reg, 'Toiture', poste_libre=1)
    apres = _proposition(id_societe, ANNEE_DECLARATION)

    assert _bandeau_normalise() == bandeau_avant, (
        "le bandeau D9 rendu apres la bascule DIFFERE de celui d'avant "
        "l'acquittement : la friction poste_libre n'est donc plus invisible "
        "au bailleur, et la justification de ce verrou tombe"
    )

    assert apres['rnr'] == avant['rnr']
    ref = avant['rnr_quote_parts_partielles_acquittees'][0]
    entree = (apres['rnr_quote_parts_partielles']
              or apres['rnr_quote_parts_partielles_acquittees'])[0]
    assert (entree['nb_lignes'], entree['nb_renseignees']) == \
           (ref['nb_lignes'], ref['nb_renseignees']), (
        "le semis ne separe rien : les compteurs du temoin ont bouge"
    )

    assert len(apres['rnr_quote_parts_partielles']) == 1, (
        "COMPORTEMENT CHANGE : basculer poste_libre ne fait plus tomber "
        "l'acquittement. Si c'est voulu — la friction a ete jugee trop chere "
        "— CE VERROU DOIT TOMBER, et il faut retirer poste_libre du tuple "
        "d'empreinte en assumant que deux postes homonymes se confondent."
    )

def test_acq40_une_ligne_fonds_travaux_ALUR_ne_participe_PAS_a_l_acquittement(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-40'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A40', 'Alur Alix', ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0),
                                 ('Facade', 0, 0),
                                 ('Fonds travaux ALUR', 0, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A40'

    alerte, _ = _partielles(id_societe)
    assert len(alerte) == 1 and alerte[0]['nb_lignes'] == 2, (
        f"la ligne ALUR est comptee par le temoin : {alerte}"
    )
    _acquitter(app_test, id_societe, id_reg)
    assert len(_partielles(id_societe)[1]) == 1

    _maj_ligne(db_test, id_reg, 'Fonds travaux ALUR',
               montant_total_syndic=888888)
    alerte, acquittees = _partielles(id_societe)
    assert not alerte and len(acquittees) == 1, (
        "une ligne FONDS TRAVAUX ALUR — exclue du RNR comme du temoin — est "
        "entree dans l'empreinte : l'exclusion est appliquee au temoin mais "
        "pas a ce qui est certifie"
    )

def test_acq41_les_TROIS_causes_du_retour_disent_chacune_LA_SIENNE(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    for suffixe, soc in (('A41A', 'SOC-ACQ-41A'), ('A41B', 'SOC-ACQ-41B')):
        _seed_societe(db_test, soc)
        _seed_p229(db_test, soc, 500000, ANNEE_EXERCICE,
                   id_depense=f'DEP-{suffixe}')
        _seed_regularisation(db_test, soc, suffixe, f'Loc {suffixe}',
                             ANNEE_EXERCICE,
                             lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    id_a = f'REG-{ANNEE_EXERCICE}-LOC-REG-A41A'
    id_b = f'REG-{ANNEE_EXERCICE}-LOC-REG-A41B'

    html = _flash_html(app_test, 'SOC-ACQ-41A', ANNEE_DECLARATION, 'revenir',
                       id_a, empreinte_vue=None)
    assert 'Aucune vérification' in html, f"cause 1 mal nommee : {html[:0]!r}"
    assert 'introuvable dans cette société' not in html
    assert 'Acquittement retiré' not in html

    _acquitter(app_test, 'SOC-ACQ-41A', id_a)
    html = _flash_html(app_test, 'SOC-ACQ-41A', ANNEE_DECLARATION, 'revenir',
                       id_a, empreinte_vue=None)
    assert 'Acquittement retiré' in html, "cause 2 mal nommee"
    assert 'Aucune vérification' not in html
    assert 'introuvable dans cette société' not in html

    _acquitter(app_test, 'SOC-ACQ-41B', id_b)
    empreinte_b = _acquittement_en_base(db_test, id_b)[0]
    assert empreinte_b, "le semis ne separe rien : B n'est pas acquittee"

    html = _flash_html(app_test, 'SOC-ACQ-41A', ANNEE_DECLARATION, 'revenir',
                       id_b, empreinte_vue=None)
    assert 'introuvable dans cette société' in html, (
        "une regularisation ACQUITTEE chez une AUTRE societe est annoncee "
        "comme « rien n'etait enregistre » : le SELECT de secours n'a pas de "
        "garde de societe, et la route attribue une cause fausse"
    )
    assert 'Aucune vérification' not in html
    assert 'Acquittement retiré' not in html
    assert _acquittement_en_base(db_test, id_b)[0] == empreinte_b, (
        "l'acquittement d'autrui a ete leve"
    )

    html = _flash_html(app_test, 'SOC-ACQ-41A', ANNEE_DECLARATION, 'revenir',
                       'REG-INEXISTANTE', empreinte_vue=None)
    assert 'introuvable dans cette société' in html, (
        "un id_reg inexistant recoit un message qui affirme quelque chose "
        "sur son appartenance : enonce absolu la ou seul le conditionne est vrai"
    )

def test_acq42_le_DENOMINATEUR_affiche_fait_partie_de_l_empreinte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-42'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A42A', 'Denom Denis',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0),
                                 ('Chaudiere', 0, 0)])

    _seed_regularisation(db_test, id_societe, 'A42B', 'Temoin Tania',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 60000, 0), ('Facade', 40000, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A42A'

    _acquitter(app_test, id_societe, id_reg)
    avant = _proposition(id_societe, ANNEE_DECLARATION)
    acquittee = avant['rnr_quote_parts_partielles_acquittees'][0]
    assert (acquittee['nb_renseignees'], acquittee['nb_lignes']) == (1, 3)

    _maj_ligne(db_test, id_reg, 'Toiture', recuperable=1)
    apres = _proposition(id_societe, ANNEE_DECLARATION)

    assert apres['rnr_quote_parts_absentes'] is False, (
        "le semis a allume le temoin global : il ne separe plus rien"
    )
    assert apres['rnr'] != avant['rnr'], (
        "le semis ne separe rien : le rnr n'a pas bouge"
    )
    assert apres['proposition'] > avant['proposition'], (
        "le semis ne separe rien : la proposition n'a pas monte"
    )

    alerte = apres['rnr_quote_parts_partielles']
    assert [e['id_reg'] for e in alerte] == [id_reg], (
        "un montant a bouge sous un acquittement qui tient, et l'ecran "
        "continue d'afficher « verifie le ... » sur des compteurs que le "
        "bailleur n'a jamais valides"
    )
    assert not apres['rnr_quote_parts_partielles_acquittees']
    assert (alerte[0]['nb_renseignees'], alerte[0]['nb_lignes']) == (0, 2), (
        f"le semis n'a pas change le denominateur affiche : {alerte[0]}"
    )

def test_acq43_on_n_acquitte_PAS_ce_que_l_ecran_ne_montre_PAS(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-43'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    for suffixe, nom in (('A43A', 'Muette Maud'), ('A43B', 'Muet Marc')):
        _seed_regularisation(db_test, id_societe, suffixe, nom, ANNEE_EXERCICE,
                             lignes=[('Toiture', 0, 0), ('Facade', 0, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A43A'

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True, "le semis n'allume pas rnr-zero"
    assert not res['rnr_quote_parts_partielles']
    assert not res['rnr_quote_parts_partielles_acquittees']

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert 'fiscal-2072-qp-partielles-acquitter' not in html, (
        "l'ecran porte un bouton alors que le temoin global parle"
    )

    empreinte = _empreinte_courante(id_reg)
    assert empreinte, "sans empreinte, le refus viendrait d'ailleurs"

    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                       id_reg, empreinte_vue=empreinte)
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "une regularisation que l'ecran ne montre NULLE PART a ete acquittee : "
        "le bailleur certifie un avertissement qu'il n'a jamais vu"
    )
    assert 'pas signalée sur cet écran' in html
    assert 'Acquitté' not in html

    _maj_ligne(db_test, f'REG-{ANNEE_EXERCICE}-LOC-REG-A43B', 'Toiture',
               quote_part_locataire=30000)
    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is False
    assert id_reg in {e['id_reg'] for e in res['rnr_quote_parts_partielles']}
    _acquitter(app_test, id_societe, id_reg)
    assert _acquittement_en_base(db_test, id_reg)[0], (
        "le semis ne separe rien : ce geste ne passe meme pas quand l'ecran "
        "montre la regularisation"
    )

def test_acq44_on_peut_revenir_meme_quand_l_ecran_ne_montre_plus_rien(
        app_test, db_test):
    """Documentation retirée de la version publique."""

    id_societe = 'SOC-ACQ-44A'
    id_reg = _semis_d9(db_test, id_societe, 'A44A', 'Complete Colette')
    _acquitter(app_test, id_societe, id_reg)
    _maj_ligne(db_test, id_reg, 'Toiture', quote_part_locataire=10000)
    _maj_ligne(db_test, id_reg, 'Facade', quote_part_locataire=20000)

    assert _empreinte_courante(id_reg) == '', "le semis ne vide pas l'empreinte"
    alerte, acquittees = _partielles(id_societe)
    assert not alerte and not acquittees, "l'ecran montre encore quelque chose"
    assert _acquittement_en_base(db_test, id_reg)[0], "l'acquittement a disparu"

    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'revenir',
                       id_reg, empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "un acquittement devenu inapplicable ne peut plus etre leve : le "
        "bailleur est enferme dans un etat qu'il ne peut pas defaire"
    )
    assert 'Acquittement retiré' in html

    id_societe = 'SOC-ACQ-44B'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(db_test, id_societe, 'A44B', 'Masquee Maya',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 50000, 0), ('Facade', 0, 0)])
    _seed_regularisation(db_test, id_societe, 'A44C', 'Voisin Victor',
                         ANNEE_EXERCICE,
                         lignes=[('Toiture', 0, 0), ('Facade', 0, 0)])
    id_reg = f'REG-{ANNEE_EXERCICE}-LOC-REG-A44B'
    _acquitter(app_test, id_societe, id_reg)
    _maj_ligne(db_test, id_reg, 'Toiture', quote_part_locataire=0)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True, "le semis n'allume pas rnr-zero"
    assert not res['rnr_quote_parts_partielles_acquittees'], "la trace est visible"

    _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_reg,
            empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "sous le temoin global, l'acquittement masque ne peut plus etre leve"
    )

def test_acq45_CARACTERISATION_une_ressaisie_A_L_IDENTIQUE_garde_la_date_d_origine(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-45'
    id_reg = _semis_d9(db_test, id_societe, 'A45', 'Resaisie Rose')
    _acquitter(app_test, id_societe, id_reg)
    date_origine = _acquittement_en_base(db_test, id_reg)[1]
    lignes = _lignes(db_test, id_reg)
    assert date_origine and lignes

    conn = sqlite3.connect(db_test)
    conn.execute("DELETE FROM regularisation_lignes WHERE id_reg = ?", (id_reg,))
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert [e['id_reg'] for e in res['regularisations_sans_ventilation']] == [id_reg], (
        "le semis ne reproduit pas le geste du guide : D3 ne s'allume pas"
    )
    assert not res['rnr_quote_parts_partielles']
    assert not res['rnr_quote_parts_partielles_acquittees']
    assert _empreinte_courante(id_reg) == ''
    assert _acquittement_en_base(db_test, id_reg)[1] == date_origine, (
        "l'acquittement a ete efface par la destruction des lignes"
    )

    _reecrire_lignes(db_test, id_reg, lignes)

    acquittees = _partielles(id_societe)[1]
    assert [e['id_reg'] for e in acquittees] == [id_reg], (
        "COMPORTEMENT CHANGE : une ressaisie a l'identique ne retrouve plus "
        "l'acquittement. Si c'est voulu — toute destruction de la ventilation "
        "doit exiger une nouvelle verification — CE VERROU DOIT TOMBER, et "
        "l'invalidation doit etre posee a l'ecriture des lignes."
    )
    assert acquittees[0]['acquittee_le'] == date_origine, (
        "COMPORTEMENT CHANGE : la date rendue n'est plus celle d'origine."
    )

def test_acq46_CARACTERISATION_hors_IR_l_acquittement_est_gele(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-46'
    id_reg = _semis_d9(db_test, id_societe, 'A46', 'Regime Remi')
    _acquitter(app_test, id_societe, id_reg)
    empreinte = _acquittement_en_base(db_test, id_reg)[0]
    assert empreinte

    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE societes SET regime_fiscal = 'IS' WHERE id_societe = ?",
                 (id_societe,))
    conn.commit()
    conn.close()

    resp = _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_reg,
                   empreinte_vue=None)
    assert resp.status_code == 302
    assert _acquittement_en_base(db_test, id_reg)[0] == empreinte, (
        "COMPORTEMENT CHANGE : le retour passe desormais hors regime IR. Si "
        "c'est voulu, CE VERROU DOIT TOMBER et il faut dire pourquoi cette "
        "porte s'ouvre pour le retour et pas pour l'aller."
    )

    resp = app_test.get(f'/fiscal/2072/{id_societe}?annee={ANNEE_DECLARATION}')
    assert resp.status_code == 302, (
        "l'ecran 2072 s'affiche hors regime IR : l'acquittement gele "
        "deviendrait alors observable sans pouvoir etre leve"
    )

    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE societes SET regime_fiscal = 'IR' WHERE id_societe = ?",
                 (id_societe,))
    conn.commit()
    conn.close()
    _poster(app_test, id_societe, ANNEE_DECLARATION, 'revenir', id_reg,
            empreinte_vue=None)
    assert _acquittement_en_base(db_test, id_reg) == ('', ''), (
        "le geste de sortie ne fonctionne pas : le gel serait alors un refus "
        "non levable"
    )

def test_acq47_le_bloc_des_acquittees_ne_s_affiche_PAS_quand_il_est_vide(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-47'
    id_reg = _semis_d9(db_test, id_societe, 'A47', 'Vide Valerie')

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_QP_PARTIELLES in html, "le semis n'allume pas D9"
    assert TESTID_ACQUITTEES not in html, (
        "l'encart des quotes-parts verifiees s'affiche alors qu'AUCUNE ne "
        "l'est : le bailleur lit une trace de verification qui n'existe pas"
    )

    id_vide = 'SOC-ACQ-47-VIDE'
    _seed_societe(db_test, id_vide)
    _seed_p229(db_test, id_vide, 500000, ANNEE_EXERCICE, id_depense='DEP-47V')
    html = _ecran(app_test, id_vide, ANNEE_DECLARATION)
    assert TESTID_ACQUITTEES not in html, (
        "l'encart s'affiche sur une societe qui n'a aucune regularisation"
    )

    _acquitter(app_test, id_societe, id_reg)
    assert TESTID_ACQUITTEES in _ecran(app_test, id_societe, ANNEE_DECLARATION), (
        "le semis ne separe rien : l'encart ne s'affiche jamais"
    )

def test_acq48_CARACTERISATION_re_acquitter_rafraichit_la_date(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ACQ-48'
    id_reg = _semis_d9(db_test, id_societe, 'A48', 'Rejeu Roger')

    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                       id_reg)
    empreinte1, date1 = _acquittement_en_base(db_test, id_reg)
    assert 'Acquitté' in html and empreinte1 and date1

    html = _flash_html(app_test, id_societe, ANNEE_DECLARATION, 'acquitter',
                       id_reg)
    empreinte2, date2 = _acquittement_en_base(db_test, id_reg)

    assert empreinte2 == empreinte1, (
        "le rejeu a change l'empreinte alors que la ventilation est identique"
    )
    assert 'Acquitté' in html, (
        "COMPORTEMENT CHANGE : le rejeu de l'acquittement n'annonce plus de "
        "succes. Si c'est voulu, CE VERROU DOIT TOMBER."
    )
    assert date2 >= date1, "la date d'acquittement a RECULE au rejeu"
    assert len(_partielles(id_societe)[1]) == 1, "le rejeu a casse l'etat"
