"""Documentation retirée de la version publique."""
import ast
import dataclasses
import functools
import html
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from db import releves_liasse as R
from db.fiscal import controle_liasse as CL
from routes import controle_liasse as route
from tests.test_dec5_2072_base import DEBUT, FIN, _empreinte, _releve_c15a, louee  # noqa: F401
from tests.test_dec5_correspondance import livree
from tests.test_dec5_ecran_saisie import action, champs, lire, url, url_saisie  # noqa: F401
from tests.test_dec5_lmnp import _releve, decale, lmnp  # noqa: F401

APP = Path(__file__).resolve().parent.parent
ANCIEN_NOM = 'liasse' + ' reçue'
GABARITS = sorted((APP / 'templates').glob('controle_liasse*.html'))
JETONS_INTERDITS = tuple(a + b for a, b in (('liasse_', 'recue'), ('re', 'cue_ie'), ('re', 'cue_d_ie'), ('liasse_', 'ie')))
FORMULAIRE_ANNULER = re.compile(r'<form method="post" action="([^"]*)"[^>]*data-testid="controle-liasse-annuler">')

@pytest.fixture
def ctx(louee, app_test, monkeypatch):
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: '2026-11-02')
    db, ident = louee
    app_test.get(url(ident))
    return SimpleNamespace(client=app_test, db=db, ident=ident)

def commencer(ctx):
    p = lire(ctx.client.get(url(ctx.ident)))
    assert ctx.client.post(action(p), data={**champs(p), 'presentation': 'cerfa'}).status_code == 302

def texte_de(testid, texte):
    m = re.search(r'data-testid="' + testid + r'"[^>]*>(.*?)</(?:p|div|h2|span)>', texte, re.S)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', m.group(1)))).strip() if m else None

