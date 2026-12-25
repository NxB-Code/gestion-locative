"""Documentation retirée de la version publique."""
import hashlib
import os
import time
from datetime import date
from pathlib import Path

import pytest

import db.core as db_core
import db.documents as docs
import pdf_service
from db.core import fetchall, fetchone, execute

UPLOAD_DIR_ORIGINE = db_core.UPLOAD_DIR

PDF_A = b'%PDF-1.4 contenu A fictif'
PDF_B = b'%PDF-1.4 contenu B fictif'
ERREUR_FICHIER = "document non rangé : à refaire"
ERREUR_BIEN = "document rangé, mais pas encore chez le bien : téléchargez-le de nouveau"
ERREUR_PERIODE = "période illisible"

@pytest.fixture
def cadre(db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    upload = tmp_path / 'uploads_test'
    upload.mkdir()
    monkeypatch.setattr(docs, 'UPLOAD_DIR', str(upload))
    execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'Société fictive')")
    execute("INSERT INTO biens (id_bien, id_societe, surface_m2) VALUES ('B1', 'S1', 50)")
    execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) "
            "VALUES ('L1', 'B1', 'Locataire Un')")
    execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) "
            "VALUES ('L2', NULL, 'Locataire Deux')")
    return upload

def _lignes():
    return fetchall("SELECT * FROM documents WHERE id_document LIKE 'docgen-%' ORDER BY id_document")

def _fichiers(racine):
    return [p for p in Path(racine).rglob('*') if p.is_file()]

def _liens(id_document):
    return [x['id_bien'] for x in fetchall(
        "SELECT id_bien FROM document_biens WHERE id_document = ? ORDER BY id_bien", (id_document,))]

def _ligne(id_document):
    return fetchone("SELECT * FROM documents WHERE id_document = ?", (id_document,))

def _pdf_horodate(seconde, corps=b'contenu fictif'):
    """Documentation retirée de la version publique."""
    horodatage = b"(D:203101010000%02d+01'00')" % seconde
    return (b'%PDF-1.4 ' + corps + b' /CreationDate ' + horodatage + b' /ModDate ' + horodatage
            + b' /ID \n[<%032x><%032x>]' % (seconde, seconde))

def _qr_fictif():
    qr = pdf_service.generer_qr_authenticite(
        {'type_doc': 'quittance', 'identifiant': 'Q-FICTIF', 'montant': 12345, 'locataire': 'Locataire Un'},
        'cle-fictive-de-test', 'http://localhost:5000')
    assert qr, 'prémisse : le QR est produit'
    return qr

def _html(montant, date_imprimee, qr):
    return ('<html><body><h1>Quittance de loyer</h1>'
            f'<p>Montant : {montant} EUR</p><p>Fait le {date_imprimee}</p>'
            f'<img src="data:image/png;base64,{qr}" width="100" height="100"></body></html>')

def _ranger(pdf, periode='2031-01', loc='L1', nature='quittance', nom='q.pdf'):
    return docs.enregistrer_document_genere(pdf, nature, loc, periode, nom)

def test_nominal(cadre):

    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'Quittance L1.pdf')
    assert r['nouveau'] is True and r['erreur'] is None
    assert r['id_document'] == 'docgen-quittance-L1-2026-T1-v001'
    lignes = _lignes()
    assert len(lignes) == 1
    l = lignes[0]
    assert l['type_document'] == 'Quittances de loyer'
    assert l['type_entite'] == 'locataire' and l['id_entite'] == 'L1'
    assert l['nom_affiche'] == 'Quittance de loyer — 1er trimestre 2026'
    assert l['annee_document'] == 2026
    assert l['hash_md5'] == hashlib.md5(PDF_A).hexdigest()
    liens = fetchall("SELECT id_bien FROM document_biens WHERE id_document = ?", (l['id_document'],))
    assert [x['id_bien'] for x in liens] == ['B1']
    fichiers = _fichiers(cadre)
    assert len(fichiers) == 1
    assert hashlib.md5(fichiers[0].read_bytes()).hexdigest() == hashlib.md5(PDF_A).hexdigest()
    assert Path(l['chemin_fichier_absolu']).resolve() == fichiers[0].resolve()
    assert r['chemin'] == l['chemin_fichier'] and '\\' not in r['chemin']

