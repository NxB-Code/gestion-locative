"""Documentation retirée de la version publique."""
import re

CLE_QR = 'quittance_qr'

CLE_DISPOSITION = 'quittance_disposition'
DISPOSITION_COTE_A_COTE = 'cote_a_cote'
DISPOSITION_FENETRE = 'fenetre'
DISPOSITIONS = (DISPOSITION_COTE_A_COTE, DISPOSITION_FENETRE)
DISPOSITION_DEFAUT = DISPOSITION_COTE_A_COTE
PREFIXE_ANNULATION = 'ANN-'

def numero_affiche(numero_stocke, id_locataire, mois=None, annee=None, trimestre=None, prefixe='Q'):
    """Documentation retirée de la version publique."""
    if numero_stocke is not None and not str(numero_stocke).strip():
        return ''
    if id_locataire is None or str(id_locataire).strip() == '':
        return ''
    if trimestre not in (None, '') and annee not in (None, ''):
        corps = f'{prefixe}-{annee}-T{trimestre}-L{id_locataire}'
    elif mois:
        corps = f'{prefixe}-{mois}-L{id_locataire}'
    else:
        return ''
    if numero_stocke is not None and str(numero_stocke).strip().startswith(PREFIXE_ANNULATION):
        return PREFIXE_ANNULATION + corps
    return corps

_ID_LOCATAIRE_IMPRIME = r'([^\s,;:()]*[^\s,;:().])'
_NUMERO_IMPRIME_MENSUEL = re.compile(r'(Q-\d{4}-\d{2}-)L' + _ID_LOCATAIRE_IMPRIME, re.IGNORECASE)
_NUMERO_IMPRIME_COMPLET = re.compile(
    r'(?:ANN-)?Q-(\d{4})-(?:(\d{2})|T([1-4]))-L' + _ID_LOCATAIRE_IMPRIME, re.IGNORECASE)

def remplacer_numeros_imprimes(texte):
    """Documentation retirée de la version publique."""
    if not texte:
        return ''
    return _NUMERO_IMPRIME_MENSUEL.sub(r'\1\2', str(texte))

def numeros_imprimes_mensuels(texte):
    """Documentation retirée de la version publique."""
    return [(m.group(0), m.group(1) + m.group(2)) for m in _NUMERO_IMPRIME_MENSUEL.finditer(str(texte or ''))]

def motifs_numero_stocke(texte):
    """Documentation retirée de la version publique."""
    trouve = _NUMERO_IMPRIME_COMPLET.fullmatch(str(texte or '').strip())
    if not trouve:
        return []
    annee, mois, trimestre, id_locataire = trouve.groups()
    if mois is not None:
        mois_liste = [int(mois)]
    else:
        premier = (int(trimestre) - 1) * 3 + 1
        mois_liste = [premier, premier + 1, premier + 2]
    return [f'Q-{annee}-{m:02d}-{id_locataire}' for m in mois_liste if 1 <= m <= 12]

def _champ(ligne, cle):
    """Documentation retirée de la version publique."""
    try:
        return ligne[cle]
    except (KeyError, IndexError, TypeError):
        return None

def numero_affiche_flux(flux):
    """Documentation retirée de la version publique."""
    stocke = _champ(flux, 'numero_quittance')
    return numero_affiche('' if stocke is None else stocke, _champ(flux, 'id_locataire'),
                          mois=_champ(flux, 'mois_facturation'))

def numero_affiche_trimestre(id_locataire, annee, trimestre):
    """Documentation retirée de la version publique."""
    return numero_affiche(None, id_locataire, annee=annee, trimestre=trimestre)

def reglage_quittance_qr(id_societe):
    """Documentation retirée de la version publique."""
    from db.operations import get_parametre
    return str(get_parametre(CLE_QR, '0', id_societe)).strip() == '1'

def qr_et_code_quittance(id_societe, donnees_qr, cle_secrete, base_url):
    """Documentation retirée de la version publique."""
    if not reglage_quittance_qr(id_societe):
        return None, ''
    import pdf_service
    return (pdf_service.generer_qr_authenticite(donnees_qr, cle_secrete, base_url),
            pdf_service.calculer_code_verification(donnees_qr, cle_secrete))

def reglage_quittance_disposition(id_societe):
    """Documentation retirée de la version publique."""
    from db.operations import get_parametre
    valeur = str(get_parametre(CLE_DISPOSITION, DISPOSITION_DEFAUT, id_societe)).strip()
    return valeur if valeur in DISPOSITIONS else DISPOSITION_DEFAUT

