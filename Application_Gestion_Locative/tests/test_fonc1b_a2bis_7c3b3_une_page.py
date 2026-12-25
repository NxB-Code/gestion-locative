"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from io import BytesIO

import pytest

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels

SOC = "soc_7c3b3"
SOC_T = "soc_7c3b4t"
LOYER, CHARGES = 60000, 4631
TOTAL = LOYER + CHARGES
REMISE = 101
IDENTIFIANT_FISCAL = "ID-FICTIF-0001"
NUMERO_LOT = "Bâtiment B, escalier 3, deuxième étage, porte gauche, lot 214"
LIBELLE_PROVISIONS = "Provisions sur charges collectives (chauffage, eau froide, ascenseur, entretien des parties communes)"
TEXTE_SCAN = "Scannez pour consulter les informations de ce document."
IMAGE_QR = "data:image/png;base64,"
SIEGE_TYPIQUE = "12 avenue de l'Exemple, 99100 Ville-Exemple"
ADRESSE_TYPIQUE = "21 rue de l'Exemple, 99100 Ville-E"
NOM_TYPIQUE = "Locataire Exemple Prénom"

BAUX = {"habitation": ("Appartement", None), "commercial": ("Local commercial", "para_hotellerie")}

DOCUMENTS = ("quittance_mensuelle", "recu_mensuel", "quittance_trimestrielle", "recu_trimestriel")

MARQUEUR_CHARGES = '<tr class="rubrique"><td>Charges</td>'
LIGNES_TVA_FACTICES = ('<tr><td>Loyer HT (ligne factice du test)</td><td class="montant">1 800,00 €</td></tr>'
                       '<tr><td>TVA 10 % (ligne factice du test)</td><td class="montant">180,00 €</td></tr>')

def _loc(bail, doc, typique=False):
    """Documentation retirée de la version publique."""
    return f"loc_7c3b{'4t' if typique else '3'}_{bail}_{'r' if doc.startswith('recu') else 'q'}"

def _url(doc, bail, pdf, typique=False):
    loc = _loc(bail, doc, typique)
    suite = "/pdf" if pdf else ""
    if doc == "quittance_mensuelle":
        return f"/quittances/Q-2026-01-{loc}{suite}"
    if doc == "recu_mensuel":
        return f"/quittances/Q-2026-04-{loc}{suite}"
    trimestre = 1 if doc == "quittance_trimestrielle" else 2
    return f"/quittances/trimestrielle/{loc}{suite}?annee=2026&trimestre={trimestre}"

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    return html_lib.unescape(texte).strip().replace("\xa0", " ")

def _sans_blancs(texte):
    return re.sub(r"[\s  ]+", "", texte)

