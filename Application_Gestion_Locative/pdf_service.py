"""Documentation retirée de la version publique."""
import hashlib
import hmac
import json
import io
import re
import base64
from datetime import datetime

try:
    import qrcode
    from qrcode.image.pil import PilImage
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False


try:
    from weasyprint import HTML as WeasyprintHTML
    PDF_ENGINE = 'weasyprint'
except ImportError:
    try:
        from xhtml2pdf import pisa
        PDF_ENGINE = 'xhtml2pdf'
    except ImportError:
        PDF_ENGINE = None


def get_pdf_engine():
    """Documentation retirée de la version publique."""
    return PDF_ENGINE




def _generer_hash_authenticite(donnees: dict, cle_secrete: str) -> str:
    """Documentation retirée de la version publique."""

    payload = json.dumps(donnees, sort_keys=True, ensure_ascii=False)
    return hmac.new(
        cle_secrete.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()


EMETTEUR_AUTHENTICITE = "Gestion Locative"
ALGORITHME_AUTHENTICITE = "HMAC-SHA256-16"


def calculer_code_verification(donnees_document: dict, cle_secrete: str) -> str:
    """Documentation retirée de la version publique."""
    hash_doc = _generer_hash_authenticite(donnees_document, cle_secrete)
    code = hash_doc[:16].upper()
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def _construire_payload_authenticite(donnees_document: dict, cle_secrete: str) -> dict:
    """Documentation retirée de la version publique."""
    hash_doc = _generer_hash_authenticite(donnees_document, cle_secrete)
    return {
        'd': donnees_document,
        'h': hash_doc[:16],
        'c': calculer_code_verification(donnees_document, cle_secrete),
        'e': EMETTEUR_AUTHENTICITE,
        'a': ALGORITHME_AUTHENTICITE,
    }


def _encoder_token_authenticite(payload: dict) -> str:
    """Documentation retirée de la version publique."""
    return base64.urlsafe_b64encode(
        json.dumps(payload, ensure_ascii=False).encode('utf-8')
    ).decode('ascii')


def _generer_qr_base64(contenu: str) -> str | None:
    """Documentation retirée de la version publique."""
    if not QR_AVAILABLE:
        return None
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=4,
        border=2,
    )
    qr.add_data(contenu)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")

    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    return base64.b64encode(buffer.getvalue()).decode('ascii')


def preparer_trace_authenticite(
    donnees_document: dict,
    cle_secrete: str,
    base_url: str,
    mode: str = 'url'
) -> dict:
    """Documentation retirée de la version publique."""
    payload = _construire_payload_authenticite(donnees_document, cle_secrete)
    token = _encoder_token_authenticite(payload)
    contenu_qr = f"{base_url}/verifier/{token}" if mode == 'url' else token
    qr_base64 = _generer_qr_base64(contenu_qr)
    qr_src = f"data:image/png;base64,{qr_base64}" if qr_base64 else None

    return {
        'qr_base64': qr_base64,
        'qr_src': qr_src,
        'code_verification': payload['c'],
        'donnees': donnees_document,
        'emetteur': payload['e'],
        'algorithme': payload['a'],
    }


def generer_qr_authenticite(donnees_document: dict, cle_secrete: str, base_url: str) -> str | None:
    """Documentation retirée de la version publique."""
    return preparer_trace_authenticite(
        donnees_document,
        cle_secrete,
        base_url,
    )['qr_base64']


