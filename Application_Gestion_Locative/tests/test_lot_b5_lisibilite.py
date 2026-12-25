"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest
from bs4 import BeautifulSoup

from services import a_traiter

ANNEE = 2026

def _alerte(severite, categorie, message, **extra):
    base = {
        'severite': severite, 'categorie': categorie, 'message': message,
        'entite': extra.pop('entite', ''), 'lien': extra.pop('lien', '/documents'),
        'date_echeance': extra.pop('date_echeance', ''),
    }
    base.update(extra)
    return base

def _construire(monkeypatch, *, alertes=(), loyers=(), flux=(), tiers=(), reguls=(), ecarts=()):
    monkeypatch.setattr(a_traiter, 'get_toutes_alertes', lambda id_societe=None, **k: list(alertes))
    monkeypatch.setattr(a_traiter, 'loyers_non_encaisses', lambda **k: list(loyers))
    monkeypatch.setattr(a_traiter, 'flux_non_rapproches', lambda **k: list(flux))
    monkeypatch.setattr(a_traiter, 'regul_sans_justificatif', lambda **k: list(reguls))
    monkeypatch.setattr(a_traiter, 'paiements_tiers_sans_document', lambda **k: list(tiers))
    monkeypatch.setattr(a_traiter, 'ecarts_de_montant', lambda **k: list(ecarts))
    monkeypatch.setattr(a_traiter, '_actions_depuis_saisie_guidee', lambda indexes, annee: [])
    monkeypatch.setattr(a_traiter, '_actions_depuis_pre_comptabilite', lambda *a, **k: [])
    return a_traiter.construire_actions_a_traiter(annee=ANNEE)

def _tiers(i, tiers='Cabinet Syndic Fictif', type_paiement='paiement_syndic', societe='SOC_B5', id_bien='BIEN_B5'):
    return {
        'type_paiement': type_paiement, 'libelle_type': 'Syndic', 'id_paiement': f'DEP-{i}',
        'id_depense': f'DEP-{i}', 'date': f'2026-0{(i % 9) + 1}-01', 'tiers': tiers, 'id_tiers': '',
        'bien': '1 rue Fictive', 'id_bien': id_bien, 'id_societe': societe, 'montant_centimes': 10000 + i,
    }

def _par_groupe(actions, groupe):
    return [a for a in actions if a.get('groupe') == groupe]

@pytest.mark.parametrize('n', [1, 2, 7])
def test_n_depenses_sans_piece_donnent_une_seule_action_p2_portant_n(db_test, monkeypatch, n):
    actions = _construire(monkeypatch, tiers=[_tiers(i) for i in range(n)])
    groupes = _par_groupe(actions, 'paiement_sans_piece')
    assert len(groupes) == 1
    action = groupes[0]
    assert action['priorite'] == 'P2'
    assert action['nb_elements'] == n
    assert action['titre'].startswith(f'{n} paiement' + ('s' if n > 1 else '') + ' sans pièce')
    assert not [a for a in actions if a['priorite'] in ('P0', 'P1')]

def test_deux_tiers_donnent_deux_actions_et_un_meme_element_n_est_compte_qu_une_fois(db_test, monkeypatch):
    elements = [_tiers(1), _tiers(1), _tiers(2), _tiers(3, tiers='Autre Syndic Fictif')]
    groupes = _par_groupe(_construire(monkeypatch, tiers=elements), 'paiement_sans_piece')
    assert sorted(g['nb_elements'] for g in groupes) == [1, 2]

def test_flux_encaisse_non_rapproche_regroupe_par_locataire_en_p2(db_test, monkeypatch):
    flux = [
        {'id_flux': f'F{i}', 'locataire': 'Loc Fictif A', 'id_locataire': 'LOC_A', 'id_societe': 'SOC_B5',
         'id_bien': 'BIEN_B5', 'mois_facturation': f'2026-0{i}', 'montant_centimes': 50000}
        for i in range(1, 6)
    ] + [{'id_flux': 'F9', 'locataire': 'Loc Fictif B', 'id_locataire': 'LOC_B', 'id_societe': 'SOC_B5',
          'id_bien': 'BIEN_B5', 'mois_facturation': '2026-01', 'montant_centimes': 50000}]
    groupes = _par_groupe(_construire(monkeypatch, flux=flux), 'flux_non_rapproche')
    assert sorted((g['nb_elements'], g['priorite']) for g in groupes) == [(1, 'P2'), (5, 'P2')]