def _sans_tables(monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(route.cl, 'controler', functools.partial(CL.controler, repertoire_tables=tmp_path))

def test_2031_sans_releve_et_sans_tables_la_page_dit_la_phrase_du_motif_une_seule_fois(lmnp, app_test, monkeypatch, tmp_path):
    db, ident = lmnp
    _sans_tables(monkeypatch, tmp_path)
    page = lire(app_test.get(url(ident, nature='2031')))
    phrase = "Les tables du millésime 2026 ne sont pas dans cette version du logiciel."
    assert texte_de('controle-liasse-tables-absentes', page) == phrase
    assert page.count(phrase) == 1

def test_2031_avec_releve_et_sans_tables_la_page_dit_la_phrase_du_motif(lmnp, app_test, monkeypatch, tmp_path):
    db, ident = lmnp
    _releve(db, ident, {'2033-B': {'218': 14250, '232': 14250}})
    _sans_tables(monkeypatch, tmp_path)
    page = lire(app_test.get(url(ident, nature='2031')))
    phrase = "Les tables du millésime 2026 ne sont pas dans cette version du logiciel."
    assert texte_de('controle-liasse-motif', page) == phrase

PHRASE_SANS_MILLESIME = "Les tables ne sont pas dans cette version du logiciel."

def test_b4_periode_non_civile_sans_releve_la_phrase_des_tables_absentes_ne_donne_pas_de_millesime(decale, app_test, monkeypatch, tmp_path):
    db, ident = decale
    _sans_tables(monkeypatch, tmp_path)
    page = lire(app_test.get(url(ident, '2024-07-01', '2025-06-30', nature='2031')))
    assert texte_de('controle-liasse-tables-absentes', page) == PHRASE_SANS_MILLESIME
    assert page.count(PHRASE_SANS_MILLESIME) == 1 and 'Les tables du millésime' not in page

def test_b4_periode_non_civile_avec_releve_la_phrase_du_motif_ne_donne_pas_de_millesime(decale, app_test, monkeypatch, tmp_path):
    db, ident = decale
    _releve(db, ident, {'2033-B': {'218': 14250, '232': 14250}}, debut='2024-07-01', fin='2025-06-30')
    _sans_tables(monkeypatch, tmp_path)
    page = lire(app_test.get(url(ident, '2024-07-01', '2025-06-30', nature='2031')))
    assert texte_de('controle-liasse-motif', page) == PHRASE_SANS_MILLESIME
    assert 'Les tables du millésime' not in page

def test_les_issues_des_refus_montant_et_code_disent_ci_dessous_car_la_grille_est_sous_l_issue():
    """Documentation retirée de la version publique."""
    assert route.ISSUES_REFUS['montant'] == ("Corriger le montant ci-dessous", '')
    assert route.ISSUES_REFUS['code'] == ("Corriger le code ci-dessous", '')
    assert not [t for t, (libelle, _) in route.ISSUES_REFUS.items() if 'ci-dessus' in libelle]

def test_2031_avec_ses_tables_aucune_phrase_de_tables_absentes(lmnp, app_test):
    db, ident = lmnp
    page = lire(app_test.get(url(ident, nature='2031')))
    assert 'controle-liasse-tables-absentes' not in page and 'ne sont pas dans cette version du logiciel' not in page

@pytest.mark.parametrize('stocke, attendu', [
    ("Une X est déjà saisie pour cette déclaration et cette période (n° 3) : complétez-la, ou annulez-la.",
     "Un relevé est déjà saisi pour cette déclaration et cette période (n° 3) : complétez-le, ou annulez-le."),
    ("Cette case est déjà saisie dans cette X : corrigez-la.", "Cette case est déjà saisie dans ce relevé : corrigez-la."),
    ("Cette X est annulée : elle ne reçoit plus de case.", "Ce relevé est annulé : il ne reçoit plus de case."),
    ("Cette case est déjà retirée de la X.", "Cette case est déjà retirée du relevé."),
    ("Cette X n'existe pas : rouvrez la liste et recommencez.", "Ce relevé n'existe pas : rouvrez la liste et recommencez."),
    ("Dites pourquoi vous annulez cette X : le motif est obligatoire.", "Dites pourquoi vous annulez ce relevé : le motif est obligatoire."),
    ("Cette X est déjà annulée.", "Ce relevé est déjà annulé."),
    ("Aucune case de la X n'est saisie.", "Aucune case du relevé n'est saisie."),
    ("une X dont la période finit plus tôt", "un relevé dont la période finit plus tôt")])
def test_dire_traduit_le_nom_du_releve_et_accorde_la_phrase(stocke, attendu):
    assert route.dire(stocke.replace('X', ANCIEN_NOM)) == attendu

def test_b9_la_saisie_dit_le_nom_du_releve_dans_son_refus_et_garde_son_issue_sans_ecrire(ctx, monkeypatch):
    """Documentation retirée de la version publique."""
    commencer(ctx)
    ctx.client.get(url(ctx.ident))
    avant = _empreinte(ctx.db)

    def refuse(*arguments, **options):
        raise R.RefusReleve('annule', f"Cette {ANCIEN_NOM} est annulée : elle ne reçoit plus de case.")
    monkeypatch.setattr(route, 'enregistrer_cases', refuse)
    ouverte = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    donnees = {**champs(ouverte), f"{route.PREFIXE_CHAMP}1|N": '9600'}
    refus = lire(ctx.client.post(action(ouverte), data=donnees), 422)
    assert texte_de('controle-liasse-saisie-refus', refus) == "Ce relevé est annulé : il ne reçoit plus de case."
    assert ANCIEN_NOM not in refus.lower()
    assert 'data-testid="controle-liasse-issue-refus-lien"' in refus and "Revenir à la page de contrôle" in refus
    assert _empreinte(ctx.db) == avant

def test_dire_ne_laisse_aucun_message_du_stockage_avec_l_ancien_nom():
    arbre = ast.parse((APP / 'db' / 'releves_liasse.py').read_text(encoding='utf-8'))
    messages = [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str) and ANCIEN_NOM in n.value]
    assert len(messages) >= 8
    for message in messages:
        dit = route.dire(message.replace('%d', '3').replace('%s', 'x'))
        assert ANCIEN_NOM not in dit.lower() and 'relevé' in dit, message

def test_le_verdict_sans_case_est_dit_avec_le_nom_du_releve(ctx):
    commencer(ctx)
    page = lire(ctx.client.get(url(ctx.ident)))
    assert texte_de('controle-liasse-verdict', page) == "Aucune case du relevé n'est saisie."
    assert ANCIEN_NOM not in page.lower()

def test_un_refus_du_stockage_est_dit_avec_le_nom_du_releve_et_son_issue_suivie_d_un_envoi_reel(ctx, monkeypatch):
    commencer(ctx)
    p = lire(ctx.client.get(url(ctx.ident)))
    def refuse(*a, **k):
        raise R.RefusReleve('annule', "Cette X est déjà annulée.".replace('X', ANCIEN_NOM), {'id_releve': 1})
    monkeypatch.setattr(route, 'annuler_releve', refuse)
    avant = _empreinte(ctx.db)
    refus = lire(ctx.client.post(html.unescape(FORMULAIRE_ANNULER.search(p).group(1)), data={**champs(p), 'motif': 'Doublon'}), 422)
    assert texte_de('controle-liasse-annuler-refus', refus) == "Ce relevé est déjà annulé." and ANCIEN_NOM not in refus.lower()
    lien = re.search(r'<a href="([^"]*)" data-testid="controle-liasse-issue-refus-lien">([^<]*)</a>', refus)
    assert lien and lien.group(2) == "Revenir à la page de contrôle" and html.unescape(lien.group(1)) == url(ctx.ident)
    assert ctx.client.get(html.unescape(lien.group(1))).status_code == 200
    assert _empreinte(ctx.db) == avant

