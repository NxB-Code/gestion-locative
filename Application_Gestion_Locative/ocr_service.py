"""Documentation retirée de la version publique."""

import logging
import os
import re
import unicodedata
import tempfile
from pathlib import Path

try:
    import pdfplumber
    _HAS_PDFPLUMBER = True
except ImportError:
    _HAS_PDFPLUMBER = False

try:
    import pytesseract
    from PIL import Image
    _HAS_TESSERACT = True
except ImportError:
    _HAS_TESSERACT = False

try:
    from pdf2image import convert_from_path
    _HAS_PDF2IMAGE = True
except ImportError:
    _HAS_PDF2IMAGE = False

def _extraire_texte_pdfplumber(chemin: str) -> str:
    """Documentation retirée de la version publique."""
    textes = []
    try:
        with pdfplumber.open(chemin) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    textes.append(t)
        return "\n\n".join(textes)
    except Exception:

        logging.exception("OCR : extraction pdfplumber impossible")
        return "[Erreur pdfplumber : le détail est dans le journal.]"

def _extraire_texte_ocr(chemin: str, lang: str = "fra+eng") -> str:
    """Documentation retirée de la version publique."""
    ext = Path(chemin).suffix.lower()
    textes = []
    try:
        if ext == ".pdf":
            if not _HAS_PDF2IMAGE:
                return "[pdf2image non disponible — impossible d'OCRiser ce PDF]"
            images = convert_from_path(chemin, dpi=300)
        elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".webp"):
            images = [Image.open(chemin)]
        else:
            return f"[Format non supporté pour OCR : {ext}]"

        config_tess = r"--oem 3 --psm 3"
        for img in images:
            t = pytesseract.image_to_string(img, lang=lang, config=config_tess)
            if t.strip():
                textes.append(t)
        return "\n\n".join(textes)
    except pytesseract.TesseractNotFoundError:
        return "[Tesseract non installé sur ce système. Voir les instructions d'installation.]"
    except Exception:
        logging.exception("OCR : reconnaissance Tesseract impossible")
        return "[Erreur OCR : le détail est dans le journal.]"

def _est_pdf_natif(chemin: str) -> bool:
    """Documentation retirée de la version publique."""
    if not _HAS_PDFPLUMBER:
        return False
    try:
        with pdfplumber.open(chemin) as pdf:
            if not pdf.pages:
                return False
            t = pdf.pages[0].extract_text() or ""
            return len(t.strip()) > 50
    except Exception:
        return False

MAX_PAGES_TEXTE_PDF = 60

def texte_pdf_natif(chemin: str) -> str:
    """Documentation retirée de la version publique."""
    try:
        if Path(chemin).suffix.lower() != ".pdf" or not _est_pdf_natif(chemin):
            return ""
        with pdfplumber.open(chemin) as pdf:
            nb_pages = len(pdf.pages)
            textes = [page.extract_text() or "" for page in pdf.pages[:MAX_PAGES_TEXTE_PDF]]
        if nb_pages > MAX_PAGES_TEXTE_PDF:
            logging.warning("Texte d'un PDF : %d pages, seules les %d premieres sont lues",
                            nb_pages, MAX_PAGES_TEXTE_PDF)
        return "\n\n".join(t for t in textes if t.strip())
    except Exception:
        logging.warning("Texte d'un PDF : lecture impossible", exc_info=True)
        return ""

def extraire_texte(chemin: str) -> dict:
    """Documentation retirée de la version publique."""
    ext = Path(chemin).suffix.lower()
    taille_kb = os.path.getsize(chemin) // 1024

    nb_pages = 1
    if ext == ".pdf" and _HAS_PDFPLUMBER:
        try:
            with pdfplumber.open(chemin) as pdf:
                nb_pages = len(pdf.pages)
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (ocr_service.py:extraire_texte) — dette 12d", exc_info=True)
            pass

    if ext == ".pdf" and _est_pdf_natif(chemin):
        texte = _extraire_texte_pdfplumber(chemin)
        methode = "pdfplumber"
    elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".webp", ".pdf"):
        if _HAS_TESSERACT:
            texte = _extraire_texte_ocr(chemin)
            methode = "tesseract"
        else:
            texte = "[pytesseract non disponible]"
            methode = "erreur"
    else:
        texte = "[Format de fichier non supporté]"
        methode = "erreur"

    return {
        "texte": texte,
        "methode": methode,
        "nb_pages": nb_pages,
        "taille_kb": taille_kb,
    }