def test_documents_manquants_regroupes_par_entite_et_semis_separe_bien_locataire_societe(db_test, monkeypatch):
    def doc(nom, ts, **ids):
        return _alerte('avertissement', 'documents', f'Document manquant — {nom} (cible)', type_signal=ts, **ids)

    alertes = [
        doc('DPE', 'document_bien', id_bien='B1'), doc('Diagnostic gaz', 'document_bien', id_bien='B1'),
        doc('Mesurage', 'document_bien', id_bien='B1'), doc('DPE', 'document_bien', id_bien='B2'),
        doc('Contrat de bail', 'document_locataire', id_locataire='L1'),
        doc('Etat des lieux', 'document_locataire', id_locataire='L1'),
        doc('Contrat de bail', 'document_locataire', id_locataire='L2'),
        _alerte('avertissement', 'documents', 'Document société manquant — K-bis (SCI Fictive)',
                type_signal='document_societe', id_societe='S1'),
        _alerte('avertissement', 'documents', 'Document société manquant — K-bis (Autre SCI Fictive)',
                type_signal='document_societe', id_societe='S2'),
    ]
    groupes = _par_groupe(_construire(monkeypatch, alertes=alertes), 'doc_manquant')
    assert sorted(g['nb_elements'] for g in groupes) == [1, 1, 1, 1, 2, 3]
    assert {g['priorite'] for g in groupes} == {'P2'}
    detail_b1 = next(g for g in groupes if g['nb_elements'] == 3)['detail']
    assert 'DPE' in detail_b1 and 'Diagnostic gaz' in detail_b1

def test_regroupement_garde_une_action_par_annee(db_test, monkeypatch):
    actions = a_traiter.regrouper_pieces_sans_echeance([
        _action_groupee('paiement_sans_piece', 'e1', 1, 2025),
        _action_groupee('paiement_sans_piece', 'e1', 2, 2025),
        _action_groupee('paiement_sans_piece', 'e1', 3, 2026),
    ], ANNEE)
    assert sorted((a['annee'], a['nb_elements']) for a in actions) == [(2025, 2), (2026, 1)]

def _action_groupee(groupe, entite, element_id, annee, priorite='P1'):
    return {
        'groupe': groupe, 'groupe_entite': entite, 'element': f'e{element_id}', 'element_id': f'id{element_id}',
        'annee': annee, 'priorite': priorite, 'statut': 'a_verifier', 'module': 'comptabilite',
        'module_label': 'Comptabilite', 'titre': f't{element_id}', 'source': 'comptabilite',
        'sources': ['comptabilite'], 'entite_label': 'Entite', 'id_bien': 'B', 'lien': '/x',
        'nb_elements': 1,
    }

def test_aucun_element_ne_disparait_le_total_d_elements_est_conserve(db_test, monkeypatch):
    alertes = [
        _alerte('avertissement', 'documents', f'Document manquant — Piece {i} (cible)',
                type_signal='document_bien', id_bien=f'B{i % 3}')
        for i in range(10)
    ]
    sources = dict(
        alertes=alertes,
        tiers=[_tiers(i) for i in range(5)],
        flux=[{'id_flux': f'F{i}', 'locataire': 'L', 'id_locataire': 'LOC_A', 'id_societe': 'S', 'id_bien': 'B',
               'mois_facturation': '2026-01', 'montant_centimes': 1} for i in range(4)],
    )
    actions = _construire(monkeypatch, **sources)
    assert a_traiter.regrouper_actions(actions)['nb_elements'] == 10 + 5 + 4
    assert a_traiter.regrouper_actions(actions)['total'] == len(actions) < 19

def test_versement_sans_crg_vu_par_l_alerte_et_par_la_compta_n_est_compte_qu_une_fois(db_test, monkeypatch):
    alertes = [_alerte('avertissement', 'operations', 'Versement gestionnaire sans CRG - versement du 2026-01-10 (1 rue)',
                       type_action='versement_sans_crg', id_versement='VG-1', id_bien='BIEN_B5', mode_gestion='delegue')]
    tiers = [_tiers(1, type_paiement='versement_gestionnaire', tiers='Agence Fictive') | {'id_paiement': 'VG-1'}]
    groupes = _par_groupe(_construire(monkeypatch, alertes=alertes, tiers=tiers), 'versement_sans_crg')
    assert [(g['nb_elements'], g['priorite']) for g in groupes] == [(1, 'P2')]

