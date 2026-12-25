"""Documentation retirée de la version publique."""
from services import regularisation_tva as rt

SOC = 'LESAULE'
JOUR = '2026-11-12'

def exo(ident, debut, fin, etat='ouvert'):
    return {'id_exercice': ident, 'date_debut': debut, 'date_fin': fin, 'statut': 'ouvert', 'etat': etat}

EX24 = exo('EX-24', '2024-07-01', '2025-06-30')
EX25 = exo('EX-25', '2025-07-01', '2026-06-30')
EX26 = exo('EX-26', '2026-07-01', '2027-06-30')
L25 = exo('L25', '2025-01-01', '2025-12-31')
L26 = exo('L26', '2026-01-01', '2026-12-31')

def mois(annee, m):
    """Documentation retirée de la version publique."""
    fin = {1: 31, 2: 29 if annee % 4 == 0 and (annee % 100 or annee % 400 == 0) else 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31,
           8: 31, 9: 30, 10: 31, 11: 30, 12: 31}[m]
    return '%04d-%02d-01' % (annee, m), '%04d-%02d-%02d' % (annee, m, fin)

def trimestre(annee, t):
    debut = {1: '01-01', 2: '04-01', 3: '07-01', 4: '10-01'}[t]
    fin = {1: '03-31', 2: '06-30', 3: '09-30', 4: '12-31'}[t]
    return '%d-%s' % (annee, debut), '%d-%s' % (annee, fin)

def ca3(ident, periode, l16, l23, l22, l28, l25, l26, l27, soc=SOC, annule_id=None):
    """Documentation retirée de la version publique."""
    return {'id': ident, 'id_societe': soc, 'periode_debut': periode[0], 'periode_fin': periode[1], 'annule_id': annule_id,
            'tva_collectee_euros': l16, 'tva_deductible_euros': l23, 'credit_impute_euros': l22, 'net_a_payer_euros': l28,
            'credit_a_reporter_euros': l27, 'l25_euros': l25, 'l26_euros': l26, 'laa_euros': 0 if l26 is not None else None}

def JUIN(i=1):
    return ca3(i, mois(2026, 6), 1000, 7000, 0, 0, 6000, 0, 6000)

def J_LIBRE(i=2):
    return ca3(i, mois(2026, 7), 1000, 6500, 6000, 0, 5500, 0, 5500)

def J_DEBIT(i=2):
    return ca3(i, mois(2026, 7), 8000, 6500, 6000, 1500, 0, 0, 0)

def J_RESTE(i=2):
    return ca3(i, mois(2026, 7), 3500, 6500, 6000, 0, 3000, 0, 3000)

def J_INCOH(i=2):
    return ca3(i, mois(2026, 7), 1000, 6500, 6000, 500, 5500, 0, 5500)

def AOU_L(i=3):
    return ca3(i, mois(2026, 8), 1000, 6000, 5500, 0, 5000, 0, 5000)

def AOU_N(i=3):
    return ca3(i, mois(2026, 8), 1000, 6000, 5500, 0, None, None, 5000)

def SEP_R(i=4):
    return ca3(i, mois(2026, 9), 500, 1500, 0, 0, 1000, 1000, 0)

def SEP_L(i=4):
    return ca3(i, mois(2026, 9), 500, 1500, 0, 0, 1000, 0, 1000)

def SEP_AV(i=4):
    return ca3(i, mois(2026, 9), 500, 1500, 0, 0, None, None, 1000)

def AOU_R(i=3):
    return ca3(i, mois(2026, 8), 500, 1500, 0, 0, 1000, 1000, 0)

def OCT_D(i=5):
    return ca3(i, mois(2026, 10), 800, 300, 0, 500, 0, 0, 0)

def OCT_R(i=5):
    return ca3(i, mois(2026, 10), 500, 1500, 1000, 0, 1000, 1000, 0)