_RE_DATE_NUM   = re.compile(
    r'\b(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{2,4})\b'
)
_RE_DATE_LITT  = re.compile(
    r'\b(\d{1,2})\s+(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)'
    r'\s+(\d{4})\b',
    re.IGNORECASE
)
_RE_MONTANT    = re.compile(
    r'(\d[\d\s]*(?:[.,]\d{1,2})?)\s*(?:€|EUR|euros?)\b',
    re.IGNORECASE
)
_RE_IBAN       = re.compile(
    r'\b(FR\d{2}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{2,3})\b',
    re.IGNORECASE
)
_RE_EMAIL      = re.compile(
    r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b'
)
_RE_TEL        = re.compile(
    r'\b(?:0|\+33\s?|0033\s?)(?:[1-9])(?:[\s.\-]?\d{2}){4}\b'
)
_RE_SIRET      = re.compile(
    r'\b(?:SIRET|SIREN)\s*:?\s*(\d[\d\s]{12,16})\b',
    re.IGNORECASE
)
_RE_NUM_COMPTE = re.compile(
    r'\b(?:compte|n°\s*compte|RIB)\s*:?\s*([\dA-Z][\dA-Z\s\-]{8,})\b',
    re.IGNORECASE
)
_RE_LOYER      = re.compile(
    r'(?:loyer|mensualit[eé]|quittance|charge|provision)\s*(?:mensuel[le]*\s*)?:?\s*'
    r'(\d[\d\s]*(?:[.,]\d{1,2})?)\s*(?:€|EUR|euros?)',
    re.IGNORECASE
)
_RE_CAUTION    = re.compile(
    r'(?:d[eé]p[ôo]t\s+de\s+garantie|caution)\s*:?\s*(\d[\d\s]*(?:[.,]\d{1,2})?)\s*(?:€|EUR|euros?)',
    re.IGNORECASE
)
_RE_ADRESSE    = re.compile(
    r'\b(\d{1,4}[\s,]+[A-Za-zÀ-ÿ][\w\s\-\']{4,40}[\s,]+\d{5}\s+[A-Za-zÀ-ÿ][\w\s\-]{2,30})\b'
)
_RE_CP_VILLE   = re.compile(r'\b(\d{5})\s+([A-ZÀÂÉÈÊËÎÏÔÙÛÜ][A-Za-zÀ-ÿ\s\-]{2,30})\b')

def _nettoyer(val: str) -> str:
    """Documentation retirée de la version publique."""
    return re.sub(r'\s+', ' ', val).strip()

def detecter_champs(texte: str) -> dict:
    """Documentation retirée de la version publique."""
    champs = {}

    dates_num = [f"{m[0].zfill(2)}/{m[1].zfill(2)}/{m[2] if len(m[2])==4 else '20'+m[2]}"
                 for m in _RE_DATE_NUM.findall(texte)]

    dates_litt = [_nettoyer(m.group(0)) for m in _RE_DATE_LITT.finditer(texte)]
    dates = list(dict.fromkeys(dates_num + dates_litt))
    if dates:
        champs["dates"] = dates[:12]

    montants_bruts = [_nettoyer(m) for m in _RE_MONTANT.findall(texte)]
    montants = list(dict.fromkeys(
        m.replace(' ', '').replace('\xa0', '') for m in montants_bruts
    ))
    if montants:
        champs["montants"] = montants[:10]

    loyersm = _RE_LOYER.findall(texte)
    if loyersm:
        champs["loyer_detecte"] = list(dict.fromkeys(
            m.replace(' ', '').replace('\xa0', '') for m in loyersm
        ))[:5]

    cautionm = _RE_CAUTION.findall(texte)
    if cautionm:
        champs["depot_garantie_detecte"] = list(dict.fromkeys(
            m.replace(' ', '').replace('\xa0', '') for m in cautionm
        ))[:3]

    ibans = list(dict.fromkeys(
        re.sub(r'[\s\-]', '', m) for m in _RE_IBAN.findall(texte)
    ))
    if ibans:
        champs["ibans"] = ibans[:5]

    emails = list(dict.fromkeys(_RE_EMAIL.findall(texte)))
    if emails:
        champs["emails"] = emails[:5]

    tels = list(dict.fromkeys(
        re.sub(r'[\s.\-]', '', m) for m in _RE_TEL.findall(texte)
    ))
    if tels:
        champs["telephones"] = tels[:5]

    sirets = list(dict.fromkeys(
        re.sub(r'\s', '', m) for m in _RE_SIRET.findall(texte)
    ))
    if sirets:
        champs["sirets"] = sirets[:3]

    cp_villes = list(dict.fromkeys(
        f"{m[0]} {m[1].strip()}" for m in _RE_CP_VILLE.findall(texte)
    ))
    if cp_villes:
        champs["codes_postaux_villes"] = cp_villes[:6]

    return champs