def test_impaye_et_retard_de_loyer_restent_urgents(db_test, monkeypatch):
    alertes = [
        _alerte('critique', 'loyers', 'Impayé 2026-01 — Loc Fictif A (500.00 €)', type_signal='relance', lien='/relances'),
        _alerte('avertissement', 'loyers', 'Impayé 2026-09 — Loc Fictif B (500.00 €)', type_signal='relance', lien='/relances'),
    ]
    loyers = [
        {'id_flux': 'F61', 'jours_retard': 61, 'locataire': 'Loc A', 'id_locataire': 'LOC_A', 'id_societe': 'S',
         'id_bien': 'B', 'mois_facturation': '2026-01', 'ecart_centimes': 50000},
        {'id_flux': 'F60', 'jours_retard': 60, 'locataire': 'Loc B', 'id_locataire': 'LOC_B', 'id_societe': 'S',
         'id_bien': 'B', 'mois_facturation': '2026-02', 'ecart_centimes': 50000},
    ]
    actions = _construire(monkeypatch, alertes=alertes, loyers=loyers)
    priorites = {a['titre']: a['priorite'] for a in actions}
    assert priorites['Impayé 2026-01 — Loc Fictif A (500.00 €)'] == 'P0'
    assert priorites['Impayé 2026-09 — Loc Fictif B (500.00 €)'] == 'P1'
    assert priorites['Loyer non encaisse - Loc A'] == 'P0'
    assert priorites['Loyer non encaisse - Loc B'] == 'P1'

def test_assurance_du_locataire_expiree_ou_manquante_reste_urgente_et_non_regroupee(db_test, monkeypatch):
    alertes = [
        _alerte('avertissement', 'documents', 'Assurance habitation : attestation expirée pour Loc Fictif',
                type_signal='assurance_locataire', id_locataire='L1'),
        _alerte('avertissement', 'documents', 'Document manquant — Attestation assurance MRH (Loc Fictif)',
                type_signal='document_locataire', id_locataire='L1'),

        _alerte('avertissement', 'documents', 'Document manquant — Contrat de bail (Loc Fictif)',
                type_signal='document_locataire', id_locataire='L1'),
    ]
    actions = _construire(monkeypatch, alertes=alertes)
    par_titre = {a['titre']: a for a in actions}
    assert par_titre['Assurance habitation : attestation expirée pour Loc Fictif']['priorite'] == 'P1'
    assert par_titre['Document manquant — Attestation assurance MRH (Loc Fictif)']['priorite'] == 'P1'
    regroupe = _par_groupe(actions, 'doc_manquant')
    assert [(g['nb_elements'], g['priorite']) for g in regroupe] == [(1, 'P2')]

def test_document_expire_et_dpe_bloquant_restent_urgents_dpe_lointain_passe_en_p2(db_test, monkeypatch):
    def dpe(classe, severite, texte):
        return _alerte(severite, 'conformite', f'DPE classe {classe} — {texte} (1 rue)', type_signal='dpe',
                       id_bien=f'B{classe}')

    alertes = [
        dpe('G', 'critique', 'Interdit à la location depuis le 01/01/2025'),
        dpe('F', 'avertissement', 'Interdit à la location dès le 01/01/2028'),
        dpe('E', 'avertissement', 'Interdit à la location dès le 01/01/2034'),
        dpe('D', 'avertissement', 'prochainement impactée'),
        _alerte('critique', 'documents', 'Document expiré — diagnostic_dpe', type_signal='document_bien',
                date_echeance='2026-01-01'),
    ]
    priorites = {a['titre'][:12]: a['priorite'] for a in _construire(monkeypatch, alertes=alertes)}
    assert priorites['DPE classe G'] == 'P0'
    assert priorites['DPE classe F'] == 'P1'
    assert priorites['DPE classe E'] == 'P2'
    assert priorites['DPE classe D'] == 'P2'
    assert priorites['Document exp'] == 'P0'

def test_revision_bail_et_regularisation_restent_urgents(db_test, monkeypatch):
    alertes = [
        _alerte('avertissement', 'loyers', 'Révision IRL à faire — Loc Fictif', type_signal='loyer', lien='/revision'),
        _alerte('avertissement', 'baux', 'Bail expire dans 39j — Loc Fictif', type_signal='bail', date_echeance='2026-11-20'),
    ]
    reguls = [{'id_reg': 'R1', 'locataire': 'Loc Fictif', 'id_locataire': 'L1', 'annee': ANNEE, 'ecart_centimes': 1000,
               'id_societe': 'S', 'id_bien': 'B'}]
    priorites = {a['titre']: a['priorite'] for a in _construire(monkeypatch, alertes=alertes, reguls=reguls)}
    assert priorites['Révision IRL à faire — Loc Fictif'] == 'P1'
    assert priorites['Bail expire dans 39j — Loc Fictif'] == 'P1'
    assert priorites['Regularisation sans decompte - Loc Fictif'] == 'P1'

