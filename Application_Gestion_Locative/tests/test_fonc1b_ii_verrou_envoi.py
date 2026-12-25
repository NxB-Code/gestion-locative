"""Documentation retirée de la version publique."""
import os
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
IGNORES = {'tests', 'données', 'donnees', 'data', 'uploads', 'static', '.venv', 'venv', '__pycache__', 'node_modules',
           '.git', '.claude'}

APPELS = re.compile(r'\bSMTP(?:_SSL)?\s*\(|\.sendmail\s*\(|\.send_message\s*\(|\.starttls\s*\(')
BIBLIOTHEQUES = re.compile(r'\b(?:smtplib|aiosmtplib|yagmail|flask_mail|sendgrid|mailgun|imaplib|win32com|'
                           r'exchangelib|O365|resend|postmark|mailjet)\b|mailto:|os\.startfile', re.IGNORECASE)

FONCTIONS_GARDEES = {
    'helpers.py': {'envoyer_quittance_email'},
    'routes/locatif/avis.py': {'envoyer_avis_email'},
    'routes/locatif/contentieux.py': {'alertes_bail_email'},
    'routes/locatif/relances.py': {'relance_email'},
    'scripts/rappel_quotidien.py': {'envoyer_rappel'},
}

MENTIONS_JUSTIFIEES = {

    'routes/flux.py': 'import smtplib seul : les envois de quittance passent par helpers.envoyer_quittance_email',

    'Verifications/exp_sortie_isolation.py': "sonde d'isolation : la connexion est tentée sous un crochet d'audit "
                                             "(sys.addaudithook) qui la refuse ; ce n'est pas un envoi",

    'Verifications/verify_Mission_R07_Chaine_Encaissement_Quittance.py':
        "script de vérification : smtplib.SMTP est remplacé par un simulacre (patch), aucune connexion",
}

APPELS_JUSTIFIES = {'Verifications/exp_sortie_isolation.py'}

def _fichiers_py(racine=RACINE):
    for dossier, sous, fichiers in os.walk(racine):
        sous[:] = [d for d in sous if d not in IGNORES]
        for nom in fichiers:
            if nom.endswith('.py'):
                chemin = Path(dossier) / nom
                yield chemin.relative_to(racine).as_posix(), chemin

def _fonction_englobante(lignes, indice):
    """Documentation retirée de la version publique."""
    indentation = len(lignes[indice]) - len(lignes[indice].lstrip())
    for i in range(indice, -1, -1):
        m = re.match(r'(\s*)(?:async\s+)?def\s+(\w+)', lignes[i])
        if m and len(m.group(1)) < indentation:
            return m.group(2), i
    return None, -1

def _balayer(texte):
    """Documentation retirée de la version publique."""
    lignes = texte.splitlines()
    appels = []
    for n, ligne in enumerate(lignes):
        if APPELS.search(ligne) and not ligne.lstrip().startswith('#'):
            nom, _debut = _fonction_englobante(lignes, n)
            appels.append((n + 1, nom))
    mentions = [n + 1 for n, ligne in enumerate(lignes) if BIBLIOTHEQUES.search(ligne)]
    return appels, mentions

def _lire(relatif):
    return (RACINE / relatif).read_text(encoding='utf-8', errors='replace')

def _tous():
    return {relatif: chemin.read_text(encoding='utf-8', errors='replace') for relatif, chemin in _fichiers_py()}

def test_temoin_le_balayage_voit_un_site_non_liste():
    appels, mentions = _balayer("import smtplib\n\ndef ailleurs():\n    with smtplib.SMTP('h', 25) as s:\n"
                                "        s.sendmail('a', 'b', 'c')\n")
    assert [nom for _n, nom in appels] == ['ailleurs', 'ailleurs'] and mentions

def test_temoin_le_balayage_voit_une_autre_bibliotheque():
    assert _balayer("import yagmail\n")[1] == [1]
    assert _balayer("os.startfile('mailto:x@example.test')\n")[1] == [1]

def test_temoin_le_balayage_trouve_chacun_des_5_sites_listes():
    for relatif, fonctions in FONCTIONS_GARDEES.items():
        appels, _mentions = _balayer(_lire(relatif))
        assert appels, relatif
        assert {nom for _n, nom in appels} == fonctions, (relatif, appels)

def test_aucun_appel_d_envoi_hors_des_fonctions_gardees():
    hors_liste = []
    for relatif, texte in _tous().items():
        if relatif in APPELS_JUSTIFIES:
            continue
        appels, _ = _balayer(texte)
        for n, nom in appels:
            if nom not in FONCTIONS_GARDEES.get(relatif, set()):
                hors_liste.append((relatif, n, nom))
    assert hors_liste == [], f"voie d'envoi non listée : {hors_liste}"

def test_aucune_bibliotheque_d_envoi_hors_des_fichiers_listes():
    autorises = set(FONCTIONS_GARDEES) | set(MENTIONS_JUSTIFIEES)
    inconnus = []
    for relatif, texte in _tous().items():
        _appels, mentions = _balayer(texte)
        if mentions and relatif not in autorises:
            inconnus.append((relatif, mentions[:3]))
    assert inconnus == [], f"bibliothèque d'envoi dans un fichier non listé : {inconnus}"

def test_les_mentions_justifiees_n_ont_aucun_appel_d_envoi_reel():
    appels_flux, _ = _balayer(_lire('routes/flux.py'))
    assert appels_flux == []
    texte = _lire('Verifications/exp_sortie_isolation.py')
    assert 'sys.addaudithook' in texte and "'smtplib.connect'" in texte
    assert "patch('smtplib.SMTP')" in _lire('Verifications/verify_Mission_R07_Chaine_Encaissement_Quittance.py')
    assert set(APPELS_JUSTIFIES) <= set(MENTIONS_JUSTIFIEES)

def test_chaque_fonction_gardee_lit_les_reglages_par_le_point_unique_et_teste_l_hote_avant_l_envoi():
    for relatif, fonctions in FONCTIONS_GARDEES.items():
        lignes = _lire(relatif).splitlines()
        appels, _ = _balayer('\n'.join(lignes))
        for n, nom in appels:
            assert nom in fonctions
            _nom, debut = _fonction_englobante(lignes, n - 1)
            avant_l_appel = '\n'.join(lignes[debut:n - 1])
            assert 'get_parametres_smtp(' in avant_l_appel, (relatif, nom)
            assert re.search(r"smtp(?:\.get\(|\[)\s*'smtp_host'", avant_l_appel), (relatif, nom)

def test_aucun_site_ne_lit_les_reglages_d_envoi_en_direct():
    """Documentation retirée de la version publique."""
    en_direct = re.compile(r"get_parametre\(\s*['\"](?:smtp_host|smtp_user|smtp_mdp|smtp_password|smtp_from)['\"]")
    fautifs = [relatif for relatif, texte in _tous().items()
               if en_direct.search(texte) and relatif != 'db/operations.py']
    assert fautifs == [], fautifs

def test_la_lecture_brute_est_reservee_a_l_ecran_parametres():
    """Documentation retirée de la version publique."""
    appelants = sorted(relatif for relatif, texte in _tous().items()
                       if 'get_parametres_smtp_bruts' in texte)
    assert appelants == ['db/operations.py', 'routes/parametres.py'], appelants