_TYPES_DOC = {
    "bail":       ["bail", "contrat de location", "locataire", "bailleur",
                   "loyer mensuel", "dépôt de garantie", "caution", "état des lieux"],
    "quittance":  ["quittance", "reçu de loyer", "quittancement", "avoir payé"],
    "releve_bancaire": ["relevé de compte", "solde", "débit", "crédit",
                        "virement", "prélèvement", "IBAN", "BIC", "extrait de compte"],
    "assurance":  ["assurance", "police", "sinistre", "garantie", "indemnisation",
                   "franchise", "prime", "attestation d'assurance", "multirisque"],
    "facture":    ["facture", "devis", "avoir", "TVA", "HT", "TTC", "règlement",
                   "prestation", "artisan", "entreprise"],
    "impot":      ["impôt", "taxe foncière", "taxe d'habitation", "avis d'imposition",
                   "direction générale des finances", "DGFIP", "revenu fiscal"],
    "identite":   ["carte nationale", "passeport", "pièce d'identité", "CNI",
                   "date de naissance", "lieu de naissance", "nationalité"],
    "diagnostic": ["DPE", "diagnostic", "performance énergétique", "classe énergie",
                   "amiante", "plomb", "termites", "gaz", "électricité"],
    "regularisation": ["régularisation", "charges récupérables", "arrêté de compte",
                       "charges locatives", "provision sur charges"],
}

def classifier_document(texte: str) -> dict:
    """Documentation retirée de la version publique."""
    texte_lower = unicodedata.normalize("NFC", texte.lower())
    scores = {}
    for type_doc, mots_cles in _TYPES_DOC.items():
        score = sum(1 for mc in mots_cles if mc.lower() in texte_lower)
        if score > 0:
            scores[type_doc] = score

    if not scores:
        return {"type": "inconnu", "score": 0, "label": "Document non identifié"}

    meilleur = max(scores, key=lambda k: scores[k])
    labels = {
        "bail":           "Contrat de bail / Location",
        "quittance":      "Quittance de loyer",
        "releve_bancaire":"Relevé bancaire",
        "assurance":      "Attestation / Contrat d'assurance",
        "facture":        "Facture / Devis",
        "impot":          "Avis d'imposition / Taxe",
        "identite":       "Pièce d'identité",
        "diagnostic":     "Diagnostic immobilier (DPE…)",
        "regularisation": "Régularisation de charges",
    }
    return {
        "type":  meilleur,
        "score": scores[meilleur],
        "label": labels.get(meilleur, meilleur),
        "tous_scores": scores,
    }

def comparer_avec_db(champs: dict, texte: str) -> dict:
    """Documentation retirée de la version publique."""
    from database import fetchall
    suggestions = {}

    locataires = fetchall("""
        SELECT id_locataire, nom, prenom,
               COALESCE(id_bien_affecte, '') AS id_bien
        FROM locataires
        ORDER BY nom, prenom
    """)
    loc_trouves = []
    texte_norm = unicodedata.normalize("NFC", texte.lower())
    for loc in locataires:
        nom_comp = f"{loc['nom']} {loc['prenom']}".lower()
        nom_inv  = f"{loc['prenom']} {loc['nom']}".lower()
        if nom_comp in texte_norm or nom_inv in texte_norm or \
           loc['nom'].lower() in texte_norm:
            loc_trouves.append({
                "id":    loc['id_locataire'],
                "nom":   f"{loc['prenom']} {loc['nom']}",
                "bien":  loc['id_bien'],
            })
    if loc_trouves:
        suggestions["locataires"] = loc_trouves[:5]

    biens = fetchall("""
        SELECT id_bien, COALESCE(adresse_complete, '') AS adresse,
               COALESCE(id_societe, '') AS id_societe
        FROM biens
    """)
    biens_trouves = []
    for b in biens:
        if b['adresse'] and len(b['adresse']) > 8:

            fragment = b['adresse'][:20].lower().strip()
            if fragment in texte_norm:
                biens_trouves.append({
                    "id":      b['id_bien'],
                    "adresse": b['adresse'],
                    "societe": b['id_societe'],
                })
    if biens_trouves:
        suggestions["biens"] = biens_trouves[:5]

    if champs.get("ibans"):
        for iban in champs["ibans"]:
            iban_clean = re.sub(r'[\s\-]', '', iban).upper()
            match = fetchall(
                "SELECT DISTINCT iban FROM releve_bancaire WHERE REPLACE(REPLACE(iban,' ',''),'-','') = ?",
                (iban_clean,)
            )
            if match:
                suggestions.setdefault("ibans_connus", []).append(iban_clean)

    if champs.get("loyer_detecte"):
        for loyer_str in champs["loyer_detecte"][:2]:
            try:
                montant = float(loyer_str.replace(',', '.'))
                flux = fetchall("""
                    SELECT id_locataire, mois_facturation, total_encaisse_reel
                    FROM flux_financiers
                    WHERE ABS(total_encaisse_reel - ?) < 1
                    ORDER BY mois_facturation DESC LIMIT 3
                """, (montant,))
                if flux:
                    suggestions.setdefault("flux_correspondants", []).extend([
                        {"locataire": f['id_locataire'], "mois": f['mois_facturation'],
                         "montant": f['total_encaisse_reel']}
                        for f in flux
                    ])
            except ValueError:
                pass

    return suggestions

