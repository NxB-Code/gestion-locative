"""Documentation retirée de la version publique."""
from datetime import date

from services.refus_metier import RefusMetier

MIGRATION_ID = '20261112_cpt6_depenses_rattachement'

_CHECK_DATE = ("{c} IS NULL OR (typeof({c})='text' AND length({c})=10 AND date({c}) IS {c})")

COLONNES = (
    ('date_service', "TEXT DEFAULT NULL CHECK (" + _CHECK_DATE.format(c='date_service') + ")"),
    ('fin_service', "TEXT DEFAULT NULL CHECK (" + _CHECK_DATE.format(c='fin_service') + ")"),
    ('paye_par', "TEXT DEFAULT NULL CHECK (paye_par IS NULL OR paye_par IN ('associe', 'exploitant', 'tiers'))"),
    ('id_associe_payeur', "TEXT DEFAULT NULL"),
    ('payeur_libelle', "TEXT DEFAULT NULL"),
    ('facture_au_nom', "TEXT DEFAULT NULL CHECK (facture_au_nom IS NULL OR facture_au_nom IN ('entite', 'tiers'))"),
    ('montant_tva_deductible',
     "INTEGER DEFAULT NULL CHECK (montant_tva_deductible IS NULL OR (typeof(montant_tva_deductible)='integer' "
     "AND montant_tva_deductible >= 0))"),
)
NOMS_COLONNES = tuple(nom for nom, _ in COLONNES)

_SURVEILLEES = ('date_service, fin_service, paye_par, id_associe_payeur, payeur_libelle, facture_au_nom, '
                'montant_tva_deductible, montant, id_facture_repartie')

_REGLES_DECLENCHEUR = (
    ("NEW.fin_service IS NOT NULL AND (NEW.date_service IS NULL OR NEW.fin_service < NEW.date_service)",
     'Depense : la fin de la prestation precede son debut ou sans date du service'),
    ("NEW.paye_par = 'associe' AND COALESCE(TRIM(NEW.id_associe_payeur), '') = ''",
     'Depense : un associe payeur est a indiquer'),
    ("NEW.paye_par = 'tiers' AND COALESCE(TRIM(NEW.payeur_libelle), '') = ''",
     'Depense : les initiales de la personne qui a paye sont a indiquer'),
    ("NEW.montant_tva_deductible IS NOT NULL AND NEW.montant_tva_deductible >= NEW.montant",
     'Depense : la TVA deductible doit etre inferieure au montant'),
    ("NEW.facture_au_nom = 'tiers' AND NEW.montant_tva_deductible IS NOT NULL",
     'Depense : une facture au nom dun tiers ne donne aucune TVA deductible'),
    ("COALESCE(NEW.id_facture_repartie, '') <> '' AND (NEW.date_service IS NOT NULL OR NEW.fin_service IS NOT NULL "
     "OR NEW.paye_par IS NOT NULL OR NEW.id_associe_payeur IS NOT NULL OR NEW.payeur_libelle IS NOT NULL "
     "OR NEW.facture_au_nom IS NOT NULL OR NEW.montant_tva_deductible IS NOT NULL)",
     'Depense : une part de facture repartie ne porte ni date du service ni payeur ni TVA'),
)

def _corps_declencheur():
    return '\n'.join(f"    SELECT RAISE(ABORT, '{message}') WHERE {condition};"
                     for condition, message in _REGLES_DECLENCHEUR)

