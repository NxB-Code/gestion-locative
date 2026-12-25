"""Documentation retirée de la version publique."""
import calendar
from dataclasses import dataclass, replace
from datetime import date
from typing import Optional

A_PASSER = 'a_passer'
PROPOSE = 'propose'
DEJA_PASSE = 'deja_passe'
RENVOI_CPT3 = 'renvoi_cpt3'
NON_APPLICABLE = 'non_applicable'
A_SERVIR = 'a_servir'
INFORMATION = 'information'
STATUTS = (A_PASSER, PROPOSE, DEJA_PASSE, RENVOI_CPT3, NON_APPLICABLE, A_SERVIR, INFORMATION)

FAMILLES = ('IS', 'BIC', 'IR', 'autre')

AVIS_CFE = 'avis_cfe'
OUVERTURE_LITIGE = 'ouverture_litige'
JUGEMENT = 'jugement'
AVIS_AVOCAT = 'avis_avocat'
FIN_LITIGE = 'fin_litige'

RACINE_LITIGE = '6815'
RACINE_CFE = '63511'
RACINE_INTERETS_COURUS = '1688'
RACINE_ATTENTE = '471'
RACINE_ATTENTE_CHARGE = '672'
RACINE_ATTENTE_PRODUIT = '772'

DEBUT_APPLICATION_R075 = date(2025, 1, 1)

SENS_DEBIT = 'debit'
SENS_CREDIT = 'credit'

REGLES_A_TRANCHER = {
    'R-033': 'à confirmer avec votre cabinet',
    'R-035': 'à confirmer avec votre cabinet',
    'R-058': 'à confirmer avec votre cabinet',
    'R-094': 'décision du bailleur',
}

REMARQUE_TF_NON_SUIVIE = "taxe foncière non suivie par le logiciel pour cette entité : à renseigner par le cabinet"

REMARQUE_NATURE_BALANCE = "nature des montants de la balance inconnue (mouvements ou soldes)"
JOURS_MOIS_COMMERCIAL = 30
JOURS_ANNEE_COMMERCIALE = 360

def _statut(regle, si_appliquee):
    """Documentation retirée de la version publique."""
    return PROPOSE if regle in REGLES_A_TRANCHER else si_appliquee

def _question(regle):
    """Documentation retirée de la version publique."""
    return REGLES_A_TRANCHER.get(regle, '')

@dataclass(frozen=True)
class LigneCloture:
    """Documentation retirée de la version publique."""
    poste: str
    regle: str
    degre: str
    statut: str
    montant_estime_centimes: Optional[int] = None
    base: str = ''
    compte_propose: str = ''
    solde_balance_centimes: Optional[int] = None
    ecart_centimes: Optional[int] = None
    question: str = ''
    remarque: str = ''
    lien: Optional[str] = None
    sans_balance: bool = False

@dataclass
class _Brouillon:
    """Documentation retirée de la version publique."""
    ligne: LigneCloture
    racine: str = ''
    sens: str = ''

def _rang_fin_360(jour):
    """Documentation retirée de la version publique."""
    if jour.month == 2 and jour.day >= 28:
        return 2 * JOURS_MOIS_COMMERCIAL
    if jour.day == calendar.monthrange(jour.year, jour.month)[1]:
        return jour.month * JOURS_MOIS_COMMERCIAL
    return (jour.month - 1) * JOURS_MOIS_COMMERCIAL + min(jour.day, JOURS_MOIS_COMMERCIAL)

def _temps_fin_360(jour):
    """Documentation retirée de la version publique."""
    return JOURS_ANNEE_COMMERCIALE * jour.year + _rang_fin_360(jour)

def _plus_douze_mois(jour):
    """Documentation retirée de la version publique."""
    annee = jour.year + 1
    return date(annee, jour.month, min(jour.day, calendar.monthrange(annee, jour.month)[1]))

def _lire_date(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte or '')
    if len(brut) != 10:
        return None
    try:
        return date.fromisoformat(brut)
    except ValueError:
        return None