def test_jamais_le_vrai_dossier_uploads(cadre, tmp_path):

    docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    ligne = fetchone("SELECT chemin_fichier_absolu FROM documents WHERE id_document LIKE 'docgen-%'")
    chemin = Path(ligne['chemin_fichier_absolu']).resolve()
    assert chemin.is_relative_to(Path(tmp_path).resolve())
    assert not chemin.is_relative_to(Path(UPLOAD_DIR_ORIGINE).resolve())

def test_meme_contenu_une_seule_ligne(cadre):

    r1 = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    r2 = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r1['nouveau'] is True and r2['nouveau'] is False
    assert r2['id_document'] == r1['id_document'] and r2['erreur'] is None
    assert r2['chemin'] == r1['chemin']
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1

def test_contenu_different_nouvelle_ligne(cadre):

    r1 = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    r2 = docs.enregistrer_document_genere(PDF_B, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r1['id_document'] != r2['id_document'] and r2['nouveau'] is True
    assert len(_lignes()) == 2
    fichiers = _fichiers(cadre)
    assert len(fichiers) == 2 and len({f.name for f in fichiers}) == 2

def test_autre_nature_ou_autre_locataire_nouvelle_ligne(cadre):

    docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    r_nature = docs.enregistrer_document_genere(PDF_A + b' recu', 'recu', 'L1', '2026-T1', 'q.pdf')
    r_loc = docs.enregistrer_document_genere(PDF_A + b' L2', 'quittance', 'L2', '2026-T1', 'q.pdf')
    assert r_nature['nouveau'] is True and r_loc['nouveau'] is True
    assert len(_lignes()) == 3

def test_memes_octets_deja_ranges_ailleurs_refus_sans_ecriture(cadre):

    r1 = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    for nature, loc, nom in (('recu', 'L1', 'r.pdf'), ('quittance', 'L2', 'q2.pdf')):
        r = docs.enregistrer_document_genere(PDF_A, nature, loc, '2026-T1', nom)
        assert r['nouveau'] is False and r['id_document'] is None
        assert r['erreur'] and 'déjà rangé' in r['erreur'] and r1['id_document'] in r['erreur']
        assert ERREUR_FICHIER not in r['erreur']
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1

def test_document_archive_de_meme_empreinte_ne_bloque_pas(cadre):

    r1 = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    execute("UPDATE documents SET archive = 1 WHERE id_document = ?", (r1['id_document'],))
    r2 = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r2['nouveau'] is True and r2['erreur'] is None and r2['id_document'] != r1['id_document']
    assert len(_lignes()) == 2

def _chemin_attendu(racine, octets, nom='q'):
    return Path(racine) / 'documents_generes' / '2026' / f"{nom}-{hashlib.md5(octets).hexdigest()[:8]}.pdf"

def test_fichier_deja_present_jamais_retire_par_un_echec(cadre, monkeypatch):

    cible = _chemin_attendu(cadre, PDF_A)
    cible.parent.mkdir(parents=True)
    cible.write_bytes(PDF_A)

    def _echec(*a, **k):
        raise ValueError('ligne refusée simulée')
    monkeypatch.setattr(docs, 'ajouter_document_enrichi', _echec)
    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r['erreur'] == ERREUR_FICHIER and _lignes() == []
    assert cible.read_bytes() == PDF_A

def test_fichier_deja_present_identique_repris_sans_reecriture(cadre):

    cible = _chemin_attendu(cadre, PDF_A)
    cible.parent.mkdir(parents=True)
    cible.write_bytes(PDF_A)
    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r['nouveau'] is True and r['erreur'] is None
    assert Path(fetchone("SELECT chemin_fichier_absolu FROM documents WHERE id_document = ?",
                         (r['id_document'],))['chemin_fichier_absolu']).resolve() == cible.resolve()
    assert len(_fichiers(cadre)) == 1

def test_fichier_deja_present_different_refuse_sans_l_ecraser(cadre):

    cible = _chemin_attendu(cadre, PDF_A)
    cible.parent.mkdir(parents=True)
    cible.write_bytes(b'%PDF-1.4 autre contenu au meme nom')
    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r['erreur'] == ERREUR_FICHIER and _lignes() == []
    assert cible.read_bytes() == b'%PDF-1.4 autre contenu au meme nom'

@pytest.mark.parametrize('pdf, nature, loc', [
    (PDF_A, 'inconnue', 'L1'),
    (b'', 'quittance', 'L1'),
    (b'texte brut', 'quittance', 'L1'),
    ('%PDF-texte', 'quittance', 'L1'),
    (PDF_A, 'quittance', 'L999'),
])
def test_refus_sans_ecriture(cadre, pdf, nature, loc):

    r = docs.enregistrer_document_genere(pdf, nature, loc, '2026-T1', 'q.pdf')
    assert r['nouveau'] is False and r['erreur'] and r['id_document'] is None

    assert r['erreur'] != ERREUR_FICHIER
    assert _lignes() == [] and _fichiers(cadre) == []

def test_echec_fichier(cadre, monkeypatch):

    def _echec(*a, **k):
        raise OSError('disque plein simulé')
    monkeypatch.setattr(docs.os, 'makedirs', _echec)
    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r['erreur'] == ERREUR_FICHIER and r['nouveau'] is False
    assert _lignes() == []

def test_echec_ligne_retire_le_fichier(cadre, monkeypatch):

    def _echec(*a, **k):
        raise ValueError('ligne refusée simulée')
    monkeypatch.setattr(docs, 'ajouter_document_enrichi', _echec)
    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', '2026-T1', 'q.pdf')
    assert r['erreur'] == ERREUR_FICHIER and r['nouveau'] is False
    assert _lignes() == [] and _fichiers(cadre) == []

def test_locataire_sans_bien(cadre):

    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L2', '2026-T1', 'q.pdf')
    assert r['nouveau'] is True
    assert len(_lignes()) == 1
    assert fetchall("SELECT * FROM document_biens WHERE id_document = ?", (r['id_document'],)) == []

def test_annee_depuis_periode(cadre):

    annee_periode = date.today().year - 1
    r = docs.enregistrer_document_genere(PDF_A, 'quittance', 'L1', f'{annee_periode}-T4', 'q.pdf')
    assert r['chemin'].startswith(f'documents_generes/{annee_periode}/')
    assert fetchone("SELECT annee_document FROM documents WHERE id_document = ?",
                    (r['id_document'],))['annee_document'] == annee_periode
    r2 = docs.enregistrer_document_genere(PDF_B, 'quittance', 'L1', 'T1', 'q.pdf')
    assert r2['erreur'] == ERREUR_PERIODE and r2['id_document'] is None and r2['nouveau'] is False
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1

@pytest.mark.parametrize('nature, attendu', sorted(docs.NATURES_DOCUMENT_GENERE.items()))
def test_type_document_par_nature(cadre, nature, attendu):

    r = docs.enregistrer_document_genere(PDF_A, nature, 'L1', '2026-T1', 'q.pdf')
    ligne = fetchone("SELECT type_document FROM documents WHERE id_document = ?", (r['id_document'],))
    assert ligne['type_document'] == attendu

def test_quittance_libelle_canonique(cadre):

    assert docs.NATURES_DOCUMENT_GENERE['quittance'] == 'Quittances de loyer'
    assert 'Quittances de loyer' in docs.TYPES_DOCS_LOCATAIRE

@pytest.mark.parametrize('nature, titre', [
    ('quittance', 'Quittance de loyer'),
    ('recu', 'Reçu de paiement partiel'),
    ('avis', "Avis d'échéance"),
    ('revision', 'Lettre de révision'),
    ('relance', 'Relance'),
    ('restitution', 'Restitution du dépôt'),
])
def test_titre_au_singulier_par_nature(cadre, nature, titre):

    r = _ranger(PDF_A, nature=nature)
    assert _ligne(r['id_document'])['nom_affiche'] == f'{titre} — janvier 2031'

def test_vrai_moteur_meme_document_une_seule_fois(cadre):

    premier = pdf_service.html_vers_pdf(_html('100,00', '05/01/2031', _qr_fictif()))
    time.sleep(1.1)
    second = pdf_service.html_vers_pdf(_html('100,00', '05/01/2031', _qr_fictif()))
    assert premier != second, 'prémisse : les octets bruts de deux productions diffèrent'
    r1 = _ranger(premier)
    r2 = _ranger(second)
    assert r1['nouveau'] is True and r1['erreur'] is None
    assert r2['nouveau'] is False and r2['erreur'] is None
    assert r2['id_document'] == r1['id_document'] and r2['chemin'] == r1['chemin']
    lignes, fichiers = _lignes(), _fichiers(cadre)
    assert len(lignes) == 1 and len(fichiers) == 1

    assert fichiers[0].read_bytes() == premier
    assert lignes[0]['hash_md5'] == hashlib.md5(premier).hexdigest()

@pytest.mark.parametrize('montant, date_imprimee', [
    ('101,00', '05/01/2031'),
    ('100,00', '06/01/2031'),
])
def test_vrai_moteur_une_seule_difference_nouvelle_version(cadre, montant, date_imprimee):

    qr = _qr_fictif()
    premier = pdf_service.html_vers_pdf(_html('100,00', '05/01/2031', qr))
    r1 = _ranger(premier)
    second = pdf_service.html_vers_pdf(_html(montant, date_imprimee, qr))
    r2 = _ranger(second)
    assert r1['id_document'].endswith('-v001') and r2['id_document'].endswith('-v002')
    assert r2['nouveau'] is True and r2['erreur'] is None
    assert len(_lignes()) == 2 and len(_fichiers(cadre)) == 2
    assert (cadre / r1['chemin']).read_bytes() == premier
    assert 'version' not in _ligne(r1['id_document'])['nom_affiche']
    assert _ligne(r2['id_document'])['nom_affiche'] == (
        f"Quittance de loyer — janvier 2031 — version 2 du {date.today():%d/%m/%Y}")

def test_vrai_moteur_retour_au_contenu_d_avant(cadre):

    qr = _qr_fictif()
    html_a = _html('100,00', '05/01/2031', qr)
    a1 = pdf_service.html_vers_pdf(html_a)
    r1 = _ranger(a1)
    r2 = _ranger(pdf_service.html_vers_pdf(_html('101,00', '05/01/2031', qr)))
    time.sleep(1.1)
    a2 = pdf_service.html_vers_pdf(html_a)
    assert a1 != a2, 'prémisse : les octets bruts de A diffèrent entre les deux productions'
    r3 = _ranger(a2)
    assert [r['id_document'][-5:] for r in (r1, r2, r3)] == ['-v001', '-v002', '-v003']
    assert r3['nouveau'] is True and r3['erreur'] is None
    assert len(_lignes()) == 3 and len(_fichiers(cadre)) == 3

def test_fichier_disparu_donne_une_nouvelle_version(cadre):

    r1 = _ranger(_pdf_horodate(1))
    temoin = _ranger(_pdf_horodate(2))
    assert temoin['nouveau'] is False and temoin['id_document'] == r1['id_document'], 'prémisse : même contenu'
    os.remove(cadre / r1['chemin'])
    r2 = _ranger(_pdf_horodate(3))
    assert r2['nouveau'] is True and r2['erreur'] is None
    assert r2['id_document'].endswith('-v002')
    assert (cadre / r2['chemin']).read_bytes() == _pdf_horodate(3)

def test_memes_octets_fichier_disparu_reecrit_a_sa_place(cadre):

    r1 = _ranger(PDF_A)
    os.remove(cadre / r1['chemin'])
    r2 = _ranger(PDF_A)
    assert r2 == {'id_document': r1['id_document'], 'nouveau': False, 'chemin': r1['chemin'], 'erreur': None}
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1
    assert (cadre / r1['chemin']).read_bytes() == PDF_A

def test_memes_octets_fichier_disparu_reecriture_en_echec(cadre, monkeypatch):

    r1 = _ranger(PDF_A)
    os.remove(cadre / r1['chemin'])

    def _echec(*a, **k):
        raise OSError('remplacement refusé simulé')
    monkeypatch.setattr(docs.os, 'replace', _echec)
    r2 = _ranger(PDF_A)
    assert r2 == {'id_document': None, 'nouveau': False, 'chemin': None, 'erreur': ERREUR_FICHIER}
    assert len(_lignes()) == 1 and _fichiers(cadre) == []

def test_memes_octets_fichier_abime_jamais_ecrase(cadre):

    r1 = _ranger(PDF_A)
    (cadre / r1['chemin']).write_bytes(PDF_B)
    r2 = _ranger(PDF_A)
    assert r2['erreur'] == ERREUR_FICHIER and r2['nouveau'] is False
    assert (cadre / r1['chemin']).read_bytes() == PDF_B and len(_lignes()) == 1

def test_version_archivee_compte_dans_la_numerotation(cadre):

    r1 = _ranger(_pdf_horodate(1))
    execute("UPDATE documents SET archive = 1 WHERE id_document = ?", (r1['id_document'],))
    r2 = _ranger(_pdf_horodate(2))
    assert r2['nouveau'] is True and r2['erreur'] is None
    assert r2['id_document'] == 'docgen-quittance-L1-2031-01-v002'
    assert len(_lignes()) == 2

def test_series_distinctes_par_periode(cadre):

    ids = [_ranger(_pdf_horodate(1, corps), periode)['id_document']
           for periode, corps in (('2031', b'annee'), ('2031-01', b'mois'), ('2031-T1', b'trimestre'))]
    assert ids == ['docgen-quittance-L1-2031-v001', 'docgen-quittance-L1-2031-01-v001',
                   'docgen-quittance-L1-2031-T1-v001']

def test_serie_cherchee_par_debut_exact(cadre):

    for loc in ('LX1', 'L_1', 'L1-2031-v5'):
        execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) "
                "VALUES (?, 'B1', 'Locataire fictif')", (loc,))
    assert _ranger(_pdf_horodate(1, b'LX1'), '2031', 'LX1')['id_document'] == 'docgen-quittance-LX1-2031-v001'
    assert _ranger(_pdf_horodate(1, b'L_1'), '2031', 'L_1')['id_document'] == 'docgen-quittance-L_1-2031-v001'
    assert _ranger(_pdf_horodate(1, b'L1-v5'), '2031', 'L1-2031-v5')['id_document'] == (
        'docgen-quittance-L1-2031-v5-2031-v001')
    assert _ranger(_pdf_horodate(1, b'L1'), '2031', 'L1')['id_document'] == 'docgen-quittance-L1-2031-v001'