def test_un_doublon_de_creation_est_dit_avec_le_nom_du_releve(ctx):
    p = lire(ctx.client.get(url(ctx.ident)))
    commencer(ctx)
    refus = lire(ctx.client.post(action(p), data={**champs(p), 'presentation': 'cerfa'}), 422)
    texte = texte_de('controle-liasse-refus-creation', refus)
    assert texte.startswith("Un relevé est déjà saisi pour cette déclaration et cette période") and texte.endswith(
        "complétez-le, ou annulez-le.")
    assert ANCIEN_NOM not in refus.lower()
    assert 'data-testid="controle-liasse-issue-refus-lien"' in refus

def test_la_table_des_issues_couvre_exactement_les_dix_huit_types_du_stockage():
    assert len(R.TYPES_REFUS) == 18 and set(route.ISSUES_REFUS) == set(R.TYPES_REFUS)
    for type_refus, (libelle, endpoint) in route.ISSUES_REFUS.items():
        assert endpoint in ('', 'voir', 'registre'), type_refus
        assert (libelle != '') is (type_refus != 'plancher'), type_refus

@pytest.mark.parametrize('type_refus', [t for t, (_, e) in route.ISSUES_REFUS.items() if e])
def test_chaque_issue_avec_lien_est_suivie_par_un_get_reel_qui_repond_200(ctx, type_refus):
    with ctx.client.application.test_request_context():
        issue = route.issue_du_refus(R.RefusReleve(type_refus, 'essai'), ctx.ident, '2072', DEBUT, FIN)
    assert issue['libelle'] and issue['lien'].startswith('/')
    assert ctx.client.get(issue['lien']).status_code == 200

def test_un_type_de_refus_sans_issue_dans_la_table_n_est_jamais_un_repli_silencieux(ctx, monkeypatch):
    monkeypatch.delitem(route.ISSUES_REFUS, 'montant')
    with ctx.client.application.test_request_context():
        with pytest.raises(KeyError):
            route.issue_du_refus(R.RefusReleve('montant', 'essai'), ctx.ident, '2072', DEBUT, FIN)

NOTE = ("Exercice retenu par le calcul : du 15/03/2025 au 31/12/2025. "
        "La déclaration enregistrée indique du 01/01/2025 au 31/12/2025.")

def test_la_note_de_l_exercice_est_affichee_et_ne_porte_jamais_no_print(ctx, monkeypatch):
    _releve_c15a(ctx.db, ctx.ident)
    original = route.cl.controler

    def avec_note(*a, **k):
        c = original(*a, **k)
        return dataclasses.replace(c, liasse=dataclasses.replace(c.liasse, notes=(NOTE,) + tuple(c.liasse.notes)))
    monkeypatch.setattr(route.cl, 'controler', avec_note)
    page = lire(ctx.client.get(url(ctx.ident)))
    balises = re.findall(r'<p\b[^>]*data-testid="controle-liasse-note"[^>]*>(.*?)</p>', page, re.S)
    assert NOTE in [re.sub(r'\s+', ' ', b).strip() for b in balises]
    for balise in re.findall(r'<p\b[^>]*data-testid="controle-liasse-note"[^>]*>', page):
        assert 'no-print' not in balise, balise
    assert not [g.name for g in GABARITS if 'no-print' in g.read_text(encoding='utf-8')]

def test_la_note_de_l_exercice_vient_de_l_adaptateur_avec_ses_quatre_dates():
    assert CL.NOTE_PERIODE_LMNP.format(debut_exercice='15/03/2025', fin_exercice='31/12/2025', debut_releve='01/01/2025',
                                       fin_releve='31/12/2025') == NOTE