def _fr(texte):
    return '%s/%s/%s' % (texte[8:10], texte[5:7], texte[0:4]) if len(str(texte or '')) == 10 else str(texte or '')

def _arrondi_demi_haut(a, b, c):
    """Documentation retirée de la version publique."""
    return (2 * a * b + c) // (2 * c)

def _connu(date_fait, connaissance_au):
    """Documentation retirée de la version publique."""
    return connaissance_au is None or str(date_fait) <= str(connaissance_au)

def _echeances_lues(emprunt):
    """Documentation retirée de la version publique."""
    if emprunt.get('illisible'):
        return None
    lues = []
    for echeance in emprunt.get('echeances') or ():
        jour = _lire_date(echeance[0])
        capital, interets = echeance[1], echeance[2]
        if jour is None or not isinstance(capital, int) or not isinstance(interets, int) or isinstance(capital, bool) \
                or isinstance(interets, bool):
            return None
        lues.append((jour, capital, interets))
    return sorted(lues)

def _etat_emprunt(emprunt, cloture):
    """Documentation retirée de la version publique."""
    lues = _echeances_lues(emprunt)
    if not lues:
        return 'inconnu', lues
    return ('en_cours' if lues[-1][0] > cloture else 'termine'), lues

def _interets_courus(emprunt, cloture):
    """Documentation retirée de la version publique."""
    libelle = emprunt.get('libelle') or 'Emprunt'
    poste = 'Intérêts courus : %s' % libelle
    etat, lues = _etat_emprunt(emprunt, cloture)
    if etat == 'termine':
        return None
    modele = dict(poste=poste, regle='R-033', degre='certain', compte_propose=RACINE_INTERETS_COURUS, question=_question('R-033'))
    if etat == 'inconnu':
        return _Brouillon(LigneCloture(statut=A_SERVIR, base='tableau d\'amortissement absent ou illisible',
                                       remarque="saisissez le tableau d'amortissement de l'emprunt", **modele),
                          RACINE_INTERETS_COURUS, SENS_CREDIT)
    suivante = next(e for e in lues if e[0] > cloture)
    precedentes = [e for e in lues if e[0] <= cloture]
    if not precedentes:
        return _Brouillon(LigneCloture(
            statut=A_SERVIR, base='première échéance après la clôture : %s' % _fr(suivante[0].isoformat()),
            remarque="date de déblocage et périodicité inconnues : la période courue n'est pas supposée", **modele),
            RACINE_INTERETS_COURUS, SENS_CREDIT)
    precedente = precedentes[-1]
    ecoule = _temps_fin_360(cloture) - _temps_fin_360(precedente[0])
    periode = _temps_fin_360(suivante[0]) - _temps_fin_360(precedente[0])
    if periode <= 0:
        return _Brouillon(LigneCloture(statut=A_SERVIR, base='échéances de dates confondues en base 360', **modele),
                          RACINE_INTERETS_COURUS, SENS_CREDIT)
    montant = _arrondi_demi_haut(suivante[2], ecoule, periode)
    base = ("intérêts de l'échéance du %s (%d jours sur %d, base 360), prorata de l'échéance précédente du %s"
            % (_fr(suivante[0].isoformat()), ecoule, periode, _fr(precedente[0].isoformat())))
    return _Brouillon(LigneCloture(statut=_statut('R-033', A_PASSER), montant_estime_centimes=montant, base=base, **modele),
                      RACINE_INTERETS_COURUS, SENS_CREDIT)