@pytest.mark.parametrize('periode, en_lettres', [
    ('2031', 'année 2031'),
    ('2031-01', 'janvier 2031'),
    ('2031-12', 'décembre 2031'),
    ('2031-T1', '1er trimestre 2031'),
    ('2031-T2', '2e trimestre 2031'),
    ('2031-03-05', '05/03/2031'),
    ('2000-01', 'janvier 2000'),
    ('2100-T4', '4e trimestre 2100'),
])
def test_periode_valide(cadre, periode, en_lettres):

    r = _ranger(PDF_A, periode)
    assert r['erreur'] is None and r['nouveau'] is True
    ligne = _ligne(r['id_document'])
    assert ligne['nom_affiche'] == f'Quittance de loyer — {en_lettres}'
    assert ligne['annee_document'] == int(periode[:4])
    assert r['chemin'].startswith(f'documents_generes/{periode[:4]}/')

@pytest.mark.parametrize('periode', [
    'T1', '2031-13', '2031-00', '2031-T5', '2031-1', '2031-02-30', ' 2031', '2031\n', '', None, '../2031',
    '0226-T1', '0000', '1999-12', '1999', '2101-01-01',
])
def test_periode_illisible_rien_d_ecrit(cadre, periode):

    r = _ranger(PDF_A, periode)
    assert r == {'id_document': None, 'nouveau': False, 'chemin': None, 'erreur': ERREUR_PERIODE}
    assert _lignes() == [] and _fichiers(cadre) == []