@pytest.fixture
def moteur_pdf(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    if not pdf_service.get_pdf_engine():
        pytest.skip("moteur PDF du logiciel absent : nombre de pages non mesurable")
    prises = []
    reel = pdf_service.html_vers_pdf

    def espion(html):
        prises.append(html)
        return reel(html)
    monkeypatch.setattr(pdf_service, "html_vers_pdf", espion)
    return prises

@pytest.fixture
def moteur_pdf_reserve_tva(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    if not pdf_service.get_pdf_engine():
        pytest.skip("moteur PDF du logiciel absent : nombre de pages non mesurable")
    prises, insertions = [], []
    reel = pdf_service.html_vers_pdf

    def espion(html):
        if html.count(MARQUEUR_CHARGES) == 1:
            html = html.replace(MARQUEUR_CHARGES, LIGNES_TVA_FACTICES + MARQUEUR_CHARGES)
            insertions.append(1)
        prises.append(html)
        return reel(html)
    monkeypatch.setattr(pdf_service, "html_vers_pdf", espion)
    return prises, insertions

def _pdf(client, moteur_pdf, url):
    """Documentation retirée de la version publique."""
    avant = len(moteur_pdf)
    r = client.get(url)
    assert r.status_code == 200 and r.mimetype == "application/pdf", (url, r.status_code)
    assert len(moteur_pdf) == avant + 1
    return r.get_data(), moteur_pdf[-1]

def _apercu(client, url):
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code)
    return r.get_data(as_text=True)

def _lecteur(octets):
    pypdf = pytest.importorskip("pypdf")
    return pypdf.PdfReader(BytesIO(octets))

def _pages(octets):
    return len(_lecteur(octets).pages)

def _cocher(valeur, soc=SOC):
    from database import set_parametre
    set_parametre('quittance_qr', valeur, soc)

def _semer_societe(conn, soc, nom, typique):
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)", (soc, nom))
    siege = SIEGE_TYPIQUE if typique else "12 avenue de l'Exemple, Résidence Fictive, bâtiment A, 99100 Ville-Exemple"
    conn.execute("UPDATE societes SET forme_juridique='SCI', capital_social=150000, assujetti_tva=1, adresse_siege=?, "
                 "rcs='ID-FICTIF-0002', greffe='Ville-Exemple', representant_legal='Prénom Nom Exemple' WHERE id_societe=?",
                 (siege, soc))
    prefixe = "loc_7c3b4t" if typique else "loc_7c3b3"
    for bail, (type_lot, activite) in BAUX.items():
        for genre in ("q", "r"):
            loc = f"{prefixe}_{bail}_{genre}"
            conn.execute(
                "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, numero_lot, "
                "identifiant_fiscal_local, type_activite_lmnp, taux_tva, archive) VALUES (?, ?, ?, 40.0, ?, ?, ?, ?, ?, 0)",
                (f"bien_{loc}", soc, ADRESSE_TYPIQUE if typique else "148 boulevard de l'Exemple, bâtiment B, 99100 Ville-Exemple",
                 type_lot, "12" if typique else NUMERO_LOT, "" if typique else IDENTIFIANT_FISCAL, activite or "",
                 10 if activite else 0))
            conn.execute(
                "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture, email_contact, consentement_email, "
                "libelle_provisions) VALUES (?, ?, ?, '2024-01-01', 'Actif', ?, ?, 0, 'exemple@example.test', 1, ?)",
                (loc, NOM_TYPIQUE if typique else "Locataire Exemple Prénom Composé Très Long Nom de Famille Double",
                 f"bien_{loc}", LOYER, CHARGES, None if typique else LIBELLE_PROVISIONS))
            if not typique:
                conn.execute(
                    "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
                    "statut, date_reg) VALUES (?, 2025, ?, 100000, 112345, 12345, 'A régulariser', '2026-02-01')",
                    (f"reg_{loc}", loc))

