"""Documentation retirée de la version publique."""
from datetime import date
from pathlib import Path

from db.choix_formulaire import image_type_lot
from db.core import fetchall, fetchone
from db.entites import get_locataire, get_flux_derives, get_solde_locataire
from db.documents import (get_documents_par_bien, get_documents_par_locataire, CATEGORIE_PHOTO_PRESENTATION,
                          EXTENSIONS_PHOTOS_BIEN)
from helpers import paginer_info
from services.refus_metier import RefusMetier
from services.cartographie_patrimoine import _construire_societes
from services.portefeuille_proprietaire import construire_proprietaire

_SUFFIXES_AFFICHABLES = {'.' + extension for extension in EXTENSIONS_PHOTOS_BIEN} | {'.avif'}

def photos_de_presentation(ids_biens=None):
    """Documentation retirée de la version publique."""
    if ids_biens is not None and not ids_biens:
        return {}
    filtre = '' if ids_biens is None else ' AND id_bien IN (' + ','.join('?' * len(ids_biens)) + ')'
    lignes = fetchall(
        "SELECT id_photo, id_bien, chemin_fichier, legende FROM photos_bien WHERE COALESCE(archive,0)=0 "
        "AND COALESCE(NULLIF(categorie,''),'Général') IN (?,'Général','Extérieur')" + filtre +
        " ORDER BY (COALESCE(categorie,'')=?) DESC, CASE WHEN categorie=? THEN id_photo END DESC, "
        "date_prise DESC, date_ajout DESC, id_photo DESC",
        (CATEGORIE_PHOTO_PRESENTATION, *(ids_biens or ()), CATEGORIE_PHOTO_PRESENTATION, CATEGORIE_PHOTO_PRESENTATION))
    photos = {}
    for photo in lignes:
        if photo['id_bien'] in photos:
            continue
        chemin = Path(photo.get('chemin_fichier') or '')
        if chemin.suffix.lower() in _SUFFIXES_AFFICHABLES and chemin.is_file():
            photos[photo['id_bien']] = photo
    return photos

def construire_portefeuille_visuel(id_societe=''):
    warnings = []
    societes = _construire_societes(annee_reference=date.today().year, warnings=warnings)
    selection = next((s for s in societes if s['id_societe'] == id_societe), None)
    if id_societe and selection is None:
        raise RefusMetier('Société indisponible')
    photos_par_bien = photos_de_presentation()
    biens = []
    for societe in ([selection] if selection else societes):
        for bien in societe['biens']:
            biens.append({**bien, 'id_societe': societe['id_societe'],
                          'nom_societe': societe['nom_societe'],
                          'photo': photos_par_bien.get(bien['id_bien']),
                          'illustration': image_type_lot(bien.get('type_lot'))})
    return {'societes': societes, 'selection': selection, 'biens': biens,
            'total_biens': sum(len(s['biens']) for s in societes),
            'categorie_presentation': CATEGORIE_PHOTO_PRESENTATION,
            'rattachements_a_verifier': bool(warnings)}

def date_portefeuille(valeur):
    if not valeur:
        return 'Non renseignée'
    try:
        return date.fromisoformat(str(valeur)[:10]).strftime('%d/%m/%Y')
    except ValueError:
        return str(valeur)

def construire_fiche_portefeuille(*, id_bien=None, id_locataire=None,
                                  id_societe='', rubrique='apercu', filtres=None, page=1, aujourdhui=None):
    """Documentation retirée de la version publique."""
    locataire = get_locataire(id_locataire) if id_locataire else None
    if id_locataire and (not locataire or locataire.get('archive')):
        raise RefusMetier('Dossier locataire archivé ou indisponible')
    if locataire:
        id_bien = locataire.get('id_bien_affecte')
    portefeuille = construire_portefeuille_visuel(id_societe)
    bien = next((b for b in portefeuille['biens'] if b['id_bien'] == id_bien), None)
    if not bien:
        raise RefusMetier('Bien indisponible dans cette société')
    bail = compte = None
    if locataire:

        bail = fetchone("""SELECT * FROM baux WHERE id_locataire=?
                            AND statut IN ('Signé','Actif','Brouillon','Importé','En cours')
                            ORDER BY version DESC, date_debut DESC LIMIT 1""", (id_locataire,))
        compte = get_solde_locataire(id_locataire)
    documents = []
    if rubrique == 'documents' or (rubrique == 'apercu' and not locataire):
        if locataire:
            documents = get_documents_par_locataire(id_locataire)
        else:

            directs = fetchall("""SELECT * FROM documents WHERE type_entite='bien' AND id_entite=?
                                   AND COALESCE(archive,0)=0 AND (statut IS NULL OR statut!='Archive')""", (id_bien,))
            docs = get_documents_par_bien(id_bien) + directs
            documents = list({d['id_document']: d for d in docs}.values())
        documents = sorted(documents, key=lambda d: (d.get('date_emission') or '', str(d['id_document'])), reverse=True)
    flux, pagination = [], None
    if rubrique == 'loyers':
        perimetre = {'id_bien': id_bien, 'id_societe': bien['id_societe'], 'id_locataire': id_locataire}
        filtres = filtres or {}
        recherche = {**perimetre, 'mois_debut': filtres.get('mois_debut') or None,
                     'mois_fin': filtres.get('mois_fin') or None}

        lignes = get_flux_derives(**recherche, tri=filtres.get('tri', 'mois_facturation'),
                                  ordre=filtres.get('ordre', 'DESC'))
        pagination = paginer_info(len(lignes), page, par_page=25)
        flux = lignes[(pagination['page'] - 1) * 25:pagination['page'] * 25]
    historique, lacunes = [], []
    if not locataire and rubrique in ('locataire', 'apercu'):
        historique, lacunes = historique_bien(id_bien)
    proprietaire = None
    if rubrique == 'proprietaire' or (rubrique == 'apercu' and not locataire):
        proprietaire = construire_proprietaire(bien, aujourdhui or date.today())
    return {'portefeuille': portefeuille, 'bien': bien, 'locataire': locataire, 'proprietaire': proprietaire,
            'bail': bail, 'compte': compte, 'documents': documents, 'flux': flux,
            'pagination': pagination, 'rubrique': rubrique, 'date_affichage': date_portefeuille,
            'historique_occupants': historique, 'historique_lacunes': lacunes}

def historique_bien(id_bien):
    """Documentation retirée de la version publique."""
    lignes = fetchall('''SELECT h.*, l.identite_complete, l.archive AS locataire_archive,
                                l.statut_locataire, l.id_bien_affecte
                         FROM historique_occupation h LEFT JOIN locataires l
                           ON l.id_locataire=h.id_locataire
                         WHERE h.id_bien=? ORDER BY h.date_debut DESC,h.id DESC''', (id_bien,))
    uniques = {}
    for ligne in lignes:
        cle = (ligne['id_locataire'], ligne.get('date_debut') or '', ligne.get('date_fin') or '')
        if cle not in uniques:
            uniques[cle] = ligne
    historiques = list(uniques.values())
    ids_prouves = {h['id_locataire'] for h in historiques}
    lacunes = [l for l in fetchall('''SELECT id_locataire,identite_complete,statut_locataire,archive
                     FROM locataires WHERE id_bien_affecte=? AND
                     (COALESCE(archive,0)!=0 OR statut_locataire!='Actif')''',(id_bien,))
               if l['id_locataire'] not in ids_prouves]
    return historiques, lacunes
