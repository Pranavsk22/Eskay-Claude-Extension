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
const schemaSelectorMod = require('../eskay/src/schemaSelector');
const ambiguityGateMod = require('../eskay/src/ambiguityGate');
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
  // TC-013-1: Boundary unit tests around ambiguity_threshold (< asks, >= expands)
  await test('TC-013-1a: boundary scores around ambiguity_threshold (threshold - 0.001, threshold, threshold + 0.001)', () => {
    const base = schemaPack.global_defaults.ambiguity_threshold; // 0.65
    const q = 'Which platform and engine are you targeting?';

    const below = ambiguityGateMod.evaluateAmbiguity({
      ambiguityScore: Number((base - 0.001).toFixed(3)),
      baseThreshold: base,
      clarifyingQuestion: q
    });
    assert.strictEqual(below.isAmbiguous, true);
    assert.strictEqual(below.effectiveThreshold, 0.65);
    assert.strictEqual(below.clarifyingQuestion, q);

    const exact = ambiguityGateMod.evaluateAmbiguity({
      ambiguityScore: base,
      baseThreshold: base,
      clarifyingQuestion: q
    });
    assert.strictEqual(exact.isAmbiguous, false);
    assert.strictEqual(exact.clarifyingQuestion, null);

    const above = ambiguityGateMod.evaluateAmbiguity({
      ambiguityScore: Number((base + 0.001).toFixed(3)),
      baseThreshold: base,
      clarifyingQuestion: q
    });
    assert.strictEqual(above.isAmbiguous, false);
    assert.strictEqual(above.clarifyingQuestion, null);
  });

  await test('TC-013-1b: personalization offset shifts and clamps effectiveThreshold to [0.25, 0.90]', () => {
    assert.strictEqual(ambiguityGateMod.computeEffectiveThreshold(0.65, 0.10), 0.75);
    assert.strictEqual(ambiguityGateMod.computeEffectiveThreshold(0.65, -0.50), 0.25);
    assert.strictEqual(ambiguityGateMod.computeEffectiveThreshold(0.65, 0.50), 0.90);

    const singleQ = ambiguityGateMod.normalizeSingleQuestion('What platform? And what tone?');
    assert.strictEqual(singleQ, 'What platform?');
    assert.strictEqual((singleQ.match(/\?/g) || []).length, 1);
  });

  // TC-013-2: Domain fallback below domain_confidence_threshold selects "generic" ("Generic")
  await test('TC-013-2a: low domain confidence routes to generic with "Generic" short label', () => {
    const selector = schemaSelectorMod.createSchemaSelector({ schemaPack, validator });
    const low = selector.select({
      domainScores: {
        creative_concept: 0.54,
        software_requirements: 0.40,
        marketing_content: 0.30,
        research_framing: 0.20
      }
    });
    assert.strictEqual(low.ok, true);
    assert.strictEqual(low.domainId, 'generic');
    assert.strictEqual(low.shortLabel, 'Generic');
    assert.strictEqual(low.usedFallback, true);
    assert.strictEqual(low.isManualOverride, false);

    // Per-domain threshold check: research_framing requires 0.58.
    const belowResearch = selector.select({
      domainScores: { research_framing: 0.57 }
    });
    assert.strictEqual(belowResearch.domainId, 'generic');
    assert.strictEqual(belowResearch.shortLabel, 'Generic');

    const atResearch = selector.select({
      domainScores: { research_framing: 0.58 }
    });
    assert.strictEqual(atResearch.domainId, 'research_framing');
  });

  await test('TC-013-2b: multi-domain tie-break and manual domain override work accurately', () => {
    const selector = schemaSelectorMod.createSchemaSelector({ schemaPack, validator });
    const tied = selector.select({
      domainScores: { creative_concept: 0.72, software_requirements: 0.71 }
    });
    assert.strictEqual(tied.domainId, 'software_requirements');

    const badOverride = selector.setManualOverride('nonexistent_domain');
    assert.strictEqual(badOverride.ok, false);
    assert.strictEqual(badOverride.errorCode, 'UNKNOWN_OR_DISABLED_DOMAIN');

    const okOverride = selector.setManualOverride('marketing_content');
    assert.strictEqual(okOverride.ok, true);
    const selected = selector.select({
      domainScores: { creative_concept: 0.90 }
    });
    assert.strictEqual(selected.domainId, 'marketing_content');
    assert.strictEqual(selected.isManualOverride, true);
    assert.strictEqual(selected.usedFallback, false);

    selector.clearManualOverride();
    const autoAgain = selector.select({
      domainScores: { creative_concept: 0.90 }
    });
    assert.strictEqual(autoAgain.domainId, 'creative_concept');
    assert.strictEqual(autoAgain.isManualOverride, false);
  });

  // TC-013-3: Max-1-question invariant
  await test('TC-013-3: state machine cannot enter a second clarification turn for the same request', () => {
    const events = [];
    const gate = ambiguityGateMod.createAmbiguityGate({ onEvent: (e) => events.push(e) });

    const first = gate.evaluateRequest({
      domainId: 'creative_concept',
      ambiguityScore: 0.2,
      baseThreshold: 0.65,
      missingSlots: [{ slotId: 'target_platform_engine', label: 'Target Platform & Engine' }],
      clarifyingQuestion: 'Which platform and engine are you targeting?'
    });
    assert.strictEqual(first.action, 'ask');
    assert.strictEqual(gate.getState().questionTurnsUsed, 1);

    // Even before answer, or after answer/skip/dismiss, evaluateRequest must NOT ask a 2nd time.
    const repeat = gate.evaluateRequest({
      domainId: 'creative_concept',
      ambiguityScore: 0.1,
      baseThreshold: 0.65,
      clarifyingQuestion: 'Another question?'
    });
    assert.strictEqual(repeat.action, 'expand');
    assert.strictEqual(repeat.reason, 'max_one_question_enforced');

    const answered = gate.submitAnswer('PC with Unreal Engine 5');
    assert.strictEqual(answered.ok, true);

    const regen = gate.evaluateRequest({
      domainId: 'creative_concept',
      ambiguityScore: 0.1,
      baseThreshold: 0.65,
      clarifyingQuestion: 'Should never appear?',
      isRegenerate: true
    });
    assert.strictEqual(regen.action, 'expand');
    assert.strictEqual(regen.clarificationAnswer, 'PC with Unreal Engine 5');
    assert.strictEqual(events.filter((e) => e.type === 'asked').length, 1);
  });

  // Full controller flows
  await test('Flow: ambiguous Avatar Ikran prompt asks once -> Answer & Expand incorporates answer & emits telemetry', async () => {
    const events = [];
    const selector = schemaSelectorMod.createSchemaSelector({ schemaPack, validator });
    const gate = ambiguityGateMod.createAmbiguityGate({ onEvent: (e) => events.push(e) });
    const ctrl = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      schemaSelector: selector,
      ambiguityGate: gate,
      debounceMs: 0
    });

    ctrl.setRawInput("high graphics dragon game inspired by Avatar, Na'vi riding an Ikran, fighting Sky People");
    const askRes = await ctrl.submit();
    assert.strictEqual(askRes.ok, true);
    assert.strictEqual(askRes.action, 'ask');
    assert.strictEqual(askRes.snapshot.status, 'awaiting_clarification');
    assert.strictEqual(askRes.snapshot.sections.length, 0);
    assert.ok(askRes.snapshot.pendingQuestion.endsWith('?'));
    assert.strictEqual(askRes.snapshot.questionTurnsUsed, 1);

    // Empty answer edge case: inline error, does NOT crash or expand silently.
    const emptyAns = await ctrl.submitClarificationAnswer('   ');
    assert.strictEqual(emptyAns.ok, false);
    assert.strictEqual(emptyAns.errorCode, 'EMPTY_ANSWER');
    assert.strictEqual(ctrl.getSnapshot().status, 'awaiting_clarification');

    const expandRes = await ctrl.submitClarificationAnswer('PC desktop using Unreal Engine 5');
    assert.strictEqual(expandRes.ok, true);
    assert.strictEqual(expandRes.snapshot.status, 'ready');
    assert.strictEqual(expandRes.snapshot.usedDefaults, false);
    assert.strictEqual(expandRes.snapshot.schemaValid, true);
    assert.ok(ctrl.getAssembledMarkdown().includes('PC desktop using Unreal Engine 5'));

    // Regenerate on already-clarified prompt must NOT ask a second question.
    const regenRes = await ctrl.regenerate();
    assert.strictEqual(regenRes.ok, true);
    assert.strictEqual(regenRes.snapshot.status, 'ready');
    assert.strictEqual(regenRes.snapshot.generationCount, 2);
    assert.ok(ctrl.getAssembledMarkdown().includes('PC desktop using Unreal Engine 5'));
    assert.deepStrictEqual(events.map((e) => e.type), ['asked', 'answered']);
  });

  await test('Flow: Skip (Use Defaults) expands with defaults and emits question_skipped signal', async () => {
    const events = [];
    const selector = schemaSelectorMod.createSchemaSelector({ schemaPack, validator });
    const gate = ambiguityGateMod.createAmbiguityGate({ onEvent: (e) => events.push(e) });
    const ctrl = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      schemaSelector: selector,
      ambiguityGate: gate,
      debounceMs: 0
    });

    ctrl.setRawInput('high graphics dragon game inspired by Avatar');
    await ctrl.submit();
    assert.strictEqual(ctrl.getSnapshot().status, 'awaiting_clarification');

    const skipRes = await ctrl.skipClarification();
    assert.strictEqual(skipRes.ok, true);
    assert.strictEqual(skipRes.snapshot.status, 'ready');
    assert.strictEqual(skipRes.snapshot.usedDefaults, true);
    assert.strictEqual(skipRes.snapshot.schemaValid, true);

    assert.deepStrictEqual(events.map((e) => e.type), ['asked', 'skipped']);
    assert.strictEqual(events[1].signal, 'question_skipped');
  });

  await test('Flow: Dismiss returns to editable input without generating; editing input resets gate', async () => {
    const events = [];
    const selector = schemaSelectorMod.createSchemaSelector({ schemaPack, validator });
    const gate = ambiguityGateMod.createAmbiguityGate({ onEvent: (e) => events.push(e) });
    const ctrl = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      schemaSelector: selector,
      ambiguityGate: gate,
      debounceMs: 0
    });

    const original = 'high graphics dragon game inspired by Avatar';
    ctrl.setRawInput(original);
    await ctrl.submit();
    assert.strictEqual(ctrl.getSnapshot().status, 'awaiting_clarification');

    // Editing raw input resets gate cleanly so stale question is discarded.
    ctrl.setRawInput('build a webhook ingestion API');
    assert.strictEqual(ctrl.getSnapshot().status, 'idle');
    assert.strictEqual(ctrl.getSnapshot().pendingQuestion, null);
    assert.strictEqual(ctrl.getSnapshot().questionTurnsUsed, 0);

    await ctrl.submit();
    assert.strictEqual(ctrl.getSnapshot().status, 'awaiting_clarification');
    assert.strictEqual(ctrl.getSnapshot().domainId, 'software_requirements');

    const dismissed = ctrl.dismissClarification();
    assert.strictEqual(dismissed.ok, true);
    assert.strictEqual(ctrl.getSnapshot().status, 'idle');
    assert.strictEqual(ctrl.getSnapshot().sections.length, 0);
    assert.strictEqual(ctrl.getSnapshot().rawInput, 'build a webhook ingestion API');
    assert.ok(events.some((e) => e.type === 'dismissed'));
  });

  await test('Flow: clear prompt bypasses question and emits bypassed_clear; out-of-domain shows Generic', async () => {
    const events = [];
    const selector = schemaSelectorMod.createSchemaSelector({ schemaPack, validator });
    const gate = ambiguityGateMod.createAmbiguityGate({ onEvent: (e) => events.push(e) });
    const ctrl = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      schemaSelector: selector,
      ambiguityGate: gate,
      debounceMs: 0
    });

    ctrl.setRawInput('Single-player photorealistic PC game built in Unreal Engine 5 where a rider fights aerial gunships');
    const clearRes = await ctrl.submit();
    assert.strictEqual(clearRes.ok, true);
    assert.strictEqual(clearRes.snapshot.status, 'ready');
    assert.strictEqual(clearRes.snapshot.questionTurnsUsed, 0);
    assert.deepStrictEqual(events.map((e) => e.type), ['bypassed_clear']);

    // Out-of-domain input triggers Generic fallback label.
    ctrl.setRawInput('give me a quick weekly grocery shopping list for pasta');
    const genericRes = await ctrl.submit();
    assert.strictEqual(genericRes.ok, true);
    assert.strictEqual(ctrl.getSnapshot().domainId, 'generic');
    assert.strictEqual(ctrl.getSnapshot().domainShortLabel, 'Generic');
    assert.strictEqual(ctrl.getSnapshot().domainUsedFallback, true);
  });

  await test('Flow: manual domain override re-expands output using overridden domain schema', async () => {
    const selector = schemaSelectorMod.createSchemaSelector({ schemaPack, validator });
    const gate = ambiguityGateMod.createAmbiguityGate();
    const ctrl = panelCore.createPanelController({
      adapter: mockAdapter,
      schemaPack,
      validator,
      schemaSelector: selector,
      ambiguityGate: gate,
      debounceMs: 0
    });

    ctrl.setRawInput('Single-player photorealistic PC game built in Unreal Engine 5 where a rider fights aerial gunships');
    await ctrl.submit();
    assert.strictEqual(ctrl.getSnapshot().domainId, 'creative_concept');

    const overrideRes = await ctrl.setDomainOverride('marketing_content');
    assert.strictEqual(overrideRes.ok, true);
    assert.strictEqual(ctrl.getSnapshot().domainId, 'marketing_content');
    assert.strictEqual(ctrl.getSnapshot().domainIsManualOverride, true);
    assert.strictEqual(ctrl.getSnapshot().schemaValid, true);
  });

  await test('Browser sandbox & syntax: all ESK-013 UMD modules run without Node fs/require', async () => {
    const sandbox = { console, Date, Math, Object, Array, Map, Set, RegExp, Number, String, Boolean, JSON, Error, Promise };
    sandbox.globalThis = sandbox;
    sandbox.window = sandbox;
    vm.createContext(sandbox);

    for (const rel of [
      'schemas/schema_validator.js',
      'src/mockInferenceAdapter.js',
      'src/schemaSelector.js',
      'src/ambiguityGate.js',
      'src/panelCore.js'
    ]) {
      const code = fs.readFileSync(path.join(ESKAY_DIR, rel), 'utf8');
      vm.runInContext(code, sandbox, { filename: rel });
    }

    const browserPack = JSON.parse(JSON.stringify(schemaPack));
    const sel = sandbox.EskaySchemaSelector.createSchemaSelector({ schemaPack: browserPack, validator: sandbox.EskaySchemaValidator });
    const gate = sandbox.EskayAmbiguityGate.createAmbiguityGate();
    const ctrl = sandbox.EskayPanelCore.createPanelController({
      adapter: sandbox.EskayMockInferenceAdapter,
      schemaPack: browserPack,
      validator: sandbox.EskaySchemaValidator,
      schemaSelector: sel,
      ambiguityGate: gate,
      debounceMs: 0
    });

    ctrl.setRawInput('high graphics dragon game inspired by Avatar');
    const r = await ctrl.submit();
    assert.strictEqual(r.action, 'ask');
    const s = await ctrl.skipClarification();
    assert.strictEqual(s.ok, true);
    assert.strictEqual(s.snapshot.schemaValid, true);

    for (const rel of ['src/schemaSelector.js', 'src/ambiguityGate.js', 'src/panelCore.js', 'src/panel.js']) {
      const res = spawnSync(process.execPath, ['--check', path.join(ESKAY_DIR, rel)], { encoding: 'utf8' });
      assert.strictEqual(res.status, 0, `Syntax check failed for ${rel}: ${res.stderr}`);
    }
  });

  console.log(`\nGate & Domain Selection Tests (ESK-013): ${passed} passed, ${failed} failed.`);
  if (failed > 0) process.exit(1);
})();
