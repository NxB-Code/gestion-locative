"""Documentation retirée de la version publique."""
import io
import logging
from datetime import date
from helpers import montant_fr, nombre_fr
from services import validite_dpe as _validite
from services.validite_dpe import _date_iso, est_dpe_individuel, evaluer_validite_dpe
from services.decence_energetique import classe_interdite, message_interdiction
from services.refus_metier import RefusMetier

DATE_LOI_2023_668 = date(2023, 7, 29)

def date_conclusion_bail(loc):
    try:
        return date.fromisoformat(loc.get('date_signature') or '')
    except (ValueError, TypeError):
        raise RefusMetier("Renseignez une date de conclusion du bail valide avant génération.")

CONSIGNE_IMPORT = (" Un bail déjà signé (acte antérieur à aujourd'hui) s'enregistre par « Importer un bail signé », "
                   "dans les Baux du locataire.")

def acte_anterieur_a_aujourd_hui(acte):
    """Documentation retirée de la version publique."""
    acte = _date_iso(acte)
    return acte is not None and acte < _validite.aujourd_hui()

def valider_reglementaire_bail(id_bien, bien, dpe, loc=None):
    """Documentation retirée de la version publique."""
    if not id_bien:
        return None
    contexte = construire_contexte_bail(loc or bien)
    if contexte['is_parking'] and (loc or {}).get('parking_sans_chauffage_refroidissement') is True:
        return None

    if contexte['is_parking'] and contexte['type_lot'].lower() in ('cave', 'cellier'):
        return None
    acte = _date_iso((loc or {}).get('date_signature'))
    historique = acte_anterieur_a_aujourd_hui(acte)
    if not dpe:
        message = "DPE manquant. Un DPE valide est obligatoire pour signer un bail."
        return message + (CONSIGNE_IMPORT if historique else '')
    if not est_dpe_individuel(dpe):
        piece = dpe.get('nom_affiche') or dpe.get('nom_fichier') or dpe.get('id_document') or 'pièce DPE'
        return (f"DPE individuel non confirmé ({piece}) : le type du document est celui d'un DPE collectif "
                "ou de copropriété. Si cette pièce est bien le DPE du logement, corrigez son type dans la "
                "fiche du document ; sinon ajoutez le DPE individuel du logement.")

    classe = (bien.get('dpe_classe') or '').strip().upper()
    territoire = (loc or {}).get('territoire_irl')
    interdit, effet = classe_interdite(classe, acte or _validite.aujourd_hui(), territoire)
    if interdit:
        return message_interdiction(classe, effet, territoire)

    validite = evaluer_validite_dpe(dpe, (loc or {}).get('date_signature'))
    if validite['statut'] != 'valide':
        piece = dpe.get('nom_affiche') or dpe.get('nom_fichier') or dpe.get('id_document') or 'DPE retenu'
        libelle = 'expiré' if validite['statut'] == 'expire' else 'de validité inconnue'
        if historique:

            detail = {
                'posterieur': "le DPE retenu a été émis après la date de l'acte.",
                'emission': "la date d'émission du DPE n'est pas exploitable.",
                'echeance_saisie': "l'échéance saisie du DPE n'est pas exploitable.",
            }.get(validite.get('cause'), validite['motif'])
            return f"DPE {libelle} ({piece}) à la date de l'acte : {detail}" + CONSIGNE_IMPORT
        if validite['statut'] == 'expire':
            champ = "Date d'expiration" if validite.get('cause') == 'saisie' else "Date d'émission"
            geste = (f" Si la date saisie est fausse, corrigez le champ « {champ} » dans la fiche du document ; "
                     "sinon ajoutez un DPE récent du logement.")
        else:
            geste = {
                'acte': " Renseignez la date de conclusion du bail.",
                'echeance_saisie': " Corrigez ou videz le champ « Date d'expiration » dans la fiche du document DPE.",
            }.get(validite.get('cause'),
                  " Renseignez le champ « Date d'émission » dans la fiche du document DPE.")
        return f"DPE {libelle} ({piece}). {validite['motif']}{geste}"
    return None

NOMS_INDICES_CONTRAT = {
    'IRL': "l'Indice de Référence des Loyers (IRL)",
    'ILC': "l'Indice des Loyers Commerciaux (ILC)",
    'ILAT': "l'Indice des Loyers des Activités Tertiaires (ILAT)",
    'ICC': "l'Indice du Coût de la Construction (ICC)",
}

def indice_du_contrat(loc, references=None, parking_seul=False):
    """Documentation retirée de la version publique."""
    from db.deduction_loi import famille_regime, refus_indice, COMMERCIAL
    regime = loc.get('regime_location')
    fiche = loc.get('indice_type_commercial') if famille_regime(regime) == COMMERCIAL else ''
    indice = ((references or {}).get('indice') or fiche or loc.get('indice_revision') or '').strip()
    if parking_seul and indice == 'IRL':
        return ''
    return '' if refus_indice(regime, loc.get('type_lot'), indice) else indice

CLAUSE_NON_INDEXE = ("Le loyer n'est pas indexé : il ne change pas pendant la durée du contrat, sauf accord écrit des deux "
                     "parties.")

CLAUSE_NON_INDEXE_369 = ("Le loyer n'est pas indexé. Le bailleur ou le locataire peut en demander la révision, trois ans au "
                         "moins après l'entrée dans les lieux ou après le point de départ du bail renouvelé, puis tous les "
                         "trois ans (articles L. 145-37 et L. 145-38 du Code de commerce).")

