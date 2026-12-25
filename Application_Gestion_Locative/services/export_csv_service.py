"""Documentation retirée de la version publique."""
import csv
import io

_CSV_HEADER = [
    'date_iso',
    'type_operation',
    'categorie_code',
    'categorie_libelle',
    'libelle',
    'sens',
    'montant_centimes',
    'id_bien',
    'libelle_bien',
    'id_locataire',
    'id_tiers',
    'type_tiers',
    'statut_rapprochement',
    'lien_document',
]

def _ligne_csv(
    date_iso='',
    type_op='',
    cat_code='',
    cat_lib='',
    libelle='',
    sens='',
    montant_centimes=0,
    id_bien='',
    libelle_bien='',
    id_locataire='',
    id_tiers='',
    type_tiers='',
    statut_rappr='',
    lien_doc='',
):
    """Documentation retirée de la version publique."""
    return [
        date_iso or '',
        type_op or '',
        cat_code or '',
        cat_lib or '',
        libelle or '',
        sens or '',
        str(int(montant_centimes or 0)),
        id_bien or '',
        libelle_bien or '',
        id_locataire or '',
        id_tiers or '',
        type_tiers or '',
        statut_rappr or '',
        lien_doc or '',
    ]

def generer_csv_comptabilite_controle(synthese, id_societe, annee, id_bien=None):
    """Documentation retirée de la version publique."""
    output = io.StringIO()
    output.write('\ufeff')
    writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(_CSV_HEADER)

    if synthese:

        for r in synthese.get('A_regularisations', []) or []:
            writer.writerow(
                _ligne_csv(
                    type_op='regularisation',
                    cat_code='REGUL_CHARGES',
                    cat_lib='Regularisation de charges',
                    libelle=f"Regularisation {r.get('id_reg', '')}",
                    sens='mixte',
                    montant_centimes=int(r.get('total_decompte_syndic', 0) or 0),
                    id_bien=(r.get('bien') or {}).get('id_bien', ''),
                    libelle_bien=(r.get('bien') or {}).get('libelle', ''),
                    id_locataire=(r.get('locataire') or {}).get('id_locataire', ''),
                    id_tiers=(r.get('syndic') or {}).get('id_syndic', '')
                    or (r.get('gestionnaire') or {}).get('id_gestionnaire', ''),
                    type_tiers='syndic'
                    if (r.get('syndic') or {}).get('id_syndic')
                    else (
                        'gestionnaire'
                        if (r.get('gestionnaire') or {}).get('id_gestionnaire')
                        else ''
                    ),
                    statut_rappr=r.get('statut_rapprochement', ''),
                    lien_doc=r.get('lien_rapprochement', ''),
                )
            )

        for det in (synthese.get('B_revenus_locatifs') or {}).get('detail_par_bien', []) or []:
            writer.writerow(
                _ligne_csv(
                    type_op='loyer_encaisse',
                    cat_code='LOY_ENC',
                    cat_lib='Loyer encaisse',
                    libelle='Loyers factures sur l annee : part encaissee a ce jour',
                    sens='entrant',
                    montant_centimes=int(det.get('loyers_encaisses', 0) or 0),
                    id_bien=det.get('id_bien', ''),
                    libelle_bien=det.get('libelle', ''),
                )
            )
            writer.writerow(
                _ligne_csv(
                    type_op='provision_charges_encaissee',
                    cat_code='PROV_CHARGES',
                    cat_lib='Provision sur charges',
                    libelle='Provisions facturees sur l annee : part encaissee a ce jour',
                    sens='entrant',
                    montant_centimes=int(det.get('provisions_encaissees', 0) or 0),
                    id_bien=det.get('id_bien', ''),
                    libelle_bien=det.get('libelle', ''),
                )
            )
            if det.get('tva_attendue') or det.get('tva_encaissee'):
                writer.writerow(
                    _ligne_csv(
                        type_op='tva_loyer_encaissee',
                        cat_code='TVA_LOY',
                        cat_lib='TVA sur loyers',
                        libelle='TVA facturee sur l annee : part encaissee a ce jour',
                        sens='entrant',
                        montant_centimes=int(det.get('tva_encaissee', 0) or 0),
                        id_bien=det.get('id_bien', ''),
                        libelle_bien=det.get('libelle', ''),
                    )
                )

        for c in synthese.get('C_depenses_par_categorie', []) or []:
            writer.writerow(
                _ligne_csv(
                    type_op='depense',
                    cat_code=c.get('code_categorie', ''),
                    cat_lib=c.get('libelle', ''),
                    libelle=f"Total {c.get('libelle', '')} ({c.get('nb_lignes', 0)} ligne(s))",
                    sens='sortant',
                    montant_centimes=int(c.get('total_centimes', 0) or 0),
                )
            )

        for g in (synthese.get('D_paiements_tiers') or {}).get('gestionnaires', []) or []:
            writer.writerow(
                _ligne_csv(
                    type_op='honoraires_gestionnaire',
                    cat_code='FRAIS_GESTION',
                    cat_lib='Honoraires gestionnaire',
                    libelle=f"Honoraires gestionnaire {g.get('nom', '')}",
                    sens='sortant',
                    montant_centimes=int(g.get('honoraires_centimes', 0) or 0),
                    id_tiers=g.get('id_gestionnaire', ''),
                    type_tiers='gestionnaire',
                )
            )

    nom_fichier = f"comptabilite_controle_{id_societe}_{annee}"
    if id_bien:
        nom_fichier += f"_{id_bien}"
    nom_fichier += ".csv"

    return output.getvalue(), nom_fichier