def _part_a_moins_d_un_an(emprunt, cloture):
    """Documentation retirée de la version publique."""
    libelle = emprunt.get('libelle') or 'Emprunt'
    modele = dict(poste="Part à moins d'un an : %s" % libelle, regle='R-060', degre='certain')
    etat, lues = _etat_emprunt(emprunt, cloture)
    if etat == 'termine':
        return None
    if etat == 'inconnu':
        return _Brouillon(LigneCloture(statut=A_SERVIR, base='tableau d\'amortissement absent ou illisible',
                                       remarque="saisissez le tableau d'amortissement de l'emprunt", **modele))
    limite = _plus_douze_mois(cloture)
    fenetre = [e for e in lues if cloture < e[0] <= limite]
    total = sum(e[1] for e in fenetre)
    base = "capital des %d échéances du %s (exclu) au %s (compris)" % (len(fenetre), _fr(cloture.isoformat()), _fr(limite.isoformat()))
    return _Brouillon(LigneCloture(statut=INFORMATION, montant_estime_centimes=total, base=base, **modele))

def _faits(donnees, nature, connaissance_au):
    return [f for f in donnees.get('faits') or () if f.get('nature') == nature and _connu(f.get('date_fait'), connaissance_au)]

def _lignes_litiges(date_cloture, connaissance_au, donnees):
    """Documentation retirée de la version publique."""
    natures = (OUVERTURE_LITIGE, JUGEMENT, AVIS_AVOCAT, FIN_LITIGE)
    dossiers = sorted({f.get('dossier') or '' for f in donnees.get('faits') or () if f.get('nature') in natures})
    lignes = []
    for dossier in dossiers:
        def du_dossier(nature):
            return [f for f in _faits(donnees, nature, connaissance_au) if (f.get('dossier') or '') == dossier]
        if any(str(f['date_fait']) <= date_cloture for f in du_dossier(FIN_LITIGE)):
            continue
        preuves = sorted(du_dossier(JUGEMENT) + du_dossier(AVIS_AVOCAT), key=lambda f: (str(f['date_fait']), f.get('id') or 0))
        poste = 'Litige %s' % dossier if dossier else 'Litige'
        modele = dict(poste=poste, regle='R-035', degre='probable', compte_propose=RACINE_LITIGE, lien='faits_cloture')
        saisies = du_dossier(OUVERTURE_LITIGE)
        if saisies and all(str(f['date_fait']) > date_cloture for f in saisies + preuves):

            lignes.append(_Brouillon(LigneCloture(
                statut=A_SERVIR, question='à confirmer avec votre cabinet',
                base="litige ouvert après la clôture : événement postérieur, annexe ou provision selon la date du fait générateur "
                     "(à confirmer avec votre cabinet)", **modele)))
            continue
        if preuves:
            dernier = preuves[-1]
            montant = dernier.get('montant_centimes')
            nature = 'jugement' if dernier['nature'] == JUGEMENT else "avis écrit de l'avocat"
            base = '%s du %s' % (nature, _fr(dernier['date_fait']))
            if montant is None:

                statut = A_SERVIR
                remarque = "le fait le plus récent ne porte pas de montant : provision à chiffrer, montant à saisir"
            else:
                statut, remarque = _statut('R-035', A_PASSER), ''
            lignes.append(_Brouillon(LigneCloture(statut=statut, montant_estime_centimes=montant, base=base,
                                                  question=_question('R-035'), remarque=remarque, **modele),
                                     RACINE_LITIGE, SENS_DEBIT))
            continue
        ouvertures = [f for f in saisies if str(f['date_fait']) <= date_cloture]
        if ouvertures:
            base = 'litige ouvert le %s' % _fr(min(str(f['date_fait']) for f in ouvertures))
            lignes.append(_Brouillon(LigneCloture(
                statut=PROPOSE, base=base, question='à confirmer avec votre cabinet',
                remarque="passif éventuel : annexe ou provision selon la réponse", **modele), RACINE_LITIGE, SENS_DEBIT))
    return lignes

