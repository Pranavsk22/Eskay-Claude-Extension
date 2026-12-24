'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { spawnSync } = require('child_process');

const REPO_ROOT = path.resolve(__dirname, '..');
const ESKAY_DIR = path.join(REPO_ROOT, 'eskay');
const schemaPack = JSON.parse(fs.readFileSync(path.join(ESKAY_DIR, 'schemas', 'schemas.v1.json'), 'utf8'));
const validator = require('../eskay/schemas/schema_validator');
const mockAdapter = require('../eskay/src/mockInferenceAdapter');
const panelCore = require('../eskay/src/panelCore');

let passed = 0;
let failed = 0;

async function test(name, fn) {
  try {
    await fn();
    console.log(`PASS: ${name}`);
    passed += 1;
  } catch (err) {
    console.error(`FAIL: ${name} -> ${err.message}`);
    failed += 1;
  }
}

(async () => {
  await test('TC-012-1: input validator checks 0, whitespace, 1, 1000, and 1001 char strings', () => {
    const maxChars = panelCore.getMaxInputChars(schemaPack);
    assert.strictEqual(maxChars, 1000);

    const empty = panelCore.validatePromptInput('', maxChars);
    assert.strictEqual(empty.valid, false);
    assert.strictEqual(empty.errorCode, 'EMPTY_INPUT');

    const ws = panelCore.validatePromptInput('   \n\t  ', maxChars);
    assert.strictEqual(ws.valid, false);
    assert.strictEqual(ws.errorCode, 'EMPTY_INPUT');

    const one = panelCore.validatePromptInput('a', maxChars);
    assert.strictEqual(one.valid, true);
    assert.strictEqual(one.length, 1);

    const exact = panelCore.validatePromptInput('x'.repeat(1000), maxChars);
    assert.strictEqual(exact.valid, true);
    assert.strictEqual(exact.length, 1000);

    const over = panelCore.validatePromptInput('x'.repeat(1001), maxChars);
    assert.strictEqual(over.valid, false);
    assert.strictEqual(over.errorCode, 'INPUT_TOO_LONG');
    assert.strictEqual(over.overflow, 1);
  });

  await test('EdgeCase: paste overflow (5000 chars) truncates with explicit warning', () => {
    const resEmpty = panelCore.applyPasteWithLimit('', 0, 0, 'a'.repeat(5000), 1000);
    assert.strictEqual(resEmpty.truncated, true);
    assert.strictEqual(resEmpty.nextText.length, 1000);
    assert.strictEqual(resEmpty.pastedLength, 5000);
    assert.strictEqual(resEmpty.keptLength, 1000);
    assert.strictEqual(resEmpty.droppedLength, 4000);
    assert.ok(resEmpty.warning.includes('5,000') && resEmpty.warning.includes('1,000'));

    const resPartial = panelCore.applyPasteWithLimit('hello ', 6, 6, 'b'.repeat(5000), 1000);
    assert.strictEqual(resPartial.truncated, true);
    assert.strictEqual(resPartial.nextText.length, 1000);
    assert.strictEqual(resPartial.keptLength, 994);
    assert.ok(resPartial.nextText.startsWith('hello '));

    const resFull = panelCore.applyPasteWithLimit('z'.repeat(1000), 1000, 1000, 'more', 1000);
    assert.strictEqual(resFull.truncated, true);
    assert.strictEqual(resFull.keptLength, 0);
    assert.ok(/already at/i.test(resFull.warning));

    const resNormal = panelCore.applyPasteWithLimit('hi ', 3, 3, 'there', 1000);
    assert.strictEqual(resNormal.truncated, false);
    assert.strictEqual(resNormal.nextText, 'hi there');
    assert.strictEqual(resNormal.warning, '');
  });

  await test('Integration: controller passes explicit schemaPack to mockAdapter and validates schema', async () => {
    const seen = [];
    const wrappedAdapter = {
      classifyAndScoreAmbiguity(rawInput, options) {
        seen.push({ fn: 'gate', hasSchemaPack: Boolean(options && options.schemaPack) });
        return mockAdapter.classifyAndScoreAmbiguity(rawInput, options);
      },
      expandPrompt(request) {
        seen.push({ fn: 'expand', hasSchemaPack: Boolean(request && request.schemaPack), clarificationAnswer: request.clarificationAnswer });
        return mockAdapter.expandPrompt(request);
      }
    };

    const controller = panelCore.createPanelController({
      adapter: wrappedAdapter,
      schemaPack,
      validator,
      debounceMs: 0
    });

    controller.setRawInput("high graphics dragon game inspired by Avatar, Na'vi riding an Ikran, fighting Sky People");
    const res = await controller.submit();

    assert.strictEqual(res.ok, true);
    assert.deepStrictEqual(seen, [
      { fn: 'gate', hasSchemaPack: true },
      { fn: 'expand', hasSchemaPack: true, clarificationAnswer: null }
    ]);
    assert.strictEqual(res.snapshot.domainId, 'creative_concept');
    assert.strictEqual(res.snapshot.schemaValid, true);
    assert.strictEqual(res.snapshot.backendUsed, 'mock');
    assert.strictEqual(res.snapshot.sections.length, schemaPack.domains.creative_concept.sections.length);
  });

  await test('TC-012-2: clipboard formatter preserves user edits in exact schema order and tests fallback', async () => {
    const controller = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      debounceMs: 0
    });

    controller.setRawInput('build a webhook ingestion API with Redis queues and HMAC auth');
    await controller.submit();

    const editedEvents = [];
    const editCtrl = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      debounceMs: 0,
      onSectionEdit: (diff) => editedEvents.push(diff)
    });
    editCtrl.setRawInput('build a webhook ingestion API with Redis queues and HMAC auth');
    await editCtrl.submit();

    const customScope = 'Custom edited scope covering retry queues and DLQ.';
    const customSummary = 'Custom summary anchor.';
    const diff1 = editCtrl.updateSection('scope', customScope);
    editCtrl.updateSection('summary', customSummary);

    assert.strictEqual(diff1.sectionId, 'scope');
    assert.strictEqual(diff1.afterLength, customScope.length);
    assert.ok(diff1.editRatio > 0 && diff1.editRatio <= 1);
    assert.strictEqual(editedEvents.length, 2);

    const md = editCtrl.getAssembledMarkdown();
    const val = validator.validateExpansion(md, 'software_requirements', schemaPack, { strict: true });
    assert.strictEqual(val.valid, true, val.errors.join('; '));
    assert.ok(md.includes(customScope));
    assert.ok(md.includes(customSummary));

    const expectedOrder = schemaPack.domains.software_requirements.sections.map((s) => `## ${s.header_label}`);
    let lastIdx = -1;
    for (const hdr of expectedOrder) {
      const idx = md.indexOf(hdr);
      assert.ok(idx > lastIdx, `Header out of order: ${hdr}`);
      lastIdx = idx;
    }

    // Modern Clipboard API path
    let writtenText = '';
    const modern = await editCtrl.copyMarkdown({
      writeText: async (text) => { writtenText = text; },
      fallbackCopy: () => false
    });
    assert.strictEqual(modern.ok, true);
    assert.strictEqual(modern.method, 'clipboard-api');
    assert.strictEqual(writtenText, md);

    // Rejection falls back to execCommand copy fallback
    let fallbackText = '';
    const fb = await editCtrl.copyMarkdown({
      writeText: async () => { throw new Error('Permission denied'); },
      fallbackCopy: (text) => { fallbackText = text; return true; }
    });
    assert.strictEqual(fb.ok, true);
    assert.strictEqual(fb.method, 'exec-command-fallback');
    assert.strictEqual(fallbackText, md);

    // Both unavailable fails gracefully
    const fail = await editCtrl.copyMarkdown({
      writeText: async () => { throw new Error('denied'); },
      fallbackCopy: () => false
    });
    assert.strictEqual(fail.ok, false);
  });

  await test('EditDiff: same-length edits report editRatio > 0 and reverting restores 0', () => {
    const sameLen = panelCore.computeSectionEditDiff('objectives', 'cat', 'dog');
    assert.strictEqual(sameLen.beforeLength, 3);
    assert.strictEqual(sameLen.afterLength, 3);
    assert.strictEqual(sameLen.editRatio, 1);

    const reverted = panelCore.computeSectionEditDiff('objectives', 'hello world', 'hello world');
    assert.strictEqual(reverted.editRatio, 0);
  });

  await test('TC-012-3: regenerate updates output cleanly while preserving current input and resetting edits', async () => {
    let clock = 1000;
    const controller = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      debounceMs: 250,
      nowFn: () => clock
    });

    const inputText = 'write product launch landing page copy for developers';
    controller.setRawInput(inputText);
    const first = await controller.submit();
    assert.strictEqual(first.ok, true);
    assert.strictEqual(first.snapshot.generationCount, 1);

    controller.updateSection('audience', 'Edited audience text');
    assert.ok(controller.getSnapshot().sections.find((s) => s.id === 'audience').editDiff.editRatio > 0);

    // Within debounce window: skipped cleanly
    clock = 1100;
    const debounced = await controller.regenerate();
    assert.strictEqual(debounced.skipped, true);
    assert.strictEqual(debounced.reason, 'DEBOUNCED');

    // After debounce window: regenerates cleanly
    clock = 1400;
    const second = await controller.regenerate();
    assert.strictEqual(second.ok, true);
    assert.strictEqual(second.snapshot.generationCount, 2);
    assert.strictEqual(second.snapshot.rawInput, inputText);
    assert.strictEqual(second.snapshot.sections.find((s) => s.id === 'audience').editDiff.editRatio, 0);
    assert.ok(!second.snapshot.sections.find((s) => s.id === 'audience').content.includes('Edited audience text'));
  });

  await test('EdgeCase: in-flight guard blocks rapid double-click submissions', async () => {
    let resolveGate;
    const slowAdapter = {
      classifyAndScoreAmbiguity: () => new Promise((resolve) => { resolveGate = resolve; }),
      expandPrompt: (req) => mockAdapter.expandPrompt(req)
    };
    const controller = panelCore.createPanelController({
      adapter: slowAdapter,
      schemaPack,
      validator,
      debounceMs: 0
    });

    controller.setRawInput('plan a 4 week study schedule for linear algebra');
    const p1 = controller.submit();
    const p2 = await controller.submit();
    assert.strictEqual(p2.skipped, true);
    assert.strictEqual(p2.reason, 'IN_FLIGHT');

    resolveGate(mockAdapter.classifyAndScoreAmbiguity('plan a 4 week study schedule for linear algebra', { schemaPack }));
    const res1 = await p1;
    assert.strictEqual(res1.ok, true);
  });

  await test('Error handling: adapter error envelopes and thrown errors never crash controller', async () => {
    const errAdapter = {
      classifyAndScoreAmbiguity: () => ({ ok: false, errorCode: 'INFERENCE_UNAVAILABLE', message: 'Adapter offline.' }),
      expandPrompt: () => ({ ok: false, errorCode: 'INFERENCE_UNAVAILABLE', message: 'Should not run.' })
    };
    const c1 = panelCore.createPanelController({ adapter: errAdapter, schemaPack, debounceMs: 0 });
    c1.setRawInput('hello world');
    const r1 = await c1.submit();
    assert.strictEqual(r1.ok, false);
    assert.strictEqual(r1.errorCode, 'INFERENCE_UNAVAILABLE');
    assert.strictEqual(c1.getSnapshot().status, 'error');

    const throwAdapter = {
      classifyAndScoreAmbiguity: () => { throw new Error('Boom'); },
      expandPrompt: () => { throw new Error('Boom'); }
    };
    const c2 = panelCore.createPanelController({ adapter: throwAdapter, schemaPack, debounceMs: 0 });
    c2.setRawInput('hello world');
    const r2 = await c2.submit();
    assert.strictEqual(r2.ok, false);
    assert.strictEqual(r2.message, 'Boom');
    assert.strictEqual(c2.getSnapshot().inFlight, false);
  });

  await test('Export: filename builder produces safe .md filename', () => {
    assert.strictEqual(panelCore.buildExportFilename('creative_concept'), 'eskay-prompt-creative_concept.md');
    assert.strictEqual(panelCore.buildExportFilename('Bad Name/Test!'), 'eskay-prompt-bad-name-test.md');
    assert.strictEqual(panelCore.buildExportFilename(''), 'eskay-prompt-generic.md');
  });

  await test('Browser sandbox: schema_validator + mockInferenceAdapter + panelCore work without Node fs/require', async () => {
    const sandbox = { console, Date, Math, Object, Array, Map, Set, RegExp, Number, String, Boolean, JSON, Error, Promise };
    sandbox.globalThis = sandbox;
    sandbox.window = sandbox;
    vm.createContext(sandbox);

    for (const rel of [
      'schemas/schema_validator.js',
      'src/mockInferenceAdapter.js',
      'src/panelCore.js'
    ]) {
      const code = fs.readFileSync(path.join(ESKAY_DIR, rel), 'utf8');
      vm.runInContext(code, sandbox, { filename: rel });
    }

    const browserSchemaPack = JSON.parse(JSON.stringify(schemaPack));
    const ctrl = sandbox.EskayPanelCore.createPanelController({
      adapter: sandbox.EskayMockInferenceAdapter,
      schemaPack: browserSchemaPack,
      validator: sandbox.EskaySchemaValidator,
      debounceMs: 0
    });
    ctrl.setRawInput('evaluate hypothesis comparing distilled student model against baseline dataset');
    const out = await ctrl.submit();
    assert.strictEqual(out.ok, true);
    assert.strictEqual(out.snapshot.domainId, 'research_framing');
    assert.strictEqual(out.snapshot.schemaValid, true);
  });

  await test('Panel HTML & Syntax: script load order, no ESK-014 ONNX leakage, node --check passes', () => {
    const html = fs.readFileSync(path.join(ESKAY_DIR, 'panel.html'), 'utf8');
    const scripts = [...html.matchAll(/<script\s+src="([^"]+)"><\/script>/g)].map((m) => m[1]);
    assert.deepStrictEqual(scripts, [
      'schemas/schema_validator.js',
      'src/mockInferenceAdapter.js',
      'src/schemaSelector.js',
      'src/ambiguityGate.js',
      'src/panelCore.js',
      'src/panel.js'
    ]);
    assert.ok(html.includes('autocomplete="off"'), 'Raw input should disable browser autofill persistence');
    assert.ok(!/\bmaxlength=/i.test(html), 'Avoid silent HTML maxlength slicing');
    assert.ok(html.includes('id="ek-clarify-section"'), 'ESK-013 clarifying question card must be present');
    assert.ok(html.includes('id="ek-domain-override"'), 'ESK-013 domain override control must be present');
    assert.ok(!/onnxruntime|ort-wasm|onnxEngine|tokenizerClient|hostedFallback/i.test(html), 'ESK-014/017 modules must not leak into ESK-013');

    for (const rel of ['src/schemaSelector.js', 'src/ambiguityGate.js', 'src/panelCore.js', 'src/panel.js']) {
      const res = spawnSync(process.execPath, ['--check', path.join(ESKAY_DIR, rel)], { encoding: 'utf8' });
      assert.strictEqual(res.status, 0, `Syntax check failed for ${rel}: ${res.stderr}`);
    }
  });

  await test('Footer version metadata: rendered dynamically from manifest and schemaPack without hardcoding', () => {
    const html = fs.readFileSync(path.join(ESKAY_DIR, 'panel.html'), 'utf8');
    const panelJs = fs.readFileSync(path.join(ESKAY_DIR, 'src', 'panel.js'), 'utf8');
    assert.ok(html.includes('id="ek-version-meta"'), 'Footer version metadata element must exist');
    assert.ok(!/3\.0\.0|1\.0\.0/.test(html), 'panel.html must not hardcode app/schema versions');
    assert.ok(!/3\.0\.0|1\.0\.0/.test(panelJs), 'panel.js must not hardcode app/schema versions');
    assert.ok(panelJs.includes('chrome.runtime.getManifest'), 'panel.js must read manifest version dynamically');
    assert.ok(panelJs.includes('schema_pack_version'), 'panel.js must read schema_pack_version dynamically');
  });

  console.log(`\nPanel UI & ESK-012 Tests: ${passed} passed, ${failed} failed.`);
  if (failed > 0) process.exit(1);
})();
