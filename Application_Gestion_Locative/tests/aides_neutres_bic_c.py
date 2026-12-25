"""Documentation retirée de la version publique."""
from db.fiscal import get_synthese_fiscale_v2
from tests.test_bic_a_recettes_dues import _bien, _locataire, _societe, _sql

SOC = 'SOC-BC'
BM1 = 'BIEN-BC-1'

def _soc(db, cloture='30/06', regime='IS', forme='SCI', id_soc=SOC):
    _societe(db, id_soc, regime)
    _sql(db, "UPDATE societes SET date_cloture_exercice = ?, forme_juridique = ? WHERE id_societe = ?",
         (cloture, forme, id_soc))

def _un_bien(db, cloture='30/06', regime='IS', forme='SCI', id_soc=SOC, id_bien=BM1, loc='LA'):
    _soc(db, cloture, regime, forme, id_soc)
    _bien(db, id_bien, id_soc)
    _locataire(db, loc, id_bien)

def _depense(db, id_dep, date_dep, montant, id_soc=SOC, id_bien=BM1, categorie='Assurance'):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0)",
         (id_dep, date_dep, categorie, categorie, montant, id_soc, id_bien))

def _amortissement(db, id_amort, valeur, duree, debut, id_bien=BM1):
    _sql(db, "INSERT INTO amortissements (id_amort, id_bien, type_amort, libelle, valeur_origine, duree_annees, "
             "date_debut, cumul_amorti, statut) VALUES (?, ?, 'Bâti', 'Bâtiment', ?, ?, ?, 0, 'En cours')",
         (id_amort, id_bien, valeur, duree, debut))

def _v2(annee, id_soc=SOC):
    return get_synthese_fiscale_v2(annee, id_soc)['societes'][0]

def _codes(societe):
    return [p['code'] for p in societe.get('alertes_provisoires', [])]
