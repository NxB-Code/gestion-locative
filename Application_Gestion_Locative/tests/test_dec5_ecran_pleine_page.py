"""Documentation retirée de la version publique."""
import html
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from routes import controle_liasse as route
from tests.test_dec5_2072_base import DEBUT, FIN, _empreinte, _ouvrir, louee  # noqa: F401
from tests.test_dec5_ecran_saisie import action, champs, lire, url, url_saisie  # noqa: F401

APP = Path(__file__).resolve().parent.parent
PHRASE_CARTE = "Rien n'a été enregistré : cet écran s'utilise en pleine page. Refaites votre saisie ici."
FORMULAIRE_ANNULER = re.compile(r'<form method="post" action="([^"]*)"[^>]*data-testid="controle-liasse-annuler">')
BALISE_LIEN = re.compile(r'<a\b[^>]*>', re.S)
GABARITS_DEC5 = sorted((APP / 'templates').glob('controle_liasse*.html'))
MOTIF = "Pièce reçue en double, à ressaisir"

@pytest.fixture
def ctx(louee, app_test, monkeypatch):
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: '2026-11-02')
    db, ident = louee
    app_test.get(url(ident))
    return SimpleNamespace(client=app_test, db=db, ident=ident)

def journal_max(db):
    c = _ouvrir(db)
    try:
        return c.execute("SELECT COALESCE(MAX(id_action), 0) FROM journal_audit").fetchone()[0]
    finally:
        c.close()

def journal_depuis(db, borne):
    c = _ouvrir(db)
    try:
        return c.execute("SELECT COUNT(*) FROM journal_audit WHERE id_action > ?", (borne,)).fetchone()[0]
    finally:
        c.close()

def commencer(ctx):
    p = lire(ctx.client.get(url(ctx.ident)))
    assert ctx.client.post(action(p), data={**champs(p), 'presentation': 'cerfa'}).status_code == 302

LIEN_CARTE = re.compile(r'<a\b[^>]*data-testid="controle-liasse-carte-lien"[^>]*>')
EN_TETES_CADRE = {'Sec-Fetch-Dest': 'iframe', 'Referer': 'http://localhost/cartographie-patrimoine?carte_interne=1&origine=carte'}
EN_TETES_DOCUMENT = {'Sec-Fetch-Dest': 'document', 'Referer': 'http://localhost/cartographie-patrimoine?carte_interne=1&origine=carte'}

def lien_pleine_page(texte):
    """Documentation retirée de la version publique."""
    balise = LIEN_CARTE.search(texte)
    assert balise, "aucun lien « Ouvrir en pleine page » dans la page"
    href = re.search(r'\shref="([^"]*)"', balise.group(0))
    return html.unescape(href.group(1)), balise.group(0)

def verifier_page_courte(texte, phrase, adresse_attendue, chemin_seul=False):
    """Documentation retirée de la version publique."""
    assert phrase in texte and route.LIEN_PLEINE_PAGE in texte
    href, balise = lien_pleine_page(texte)
    assert 'target="_top"' in balise and 'carte_interne' not in href
    assert (href.split('?')[0] if chemin_seul else href) == adresse_attendue
    assert not [b for b in _balises_formulaire(texte) if 'controle-liasse' in b] and 'data-testid="controle-liasse"' not in texte

def _liens_vers_dec5(texte):
    """Documentation retirée de la version publique."""
    return [b for b in BALISE_LIEN.findall(texte) if 'controle_liasse.' in b or '/controle-liasse/' in b]

def test_verrou_tout_lien_vers_controle_liasse_porte_target_top_dans_tous_les_gabarits():
    vus = {}
    for gabarit in sorted((APP / 'templates').rglob('*.html')):
        for balise in _liens_vers_dec5(gabarit.read_text(encoding='utf-8')):
            vus.setdefault(gabarit.name, []).append(balise)
            assert 'target="_top"' in balise, (gabarit.name, balise[:120])

    assert {nom: len(b) for nom, b in vus.items()} == {'fiscal_2072.html': 1, 'comptabilite_declarations.html': 2}

def test_le_html_rendu_en_carte_de_l_ecran_de_la_2072_porte_target_top_sur_son_lien(ctx):
    texte = lire(ctx.client.get(f'/fiscal/2072/{ctx.ident}?annee=2025&carte_interne=1'))
    liens = _liens_vers_dec5(texte)
    assert len(liens) == 1 and 'target="_top"' in liens[0]
    assert f"/controle-liasse/{ctx.ident}/2072/2025-01-01/2025-12-31" in liens[0]