def _lien_en_echec(*a, **k):
    raise ValueError('lien refusé simulé')

@pytest.mark.parametrize('redemande', [_pdf_horodate(1), _pdf_horodate(2)], ids=['memes-octets', 'meme-contenu'])
def test_lien_au_bien_en_echec_puis_repose(cadre, monkeypatch, redemande):

    pose = docs.lier_document_a_bien
    monkeypatch.setattr(docs, 'lier_document_a_bien', _lien_en_echec)
    r1 = _ranger(_pdf_horodate(1))
    assert r1['erreur'] == ERREUR_BIEN and r1['nouveau'] is True
    assert r1['id_document'] == 'docgen-quittance-L1-2031-01-v001'
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1
    assert (cadre / r1['chemin']).read_bytes() == _pdf_horodate(1)
    assert _liens(r1['id_document']) == []
    encore = _ranger(redemande)
    assert encore['erreur'] == ERREUR_BIEN and encore['nouveau'] is False
    assert encore['id_document'] == r1['id_document']
    monkeypatch.setattr(docs, 'lier_document_a_bien', pose)
    r2 = _ranger(redemande)
    assert r2['erreur'] is None and r2['nouveau'] is False and r2['id_document'] == r1['id_document']
    assert _liens(r1['id_document']) == ['B1']
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1