def analyser_document(chemin: str) -> dict:
    """Documentation retirée de la version publique."""

    extraction = extraire_texte(chemin)
    texte      = extraction["texte"]

    champs = detecter_champs(texte) if texte and not texte.startswith("[") else {}

    classification = classifier_document(texte) if texte and not texte.startswith("[") else {
        "type": "erreur", "score": 0, "label": "Impossible d'analyser"
    }

    suggestions = {}
    try:
        suggestions = comparer_avec_db(champs, texte)
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (ocr_service.py:analyser_document) — dette 12d", exc_info=True)
        pass

    return {
        "texte":          texte,
        "methode":        extraction["methode"],
        "nb_pages":       extraction["nb_pages"],
        "taille_kb":      extraction["taille_kb"],
        "champs":         champs,
        "classification": classification,
        "suggestions":    suggestions,
        "nom_fichier":    os.path.basename(chemin),
    }

import re as _re
from datetime import date as _date, timedelta as _timedelta

def _normaliser_date(s: str) -> str:
    """Documentation retirée de la version publique."""
    if not s:
        return ''
    s = s.strip().replace('/', '-').replace('.', '-')

    for fmt in ('%d-%m-%Y', '%d-%m-%y', '%Y-%m-%d'):
        try:
            return _date.strptime(s, fmt).isoformat()
        except ValueError:
            pass
    return s

