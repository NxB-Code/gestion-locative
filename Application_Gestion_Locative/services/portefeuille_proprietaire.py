"""Documentation retirée de la version publique."""
from db.core import fetchall, fetchone
from db.emprunts import etat_emprunt, lister_echeances, lister_emprunts
from db.fournisseurs import evaluer_alerte_contrat, get_contrats

_GRAVITE = {'orange': 3, 'gris': 2, 'vert': 1}
_MAX_CONTRATS = 3

def _actif_a(date_fin, jour_iso):
    """Documentation retirée de la version publique."""
    return not date_fin or str(date_fin)[:10] >= jour_iso

def _rattachement_actif(table, referentiel, colonne_id, colonne_fin, id_bien, jour_iso, tri):
    """Documentation retirée de la version publique."""
    lignes = fetchall(
        f'SELECT r.*, t.nom FROM {table} r JOIN {referentiel} t '
        f'ON t.{colonne_id}=r.{colonne_id} WHERE r.id_bien=? ORDER BY r.{tri} DESC', (id_bien,))
    actifs = [l for l in lignes if _actif_a(l.get(colonne_fin), jour_iso)]
    return actifs[0] if actifs else None

def _contrats(id_bien, jour):
    lignes = []

    for c in get_contrats(id_bien=id_bien, statut='Actif', archives=False):
        lignes.append({
            'id_fournisseur': c['id_fournisseur'], 'objet': c.get('objet') or '',
            'fournisseur': c.get('fournisseur_nom') or '', 'date_echeance': c.get('date_echeance') or '',
            'preavis_jours': int(c.get('preavis_jours') or 0),

            'orange': evaluer_alerte_contrat(c.get('date_echeance'), c.get('preavis_jours'), jour) is not None})
    lignes.sort(key=lambda l: (not l['date_echeance'], l['date_echeance']))
    return lignes

def _emprunts(bien):
    lignes = []
    for e in lister_emprunts(bien['id_societe'], bien['id_bien']):
        etat = etat_emprunt(e, lister_echeances(e['id_emprunt']))
        lignes.append({'id_emprunt': e['id_emprunt'], 'libelle': e['libelle'],
                       'capital': e['capital_emprunte'], 'etat': etat['etat'], 'etat_libelle': etat['libelle']})
    return lignes

def construire_proprietaire(bien, jour):
    """Documentation retirée de la version publique."""
    id_bien, jour_iso = bien['id_bien'], jour.isoformat()
    gest = _rattachement_actif('bien_gestionnaires', 'gestionnaires', 'id_gestionnaire', 'date_fin_mandat',
                               id_bien, jour_iso, 'date_debut_mandat')
    syndic = _rattachement_actif('bien_syndics', 'syndics', 'id_syndic', 'date_fin', id_bien, jour_iso, 'date_debut')
    contrats = _contrats(id_bien, jour)
    emprunts = _emprunts(bien)
    pire = max((e['etat'] for e in emprunts), key=_GRAVITE.get, default=None)
    prochain = fetchone("""SELECT MIN(date_prochaine) AS d FROM entretien_bien
                           WHERE id_bien=? AND COALESCE(actif,0)=1 AND COALESCE(date_prochaine,'')<>''""",
                        (id_bien,))['d']
    travaux = fetchone("""SELECT COUNT(*) AS n FROM travaux WHERE id_bien=? AND COALESCE(archive,0)=0
                          AND statut IN ('Planifié','En cours')""", (id_bien,))['n']
    sinistres = fetchone("""SELECT COUNT(*) AS n FROM sinistres WHERE id_bien=? AND COALESCE(archive,0)=0
                            AND statut IN ('Déclaré','En cours')""", (id_bien,))['n']
    return {
        'gestionnaire': {'actif': gest and {'id': gest['id_gestionnaire'], 'nom': gest['nom'],
                                            'type_mandat': (gest.get('type_mandat') or '').replace('_', ' '),
                                            'depuis': gest.get('date_debut_mandat') or ''},
                         'incoherent': bool(bien.get('gestion_deleguee')) and not gest},
        'syndic': {'actif': syndic and {'id': syndic['id_syndic'], 'nom': syndic['nom'],
                                        'depuis': syndic.get('date_debut') or ''}},
        'contrats': {'lignes': contrats[:_MAX_CONTRATS], 'autres': max(0, len(contrats) - _MAX_CONTRATS),
                     'total': len(contrats), 'prochain': contrats[0] if contrats else None,
                     'id_fournisseur_unique': contrats[0]['id_fournisseur']
                     if contrats and len({c['id_fournisseur'] for c in contrats}) == 1 else None},
        'emprunts': {'lignes': emprunts, 'total': len(emprunts), 'pire': pire},
        'entretien': {'prochain': prochain or '', 'travaux_ouverts': travaux, 'sinistres_ouverts': sinistres},
    }
