'use strict';

const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { validateExpansion } = require('../schemas/schema_validator');
const {
  validateManifest,
  classifyAndScoreAmbiguity,
  expandPrompt
} = require('../eskay/src/mockInferenceAdapter');

const SCHEMA_PATH = path.resolve(__dirname, '../schemas/schemas.v1.json');
const MANIFEST_EXAMPLE_PATH = path.resolve(__dirname, '../eskay/model/model_manifest.example.json');

const schemaPack = JSON.parse(fs.readFileSync(SCHEMA_PATH, 'utf8'));
const exampleManifest = JSON.parse(fs.readFileSync(MANIFEST_EXAMPLE_PATH, 'utf8'));

let passed = 0;
let failed = 0;

function test(name, fn) {
  try {
    fn();
    console.log(`PASS: ${name}`);
    passed += 1;
  } catch (err) {
    console.error(`FAIL: ${name} -> ${err.message}`);
    failed += 1;
  }
}

// TC-002-1: classifyAndScoreAmbiguity output fields & types on ambiguous and clear prompts
test('TC-002-1a: ambiguous Avatar Ikran prompt triggers single clarifying question', () => {
  const res = classifyAndScoreAmbiguity(
    "high graphics dragon game inspired by Avatar, Na'vi riding an Ikran, fighting Sky People",
    { schemaPack }
  );
  assert.strictEqual(res.ok, true);
  assert.strictEqual(res.domainId, 'creative_concept');
  assert.strictEqual(typeof res.domainConfidence, 'number');
  assert.strictEqual(res.isAmbiguous, true);
  assert.strictEqual(typeof res.ambiguityScore, 'number');
  assert.ok(Array.isArray(res.missingSlots) && res.missingSlots.length > 0);
  assert.strictEqual(typeof res.clarifyingQuestion, 'string');
  assert.ok(res.clarifyingQuestion.endsWith('?'));
  assert.strictEqual((res.clarifyingQuestion.match(/\?/g) || []).length, 1);
  assert.strictEqual(res.backendUsed, 'mock');
});

test('TC-002-1b: well-specified prompt skips asking question', () => {
  const res = classifyAndScoreAmbiguity(
    'Single-player photorealistic PC game built in Unreal Engine 5 where a rider fights aerial gunships',
    { schemaPack }
  );
  assert.strictEqual(res.ok, true);
  assert.strictEqual(res.domainId, 'creative_concept');
  assert.strictEqual(res.isAmbiguous, false);
  assert.strictEqual(res.clarifyingQuestion, null);
});

test('TC-002-1c: low-confidence out-of-domain input falls back to generic schema', () => {
  const res = classifyAndScoreAmbiguity('give me a quick weekly grocery shopping list for pasta', { schemaPack });
  assert.strictEqual(res.ok, true);
  assert.strictEqual(res.domainId, 'generic');
});

// TC-002-2: expandPrompt produces strict schema-valid Markdown for EVERY enabled domain + generic
test('TC-002-2: expandPrompt passes strict schema validation across all enabled domains', () => {
  const prompts = {
    creative_concept: 'high graphics dragon game inspired by Avatar fighting Sky People',
    software_requirements: 'build a webhook ingestion API with Redis queues and HMAC auth',
    marketing_content: 'write product launch landing page copy for developers',
    research_framing: 'evaluate hypothesis comparing distilled student model against baseline dataset',
    generic: 'plan a 4 week study schedule for linear algebra'
  };

  for (const [domainId, rawInput] of Object.entries(prompts)) {
    const out = expandPrompt({
      rawInput,
      domainId,
      clarificationAnswer: 'Use crisp technical specifications.',
      schemaPack
    });
    assert.strictEqual(out.ok, true, `${domainId} failed: ${out.message}`);
    assert.strictEqual(out.usedDefaults, false);
    assert.strictEqual(out.domainId, domainId);
    assert.ok(Array.isArray(out.sections) && out.sections.length === schemaPack.domains[domainId].sections.length);
    const val = validateExpansion(out.rawMarkdown, domainId, schemaPack, { strict: true });
    assert.strictEqual(val.valid, true, `${domainId} schema invalid: ${val.errors.join('; ')}`);
    assert.ok(out.rawMarkdown.includes('Use crisp technical specifications.'));
  }
});

// TC-002-3: Skipped clarification (clarificationAnswer = null) expands cleanly using defaults
test('TC-002-3: clarificationAnswer === null expands cleanly with schema default assumptions', () => {
  const out = expandPrompt({
    rawInput: 'high graphics dragon game inspired by Avatar',
    domainId: 'creative_concept',
    clarificationAnswer: null,
    verbosityOverrides: { summary: 'concise', core_features: 'detailed' },
    schemaPack
  });
  assert.strictEqual(out.ok, true);
  assert.strictEqual(out.usedDefaults, true);
  const val = validateExpansion(out.rawMarkdown, 'creative_concept', schemaPack, { strict: true });
  assert.strictEqual(val.valid, true, val.errors.join('; '));
});

// Edge cases: empty input, > max chars, unknown domain, missing/valid model manifest
test('EdgeCase: empty and >max_input_chars inputs return structured error without throwing', () => {
  const emptyRes = classifyAndScoreAmbiguity('   ', { schemaPack });
  assert.strictEqual(emptyRes.ok, false);
  assert.strictEqual(emptyRes.errorCode, 'EMPTY_INPUT');

  const longText = 'x'.repeat(1001);
  const longGate = classifyAndScoreAmbiguity(longText, { schemaPack });
  assert.strictEqual(longGate.ok, false);
  assert.strictEqual(longGate.errorCode, 'INPUT_TOO_LONG');

  const longExpand = expandPrompt({ rawInput: longText, domainId: 'generic', schemaPack });
  assert.strictEqual(longExpand.ok, false);
  assert.strictEqual(longExpand.errorCode, 'INPUT_TOO_LONG');
});

test('EdgeCase: unknown or disabled domain returns structured error', () => {
  const bad = expandPrompt({ rawInput: 'hello world', domainId: 'nonexistent_domain', schemaPack });
  assert.strictEqual(bad.ok, false);
  assert.strictEqual(bad.errorCode, 'UNKNOWN_OR_DISABLED_DOMAIN');
});

test('EdgeCase: missing model_manifest.json returns MODEL_MANIFEST_MISSING; example manifest validates', () => {
  const missing = validateManifest(null);
  assert.strictEqual(missing.ok, false);
  assert.strictEqual(missing.errorCode, 'MODEL_MANIFEST_MISSING');
  assert.strictEqual(missing.recoverableWithFallback, true);

  const valid = validateManifest(exampleManifest);
  assert.strictEqual(valid.ok, true, valid.message);
});

console.log(`\nInference Contract Tests: ${passed} passed, ${failed} failed.`);
if (failed > 0) process.exit(1);