def test_voir_avec_carte_interne_repond_200_page_courte_sans_ecriture_et_sans_redirection(ctx):
    borne = journal_max(ctx.db)
    avant = _empreinte(ctx.db)
    reponse = ctx.client.get(url(ctx.ident) + '?carte_interne=1&autre=x')
    assert reponse.status_code == 200 and 'Location' not in reponse.headers
    verifier_page_courte(lire(reponse), route.PHRASE_PLEINE_PAGE, url(ctx.ident) + '?autre=x')
    seul = lire(ctx.client.get(url(ctx.ident) + '?carte_interne=1'))
    verifier_page_courte(seul, route.PHRASE_PLEINE_PAGE, url(ctx.ident))
    assert _empreinte(ctx.db) == avant and journal_depuis(ctx.db, borne) == 0
    assert lire(ctx.client.get(url(ctx.ident))).count('data-testid="controle-liasse"') == 1
    assert route.PHRASE_PLEINE_PAGE not in lire(ctx.client.get(url(ctx.ident)))

def test_saisie_avec_carte_interne_repond_200_page_courte_sans_ecriture(ctx):
    commencer(ctx)
    ctx.client.get(url(ctx.ident))
    borne, avant = journal_max(ctx.db), _empreinte(ctx.db)
    cible = url_saisie(ctx.ident, '2072-A1')
    reponse = ctx.client.get(cible + '?carte_interne=1&portee=BL')
    assert reponse.status_code == 200 and 'Location' not in reponse.headers
    verifier_page_courte(lire(reponse), route.PHRASE_PLEINE_PAGE, cible + '?portee=BL')
    assert lire(ctx.client.get(f"{cible}?portee=BL")).count('data-testid="controle-liasse-saisie"') == 1
    assert _empreinte(ctx.db) == avant and journal_depuis(ctx.db, borne) == 0

@pytest.mark.parametrize('ecran', ['voir', 'saisie'])
def test_b1_avec_les_en_tetes_d_un_cadre_et_follow_redirects_la_requete_finit_sur_la_page_sans_boucle(ctx, ecran):
    """Documentation retirée de la version publique."""
    commencer(ctx)
    ctx.client.get(url(ctx.ident))
    borne, avant = journal_max(ctx.db), _empreinte(ctx.db)
    base = url(ctx.ident) if ecran == 'voir' else url_saisie(ctx.ident, '2072-A1')
    direct = ctx.client.get(base + '?carte_interne=1', headers=EN_TETES_CADRE, follow_redirects=True)
    assert direct.status_code == 200 and len(direct.history) == 0
    verifier_page_courte(lire(direct), route.PHRASE_PLEINE_PAGE, base)
    sans = ctx.client.get(base, headers=EN_TETES_CADRE, follow_redirects=True)
    assert sans.status_code == 200 and len(sans.history) <= 1
    verifier_page_courte(lire(sans), route.PHRASE_PLEINE_PAGE, base, chemin_seul=True)
    assert _empreinte(ctx.db) == avant and journal_depuis(ctx.db, borne) == 0

@pytest.mark.parametrize('ecran', ['voir', 'saisie'])
def test_b1_un_document_avec_un_referer_de_carte_est_l_ecran_normal(ctx, ecran):
    """Documentation retirée de la version publique."""
    commencer(ctx)
    base = url(ctx.ident) if ecran == 'voir' else url_saisie(ctx.ident, '2072-A1')
    reponse = ctx.client.get(base, headers=EN_TETES_DOCUMENT, follow_redirects=True)
    texte = lire(reponse)
    assert reponse.status_code == 200 and len(reponse.history) == 0
    assert route.PHRASE_PLEINE_PAGE not in texte and 'controle-liasse-carte' not in texte
    assert ('data-testid="controle-liasse"' if ecran == 'voir' else 'data-testid="controle-liasse-saisie"') in texte

def test_une_cle_illisible_avec_carte_interne_repond_404_comme_sans_carte(ctx):
    assert ctx.client.get(f"/controle-liasse/{ctx.ident}/2072/2025-13-01/2025-12-31?carte_interne=1").status_code == 404
    assert ctx.client.get(f"/controle-liasse/INCONNUE/2072/{DEBUT}/{FIN}?carte_interne=1").status_code == 404