def test_rapprochement_bancaire_et_checklist_de_saisie_passent_en_p2(db_test, monkeypatch):
    alertes = [_alerte('avertissement', 'operations', '8 opération(s) bancaire(s) non rapprochée(s)',
                       type_signal='rapprochement_bancaire', lien='/rapprochement')]
    actions = _construire(monkeypatch, alertes=alertes)
    assert [a['priorite'] for a in actions] == ['P2']

def test_controles_de_preparation_comptable_passent_en_p2_sans_perdre_leur_statut(db_test, monkeypatch):
    monkeypatch.setattr(a_traiter, 'construire_cockpit_entite', lambda ids, annee: {
        'actions': [{'statut': 'manquant', 'titre': 'Compte bancaire manquant', 'detail': 'x'},
                    {'statut': 'a_arbitrer', 'titre': 'Exercice a verifier', 'detail': 'y'}],
        'documents_sans_mouvement': []})
    pre = a_traiter._actions_depuis_pre_comptabilite(
        None, ANNEE, {'societes': {'S': {'id_societe': 'S', 'nom_societe': 'SCI'}}, 'biens': {}, 'locataires': {}})
    assert [(a['priorite'], a['statut']) for a in pre] == [('P2', 'a_verifier'), ('P2', 'a_verifier')]

def test_checklist_de_saisie_guidee_passe_en_p2(db_test, monkeypatch):
    class _Ctx:
        def __enter__(self):
            return None

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(a_traiter, 'get_db_context', lambda: _Ctx())
    monkeypatch.setattr(a_traiter, 'construire_parcours_saisie', lambda conn: {'actions_enrichies': [
        {'priorite': 'P0', 'libelle': 'Rattacher un DPE au bien X', 'params': {'id_bien': 'X'}},
        {'priorite': 'P1', 'libelle': 'Ajouter un amortissement', 'params': {'id_societe': 'S'}}]})
    saisie = a_traiter._actions_depuis_saisie_guidee({'societes': {}, 'biens': {}, 'locataires': {}}, ANNEE)
    assert [a['priorite'] for a in saisie] == ['P2', 'P2']

def test_la_vue_compte_priorite_haute_sans_les_pieces_regroupees(db_test, monkeypatch):
    alertes = [_alerte('critique', 'loyers', 'Impayé 2026-01 — Loc Fictif (500.00 €)', type_signal='relance')] + [
        _alerte('avertissement', 'documents', f'Document manquant — P{i} (cible)', type_signal='document_bien', id_bien='B1')
        for i in range(30)
    ]
    actions = _construire(monkeypatch, alertes=alertes)
    groupes = a_traiter.regrouper_actions(actions)
    assert groupes['nb_p0'] + groupes['nb_p1'] == 1
    assert groupes['nb_p2'] == 1 and groupes['nb_elements'] == 31

def _luminance(couleur):
    r, g, b = (int(couleur[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

def _contraste(c1, c2):
    clair, fonce = sorted((_luminance(c1), _luminance(c2)), reverse=True)
    return (clair + 0.05) / (fonce + 0.05)

def _mois_relatif(decalage):
    """Documentation retirée de la version publique."""
    from datetime import date
    n = date.today().year * 12 + date.today().month - 1 + decalage
    return f'{n // 12:04d}-{n % 12 + 1:02d}'

def _page_flux_avec_ligne_en_attente(app_test, db_test, statut='En attente', decalage_mois=0):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_b5', 'SCI B5', 0)")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien_b5', 'soc_b5', '1 rue B5', 40.0, 0)")
    conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                 "statut_locataire, loyer_hc_bail) VALUES ('loc_b5', 'Loc Fictif B5', 'bien_b5', '2025-01-01', 'Actif', 70000)")
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, rapproche) "
                 "VALUES ('B5-FLUX-1', ?, 'loc_b5', 70000, 0, 70000, 0, ?, 0)", (_mois_relatif(decalage_mois), statut))
    conn.commit()
    conn.close()
    reponse = app_test.get('/flux')
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _regles_css_ligne_attente(page):
    css = '\n'.join(s.get_text() for s in page.find_all('style'))
    regles = {}
    for selecteur, corps in re.findall(r'([^{}]+)\{([^}]*)\}', css):
        for sel in selecteur.split(','):
            sel = sel.strip()
            if '.flux-ligne-attente' in sel:
                regles[sel] = dict(
                    (k.strip(), v.strip().replace('!important', '').strip())
                    for k, v in (d.split(':', 1) for d in corps.split(';') if ':' in d)
                )
    return regles