@pytest.mark.parametrize('redemande', [_pdf_horodate(1), _pdf_horodate(2)], ids=['memes-octets', 'meme-contenu'])
def test_lien_existant_respecte(cadre, redemande):

    r1 = _ranger(_pdf_horodate(1))
    execute("INSERT INTO biens (id_bien, id_societe, surface_m2) VALUES ('B2', 'S1', 30)")
    execute("UPDATE locataires SET id_bien_affecte = 'B2' WHERE id_locataire = 'L1'")
    r2 = _ranger(redemande)
    assert r2['erreur'] is None and r2['id_document'] == r1['id_document']
    assert _liens(r1['id_document']) == ['B1']

def test_ecriture_interrompue_sans_reste(cadre, monkeypatch):

    def _echec(*a, **k):
        raise OSError('remplacement refusé simulé')
    monkeypatch.setattr(docs.os, 'replace', _echec)
    r = _ranger(PDF_A)
    assert r['erreur'] == ERREUR_FICHIER and r['nouveau'] is False
    assert _lignes() == [] and _fichiers(cadre) == []

def test_relecture_en_echec_garde_le_fichier(cadre, monkeypatch):

    def _illisible(*a, **k):
        raise RuntimeError('relecture impossible simulée')

    def _echec(*a, **k):
        monkeypatch.setattr(docs, 'fetchone', _illisible)
        raise ValueError('ligne refusée simulée')
    monkeypatch.setattr(docs, 'ajouter_document_enrichi', _echec)
    r = _ranger(PDF_A)
    assert r['erreur'] == ERREUR_FICHIER and r['nouveau'] is False
    fichiers = _fichiers(cadre)
    assert len(fichiers) == 1 and fichiers[0].read_bytes() == PDF_A

