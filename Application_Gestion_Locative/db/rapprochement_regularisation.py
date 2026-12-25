"""Documentation retirée de la version publique."""
import logging
import re
from datetime import date
from decimal import Decimal

from db.core import fetchall, fetchone, execute, get_db_context
from services.refus_metier import RefusMetier

from services.rapprochement_engine import (
    SCORE_SEUIL,
    TOLERANCE_PCT,
    TYPES_FLUX_VALIDES,
    TYPES_ORIGINE_VALIDES,
    en_passe_rapprochement,
    calculer_score_regul as _engine_calculer_score_regul,
    _extraire_montant_centimes as _engine_extraire_montant_centimes,
    _extraire_date            as _engine_extraire_date,
    _extraire_libelle         as _engine_extraire_libelle,
    _extraire_reference       as _engine_extraire_reference,
    _extraire_id_bien         as _engine_extraire_id_bien,
    _extraire_id_flux         as _engine_extraire_id_flux,
    _normaliser_texte         as _engine_normaliser_texte,
    _parse_iso                as _engine_parse_iso,
)
from services.rapprochement_propositions import controler_coherence_origine_flux

_LOGGER = logging.getLogger(__name__)

STATUTS_VALIDES = {
    'non_rapproche',
    'rapprochement_propose',
    'rapproche_partiel',
    'rapproche_total',
    'ecart_a_verifier',
    'ignore',
}

METHODES_VALIDES = {'automatique', 'semi_automatique', 'manuel'}

def _normaliser_texte(texte: str) -> str:
    """Documentation retirée de la version publique."""
    return _engine_normaliser_texte(texte)

def _parse_iso(date_str: str):
    """Documentation retirée de la version publique."""
    return _engine_parse_iso(date_str)

def _extraire_montant_centimes(flux: dict, type_flux: str) -> int:
    """Documentation retirée de la version publique."""
    return _engine_extraire_montant_centimes(flux, type_flux)