def test_ligne_en_attente_porte_la_classe_de_lisibilite_et_pas_les_autres(app_test, db_test):
    page = _page_flux_avec_ligne_en_attente(app_test, db_test)
    ligne = page.select_one('tbody tr.flux-ligne-attente')
    assert ligne is not None and 'table-warning' not in ligne['class']

def test_ligne_impayee_ne_porte_pas_la_classe_jaune(app_test, db_test):

    page = _page_flux_avec_ligne_en_attente(app_test, db_test, statut='Impayé', decalage_mois=-2)
    assert page.select_one('tr.flux-ligne-attente') is None
    assert page.select_one('tbody tr.flux-ligne-impaye') is not None

def _variables_par_theme(page):
    css = '\n'.join(s.get_text() for s in page.find_all('style') if 'flux-ligne' in s.get_text())
    themes = {}
    for selecteur, corps in re.findall(r'([^{}]+)\{([^}]*)\}', css):
        if selecteur.strip() in (':root', '[data-theme="dark"]'):
            themes[selecteur.strip()] = dict(
                (k.strip(), v.strip()) for k, v in (d.split(':', 1) for d in corps.split(';') if ':' in d))
    return themes

def _melange(couleur_rgba_ou_hex, fond):
    """Documentation retirée de la version publique."""
    m = re.match(r'rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)', couleur_rgba_ou_hex)
    r, g, b, a = int(m[1]), int(m[2]), int(m[3]), float(m[4])
    f = [int(fond[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join('%02x' % round(c * a + x * (1 - a)) for c, x in zip((r, g, b), f))

def test_ligne_en_attente_texte_lisible_wcag_aa_dans_les_deux_themes(app_test, db_test):
    """Documentation retirée de la version publique."""
    page = _page_flux_avec_ligne_en_attente(app_test, db_test)
    css = '\n'.join(s.get_text() for s in page.find_all('style') if 'flux-ligne' in s.get_text())
    assert '#212529' not in css and '#fff3cd' not in css.lower()
    themes = _variables_par_theme(page)
    assert set(themes) == {':root', '[data-theme="dark"]'}
    surface = {':root': '#ffffff', '[data-theme="dark"]': '#111827'}
    texte = {':root': '#212529', '[data-theme="dark"]': '#e5e7eb'}
    for theme, v in themes.items():
        for fond_cle in ('--flux-attente-fond', '--flux-impaye-fond'):
            fond = _melange(v[fond_cle], surface[theme])
            for couleur in (texte[theme], v['--flux-texte-danger'], v['--flux-texte-succes'], v['--flux-texte-attenue']):
                assert _contraste(couleur, fond) >= 4.5, (theme, fond_cle, couleur)
    ligne = page.select_one('tbody tr.flux-ligne-attente')
    assert ligne.find('a') is not None

def _page_aujourdhui(app_test):
    reponse = app_test.get('/aujourdhui')
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def test_sous_titre_aujourdhui_ne_parle_plus_de_la_carte(app_test):
    page = _page_aujourdhui(app_test)
    sous_titre = page.select_one('.today-command-title p.text-muted')
    assert sous_titre is not None
    texte = sous_titre.get_text(' ', strip=True).lower()
    assert 'carte' not in texte and 'image globale' not in texte
    assert 0 < len(texte.split()) <= 10

def test_bloc_file_n_a_qu_une_action_principale(app_test):
    page = _page_aujourdhui(app_test)
    panneau = page.select_one('section.today-action-panel')
    assert panneau is not None
    boutons = panneau.select('a.btn, button')
    assert [b.get_text(' ', strip=True).startswith('Voir toute la file') for b in boutons] == [True]
    assert panneau.select_one('[data-testid="aujourdhui-vue-ensemble-link"]') is None
    assert 'Consultez les dossiers' not in panneau.get_text()
    assert panneau.select_one('p') is None