def mois_du_trimestre(annee, trimestre):
    """Documentation retirée de la version publique."""
    premier = (int(trimestre) - 1) * 3 + 1
    return tuple(f'{int(annee):04d}-{m:02d}' for m in (premier, premier + 1, premier + 2))

def solde_anterieur(ventilation, premier_mois):
    """Documentation retirée de la version publique."""
    if ventilation is None:
        return None
    if ventilation.mois_reprise and premier_mois < ventilation.mois_reprise:
        return None
    avant = [m for m in ventilation.mois if m.mois < premier_mois]
    return avant[-1].solde_apres if avant else ventilation.solde_ouverture

def solde_apres_periode(ventilation, dernier_mois):
    """Documentation retirée de la version publique."""
    if ventilation is None:
        return None
    if ventilation.mois_reprise and dernier_mois < ventilation.mois_reprise:
        return None
    jusque = [m for m in ventilation.mois if m.mois <= dernier_mois]
    return jusque[-1].solde_apres if jusque else ventilation.solde_ouverture

def solde_anterieur_locataire(id_locataire, premier_mois, *, conn=None):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    return solde_anterieur(ventiler_chaine_locataire(id_locataire, conn=conn), premier_mois)

STATUT_REGULARISE = 'Régularisé'

def regularisations_a_imprimer(id_locataire, premier_mois, dernier_mois):
    """Documentation retirée de la version publique."""
    sql = ("SELECT annee, ecart FROM regularisations_charges "
           "WHERE id_locataire = ? AND statut = ? AND (archive = 0 OR archive IS NULL) AND ecart IS NOT NULL "
           "AND substr(date_reg, 1, 7) BETWEEN ? AND ? ORDER BY date_reg, annee, id_reg")
    from db.core import fetchall
    lignes = fetchall(sql, (id_locataire, STATUT_REGULARISE, premier_mois, dernier_mois))
    return [{'annee': int(l['annee']), 'ecart': int(l['ecart'])} for l in lignes]

MOIS_EN_LETTRES = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre',
                   'novembre', 'décembre')
MOIS_AVEC_ELISION = ('avril', 'août', 'octobre')
TITRE_QUITTANCE = 'Quittance de loyer'
TITRE_RECU_PARTIEL = 'Reçu de paiement partiel'
TITRE_AVIS = "Avis d'échéance de loyer"

def mois_en_lettres(mois):
    """Documentation retirée de la version publique."""
    try:
        annee, numero = str(mois).split('-')[:2]
        rang = int(numero)
        if not 1 <= rang <= 12:
            return ''
        return f'{MOIS_EN_LETTRES[rang - 1]} {int(annee):04d}'
    except ValueError:
        return ''

def nom_du_mois(mois):
    """Documentation retirée de la version publique."""
    return mois_en_lettres(mois).split(' ')[0]

def titre_document_mensuel(code, mois):
    """Documentation retirée de la version publique."""
    if code == 'avis':
        base = TITRE_AVIS
    else:
        base = TITRE_QUITTANCE if code == 'quittance' else TITRE_RECU_PARTIEL
    lettres = mois_en_lettres(mois)
    if not lettres:
        return base
    liaison = "d'" if nom_du_mois(mois) in MOIS_AVEC_ELISION else 'de '
    return f'{base} {liaison}{lettres}'

def libelle_mois_detail(mois):
    """Documentation retirée de la version publique."""
    nom = nom_du_mois(mois)
    if not nom:
        return ''
    return f"Mois d'{nom}" if nom in MOIS_AVEC_ELISION else f'Mois de {nom}'

def periode_mois_texte(mois):
    """Documentation retirée de la version publique."""
    import calendar
    lettres = mois_en_lettres(mois)
    if not lettres:
        return ''
    dernier_jour = calendar.monthrange(int(str(mois)[:4]), int(str(mois)[5:7]))[1]
    return f'Du 1er au {dernier_jour} {lettres}'

