"""Documentation retirée de la version publique."""
from pathlib import Path

from flask import url_for

from services.refus_metier import RefusMetier

def fichier_document(document):

    from routes.documents import _resoudre_chemin_document_niveau3, UPLOAD_DIR
    brut = document.get('chemin_fichier_absolu') or ''
    if not brut and document.get('chemin_fichier'):
        brut = str(Path(UPLOAD_DIR) / document['chemin_fichier'])
    chemin = _resoudre_chemin_document_niveau3({**document, 'chemin_fichier_absolu': brut})
    if not chemin:
        return None, None
    try:
        with open(chemin, 'rb') as fichier:
            entete = fichier.read(16)
    except OSError:
        return None, None
    formats = ((b'%PDF-', 'application/pdf'), (b'\x89PNG\r\n\x1a\n', 'image/png'),
               (b'\xff\xd8\xff', 'image/jpeg'), (b'GIF87a', 'image/gif'),
               (b'GIF89a', 'image/gif'), (b'BM', 'image/bmp'))
    mime = next((mime for debut,mime in formats if entete.startswith(debut)), None)
    if entete.startswith(b'RIFF') and entete[8:12] == b'WEBP':
        mime = 'image/webp'
    return chemin, mime

def projeter_documents(documents, *, id_bien, id_locataire=None, id_societe='', selection=''):
    resultat = []
    for document in documents:
        chemin, mime = fichier_document(document)
        cle = str(document['id_document'])
        params = dict(id_document=cle, id_bien=id_bien, id_societe=id_societe)
        if id_locataire:
            params['id_locataire'] = id_locataire
        resultat.append({**document, 'cle': cle,
            'titre': document.get('nom_affiche') or document.get('nom_fichier') or document.get('type_document') or 'Document',
            'apercu_type': ('pdf' if mime == 'application/pdf' else 'image') if mime else None,
            'apercu_url': url_for('parametres.portefeuille_document', **params) if chemin and mime else None,
            'telecharger_url': url_for('parametres.portefeuille_document', telecharger='1', **params) if chemin else None,
            'indisponible': 'Fichier absent ou hors des emplacements autorisés.' if not chemin else
                ('Ce format ne dispose pas d’un aperçu intégré.' if not mime else '')})
    choisie = next((d for d in resultat if d['cle'] == selection), None) if selection else None
    if selection and choisie is None:
        raise RefusMetier('Document indisponible dans ce dossier')
    return resultat, choisie