def _base_sans_avis_cfe(date_debut, date_cloture, connaissance_au, donnees):
    """Documentation retirée de la version publique."""
    avis = sorted((f for f in donnees.get('faits') or () if f.get('nature') == AVIS_CFE), key=lambda f: (str(f['date_fait']), f.get('id') or 0))
    if not avis:
        return 'aucun avis saisi'
    premiere, derniere = int(str(date_debut)[:4]), int(str(date_cloture)[:4])
    parties = []
    for annee in range(premiere, derniere + 1):
        de_l_annee = [f for f in avis if str(f.get('annee')) == str(annee)]
        if not de_l_annee:
            parties.append("aucun avis saisi pour l'année %d" % annee)
        for f in de_l_annee:
            if _connu(f['date_fait'], connaissance_au):
                parties.append("avis %d saisi, mis en recouvrement le %s, hors de l'exercice"
                               % (annee, _fr(f.get('date_mise_en_recouvrement'))))
            else:
                parties.append("avis %d saisi, établi le %s, après l'arrêté des comptes" % (annee, _fr(f['date_fait'])))
    texte = ' ; '.join(parties)
    return texte + " (exercice du %s au %s)" % (_fr(date_debut), _fr(date_cloture)) if premiere != derniere else texte

def _lignes_cfe_avis(date_debut, date_cloture, connaissance_au, donnees, remarque_en_plus=''):
    """Documentation retirée de la version publique."""
    lignes = []
    for avis in sorted(_faits(donnees, AVIS_CFE, connaissance_au), key=lambda f: (str(f['date_fait']), f.get('id') or 0)):
        recouvrement = avis.get('date_mise_en_recouvrement')
        poste = 'CFE : avis du %s' % _fr(avis['date_fait'])
        modele = dict(poste=poste, regle='R-028', degre='certain', compte_propose=RACINE_CFE, lien='faits_cloture')
        remarque = ("majoration de retard non déductible (CGI 39-2) ; remise gracieuse : option (R-070)"
                    + remarque_en_plus)
        if not recouvrement:
            lignes.append(_Brouillon(LigneCloture(
                statut=A_SERVIR, base="mise en recouvrement de l'avis non saisie",
                remarque="saisissez la date de mise en recouvrement : elle seule place la CFE dans un exercice"
                         + remarque_en_plus, **modele)))
            continue
        if not date_debut <= str(recouvrement) <= date_cloture:
            continue
        montant = avis.get('montant_centimes')
        base = 'avis mis en recouvrement le %s' % _fr(recouvrement)
        if montant is None:
            lignes.append(_Brouillon(LigneCloture(statut=A_SERVIR, base=base, remarque="montant de l'avis non saisi"
                                                  + remarque_en_plus, **modele)))
            continue
        lignes.append(_Brouillon(LigneCloture(statut=A_PASSER, montant_estime_centimes=montant, base=base, remarque=remarque,
                                              question='à confirmer avec votre cabinet', **modele), RACINE_CFE, SENS_DEBIT))
    return lignes

def _solde_racine(balance, racine):
    """Documentation retirée de la version publique."""
    if balance is None:
        return None
    return sum(solde for compte, solde in balance.get('soldes') or () if str(compte).startswith(racine))