def date_jj_mm_aaaa(valeur):
    """Documentation retirée de la version publique."""
    from datetime import datetime
    texte = str(valeur or '').strip()
    try:
        return datetime.strptime(texte[:10], '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        return texte

MESSAGE_TAUX_SAISI_INVALIDE = ("Taux de TVA invalide : saisissez un pourcentage entre 0 et 100, avec au plus deux "
                               "décimales. Rien n'a été enregistré.")
MESSAGE_DOCUMENT_TAUX_INVALIDE = "Document non édité : le taux de TVA du bien est invalide. Corrigez-le sur la fiche du bien."

def tva_loyer_imprimee(loyer_ht, taux_pourcent):
    """Documentation retirée de la version publique."""
    from db.tva_loyers import tva_loyer_imprimee as _calcul
    return _calcul(loyer_ht, taux_pourcent)

def taux_tva_bien_valide(taux_pourcent):
    """Documentation retirée de la version publique."""
    from db.tva_loyers import taux_tva_bien_valide as _controle
    return _controle(taux_pourcent)

def taux_tva_saisi(brut):
    """Documentation retirée de la version publique."""
    from db.tva_loyers import taux_tva_saisi as _lecture
    return _lecture(brut)

def bien_taxe_a_taux_tva_invalide(conn, id_bien, flux=()):
    """Documentation retirée de la version publique."""
    if id_bien is None:
        return False
    bien = conn.execute("SELECT id_societe, taux_tva FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    taux = (bien['taux_tva'] or 0) if bien is not None else 0
    if taux == 0 or taux_tva_bien_valide(taux):
        return False
    from db.quittances_tva import _bail_habitation_sans_tva
    if _bail_habitation_sans_tva(conn, id_bien, list(flux)):
        return False
    from db.fiscal.tva_echeance import TAXE, contexte_tva_du_bien
    return contexte_tva_du_bien(conn, id_bien).statut == TAXE

def document_a_taux_tva_invalide(t):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    with get_db_context() as conn:
        bail = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?", (t.get('id_locataire'),)).fetchone()
        if bail is None:
            return False
        flux = conn.execute("SELECT loyer_hc_appele, charges_appelees, taux_tva_pdm, tva_appelee, tva_base_ht, remise_base, remise_taxe "
                            "FROM flux_financiers WHERE id_transaction = ?", (t.get('id_transaction'),)).fetchall()
        return bien_taxe_a_taux_tva_invalide(conn, bail['id_bien_affecte'], flux)

def montant_signe_fr(centimes):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    centimes = int(centimes or 0)
    return f'−{montant_fr(-centimes)}' if centimes < 0 else montant_fr(centimes)

def cases_bilan(ventilation, premier_mois, dernier_mois):
    """Documentation retirée de la version publique."""
    if ventilation is None:
        return None
    anterieur = solde_anterieur(ventilation, premier_mois)
    lignes = [m for m in ventilation.mois if premier_mois <= m.mois <= dernier_mois]
    periode = sum(m.appele_propre for m in lignes)
    encaisse = sum(m.encaisse_rattache for m in lignes)
    if anterieur is None:
        return {'solde_anterieur': None, 'periode': periode, 'total': periode, 'regle': encaisse, 'net': None}
    total = anterieur + periode
    solde_apres = solde_apres_periode(ventilation, dernier_mois)

    if any(m.encaisse_rattache < 0 for m in lignes):
        return {'solde_anterieur': anterieur, 'periode': periode, 'total': total, 'regle': encaisse, 'net': solde_apres}
    if solde_apres <= 0:
        net = solde_apres
    else:
        net = ventilation.reste_ouverture + sum(m.reste for m in ventilation.mois if m.mois <= dernier_mois)
    return {'solde_anterieur': anterieur, 'periode': periode, 'total': total, 'regle': total - net, 'net': net}

def forme_est_nom_propre(forme_juridique):
    """Documentation retirée de la version publique."""
    from db.formes_juridiques import nature_fiscale_entite, PERSONNE_PHYSIQUE
    return nature_fiscale_entite(forme_juridique) == PERSONNE_PHYSIQUE

def lot_hors_loi_1989(type_lot):
    """Documentation retirée de la version publique."""
    from db.nature_travaux import TYPES_LOT_LOCAL_NON_HABITATION, TYPES_LOT_SANS_USAGE_PAR_CONCEPTION
    return str(type_lot or '').strip() in TYPES_LOT_SANS_USAGE_PAR_CONCEPTION + TYPES_LOT_LOCAL_NON_HABITATION

def forme_en_toutes_lettres(forme_juridique):
    """Documentation retirée de la version publique."""
    if isinstance(forme_juridique, str) and ''.join(forme_juridique.split()).upper() == 'SCI':
        return 'Société civile immobilière'
    return forme_juridique

def intervalle_mois_texte(premier_libelle, dernier_libelle):
    """Documentation retirée de la version publique."""
    premier = str(premier_libelle).strip().lower()
    dernier = str(dernier_libelle).strip().lower()
    if premier == dernier:
        return premier
    return f'{liaison_premier_mois(premier)}{premier} à {dernier}'

def liaison_premier_mois(texte_mois):
    """Documentation retirée de la version publique."""
    mots = str(texte_mois).strip().lower().replace(',', ' ').split()
    return "d'" if mots and mots[0] in MOIS_AVEC_ELISION else 'de '

def avec_presentation_mensuelle(document, id_locataire, ventilation):
    """Documentation retirée de la version publique."""
    ligne = document.get('ligne')
    mois = getattr(ligne, 'mois', None)
    if not mois:
        return document
    bilan = cases_bilan(ventilation, mois, mois)
    solde = bilan['solde_anterieur'] if bilan else None
    reprise = getattr(ventilation, 'mois_reprise', None) if solde is None else None
    from db.frais_avances import cases_avec_frais, frais_du_document
    frais = frais_du_document(id_locataire, mois)
    return {**document, 'bilan': cases_avec_frais(bilan, frais), 'solde_anterieur': solde, **({'frais': frais} if frais else {}),
            'reprise_depuis': mois_en_lettres(reprise) if reprise else '',
            'solde_le': date_solde_periode(document, ventilation, mois),
            'dernier_versement_le': date_dernier_versement_periode(document, ventilation, mois),
            **({'libelles_charges_taxees': libelles_charges_taxees(ligne.id_transaction, [mois])} if ligne.tva else {})}

_ACCORDS_SOUMIS = {'provision': 'soumise', 'provisions': 'soumises', 'charges': 'soumises', 'forfait': 'soumis'}

def libelles_charges_taxees(id_transaction, mois_list):
    """Documentation retirée de la version publique."""
    from db.champs_quittance import lire_champs_fiches_quittance
    from db.core import get_db_context
    with get_db_context() as conn:
        bail = conn.execute("SELECT l.id_locataire, l.type_charges, l.mode_charges_commercial FROM flux_financiers f "
                            "JOIN locataires l ON l.id_locataire = f.id_locataire WHERE f.id_transaction = ?", (id_transaction,)).fetchone()
    libelle = lire_champs_fiches_quittance(bail['id_locataire'] if bail else None)['libelle_provisions']
    forfait = bail is not None and (bail['type_charges'] == 'Forfait' or bail['mode_charges_commercial'] == 'forfait_contractuel')
    if forfait and 'provision' in libelle.lower():
        libelle = 'Forfait de charges'
    accord = _ACCORDS_SOUMIS.get(libelle.split()[0].lower())
    periode = (f'{nom_du_mois(mois_list[0])} à {mois_en_lettres(mois_list[-1])}' if len(mois_list) == 3
               else mois_groupes_en_lettres(mois_list))
    return {False: f"{libelle}, {periode}, {f'{accord} à la TVA' if accord else 'avec TVA'}",
            True: f'Charges refacturées, {periode}, soumises à la TVA'}

def titre_document_trimestriel(code, annee, trimestre):
    """Documentation retirée de la version publique."""
    from db.loyers import nom_trimestre_court
    if code == 'avis':
        base = TITRE_AVIS
    else:
        base = TITRE_QUITTANCE if code == 'quittance' else TITRE_RECU_PARTIEL
    return f'{base} du {nom_trimestre_court(annee, trimestre)}'

def periode_trimestre_texte(annee, trimestre):
    """Documentation retirée de la version publique."""
    import calendar
    premier, _, dernier = mois_du_trimestre(annee, trimestre)
    dernier_jour = calendar.monthrange(int(annee), int(dernier[5:7]))[1]
    return f'Du 1er {nom_du_mois(premier)} au {dernier_jour} {mois_en_lettres(dernier)}'

def mois_groupes_en_lettres(mois_list):
    """Documentation retirée de la version publique."""
    par_annee = {}
    for mois in mois_list:
        if mois_en_lettres(mois):
            par_annee.setdefault(str(mois)[:4], []).append(nom_du_mois(mois))
    groupes = []
    for annee, noms in par_annee.items():
        debut = ', '.join(noms[:-1])
        groupes.append(f"{debut + ' et ' if debut else ''}{noms[-1]} {int(annee):04d}")
    return ' et '.join(groupes)

def mois_sans_paiement_texte(mois_list):
    """Documentation retirée de la version publique."""
    return ', '.join(mois_en_lettres(m) for m in mois_list if mois_en_lettres(m))

def provisions_du_trimestre(rangees, hors_base_par_flux=None):
    """Documentation retirée de la version publique."""
    presentes = [r for r in rangees if not r['hors_bail']]

    hors_base = hors_base_par_flux or {}

    def _part(r):
        return hors_base.get(r['ligne'].id_transaction, r['ligne'].charges)
    montants = [_part(r) for r in presentes]
    total = sum(montants)
    if len(presentes) == 3 and len(set(montants)) == 1:
        return {'total': total, 'mode': 'egales', 'unitaire': montants[0], 'detail': []}
    if len(presentes) <= 1:
        return {'total': total, 'mode': 'seul', 'unitaire': None, 'detail': []}
    detail = [{'mois': nom_du_mois(r['mois']), 'montant': _part(r),
               'jours': r['jours'].split(' : ')[-1] if r['jours'] else ''} for r in presentes]
    return {'total': total, 'mode': 'detail', 'unitaire': None, 'detail': detail}

def charges_taxees_du_trimestre(rangees, hors_base_par_flux):
    """Documentation retirée de la version publique."""
    lignes = [r['ligne'] for r in rangees if not r['hors_bail']]
    hors_base = hors_base_par_flux or {}
    parts = {m.id_transaction: m.charges - hors_base.get(m.id_transaction, m.charges) for m in lignes}
    if not any(parts.values()):
        return None
    reste = any(hors_base.get(m.id_transaction, m.charges) for m in lignes)
    return {**provisions_du_trimestre(rangees, parts), 'par_flux': parts,
            'libelle': libelles_charges_taxees(lignes[0].id_transaction, sorted({m.mois for m in lignes}))[reste]}

ORIGINE_CREDIT = 'credit'
ORIGINE_AVOIR = 'avoir'
ORIGINE_VERSEMENT = 'versement'

def _credit_d_ouverture(ventilation):
    """Documentation retirée de la version publique."""
    if ventilation.solde_ouverture < 0:
        return [[ORIGINE_CREDIT, '', -ventilation.solde_ouverture, '']]
    return []

def _fonds_du_flux(m):
    """Documentation retirée de la version publique."""
    lots = []
    if m.appele_propre < 0:
        lots.append([ORIGINE_AVOIR, '', -m.appele_propre, m.mois])
    if m.encaisse_rattache > 0:
        lots.append([ORIGINE_VERSEMENT, m.date_encaissement, m.encaisse_rattache, m.mois])
    return lots

def _file_de_parts(ventilation):
    """Documentation retirée de la version publique."""
    fonds = _credit_d_ouverture(ventilation)
    dettes = [[('O',), ventilation.solde_ouverture]] if ventilation.solde_ouverture > 0 else []
    parts = {}
    rang = 0
    for m in ventilation.mois:
        if m.appele_propre > 0:
            dettes.append([('L', m.id_transaction), m.appele_propre])
        fonds.extend(_fonds_du_flux(m))
        a_retirer = -m.encaisse_rattache if m.encaisse_rattache < 0 else 0
        while a_retirer and fonds:
            pris = min(a_retirer, fonds[-1][2])
            fonds[-1][2] -= pris
            a_retirer -= pris
            if not fonds[-1][2]:
                fonds.pop()
        if a_retirer:
            dettes.append([('R', m.id_transaction), a_retirer])
        while fonds and dettes:
            pris = min(fonds[0][2], dettes[0][1])
            rang += 1
            parts.setdefault(dettes[0][0], []).append((rang, fonds[0][0], fonds[0][1], pris, fonds[0][3]))
            fonds[0][2] -= pris
            dettes[0][1] -= pris
            if not fonds[0][2]:
                fonds.pop(0)
            if not dettes[0][1]:
                dettes.pop(0)
    return parts

def _parts_coherentes(ventilation, parts):
    """Documentation retirée de la version publique."""
    def somme(cle):
        return sum(p[3] for p in parts.get(cle, []))
    return (all(somme(('L', m.id_transaction)) == m.impute for m in ventilation.mois)
            and somme(('O',)) == sum(m.impute_ouverture for m in ventilation.mois))

def _parts_imputees(document, ventilation):
    """Documentation retirée de la version publique."""
    lignes = document.get('lignes')
    if lignes is None:
        lignes = [document['ligne']] if document.get('ligne') is not None else []
    if ventilation is None or not lignes:
        return None
    parts = _file_de_parts(ventilation)
    if not _parts_coherentes(ventilation, parts):
        return None
    ids = {m.id_transaction for m in lignes}
    choisies = sorted((p for cle, liste in parts.items() if cle[0] == 'L' and cle[1] in ids for p in liste),
                      key=lambda p: p[0])
    return [p[1:] for p in choisies]

def _plus_recent_versement(parts):
    """Documentation retirée de la version publique."""
    if any(origine == ORIGINE_VERSEMENT and not date for origine, date, _, _ in parts):
        return ''
    dates = [date for origine, date, _, _ in parts if origine == ORIGINE_VERSEMENT and date]
    return date_jj_mm_aaaa(max(dates)) if dates else ''

def versement_apres(document, ventilation, jour):
    """Documentation retirée de la version publique."""
    from datetime import date
    lignes = document.get('lignes')
    if lignes is None:
        lignes = [document['ligne']] if document.get('ligne') is not None else []
    if ventilation is None or not lignes:
        return None
    parts = _parts_imputees(document, ventilation)
    versees = [quand for origine, quand, _, _ in parts or () if origine == ORIGINE_VERSEMENT]
    lues = versees + [m.date_encaissement for m in lignes if m.versement_ouverture > 0]
    if parts is None or not all(versees):
        lues += [m.date_encaissement for m in (ventilation.mois if parts is None else lignes) if m.encaisse_rattache > 0]
    futures = []
    for texte in lues:
        try:
            quand = date.fromisoformat(str(texte or '')[:10])
        except ValueError:
            continue
        if quand > jour:
            futures.append(quand.isoformat())
    return max(futures, default=None)

def date_solde_periode(document, ventilation=None, dernier_mois=None):
    """Documentation retirée de la version publique."""
    if document.get('code') != 'quittance':
        return ''
    parts = _parts_imputees(document, ventilation)
    if not parts:
        return ''
    lignes = document.get('lignes')
    if lignes is None:
        lignes = [document['ligne']]
    dernier = dernier_mois or max(m.mois for m in lignes)
    origine, _, _, mois = parts[-1]
    if origine == ORIGINE_AVOIR and mois > dernier:
        return ''
    return _plus_recent_versement(parts)

date_solde_trimestre = date_solde_periode

def date_dernier_versement_periode(document, ventilation=None, dernier_mois=None):
    """Documentation retirée de la version publique."""
    if document.get('code') not in ('recu_partiel', 'recu_versement') or document.get('paye', 0) <= 0:
        return ''
    return _plus_recent_versement(_parts_imputees(document, ventilation) or [])

def avec_presentation_trimestrielle(data, ventilation, annee, trimestre):
    """Documentation retirée de la version publique."""
    document = data['document']
    premier, _, dernier = mois_du_trimestre(annee, trimestre)
    bilan = cases_bilan(ventilation, premier, dernier)
    solde = bilan['solde_anterieur'] if bilan else None
    reprise = getattr(ventilation, 'mois_reprise', None) if solde is None else None

    doc_tva = data.get('doc_tva') or {}
    hors_base = doc_tva.get('hors_base_par_flux') if doc_tva.get('affichee') else None
    presentation = {

        'titre': (document.get('titre') or '') if document['code'] == 'aucun'
                 else titre_document_trimestriel(document['code'], annee, trimestre),
        'periode': periode_trimestre_texte(annee, trimestre),
        'bilan': bilan,
        'reprise_depuis': mois_en_lettres(reprise) if reprise else '',
        'libelles_mois': {r['mois']: libelle_mois_detail(r['mois']) for r in data.get('lignes_trimestre', [])},
        'solde_le': date_solde_periode(document, ventilation, dernier),
        'dernier_versement_le': date_dernier_versement_periode(document, ventilation, dernier),
        'provisions': provisions_du_trimestre(data['lignes_trimestre'], hors_base),
        'charges_taxees': charges_taxees_du_trimestre(data['lignes_trimestre'], hors_base),
        'mois_attestes': mois_groupes_en_lettres(document['mois_cites']),
        'mois_sans_paiement': mois_sans_paiement_texte(document['mois_sans_paiement']),
    }
    return {**data, 'presentation': presentation}
