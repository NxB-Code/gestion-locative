"""Documentation retirée de la version publique."""
from itertools import combinations

from db.frais_banque import _SQL_FRAIS
from db.paye_par_locataire import MODE
from db.rapprochement_loyers import (_date_fr, _de, _ecart_en_mois, _euros, _jour, _journal_des_rattachements, _proximite,
                                     comptes_des_paiements, libelle_mois, mots_du_nom, note_bien_avant_la_banque)
from db.regularisation_banque import _SQL_DOSSIERS, _refus
from db.regularisation_paiements import restes_a_payer
from db.ventilation_loyers import ventiler_chaine_locataire

_SOMMES_AU_PLUS = 6

def _sommes_dues(conn):
    """Documentation retirée de la version publique."""
    dues = {}
    for f in conn.execute(_SQL_FRAIS).fetchall():
        if not f['date_paiement']:
            dues.setdefault((f['id_societe'], f['id_locataire']), []).append(
                {'montant': f['montant'], 'nom': f['nom'], 'depuis': str(f['date_depense'])[:10], 'dossier': None,
                 'texte': f"le frais avancé « {f['nature']} »"})
    dossiers = [dict(d) for d in conn.execute(_SQL_DOSSIERS).fetchall() if d['id_reg']]
    restes = restes_a_payer([d['id_reg'] for d in dossiers], conn)
    for d in dossiers:
        reste = restes[d['id_reg']]['reste']
        if reste > 0:
            dues.setdefault((d['id_societe'], d['id_locataire']), []).append(
                {'montant': reste, 'nom': d['nom'], 'depuis': f"{d['annee']}-01-01", 'dossier': dict(d, reste=reste),
                 'texte': f"la régularisation de {d['annee']}"})
    return dues

def _compte(conn, id_locataire, journal=None):
    """Documentation retirée de la version publique."""
    compte = ventiler_chaine_locataire(id_locataire, conn=conn)
    total = compte.reste_ouverture
    cumuls = [(total, None)]
    for mois in compte.mois:
        total += mois.reste
        cumuls.append((total, mois))
    relies = {r[0] for r in conn.execute("SELECT id_transaction FROM flux_financiers WHERE id_locataire = ? AND rapproche = 1",
                                         (id_locataire,)).fetchall()}
    libres = comptes_des_paiements(conn, id_locataire, journal)[0]
    notes = [(_jour(d), m.mois, int(d['montant_paye'] or 0)) for m in compte.mois for d in libres.get(m.id_transaction, [])
             if d['mode_paiement'] not in ('Espèces', MODE)]
    return compte.mois, cumuls, relies, notes

def _loyer_ou_noter(mois, relies, mois_banque):
    """Documentation retirée de la version publique."""
    libres = [m.mois for m in mois if m.id_transaction not in relies and _ecart_en_mois(m.mois, mois_banque) is not None]
    if not libres:
        return 'le prochain loyer, une fois créé'
    return 'le loyer ' + _de(libelle_mois(min(libres, key=lambda m: (_ecart_en_mois(m, mois_banque), m))))

def _liste(sommes):
    textes = [f"{s['texte']} ({_euros(s['montant'])})" for s in sommes]
    return textes[0] if len(textes) == 1 else ', '.join(textes[:-1]) + ' et ' + textes[-1]

def _proches(notes, jour):
    """Documentation retirée de la version publique."""
    return [n for n in notes if _proximite([{'date_paiement': n[0]}], jour) != 'loin'
            and not (n[0][:7] < jour[:7] and note_bien_avant_la_banque([(n[2], n[0])], n[2], jour))]

def _deja_notes(notes, jour, loyers, totaux):
    """Documentation retirée de la version publique."""
    proches = [n for n in _proches(notes, jour) if 0 < n[2] <= loyers]
    choix = [c for c in [proches, *([n] for n in proches)] if c and sum(n[2] for n in c) <= loyers]
    justes = [c for c in choix if loyers - sum(n[2] for n in c) in totaux]
    return (justes or choix or [[]])[0], bool(justes)

def _puis(loyers, ou, notes):
    """Documentation retirée de la version publique."""
    if not notes:
        return f", puis {_euros(loyers)} sur {ou}."
    reste = loyers - sum(n[2] for n in notes)
    liste = ', '.join(f"{_euros(m)} le {_date_fr(j)} sur le loyer {_de(libelle_mois(mois))}" for j, mois, m in notes)
    suite = f'notez encore {_euros(reste)} sur {ou}' if reste else "n'y ajoutez rien"
    return (f". Loyers déjà notés à la main : {liste}. S'ils viennent {'tous ' if len(notes) > 1 else ''}de ce virement, {suite} ; sinon, "
            f"notez {_euros(loyers)} sur {ou}{', moins ceux qui en viennent' if len(notes) > 1 else ''}.")