def _comptes_a_solder(date_debut, balance, avec_672_772):
    """Documentation retirée de la version publique."""
    lignes = []
    source = (balance or {}).get('source')
    exercice_r075 = _lire_date(date_debut) is not None and _lire_date(date_debut) >= DEBUT_APPLICATION_R075
    specs = [(RACINE_ATTENTE, 'Compte 471, attente à justifier', 'R-058', 'probable')]
    if avec_672_772:
        specs += [(RACINE_ATTENTE_CHARGE, 'Compte 672, charges sur exercice antérieur', 'R-075, R-037', 'probable'),
                  (RACINE_ATTENTE_PRODUIT, 'Compte 772, produits sur exercice antérieur', 'R-075, R-037', 'probable')]
    for racine, poste, regle, degre in specs:
        solde = _solde_racine(balance, racine)
        nature = REMARQUE_NATURE_BALANCE if solde is not None and source in ('balance_csv', 'saisie') else ''
        modele = dict(poste=poste, regle=regle, degre=degre, compte_propose=racine, solde_balance_centimes=solde,
                      ecart_centimes=solde, sans_balance=solde is None)
        if solde is None:
            question = _question('R-058') if racine == RACINE_ATTENTE else ''
            ligne = LigneCloture(statut=A_SERVIR, base='aucune balance importée pour cet exercice', question=question, **modele)
        elif solde == 0:
            ligne = LigneCloture(statut=INFORMATION, base='attendu 0', remarque=('soldé ; ' + nature).strip(' ;'), **modele)
        elif racine == RACINE_ATTENTE:
            ligne = LigneCloture(statut=PROPOSE, base='attendu 0', question=_question('R-058'),
                                 remarque=('à justifier avec votre cabinet ; ' + nature).strip(' ;'), **modele)
        elif exercice_r075:
            ligne = LigneCloture(statut=A_PASSER, base='attendu 0', remarque=('à reclasser dans le compte par nature ; ' + nature)
                                 .strip(' ;'), question='à confirmer avec votre cabinet', **modele)
        else:
            ligne = LigneCloture(statut=A_SERVIR, base='attendu 0', question='à confirmer avec votre cabinet',
                                 remarque=("R-075 vise les exercices ouverts à compter du %s ; " % _fr(DEBUT_APPLICATION_R075.isoformat())
                                           + nature).strip(' ;'), **modele)
        lignes.append(_Brouillon(ligne))
    return lignes

def _controler(brouillons, balance):
    """Documentation retirée de la version publique."""
    source = (balance or {}).get('source')
    racines = []
    for brouillon in brouillons:
        if brouillon.racine and brouillon.racine not in racines:
            racines.append(brouillon.racine)
    for racine in racines:
        lignes = [b for b in brouillons if b.racine == racine]
        solde = _solde_racine(balance, racine)
        montants = [b.ligne.montant_estime_centimes for b in lignes]
        complet = all(m is not None for m in montants)
        total = sum(montants) if complet else None
        valeur = None if solde is None else (solde if lignes[0].sens == SENS_DEBIT else -solde)
        ecart = valeur - total if (valeur is not None and complet) else None
        fiable = racine[:1] in ('6', '7') or source == 'fec'
        couvert = complet and total > 0 and valeur is not None and valeur >= total and fiable
        for brouillon in lignes:
            ligne = brouillon.ligne
            remarque = ligne.remarque
            if len(lignes) > 1 and ecart is not None:
                remarque = (remarque + ' ; ' if remarque else '') + 'écart de la racine %s' % racine
            if solde is not None and not fiable and source in ('balance_csv', 'saisie'):
                remarque = (remarque + ' ; ' if remarque else '') + REMARQUE_NATURE_BALANCE
            brouillon.ligne = replace(ligne, statut=DEJA_PASSE if couvert else ligne.statut, solde_balance_centimes=solde,
                                      ecart_centimes=ecart, remarque=remarque, sans_balance=solde is None)

def _ligne_simple(poste, regle, degre, statut, **champs):
    return _Brouillon(LigneCloture(poste=poste, regle=regle, degre=degre, statut=statut, **champs))

def _postes_communs_emprunts(emprunts, cloture, famille):
    """Documentation retirée de la version publique."""
    lignes = []
    for emprunt in emprunts:
        etat, _ = _etat_emprunt(emprunt, cloture)
        if famille == 'IS':
            ligne = _interets_courus(emprunt, cloture)
            if ligne is not None:
                lignes.append(ligne)
        elif famille == 'BIC' and etat != 'termine':
            lignes.append(_ligne_simple(
                'Intérêts courus : %s' % (emprunt.get('libelle') or 'Emprunt'), 'R-033, R-088', 'certain', A_SERVIR,
                base='aucun montant calculé', compte_propose=RACINE_INTERETS_COURUS, question=_question('R-033'),
                remarque="R-033 vise l'IS : règle BIC à poser ; option super-simplifiée (R-088) inconnue"))
    for emprunt in emprunts:
        ligne = _part_a_moins_d_un_an(emprunt, cloture)
        if ligne is not None:
            lignes.append(ligne)
    return lignes