def _formulaire_creer(ctx):
    p = lire(ctx.client.get(url(ctx.ident)))
    return action(p), {**champs(p), 'presentation': 'cerfa'}

def _formulaire_enregistrer(ctx):
    commencer(ctx)
    p = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    return action(p), {**champs(p), f"{route.PREFIXE_CHAMP}1|N": '9600'}

def _formulaire_annuler(ctx):
    commencer(ctx)
    p = lire(ctx.client.get(url(ctx.ident)))
    return html.unescape(FORMULAIRE_ANNULER.search(p).group(1)), {**champs(p), 'motif': MOTIF}

@pytest.mark.parametrize('preparer', [_formulaire_creer, _formulaire_enregistrer, _formulaire_annuler],
                         ids=['creer', 'enregistrer', 'annuler'])
@pytest.mark.parametrize('mode', ['formulaire', 'requete'])
def test_un_post_avec_carte_interne_repond_200_page_courte_sans_rien_ecrire_et_sans_redirection(ctx, preparer, mode):
    """Documentation retirée de la version publique."""
    cible, donnees = preparer(ctx)
    ctx.client.get(url(ctx.ident))
    avant, borne = _empreinte(ctx.db), journal_max(ctx.db)
    if mode == 'formulaire':
        reponse = ctx.client.post(cible, data={**donnees, 'carte_interne': '1'}, follow_redirects=True)
    else:
        reponse = ctx.client.post(cible + ('&' if '?' in cible else '?') + 'carte_interne=1', data=donnees, follow_redirects=True)
    assert reponse.status_code == 200 and len(reponse.history) == 0
    texte = lire(reponse)
    verifier_page_courte(texte, PHRASE_CARTE, url(ctx.ident))
    bloc = re.search(r'data-testid="controle-liasse-carte">.*?</div>', texte, re.S).group(0)
    assert bloc.count('enregistr') == 1 and PHRASE_CARTE in bloc
    assert _empreinte(ctx.db) == avant
    assert journal_depuis(ctx.db, borne) == 0
    assert PHRASE_CARTE not in lire(ctx.client.get(url(ctx.ident)))

def test_le_meme_post_sans_carte_interne_ecrit_toujours(ctx):
    """Documentation retirée de la version publique."""
    cible, donnees = _formulaire_creer(ctx)
    borne = journal_max(ctx.db)
    assert ctx.client.post(cible, data=donnees).status_code == 302
    assert journal_depuis(ctx.db, borne) > 0

def test_un_post_avec_carte_interne_et_une_cle_illisible_repond_404(ctx):
    assert ctx.client.post(f"/controle-liasse/{ctx.ident}/2072/2025-13-01/2025-12-31/creer",
                           data={'presentation': 'cerfa', 'carte_interne': '1'}).status_code == 404

def _balises_formulaire(texte):
    return re.findall(r'<form\b[^>]*>', texte, re.S)

def test_verrou_aucune_action_de_formulaire_de_dec5_ne_porte_carte_interne(ctx):
    total = 0
    for gabarit in GABARITS_DEC5:
        for balise in _balises_formulaire(gabarit.read_text(encoding='utf-8')):
            total += 1
            assert 'carte_interne' not in balise, (gabarit.name, balise)
    assert total >= 3
    commencer(ctx)
    rendus = [lire(ctx.client.get(u)) for u in (url(ctx.ident), url_saisie(ctx.ident, '2072-A1', 'BL'))]
    actions = [a for texte in rendus for b in _balises_formulaire(texte) if 'data-testid="controle-liasse' in b
               for a in re.findall(r'\saction="([^"]*)"', b)]
    assert len(actions) >= 2 and not [a for a in actions if 'carte_interne' in a]

def test_verrou_6_56_aucun_formulaire_de_dec5_ne_porte_data_nav_formulaire(ctx):
    """Documentation retirée de la version publique."""
    total = 0
    for gabarit in GABARITS_DEC5:
        texte = gabarit.read_text(encoding='utf-8')
        assert 'data-nav-formulaire' not in texte, gabarit.name
        total += len(_balises_formulaire(texte))
    assert total >= 3
    commencer(ctx)
    for u in (url(ctx.ident), url_saisie(ctx.ident, '2072-A1', 'BL')):
        assert not [b for b in _balises_formulaire(lire(ctx.client.get(u))) if 'data-testid="controle-liasse' in b and 'data-nav-formulaire' in b]
