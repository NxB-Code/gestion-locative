
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('C:/Profils/exemple/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');

(async () => {
  const manifest = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const out = path.resolve(process.argv[3]);
  assert.match(manifest.url, /^http:\/\/127\.0\.0\.1:\d+$/);
  assert.match(manifest.ui_root, /Tests[\\/]Sandboxes[\\/]Vues_Contextuelles_2026-09-06[\\/]ui_qa_/);
  assert.equal(manifest.csrf_enabled, true);
  assert.equal(manifest.smtp_blocked, true);
  fs.mkdirSync(out, { recursive: true });
  process.env.TEMP = process.env.TMP = path.join(manifest.ui_root, 'tmp');
  const browser = await chromium.launch({ headless: true,
    executablePath: 'C:/Profils/exemple/AppData/Local/ms-playwright/chromium-1223/chrome-win64/chrome.exe' });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await ctx.newPage();
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const lire = async suffix => (await ctx.request.get(manifest.url + '/__qa/' + suffix)).json();
  const enregistrer = (name, value) => fs.writeFileSync(path.join(out, name + '.json'), JSON.stringify(value, null, 2));
  await ctx.tracing.start({ screenshots: true, snapshots: true, sources: false });
  try {
    const initial = await lire('snapshot');
    const uploadsAvant = await lire('uploads');
    const columns = initial.locataires.columns;
    const cible = initial.locataires.rows.find(row => row[columns.indexOf('id_locataire')] === 'QA-RGS-LOC-ACTIF');
    assert.equal(cible[columns.indexOf('depot_garantie')], 150246);
    assert.equal(cible[columns.indexOf('nb_mois_dg')], 2);
    enregistrer('01_avant', initial);
    await page.goto(manifest.url + '/cartographie-patrimoine', { waitUntil: 'networkidle' });
    fs.writeFileSync(path.join(out, '01_carte.html'), await page.content());
    await page.locator('[data-detail-type="locataire"][data-detail-id="QA-RGS-LOC-ACTIF"]').first().click();
    await page.locator('a').filter({ hasText: 'Ouvrir la fiche locataire' }).click();
    await page.locator('iframe').waitFor({ state: 'visible' });
    let frame;
    await page.waitForFunction(() => Array.from(document.querySelectorAll('iframe')).some(f => {
      try { return !!f.contentDocument.querySelector('#formLocataireEdit'); } catch (_) { return false; }
    }));
    for (const candidate of page.frames()) {
      if (candidate !== page.mainFrame() && await candidate.locator('#formLocataireEdit').count()) frame = candidate;
    }
    assert.ok(frame);
    assert.match(await frame.evaluate(() => document.baseURI), /\/locataires\/QA-RGS-LOC-ACTIF\/modifier/);
    await frame.locator('summary').filter({ hasText: 'Modifier le dossier' }).click();
    await frame.locator('[name=email_contact]').fill('affichage-partiel@example.invalid');
    await frame.locator('[name=doc_bail]').setInputFiles({
      name: 'DG_AFFICHAGE_FICTIF.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4 DG affichage fictif')
    });
    await frame.evaluate(() => {
      window.dgFileInitial = document.querySelector('[name=doc_bail]').files[0];
      window.dgDocumentInitial = document;
      document.querySelector('#formLocataireEdit').dispatchEvent(new CustomEvent('carte:soumission-terminee', { bubbles: true }));
    });

    assert.equal(await frame.locator('#dg-enregistre').evaluate(e => e.hidden), false);
    await frame.locator('#formLocataireEdit button[type=submit]').click();
    await frame.waitForFunction(() => document.querySelector('#formLocataireEdit').dataset.carteEtatSaisie === 'confirmation');
    assert.equal(await frame.locator('[data-confirmation-dg]').isVisible(), true);
    assert.equal(await frame.locator('#dg-enregistre').isVisible(), true);
    assert.deepEqual(await lire('snapshot'), initial);
    assert.deepEqual(await lire('uploads'), uploadsAvant);
    await frame.locator('[name=confirmer_changement_dg]').check();
    await frame.evaluate(() => {
      window.dgControlesInitiaux = Array.from(document.querySelector('#formLocataireEdit').elements);
      window.dgValeursInitiales = window.dgControlesInitiaux.map(e => [e.name, e.value, e.checked]);
    });
    await frame.locator('#formLocataireEdit button[type=submit]').click();
    await frame.waitForFunction(() => document.querySelector('#formLocataireEdit').dataset.carteEtatSaisie === 'a_verifier'
      && document.querySelector('[data-confirmation-dg]').hidden && document.querySelector('#dg-enregistre').hidden);
    const controles = await frame.evaluate(() => ({
      documentIdentique: document === window.dgDocumentInitial,
      fichierIdentique: document.querySelector('[name=doc_bail]').files[0] === window.dgFileInitial,
      controlesConserves: window.dgControlesInitiaux.every(e => e.isConnected),
      valeursConservees: window.dgControlesInitiaux.every((e, i) => JSON.stringify([e.name, e.value, e.checked]) === JSON.stringify(window.dgValeursInitiales[i])),
      accordMasque: document.querySelector('[data-confirmation-dg]').hidden,
      ancienDepotMasque: document.querySelector('#dg-enregistre').hidden,
      email: document.querySelector('[name=email_contact]').value,
      etat: document.querySelector('#formLocataireEdit').dataset.carteEtatSaisie
    }));
    assert.equal(controles.documentIdentique, true);
    assert.equal(controles.fichierIdentique, true);
    assert.equal(controles.controlesConserves, true);
    assert.equal(controles.valeursConservees, true);
    assert.equal(controles.email, 'affichage-partiel@example.invalid');
    const message = await frame.locator('[data-carte-verification]').innerText();
    assert.match(message, /La fiche locataire.*est enregistrée/);
    assert.match(message, /Un bail valide existe deja/);
    assert.equal(await frame.locator('[data-confirmation-dg]').isVisible(), false);
    assert.equal(await frame.locator('#dg-enregistre').isVisible(), false);
    assert.doesNotMatch(await frame.locator('body').innerText(), /Aucune donnée de cette soumission n'a encore été enregistrée/);
    assert.equal(await frame.locator('#formLocataireEdit button[type=submit]').isDisabled(), true);
    const apres = await lire('snapshot');
    const row = apres.locataires.rows.find(r => r[columns.indexOf('id_locataire')] === 'QA-RGS-LOC-ACTIF');
    assert.equal(row[columns.indexOf('depot_garantie')], 75123);
    assert.equal(row[columns.indexOf('nb_mois_dg')], 1);
    for (const table of ['documents', 'document_biens', 'document_locataires', 'baux']) assert.deepEqual(apres[table], initial[table]);
    assert.deepEqual(await lire('uploads'), uploadsAvant);
    await frame.locator('[data-carte-verification]').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(out, '02_resultat_partiel.png'), fullPage: false });
    fs.writeFileSync(path.join(out, '02_resultat_partiel.html'), await frame.content());
    enregistrer('02_apres', apres);
    enregistrer('02_controles', { ...controles, message });
    const nombrePost = (await lire('events')).filter(e => e.form).length;
    assert.equal(nombrePost, 2);
    await frame.evaluate(() => {
      const f = document.querySelector('#formLocataireEdit');
      f.dispatchEvent(new CustomEvent('carte:soumission-terminee', { bubbles: true }));
      f.requestSubmit(); f.submit();
    });
    await page.waitForTimeout(300);
    assert.equal((await lire('events')).filter(e => e.form).length, nombrePost);
    assert.deepEqual(await lire('snapshot'), apres);
    assert.equal(await frame.evaluate(() => document.querySelector('[name=doc_bail]').files[0] === window.dgFileInitial), true);
    assert.equal(await frame.locator('#formLocataireEdit button[type=submit]').isDisabled(), true);
    assert.deepEqual(errors, []);
    enregistrer('03_verdict', { resultat: 'PASS', post_reels: nombrePost, controles, erreurs_console: errors,
      submissions_toujours_bloquees: true, etat_SQL_inchange_apres_essais: true });
    console.log('PASS transition réelle : 2 POST, ancien DG masqué, valeurs/File/verrou conservés.');
  } finally {
    await ctx.tracing.stop({ path: path.join(out, 'trace.zip') });
    await ctx.request.get(manifest.url + '/__qa/stop').catch(() => {});
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
