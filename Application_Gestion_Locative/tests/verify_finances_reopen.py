"""Documentation retirée de la version publique."""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

def main():
    import isolation_exploitabilite_finances as isolation
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    scope = isolation.WORKSPACE/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/finances'
    assert root.is_relative_to(scope.resolve())
    assert (root/'restart_expected.json').is_file()
    for entry in json.loads((root/'source_manifest.json').read_text(encoding='utf8')):
        assert isolation.digest(root/'app'/entry['path']) == entry['copy_sha256']
    events = isolation.install_guards(root)
    import app
    import database as db
    app.init_db()
    client = app.app.test_client()
    page = client.get('/societes/ajouter').get_data(as_text=True)
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page).group(1)
    form = json.loads((root/'replay_payload.json').read_text(encoding='utf8'))
    form['csrf_token'] = token
    response = client.post('/flux/FA/paiement', data=form)
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        actual = [dict(r) for r in conn.execute("SELECT total_encaisse_reel,solde_comptable FROM flux_financiers WHERE id_transaction='FA'")]
    expected = json.loads((root/'restart_expected.json').read_text(encoding='utf8'))
    manual = json.loads((root/'manual_replay_payload.json').read_text(encoding='utf8'))
    client.post('/revision/manuelle',data={**manual,'csrf_token':token})
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.row_factory=sqlite3.Row
        manual_actual=[dict(r) for r in conn.execute("SELECT ancien_loyer,nouveau_loyer FROM historique_revisions WHERE id_locataire='LB'")]
    manual_expected=json.loads((root/'manual_restart_expected.json').read_text(encoding='utf8'))
    docs = json.loads((root/'documents_expected.json').read_text(encoding='utf8'))
    hashes = []
    for id_document in docs['ids']:
        download = client.get('/flux/document/'+str(id_document))
        hashes.append(hashlib.sha256(download.data).hexdigest())
        download.close()
    result = dict(payment_same_after_server_restart=actual == expected,
                  document_hashes_after_server_restart=sorted(hashes) == docs['hashes'],
                  manual_same_after_server_restart=manual_actual==manual_expected,
                  expected_money=expected,actual_money=actual,http=response.status_code,
                  csrf_active=app.app.config.get('WTF_CSRF_ENABLED',True),testing=app.app.testing,
                  guard_events=events)
    isolation.attest(root)
    (root/'reopen_results.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2))
    return int(not (result['payment_same_after_server_restart'] and result['document_hashes_after_server_restart'] and result['manual_same_after_server_restart']))

if __name__ == '__main__':
    sys.exit(main())