def _resultat_authenticite(
    valide: bool,
    donnees: dict | None,
    message: str,
    code_verification: str | None = None,
    code_calcule: str | None = None,
    emetteur: str | None = None,
    algorithme: str | None = None,
    correspondance_code: bool | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    return {
        'valide': valide,
        'donnees': donnees,
        'message': message,
        'code_verification': code_verification,
        'code_calcule': code_calcule,
        'emetteur': emetteur,
        'algorithme': algorithme,
        'correspondance_code': correspondance_code,
    }


def verifier_authenticite(token: str, cle_secrete: str) -> dict:
    """Documentation retirée de la version publique."""
    try:
        payload_json = base64.urlsafe_b64decode(token.encode('ascii')).decode('utf-8')
        payload = json.loads(payload_json)

        donnees = payload.get('d', {})
        hash_recu = payload.get('h', '')
        code_recu = payload.get('c')
        emetteur = payload.get('e', EMETTEUR_AUTHENTICITE)
        algorithme = payload.get('a', ALGORITHME_AUTHENTICITE)

        hash_calcule = _generer_hash_authenticite(donnees, cle_secrete)
        code_calcule = calculer_code_verification(donnees, cle_secrete)
        correspondance_hash = hmac.compare_digest(hash_calcule[:16], str(hash_recu))
        correspondance_code = code_recu is None or hmac.compare_digest(str(code_recu), code_calcule)

        if correspondance_hash and correspondance_code:
            return _resultat_authenticite(
                True,
                donnees,
                'Document authentique - les donnees et le code de verification correspondent.',
                code_recu or code_calcule,
                code_calcule,
                emetteur,
                algorithme,
                correspondance_code,
            )
        return _resultat_authenticite(
            False,
            donnees,
            'ATTENTION - La signature ou le code de verification ne correspond pas. Ce document a peut-etre ete falsifie.',
            code_recu,
            code_calcule,
            emetteur,
            algorithme,
            correspondance_code,
        )

    except Exception:
        return _resultat_authenticite(
            False,
            None,
            'Token invalide ou corrompu.',
        )




def generer_qr_autonome(donnees: dict, cle_secrete: str) -> str | None:
    """Documentation retirée de la version publique."""
    if not QR_AVAILABLE:
        return None


    lignes = []
    if donnees.get('type'):
        lignes.append(f"DOC: {donnees['type'].upper()}")
    if donnees.get('id'):
        lignes.append(f"REF: {donnees['id']}")
    if donnees.get('mois'):
        lignes.append(f"MOIS: {donnees['mois']}")
    if donnees.get('locataire'):
        lignes.append(f"LOCATAIRE: {donnees['locataire']}")
    if donnees.get('montant_appele') is not None:
        lignes.append(f"APPELE: {donnees['montant_appele']:.2f} EUR")
    if donnees.get('montant_encaisse') is not None:
        lignes.append(f"ENCAISSE: {donnees['montant_encaisse']:.2f} EUR")
    if donnees.get('date_generation'):
        lignes.append(f"DATE: {donnees['date_generation']}")

    lignes.append(f"CODE: {calculer_code_verification(donnees, cle_secrete)}")

    texte_qr = "\n".join(lignes)


    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=3,
        border=2,
    )
    qr.add_data(texte_qr)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")

    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    return base64.b64encode(buffer.getvalue()).decode('ascii')






_CASE_VIDE = re.compile(r'''<(t[dh])\b((?:[^<>"']|"[^"]*"|'[^']*')*)></\1\s*>''', re.I)
_LARGEUR_ECRITE = re.compile(r'(?<![\w-])width\s*[:=]', re.I)
_CLASSE_MONTANT = re.compile(r'''\bclass\s*=\s*["'][^"']*(?<![\w-])montant(?![\w-])''', re.I)
_LARGEUR_DE_LA_CLASSE_MONTANT = re.compile(r'\.montant\s*\{[^}]*(?<![\w-])width\s*:', re.I)


def remplir_cases_vides(html_content: str) -> str:
    """Documentation retirée de la version publique."""
    montant_a_sa_largeur = _LARGEUR_DE_LA_CLASSE_MONTANT.search(html_content) is not None

    def remplir(case):
        balise, attributs = case[1], case[2]
        if _LARGEUR_ECRITE.search(attributs) or (montant_a_sa_largeur and _CLASSE_MONTANT.search(attributs)):
            return case[0]
        return f'<{balise}{attributs}>&nbsp;</{balise}>'

    return _CASE_VIDE.sub(remplir, html_content)


def html_vers_pdf(html_content: str) -> bytes:
    """Documentation retirée de la version publique."""
    if PDF_ENGINE == 'weasyprint':
        pdf_bytes = WeasyprintHTML(string=html_content).write_pdf()
        return pdf_bytes
    elif PDF_ENGINE == 'xhtml2pdf':
        buffer = io.BytesIO()


        html_content = remplir_cases_vides(html_content)
        html_bytes = html_content.encode('utf-8')
        pisa_status = pisa.CreatePDF(
            io.BytesIO(html_bytes),
            dest=buffer,
            encoding='utf-8'
        )
        if pisa_status.err:
            raise RuntimeError(f"Erreur xhtml2pdf : {pisa_status.err}")
        return buffer.getvalue()
    else:
        raise ImportError(
            "Aucun moteur PDF installÃ©. "
            "ExÃ©cutez : pip install weasyprint  ou  pip install xhtml2pdf"
        )
