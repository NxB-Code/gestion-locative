"""Documentation retirée de la version publique."""
import io
from datetime import date

from database import (
    calculer_score_sante,
    get_export_baux_filtre,
    get_export_biens_filtre,
    get_export_documents_filtre,
    get_export_etats_lieux,
    get_export_flux_filtre,
    get_export_historique_revisions,
    get_export_locataires_filtre,
    get_export_regularisations_filtre,
    get_export_releve_bancaire_filtre,
    get_export_sinistres_filtre,
    get_export_travaux_filtre,
)
from helpers import cents_to_euros
from db.loyers import statut_affiche_flux
from db.ventilation_loyers import appel_affiche_flux, remise_flux
from db.exports import get_export_societes, resoudre_perimetre_export

def generer_export_excel_global(filtres=None):
    """Documentation retirée de la version publique."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise ImportError("openpyxl non installe. Lancez : pip install openpyxl") from exc

    if filtres is None:
        filtres = {}
    filtres = resoudre_perimetre_export(filtres)

    filtre_societe = filtres.get('id_societe') or None
    filtre_bien = filtres.get('id_bien') or None
    filtre_locataire = filtres.get('id_locataire') or None
    filtre_bail = filtres.get('id_bail') or None
    filtre_date_debut = filtres.get('date_debut') or None
    filtre_date_fin = filtres.get('date_fin') or None

    wb = Workbook()

    header_fill = PatternFill('solid', start_color='1A2035')
    header_font = Font(bold=True, color='FFFFFF', name='Arial', size=9)
    title_font = Font(bold=True, name='Arial', size=11, color='1A2035')
    cell_font = Font(name='Arial', size=9)
    border_side = Side(style='thin', color='DDDDDD')
    thin_border = Border(bottom=border_side)
    even_fill = PatternFill('solid', start_color='F8F9FA')
    center = Alignment(horizontal='center', vertical='center')
    left = Alignment(horizontal='left', vertical='center', wrap_text=True)
    right = Alignment(horizontal='right', vertical='center')

    def style_header(ws, headers, col_widths=None):
        merges_to_remove = [m for m in ws.merged_cells.ranges if m.min_row == 1]
        for m in merges_to_remove:
            ws.unmerge_cells(str(m))
        ws.row_dimensions[1].height = 20
        for c, h in enumerate(headers, 1):
            cell = ws.cell(1, c, h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center
            cell.border = thin_border
        if col_widths:
            for c, w in enumerate(col_widths, 1):
                ws.column_dimensions[get_column_letter(c)].width = w

    def style_row(ws, row, even):
        for cell in ws[row]:
            cell.font = cell_font
            cell.alignment = left
            if even:
                cell.fill = even_fill

    ws = wb.active
    ws.title = 'Locataires'
    headers = [
        'ID',
        'Identite',
        'Co-titulaire',
        'Bien',
        'Email',
        'Telephone',
        'Entree bail',
        'Expiration bail',
        'Loyer HC (EUR)',
        'Charges (EUR)',
        'Total mensuel (EUR)',
        'Depot garantie (EUR)',
        'Statut',
        'Notes',
    ]
    widths = [14, 28, 26, 32, 26, 14, 12, 12, 12, 10, 14, 14, 12, 30]
    style_header(ws, headers, widths)
    locataires_rows = get_export_locataires_filtre(
        filtre_societe, filtre_bien, filtre_locataire
    )
    for i, l in enumerate(locataires_rows, 2):
        loyer = cents_to_euros(l['loyer_hc_indexe'] or l['loyer_hc_bail'] or 0)
        charges = cents_to_euros(l['charges_bail'] or 0)
        total = loyer + charges
        ws.append(
            [
                l['id_locataire'],
                l['identite_complete'],
                l.get('co_titulaire_nom') or '',
                l['adresse_complete'] or '',
                l['email_contact'] or '',
                l['telephone'] or '',
                l['date_entree_bail'] or '',
                l['date_expiration_bail'] or '',
                loyer,
                charges,
                total,
                cents_to_euros(l['depot_garantie'] or 0),
                l['statut_locataire'] or '',
                l['notes'] or '',
            ]
        )
        style_row(ws, i, i % 2 == 0)
    ws.freeze_panes = 'A2'

    ws2 = wb.create_sheet('Flux financiers')
    headers2 = [
        'ID Transaction',
        'Mois',
        'Locataire',
        'Bien',
        'Loyer HC appele (EUR)',
        'Charges appelees (EUR)',
        'Total appele (EUR)',
        'Total encaisse (EUR)',
        'Solde (EUR)',
        'Statut paiement',
        'Date encaissement',
        'Rapproche',
        'Remise accordée',
    ]
    widths2 = [22, 10, 26, 32, 14, 14, 14, 14, 10, 16, 14, 10, 14]
    style_header(ws2, headers2, widths2)
    flux_rows = get_export_flux_filtre(
        filtre_societe,
        filtre_bien,
        filtre_locataire,
        filtre_bail,
        filtre_date_debut,
        filtre_date_fin,
    )
    for i, f in enumerate(flux_rows, 2):
        ws2.append(
            [
                f['id_transaction'],
                f['mois_facturation'],
                f['identite_complete'] or '',
                f['adresse_complete'] or '',
                cents_to_euros(f['loyer_hc_appele'] or 0),
                cents_to_euros(f['charges_appelees'] or 0),

                cents_to_euros(appel_affiche_flux(f)),
                cents_to_euros(f['total_encaisse_reel'] or 0),
                cents_to_euros(f['solde_comptable'] or 0),
                statut_affiche_flux(f) or '',
                f['date_encaissement'] or '',
                'Oui' if f['rapproche'] else 'Non',
                cents_to_euros(remise_flux(f)),
            ]
        )
        style_row(ws2, i, i % 2 == 0)
    ws2.freeze_panes = 'A2'

    ws3 = wb.create_sheet('Biens')
    headers3 = [
        'ID Bien',
        'Societe',
        'Adresse',
        'Type',
        'Regime',
        'Surface (m2)',
        'Loyer base HC (EUR)',
        'Charges base (EUR)',
        'DPE',
        'Statut',
        'Valeur achat (EUR)',
        'Taxe fonciere (EUR)',
    ]
    widths3 = [14, 18, 38, 14, 10, 10, 14, 14, 6, 12, 14, 14]
    style_header(ws3, headers3, widths3)
    biens_rows = get_export_biens_filtre(filtre_societe, filtre_bien)
    for i, b in enumerate(biens_rows, 2):
        ws3.append(
            [
                b['id_bien'],
                b['nom_societe'] or '',
                b['adresse_complete'] or '',
                b['type_lot'] or '',
                b['regime_location'] or '',
                b['surface_m2'] or 0,
                cents_to_euros(b['loyer_hc_base'] or 0),
                cents_to_euros(b['charges_base'] or 0),
                b['dpe_classe'] or '',
                b['statut_bien'] or '',
                cents_to_euros(b['valeur_achat'] or 0),
                cents_to_euros(b['taxe_fonciere'] or 0),
            ]
        )
        style_row(ws3, i, i % 2 == 0)
    ws3.freeze_panes = 'A2'

    ws4 = wb.create_sheet('Travaux')
    headers4 = [
        'ID',
        'Bien',
        'Type',
        'Description',
        'Prestataire',
        'Date debut',
        'Date fin',
        'Montant HT (EUR)',
        'Montant TTC (EUR)',
        'Statut',
        'Deductible',
    ]
    widths4 = [16, 34, 14, 34, 22, 10, 10, 12, 12, 12, 10]
    style_header(ws4, headers4, widths4)
    travaux_rows = get_export_travaux_filtre(
        filtre_societe, filtre_bien, filtre_date_debut, filtre_date_fin
    )
    for i, t in enumerate(travaux_rows, 2):
        ws4.append(
            [
                t['id_travaux'],
                t['adresse_complete'] or '',
                t['type_travaux'] or '',
                t['description'] or '',
                t['prestataire'] or '',
                t['date_debut'] or '',
                t['date_fin'] or '',
                cents_to_euros(t['montant_ht'] or 0),
                cents_to_euros(t['montant_ttc'] or 0),
                t['statut'] or '',
                'Oui' if t['deductible'] else 'Non',
            ]
        )
        style_row(ws4, i, i % 2 == 0)
    ws4.freeze_panes = 'A2'

    ws5 = wb.create_sheet('Sinistres')
    headers5 = [
        'ID',
        'Bien',
        'Date sinistre',
        'Nature',
        'Assureur',
        'Numero declaration',
        'Montant estime (EUR)',
        'Montant indemnise (EUR)',
        'Statut',
        'Date declaration',
        'Date cloture',
        'Notes',
    ]
    widths5 = [16, 34, 12, 20, 22, 18, 16, 18, 12, 14, 12, 30]
    style_header(ws5, headers5, widths5)
    sinistres_rows = get_export_sinistres_filtre(
        filtre_societe, filtre_bien, filtre_date_debut, filtre_date_fin
    )
    for i, s in enumerate(sinistres_rows, 2):
        ws5.append(
            [
                s['id_sinistre'],
                s['adresse_complete'] or '',
                s['date_sinistre'] or '',
                s['nature'] or '',
                s['assureur'] or '',
                s['num_declaration'] or '',
                cents_to_euros(s['montant_estime'] or 0),
                cents_to_euros(s['montant_indemnise'] or 0),
                s['statut'] or '',
                s['date_declaration'] or '',
                s['date_cloture'] or '',
                s['notes'] or '',
            ]
        )
        style_row(ws5, i, i % 2 == 0)
    ws5.freeze_panes = 'A2'

    ws_baux = wb.create_sheet('Baux')
    headers_baux = [
        'ID Bail',
        'Locataire',
        'Bien',
        'Version',
        'Type',
        'Statut',
        'Date signature',
        'Date generation',
    ]
    widths_baux = [14, 28, 34, 8, 16, 14, 14, 14]
    style_header(ws_baux, headers_baux, widths_baux)
    baux_rows = get_export_baux_filtre(
        filtre_societe, filtre_bien, filtre_locataire, filtre_bail
    )
    for i, b in enumerate(baux_rows, 2):
        ws_baux.append(
            [
                b['id_bail'],
                b['identite_complete'] or '',
                b['adresse_complete'] or '',
                b['version'],
                b['type_bail'] or '',
                b['statut'] or '',
                b['date_signature'] or '',
                b['date_generation'] or '',
            ]
        )
        style_row(ws_baux, i, i % 2 == 0)
    ws_baux.freeze_panes = 'A2'

    ws6 = wb.create_sheet('Recapitulatif')
    ws6.column_dimensions['A'].width = 36
    ws6.column_dimensions['B'].width = 20
    today_str = date.today().strftime('%d/%m/%Y')
    ws6['A1'] = 'EXPORT GESTION LOCATIVE'
    ws6['A1'].font = Font(bold=True, name='Arial', size=14, color='1A2035')
    ws6['A2'] = f'Genere le {today_str}'
    ws6['A2'].font = Font(name='Arial', size=9, color='888888')
    ws6.row_dimensions[1].height = 22
    recap_data = [
        ('', ''),
        ('Nombre de biens', len(biens_rows)),
        ('Nombre de locataires', len(locataires_rows)),
        ('Nombre de flux exportes', len(flux_rows)),
        ('Nombre de travaux', len(travaux_rows)),
        ('Nombre de sinistres', len(sinistres_rows)),
        ('Nombre de baux', len(baux_rows)),
    ]
    for r, (label, val) in enumerate(recap_data, 4):
        ws6.cell(r, 1, label).font = cell_font
        cell_val = ws6.cell(r, 2, val)
        cell_val.font = Font(bold=True, name='Arial', size=9)
        cell_val.alignment = right
        if r % 2 == 0 and label:
            ws6.cell(r, 1).fill = even_fill
            ws6.cell(r, 2).fill = even_fill

    filtre_row = 4 + len(recap_data) + 1
    if any(
        [
            filtre_societe,
            filtre_bien,
            filtre_locataire,
            filtre_bail,
            filtre_date_debut,
            filtre_date_fin,
        ]
    ):
        ws6.cell(filtre_row, 1, 'FILTRES APPLIQUES').font = Font(
            bold=True, name='Arial', size=10, color='E74C3C'
        )
        filtre_row += 1
        if filtre_societe:
            ws6.cell(filtre_row, 1, 'Societe').font = cell_font
            ws6.cell(filtre_row, 2, filtre_societe).font = cell_font
            filtre_row += 1
        if filtre_bien:
            ws6.cell(filtre_row, 1, 'Bien').font = cell_font
            ws6.cell(filtre_row, 2, filtre_bien).font = cell_font
            filtre_row += 1
        if filtre_locataire:
            ws6.cell(filtre_row, 1, 'Locataire').font = cell_font
            ws6.cell(filtre_row, 2, filtre_locataire).font = cell_font
            filtre_row += 1
        if filtre_bail:
            ws6.cell(filtre_row, 1, 'Bail').font = cell_font
            ws6.cell(filtre_row, 2, filtre_bail).font = cell_font
            filtre_row += 1
        if filtre_date_debut:
            ws6.cell(filtre_row, 1, 'Periode du').font = cell_font
            ws6.cell(filtre_row, 2, filtre_date_debut).font = cell_font
            filtre_row += 1
        if filtre_date_fin:
            ws6.cell(filtre_row, 1, 'Periode au').font = cell_font
            ws6.cell(filtre_row, 2, filtre_date_fin).font = cell_font

    ws7 = wb.create_sheet('Documents')
    style_header(
        ws7,
        [
            'ID Document',
            'Entite',
            'Nom entite',
            'Type document',
            'Date emission',
            'Date expiration',
            'Statut',
            'Jours restants',
            'Chemin fichier',
        ],
        [18, 12, 30, 35, 14, 16, 12, 14, 40],
    )
    docs_rows = get_export_documents_filtre(filtre_societe, filtre_bien, filtre_locataire)
    for i, d in enumerate(docs_rows, 2):
        ws7.append(
            [
                d['id_document'],
                d['type_entite'],
                d['nom_entite'] or '',
                d['type_document'],
                d['date_emission'],
                d['date_expiration'],
                d['statut'],
                d['jours_restants'],
                d['chemin_fichier'] or '',
            ]
        )
        style_row(ws7, i, i % 2 == 0)

    ws8 = wb.create_sheet('Regularisations charges')
    style_header(
        ws8,
        [
            'ID Reg',
            'Annee',
            'Locataire',
            'Bien',
            'Charges appelees (EUR)',
            'Charges reelles (EUR)',
            'Ecart (EUR)',
            'Statut',
            'Notes',
        ],
        [18, 8, 30, 30, 20, 20, 12, 18, 30],
    )
    regs_rows = get_export_regularisations_filtre(
        filtre_societe,
        filtre_bien,
        filtre_locataire,
        filtre_date_debut,
        filtre_date_fin,
    )
    for i, r in enumerate(regs_rows, 2):
        ws8.append(
            [
                r['id_reg'],
                r['annee'],
                r['identite_complete'] or '',
                r['adresse_complete'] or '',
                cents_to_euros(r['charges_appelees'] or 0),
                cents_to_euros(r['charges_reelles'] or 0),
                cents_to_euros(r['ecart'] or 0),
                r['statut'],
                r['notes'] or '',
            ]
        )
        style_row(ws8, i, i % 2 == 0)

    ws9 = wb.create_sheet('Releve bancaire')
    style_header(
        ws9,
        [
            'ID Ligne',
            'Date operation',
            'Libelle',
            'Montant (EUR)',
            'Societe',
            'Statut',
            'Transaction matchee',
            'Reference banque',
        ],
        [18, 14, 40, 14, 20, 22, 22, 20],
    )
    releve_rows = get_export_releve_bancaire_filtre(
        filtre_societe, filtre_date_debut, filtre_date_fin, filtre_bien, filtre_locataire
    )
    for i, r in enumerate(releve_rows, 2):
        ws9.append(
            [
                r['id_ligne'],
                r['date_operation'],
                r['libelle'],
                cents_to_euros(r['montant'] or 0),
                r.get('nom_societe') or '',
                r['statut'],
                r['id_transaction_matched'] or '',
                r.get('reference_banque') or '',
            ]
        )
        style_row(ws9, i, i % 2 == 0)

    ws10 = wb.create_sheet('Score de sante')
    sante = calculer_score_sante(filtre_societe, filtre_bien)
    titre_sante = ('Score de sante du perimetre selectionne (situation actuelle)'
                   if filtre_societe or filtre_bien else 'Score de sante du patrimoine')
    ws10.cell(1, 1, titre_sante).font = title_font
    ws10.merge_cells('A1:C1')
    ws10.cell(3, 1, 'Score global').font = Font(bold=True, name='Arial', size=9)
    ws10.cell(3, 2, sante['score']).font = Font(bold=True, name='Arial', size=12, color='1A2035')
    ws10.cell(4, 1, 'Grade').font = Font(bold=True, name='Arial', size=9)
    ws10.cell(4, 2, sante['grade']).font = Font(bold=True, name='Arial', size=12)
    ws10.cell(5, 1, 'Anomalies totales').font = Font(bold=True, name='Arial', size=9)
    ws10.cell(5, 2, sante['nb_total_anomalies']).font = cell_font
    ws10.column_dimensions['A'].width = 36
    ws10.column_dimensions['B'].width = 14
    ws10.column_dimensions['C'].width = 40
    ws10.column_dimensions['D'].width = 50
    ws10.row_dimensions[7].height = 16
    for c, h in enumerate(['Type anomalie', 'Nombre', 'Penalite (pts)', 'Detail'], 1):
        cell = ws10.cell(7, c, h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center
    for i, anom in enumerate(sante['anomalies'], 8):
        ws10.cell(i, 1, anom['type']).font = cell_font
        ws10.cell(i, 2, anom['count']).font = cell_font
        ws10.cell(i, 3, anom['penalite_totale']).font = cell_font
        ws10.cell(i, 4, anom['detail']).font = cell_font
        if i % 2 == 0:
            for c in range(1, 5):
                ws10.cell(i, c).fill = even_fill

    ws_rev = wb.create_sheet('Revisions')
    style_header(
        ws_rev,
        [
            'Date',
            'Locataire',
            'Bien',
            'Ancien loyer (EUR)',
            'Nouveau loyer (EUR)',
            'Variation %',
            'Indice',
            'Trim. ref.',
            'Trim. nouveau',
            'Plafonne',
            'Note',
        ],
    )
    for i, r in enumerate(get_export_historique_revisions(
            filtre_societe, filtre_bien, filtre_locataire, filtre_date_debut, filtre_date_fin), 2):
        row_data = [
            r['date_revision'],
            r['identite_complete'],
            r['adresse_complete'],
            cents_to_euros(r['ancien_loyer'] or 0),
            cents_to_euros(r['nouveau_loyer'] or 0),
            r['variation_pct'],
            r['indice'],
            r['trimestre_ref'],
            r['trimestre_nouveau'],
            'Oui' if r['plafonne'] else 'Non',
            r.get('notes') or '',
        ]
        for c, val in enumerate(row_data, 1):
            cell = ws_rev.cell(i, c, val)
            if c == 11 and isinstance(val, str):
                cell.data_type = 's'
            cell.font = cell_font
            if i % 2 == 0:
                cell.fill = even_fill
    for col in range(1, 12):
        ws_rev.column_dimensions[get_column_letter(col)].width = 18
    ws_rev.freeze_panes = 'A2'

    ws_edl = wb.create_sheet('Etats des lieux')
    style_header(
        ws_edl,
        [
            'Date',
            'Type',
            'Locataire',
            'Bien',
            'Realise par',
            'Statut',
            'Nb pieces',
            'Degradations',
            'Compteur eau',
            'Compteur elec',
            'Compteur gaz',
            'Cles',
            'Observations',
        ],
    )
    for i, r in enumerate(get_export_etats_lieux(
            filtre_societe, filtre_bien, filtre_locataire, filtre_date_debut, filtre_date_fin), 2):
        row_data = [
            r['date_edl'],
            r['type_edl'],
            r['identite_complete'],
            r['adresse_complete'],
            r['realise_par'],
            r['statut'],
            r['nb_pieces'],
            r['nb_degradations'],
            r['releve_compteur_eau'],
            r['releve_compteur_elec'],
            r['releve_compteur_gaz'],
            r['nb_jeux_cles'],
            r['observations_generales'],
        ]
        for c, val in enumerate(row_data, 1):
            cell = ws_edl.cell(i, c, val)
            cell.font = cell_font
            if i % 2 == 0:
                cell.fill = even_fill
    for col in range(1, 14):
        ws_edl.column_dimensions[get_column_letter(col)].width = 18
    ws_edl.freeze_panes = 'A2'

    ajouter_feuilles_reversibilite(wb, filtres, {
        'biens': biens_rows,
        'locataires': locataires_rows,
        'baux': baux_rows,
        'flux': flux_rows,
        'travaux': travaux_rows,
        'sinistres': sinistres_rows,
        'regs': regs_rows,
        'releve': releve_rows,
        'docs': docs_rows,
    }, style_header, style_row)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    suffix = '_filtre' if any(filtres.values()) else ''
    filename = f"Export_GestionLocative_{date.today().strftime('%Y%m%d')}{suffix}.xlsx"
    return buf, filename

def ajouter_feuilles_reversibilite(wb, filtres, lignes, style_header, style_row):
    """Documentation retirée de la version publique."""
    filtre_societe = filtres.get('id_societe') or None
    filtre_bien = filtres.get('id_bien') or None
    filtre_locataire = filtres.get('id_locataire') or None
    filtre_bail = filtres.get('id_bail') or None
    biens_rows = lignes['biens']
    locataires_rows = lignes['locataires']
    baux_rows = lignes['baux']
    flux_rows = lignes['flux']
    travaux_rows = lignes['travaux']
    sinistres_rows = lignes['sinistres']
    regs_rows = lignes['regs']
    releve_rows = lignes['releve']
    docs_rows = lignes['docs']

    ws_soc = wb.create_sheet('Societes')
    company_fields = ['id_societe', 'nom_societe', 'forme_juridique', 'regime_fiscal',
                      'mode_suivi_defaut', 'siren', 'siret', 'adresse_siege',
                      'representant_legal', 'email_gestion', 'capital_social', 'num_tva', 'rcs']
    style_header(ws_soc, company_fields, [22] * len(company_fields))
    for i, company in enumerate(get_export_societes(filtre_societe, filtre_bien, filtre_locataire, filtre_bail), 2):
        ws_soc.append([company.get(key) for key in company_fields])

        for cell in ws_soc[i]:
            if isinstance(cell.value, str):
                cell.data_type = 's'
        style_row(ws_soc, i, i % 2 == 0)
    ws_soc.freeze_panes = 'A2'

    ws_rel = wb.create_sheet('Relations')
    style_header(ws_rel, ['Table', 'ID', 'Table parente', 'ID parent'], [28, 24, 28, 24])
    groups = [
        ('biens', biens_rows, 'id_bien', 'societes', 'id_societe'),
        ('locataires', locataires_rows, 'id_locataire', 'biens', 'id_bien_affecte'),
        ('baux', baux_rows, 'id_bail', 'locataires', 'id_locataire'),
        ('flux_financiers', flux_rows, 'id_transaction', 'locataires', 'id_locataire'),
        ('travaux', travaux_rows, 'id_travaux', 'biens', 'id_bien'),
        ('sinistres', sinistres_rows, 'id_sinistre', 'biens', 'id_bien'),
        ('regularisations_charges', regs_rows, 'id_reg', 'locataires', 'id_locataire'),
        ('releve_bancaire', releve_rows, 'id_ligne', 'societes', 'id_societe'),
    ]
    for table, rows, key, parent, parent_key in groups:
        for record in rows:
            ws_rel.append([table, record.get(key), parent, record.get(parent_key)])
    for record in docs_rows:
        parent = {'bien': 'biens', 'locataire': 'locataires', 'societe': 'societes'}.get(record['type_entite'], record['type_entite'])
        ws_rel.append(['documents', record['id_document'], parent, record['id_entite']])
    for i in range(2, ws_rel.max_row + 1):
        for cell in ws_rel[i]:
            if isinstance(cell.value, str):
                cell.data_type = 's'
        style_row(ws_rel, i, i % 2 == 0)
    ws_rel.freeze_panes = 'A2'

    ajouter_feuilles_depenses_paiements(wb, filtres, style_header, style_row)

    ws_scope = wb.create_sheet('Lire avant utilisation')
    ws_scope.append(['Perimetre et limites'])
    ws_scope.append(['Export de consultation : les feuilles presentes et leurs relations, pas toutes les tables internes.'])
    ws_scope.append(['Societes inclut les entites sans bien ; Relations conserve les identifiants des lignes exportees.'])
    ws_scope.append(['Les fichiers des pieces ne sont pas inclus : Documents contient leurs chemins ; le ZIP du dossier d\'un bien contient les pieces des depenses (dossier Depenses).'])
    ws_scope.append(['Depenses : une ligne par depense non archivee (et par travail), avec son montant deductible et sa ligne fiscale 2044/2072 telle que le moteur fiscal la compte. "a classer (non deduit)" = categorie a requalifier, rien n\'est deduit. Paiements : les paiements detailles des loyers, dates.'])
    ws_scope.append(['Les montants de la feuille Depenses sont ceux du journal ; le total deductible d\'une annee est celui de l\'ecran fiscal (IR : annee civile du paiement ; LMNP, LMP, IS : exercice). Les interets du tableau d\'amortissement d\'un pret ne sont pas des depenses : ils figurent dans l\'ecran fiscal, pas ici.'])
    ws_scope.append(['Avec un filtre bien, seules les lignes bancaires rattachees a ce bien sont incluses ; les lignes non attribuees restent dans les exports societe/global.'])
    ws_scope.append(['Le score de sante suit le bien/la societe, dans leur situation actuelle ; la periode ne recalcule pas un score historique. Un filtre locataire/bail borne les feuilles du bien associe.'])
    ws_scope.append(['Capital social : centimes entiers ; les colonnes marquees EUR sont en euros.'])
    ws_scope.append(['Aucune reimportation universelle garantie. Conserver aussi la base et les pieces selon la procedure de sauvegarde.'])
    ws_scope.column_dimensions['A'].width = 110

COLONNES_DEPENSES = [
    'Origine', 'Date', 'Société', 'Bien', 'Catégorie', 'Libellé', 'Fournisseur', 'Montant (EUR)',
    'Récupérable', 'Part TEOM non déductible (EUR)', 'Montant déductible (EUR)', 'Ligne fiscale',
    'Rapproché', 'N° de pièce', 'ID',
]
COLONNES_PAIEMENTS = [
    'Date paiement', 'Locataire', 'Bien', 'Société', 'Mois du loyer', 'Montant (EUR)', 'Mode', 'Référence',
    'Rapproché', 'ID transaction',
]
COLONNES_REMISES = [
    'Date de la remise', 'Locataire', 'Bien', 'Société', 'Mois du loyer', 'Base (EUR)', 'Taxe (EUR)', 'Compte',
    'ID transaction',
]

def lignes_feuille_depenses(donnees):
    """Documentation retirée de la version publique."""
    lignes = []
    for d in donnees['depenses']:
        lignes.append((d['date_depense'] or '', 0, [
            'Dépense', d['date_depense'] or '', d.get('nom_societe') or d.get('id_societe') or '',
            d.get('bien_adresse') or d.get('id_bien') or '', d.get('categorie') or '(sans catégorie)',
            d.get('libelle') or '', d.get('fournisseur') or '', cents_to_euros(d['montant']),
            'Oui' if int(d.get('recuperable') or 0) else 'Non',
            cents_to_euros(d['part_teom_retenue']) if d['part_teom_retenue'] else '',
            cents_to_euros(d['deductible']), d['ligne_fiscale'], 'Oui' if d.get('rapproche') else 'Non',
            d.get('reference') or '', d['id_depense'],
        ], d['deductible']))
    for t in donnees['travaux']:
        lignes.append((t['rattachement'] or '', 1, [
            'Travail', t['rattachement'] or '', t.get('nom_societe') or t.get('id_societe') or '',
            t.get('bien_adresse') or t.get('id_bien') or '', t.get('type_travaux') or 'Travaux',
            t.get('description') or '', t.get('prestataire') or '', cents_to_euros(t['montant_ttc']),
            'Non', '', cents_to_euros(t['deductible_centimes']), t['ligne_fiscale'], '', '', t['id_travaux'],
        ], t['deductible_centimes']))
    lignes.sort(key=lambda x: (x[0], x[1], str(x[2][-1])))
    return [x[2] for x in lignes], sum(x[3] for x in lignes)

def lignes_feuille_paiements(paiements):
    """Documentation retirée de la version publique."""
    return [[
        p['date_paiement'] or '', p.get('identite_complete') or p.get('id_locataire') or '',
        p.get('adresse_complete') or '', p.get('nom_societe') or '', p.get('mois_facturation') or '',
        cents_to_euros(p['montant_paye']), p.get('mode_paiement') or '', p.get('reference_paiement') or '',
        'Oui' if p.get('rapproche') else 'Non', p['id_transaction'],
    ] for p in paiements]

def lignes_feuille_remises(remises):
    """Documentation retirée de la version publique."""
    return [[
        str(r['date_remise'] or '')[:10], r.get('identite_complete') or r.get('id_locataire') or '',
        r.get('adresse_complete') or '', r.get('nom_societe') or '', r.get('mois_facturation') or '',
        cents_to_euros(r['remise_base'] or 0), cents_to_euros(r['remise_taxe'] or 0),
        r.get('compte') or 'sans objet', r['id_transaction'],
    ] for r in remises]

def ajouter_feuilles_depenses_paiements(wb, filtres, style_header, style_row):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from services.export_depenses_comptable import lire_lignes_export
    from services.export_paiements_comptable import lire_paiements, lire_remises
    id_societe = filtres.get('id_societe') or None
    id_bien = filtres.get('id_bien') or None
    id_locataire = filtres.get('id_locataire') or None
    date_debut = filtres.get('date_debut') or None
    date_fin = filtres.get('date_fin') or None
    with get_db_context() as conn:
        donnees = lire_lignes_export(conn, id_societe, id_bien, date_debut, date_fin)
        paiements = lire_paiements(conn, id_societe, id_bien, id_locataire, date_debut, date_fin)
        remises = lire_remises(conn, id_societe, id_bien, id_locataire, date_debut, date_fin)

    def remplir(ws, entetes, largeurs, lignes, colonnes_euros):
        style_header(ws, entetes, largeurs)
        for i, ligne in enumerate(lignes, 2):
            ws.append(ligne)
            for cell in ws[i]:

                if isinstance(cell.value, str):
                    cell.data_type = 's'
            style_row(ws, i, i % 2 == 0)
            for c in colonnes_euros:
                ws.cell(i, c).number_format = '#,##0.00'
        ws.freeze_panes = 'A2'

    lignes_dep, total_centimes = lignes_feuille_depenses(donnees)
    ws_dep = wb.create_sheet('Dépenses')
    remplir(ws_dep, COLONNES_DEPENSES, [10, 11, 22, 34, 24, 36, 22, 14, 11, 16, 16, 44, 10, 16, 18],
            lignes_dep, (8, 10, 11))
    ligne_total = len(lignes_dep) + 2
    ws_dep.cell(ligne_total, 6, 'TOTAL déductible (hors tableau d\'un prêt et honoraires de gestion déléguée)')
    ws_dep.cell(ligne_total, 11, cents_to_euros(total_centimes)).number_format = '#,##0.00'
    from openpyxl.styles import Font
    for cell in ws_dep[ligne_total]:
        cell.font = Font(name='Arial', size=9, bold=True)

    ws_pai = wb.create_sheet('Paiements')
    remplir(ws_pai, COLONNES_PAIEMENTS, [12, 28, 34, 22, 12, 14, 14, 20, 10, 22],
            lignes_feuille_paiements(paiements), (6,))

    ws_rem = wb.create_sheet('Remises accordées (709)')
    remplir(ws_rem, COLONNES_REMISES, [14, 28, 34, 22, 12, 12, 12, 12, 22],
            lignes_feuille_remises(remises), (6, 7))