def test_ligne_d_un_autre_appel_n_est_pas_la_notre(cadre, monkeypatch):

    def _pris_par_un_autre(*a, **k):
        execute("INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, hash_md5) "
                "VALUES (?, 'locataire', 'L1', 'Quittances de loyer', 'autre.pdf', 'empreinte-d-un-autre')",
                (k['id_document'],))
        raise ValueError('numéro déjà pris simulé')
    monkeypatch.setattr(docs, 'ajouter_document_enrichi', _pris_par_un_autre)
    r = _ranger(PDF_A)
    assert r == {'id_document': None, 'nouveau': False, 'chemin': None, 'erreur': ERREUR_FICHIER}
    assert len(_lignes()) == 1 and _fichiers(cadre) == []

    assert (_lignes()[0]['hash_md5'], _lignes()[0]['nom_fichier']) == ('empreinte-d-un-autre', 'autre.pdf')

@pytest.mark.parametrize('nom', ['x' * 300 + '.pdf', '..\\..\\x.pdf', '../../x.pdf'],
                         ids=['long', 'remontee-windows', 'remontee'])
def test_chemin_borne_et_confine(cadre, nom):

    r = _ranger(PDF_A, '2031', nom=nom)
    assert r['erreur'] is None and r['nouveau'] is True
    fichiers = _fichiers(cadre)
    assert len(fichiers) == 1
    assert fichiers[0].parent.resolve() == (cadre / 'documents_generes' / '2031').resolve()
    assert len(fichiers[0].name) <= 80 + len('-12345678.pdf')

def test_toutes_les_natures_au_catalogue():

    _, catalogue = docs.TOUS_TYPES_DOCS['locataire']
    assert set(docs.NATURES_DOCUMENT_GENERE.values()) <= set(catalogue)
    assert set(docs.TYPES_DOCS_LOCATAIRE) <= set(catalogue)
    assert len(catalogue) == len(set(catalogue)) and catalogue[-1] == 'Autre'
    assert docs.TYPES_DOCS_LOCATAIRE[-1] == 'Autre'

@pytest.mark.parametrize('lu, classe', [
    ('Lettre', 'Autre'),
    ('révision', 'Budget prévisionnel copropriété'),
    ('avis', 'Avis de situation SIRENE'),
    ('Reçu fiscal', 'Autre'),
    ('Relance facture', 'Autre'),
    ('dépôt', 'Autre'),
])
def test_classement_automatique_des_pieces_inchange(lu, classe):

    from services.ia.gemma_import_client import _canoniser_type_retourne
    assert _canoniser_type_retourne(lu) == classe
