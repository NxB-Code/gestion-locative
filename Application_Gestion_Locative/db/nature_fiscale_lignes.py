"""Documentation retirée de la version publique."""
from db.core import fetchone
from db.migration_nature_fiscale import DEDUCTIBLE, NATURES, NON_DEDUCTIBLE

class ControleNatures:
    def __init__(self, brutes, nb_lignes):
        self._brutes = list(brutes or [])
        self._nb_lignes = nb_lignes
        self.decomptees = bool(self._brutes) and len(self._brutes) == nb_lignes
        self.comptage_faux = bool(nb_lignes and self._brutes and not self.decomptees)
        self.hors_liste = []
        self.sur_recuperable = []
        self._neutralise = False
        self._refus = None

    def lire(self, i, recuperable, nom_ligne):
        """Documentation retirée de la version publique."""
        nature = (self._brutes[i] if self.decomptees else DEDUCTIBLE).strip()
        if nature not in NATURES:
            self.hors_liste.append(nom_ligne)
            return DEDUCTIBLE
        if nature == NON_DEDUCTIBLE and recuperable == 1:
            self.sur_recuperable.append(nom_ligne)
        return nature

    def reinitialiser(self):
        """Documentation retirée de la version publique."""
        self.comptage_faux = False
        self._neutralise = True
        self.hors_liste.clear()
        self.sur_recuperable.clear()

    def _liste_perimee(self, form, annee):
        """Documentation retirée de la version publique."""
        if self._brutes or not self._nb_lignes or self._neutralise:
            return False
        id_loc = (form.get('id_locataire') or '').strip()
        if not id_loc or not annee:
            return False
        return fetchone("SELECT 1 FROM regularisation_lignes WHERE id_reg = ? AND nature_fiscale = ?",
                        (f"REG-{annee}-{id_loc}", NON_DEDUCTIBLE)) is not None

    def refus(self, form=None, annee=0):
        """Documentation retirée de la version publique."""
        if self._refus is None:
            self._refus = self._calculer(form, annee) or ''
        return self._refus or None

    def _calculer(self, form, annee):
        if self.comptage_faux:
            return ("Le formulaire de ventilation est incomplet ou périmé (indicateurs « fiscalité » manquants ou en "
                    "trop). Rien n'a été enregistré : vérifiez la colonne « Fiscalité » de chaque poste, puis "
                    "enregistrez de nouveau.")
        if form is not None and self._liste_perimee(form, annee):
            return ("Ce formulaire date d'avant le choix de la fiscalité des lignes : rechargez la page. Rien n'a été "
                    "enregistré : une ligne de cette régularisation est « non déductible » et cet ancien formulaire "
                    "l'aurait remise en « déductible ».")
        if self.hors_liste:
            return ("Fiscalité illisible sur le(s) poste(s) : " + ', '.join(self.hors_liste) + ". Rien n'a été "
                    "enregistré : choisissez « Déductible » ou « Non déductible des revenus fonciers » dans la colonne « Fiscalité » "
                    "de chacun.")
        if self.sur_recuperable:
            return ("Poste(s) envoyé(s) comme « non déductible » alors qu'ils sont récupérables : "
                    + ', '.join(self.sur_recuperable) + ". Rien n'a été enregistré : une charge récupérée sur le "
                    "locataire est toujours déductible, et l'écran l'affiche maintenant « Déductible » (grisé). "
                    "Enregistrez de nouveau avec « Déductible » ; si ce poste reste à votre charge, décochez "
                    "« récupérable » puis choisissez « Non déductible des revenus fonciers ».")
        return None