def OCT_L(i=5):
    return ca3(i, mois(2026, 10), 500, 1500, 1000, 0, 1000, 0, 1000)

def OCT_300(i=5):
    return ca3(i, mois(2026, 10), 200, 500, 0, 0, 300, 0, 300)

def OCT_600(i=5):
    return ca3(i, mois(2026, 10), 200, 800, 0, 0, 600, 0, 600)

def AOU_D(i=3):
    return ca3(i, mois(2026, 8), 1000, 200, 0, 800, 0, 0, 0)

def OCT_D2(i=5):
    return ca3(i, mois(2026, 10), 600, 100, 0, 500, 0, 0, 0)

def MAR_0(i=1):
    return ca3(i, mois(2026, 3), 500, 500, 0, 0, 0, 0, 0)

def NOV_D(i=1):
    return ca3(i, mois(2025, 11), 1500, 500, 0, 1000, 0, 0, 0)

def FEV_AV(i=1):
    return ca3(i, mois(2026, 2), 200, 500, 0, 0, None, None, 300)

def om(ident, periode, tva_cents, decouverte=JOUR, reponse='a_payer', soc=SOC):
    """Documentation retirée de la version publique."""
    return {'id': ident, 'id_societe': soc, 'geste': 'omission', 'vise_id': None, 'periode_debut': periode[0],
            'periode_fin': periode[1], 'taux_pdm': 2000, 'base_centimes': tva_cents * 5, 'tva_centimes': tva_cents,
            'sens': 'tresor', 'date_decouverte': decouverte, 'reponse_origine': reponse, 'date_faite': None,
            'voie_suivie': None, 'reference': '', 'motif': ''}

def faite(ident, vise, voie='simple', date_faite=JOUR):
    return {'id': ident, 'id_societe': SOC, 'geste': 'faite', 'vise_id': vise, 'date_faite': date_faite, 'voie_suivie': voie,
            'reference': 'CA3 test', 'motif': '', 'periode_debut': None, 'periode_fin': None, 'taux_pdm': None,
            'base_centimes': None, 'tva_centimes': None, 'sens': None, 'date_decouverte': None, 'reponse_origine': None}

def annulation(ident, vise, motif='erreur'):
    return {'id': ident, 'id_societe': SOC, 'geste': 'annulation', 'vise_id': vise, 'motif': motif, 'reference': '',
            'periode_debut': None, 'periode_fin': None, 'taux_pdm': None, 'base_centimes': None, 'tva_centimes': None,
            'sens': None, 'date_decouverte': None, 'reponse_origine': None, 'date_faite': None, 'voie_suivie': None}

def contexte(omissions=(), ca3_lignes=(), exercices=None, periodicite='mensuelle', concernee=True, archivee=False,
             archives=(), textes=None):
    return rt.Contexte(id_societe=SOC, societe_archivee=archivee, concernee=concernee, periodicite=periodicite,
                       exercices=list(exercices if exercices is not None else [EX24, EX25, EX26]),
                       exercices_archives=list(archives), ca3=list(ca3_lignes), omissions=list(omissions),
                       textes_comptables=dict(textes or {}))

def decider_cible(omissions, cible, ca3_lignes=(), jour=JOUR, **kw):
    """Documentation retirée de la version publique."""
    ctx = contexte(omissions, ca3_lignes, **kw)
    ligne = next(o for o in rt.omissions_avec_statut(ctx.omissions) if o['id'] == cible)
    return rt.decider(rt.saisie_depuis_ligne(ligne), ctx, jour)

def saisie(periode, tva_cents, decouverte=JOUR, reponse=None, sens='tresor', taux=2000):
    """Documentation retirée de la version publique."""
    return {'sens': sens, 'periode_debut': periode[0], 'periode_fin': periode[1], 'taux_pdm': taux,
            'base_centimes': tva_cents * 5, 'tva_centimes': tva_cents, 'date_decouverte': decouverte, 'reponse_origine': reponse}
