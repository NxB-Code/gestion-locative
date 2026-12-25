"""Documentation retirée de la version publique."""
import argparse
import json
import sys
import traceback
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--root', type=Path, required=True)
parser.add_argument('--harness', type=Path, required=True)
args = parser.parse_args()
sys.path.insert(0, str(args.harness))
import isolation
root = args.root.resolve()
isolation.prepare(root, args.source)
events = isolation.install_guards(root)
from services import generation_bail as bail
from docx import Document
checks = []

def check(name, action):
    try:
        action()
        checks.append({'name': name, 'status': 'PASS'})
    except Exception:
        checks.append({'name': name, 'status': 'FAIL', 'error': traceback.format_exc()})

def assert_equal(actual, expected):
    assert actual == expected, (actual, expected)

def document_case(day, expected):
    loc = dict(date_signature=day, date_entree_bail='2026-09-01', type_lot='Appartement',
               regime_location='Vide', dpe_classe='D', id_locataire='FICTIF-A',
               identite_complete='Locataire fictif Alpha', nom_societe='SCI Fictive Alpha')
    buf, _ = bail.generer_docx_bail(loc, {}, 'FICTIF-A', secret_key='FICTIF')
    (root/('bail_'+day+'.docx')).write_bytes(buf.getvalue())
    text = '\n'.join(p.text for p in Document(buf).paragraphs)
    assert expected + ' après un commandement de payer' in text, text[text.find('8.3'):text.find('8.3')+900]
    assert "un mois après un commandement de justifier" in text
    assert 'DDT complet est annexé' not in text

for day, expected in [('2023-07-26','deux mois'), ('2023-07-27','deux mois'),
                       ('2023-07-28','deux mois'), ('2023-07-29','six semaines'),
                       ('2026-09-12','six semaines')]:
    check('clause_'+day, lambda d=day,e=expected: document_case(d,e))

def missing_date(value):
    try:
        bail.generer_docx_bail({'date_signature': value}, {}, 'FICTIF')
    except ValueError:
        return
    raise AssertionError('Date inconnue acceptée silencieusement')
for value in ['', 'invalide']:
    check('date_inconnue_'+value, lambda v=value: missing_date(v))
check('parking_non_qualifie', lambda: assert_equal(bail.construire_contexte_bail({'type_lot':'Parking'})['is_parking'], False))
check('cave_non_parking', lambda: assert_equal(bail.construire_contexte_bail({'type_lot':'Cave'})['is_parking'], False))

def calendar_case(start, end, expected):
    from services.delais_regularisation import delai_decompte_respecte
    assert_equal(delai_decompte_respecte(start, end), expected)
for start,end,expected in [('2026-07-01','2026-07-31',0),('2026-07-01','2026-08-01',1),
                           ('2026-02-01','2026-03-01',1),('2026-01-31','2026-02-28',1),
                           ('2024-01-31','2024-02-29',1),('2026-03-01','2026-02-01',0),
                           ('','2026-02-01',None)]:
    check('calendrier_'+start+'_'+end, lambda a=start,b=end,e=expected: calendar_case(a,b,e))

def parking_generation():
    loc = {'type_lot':'Parking', 'regime_location':'Vide', 'contexte_stationnement':'autonome',
           'parking_sans_chauffage_refroidissement':True, 'depot_garantie':80000}
    assert bail.valider_reglementaire_bail('P', loc, None, loc) is None
    buf, _ = bail.generer_docx_bail(loc, {}, 'P-FICTIF')
    (root/'parking.docx').write_bytes(buf.getvalue())
    text = '\n'.join(p.text for p in Document(buf).paragraphs)
    assert 'conditions contractuelles' in text
    assert 'pénalité égale à 10 %' not in text
    for variant in [dict(loc, contexte_stationnement='annexe_habitation'),
                    dict(loc, regime_location='Meublé')]:
        assert bail.valider_reglementaire_bail('P', variant, None, variant)
    assert bail.valider_reglementaire_bail('G', {'dpe_classe':'G'}, {'date_expiration':'2030-01-01'})
check('parking_generation_et_refus', parking_generation)