def clause_revision(indice, parking, periodicite='Annuelle', forfait_revise=False, regime=''):
    """Documentation retirée de la version publique."""
    if indice == 'Aucun':
        from db.deduction_loi import est_precaire
        return 'Révision du loyer', CLAUSE_NON_INDEXE if parking or est_precaire(regime) else CLAUSE_NON_INDEXE_369
    nom = NOMS_INDICES_CONTRAT.get(indice)
    if parking:
        source = f"{nom} publié par l'INSEE" if nom else "l'indice prévu au contrat : à préciser"
        sujet = 'Le loyer et le forfait de charges sont révisés' if forfait_revise else 'Le loyer est révisé'
        return ('Révision du loyer',
                f'{sujet} chaque année à la date anniversaire du contrat, selon la variation de {source}.')
    trimestre = periodicite == 'Trimestrielle'
    titre = 'Révision trimestrielle du loyer' if trimestre else 'Révision annuelle du loyer'
    frequence = 'chaque trimestre' if trimestre else 'chaque année'
    source = nom or "l'indice prévu au contrat : à préciser"
    return (titre + (f' ({indice})' if nom else ''),
            f'Le loyer sera révisé {frequence} à la date anniversaire du bail, dans les limites des articles L. 112-1 et '
            f'L. 112-2 du Code monétaire et financier, sur la base de la variation de {source}.')

def construire_contexte_bail(loc):
    """Documentation retirée de la version publique."""
    type_lot   = (loc.get('type_lot')         or 'Appartement')
    regime_loc = (loc.get('regime_location')  or 'Vide')
    meuble      = (regime_loc == 'Meublé')

    is_parking = (type_lot.lower() in ('parking', 'garage', 'box', 'cave', 'cellier')
                  and loc.get('contexte_stationnement') == 'autonome')
    from db.revision_irl import est_regime_commercial
    is_commercial = est_regime_commercial(regime_loc) or type_lot.lower() in ('local commercial', 'bureau', 'entrepôt', 'entrepot')

    if is_parking:
        meuble = False
        is_commercial = False
    return {
        'type_lot': type_lot,
        'regime_loc': regime_loc,
        'meuble': meuble,
        'is_parking': is_parking,
        'is_commercial': is_commercial,
        'zone_tendue': bool(loc.get('zone_tendue')) and not is_parking and not is_commercial,
        'has_garant': bool(loc.get('garant_nom')),
        'forfait': (loc.get('type_charges') == 'Forfait'),
    }

MESSAGE_SANS_MODELE = "Le logiciel n'a pas de modèle pour ce régime : employez le vôtre."

def sans_modele(loc):
    """Documentation retirée de la version publique."""
    from db.deduction_loi import est_mobilite, est_precaire
    regime = loc.get('regime_location')
    refuse = (est_precaire(regime) or est_mobilite(regime)) and not construire_contexte_bail(loc)['is_parking']
    return MESSAGE_SANS_MODELE if refuse else ''

def ajouter_trace_authenticite_docx(doc, donnees_document, base_url='', secret_key=''):
    """Documentation retirée de la version publique."""
    import base64
    from docx.shared import Cm, Pt, RGBColor
    from pdf_service import calculer_code_verification, generer_qr_authenticite

    try:
        qr_base64 = generer_qr_authenticite(donnees_document, secret_key, base_url)
        code = calculer_code_verification(donnees_document, secret_key)
    except Exception as exc:  # noqa: BLE001
        logging.warning("trace authenticite DOCX indisponible: %s", exc)
        return ''

    if not qr_base64:
        return code

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    run = p.add_run(
        "Document authentifié par Gestion Locative. "
        f"Code de vérification : {code}. "
        "Scannez le QR code pour vérifier que ce document vient du logiciel."
    )
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    try:
        doc.add_picture(io.BytesIO(base64.b64decode(qr_base64)), width=Cm(2.0))
    except Exception as exc:  # noqa: BLE001
        logging.warning("image QR DOCX indisponible: %s", exc)
    return code