def extraire_donnees_structurees(texte_ocr: str, type_document: str) -> dict:
    """Documentation retirée de la version publique."""
    txt = texte_ocr or ''

    if type_document == 'assurance_mrh':

        def _find(patterns):
            for p in patterns:
                m = _re.search(p, txt, _re.IGNORECASE)
                if m:
                    return m.group(1).strip()
            return ''

        assureur = _find([
            r'(?:assur[eé]ur|compagnie|société)\s*[:\-]?\s*([A-Z][A-Za-zÀ-ÿ &\-\.]{2,40})',
            r'(Axa|Maif|Macif|Groupama|Allianz|Generali|MMA|MAAF|Aviva|Direct Assurance)',
        ])
        numero_contrat = _find([
            r'(?:n[°º]\s*(?:de\s*)?(?:police|contrat)|police\s*n[°º])\s*[:\-]?\s*([\w\-]{4,25})',
            r'(?:contrat|police)\s*[:\-]?\s*([\w\-]{6,25})',
        ])
        date_effet = _normaliser_date(_find([
            r'(?:date\s*d.effet|effet\s*(?:au|le))\s*[:\-]?\s*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4})',
        ]))
        date_expiration = _normaliser_date(_find([
            r'(?:date\s*d.[eé]ch[eé]ance|expir(?:ation|e)\s*(?:le|au))\s*[:\-]?\s*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4})',
            r'(?:valable\s*jusqu.au|jusqu.au)\s*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4})',
        ]))
        adresse_assuree = _find([
            r'(?:adresse\s*(?:du\s*)?(?:risque|bien|logement)|bien\s*assur[eé])\s*[:\-]?\s*(.{10,80}?)(?:\n|$)',
        ])
        nom_assure = _find([
            r'(?:assur[eé]|souscripteur|titulaire)\s*[:\-]?\s*([A-Z][A-Za-zÀ-ÿ\-\' ]{3,40})',
        ])

        risques = []
        for mot in ('incendie', 'dégâts des eaux', 'vol', 'bris de glace',
                    'responsabilité civile', 'catastrophe', 'vandalisme'):
            if _re.search(mot, txt, _re.IGNORECASE):
                risques.append(mot.capitalize())

        return {
            'type_document':    'assurance_mrh',
            'assureur':         assureur,
            'numero_contrat':   numero_contrat,
            'date_effet':       date_effet,
            'date_expiration':  date_expiration,
            'adresse_assuree':  adresse_assuree,
            'nom_assure':       nom_assure,
            'risques_couverts': risques,
        }

    elif type_document == 'taxe_fonciere':

        def _find(patterns):
            for p in patterns:
                m = _re.search(p, txt, _re.IGNORECASE)
                if m:
                    return m.group(1).strip()
            return ''

        annee_str = _find([
            r'taxe\s*fonci[eè]re\s*(?:de\s*)?(\d{4})',
            r'(?:ann[eé]e|exercice)\s*[:\-]?\s*(\d{4})',
        ])
        montant_str = _find([
            r'(?:montant\s*(?:total|[àa]\s*payer)|total\s*[àa]\s*payer)\s*[:\-]?\s*([\d\s]+[,\.]\d{2})',
            r'([\d\s]+[,\.]\d{2})\s*€',
        ])
        try:
            montant = float(montant_str.replace(' ', '').replace(',', '.')) if montant_str else 0.0
        except ValueError:
            montant = 0.0

        adresse = _find([
            r'(?:adresse\s*du\s*bien|bien\s*concern[eé]|local)\s*[:\-]?\s*(.{10,80}?)(?:\n|$)',
        ])
        ref_fiscal = _find([
            r'(?:r[eé]f[eé]rence\s*(?:cadastrale|fiscale)|n[°º]\s*fiscal)\s*[:\-]?\s*([\w\s\-\/]{6,25})',
        ])
        date_limite = _normaliser_date(_find([
            r'(?:date\s*limite|[àa]\s*payer\s*(?:avant|le))\s*[:\-]?\s*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4})',
        ]))

        return {
            'type_document':        'taxe_fonciere',
            'annee':                int(annee_str) if annee_str and annee_str.isdigit() else 0,
            'montant_total':        montant,
            'adresse_bien':         adresse,
            'reference_fiscal':     ref_fiscal,
            'date_limite_paiement': date_limite,
        }

    elif type_document == 'dpe':

        def _find(patterns):
            for p in patterns:
                m = _re.search(p, txt, _re.IGNORECASE)
                if m:
                    return m.group(1).strip()
            return ''

        classe_energie = _find([
            r'(?:classe\s*[eé]nerg[eé]tique|[eé]tiquette\s*[eé]nergie)\s*[:\-]?\s*([A-G])\b',
            r'\b([A-G])\s*kWh',
        ]).upper() or ''

        classe_ges = _find([
            r'(?:classe\s*GES|[eé]mission[s]?\s*GES|gaz\s*[àa]\s*effet)\s*[:\-]?\s*([A-G])\b',
        ]).upper() or ''

        conso_str = _find([
            r'([\d]+(?:[,\.]\d+)?)\s*kWh(?:\/m[²2])?(?:\/an)?',
            r'consommation\s*[:\-]?\s*([\d]+(?:[,\.]\d+)?)',
        ])
        try:
            consommation = float(conso_str.replace(',', '.')) if conso_str else 0.0
        except ValueError:
            consommation = 0.0

        date_real = _normaliser_date(_find([
            r'(?:date\s*de\s*r[eé]alisation|r[eé]alis[eé]\s*le)\s*[:\-]?\s*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4})',
        ]))

        date_validite = ''
        if date_real:
            try:
                d_real = _date.fromisoformat(date_real)
                date_validite = d_real.replace(year=d_real.year + 10).isoformat()
            except (ValueError, TypeError):
                pass

        diagnostiqueur = _find([
            r'(?:diagnostiqueur|r[eé]alis[eé]\s*par|bureau\s*d.[eé]tudes)\s*[:\-]?\s*([A-Z][A-Za-zÀ-ÿ &\-\.]{3,50})',
        ])
        numero_ademe = _find([
            r'(?:n[°º]\s*ADEME|enregistrement\s*ADEME)\s*[:\-]?\s*(\d[\d\-]{6,20})',
            r'ADEME\s*[:\-]?\s*(\d[\d\-]{6,20})',
        ])

        return {
            'type_document':    'dpe',
            'classe_energie':   classe_energie,
            'classe_ges':       classe_ges,
            'consommation_kwh': consommation,
            'date_realisation': date_real,
            'date_validite':    date_validite,
            'diagnostiqueur':   diagnostiqueur,
            'numero_ademe':     numero_ademe,
        }

    else:
        return {'type_document': 'autre', 'texte_brut': txt[:500]}
