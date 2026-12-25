"""Documentation retirée de la version publique."""
import io

from helpers import cents_to_euros

try:
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

def valeur_case_fiscale_en_euros(info):
    """Documentation retirée de la version publique."""
    return cents_to_euros((info or {}).get('valeur', 0))

def generer_fichier_excel_fiscal(export_data, annee_int, id_societe):
    """Documentation retirée de la version publique."""
    if not OPENPYXL_AVAILABLE:
        raise ImportError("openpyxl")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Fiscal {annee_int}"

    blue_dark = "1F3864"
    blue_light = "BDD7EE"
    grey_light = "F2F2F2"
    thin_side = Side(style='thin', color="AAAAAA")
    thin_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    def style_header(cell, bg=blue_dark, fg="FFFFFF", bold=True, size=11):
        cell.font = Font(bold=bold, color=fg, size=size)
        cell.fill = PatternFill("solid", fgColor=bg)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border

    def style_data(cell, bg=None, bold=False):
        cell.font = Font(bold=bold, size=10)
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = thin_border
        if bg:
            cell.fill = PatternFill("solid", fgColor=bg)

    def style_amount(cell, bg=None, bold=False):
        cell.number_format = '#,##0.00 "EUR"'
        cell.font = Font(bold=bold, size=10)
        cell.alignment = Alignment(horizontal="right", vertical="center")
        cell.border = thin_border
        if bg:
            cell.fill = PatternFill("solid", fgColor=bg)

    ws.column_dimensions['A'].width = 10
    ws.column_dimensions['B'].width = 55
    ws.column_dimensions['C'].width = 18
    ws.column_dimensions['D'].width = 45

    ws.merge_cells('A1:D1')
    titre = ws['A1']
    titre.value = (
        f"EXPORT FISCAL {annee_int} - {export_data['societe']} "
        f"| Regime : {export_data['regime']} | Formulaire : {export_data['formulaire']}"
    )
    style_header(titre, bg=blue_dark, size=12)
    ws.row_dimensions[1].height = 28

    ws.row_dimensions[2].height = 22
    for col, label in [(1, "N° Case"), (2, "Libelle"), (3, "Montant (EUR)"), (4, "Commentaire")]:
        c = ws.cell(row=2, column=col, value=label)
        style_header(c, bg=blue_light, fg="000000")

    alertes = list(export_data.get('alertes', []))
    for reserve in export_data.get('reserves', []) or []:
        reserve_txt = str(reserve or '').strip()
        if reserve_txt:
            alertes.append(f"Reserve: {reserve_txt}")

    row = 3
    for alerte in alertes:
        ws.merge_cells(f'A{row}:D{row}')
        c = ws.cell(row=row, column=1, value=f"! {alerte}")
        c.font = Font(bold=True, color="C00000", size=10)
        c.fill = PatternFill("solid", fgColor="FFF2CC")
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        c.border = thin_border
        ws.row_dimensions[row].height = 18
        row += 1

    for i, (case_id, info) in enumerate(export_data['cases'].items()):
        bg = grey_light if i % 2 == 0 else None
        ws.row_dimensions[row].height = 18

        c_case = ws.cell(row=row, column=1, value=case_id)
        c_label = ws.cell(row=row, column=2, value=info['label'])
        c_montant = ws.cell(row=row, column=3, value=valeur_case_fiscale_en_euros(info))
        c_comment = ws.cell(row=row, column=4, value=info.get('commentaire', ''))

        style_data(c_case, bg=bg, bold=True)
        style_data(c_label, bg=bg)
        style_amount(c_montant, bg=bg, bold=True)
        style_data(c_comment, bg=bg)
        row += 1

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    nom_fichier = f"fiscal_{annee_int}_{id_societe}.xlsx"
    return buf.getvalue(), nom_fichier