def migrer_cpt6_depenses_rattachement(conn):
    """Documentation retirée de la version publique."""
    presentes = {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    for nom, definition in COLONNES:
        if nom not in presentes:
            conn.execute(f'ALTER TABLE depenses ADD COLUMN {nom} {definition}')
    corps = _corps_declencheur()
    conn.execute(f"CREATE TRIGGER IF NOT EXISTS trg_dep_cpt6_coherence_ins BEFORE INSERT ON depenses BEGIN\n{corps}\nEND")
    conn.execute(f"CREATE TRIGGER IF NOT EXISTS trg_dep_cpt6_coherence_upd BEFORE UPDATE OF {_SURVEILLEES} ON depenses "
                 f"BEGIN\n{corps}\nEND")

class RattachementInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

FAMILLE_EXPLOITANT = ('LMNP', 'LMP')
PAYEURS = ('associe', 'exploitant', 'tiers')
NOMS_PORTES = ('entite', 'tiers')

def date_iso_ou_none(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte if texte is not None else '').strip()
    if not brut:
        return None
    try:
        if '/' in brut:
            jour, mois, annee = brut.split('/')
            if len(annee) != 4:
                raise ValueError(brut)
            return date(int(annee), int(mois), int(jour)).isoformat()
        if len(brut) != 10:
            raise ValueError(brut)
        return date.fromisoformat(brut).isoformat()
    except ValueError:
        raise ValueError(brut)

def _texte_vide(valeur):
    from db.avis_taxe_fonciere import _CARACTERES_SANS_VALEUR
    return not any(c not in _CARACTERES_SANS_VALEUR for c in str(valeur or ''))

def _valeur(form, nom, existante, defaut=None):
    """Documentation retirée de la version publique."""
    if nom in form:
        brut = form.get(nom)
        brut = '' if brut is None else str(brut).strip()
        return True, (brut or None)
    return False, (existante.get(nom) if existante else defaut)

def regime_de_la_societe(conn, id_societe):
    """Documentation retirée de la version publique."""
    from db.fiscal.par_regime import regime_lu_par_la_synthese
    ligne = conn.execute('SELECT regime_fiscal FROM societes WHERE id_societe = ?', (id_societe,)).fetchone()
    return regime_lu_par_la_synthese({'regime_fiscal': ligne[0] if ligne else None})

def vide_rattachement():
    return {nom: None for nom in NOMS_COLONNES}

def lire_saisie_rattachement(form, montant, conn, id_societe, categorie, id_ligne_bancaire='', dep_existante=None):
    """Documentation retirée de la version publique."""
    ex = dict(dep_existante) if dep_existante else None
    part_repartie = bool(ex and (ex.get('id_facture_repartie') or '').strip())
    if part_repartie:
        if any(str(form.get(nom) or '').strip() for nom in NOMS_COLONNES + ('paye_par_choix',)):
            raise RattachementInvalide('V11', "Une part de facture répartie ne porte ni date du service, ni payeur, ni TVA : "
                                       "ces informations relèvent de la facture répartie.")
        return vide_rattachement()
    saisie = vide_rattachement()

    for nom in ('date_service', 'fin_service'):
        _, brut = _valeur(form, nom, ex)
        try:
            saisie[nom] = date_iso_ou_none(brut)
        except ValueError:
            raise RattachementInvalide('V1', "Date du service illisible : saisissez une date (JJ/MM/AAAA).")
    if saisie['fin_service'] and not saisie['date_service']:
        raise RattachementInvalide('V2', "Indiquez d'abord le premier jour de la prestation.")
    if saisie['fin_service'] and saisie['date_service'] and saisie['fin_service'] < saisie['date_service']:
        raise RattachementInvalide('V3', "La fin de la prestation précède son début.")

    if saisie['fin_service']:
        from db.fiscal._commun import sort_categorie, SORT_CASE, REGIME_BIC_IS
        if sort_categorie(categorie, REGIME_BIC_IS) == (SORT_CASE, '227'):
            raise RattachementInvalide('V12', "Un impôt ou une taxe se rattache à sa date de mise en recouvrement : "
                                       "pas de période (R-028, R-106).")

    regime = regime_de_la_societe(conn, id_societe)
    if 'paye_par_choix' in form:
        choix = str(form.get('paye_par_choix') or '').strip()
        paye_par, id_associe, libelle = None, None, None
        if choix.startswith('associe'):
            paye_par = 'associe'
            id_associe = choix.split(':', 1)[1].strip() if ':' in choix else ''
        elif choix in ('exploitant', 'tiers'):
            paye_par = choix
        elif choix:
            raise RattachementInvalide('V6', "Choisissez un associé de cette société.")
        if paye_par in ('tiers', 'exploitant'):
            libelle = str(form.get('payeur_libelle') or '').strip() or None
        saisie.update(paye_par=paye_par, id_associe_payeur=id_associe or None, payeur_libelle=libelle)
    elif ex:
        saisie.update(paye_par=ex.get('paye_par') or None, id_associe_payeur=ex.get('id_associe_payeur') or None,
                      payeur_libelle=ex.get('payeur_libelle') or None)
    if saisie['paye_par'] == 'exploitant' and regime not in FAMILLE_EXPLOITANT:
        raise RattachementInvalide('V4', "L'exploitant n'existe que pour le LMNP (entreprise individuelle) : dans une société, "
                                   "choisissez l'associé qui a payé.")
    if saisie['paye_par'] == 'associe':
        if regime in FAMILLE_EXPLOITANT:
            raise RattachementInvalide('V5', "Une entreprise individuelle n'a pas d'associé : choisissez « L'exploitant ou sa famille ».")

        inchange = bool(ex) and (ex.get('paye_par') == 'associe' and ex.get('id_societe') == id_societe
                                 and ex.get('id_associe_payeur') == saisie['id_associe_payeur'])
        if not saisie['id_associe_payeur'] or not (inchange or conn.execute(
                'SELECT 1 FROM associes WHERE id_associe = ? AND id_societe = ?',
                (saisie['id_associe_payeur'], id_societe)).fetchone()):
            raise RattachementInvalide('V6', "Choisissez un associé de cette société.")
    else:
        saisie['id_associe_payeur'] = None
    if saisie['paye_par'] == 'tiers' and _texte_vide(saisie['payeur_libelle']):
        raise RattachementInvalide('V7', "Initiales de la personne qui a payé : à renseigner.")
    if saisie['paye_par'] and str(id_ligne_bancaire or '').strip():
        raise RattachementInvalide('V8', "Une dépense payée hors banque ne se rapproche pas d'une ligne de la banque de la société.")

    _, nom_porte = _valeur(form, 'facture_au_nom', ex)
    if nom_porte not in (None,) + NOMS_PORTES:
        if str(nom_porte) == 'verifie':
            nom_porte = None
        else:
            raise RattachementInvalide('V10', "Nom porté sur la facture inconnu : choisissez « la société », « un tiers » ou « non vérifié ».")
    saisie['facture_au_nom'] = nom_porte

    present, brut_tva = _valeur(form, 'montant_tva_deductible', None)
    if present:
        tva = _tva_en_centimes(brut_tva)
    else:
        tva = ex.get('montant_tva_deductible') if ex else None
        if tva is not None and int(tva) >= int(montant or 0) and montant:
            raise RattachementInvalide('V9', "La TVA doit être inférieure au montant TTC.")
    if tva is not None and int(montant or 0) and tva >= int(montant):
        raise RattachementInvalide('V9', "La TVA doit être inférieure au montant TTC.")
    saisie['montant_tva_deductible'] = tva
    if tva is not None and saisie['facture_au_nom'] == 'tiers':
        raise RattachementInvalide('V10', "Une facture au nom d'un tiers ne donne aucune TVA déductible à la société (R-001) : "
                                   "videz le champ « Dont TVA déductible ».")
    return saisie

def _tva_en_centimes(brut):
    """Documentation retirée de la version publique."""
    if brut is None or not str(brut).strip():
        return None
    from helpers import euros_to_cents_ou_none
    cents = euros_to_cents_ou_none(str(brut).strip())
    if cents is None:
        raise RattachementInvalide('V9', "TVA déductible illisible : saisissez-la en euros, ou laissez le champ vide.")
    if cents < 0:
        raise RattachementInvalide('V9', "La TVA ne peut pas être négative.")
    return int(cents)

def valeurs_a_ecrire(saisie):
    """Documentation retirée de la version publique."""
    return tuple(saisie[nom] for nom in NOMS_COLONNES)

MENTION_DEFICIT = "Si l'exercice était en déficit, c'est le déficit reportable qui change, pas l'impôt."
MENTION_39C = "Pour le LMNP, l'effet sur l'impôt peut être nul (amortissement limité) : voir le cabinet."

def charge_ajoutee(touche):
    """Documentation retirée de la version publique."""
    return touche['sens'] == 'contribuable'

def phrase_geste_charge(touche):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import euros_fr
    verbe = 'diminue' if touche['delta_centimes'] > 0 else 'augmente'
    return f"Ce geste {verbe} de {euros_fr(abs(touche['delta_centimes']))} les charges de cet exercice."

def question_charge(touche):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    if touche['etat'] == garde.ETAT_PRESCRITE or touche['sens'] == garde.SENS_INCONNU:
        return garde.question_de(touche)
    if charge_ajoutee(touche):
        question = "La déclaration de cet exercice comptait-elle déjà cette charge ?"
        choix = [(garde.REPONSE_DEJA_COMPTE, "Oui : je mets seulement le logiciel à jour"),
                 (garde.REPONSE_PLUS_EXACTE, "Non : elle l'avait oubliée")]
    else:
        question = "La déclaration de cet exercice avait-elle déduit cette charge ?"
        choix = [(garde.REPONSE_PLUS_EXACTE, "Oui : elle l'avait déduite"),
                 (garde.REPONSE_DEJA_COMPTE, "Non : je mets seulement le logiciel à jour")]
    choix.append((garde.REPONSE_NE_SAIT_PAS, "Je ne sais pas"))
    if touche['etat'] == garde.ETAT_PRESUMEE:
        choix.append((garde.REPONSE_PAS_DEPOSEE, "Pas encore déposée"))
    return {'question': question, 'choix': choix}

def jeton_question(touche):
    """Documentation retirée de la version publique."""
    return f"{touche['nature']}|{touche['periode'][0]}|{touche['periode'][1]}|{touche['delta_centimes']}|{touche['etat']}"

def texte_suite_charge(touche, reponse, regime=None):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    from db.fiscal._commun import euros_fr
    if touche['etat'] == garde.ETAT_PRESCRITE:
        return garde.TEXTE_PRESCRITE
    if not reponse:
        raise ValueError("texte_suite_charge : la réponse du bailleur est obligatoire")
    suite = garde.suite_pour(touche, reponse)
    if touche['sens'] == garde.SENS_INCONNU:
        return garde.texte_suite(touche, reponse)
    ecart = euros_fr(abs(touche['delta_centimes']))

    declaration = garde._intitule(touche)
    if suite == garde.SUITE_RATTRAPAGE:
        return f"Logiciel mis à jour. La {declaration} reste juste : rien à déposer."
    if suite == garde.SUITE_LIBRE:
        return garde.TEXTE_PAS_DEPOSEE
    if suite == garde.SUITE_A_VERIFIER_CABINET:
        return f"À vérifier avec le cabinet : la {declaration} comptait-elle cette charge de {ecart} ?"
    debut = f"{declaration} {garde._segment_depot(touche)} : "
    mention_deficit = True
    if charge_ajoutee(touche):
        tete = f"le résultat déclaré était trop élevé de {ecart}. "
        if touche['nature'] == '2065':
            corps = garde._RECLAMATION_2065
            mention_deficit = False
        else:
            corps = f"Vous pouvez réclamer, au plus tard le {garde.date_fr(touche['fin_reclamation'])}."
    else:
        tete = f"le résultat déclaré était trop bas de {ecart}. "
        report = garde._REPORT_2031 if touche['nature'] == '2031' else ''
        interet = garde._INTERET_IR if touche['nature'] in garde._NATURES_INTERET_IR else garde._INTERET_IS
        corps = (f"Une déclaration rectificative est à déposer, au plus tard le "
                 f"{garde.date_fr(touche['fin_reprise'])}{report}. {interet}")
    texte = debut + tete + corps + (" " + MENTION_DEFICIT if mention_deficit else "")
    if regime in FAMILLE_EXPLOITANT:
        texte += " " + MENTION_39C
    return texte