def persistence_et_http():
    import app, database
    from db.alertes import verifier_encadrement_loyer, get_alertes_decompte_charges
    app.init_db()
    database.set_parametre('backup_destination', str(root/'backups'))
    assert not app.app.testing
    assert app.app.config.get('WTF_CSRF_ENABLED',True)
    database.execute("INSERT INTO societes (id_societe,nom_societe) VALUES ('FICT-A','SCI Fictive Alpha')")
    database.execute("INSERT INTO biens (id_bien,id_societe,type_lot,regime_location,surface_m2,zone_tendue,loyer_hc_base,loyer_reference,loyer_reference_majore) VALUES ('FICT-A','FICT-A','Appartement','Vide',50,1,65037,0,0)")
    database.execute("INSERT INTO locataires (id_locataire,id_bien_affecte,identite_complete) VALUES ('FICT-A','FICT-A','Locataire fictif Alpha')")
    result = verifier_encadrement_loyer('FICT-A')
    assert result['conforme'] is None, result
    database.execute("UPDATE biens SET loyer_reference=60000,loyer_reference_majore=70000 WHERE id_bien='FICT-A'")
    assert verifier_encadrement_loyer('FICT-A')['conforme'] is True
    database.execute("UPDATE biens SET loyer_hc_base=75000 WHERE id_bien='FICT-A'")
    assert verifier_encadrement_loyer('FICT-A')['depassement'] == 5000


def regularisation_persistence():
    import app, database
    from db.alertes import get_alertes_decompte_charges
    database.execute("INSERT INTO regularisations_charges (id_reg,id_locataire,annee,date_envoi_decompte,date_reg,delai_legal_respecte,charges_appelees,charges_reelles,ecart,statut) VALUES ('REG-FICT','FICT-A',2026,'2026-07-01','2026-07-31',1,10000,25000,15000,'En attente')")
    reg = database.get_regularisation('REG-FICT')
    assert reg['delai_legal_respecte'] == 0, reg
    assert reg['ecart'] == 15000
    assert any(r['id_reg']=='REG-FICT' for r in get_alertes_decompte_charges())

    assert database.fetchone("SELECT delai_legal_respecte,ecart FROM regularisations_charges WHERE id_reg='REG-FICT'") == {'delai_legal_respecte':1,'ecart':15000}
    client=app.app.test_client()
    response=client.get('/bail/FICT-A/telecharger')
    assert response.status_code == 200, response.status_code
    assert 'date_conclusion' in response.get_data(as_text=True)
    for template in ['locataires_form.html','regularisation_form.html','regularisation_rapprochement.html','bail_generation_qualification.html']:
        app.app.jinja_env.get_template(template)
check('persistence_encadrement', persistence_et_http)
check('persistence_calendrier_http', regularisation_persistence)

def plafond_dg(regime, mois, refuse):
    from validators import valider_locataire, ValidationError
    form = {'identite_complete':'Locataire fictif DG', 'id_locataire':'DG-FICTIF',
            'id_bien_affecte':'DG-BIEN', 'loyer_hc_bail':'700', 'charges_bail':'50',
            'nb_mois_dg':str(mois), 'type_charges':'Provision'}
    try:
        resultat = valider_locataire(form, regime_location=regime)
    except ValidationError as exc:
        assert refuse, str(exc)
        if regime == 'Mobilité':
            assert 'Aucun dépôt de garantie' in str(exc)
    else:
        assert not refuse, resultat
        assert resultat['nb_mois_dg'] == mois

for regime,mois,refuse in [('Mobilité',0,False),('Mobilité',1,True),
                           ('Vide',1,False),('Vide',2,True),
                           ('Meublé',2,False),('Meublé',3,True)]:
    check('DG_'+regime+'_'+str(mois), lambda r=regime,m=mois,f=refuse: plafond_dg(r,m,f))
isolation.attest(root)
(root/'results.json').write_text(json.dumps({'checks':checks,'guards':events},indent=2),encoding='utf8')
print(json.dumps(checks, indent=2))
sys.exit(int(any(c['status']=='FAIL' for c in checks)))