def _extraire_date(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    return _engine_extraire_date(flux, type_flux)

def _extraire_libelle(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    return _engine_extraire_libelle(flux, type_flux)

def _extraire_reference(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    return _engine_extraire_reference(flux, type_flux)

def _extraire_id_bien(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    return _engine_extraire_id_bien(flux, type_flux)

def _extraire_id_flux(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    return _engine_extraire_id_flux(flux, type_flux)

def calculer_score(regul: dict, flux: dict, type_flux: str) -> int:
    """Documentation retirée de la version publique."""
    return _engine_calculer_score_regul(regul, flux, type_flux)

def _scanner_source(type_flux: str, regul: dict, deja_lies: set) -> list:
    """Documentation retirée de la version publique."""
    candidats = []

    if type_flux == 'flux_financier':
        lignes = fetchall(
            "SELECT * FROM flux_financiers WHERE (archive IS NULL OR archive = 0) ORDER BY mois_facturation DESC"
        )
    elif type_flux == 'depense':
        lignes = fetchall(
            "SELECT * FROM depenses WHERE (archive IS NULL OR archive = 0) ORDER BY date_depense DESC"
        )
    elif type_flux == 'releve_bancaire':
        lignes = fetchall(
            "SELECT * FROM releve_bancaire ORDER BY date_operation DESC"
        )
    elif type_flux == 'versement_gestionnaire':
        lignes = fetchall(
            "SELECT * FROM versements_gestionnaire ORDER BY date_versement DESC"
        )
    elif type_flux == 'quittance_importee':
        lignes = fetchall(
            "SELECT * FROM quittances_importees ORDER BY mois_couvert DESC"
        )
    else:
        return []

    for flux in lignes:
        flux = dict(flux)
        id_flux = _extraire_id_flux(flux, type_flux)
        if not id_flux:
            continue
        cle = (type_flux, id_flux)
        if cle in deja_lies:
            continue
        score = calculer_score(regul, flux, type_flux)
        if score >= SCORE_SEUIL:
            candidats.append({
                'type_flux':        type_flux,
                'id_flux':          id_flux,
                'montant_centimes': _extraire_montant_centimes(flux, type_flux),
                'score':            score,
                'libelle':          _extraire_libelle(flux, type_flux),
                'date_flux':        _extraire_date(flux, type_flux),
                'flux':             flux,
            })

    return candidats

@en_passe_rapprochement
def proposer_rapprochements_auto(id_reg: str) -> list:
    """Documentation retirée de la version publique."""
    regul = fetchone(
        """
        SELECT rc.*, l.id_bien_affecte
        FROM regularisations_charges rc
        LEFT JOIN locataires l ON l.id_locataire = rc.id_locataire
        WHERE rc.id_reg = ?
        """,
        (id_reg,)
    )
    if not regul:
        _LOGGER.warning("proposer_rapprochements_auto : id_reg '%s' introuvable", id_reg)
        return []

    regul = dict(regul)

    deja = fetchall(
        "SELECT type_flux, id_flux FROM rapprochements WHERE id_origine = ?",
        (id_reg,)
    )
    deja_lies = {(r['type_flux'], r['id_flux']) for r in deja}

    tous_candidats = []
    for type_flux in TYPES_FLUX_VALIDES:
        try:
            candidats = _scanner_source(type_flux, regul, deja_lies)
            tous_candidats.extend(candidats)
        except Exception as exc:
            _LOGGER.warning(
                "proposer_rapprochements_auto : erreur source '%s' pour regul '%s' : %s",
                type_flux, id_reg, exc
            )

    tous_candidats.sort(key=lambda c: c['score'], reverse=True)

    for c in tous_candidats:
        c.pop('flux', None)
    return tous_candidats

def _table_a_colonne_type_origine() -> bool:
    """Documentation retirée de la version publique."""
    try:
        rows = fetchall("PRAGMA table_info(rapprochements)") or []
        cols = {r['name'] for r in rows} if rows and 'name' in rows[0].keys() else \
               {r[1] for r in rows}
        return 'type_origine' in cols
    except Exception:
        return False

TEXTES_REFUS_COHERENCE = {
    'a_verifier': ("Ce rapprochement est impossible : l'élément d'origine ou la ligne choisie est introuvable, ou sa "
                   "société n'est pas connue. Rechargez la page et vérifiez les deux, puis recommencez."),
    'a_arbitrer': ("Ce rapprochement est impossible : l'élément d'origine et la ligne choisie relèvent de sociétés "
                   "différentes. Choisissez une ligne de la même société."),
}
TEXTE_REFUS_COHERENCE_INCONNU = "Ce rapprochement n'a pas pu être vérifié : le détail est dans le journal."

TEXTE_REFUS_DOCUMENT_PLUSIEURS_SOCIETES = (
    "Ce rapprochement est impossible : ce document est rattaché à des biens ou à des locataires de plusieurs sociétés. "
    "Ouvrez « Modifier le document », rubrique « Rattachements », ne gardez que ceux d'une seule société, puis recommencez.")
TEXTE_REFUS_TYPE_LIGNE_NON_CHOISI = (
    "Le type de la ligne à rapprocher n'est pas choisi : choisissez-le dans la liste, puis recommencez.")
TEXTE_REFUS_LIGNE_NON_CHOISIE = (
    "Aucune ligne n'est choisie pour ce rapprochement : choisissez la ligne à rapprocher, puis recommencez.")

def texte_refus_coherence(diag: dict) -> str:
    """Documentation retirée de la version publique."""
    statut = (diag.get('statut') or '').strip()
    message = (diag.get('message') or 'coherence origine/flux invalide').strip()
    logging.warning("Rapprochement refusé (%s) : %s", statut or 'statut absent', message)
    if statut == 'a_arbitrer' and not (diag.get('id_societe_flux') or '').strip():
        return TEXTE_REFUS_DOCUMENT_PLUSIEURS_SOCIETES
    return TEXTES_REFUS_COHERENCE.get(statut, TEXTE_REFUS_COHERENCE_INCONNU)

def creer_rapprochement_generique(
    type_origine: str,
    id_origine: str,
    type_flux: str,
    id_flux: str,
    montant_centimes: int,
    methode: str = 'manuel',
    score: int = 0,
    notes: str = '',
) -> int:
    """Documentation retirée de la version publique."""
    if type_origine not in TYPES_ORIGINE_VALIDES:
        raise ValueError(f"type_origine invalide : {type_origine!r}")
    if not (type_flux or '').strip():

        raise RefusMetier(TEXTE_REFUS_TYPE_LIGNE_NON_CHOISI)
    if type_flux not in TYPES_FLUX_VALIDES:

        logging.warning("Rapprochement : type de ligne hors liste : %r",
                        str(type_flux).replace('\r', ' ').replace('\n', ' '))
        raise ValueError(f"type_flux invalide : {type_flux!r}")
    if not (id_origine or '').strip():
        raise ValueError("id_origine obligatoire")
    if not (id_flux or '').strip():

        raise RefusMetier(TEXTE_REFUS_LIGNE_NON_CHOISIE)
    if methode not in METHODES_VALIDES:
        raise ValueError(f"methode invalide : {methode!r}")
    if int(montant_centimes or 0) < 0:
        raise ValueError("montant_centimes doit etre positif")

    existant = fetchone(
        "SELECT id_rapprochement FROM rapprochements "
        "WHERE id_origine = ? AND type_flux = ? AND id_flux = ?",
        (id_origine, type_flux, id_flux)
    )
    if existant:

        raise RefusMetier(
            "Ce rapprochement existe déjà : rien n'a été ajouté. "
            "Ouvrez la liste des rapprochements pour le retrouver."
        )

    diag = controler_coherence_origine_flux(
        type_origine=type_origine,
        id_origine=id_origine,
        type_flux=type_flux,
        id_flux=id_flux,
    )
    if not diag.get('ok'):
        raise RefusMetier(texte_refus_coherence(diag))

    date_auj = date.today().isoformat()
    avec_type_origine = _table_a_colonne_type_origine()
    with get_db_context(commit=True) as conn:
        if avec_type_origine:
            cur = conn.execute(
                """
                INSERT INTO rapprochements
                    (id_origine, type_flux, id_flux, montant_centimes, statut, methode,
                     score_confiance, notes, date_rapprochement, type_origine)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (id_origine, type_flux, id_flux, int(montant_centimes or 0),
                 'rapprochement_propose', methode, int(score or 0), notes,
                 date_auj, type_origine)
            )
        else:

            cur = conn.execute(
                """
                INSERT INTO rapprochements
                    (id_origine, type_flux, id_flux, montant_centimes, statut, methode,
                     score_confiance, notes, date_rapprochement)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (id_origine, type_flux, id_flux, int(montant_centimes or 0),
                 'rapprochement_propose', methode, int(score or 0), notes,
                 date_auj)
            )
        id_rappr = cur.lastrowid

    if type_origine == 'regularisation':
        try:
            calculer_statut_consolide(id_origine)
        except Exception as exc:
            _LOGGER.warning(
                "creer_rapprochement_generique : echec calcul statut consolide : %s",
                exc,
            )

    return id_rappr

def get_rapprochements_par_origine(type_origine: str, id_origine: str) -> list:
    """Documentation retirée de la version publique."""
    if _table_a_colonne_type_origine():
        return fetchall(
            """
            SELECT * FROM rapprochements
            WHERE type_origine = ? AND id_origine = ?
            ORDER BY date_rapprochement DESC, id_rapprochement DESC
            """,
            (type_origine, id_origine),
        ) or []

    return fetchall(
        """
        SELECT * FROM rapprochements
        WHERE id_origine = ?
        ORDER BY date_rapprochement DESC, id_rapprochement DESC
        """,
        (id_origine,),
    ) or []

def supprimer_rapprochement_generique(
    type_origine: str,
    id_origine: str,
    type_flux: str,
    id_flux: str,
) -> bool:
    """Documentation retirée de la version publique."""
    if type_origine not in TYPES_ORIGINE_VALIDES:
        return False

    if _table_a_colonne_type_origine():
        ligne = fetchone(
            "SELECT id_rapprochement FROM rapprochements "
            "WHERE type_origine = ? AND id_origine = ? AND type_flux = ? AND id_flux = ?",
            (type_origine, id_origine, type_flux, id_flux),
        )
    else:
        ligne = fetchone(
            "SELECT id_rapprochement FROM rapprochements "
            "WHERE id_origine = ? AND type_flux = ? AND id_flux = ?",
            (id_origine, type_flux, id_flux),
        )
    if not ligne:
        return False
    return supprimer_rapprochement(ligne['id_rapprochement'])

def creer_rapprochement(
    id_reg: str,
    type_flux: str,
    id_flux: str,
    montant_centimes: int,
    methode: str = 'manuel',
    score: int = 0,
    notes: str = '',
) -> int:
    """Documentation retirée de la version publique."""
    return creer_rapprochement_generique(
        type_origine='regularisation',
        id_origine=id_reg,
        type_flux=type_flux,
        id_flux=id_flux,
        montant_centimes=montant_centimes,
        methode=methode,
        score=score,
        notes=notes,
    )

def supprimer_rapprochement(id_rapprochement: int) -> bool:
    """Documentation retirée de la version publique."""
    ligne = fetchone(
        "SELECT id_origine FROM rapprochements WHERE id_rapprochement = ?",
        (id_rapprochement,)
    )
    if not ligne:
        return False

    id_reg = ligne['id_origine']

    type_origine = 'regularisation'
    if _table_a_colonne_type_origine():
        try:
            row_to = fetchone(
                "SELECT type_origine FROM rapprochements "
                "WHERE id_rapprochement = ?",
                (id_rapprochement,),
            )
            if row_to:
                type_origine = row_to.get('type_origine') or 'regularisation'
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (db/rapprochement_regularisation.py:supprimer_rapprochement) — dette 12d", exc_info=True)
            pass

    from db.operations import _tout_ou_rien  # noqa: PLC0415 (échec avant validation + retour arrière réussi = AnnulationEchouee)
    with get_db_context(commit=True) as conn, _tout_ou_rien(conn):
        conn.execute(
            "DELETE FROM rapprochements WHERE id_rapprochement = ?",
            (id_rapprochement,)
        )

        if type_origine == 'regularisation':
            calculer_statut_consolide(id_reg, _connexion=conn)

    return True

def get_rapprochements_par_regularisation(id_reg: str) -> list:
    """Documentation retirée de la version publique."""
    return get_rapprochements_par_origine('regularisation', id_reg)

def calculer_statut_consolide(id_reg: str, _connexion=None) -> str:
    """Documentation retirée de la version publique."""

    if _connexion is None:
        _un, _tous, _ecrire = fetchone, fetchall, execute
    else:
        _un = lambda q, p=(): (lambda r: dict(r) if r else None)(_connexion.execute(q, p).fetchone())
        _tous = lambda q, p=(): [dict(r) for r in _connexion.execute(q, p).fetchall()]
        _ecrire = lambda q, p=(): _connexion.execute(q, p)
    regul = _un(
        "SELECT total_decompte_syndic, statut_rapprochement FROM regularisations_charges WHERE id_reg = ?",
        (id_reg,)
    )
    if not regul:
        return 'non_rapproche'

    if regul.get('statut_rapprochement') == 'ignore':
        return 'ignore'

    if _table_a_colonne_type_origine():
        lignes = _tous(
            "SELECT statut, montant_centimes FROM rapprochements "
            "WHERE id_origine = ? AND type_origine = 'regularisation'",
            (id_reg,)
        )
    else:
        lignes = _tous(
            "SELECT statut, montant_centimes FROM rapprochements WHERE id_origine = ?",
            (id_reg,)
        )

    if not lignes:
        nouveau_statut = 'non_rapproche'
    else:

        lignes_actives = [l for l in lignes if l.get('statut') != 'ignore']
        if not lignes_actives:
            nouveau_statut = 'non_rapproche'
        else:
            toutes_proposees = all(
                l.get('statut') == 'rapprochement_propose' for l in lignes_actives
            )
            if toutes_proposees:
                nouveau_statut = 'rapprochement_propose'
            else:
                lignes_validees = [
                    l for l in lignes_actives
                    if l.get('statut') not in ('rapprochement_propose', 'ignore')
                ]
                total_decompte = int(regul.get('total_decompte_syndic') or 0)
                somme_validee  = sum(int(l.get('montant_centimes') or 0) for l in lignes_validees)

                if total_decompte > 0:
                    ecart_relatif = abs(total_decompte - somme_validee) / max(total_decompte, 1)
                    if ecart_relatif <= TOLERANCE_PCT:
                        nouveau_statut = 'rapproche_total'
                    elif somme_validee < total_decompte:
                        nouveau_statut = 'rapproche_partiel'
                    else:
                        nouveau_statut = 'ecart_a_verifier'
                else:
                    nouveau_statut = 'rapproche_partiel' if lignes_validees else 'rapprochement_propose'

    _ecrire(
        "UPDATE regularisations_charges SET statut_rapprochement = ? WHERE id_reg = ?",
        (nouveau_statut, id_reg)
    )
    return nouveau_statut

def valider_rapprochement(id_rapprochement: int) -> bool:
    """Documentation retirée de la version publique."""
    if _table_a_colonne_type_origine():
        ligne = fetchone(
            "SELECT id_origine, type_origine, type_flux, id_flux, montant_centimes "
            "FROM rapprochements WHERE id_rapprochement = ?",
            (id_rapprochement,),
        )
    else:
        ligne = fetchone(
            "SELECT id_origine, type_flux, id_flux, montant_centimes "
            "FROM rapprochements WHERE id_rapprochement = ?",
            (id_rapprochement,),
        )
    if not ligne:
        return False

    id_reg = ligne['id_origine']

    type_origine = ligne.get('type_origine') if hasattr(ligne, 'keys') else None
    type_origine = (type_origine or 'regularisation').strip()
    type_flux = (ligne.get('type_flux') or '').strip()
    id_flux = (ligne.get('id_flux') or '').strip()

    diag = controler_coherence_origine_flux(
        type_origine=type_origine,
        id_origine=id_reg,
        type_flux=type_flux,
        id_flux=id_flux,
    )
    if not diag.get('ok'):
        note = (
            f"[{date.today().isoformat()}] validation refusee "
            f"({diag.get('statut') or 'a_verifier'}): "
            f"{diag.get('message') or 'coherence origine/flux invalide'}"
        )
        execute(
            "UPDATE rapprochements "
            "SET statut = 'ecart_a_verifier', "
            "    notes = CASE "
            "      WHEN COALESCE(notes, '') = '' THEN ? "
            "      ELSE notes || char(10) || ? "
            "    END "
            "WHERE id_rapprochement = ?",
            (note, note, id_rapprochement),
        )
        return False

    if type_origine == 'regularisation':
        regul = fetchone(
            "SELECT total_decompte_syndic FROM regularisations_charges WHERE id_reg = ?",
            (id_reg,)
        )
        total_decompte = int((regul or {}).get('total_decompte_syndic') or 0)
        montant_ligne  = int(ligne.get('montant_centimes') or 0)
        if total_decompte > 0:
            ecart = abs(total_decompte - montant_ligne) / max(total_decompte, 1)
            statut_ligne = 'rapproche_total' if ecart <= TOLERANCE_PCT else 'rapproche_partiel'
        else:
            statut_ligne = 'rapproche_partiel'
    else:

        statut_ligne = 'rapproche_partiel'

    execute(
        "UPDATE rapprochements SET statut = ? WHERE id_rapprochement = ?",
        (statut_ligne, id_rapprochement)
    )

    if type_origine == 'regularisation':
        try:
            calculer_statut_consolide(id_reg)
        except Exception as exc:
            _LOGGER.warning("valider_rapprochement : echec calcul statut consolide : %s", exc)

    return True

def ignorer_regularisation(id_reg: str) -> bool:
    """Documentation retirée de la version publique."""
    regul = fetchone(
        "SELECT id_reg FROM regularisations_charges WHERE id_reg = ?",
        (id_reg,)
    )
    if not regul:
        return False

    execute(
        "UPDATE regularisations_charges SET statut_rapprochement = 'ignore' WHERE id_reg = ?",
        (id_reg,)
    )
    return True

def get_regularisations(
    annee=None,
    id_syndic=None,
    id_gestionnaire=None,
    statut_rapprochement=None,
):
    """Documentation retirée de la version publique."""

    clauses = ["(r.archive = 0 OR r.archive IS NULL)"]
    params = []

    if annee:
        clauses.append("r.annee = ?")
        params.append(int(annee))
    if id_syndic:
        clauses.append("r.id_syndic = ?")
        params.append(id_syndic)
    if id_gestionnaire:
        clauses.append("r.id_gestionnaire = ?")
        params.append(id_gestionnaire)
    if statut_rapprochement:
        clauses.append("r.statut_rapprochement = ?")
        params.append(statut_rapprochement)

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""

    sql = """
        SELECT r.*, l.identite_complete, b.adresse_complete,
               s.nom AS nom_syndic, g.nom AS nom_gestionnaire,
               (SELECT COUNT(*) FROM regularisation_lignes rl WHERE rl.id_reg = r.id_reg) AS nb_lignes,
               (SELECT COUNT(*) FROM rapprochements rrf WHERE rrf.id_origine = r.id_reg) AS nb_rapprochements
        FROM regularisations_charges r
        LEFT JOIN locataires l ON r.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN syndics s ON r.id_syndic = s.id_syndic
        LEFT JOIN gestionnaires g ON r.id_gestionnaire = g.id_gestionnaire
    """ + where + " ORDER BY r.annee DESC, l.identite_complete"

    return fetchall(sql, params) if params else fetchall(sql)

def get_regularisations_par_syndic(id_syndic: str) -> list:
    """Documentation retirée de la version publique."""
    return get_regularisations(id_syndic=id_syndic)

def get_regularisations_par_gestionnaire(id_gestionnaire: str) -> list:
    """Documentation retirée de la version publique."""
    return get_regularisations(id_gestionnaire=id_gestionnaire)

def get_auto_fill_tiers_pour_bien(id_bien: str) -> dict:
    """Documentation retirée de la version publique."""
    syndic = fetchone(
        """
        SELECT bs.id_syndic FROM bien_syndics bs
        WHERE bs.id_bien = ? AND bs.date_fin = ''
        ORDER BY bs.date_debut DESC LIMIT 1
        """,
        (id_bien,)
    )
    gestionnaire = fetchone(
        """
        SELECT bg.id_gestionnaire FROM bien_gestionnaires bg
        WHERE bg.id_bien = ? AND bg.date_fin_mandat = ''
        ORDER BY bg.date_debut_mandat DESC LIMIT 1
        """,
        (id_bien,)
    )
    return {
        'id_syndic':       (syndic or {}).get('id_syndic') or '',
        'id_gestionnaire': (gestionnaire or {}).get('id_gestionnaire') or '',
    }

MESSAGE_MONTANT_ILLISIBLE_EUROS = ("Montant illisible : écrivez-le en euros, par exemple 150 ou 150,25. "
                                   "Rien n'a été enregistré.")
MESSAGE_PROPOSITION_ILLISIBLE = ("Cette proposition n'a pas pu être lue. Rien n'a été enregistré. "
                                 "Relancez la recherche de propositions, ou saisissez le montant vous-même en euros.")
MESSAGE_MONTANT_ZERO = ("Le montant doit être supérieur à 0 €. Rien n'a été enregistré. "
                        "Écrivez le montant réellement payé, par exemple 150 ou 150,25.")
MONTANT_MAX_CENTIMES =10 ** 12 - 1

def lire_montant_et_score(form):
    """Documentation retirée de la version publique."""
    from helpers import euros_saisis_en_centimes
    score_brut = (form.get('score_confiance') or '0').strip()
    if not re.fullmatch(r'-?[0-9]{1,6}(\.[0-9]{1,20})?', score_brut):
        return 0, 0, MESSAGE_PROPOSITION_ILLISIBLE
    score = max(0, min(100, int(Decimal(score_brut))))
    if 'montant' in form:
        try:
            centimes = euros_saisis_en_centimes(form.get('montant'))
        except ValueError:
            from helpers import avec_raison
            return 0, score, avec_raison(MESSAGE_MONTANT_ILLISIBLE_EUROS, form.get('montant'))
    else:
        brut = (form.get('montant_centimes') or '').strip()
        if not re.fullmatch(r'[0-9]{1,12}', brut):
            return 0, score, MESSAGE_PROPOSITION_ILLISIBLE
        centimes = int(brut)
    if centimes > MONTANT_MAX_CENTIMES:
        return 0, score, MESSAGE_MONTANT_ILLISIBLE_EUROS
    if centimes <= 0:
        return 0, score, MESSAGE_MONTANT_ZERO
    return centimes, score, ''

def lignes_manuelles_x100(rapprochements):
    """Documentation retirée de la version publique."""
    from services.rapprochement_engine import _extraire_montant_centimes as montant_du_flux
    from services.rapprochement_propositions import _lire_flux
    signalees = set()
    for r in rapprochements:
        centimes = int(r.get('montant_centimes') or 0)
        if r.get('methode') != 'manuel' or centimes <= 0:
            continue
        flux = _lire_flux(r.get('type_flux'), r.get('id_flux'))
        if flux and montant_du_flux(flux, r.get('type_flux')) == centimes * 100:
            signalees.add(r['id_rapprochement'])
    return signalees
