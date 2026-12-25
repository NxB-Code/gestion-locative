"""Documentation retirée de la version publique."""
from contextlib import contextmanager

from db import journal_clotures as jc

class QuestionExerciceDeclare(Exception):
    """Documentation retirée de la version publique."""

    def __init__(self, decision):
        super().__init__('Une réponse du bailleur est nécessaire avant d\'enregistrer ce changement.')
        self.decision = decision

class CleDeReponseEnDouble(RuntimeError):
    """Documentation retirée de la version publique."""

def _cle_reponse(touche):
    """Documentation retirée de la version publique."""
    return f"{touche['nature']}__{touche['periode'][0]}__{touche['periode'][1]}"

def cle_avec_societe(touche):
    """Documentation retirée de la version publique."""
    return f"{touche['id_societe']}__{_cle_reponse(touche)}"

def cle_selon_societes(touchees):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    societes = {t['id_societe'] for t in touchees if t['etat'] != garde.ETAT_PRESCRITE}
    return cle_avec_societe if len(societes) >= 2 else _cle_reponse

def verifier_cles_uniques(touchees, cle=None):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    cle = cle or _cle_reponse
    vues = set()
    for t in touchees:
        if t['etat'] == garde.ETAT_PRESCRITE:
            continue
        k = cle(t)
        if k in vues:
            raise CleDeReponseEnDouble(
                f"Deux déclarations touchées ont la même clé de réponse « {k} » : le geste doit passer une clé qui "
                "contient la société (paramètre `cle`).")
        vues.add(k)

def decision_avec_reponses(conn, faits_avant, faits_apres, form, aujourdhui, cle=None):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    from db.depenses_rattachement import jeton_question
    cle = cle or _cle_reponse
    touchees = garde.declarations_touchees(conn, faits_avant, faits_apres, aujourdhui)
    reponses, manque = {}, False
    for t in touchees:
        if t['etat'] == garde.ETAT_PRESCRITE:
            continue
        rep = (form.get('reponse__' + cle(t)) or '').strip()

        if (form.get('jeton__' + cle(t)) or '') != jeton_question(t):
            rep = ''
        try:
            valable = bool(rep) and garde.suite_pour(t, rep) is not None
        except ValueError:
            valable = False
        if valable:
            reponses[cle(t)] = rep
        else:
            manque = True
    return {'touchees': touchees, 'reponses': reponses, 'manque': manque}

def journaliser_decision(conn, decision, texte_de, cle=None):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    from db.declarations_deposees import journaliser_reponse
    cle = cle or _cle_reponse
    textes = []
    for t in decision['touchees']:
        if t['etat'] == garde.ETAT_PRESCRITE:
            journaliser_reponse(conn, t, 'prescrite', None)
            if garde.TEXTE_PRESCRITE not in textes:
                textes.append(garde.TEXTE_PRESCRITE)
            continue
        rep = decision['reponses'][cle(t)]
        journaliser_reponse(conn, t, rep, garde.suite_pour(t, rep))
        textes.append(texte_de(t, rep))
    return textes

def phrase_ecart_loyers(touche):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import euros_fr
    delta = touche['delta_centimes']
    annee = touche['periode'][1][:4]
    if delta > 0:
        return f"Cette modification ajoute {euros_fr(abs(delta))} aux loyers encaissés en {annee}."
    if delta < 0:
        return f"Cette modification retire {euros_fr(abs(delta))} des loyers encaissés en {annee}."
    return ''

class GardeDesLoyers:
    """Documentation retirée de la version publique."""

    def __init__(self, conn, reponses, cle=None):
        self.conn = conn
        self.reponses = reponses or {}
        self.cle = cle
        self.avant = {}
        self.decision = None
        self.textes = []

    def suivre(self, id_transaction):
        """Documentation retirée de la version publique."""
        from db.faits_declares import faits_du_flux
        if id_transaction not in self.avant:
            self.avant[id_transaction] = faits_du_flux(self.conn, id_transaction)

    def suivre_nouveau(self, id_transaction):
        """Documentation retirée de la version publique."""
        if id_transaction not in self.avant:
            self.avant[id_transaction] = []

    def conclure(self, texte_de=None):
        """Documentation retirée de la version publique."""
        from db import garde_exercice_clos as garde
        from db.faits_declares import faits_du_flux
        faits_avant = [f for faits in self.avant.values() for f in faits]
        faits_apres = [f for i in self.avant for f in faits_du_flux(self.conn, i)]
        decision = decision_avec_reponses(self.conn, faits_avant, faits_apres, self.reponses, jc.aujourdhui_defaut(),
                                          cle=self.cle)
        verifier_cles_uniques(decision['touchees'], self.cle)
        self.decision = decision
        if decision['manque']:
            raise QuestionExerciceDeclare(decision)
        self.textes = journaliser_decision(self.conn, decision, texte_de or garde.texte_suite, cle=self.cle)

@contextmanager
def garde_des_loyers(conn, ids_transaction, reponses, cle=None):
    """Documentation retirée de la version publique."""
    garde = GardeDesLoyers(conn, reponses, cle=cle)
    for i in ids_transaction:
        garde.suivre(i)
    yield garde
    garde.conclure()

def garde_du_loyer(conn, id_transaction, reponses, cle=None):
    """Documentation retirée de la version publique."""
    from db.loyers import _plan_cache_chaine
    ids = [id_transaction]
    ligne = conn.execute("SELECT id_locataire FROM flux_financiers WHERE id_transaction = ?",
                         (id_transaction,)).fetchone()
    id_locataire = ligne['id_locataire'] if ligne else None
    plan = _plan_cache_chaine(conn, id_locataire) if id_locataire else None
    if plan is not None:
        ids += [p['id_transaction'] for p in plan]
    return garde_des_loyers(conn, ids, reponses, cle=cle)
