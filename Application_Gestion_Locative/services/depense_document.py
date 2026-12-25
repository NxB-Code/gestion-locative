"""Documentation retirée de la version publique."""
from db.core import get_db_context
from services.refus_metier import RefusMetier

def perimetre_document(conn, doc):
    """Documentation retirée de la version publique."""
    biens = {r[0] for r in conn.execute(
        "SELECT id_bien FROM document_biens WHERE id_document=?", (doc['id_document'],))}
    biens.update(r[0] for r in conn.execute(
        """SELECT l.id_bien_affecte FROM document_locataires dl
           JOIN locataires l ON l.id_locataire=dl.id_locataire WHERE dl.id_document=?""",
        (doc['id_document'],)) if r[0])
    if doc['type_entite'] in ('bien', 'assurance', 'regularisation') and doc['id_entite']:
        biens.add(doc['id_entite'])
    if doc['type_entite'] == 'locataire':
        loc = conn.execute('SELECT id_bien_affecte FROM locataires WHERE id_locataire=?',
                           (doc['id_entite'],)).fetchone()
        if loc and loc[0]:
            biens.add(loc[0])
    relations = []
    for identifiant in sorted(biens):
        bien = conn.execute('SELECT id_bien,id_societe FROM biens WHERE id_bien=?',
                            (identifiant,)).fetchone()
        if bien:
            relations.append((bien[0], bien[1]))

    societe = doc['id_entite'] if doc['type_entite'] == 'societe' and not biens else None
    return relations, societe

def valider_piece(conn, identifiant, id_societe, id_bien, ancien=None):
    if not identifiant:
        return None
    doc = conn.execute('SELECT * FROM documents WHERE id_document=?', (identifiant,)).fetchone()
    if not doc:
        raise RefusMetier('Pièce introuvable. Choisissez une pièce classée ou retirez explicitement le lien.')
    doc = dict(doc)
    if (doc.get('archive') or doc.get('statut') == 'Archive') and identifiant != ancien:
        raise RefusMetier('Cette pièce est archivée. Choisissez une pièce active.')
    relations, societe = perimetre_document(conn, doc)
    compatible = bool(id_societe) and (
        societe == id_societe or any(s == id_societe and (not id_bien or b == id_bien)
                                    for b, s in relations))
    if not compatible:
        raise RefusMetier('Pièce incompatible avec la société ou le bien de la dépense. '
                         'Choisissez une autre pièce ou retirez explicitement le lien ; aucun rattachement déplacé.')
    return doc

TYPES_DOCUMENT_A_DEPENSE = (
    'Facture travaux',
    'Taxe foncière',
    'Appel de fonds',
    'Appel de fonds copropriété',
    'Appel de charges syndic',
    'Honoraires syndic',
)

def depense_du_document(id_document):
    """Documentation retirée de la version publique."""
    if not id_document:
        return None
    with get_db_context() as conn:
        ligne = conn.execute(
            'SELECT id_depense FROM depenses WHERE id_document_principal=? ORDER BY id_depense LIMIT 1',
            (id_document,)).fetchone()
    return ligne[0] if ligne else None

def bouton_depense_document(doc):
    """Documentation retirée de la version publique."""
    if not doc or doc.get('type_document') not in TYPES_DOCUMENT_A_DEPENSE:
        return None
    if doc.get('archive') or doc.get('statut') == 'Archive':
        return None
    identifiant = doc.get('id_document')
    if not identifiant or str(identifiant).startswith('DL-'):
        return None
    return {'id_depense': depense_du_document(identifiant)}

def preremplissage_depuis_document(id_document):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    sortie = dict(champs={}, messages=[], depense_existante=None)
    with get_db_context() as conn:
        ligne = conn.execute('SELECT * FROM documents WHERE id_document=?', (id_document,)).fetchone()
        if not ligne:
            sortie['messages'].append("Ce document n'existe pas : le formulaire est vide, vous pouvez saisir la dépense à la main.")
            return sortie
        doc = dict(ligne)
        if doc.get('archive') or doc.get('statut') == 'Archive':
            sortie['messages'].append("Ce document est archivé : le formulaire est vide, vous pouvez saisir la dépense à la main.")
            return sortie
        existante = conn.execute(
            'SELECT id_depense FROM depenses WHERE id_document_principal=? ORDER BY id_depense LIMIT 1',
            (id_document,)).fetchone()
        if existante:
            sortie['depense_existante'] = existante[0]
            return sortie
        relations, societe = perimetre_document(conn, doc)
    champs = {'id_document_principal': id_document}
    cents = doc.get('montant_cents')
    if isinstance(cents, int) and not isinstance(cents, bool) and cents > 0:
        champs['montant'] = '%d.%02d' % (cents // 100, cents % 100)
    else:
        sortie['messages'].append('à vérifier : montant absent de la fiche du document')

    brut = str(doc.get('date_emission') or '').strip()[:10]
    try:
        jour = _date.fromisoformat(brut)
        sortie['messages'].append(f"à vérifier : date de paiement (document daté du {jour.strftime('%d/%m/%Y')})")
    except ValueError:
        sortie['messages'].append('à vérifier : date absente de la fiche du document')
    if relations:
        champs['id_bien'], champs['id_societe'] = relations[0]
    elif societe:
        champs['id_societe'] = societe
    numero = (doc.get('numero_piece') or '').strip()
    if numero:
        champs['reference'] = numero
    else:
        sortie['messages'].append('à vérifier : numéro de facture absent de la fiche du document')
    libelle = ' '.join(p for p in ((doc.get('type_document') or '').strip(), numero) if p)
    if libelle:
        champs['libelle'] = libelle
    sortie['champs'] = champs
    return sortie

def etat_piece(doc):
    """Documentation retirée de la version publique."""
    import os
    from routes.documents import _resoudre_chemin_document_niveau3, chemin_document_confine
    if not doc:
        return None, 'Pièce introuvable'
    if doc.get('archive') or doc.get('statut') == 'Archive':
        return None, 'Pièce archivée — lien conservé'
    if doc.get('chemin_fichier_absolu'):
        chemin = _resoudre_chemin_document_niveau3(doc)
    else:
        try:
            chemin = chemin_document_confine(doc.get('chemin_fichier') or '')
        except ValueError:
            chemin = None
    if not chemin or not os.path.isfile(chemin):
        return None, 'Fichier absent ou inaccessible — lien conservé'
    return chemin, ''

def contexte_pieces(identifiant=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        docs = [dict(r) for r in conn.execute('SELECT * FROM documents ORDER BY nom_affiche, id_document')]
        choix = []
        courant = None
        for doc in docs:
            cle = doc['id_document']
            if cle == identifiant:
                chemin, alerte = etat_piece(doc)
                courant = dict(doc, accessible=bool(chemin), alerte=alerte)
            if doc.get('archive') or doc.get('statut') == 'Archive':
                if cle != identifiant:
                    continue
            relations, societe = perimetre_document(conn, doc)
            perimetre = ', '.join(f'{s} / {b}' for b, s in relations) or societe or 'Non classée'
            choix.append(dict(id_document=cle,
                              libelle=f"{doc.get('nom_affiche') or doc.get('nom_fichier') or cle} [{cle}] — {perimetre}"))
        if identifiant and courant is None:
            courant = dict(id_document=identifiant, accessible=False, alerte='Pièce introuvable — lien conservé')
            choix.append(dict(id_document=identifiant, libelle=f'{identifiant} — introuvable'))
    return dict(pieces_classees=choix, piece_principale=courant)