LIBELLES_Q4 = (('2072-SD', 'R7', "Produits exceptionnels de la société", "libellé proposé par le logiciel, la notice n'en donne pas"),
               ('2072-A2', 'A', "Revenus bruts (quote-part)", "libellé proposé par le logiciel, la notice n'en donne pas"),
               ('2072-A2', 'B', "Frais et charges autres qu'intérêts d'emprunts (quote-part)",
                "libellé proposé par le logiciel, la notice n'en donne pas"),
               ('2072-A2', 'D', "Intérêts d'emprunt (quote-part)", "libellé proposé par le logiciel, la notice n'en donne pas"),
               ('2072-A2', 'E', "Revenu net ou déficit net (quote-part)", "libellé proposé par le logiciel, la notice n'en donne pas"),
               ('2072-A2', '23', "Rémunérations et avantages en nature attribués à l'associé", "libellé repris de la notice (notice p. 16)"),
               ('2072-A2', '24', "Intérêts des comptes courants perçus par l'associé", "libellé repris de la notice (notice p. 16)"))

@pytest.mark.parametrize('presentation', ['cerfa', 'cabinet'])
def test_les_libelles_valides_et_leur_reserve_sont_dans_les_deux_csv(presentation):
    c = livree(presentation)
    for formulaire, code, libelle, reserve in LIBELLES_Q4:
        r = c.rapprocher(formulaire, code, 'N')
        assert r.libelle_recu == libelle and r.reserve.endswith(reserve), (formulaire, code)
    for formulaire, code, libelle in (('2072-SD', 'R8', "Ligne R8 (selon la notice)"),
                                      ('2072-A2', '22', "Quote-part de la ligne R6 de la 2072-SD (case 22)")):
        r = c.rapprocher(formulaire, code, 'N')
        assert r.libelle_recu == libelle and r.reserve.endswith("libellé : proposition du logiciel"), (formulaire, code)

def test_la_grille_de_saisie_montre_le_libelle_valide_et_sa_reserve(ctx):
    commencer(ctx)
    page = lire(ctx.client.get(url_saisie(ctx.ident, '2072-SD')))
    ligne = re.search(r'<tr data-testid="controle-liasse-saisie-ligne" data-code="R7">(.*?)</tr>', page, re.S).group(1)
    ligne = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', ligne))
    assert "Produits exceptionnels de la société" in ligne and "libellé proposé par le logiciel, la notice n'en donne pas" in ligne

def _constantes(chemin, sans_raise=False):
    """Documentation retirée de la version publique."""
    arbre = ast.parse((APP / chemin).read_text(encoding='utf-8'))
    exclus = set()
    for n in ast.walk(arbre):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body \
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
            exclus.add(id(n.body[0].value))
        if sans_raise and isinstance(n, ast.Raise):
            exclus.update(id(m) for m in ast.walk(n))
    return [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in exclus]

def test_le_balayeur_des_textes_couvre_tous_les_gabarits_de_dec5_dont_la_saisie():
    noms = {g.name for g in GABARITS}
    assert {'controle_liasse.html', 'controle_liasse_saisie.html'} <= noms
    for gabarit in GABARITS:
        texte = gabarit.read_text(encoding='utf-8')
        nu = re.sub(r'\b(2072|2031|2033|2065|2042)\b', '', texte)
        assert not re.search(r'(?<![0-9])(19|20)[0-9]{2}(?![0-9])', nu), gabarit.name
        assert '.bat' not in texte.lower() and ANCIEN_NOM not in texte.lower() and 'base de preuve' not in texte.lower(), gabarit.name
        assert not any(jeton in texte for jeton in JETONS_INTERDITS), gabarit.name

ACCUSATIONS = re.compile(r"\b(erreur|erron\w*|faux|fausse\w*|incorrect\w*|inexact\w*|fautif\w*|fautive\w*|tromp\w*|mensong\w*|fraud\w*"
                         r"|falsifi\w*|anomalie\w*|irr[ée]guli\w*|à tort)\b", re.I)

def test_aucun_texte_d_ecart_n_accuse_la_liasse():
    assert ACCUSATIONS.search("une erreur de la liasse") and ACCUSATIONS.search("le relevé est faux")
    textes = _constantes('db/fiscal/liasse/controle_releve.py', sans_raise=True) + _constantes('routes/controle_liasse.py', True)
    assert any(t.startswith('à expliquer') for t in textes)
    adaptateur = _constantes('db/fiscal/controle_liasse.py', sans_raise=True)
    assert any(t.startswith('Contrôle impossible : la déclaration enregistrée') for t in adaptateur)
    textes += adaptateur
    textes += [re.sub(r'\{[^}]*\}|\{%.*?%\}', '', g.read_text(encoding='utf-8')) for g in GABARITS]

    trouves = [t for t in textes if ACCUSATIONS.search(t.replace("Corrigez les dates de l'exercice si elles sont fausses", ''))]
    assert trouves == []