@pytest.fixture
def semis(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _semer_societe(conn, SOC, "SCI Exemple Patrimoine Immobilier Familial de la Vallée", False)
    _semer_societe(conn, SOC_T, "SCI Exemple Patrimoine", True)
    conn.commit()
    conn.close()
    mois_tous = ("2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06")
    for mois in mois_tous:
        generer_flux_mensuels(mois)
    locs = [f"{p}_{b}_{g}" for p in ("loc_7c3b3", "loc_7c3b4t") for b in BAUX for g in ("q", "r")]
    for mois in mois_tous[:3]:
        for loc in locs:
            ajouter_paiement_detail(f"Q-{mois}-{loc}", f"{mois}-15", TOTAL, "Virement", "REF-7C3B3", "",
                                    autoriser_trop_percu=True, autoriser_date_future=True)
    for loc in locs:
        if loc.endswith("_r"):
            ajouter_paiement_detail(f"Q-2026-04-{loc}", "2026-04-15", TOTAL // 2, "Virement", "REF-7C3B3", "",
                                    autoriser_trop_percu=True, autoriser_date_future=True)
    conn = sqlite3.connect(db_test)
    for loc in locs:
        if loc.startswith("loc_7c3b3"):
            for mois in mois_tous:
                conn.execute("UPDATE flux_financiers SET remise_base=?, remise_taxe=0, date_remise=? "
                             "WHERE id_locataire=? AND mois_facturation=?", (REMISE, f"{mois}-02", loc, mois))
    conn.commit()
    conn.close()
    return db_test

def _verifier_charge(texte, doc, bail, qr, cas):
    """Documentation retirée de la version publique."""
    assert "Capital social" in texte, cas
    assert f"Identifiant fiscal du local : {IDENTIFIANT_FISCAL}" in texte, cas
    designation = "Appartement" if bail == "habitation" else "Local commercial"
    assert f"{designation} — {NUMERO_LOT}" in texte, cas
    assert LIBELLE_PROVISIONS in texte, cas
    assert "Remise accordée le" in texte, cas

    if bail == "commercial":
        assert "TVA" not in texte, cas
        assert "Ce document ne vaut pas facture." in texte, cas
    else:
        assert "TVA 10%" not in texte, cas

    assert texte.startswith("Recu" if doc.startswith("recu") else "Quittance"), (cas, texte[:40])
    assert (TEXTE_SCAN in texte) is qr, cas

    assert "123,45" not in texte, cas
    assert "gularisation" not in texte, cas

@pytest.mark.parametrize("bail", list(BAUX))
@pytest.mark.parametrize("qr", [False, True], ids=["qr_decoche", "qr_coche"])
@pytest.mark.parametrize("doc", DOCUMENTS)
def test_pdf_rendu_tient_sur_une_page_cas_charge(app_test, moteur_pdf, semis, doc, qr, bail):

    _cocher('1' if qr else '0')
    cas = f"{doc}/{'qr_coche' if qr else 'qr_decoche'}/{bail}"
    octets, html = _pdf(app_test, moteur_pdf, _url(doc, bail, True))
    _verifier_charge(_texte(html), doc, bail, qr, cas)
    assert html.count(IMAGE_QR) == (1 if qr else 0), cas
    pages = _pages(octets)
    assert pages == 1, f"{cas} : {pages} pages au lieu d'une"

@pytest.mark.parametrize("bail", list(BAUX))
@pytest.mark.parametrize("doc", DOCUMENTS)
def test_pdf_rendu_tient_sur_une_page_cas_typique(app_test, moteur_pdf, semis, doc, bail):

    _cocher('0', SOC_T)
    cas = f"{doc}/typique/{bail}"
    octets, html = _pdf(app_test, moteur_pdf, _url(doc, bail, True, typique=True))
    texte = _texte(html)
    designation = "Appartement" if bail == "habitation" else "Local commercial"
    assert f"Siège social : {SIEGE_TYPIQUE}" in texte, cas
    assert ADRESSE_TYPIQUE in texte and NOM_TYPIQUE in texte, cas
    assert f"{designation} n° 12" in texte, cas
    assert "Remise accordée" not in texte and "Identifiant fiscal du local" not in texte, cas
    assert TEXTE_SCAN not in texte, cas
    pages = _pages(octets)
    assert pages == 1, f"{cas} : {pages} pages au lieu d'une"

@pytest.mark.parametrize("qr", [False, True], ids=["qr_decoche", "qr_coche"])
@pytest.mark.parametrize("doc", ("quittance_trimestrielle", "recu_trimestriel"))
def test_reserve_tva_trimestrielle_commerciale_deux_lignes_tiennent_sur_une_page(app_test, moteur_pdf_reserve_tva, semis, doc, qr):

    prises, insertions = moteur_pdf_reserve_tva
    _cocher('1' if qr else '0')
    cas = f"{doc}/{'qr_coche' if qr else 'qr_decoche'}/commercial + 2 lignes de TVA"
    octets, html = _pdf(app_test, prises, _url(doc, "commercial", True))
    assert insertions == [1], f"{cas} : les deux lignes factices n'ont pas été insérées"
    assert "TVA 10 % (ligne factice du test)" in html and "Local commercial — " in html, cas
    _verifier_charge(_texte(html).replace("TVA 10 % (ligne factice du test)", ""), doc, "commercial", qr, cas)
    pages = _pages(octets)
    assert pages == 1, f"{cas} : {pages} pages au lieu d'une"

@pytest.mark.parametrize("doc", ("quittance_mensuelle", "quittance_trimestrielle"))
def test_temoin_un_libelle_demesure_fait_deborder_sur_plusieurs_pages(app_test, moteur_pdf, semis, doc):

    _cocher('1')
    loc = _loc("habitation", doc)
    conn = sqlite3.connect(semis)
    conn.execute("UPDATE locataires SET libelle_provisions=? WHERE id_locataire=?",
                 ("Provision pour charges collectives détaillées par poste. " * 60, loc))
    conn.commit()
    conn.close()
    octets, _html = _pdf(app_test, moteur_pdf, _url(doc, "habitation", True))
    pages = _pages(octets)
    assert pages > 1, f"{doc} : {pages} page(s), le libellé démesuré aurait dû déborder"

@pytest.mark.parametrize("doc", DOCUMENTS)
def test_bilan_jamais_coupe_entre_deux_pages_meme_en_debordement(app_test, moteur_pdf, semis, doc):

    _cocher('1')
    loc = _loc("habitation", doc)
    total = "645,30" if doc.endswith("mensuelle") or doc == "recu_mensuel" else "1935,90"
    phrase = "Provision pour charges collectives détaillées par poste. " * 90
    pages_du_bilan = []
    for longueur in LONGUEURS_LIBELLE_BALAYEES:
        conn = sqlite3.connect(semis)
        conn.execute("UPDATE locataires SET libelle_provisions=? WHERE id_locataire=?", (phrase[:longueur], loc))
        conn.commit()
        conn.close()
        octets, _html = _pdf(app_test, moteur_pdf, _url(doc, "habitation", True))
        textes = [_sans_blancs(p.extract_text() or "") for p in _lecteur(octets).pages]
        avec_entete = [n for n, t in enumerate(textes) if "Soldeantérieur" in t]
        avec_net = [n for n, t in enumerate(textes) if "Netàpayer" in t]
        avec_total = [n for n, t in enumerate(textes) if total in t]
        assert len(avec_entete) == 1, (doc, longueur, avec_entete)
        assert avec_net == avec_entete and avec_total == avec_entete, (
            f"{doc} longueur {longueur} : bilan coupé : en-tête page(s) {avec_entete}, « Net à payer » page(s) {avec_net}, "
            f"total {total} page(s) {avec_total}")
        pages_du_bilan.append(avec_entete[0])
    assert max(pages_du_bilan) >= 1, f"{doc} : le balayage n'a jamais poussé le bilan sur la page 2 : {pages_du_bilan}"

LONGUEURS_LIBELLE_BALAYEES = tuple(range(1500, 4001, 100))

BORD_DROIT_CADRE_MM = 16 + 178
MARGE_DANS_LE_CADRE_MM = 1.0
TOLERANCE_MM = 0.2

ECARTS_BILAN_TETE = {"quittance_mensuelle": (10.77, 10.61), "quittance_trimestrielle": (10.76, 10.62)}

def _lignes_pdf(octets):
    """Documentation retirée de la version publique."""
    page = _lecteur(octets).pages[0]
    haut = float(page.mediabox.height)
    vus = []

    def visiteur(texte, cm, tm, fd, fs):
        t = texte.strip()
        if t:
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            police = ((fd or {}).get("/BaseFont") or "/Helvetica").lstrip("/")
            vus.append((round((haut - y) * 25.4 / 72, 2), round(x * 25.4 / 72, 2), float(fs), police, t))
    page.extract_text(visitor_text=visiteur)
    return sorted(vus)

MM = 25.4 / 72
CAPITALES_HELVETICA = 0.718
AIR_BILAN_MM = 1.5
GAUCHE_CADRE_MM = 16
TOL_DESSIN_MM = 0.05

def _dessin_pdf(octets):
    """Documentation retirée de la version publique."""
    from pypdf.generic import ContentStream
    lecteur = _lecteur(octets)
    page = lecteur.pages[0]
    haut = float(page.mediabox.height)
    ctm, pile = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), []
    segments, carres, traits, rects = [], [], [], []
    courant, couleur = None, None

    def pt(x, y):
        a, b, c, d, e, f = ctm
        return (round((a * x + c * y + e) * MM, 3), round((haut - (b * x + d * y + f)) * MM, 3))

    for operandes, op in ContentStream(page.get_contents(), lecteur).operations:
        if op == b"q":
            pile.append(ctm)
        elif op == b"Q":
            ctm = pile.pop() if pile else ctm
        elif op == b"cm":
            a, b, c, d, e, f = [float(v) for v in operandes]
            A, B, C, D, E, F = ctm
            ctm = (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)
        elif op == b"m":
            courant = pt(float(operandes[0]), float(operandes[1]))
        elif op == b"l":
            suivant = pt(float(operandes[0]), float(operandes[1]))
            if courant is not None:
                segments.append((courant[0], courant[1], suivant[0], suivant[1]))
            courant = suivant
        elif op == b"re":
            x, y, w, h = [float(v) for v in operandes]
            p, q = pt(x, y), pt(x + w, y + h)
            carres.append((min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])))
        elif op in (b"g", b"rg", b"k"):
            couleur = tuple(round(float(v), 3) for v in operandes)
        elif op in (b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*"):
            rempli = op not in (b"S", b"s")
            trace = op in (b"S", b"s", b"B", b"B*", b"b", b"b*")
            if trace:
                traits.extend(segments)
            rects.extend((*c, rempli, trace, couleur) for c in carres)
            segments, carres, courant = [], [], None
        elif op == b"n":
            segments, carres, courant = [], [], None
    return traits, rects

def _horizontales(dessin):
    """Documentation retirée de la version publique."""
    traits, _rects = dessin
    return [(y1, min(x1, x2), max(x1, x2)) for x1, y1, x2, y2 in traits if abs(y1 - y2) <= TOL_DESSIN_MM]

def _verticales(dessin):
    """Documentation retirée de la version publique."""
    traits, _rects = dessin
    return [(x1, min(y1, y2), max(y1, y2)) for x1, y1, x2, y2 in traits if abs(x1 - x2) <= TOL_DESSIN_MM]

def _lignes_pdfium(octets):
    """Documentation retirée de la version publique."""
    import ctypes
    import pypdfium2
    import pypdfium2.raw as raw
    page = pypdfium2.PdfDocument(octets)[0]
    haut = page.get_height()
    tp = page.get_textpage()
    x_c, y_c = ctypes.c_double(), ctypes.c_double()
    tampon = ctypes.create_string_buffer(256)
    cars = []
    for i in range(tp.count_chars()):
        c = tp.get_text_range(i, 1)
        if c in ("\r", "\n", "￾"):
            continue
        raw.FPDFText_GetCharOrigin(tp.raw, i, ctypes.byref(x_c), ctypes.byref(y_c))
        gauche, _b, droite, _h = tp.get_charbox(i)
        n = raw.FPDFText_GetFontInfo(tp.raw, i, tampon, 256, None)
        police = tampon.raw[:max(n - 1, 0)].decode("latin-1").split("+")[-1] or "Helvetica"
        cars.append((round((haut - y_c.value) * MM, 2), x_c.value * MM, droite * MM, raw.FPDFText_GetFontSize(tp.raw, i), police, c))
    lignes, courant = [], None
    for y, x, fin, taille, police, c in cars:
        if courant and abs(y - courant[0]) <= 0.3 and x - courant[2] <= 3.0:
            courant[2] = max(courant[2], fin)
            courant[5].append(c)
        else:
            if courant:
                lignes.append(courant)
            courant = [y, x, fin, taille, police, [c]]
    if courant:
        lignes.append(courant)
    rendu = [(y, round(x, 2), float(taille), police, "".join(t).strip()) for y, x, _fin, taille, police, t in lignes]
    return sorted(r for r in rendu if r[4])

def _defauts_detail(octets):
    """Documentation retirée de la version publique."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    lignes = _lignes_pdfium(octets)
    dessin = _dessin_pdf(octets)
    y_debut = [y for y, _x, _t, _p, txt in lignes if txt == "Détail de l'avis d'échéance"]
    y_fin = [y for y, _x, _t, _p, txt in lignes if txt == "Solde antérieur"]
    if len(y_debut) != 1 or len(y_fin) != 1:
        return [f"zone du détail introuvable : début {y_debut}, fin {y_fin}"]
    haut_zone, bas_zone = y_debut[0] - 4.0, y_fin[0] - 4.5
    defauts = []
    traits, rects = dessin
    for x1, y1, x2, y2 in traits:
        if haut_zone <= min(y1, y2) and max(y1, y2) <= bas_zone and (min(x1, x2) < GAUCHE_CADRE_MM - 0.3 or max(x1, x2) > BORD_DROIT_CADRE_MM + 0.3):
            defauts.append(f"trait de {x1:.1f} à {x2:.1f} mm (y {y1:.1f}) hors du cadre {GAUCHE_CADRE_MM}-{BORD_DROIT_CADRE_MM} mm")
    for x0, y0, x1, y1, rempli, trace, _couleur in rects:
        if haut_zone <= y0 and y1 <= bas_zone and (x0 < GAUCHE_CADRE_MM - 0.3 or x1 > BORD_DROIT_CADRE_MM + 0.3):
            defauts.append(f"{'fond' if rempli else 'rectangle'} de {x0:.1f} à {x1:.1f} mm (y {y0:.1f}-{y1:.1f}) hors du cadre "
                           f"{GAUCHE_CADRE_MM}-{BORD_DROIT_CADRE_MM} mm")
    verticales = _verticales(dessin)
    for y, x, taille, police, txt in lignes:
        if not (haut_zone <= y <= bas_zone):
            continue
        fin = x + stringWidth(txt, police, taille) * MM
        haut_txt = y - CAPITALES_HELVETICA * taille * MM
        for xv, yv0, yv1 in verticales:
            if x - 0.5 < xv < fin + 0.5 and yv0 < y and yv1 > haut_txt:
                defauts.append(f"trait vertical à {xv:.1f} mm coupe « {txt} » (de {x:.1f} à {fin:.1f} mm, y {y:.1f})")
    return defauts

def _defauts_bilan(octets):
    """Documentation retirée de la version publique."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    lignes = _lignes_pdf(octets)
    horizontales = _horizontales(_dessin_pdf(octets))
    y_entete = [y for y, _x, _t, _p, txt in lignes if txt == "Solde antérieur"]
    if len(y_entete) != 1:
        return [f"en-tête du bilan introuvable : {y_entete}"], []
    suite = [y for y, _x, _t, _p, _txt in lignes if y > y_entete[0] + 1]
    y_montants = suite[0]
    defauts, mesures = [], []
    for y, x, taille, police, txt in lignes:
        if not (abs(y - y_entete[0]) < 0.3 or abs(y - y_montants) < 0.3):
            continue
        centre = x + stringWidth(txt, police, taille) * MM / 2
        haut_txt = y - CAPITALES_HELVETICA * taille * MM
        couvrent = [(yt, x0, x1) for yt, x0, x1 in horizontales if x0 - 0.1 <= centre <= x1 + 0.1]

        dessous = [yt for yt, _a, _b in couvrent if yt >= y - TOL_DESSIN_MM]
        dessus = [yt for yt, _a, _b in couvrent if yt < y - TOL_DESSIN_MM]
        if not dessous or not dessus:
            defauts.append(f"« {txt} » : trait du bas ou du haut de la case introuvable (bas {dessous[:1]}, haut {dessus[-1:]})")
            continue
        air_bas, air_haut = min(dessous) - y, haut_txt - max(dessus)
        mesures.append((txt, round(air_bas, 2), round(air_haut, 2)))
        if air_bas < AIR_BILAN_MM - TOL_DESSIN_MM or air_haut < AIR_BILAN_MM - TOL_DESSIN_MM:
            defauts.append(f"« {txt} » : air sous les chiffres {air_bas:.2f} mm, au-dessus {air_haut:.2f} mm (minimum {AIR_BILAN_MM} mm)")
    return defauts, mesures

def _verifier_bilan_detache_des_traits(octets, cas):
    defauts, mesures = _defauts_bilan(octets)
    assert len(mesures) >= 8, f"{cas} : bilan introuvable ou incomplet : {mesures}"
    assert not defauts, f"{cas} : chiffres collés à un trait du bilan : {defauts}"

def test_bilan_chiffres_detaches_des_traits_mensuelle_habitation_typique(app_test, moteur_pdf, semis):

    _cocher('0', SOC_T)
    octets, _html = _pdf(app_test, moteur_pdf, _url("quittance_mensuelle", "habitation", True, typique=True))
    _verifier_bilan_detache_des_traits(octets, "quittance_mensuelle/habitation/typique")

def test_bilan_chiffres_detaches_des_traits_trimestrielle_commerciale_chargee_avec_reserve_tva(app_test, moteur_pdf_reserve_tva, semis):
    prises, insertions = moteur_pdf_reserve_tva
    _cocher('1')
    octets, _html = _pdf(app_test, prises, _url("quittance_trimestrielle", "commercial", True))
    assert insertions == [1], "les deux lignes factices n'ont pas été insérées"
    _verifier_bilan_detache_des_traits(octets, "quittance_trimestrielle/commercial/chargee + 2 lignes de TVA")

def test_bilan_chiffres_detaches_des_traits_recu_trimestriel_typique(app_test, moteur_pdf, semis):
    _cocher('0', SOC_T)
    octets, _html = _pdf(app_test, moteur_pdf, _url("recu_trimestriel", "habitation", True, typique=True))
    _verifier_bilan_detache_des_traits(octets, "recu_trimestriel/habitation/typique")

@pytest.mark.parametrize("typique", [True, False], ids=["typique", "charge"])
@pytest.mark.parametrize("bail", list(BAUX))
@pytest.mark.parametrize("doc", DOCUMENTS)
def test_detail_dessin_traits_et_fonds_dans_le_cadre_aucun_trait_sur_un_chiffre(app_test, moteur_pdf, semis, doc, bail, typique):

    _cocher('0', SOC_T if typique else SOC)
    octets, _html = _pdf(app_test, moteur_pdf, _url(doc, bail, True, typique=typique))
    cas = f"{doc}/{bail}/{'typique' if typique else 'charge'}"
    defauts = _defauts_detail(octets)
    assert not defauts, f"{cas} : dessin du détail fautif : {defauts}"

@pytest.mark.parametrize("typique", [True, False], ids=["typique", "charge"])
@pytest.mark.parametrize("bail", list(BAUX))
@pytest.mark.parametrize("doc", ("quittance_mensuelle", "quittance_trimestrielle"))
def test_colonne_montants_du_detail_finit_dans_le_cadre(app_test, moteur_pdf, semis, doc, bail, typique):

    from reportlab.pdfbase.pdfmetrics import stringWidth
    _cocher('0', SOC_T if typique else SOC)
    octets, _html = _pdf(app_test, moteur_pdf, _url(doc, bail, True, typique=typique))
    lignes = _lignes_pdf(octets)
    cas = f"{doc}/{bail}/{'typique' if typique else 'charge'}"
    y_debut = [y for y, _x, _t, _p, txt in lignes if txt == "Détail de l'avis d'échéance"]
    y_fin = [y for y, _x, _t, _p, txt in lignes if txt == "Solde antérieur"]
    assert len(y_debut) == 1 and len(y_fin) == 1, cas
    cellules = [(x, t, p, txt) for y, x, t, p, txt in lignes if y_debut[0] - 0.5 <= y < y_fin[0] - 1 and x > 150]
    assert any(txt == "Montants" for _x, _t, _p, txt in cellules), f"{cas} : en-tête « Montants » introuvable : {cellules}"
    assert sum(1 for _x, _t, _p, txt in cellules if "€" in txt) >= 2, f"{cas} : montants introuvables : {cellules}"
    for x, taille, police, txt in cellules:
        fin = x + stringWidth(txt, police, taille) * 25.4 / 72
        assert fin <= BORD_DROIT_CADRE_MM - MARGE_DANS_LE_CADRE_MM, (
            f"{cas} : « {txt} » finit à {fin:.1f} mm, le bord droit du cadre est à {BORD_DROIT_CADRE_MM} mm (marge {MARGE_DANS_LE_CADRE_MM} mm)")

def _qr_a_gauche(html):
    """Documentation retirée de la version publique."""
    from bs4 import BeautifulSoup
    soupe = BeautifulSoup(html, "html.parser")
    images = [i for i in soupe.find_all("img") if (i.get("src") or "").startswith(IMAGE_QR)]
    if len(images) != 1:
        return False
    ligne = images[0].find_parent("tr")
    cellules = ligne.find_all("td", recursive=False)
    rang_image = [n for n, c in enumerate(cellules) if c.find("img", src=re.compile("^" + re.escape(IMAGE_QR)))]
    rang_texte = [n for n, c in enumerate(cellules) if "Scannez pour consulter" in c.get_text()]
    return rang_image == [0] and len(rang_texte) == 1 and rang_texte[0] > 0

@pytest.mark.parametrize("pdf", [False, True], ids=["apercu", "pdf"])
@pytest.mark.parametrize("doc", DOCUMENTS)
def test_qr_est_dans_la_premiere_cellule_du_pied(app_test, moteur_pdf, semis, doc, pdf):
    pytest.importorskip("bs4")
    _cocher('1')
    url = _url(doc, "habitation", pdf)
    html = _pdf(app_test, moteur_pdf, url)[1] if pdf else _apercu(app_test, url)
    assert html.count(IMAGE_QR) == 1, doc
    assert _qr_a_gauche(html), f"{doc} : l'image du QR n'est pas dans la première cellule, avant « Scannez pour consulter »"

def test_le_verificateur_refuse_un_qr_a_droite():

    pytest.importorskip("bs4")
    image = f'<td><img src="{IMAGE_QR}AAAA" alt="QR document" /></td>'
    texte = f"<td>{TEXTE_SCAN}<br />Code de vérification : 0000</td>"
    assert _qr_a_gauche(f"<table><tr>{image}{texte}</tr></table>")
    assert not _qr_a_gauche(f"<table><tr>{texte}{image}</tr></table>")

    assert not _qr_a_gauche(f'<table><tr><td><img src="{IMAGE_QR}AAAA" />{TEXTE_SCAN}</td></tr></table>')

@pytest.mark.parametrize("typique", [False, True], ids=["charge", "typique"])
@pytest.mark.parametrize("qr", [False, True], ids=["qr_decoche", "qr_coche"])
@pytest.mark.parametrize("bail", list(BAUX))
@pytest.mark.parametrize("doc", DOCUMENTS)
def test_le_pied_est_imprime_en_entier_sur_le_pdf(app_test, moteur_pdf, semis, doc, bail, qr, typique):

    _cocher('1' if qr else '0', SOC_T if typique else SOC)
    octets, _html = _pdf(app_test, moteur_pdf, _url(doc, bail, True, typique=typique))
    texte = _sans_blancs(" ".join(p.extract_text() or "" for p in _lecteur(octets).pages))
    cas = f"{doc}/{bail}/{'qr' if qr else 'sans_qr'}/{'typique' if typique else 'charge'}"
    assert "Capitalsocial" in texte and "RCSVille-Exemple" in texte, cas
    assert ("Reçudélivrépourunpaiementpartiel" if doc.startswith("recu") else "Quittancedélivréegratuitement") in texte, cas
    assert ("Cedocumentnevautpasfacture." in texte) is (bail == "commercial"), cas
    assert ("Scannezpourconsulter" in texte and "Codedevérification" in texte) is qr, cas