def _postes_is(date_debut, date_cloture, cloture, connaissance_au, donnees):
    lignes = []
    tf = donnees.get('tf') or {}
    if tf.get('concernee'):
        lignes.append(_ligne_simple(
            'Taxe foncière', 'R-079, R-093', 'incertain', RENVOI_CPT3, base=tf.get('base') or 'à renseigner',
            compte_propose=tf.get('compte') or '', lien='taxe_fonciere',
            remarque="le calcul est celui de l'écran « Taxe foncière » : aucun montant ici"))
    elif tf.get('etat') == 'cloture_a_renseigner':
        lignes.append(_ligne_simple(
            'Taxe foncière', 'R-079', 'incertain', A_SERVIR, base=tf.get('base') or 'Date de clôture à renseigner', lien='fiche_societe',
            remarque="sans date de clôture lisible, on ne sait pas si la taxe se répartit entre deux exercices : aucune taxe n'est supposée"))
    else:
        lignes.append(_ligne_simple('Taxe foncière', 'R-069', 'certain', A_SERVIR, base='charge de l\'année du propriétaire au 1er janvier',
                                    remarque=REMARQUE_TF_NON_SUIVIE))
    lignes += _postes_communs_emprunts(donnees.get('emprunts') or (), cloture, 'IS')
    lignes += _lignes_litiges(date_cloture, connaissance_au, donnees)
    avis = _lignes_cfe_avis(date_debut, date_cloture, connaissance_au, donnees, ' ; avis à contester (R-085)')
    lignes += avis or [_ligne_simple(
        'CFE', 'R-085', 'certain', A_SERVIR, base=_base_sans_avis_cfe(date_debut, date_cloture, connaissance_au, donnees), lien='faits_cloture',
        remarque="R-085 : non redevable si les locaux sont loués nus et les recettes de la période de "
                 "référence sous 100 000 €", question='à confirmer avec votre cabinet')]
    lignes += _comptes_a_solder(date_debut, donnees.get('balance'), True)
    lignes.append(_ligne_simple('Charges constatées d\'avance (486)', 'R-088', 'certain', A_SERVIR, compte_propose='486',
                                base='la donnée manque', remarque="part des charges comptabilisées qui concerne l'exercice suivant"))
    lignes.append(_ligne_simple('Produits à recevoir (418)', 'R-089', 'certain', A_SERVIR, compte_propose='418',
                                base='la donnée manque', remarque="créances acquises à l'exercice dont la pièce n'est pas établie (TTC)"))
    lignes.append(_ligne_simple('Charges à payer hors taxe foncière (408, 4286, 4486)', '', '', A_SERVIR,
                                base='règle à poser au référentiel', remarque="aucune règle posée : à renseigner par le cabinet"))
    if donnees.get('tva_active'):
        lignes.append(_ligne_simple('TVA', '', '', INFORMATION, lien='tva_controle',
                                    base='contrôle de la TVA de l\'exercice'))

    lignes.append(_ligne_simple('IS', '', '', INFORMATION, base='contrôle de l\'IS : lot à venir'))
    return lignes