def generer_docx_bail(loc, bien, id_locataire, filename_suffix='', base_url='', secret_key=''):
    """Documentation retirée de la version publique."""
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    today_str  = date.today().strftime('%d/%m/%Y')
    ctx = construire_contexte_bail(loc)
    type_lot      = ctx['type_lot']
    regime_loc    = ctx['regime_loc']
    meuble        = ctx['meuble']
    is_parking    = ctx['is_parking']
    is_commercial = ctx['is_commercial']
    zone_tendue   = ctx['zone_tendue']
    has_garant    = ctx['has_garant']
    forfait       = ctx['forfait']

    if not is_parking and not is_commercial:
        date_conclusion = date_conclusion_bail(loc)

    doc = Document()

    for section in doc.sections:
        section.top_margin    = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin   = Cm(2.5)
        section.right_margin  = Cm(2.5)

    def add_heading(text, level=1):
        p = doc.add_heading(text, level=level)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        for run in p.runs:
            run.font.color.rgb = RGBColor(0x1a, 0x20, 0x35)
        return p

    def add_field(label, value):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        run_lbl = p.add_run(label + ' : ')
        run_lbl.bold = False
        run_lbl.font.size = Pt(9)
        run_lbl.font.color.rgb = RGBColor(0x88, 0x88, 0x88)
        run_val = p.add_run(str(value) if value else '—')
        run_val.bold = True
        run_val.font.size = Pt(10)

    def add_body(text):
        p = doc.add_paragraph(text)
        p.paragraph_format.space_after = Pt(4)
        for run in p.runs:
            run.font.size = Pt(9.5)
        return p

    def add_notice(text):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.space_after = Pt(6)
        shading = OxmlElement('w:shd')
        shading.set(qn('w:val'), 'clear')
        shading.set(qn('w:color'), 'auto')
        shading.set(qn('w:fill'), 'FFF8E1')
        p._p.get_or_add_pPr().append(shading)
        run = p.add_run(text)
        run.font.size = Pt(9)
        return p

    def add_subsection(title, body):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        r.bold = True
        r.font.size = Pt(9.5)
        add_body(body)

    def v(key, default='—'):
        val = loc.get(key)
        return str(val) if val else default

    def fmt_money(key):

        return montant_fr(round(float(loc.get(key) or 0)))

    if is_parking:
        titre_principal = 'CONTRAT DE LOCATION — STATIONNEMENT'
        sous_titre_legal = (f'Location d\'un emplacement de stationnement ({type_lot}) — '
                            'Code Civil art. 1714 et suivants')
    elif is_commercial:
        titre_principal = 'BAIL COMMERCIAL'
        sous_titre_legal = ('Bail à usage commercial, industriel ou artisanal — '
                            'Code de Commerce art. L145-1 et suivants')
    elif meuble:
        titre_principal = 'CONTRAT DE LOCATION MEUBLÉE'
        sous_titre_legal = 'Location meublée — loi n°89-462 du 6 juillet 1989, art. 25-3 à 25-11'
    else:
        titre_principal = 'CONTRAT DE LOCATION'
        sous_titre_legal = ("Location à usage d'habitation principale — logement vide — "
                            'loi n°89-462 du 6 juillet 1989')

    title = doc.add_heading(titre_principal, 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1a, 0x20, 0x35)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_run = subtitle.add_run(sous_titre_legal)
    sub_run.font.size = Pt(9)
    if zone_tendue:
        zt_run = subtitle.add_run('   ⚠ Zone tendue')
        zt_run.font.size = Pt(8)
        zt_run.bold = True
        zt_run.font.color.rgb = RGBColor(0x85, 0x64, 0x04)

    ref_p = doc.add_paragraph()
    ref_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ref_p.add_run(
        f"Réf. locataire : {v('id_locataire')}  |  Bien : {v('id_bien_affecte')}  |  Établi le : {today_str}"
    ).font.size = Pt(8)
    doc.add_paragraph()

    add_heading('Article 1 — Parties au contrat', level=1)
    add_heading('Le Bailleur', level=2)
    add_field('Dénomination sociale',   v('nom_societe'))
    add_field('Forme juridique',        v('forme_juridique'))
    add_field('Adresse du siège social',v('adresse_siege'))
    add_field('Représenté par',         v('representant_legal'))
    add_field('SIRET',                  v('siret'))

    add_heading('Le Locataire', level=2)
    add_field('Nom et prénom',  v('identite_complete'))
    add_field('Téléphone',      v('telephone'))
    add_field('Adresse email',  v('email_contact'))

    co_nom   = (loc.get('co_titulaire_nom')       or '').strip()
    co_email = (loc.get('co_titulaire_email')     or '').strip()
    co_tel   = (loc.get('co_titulaire_telephone') or '').strip()
    if co_nom:
        add_heading('Le Co-titulaire', level=2)
        add_field('Nom et prénom', co_nom)
        if co_email:
            add_field('Adresse email', co_email)
        if co_tel:
            add_field('Téléphone', co_tel)
        add_body('ci-après désignés ensemble « le Locataire » (co-titulaires solidaires du bail)')

    if has_garant:
        add_heading('Le Garant (caution solidaire)', level=2)
        add_field('Identité',       v('garant_nom'))
        add_field('Type de caution',v('garant_type', 'Physique'))
        if loc.get('garant_email'):
            add_field('Email', v('garant_email'))
        if loc.get('garant_telephone'):
            add_field('Téléphone', v('garant_telephone'))
        if loc.get('garant_adresse'):
            add_field('Adresse', v('garant_adresse'))

    if is_parking:
        art2_titre = 'Article 2 — Désignation de l\'emplacement'
    elif is_commercial:
        art2_titre = 'Article 2 — Désignation des locaux'
    else:
        art2_titre = 'Article 2 — Désignation du logement'
    add_heading(art2_titre, level=1)
    add_field('Adresse complète', v('adresse_complete'))
    add_field('Type de bien',     v('type_lot'))
    add_field('Régime locatif',   v('regime_location'))
    surface = loc.get('surface_m2')
    if not is_parking:
        add_field('Surface (loi Carrez)',
                  f"{nombre_fr(surface, utiles=True)}\u00a0m²" if surface and float(surface) > 0 else 'Non renseignée')

    dpe = loc.get('dpe_classe')
    if dpe and not is_parking and not is_commercial:
        dpe_msgs = {
            'G': 'DPE classe G — ⚠ Passoire thermique. Interdiction de location depuis le 01/01/2025 (loi Élan).',
            'F': 'DPE classe F — ⚠ Interdiction de (re)location dès le 01/01/2028 (loi Élan).',
            'E': 'DPE classe E — Interdiction de (re)location dès le 01/01/2034 (loi Élan).',
        }
        dpe_msg = dpe_msgs.get(dpe, f'DPE classe {dpe}')
        add_notice(dpe_msg + ' Le dossier de diagnostic technique applicable doit être annexé au contrat ; vérifier les pièces effectivement remises (complétude non vérifiée).')

    if not is_parking and not is_commercial:
        annee_constr = loc.get('annee_construction') or 0
        nb_pieces    = loc.get('nb_pieces') or 0
        add_field('Époque de construction',
                  str(int(annee_constr)) if annee_constr and int(annee_constr) > 0 else 'Non renseignée')
        add_field('Nombre de pièces principales',
                  str(int(nb_pieces)) if nb_pieces and int(nb_pieces) > 0 else 'Non renseigné')
        add_field('Travaux depuis le dernier bail',
                  'Néant (aucun travaux réalisés depuis la dernière mise en location)')

    if zone_tendue:
        add_notice(
            "Zone tendue (loi du 6 juillet 1989, art. 17 et 18) : l'évolution du loyer à la relocation "
            'et au renouvellement du bail est encadrée.'
        )

    if is_parking:
        add_body(
            f'L\'emplacement est mis à la disposition du preneur à titre de stationnement uniquement. '
            f'Il est remis en l\'état décrit dans l\'état des lieux d\'entrée. '
            f'Toute utilisation à d\'autres fins (stockage de marchandises, activité professionnelle, habitation) est interdite.'
        )
    elif is_commercial:
        add_body(
            f'Les locaux sont donnés à bail à usage exclusivement commercial, industriel ou artisanal, '
            f'conformément à l\'activité déclarée par le preneur. Toute modification de la destination '
            f'des locaux devra faire l\'objet d\'un accord écrit préalable du bailleur.'
        )
    else:
        add_body(
            "Le logement est destiné à l'usage exclusif d'habitation principale du locataire. "
            "Il est loué avec les équipements et installations mentionnés dans l'état des lieux d'entrée annexé."
        )

    add_heading('Article 3 — Durée du contrat', level=1)
    add_field('Date de prise d\'effet',     v('date_entree_bail'))
    add_field('Date d\'expiration initiale', v('date_expiration_bail', 'Voir texte ci-dessous'))
    if not is_parking and not is_commercial:
        add_field('Révision — trimestre de référence', v('trimestre_irl_ref', 'Non défini'))

    if is_parking:
        add_body(
            'Le présent contrat est conclu pour une durée d\'un (1) mois, renouvelable par tacite '
            'reconduction mensuelle. Chaque partie peut y mettre fin avec un préavis d\'un (1) mois, '
            'notifié par lettre recommandée avec accusé de réception ou remise en main propre contre '
            'récépissé (Code civil, art. 1736 à 1738).'
        )
    elif is_commercial:
        add_body(
            'Le présent bail commercial est conclu pour une durée de neuf (9) ans à compter de la date '
            'de prise d\'effet, conformément à l\'article L145-4 du Code de commerce. '
            'Le preneur a la faculté de résilier à l\'expiration de chaque période triennale, soit tous '
            'les trois (3) ans, sous réserve d\'un préavis de six (6) mois donné par acte extrajudiciaire '
            'ou lettre recommandée avec accusé de réception.'
        )
    elif meuble:
        add_body(
            'Le présent bail est conclu pour une durée d\'un (1) an à compter de la date de prise d\'effet, '
            'conformément à l\'article 25-7 de la loi du 6 juillet 1989. À l\'échéance, il est renouvelé '
            'par tacite reconduction pour des périodes successives d\'un an, sauf congé donné dans les formes légales.'
        )
    else:
        add_body(
            'Le présent bail est conclu pour une durée de trois (3) ans à compter de la date de prise d\'effet, '
            'conformément à l\'article 10 de la loi du 6 juillet 1989. À l\'échéance, il est renouvelé '
            'par tacite reconduction pour des périodes successives de trois ans, sauf congé donné dans les formes légales.'
        )

    add_heading('Article 4 — Conditions financières', level=1)

    if not is_parking and not is_commercial:
        add_field('Montant du loyer acquitté par le précédent locataire',
                  'Premier bail (ou non renseigné)')
        add_field('Date de versement du dernier loyer',
                  'Premier bail (ou non renseigné)')
        add_field('Date de la dernière révision du loyer',
                  'Aucune révision enregistrée')

    table = doc.add_table(rows=4, cols=2)
    table.style = 'Table Grid'

    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    hdr = table.rows[0].cells
    hdr[0].text = 'Désignation'
    hdr[1].text = 'Montant mensuel (€)'
    for cell in hdr:
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)

    loyer_hc_cents = round(float(loc.get('loyer_hc_bail') or 0))
    charges_cents  = round(float(loc.get('charges_bail')  or 0))

    rows_data = [
        ('Loyer hors charges (loyer de base au bail)', montant_fr(loyer_hc_cents)),
        (
            'Forfait de charges (non régularisable)' if forfait
            else 'Provision sur charges récupérables (régularisation annuelle)',
            montant_fr(charges_cents)
        ),
        ('Total mensuel (loyer + charges)', montant_fr(loyer_hc_cents + charges_cents)),
    ]
    for i, (label, val) in enumerate(rows_data, start=1):
        table.rows[i].cells[0].text = label
        table.rows[i].cells[1].text = val
        for cell in table.rows[i].cells:
            for run in cell.paragraphs[0].runs:
                run.font.size = Pt(9)
        if i == 3:
            for cell in table.rows[i].cells:
                for run in cell.paragraphs[0].runs:
                    run.bold = True

    doc.add_paragraph()

    if is_parking:
        add_body(
            'Le loyer est payable mensuellement, d\'avance, au plus tard le 5 de chaque mois.'
            + (' Les charges sont fixées forfaitairement ; aucune régularisation ne sera effectuée.' if forfait else
               ' Une régularisation annuelle des charges sera effectuée sur présentation des justificatifs.')
        )
    elif forfait:
        add_body(
            'Le loyer est payable mensuellement, d\'avance, au plus tard le 5 de chaque mois. '
            'Les charges sont fixées forfaitairement ; aucune régularisation ne sera effectuée '
            '(bail meublé, art. 25-10, 2°, loi 89-462).'
        )
    else:
        add_body(
            'Le loyer est payable mensuellement, d\'avance, au plus tard le 5 de chaque mois. '
            'Une régularisation annuelle des charges sera effectuée sur présentation des justificatifs, '
            'un mois au moins avant la date de régularisation (art. 23 loi 89-462).'
        )

    if is_parking or is_commercial:
        references = loc.get('references_indexation') or {}
        add_subsection(*clause_revision(indice_du_contrat(loc, references, is_parking), is_parking,
                                        loc.get('periodicite_revision') or 'Annuelle',
                                        bool(references.get('forfait_revise')), loc.get('regime_location')))
    else:
        add_subsection(
            'Révision annuelle du loyer (IRL)',
            f"Conformément à l'article 17-1 de la loi du 6 juillet 1989, le loyer sera révisé chaque année "
            f'à la date anniversaire du bail, sur la base de la variation de l\'Indice de Référence des Loyers (IRL) '
            f'publié trimestriellement par l\'INSEE. '
            f'L\'indice de référence retenu est celui du {v("trimestre_irl_ref", "trimestre précisé au bail")}. '
            f"Le bailleur dispose d'un délai d'un (1) an pour en demander l'application ; "
            f'passé ce délai, le droit à révision est perdu pour l\'année concernée (art. 17-1, I, alinéa 3, de la loi du 6 juillet 1989).'
        )

    add_heading('Article 5 — Dépôt de garantie', level=1)
    add_field('Montant versé à l\'entrée', fmt_money('depot_garantie'))
    nb_mois = loc.get('nb_mois_dg') or 1
    add_field('Équivalent', f"{nombre_fr(nb_mois, utiles=True)} mois de loyer HC")
    add_field('Versé le', v('date_entree_bail'))
    if is_parking or is_commercial:
        add_body("Le dépôt de garantie est soumis aux conditions contractuelles convenues entre les parties. "
                 "Les conditions et le délai de restitution sont à préciser dans les clauses particulières ; "
                 "les délais et majorations de l'article 22 de la loi du 6 juillet 1989 ne sont pas appliqués par ce modèle.")
    else:
        add_body(
            'Conformément à l\'article 22 de la loi du 6 juillet 1989, le dépôt de garantie sera restitué '
            'dans un délai d\'un (1) mois suivant la remise des clés si l\'état des lieux de sortie '
            'est conforme à l\'état des lieux d\'entrée, ou dans un délai de deux (2) mois '
            'en cas de dégradations constatées. Passé ce délai, le montant non restitué est majoré d\'une '
            'pénalité égale à 10 % du loyer mensuel HC par mois de retard commencé.'
        )

    add_heading('Article 6 — Obligations du bailleur', level=1)
    if is_parking:
        add_subsection('6.1 — Délivrance de l\'emplacement',
            'Le bailleur est tenu de délivrer l\'emplacement en bon état de fonctionnement, '
            'permettant son utilisation normale à usage de stationnement.')
        add_subsection('6.2 — Entretien des parties communes',
            'Le bailleur assure l\'entretien et la maintenance des installations communes '
            '(voiries, accès, éclairage) permettant l\'accès à l\'emplacement.')
        add_subsection('6.3 — Jouissance paisible',
            'Le bailleur garantit au preneur la jouissance paisible de l\'emplacement '
            '(art. 1721 du Code Civil).')
    elif is_commercial:
        add_subsection('6.1 — Délivrance des locaux',
            'Le bailleur est tenu de délivrer les locaux en bon état d\'entretien, '
            'permettant leur utilisation pour l\'activité déclarée du preneur '
            '(art. L145-40-1 Code de Commerce).')
        add_subsection('6.2 — Entretien et grosses réparations (art. 606 C. Civil)',
            'Le bailleur prend en charge les grosses réparations au sens de l\'article 606 du Code Civil, '
            'ainsi que toute réparation rendue nécessaire par la vétusté ou la force majeure. '
            'La répartition des travaux entre bailleur et preneur peut être modifiée par les dispositions '
            'expresses du présent bail.')
        add_subsection('6.3 — Jouissance paisible',
            'Le bailleur garantit au preneur la jouissance paisible des locaux et le garantit '
            'des vices ou défauts (art. 1721 du Code Civil).')
    else:
        add_subsection('6.1 — Délivrance d\'un logement décent',
            'Le bailleur est tenu de délivrer au locataire un logement décent ne laissant pas apparaître '
            'de risques manifestes pouvant porter atteinte à la sécurité physique ou à la santé '
            '(art. 6 loi 89-462, décret n°2002-120 du 30 janvier 2002).')
        add_subsection('6.2 — Entretien et réparations',
            'Le bailleur entretient les locaux en état de servir à l\'usage prévu et y fait toutes les réparations, '
            'autres que locatives, nécessaires à leur maintien en état et à leur entretien normal (art. 6 c loi 89-462).')
        add_subsection('6.3 — Jouissance paisible',
            'Le bailleur garantit au locataire la jouissance paisible du logement et le garantit '
            'des vices ou défauts (art. 1721 du Code Civil).')

    art7_titre = 'Article 7 — Obligations du preneur' if is_commercial else 'Article 7 — Obligations du locataire'
    add_heading(art7_titre, level=1)
    add_subsection('7.1 — Paiement du loyer et des charges',
        ('Le preneur est tenu de payer le loyer et les charges aux termes convenus. '
         'Tout retard de paiement peut entraîner l\'application d\'intérêts au taux légal en vigueur.')
        if is_parking or is_commercial else
        ('Le locataire est tenu de payer le loyer et les charges aux termes convenus (art. 7a loi 89-462). '
         'Tout retard de paiement peut entraîner l\'application d\'intérêts au taux légal en vigueur, '
         'sans préjudice des dispositions de la clause résolutoire.'))
    if is_parking:
        add_subsection('7.2 — Usage de l\'emplacement',
            'L\'emplacement est réservé au stationnement de véhicules à moteur. '
            'Tout stockage de marchandises, dépôt de matériaux, installation ou activité autre '
            'que le stationnement est strictement interdit. Le preneur est responsable '
            'des dommages causés à l\'emplacement ou aux parties communes.')
        add_subsection('7.3 — Entretien courant',
            'Le preneur assure le maintien en propreté de son emplacement. '
            'Il ne peut effectuer aucune transformation sans accord écrit préalable du bailleur.')
    elif is_commercial:
        add_subsection('7.2 — Destination des locaux et exploitation',
            'Le preneur s\'engage à exploiter personnellement les locaux conformément à la destination '
            'contractuelle. Tout changement de destination devra être autorisé par le bailleur. '
            'Le preneur ne peut pas céder son bail ou sous-louer sans accord écrit préalable du bailleur, '
            'sauf en cas de cession du fonds de commerce.')
        add_subsection('7.3 — Entretien courant et petites réparations',
            'Le preneur assure l\'entretien courant des locaux et effectue les petites réparations '
            'locatives. Il doit maintenir les locaux en bon état et rendre les lieux en fin de bail '
            'dans l\'état où il les a reçus, sauf vétusté normale.')
        add_subsection('7.4 — Assurance',
            'Le preneur est tenu de souscrire une assurance multirisques professionnelle couvrant '
            'les risques locatifs, les dommages aux locaux et sa responsabilité civile professionnelle. '
            'Il devra en justifier auprès du bailleur à toute demande.')
    else:
        add_subsection('7.2 — Assurance habitation obligatoire',
            "Le locataire est tenu de souscrire avant la remise des clés une assurance couvrant les risques "
            "locatifs (incendie, dégâts des eaux, explosion) et d'en justifier annuellement auprès du "
            "bailleur (art. 7g loi 89-462). À défaut, le bailleur peut contracter une assurance pour compte "
            "du locataire, dont la prime sera remboursée par ce dernier.")
        add_subsection('7.3 — Entretien courant et réparations locatives',
            "Le locataire assure l'entretien courant du logement et effectue les réparations locatives "
            "telles que définies par le décret n°87-712 du 26 août 1987. Il doit user paisiblement des locaux "
            "et ne peut effectuer de travaux de transformation sans accord écrit du bailleur.")
        add_subsection("7.4 — Usage exclusif d'habitation principale",
            "Le logement est destiné à l'usage exclusif d'habitation principale du locataire. "
            "Toute sous-location totale ou partielle est interdite sans accord écrit et préalable du bailleur. "
            "Aucune activité commerciale, artisanale ou professionnelle ne peut y être exercée.")
        if meuble:
            add_subsection('7.5 — Conservation du mobilier',
                "Le locataire s'engage à conserver en bon état le mobilier et les équipements mis à sa "
                "disposition selon l'inventaire annexé au présent contrat. Tout mobilier détérioré ou "
                "manquant lors de l'état des lieux de sortie pourra être déduit du dépôt de garantie.")

    add_heading('Article 8 — Préavis et résiliation', level=1)

    if is_parking:
        add_subsection('8.1 — Résiliation',
            'Chaque partie peut mettre fin au présent contrat avec un préavis d\'un (1) mois, '
            'notifié par lettre recommandée avec accusé de réception ou remise en main propre contre récépissé. '
            'En cas de non-paiement du loyer à son terme, le bailleur peut résilier le contrat après '
            'mise en demeure restée sans effet pendant 15 jours.')
    elif is_commercial:
        add_subsection('8.1 — Résiliation triennale par le preneur',
            'Le preneur a la faculté de résilier le bail à l\'expiration de chaque période triennale, '
            'sous réserve d\'un préavis de six (6) mois donné par acte extrajudiciaire ou lettre '
            'recommandée avec accusé de réception, avant l\'échéance triennale concernée '
            '(art. L145-4 Code de Commerce).')
        add_subsection('8.2 — Non-renouvellement par le bailleur',
            'Le bailleur peut refuser le renouvellement du bail au terme des neuf ans, sous réserve de '
            'payer une indemnité d\'éviction au preneur, sauf motif grave et légitime (art. L145-14). '
            'Le congé doit être notifié six (6) mois avant l\'échéance par acte extrajudiciaire.')
        add_subsection('8.3 — Clause résolutoire',
            'À défaut de paiement du loyer ou des charges à leur terme, le bail sera résilié de plein droit '
            'après commandement demeuré infructueux pendant un mois, sans préjudice de l\'indemnisation '
            'due au bailleur.')
    else:
        if meuble:
            bailleur_preavis = ('Le bailleur peut donner congé au moins trois (3) mois avant l\'échéance du bail, '
                'pour reprise du logement, vente ou motif légitime et sérieux (art. 25-8 loi 89-462).')
        else:
            bailleur_preavis = ('Le bailleur peut donner congé au moins six (6) mois avant l\'échéance du bail, '
                'pour reprise du logement, vente ou motif légitime et sérieux (art. 15-I loi 89-462).')
        add_subsection('8.1 — Congé donné par le bailleur',
            bailleur_preavis + " Le congé est notifié par lettre recommandée avec accusé de réception, "
            "acte d'un commissaire de justice ou remise en main propre contre récépissé.")

        if zone_tendue or meuble:
            preavis_loc = 'un (1) mois'
            preavis_detail = ''
            if zone_tendue:
                preavis_detail += ' (zone tendue — art. 15 loi 89-462)'
            if meuble:
                preavis_detail += ' (bail meublé — art. 25-8 loi 89-462)'
        else:
            preavis_loc = 'trois (3) mois'
            preavis_detail = " (réduit à 1 mois en cas de mutation professionnelle, perte d'emploi, " \
                             'motif de santé ou sur un logement situé en zone tendue)'
        add_subsection('8.2 — Congé donné par le locataire',
            f"Le locataire peut donner congé à tout moment, avec un préavis de {preavis_loc}{preavis_detail}, "
            f'notifié par lettre recommandée avec accusé de réception (art. 15-I loi 89-462). '
            f'Le délai court à compter de la réception du courrier par le bailleur.')

        delai_paiement = 'six semaines' if date_conclusion >= DATE_LOI_2023_668 else 'deux mois'
        add_subsection('8.3 — Clause résolutoire : paiement et dépôt de garantie',
            "En application de l'article 24 de la loi du 6 juillet 1989, à défaut de paiement "
            "du loyer ou des charges, ou de versement du dépôt de garantie, la clause ne peut "
            f"produire effet que {delai_paiement} après un commandement de payer demeuré infructueux. "
            "Sa mise en œuvre reste soumise à la procédure légale et aux pouvoirs du juge ; "
            "elle n'autorise aucune expulsion automatique.")
        add_subsection('8.4 — Clause résolutoire : assurance',
            "En application de l'article 7 g de la loi du 6 juillet 1989, la clause pour défaut "
            "d'assurance ne peut produire effet qu'un mois après un commandement de justifier "
            "l'assurance demeuré infructueux, sous réserve de la procédure légale et des pouvoirs du juge.")

    art_num = 9
    if has_garant:
        add_heading('Article 9 — Acte de cautionnement solidaire', level=1)
        garant_adresse_txt = f', demeurant {loc["garant_adresse"]}' if loc.get('garant_adresse') else ''
        add_body(
            f'{v("garant_nom")}{garant_adresse_txt}, se porte caution solidaire du locataire pour le '
            f'paiement de l\'ensemble des sommes dues en vertu du présent bail (loyer, charges, réparations '
            f'locatives, indemnités d\'occupation), jusqu\'à restitution des clés par le locataire. '
            f'En qualité de caution solidaire, le garant renonce au bénéfice de discussion et de division '
            f'(art. 2305 et 2306 du Code civil). '
            f'Le garant, personne physique, appose lui-même, à peine de nullité, la mention prévue à '
            f'l\'article 2297 du Code civil : il s\'engage à payer au bailleur ce que lui doit le locataire '
            f'en cas de défaillance de celui-ci, dans la limite d\'un montant en principal et accessoires '
            f'écrit en toutes lettres et en chiffres ; s\'il n\'y reconnaît pas cette renonciation, il '
            f'conserve les bénéfices de discussion et de division.'
        )
        add_body(
            'Le garant déclare avoir pris connaissance du présent contrat de bail, auquel il est annexé '
            'une copie du présent acte de cautionnement. Il reconnaît avoir reçu communication de l\'ensemble '
            'des informations nécessaires à son engagement'
            + ('.' if is_parking else ', conformément à l\'article 22-1 de la loi du 6 juillet 1989.')
        )
        art_num = 10

    add_heading(f'Article {art_num} — Clauses particulières', level=1)

    p = doc.add_paragraph('Néant — aucune clause particulière au présent contrat.')
    for run in p.runs:
        run.font.size = Pt(9)
        run.font.italic = True
        run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

    if co_nom:
        add_body(
            "Clause de solidarité — Les co-titulaires du présent bail sont tenus "
            "solidairement et indivisiblement de l'exécution de toutes les obligations "
            "résultant du bail, et notamment du paiement du loyer et des charges. "
            "Cette solidarité subsiste en cas de congé donné par l'un des co-titulaires, "
            "jusqu'à l'expiration du bail en cours, sauf accord contraire du bailleur."
        )

    add_heading(f'Article {art_num + 1} — Annexes', level=1)
    add_body('Pièces à annexer selon la situation : vérifier leur présence et leur remise effective avant signature (non vérifiées par ce modèle).')
    if is_parking:
        annexes = [
            'État des lieux d\'entrée (description de l\'emplacement, marques éventuelles)',
            'Plan de situation de l\'emplacement dans l\'ensemble immobilier (si disponible)',
        ]
    elif is_commercial:
        annexes = [
            'État des lieux d\'entrée contradictoire',
            'Dossier de Diagnostic Technique (DDT) si applicable (amiante, électricité, gaz)',
            'Règlement de copropriété ou d\'immeuble (si existant)',
            'État récapitulatif des charges et travaux des 3 derniers exercices (art. L145-40-2 Code de Commerce)',
        ]
    else:
        annexes = [
            'État des lieux d\'entrée contradictoire (décret n°2016-382 du 30 mars 2016)',
            'Notice d\'information relative aux droits et obligations des locataires et des bailleurs (arrêté du 29 mai 2015)',
            'Dossier de Diagnostic Technique (DDT) : DPE, ERP, ERNMT, état électrique/gaz, plomb, amiante',
        ]
        if meuble:
            annexes.append('Inventaire et état détaillé du mobilier')
        if zone_tendue:
            annexes.append('Attestation d\'encadrement des loyers (zone tendue)')
    if has_garant:
        annexes.append(f'Acte de cautionnement solidaire — {v("garant_nom")}')
    for item in annexes:
        p = doc.add_paragraph(style='List Bullet')
        p.add_run(item).font.size = Pt(9)

    loyer_ref_cents = int(bien.get('loyer_reference') or 0)
    if bien.get('zone_tendue') and loyer_ref_cents > 0:
        ref     = loyer_ref_cents / 100.0
        ref_maj_cents = int(bien.get('loyer_reference_majore') or 0)
        ref_maj = ref_maj_cents / 100.0 if ref_maj_cents > 0 else round(ref * 1.20, 2)
        compl   = int(bien.get('complement_loyer') or 0) / 100.0
        justif  = bien.get('justif_complement', '')

        p_enc = doc.add_paragraph()
        p_enc.add_run('Encadrement des loyers\u00a0: ').bold = True
        p_enc.add_run(
            f"Conform\u00e9ment aux dispositions de l\u2019article\u00a0140 de la loi n\u00b0\u20092018-1021 "
            f"du 23\u00a0novembre\u00a02018 (loi ELAN) et de l\u2019arr\u00eat\u00e9 pr\u00e9fectoral applicable, "
            f"le loyer de r\u00e9f\u00e9rence pour ce logement est de {montant_fr(loyer_ref_cents)} par mois "
            f"et le loyer de r\u00e9f\u00e9rence major\u00e9 est de {montant_fr(round(ref_maj * 100))} par mois."
        )
        if compl > 0:
            p_compl = doc.add_paragraph()
            p_compl.add_run(f"Un compl\u00e9ment de loyer de {montant_fr(round(compl * 100))} est appliqu\u00e9 ")
            if justif:
                p_compl.add_run(f"en raison de\u00a0: {justif}.")
            else:
                p_compl.add_run("(justification \u00e0 compl\u00e9ter).")

    doc.add_page_break()
    add_heading('Signatures', level=1)
    sig_intro = doc.add_paragraph(
        f'Fait à _________________________________, le {today_str}, en deux (2) exemplaires originaux '
        f'(un pour chaque partie), après lecture et approbation de chaque page.'
    )
    for run in sig_intro.runs:
        run.font.size = Pt(9)

    doc.add_paragraph()

    nb_cols_sig = 3 if co_nom else 2
    sig_table = doc.add_table(rows=4, cols=nb_cols_sig)
    sig_table.style = 'Table Grid'
    c_bail = sig_table.rows[0].cells[0]
    c_loc  = sig_table.rows[0].cells[1]
    c_bail.text = f'Le Bailleur\n{v("nom_societe", "")}\nReprésenté par {v("representant_legal", "…")}'
    c_loc.text  = f'Le Locataire\n{v("identite_complete")}\n '
    sig_header_cells = [c_bail, c_loc]
    if co_nom:
        c_co = sig_table.rows[0].cells[2]
        c_co.text = f'Le Co-titulaire\n{co_nom}\n '
        sig_header_cells.append(c_co)
    for cell in sig_header_cells:
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)

    for col_idx in range(nb_cols_sig):
        sig_table.rows[1].cells[col_idx].text = '\n\n\n'
        sig_table.rows[2].cells[col_idx].text = ' '
        note_cell = sig_table.rows[3].cells[col_idx]
        note_cell.text = 'Signature précédée de la mention « Lu et approuvé »'
        for run in note_cell.paragraphs[0].runs:
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

    if has_garant:
        doc.add_paragraph()
        sig_g = doc.add_table(rows=4, cols=1)
        sig_g.style = 'Table Grid'
        sig_g.rows[0].cells[0].text = f'Le Garant (caution solidaire)\n{v("garant_nom")}'
        for run in sig_g.rows[0].cells[0].paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)
        sig_g.rows[1].cells[0].text = '\n\n\n'
        sig_g.rows[2].cells[0].text = ' '
        note_g = sig_g.rows[3].cells[0]
        note_g.text = 'Signature précédée de la mention « Lu et approuvé — bon pour caution solidaire »'
        for run in note_g.paragraphs[0].runs:
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

    doc.add_paragraph()
    if is_parking:
        mention_txt = (
            'Contrat soumis aux dispositions du Code Civil (art. 1714 et suivants). '
            'Pas de régime légal spécial : les parties sont libres de fixer les conditions '
            'du bail sous réserve de l\'ordre public.'
        )
    elif is_commercial:
        from db.deduction_loi import est_precaire
        mention_txt = (
            'Bail soumis aux articles L145-1 et suivants du Code de Commerce. '

            + ('' if est_precaire(loc.get('regime_location')) else 'Révision triennale du loyer : art. L145-38. ')
            + 'Droit au renouvellement : art. L145-14. '
            'Indemnité d\'éviction : art. L145-14 et suivants.'
        )
    else:
        mention_txt = (
            'Contrat soumis à la loi n°89-462 du 6 juillet 1989 tendant à améliorer les rapports locatifs, '
            'modifiée par la loi ALUR n°2014-366 du 24 mars 2014 et la loi ÉLAN n°2018-1021 du 23 novembre 2018. '
            f'Révision du loyer : art. 17-1. Dépôt de garantie : art. 22. Préavis : art. {"25-8" if meuble else "15"}. '
            'Réparations locatives : décret n°87-712 du 26 août 1987.'
        )
        if zone_tendue:
            mention_txt += ' Zone tendue : art. 17 et 18.'
    mention_txt += f' Document généré automatiquement par Gestion Locative — {today_str}.'
    p_mention = doc.add_paragraph(mention_txt)
    p_mention.paragraph_format.space_before = Pt(10)
    for run in p_mention.runs:
        run.font.size = Pt(7.5)
        run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

    ajouter_trace_authenticite_docx(doc, {
        'type': 'bail_docx',
        'id': f"Bail-{id_locataire}-{loc.get('date_entree_bail') or today_str}",
        'id_locataire': id_locataire,
        'locataire': loc.get('identite_complete', ''),
        'id_bien': loc.get('id_bien_affecte') or loc.get('id_bien') or '',
        'date_debut': loc.get('date_entree_bail') or '',
        'date_fin': loc.get('date_expiration_bail') or '',
        'regime_location': regime_loc,
        'date_generation': today_str,
    }, base_url=base_url, secret_key=secret_key)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    date_bail = (loc.get('date_entree_bail') or date.today().isoformat()).replace('/', '-').replace(' ', '')
    suffix = f"_{filename_suffix}" if filename_suffix else ''
    filename = f"Bail_{id_locataire}_{date_bail}{suffix}.docx"

    return buf, filename