def avis_avant_partage(conn, id_ligne, id_locataire, loyer):
    """Documentation retirée de la version publique."""
    jour, entier = conn.execute("SELECT date_operation, montant FROM releve_bancaire WHERE id_ligne = ?", (id_ligne,)).fetchone()
    notes = [n for n in _proches(_compte(conn, id_locataire)[3], str(jour)[:10]) if n[2] != loyer and 0 < n[2] <= entier]
    liste = ', '.join(f"{_euros(m)} le {_date_fr(j)} sur le loyer {_de(libelle_mois(mois))}" for j, mois, m in notes)
    si, lequel, tous = (("S'il", 'ce paiement', '') if len(notes) == 1 else
                        ("Si l'un d'eux", 'celui-là', f" (s'ils en viennent tous, leur total doit faire {_euros(loyer)})"))
    return '' if not notes else (
        f"Déjà noté à la main : {liste}. {si} vient de ce virement, mettez d'abord {lequel} à {_euros(loyer)} dans « Détail "
        f"paiements »{tous}, puis revenez ici ; sinon, partagez.")

def _phrase(ligne, sommes, compte, lot_frais):
    """Documentation retirée de la version publique."""
    mois, cumuls, relies, notes = compte
    montant, mois_banque = ligne['montant'], str(ligne['date_operation'])[:7]
    totaux, jour = {0, *(total for total, _ in cumuls)}, str(ligne['date_operation'])[:10]
    explique = (any(montant == total for total, _ in cumuls)
                or any(montant == m.appele_propre == m.reste and m.mois <= mois_banque for m in mois))
    ou = _loyer_ou_noter(mois, relies, mois_banque)
    for taille in range(1, len(sommes) + 1):
        for groupe in combinations(sommes, taille):
            loyers = montant - sum(s['montant'] for s in groupe)
            justes = [m for total, m in cumuls if total == loyers > 0]
            deja, juste = _deja_notes(notes, jour, loyers, totaux)
            if explique and not juste:
                continue
            if not (justes or juste) or (lot_frais.get('trois') and any(m and m.appele_propre == loyers for m in justes)):
                continue
            chacune = 'cette somme' if taille == 1 else 'chacune de ces sommes'
            return 0, groupe, (
                f"Ce virement vaut {'des loyers de' if deja else 'les loyers dus par'} {groupe[0]['nom']} ({_euros(loyers)}) plus "
                f"{_liste(groupe)}. Si c'est bien ce qu'il paie, ne reliez pas cette ligne : à la date de la banque, notez d'abord "
                f"{chacune} sur sa page{_puis(loyers, ou, deja)}")
    dus = max((total for total, m in cumuls if m is None or m.mois <= mois_banque), default=0)
    voisins = [m.appele_propre for m in mois if _ecart_en_mois(m.mois, mois_banque) in (0, 1)]
    from db.operations import _normaliser_texte
    if (explique or lot_frais or montant <= max([dus, *voisins])
            or not mots_du_nom(_normaliser_texte(ligne['libelle']), sommes[0]['nom'], _normaliser_texte)):
        return None
    seule = len(sommes) == 1
    loyers = montant - sommes[0]['montant']
    deja = _deja_notes(notes, jour, loyers, totaux)[0]
    return 1, sommes, (
        f"Ce virement dépasse les loyers dus par {sommes[0]['nom']} ({_euros(dus)}), qui doit aussi {_liste(sommes)}. S'il paie aussi "
        f"{'cette somme' if seule else 'une de ces sommes'}, ne reliez pas cette ligne : à la date de la banque, notez d'abord "
        f"{'cette somme' if seule else 'chaque somme payée'} sur sa page"
        + (_puis(loyers, ou, deja) if seule and deja else f", puis le reste du virement{f', {_euros(loyers)},' if seule else ''} sur {ou}"
           + (', moins les loyers déjà notés à la main qui en viennent' if deja else '') + '.'))

def phrases_des_virements(conn, lignes, liens, frais_proposes, regul_proposes):
    """Documentation retirée de la version publique."""
    libres = [l for l in lignes if (l['montant'] or 0) > 0 and not str(l['statut'] or '').startswith('Rapproché')
              and not liens.get(l['id_ligne']) and l['id_ligne'] not in regul_proposes
              and not any((frais_proposes.get(l['id_ligne']) or {}).get(cle) for cle in ('noter', 'partager', 'relier'))]
    dues = _sommes_dues(conn) if libres else {}
    comptes, refus, phrases, journal = {}, {}, {}, None
    for ligne in libres:
        trouvees = []
        jour, societe = str(ligne['date_operation'] or '')[:10], str(ligne['id_societe'] or '').strip()
        for (id_societe, id_locataire), sommes in dues.items():
            admises = [s for s in sommes if id_societe == societe and s['depuis'] <= jour
                       and 0 < s['montant'] < ligne['montant']][:_SOMMES_AU_PLUS]
            while admises:
                if id_locataire not in comptes:
                    journal = _journal_des_rattachements(conn) if journal is None else journal
                    comptes[id_locataire] = _compte(conn, id_locataire, journal)
                trouvee = _phrase(ligne, admises, comptes[id_locataire], frais_proposes.get(ligne['id_ligne']) or {})

                bloquees = [s for s in (trouvee[1] if trouvee else ()) if s['dossier']
                            and _refus(conn, s['dossier'], s['montant'], refus)]
                if not bloquees:
                    trouvees += [trouvee] if trouvee else []
                    break
                admises = [s for s in admises if s not in bloquees]
        if trouvees:
            phrases[ligne['id_ligne']] = min(trouvees, key=lambda t: t[0])[2]
    return phrases