def _postes_bic(date_debut, date_cloture, cloture, connaissance_au, donnees):
    lignes = _lignes_cfe_avis(date_debut, date_cloture, connaissance_au, donnees)
    if not lignes:
        lignes = [_ligne_simple('CFE', 'R-028', 'certain', A_SERVIR, base=_base_sans_avis_cfe(date_debut, date_cloture, connaissance_au, donnees),
                                lien='faits_cloture',
                                remarque="saisissez l'avis de CFE dont la mise en recouvrement tombe dans l'exercice")]
    lignes.append(_ligne_simple('Taxe foncière', 'R-069', 'certain', A_SERVIR, base='charge de l\'année du propriétaire au 1er janvier',
                                remarque=REMARQUE_TF_NON_SUIVIE + " ; la règle BIC par famille reste à poser"))
    lignes += _postes_communs_emprunts(donnees.get('emprunts') or (), cloture, 'BIC')
    lignes += _comptes_a_solder(date_debut, donnees.get('balance'), False)
    lignes.append(_ligne_simple('Charges constatées d\'avance (486)', 'R-088', 'certain', A_SERVIR, compte_propose='486',
                                base='la donnée manque', remarque="option super-simplifiée inconnue"))
    lignes.append(_ligne_simple('Produits à recevoir (418)', 'R-089', 'certain', A_SERVIR, compte_propose='418',
                                base='la donnée manque'))
    lignes.append(_ligne_simple('Charges à payer hors taxe foncière (408, 4286, 4486)', '', '', A_SERVIR,
                                base='règle à poser au référentiel', remarque="aucune règle posée : à renseigner par le cabinet"))
    return lignes

def _postes_ir(date_debut, cloture, donnees):
    copro = donnees.get('copro') or {}
    if copro.get('message'):

        lien = {'fiche_societe': 'fiche_societe', 'aucun': None}.get(copro.get('lien'), 'copro_2072')
        lignes = [_ligne_simple('Provisions de copropriété', 'R-016', 'certain', A_SERVIR, base=copro['message'], lien=lien)]
    else:
        lignes = [_ligne_simple('Provisions de copropriété', 'R-016', 'certain', INFORMATION,
                                montant_estime_centimes=copro.get('montant_centimes') or 0,
                                base="montant à réintégrer connu (provisions déduites l'année précédente)")]
    lignes.append(_ligne_simple('Fonds de travaux de copropriété', 'R-071', 'probable', INFORMATION, base='rien à passer'))
    lignes.append(_ligne_simple('Taxe foncière', 'R-069', 'certain', A_SERVIR, base='charge de l\'année du paiement',
                                remarque=REMARQUE_TF_NON_SUIVIE))
    lignes.append(_ligne_simple('CFE', '', '', A_SERVIR, base='à vérifier', remarque="aucune règle posée pour cette entité"))
    emprunts = donnees.get('emprunts') or ()
    if any(_etat_emprunt(e, cloture)[0] != 'termine' for e in emprunts):
        lignes.append(_ligne_simple('Intérêts courus', 'R-033', 'certain', NON_APPLICABLE,
                                    base="comptabilité en recettes-dépenses : les intérêts se comptent à leur paiement (R-033, A-083)"))
    for emprunt in emprunts:
        ligne = _part_a_moins_d_un_an(emprunt, cloture)
        if ligne is not None:
            lignes.append(ligne)
    lignes += _comptes_a_solder(date_debut, donnees.get('balance'), False)
    lignes.append(_ligne_simple('Charges constatées d\'avance (486)', 'R-088', 'certain', NON_APPLICABLE,
                                base='recettes-dépenses : sans objet'))
    lignes.append(_ligne_simple('Produits à recevoir (418)', 'R-089', 'certain', NON_APPLICABLE,
                                base='recettes-dépenses : sans objet'))
    return lignes

def liste_cloture(famille, date_debut, date_cloture, connaissance_au, donnees):
    """Documentation retirée de la version publique."""
    if not donnees.get('exercice_utilisable', True) or famille not in ('IS', 'BIC', 'IR'):
        return []
    cloture = _lire_date(date_cloture)
    if cloture is None or _lire_date(date_debut) is None:
        return []
    if famille == 'IS':
        brouillons = _postes_is(date_debut, date_cloture, cloture, connaissance_au, donnees)
    elif famille == 'BIC':
        brouillons = _postes_bic(date_debut, date_cloture, cloture, connaissance_au, donnees)
    else:
        brouillons = _postes_ir(date_debut, cloture, donnees)
    _controler(brouillons, donnees.get('balance'))
    return [b.ligne for b in brouillons]
