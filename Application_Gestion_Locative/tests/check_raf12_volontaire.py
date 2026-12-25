"""Documentation retirée de la version publique."""
import argparse, os, sys, json, sqlite3, re
from pathlib import Path
sys.dont_write_bytecode = True
p = argparse.ArgumentParser()
p.add_argument('--workspace', type=Path, required=True)
p.add_argument('--root', type=Path, required=True)
p.add_argument('--reopen', action='store_true')
a = p.parse_args()
os.environ['EXP_QA_WORKSPACE'] = str(a.workspace.resolve())
sys.path.insert(0, str(Path(__file__).parent / 'qa_transversale'))
import isolation_transverse as isolation
source = Path(__file__).resolve().parent.parent
root = a.root.resolve()
if not a.reopen:
    isolation.prepare(root, source)
isolation.install_guards(root)
os.environ['GESTION_LOCATIVE_HORS_IA'] = '1'
import app
import database as db
from db.fiscal.amortissements import initialiser_amortissements_bien
app.init_db()
db.set_parametre('backup_destination', str(root/'app/données/backups'))
client = app.app.test_client()
results = []
def check(name, actual, expected):
    assert actual == expected, (name, actual, expected)
    results.append(name)
def rows(sql, args=()):
    with sqlite3.connect(db.DB_PATH) as conn:
        return conn.execute(sql, args).fetchall()
def get(b='B'):
    r = client.get('/biens/' + b + '/amortissement')
    check('GET HTTP '+b, r.status_code, 200)
    return r.get_data(as_text=True)
def post(b='B'):
    token = re.search(r'name="csrf_token" value="([^"]+)"',get(b)).group(1)
    return client.post('/biens/'+b+'/amortissement/init',data={'csrf_token':token},follow_redirects=True)
if a.reopen:
    before = rows('SELECT * FROM amortissements ORDER BY id_amort')
    get(); get()
    check('reopen POST HTTP',post().status_code,200)
    check('reopen unchanged plan', rows('SELECT * FROM amortissements ORDER BY id_amort'), before)
    check('reopen no duplicate journal',rows("SELECT count(*) FROM journal_audit WHERE entite_id='B' AND type_action='initialisation_amortissements'"),[(1,)])
else:
    db.execute("INSERT INTO societes (id_societe,nom_societe,regime_fiscal) VALUES ('S','FICTIF LMNP','LMNP'),('T','TEMOIN IR','IR')")
    for ident,soc,amount,day in [('B','S',20000000,'2026-01-01'),('W','T',111111,'2025-01-01'),('D','S',10000,''),('Z','S',0,'2026-01-01'),('F','S',20000000,'2026-01-01')]:
        db.execute('INSERT INTO biens (id_bien,id_societe,valeur_achat,date_acquisition,surface_m2) VALUES (?,?,?,?,50)',(ident,soc,amount,day))
    db.execute("UPDATE biens SET valeur_mobilier=70000 WHERE id_bien='F'")
    witness = rows("SELECT * FROM biens WHERE id_bien='W'")
    html = get(); get()
    check('GET zero lines',rows('SELECT count(*) FROM amortissements'),[(0,)])
    check('GET zero journal',rows("SELECT count(*) FROM journal_audit WHERE type_action='initialisation_amortissements'"),[(0,)])
    check('hypothesis visible', '85 %' in html and 'validation fiscale' in html,True)
    check('CSRF refusal',client.post('/biens/B/amortissement/init').status_code,400)
    check('POST HTTP',post().status_code,200)
    check('independent expected base',rows("SELECT valeur_origine,duree_annees,date_debut FROM amortissements WHERE id_bien='B'"),[(17000000,30,'2026-01-01')])
    before = rows("SELECT * FROM amortissements WHERE id_bien='B'")
    post()
    check('repeat preserved',rows("SELECT * FROM amortissements WHERE id_bien='B'"),before)
    for b in ['W','D','Z']:
        post(b)
        check('prerequisite refusal '+b, rows('SELECT count(*) FROM amortissements WHERE id_bien=?',(b,)),[(0,)])
    db.execute("CREATE TRIGGER raf12_fail BEFORE INSERT ON amortissements WHEN NEW.type_amort='Mobilier' BEGIN SELECT RAISE(ABORT,'RAF12 panne seconde ligne'); END")
    try:
        initialiser_amortissements_bien('F')
        raise AssertionError('failure not injected')
    except sqlite3.IntegrityError:
        pass
    check('failure no partial plan',rows("SELECT count(*) FROM amortissements WHERE id_bien='F'"),[(0,)])
    db.execute('DROP TRIGGER raf12_fail')
    db.execute("CREATE TRIGGER raf12_fail_trace BEFORE INSERT ON journal_audit WHEN NEW.type_action='initialisation_amortissements' BEGIN SELECT RAISE(ABORT,'RAF12 panne trace'); END")
    try:
        initialiser_amortissements_bien('F')
        raise AssertionError('journal failure not injected')
    except sqlite3.IntegrityError:
        pass
    check('journal failure rolls back plan',rows("SELECT count(*) FROM amortissements WHERE id_bien='F'"),[(0,)])
    db.execute('DROP TRIGGER raf12_fail_trace')
    check('retry creates complete plan',initialiser_amortissements_bien('F')['crees'],2)
    check('witness unchanged',rows("SELECT * FROM biens WHERE id_bien='W'"),witness)
    check('manual journal',rows("SELECT est_automatique,id_societe FROM journal_audit WHERE entite_id='B' AND type_action='initialisation_amortissements'"),[(0,'S')])

    db.execute("UPDATE biens SET valeur_achat=99999900 WHERE id_bien='B'")
    post()
    check('existing plan unchanged',rows("SELECT * FROM amortissements WHERE id_bien='B'"),before)
isolation.attest(root)
(root/('results_reopen.json' if a.reopen else 'results_initial.json')).write_text(json.dumps({'status':'PASS','checks':results,'csrf':True,'testing':app.app.testing},indent=2),encoding='utf8')
print('PASS', len(results), 'checks', 'reopen' if a.reopen else 'initial')
