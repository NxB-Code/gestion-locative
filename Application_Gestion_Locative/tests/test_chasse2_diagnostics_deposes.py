"""Documentation retirée de la version publique."""
import sqlite3

import pytest

CHOIX = {
    'diagnostic_dpe': 'DPE (Diagnostic de Performance Énergétique)',
    'diagnostic_plomb': 'Diagnostic plomb (CREP — avant 1949)',
    'diagnostic_amiante': 'Diagnostic amiante (DTA — avant 1997)',
    'diagnostic_electricite': 'Diagnostic électricité (installation > 15 ans)',
    'diagnostic_gaz': 'Diagnostic gaz (installation > 15 ans)',
    'diagnostic_surface': 'Mesurage loi Boutin (surface habitable)',
    'diagnostic_erp': 'État des risques et pollutions (ERP)',
    'assurance_pno': 'Assurance PNO (Propriétaire Non Occupant)',
    'inventaire_meuble': 'Inventaire du mobilier (LMNP/LMP)',
    'rapport_technique_amiante': 'Diagnostic amiante (DTA — avant 1997)',
}
USAGES = {
    'habitation_nu': ('Vide', ['diagnostic_dpe', 'diagnostic_plomb', 'diagnostic_amiante', 'diagnostic_electricite',
                               'diagnostic_gaz', 'diagnostic_surface', 'diagnostic_erp', 'assurance_pno']),
    'habitation_meuble': ('Meublé', ['diagnostic_dpe', 'diagnostic_erp', 'assurance_pno', 'inventaire_meuble',
                                     'diagnostic_surface']),
    'commercial': ('Commercial', ['diagnostic_dpe', 'rapport_technique_amiante', 'diagnostic_erp', 'assurance_pno']),
    'professionnel': ('Professionnel', ['diagnostic_dpe', 'assurance_pno']),
}
CAS = [(usage, code) for usage, (_, codes) in USAGES.items() for code in codes]

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _bien(db, usage):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Fictive')")
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, statut_bien, usage_bien, regime_location, "
             "annee_construction) VALUES ('B1', 'S1', '1 rue Fictive', 40, 'Loué', ?, ?, 1930)", (usage, USAGES[usage][0]))

def _reclames():
    """Documentation retirée de la version publique."""
    from db.alertes import calculer_completude_bien, get_documents_manquants_biens
    from services.checklist_documents import construire_checklist_bien
    return (sorted(m['document_manquant'] for m in get_documents_manquants_biens() if m['id_bien'] == 'B1'),
            sorted(m['type_document'] for m in calculer_completude_bien('B1')['manquants_detail']),
            sorted(o['type_technique'] for o in construire_checklist_bien('B1')['obligations_actives']
                   if o['code_statut'] == 'manquant'))

def test_toutes_les_obligations_ont_un_choix_dans_la_liste(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import TOUS_TYPES_DOCS
    en_base = _sql(db_test, "SELECT usage_bien, type_document FROM documents_obligatoires_par_usage WHERE obligatoire = 1")
    assert sorted(en_base) == sorted(CAS)
    assert set(CHOIX.values()) <= set(TOUS_TYPES_DOCS['bien'][1])
    assert TOUS_TYPES_DOCS['bien'][1][-1] == 'Autre'

@pytest.mark.parametrize('usage, code', CAS)
def test_le_type_propose_eteint_la_reclamation_partout(app_test, db_test, usage, code):
    from db.alertes import _label_humain_type_niveau3
    _bien(db_test, usage)
    codes = USAGES[usage][1]
    libelle = _label_humain_type_niveau3
    assert _reclames() == (sorted(map(libelle, codes)), sorted(codes), sorted(codes))

    reponse = app_test.post('/documents/ajouter', data={
        'type_entite': 'bien', 'id_entite': 'B1', 'type_document': CHOIX[code], 'statut': 'Valide'})
    assert reponse.status_code == 302
    assert _sql(db_test, 'SELECT type_document FROM documents') == [(CHOIX[code],)]

    restants = [c for c in codes if c != code]
    assert _reclames() == (sorted(map(libelle, restants)), sorted(restants), sorted(restants))

@pytest.mark.parametrize('usage, code', CAS)
def test_les_autres_types_ne_remplissent_pas_l_obligation(db_test, usage, code):
    """Documentation retirée de la version publique."""
    from db.alertes import _label_humain_type_niveau3
    from db.documents import TYPES_DOCS_BIEN
    _bien(db_test, usage)
    autres = (set(TYPES_DOCS_BIEN) | set(CHOIX.values()) | {'dpe_copropriete'}) - {CHOIX[code]}
    for rang, type_document in enumerate(sorted(autres)):
        _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, statut) "
                      "VALUES (?, 'bien', 'B1', ?, 'Valide')", (f'D{rang}', type_document))
    assert _reclames() == ([_label_humain_type_niveau3(code)], [code], [code])

@pytest.mark.parametrize('type_document, remplit', [('DPE', True), ('diagnostic_dpe', True), ('dpe_copropriete', False)])
def test_dpe_les_trois_ecrans_jugent_pareil(db_test, type_document, remplit):
    _bien(db_test, 'professionnel')
    _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, statut) "
                  "VALUES ('D1', 'bien', 'B1', ?, 'Valide')", (type_document,))
    assert [any('DPE' in m or 'dpe' in m for m in ecran) for ecran in _reclames()] == [not remplit] * 3

@pytest.mark.parametrize('usage, code, voisin', [
    ('habitation_nu', 'diagnostic_plomb', 'rapport_plomb'),
    ('professionnel', 'diagnostic_dpe', 'dpe'),
    ('commercial', 'rapport_technique_amiante', 'diagnostic_amiante'),
])
def test_un_code_voisin_remplit_l_obligation_aux_trois_ecrans(db_test, usage, code, voisin):
    """Documentation retirée de la version publique."""
    from db.alertes import _label_humain_type_niveau3
    _bien(db_test, usage)
    assert code in _reclames()[1]
    _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, statut) "
                  "VALUES ('D1', 'bien', 'B1', ?, 'Valide')", (voisin,))
    restants = [c for c in USAGES[usage][1] if c != code]
    assert _reclames() == (sorted(map(_label_humain_type_niveau3, restants)), sorted(restants), sorted(restants))

def test_completude_sans_table_reconnait_aussi_les_libelles_longs(db_test):
    """Documentation retirée de la version publique."""
    _bien(db_test, 'habitation_nu')
    _sql(db_test, 'DELETE FROM documents_obligatoires_par_usage')
    from db.alertes import calculer_completude_bien
    assert calculer_completude_bien('B1')['documents_presents'] == 0
    for code in USAGES['habitation_nu'][1]:
        _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, statut) "
                      "VALUES (?, 'bien', 'B1', ?, 'Valide')", (code, CHOIX[code]))
    assert calculer_completude_bien('B1')['liste_manquants'] == []
