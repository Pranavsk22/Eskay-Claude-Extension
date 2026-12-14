'use strict';

const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { spawnSync } = require('child_process');
const {
  validateSchemaPack,
  validateExpansion,
  selectDomainWithFallback
} = require('../schemas/schema_validator');

const SCHEMA_PATH = path.resolve(__dirname, '../schemas/schemas.v1.json');
const pack = JSON.parse(fs.readFileSync(SCHEMA_PATH, 'utf8'));

const EXAMPLES = {
  creative_concept: [
    '## Objectives',
    'Build an atmospheric third-person aerial dragon combat game inspired by Avatar.',
    '',
    '## Core Features',
    'Free-flight Ikran piloting, dive attacks, and aerial combat against Sky People.',
    '',
    '## Visual/Technical Direction',
    'PC target on Unreal Engine 5 with bioluminescent foliage and volumetric clouds.',
    '',
    '## UX Considerations',
    'Responsive flight banking controls and minimalist diegetic HUD.',
    '',
    '## Reasoning',
    'Vertical slice scopes aerial combat depth before open-world expansion.',
    '',
    '## Summary',
    'Design an Unreal Engine 5 vertical-slice aerial dragon combat brief.'
  ].join('\n'),
  software_requirements: [
    '## Problem Statement',
    'Build a resilient webhook ingestion service with signature validation.',
    '',
    '## Scope',
    'Ingress validation, deduplication, retry queues, and dead-letter logs.',
    '',
    '## Functional Requirements',
    '- Verify HMAC-SHA256 headers.\n```python\n## Comment inside code fence\ndef ok():\n    return True\n```',
    '',
    '## Non-Functional Requirements',
    'Keep p95 latency below 80ms at 2,000 req/s.',
    '',
    '## Constraints',
    'Python FastAPI, Redis, PostgreSQL; zero PII in logs.',
    '',
    '## Summary',
    'Deliver an architecture and API spec for webhook ingestion.'
  ].join('\n'),
  marketing_content: [
    '## Objective',
    'Drive developer beta sign-ups for Eskay v3.',
    '',
    '## Audience',
    'Software engineers and AI builders.',
    '',
    '## Key Message',
    'Turn rough ideas into structured prompts offline with zero-guess clarity.',
    '',
    '## Tone/Style',
    'Crisp, pragmatic, engineer-to-engineer.',
    '',
    '## Channel Constraints',
    'Landing hero section + concise social launch thread.',
    '',
    '## Summary',
    'Draft conversion-focused beta launch copy.'
  ].join('\n'),
  research_framing: [
    '## Motivation',
    'Hosted prompt tools guess silently and incur API latency.',
    '',
    '## Research Question',
    'Does single-question elicitation + distilled schema expansion beat raw and unclarified prompts?',
    '',
    '## Related Work Pointers',
    'Contrast with APE, OPRO, Meta-Prompting, DSPy, and LLMLingua-2.',
    '',
    '## Proposed Approach',
    'Distill 6k-10k teacher labels into an INT8 student with constrained decoding.',
    '',
    '## Evaluation Plan',
    'Evaluate downstream outputs with blinded human raters across 200-300 prompts.'
  ].join('\n'),
  generic: [
    '## Objective',
    'Create a 4-week SQL query optimization study plan.',
    '',
    '## Key Requirements',
    'Cover B-tree indexes, EXPLAIN ANALYZE, join strategies, and window functions.',
    '',
    '## Context & Constraints',
    'PostgreSQL 16, 5 hours/week study budget.',
    '',
    '## Output Format',
    'Weekly checklist table with exercises.',
    '',
    '## Summary',
    'Provide an actionable 4-week PostgreSQL optimization plan.'
  ].join('\n')
};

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

test('TC-001-4: schema pack validates and thresholds are in (0, 1)', () => {
  const errs = validateSchemaPack(pack);
  assert.deepStrictEqual(errs, []);
  const g = pack.global_defaults;
  assert.ok(g.ambiguity_threshold > 0 && g.ambiguity_threshold < 1);
  assert.ok(g.domain_confidence_threshold > 0 && g.domain_confidence_threshold < 1);
});

for (const [domId, sample] of Object.entries(EXAMPLES)) {
  test(`TC-001-1: valid expansion passes for ${domId}`, () => {
    const res = validateExpansion(sample, domId, pack, { strict: true });
    assert.strictEqual(res.valid, true, res.errors.join('; '));
  });
}

test('TC-001-2a: missing UX Considerations rejected with exact section error', () => {
  const broken = EXAMPLES.creative_concept.replace(
    '## UX Considerations\nResponsive flight banking controls and minimalist diegetic HUD.\n\n',
    ''
  );
  const res = validateExpansion(broken, 'creative_concept', pack, { strict: true });
  assert.strictEqual(res.valid, false);
  assert.ok(res.errors.some((e) => e.includes('UX Considerations')));
});

test('TC-001-2b: out-of-order Summary before Objectives rejected', () => {
  const swapped = [
    '## Summary', 'A.', '',
    '## Objectives', 'B.', '',
    '## Core Features', 'C.', '',
    '## Visual/Technical Direction', 'D.', '',
    '## UX Considerations', 'E.', '',
    '## Reasoning', 'F.'
  ].join('\n');
  const res = validateExpansion(swapped, 'creative_concept', pack, { strict: true });
  assert.strictEqual(res.valid, false);
  assert.ok(res.errors.some((e) => /ordering mismatch/i.test(e)));
});

test('TC-001-3: whitespace-only section body rejected', () => {
  const emptyBody = EXAMPLES.generic.replace('Weekly checklist table with exercises.', '   \n  ');
  const res = validateExpansion(emptyBody, 'generic', pack, { strict: true });
  assert.strictEqual(res.valid, false);
  assert.ok(res.errors.some((e) => e.includes('Output Format')));
});

test('EdgeCase: strict mode rejects **Objective:** and ## Objective:', () => {
  const bold = EXAMPLES.generic.replace('## Objective', '**Objective:**');
  assert.strictEqual(validateExpansion(bold, 'generic', pack, { strict: true }).valid, false);

  const colon = EXAMPLES.generic.replace('## Objective', '## Objective:');
  assert.strictEqual(validateExpansion(colon, 'generic', pack, { strict: true }).valid, false);
});

test('EdgeCase: disabled optional domain rejected cleanly', () => {
  const copy = JSON.parse(JSON.stringify(pack));
  copy.domains.research_framing.enabled = false;
  const res = validateExpansion(EXAMPLES.research_framing, 'research_framing', copy, { strict: true });
  assert.strictEqual(res.valid, false);
  assert.ok(res.errors.some((e) => /disabled/i.test(e)));
});

test('EdgeCase: low confidence -> generic and multi-domain tie-break', () => {
  assert.strictEqual(
    selectDomainWithFallback({ creative_concept: 0.40, marketing_content: 0.35 }, pack),
    'generic'
  );
  assert.strictEqual(
    selectDomainWithFallback({ creative_concept: 0.72, software_requirements: 0.71 }, pack),
    'software_requirements'
  );
});

test('Parity: Python validator agrees with JS validator across all domains', () => {
  const py = spawnSync('python', [path.resolve(__dirname, '../schemas/validate_schema.py')], {
    encoding: 'utf8'
  });
  assert.strictEqual(py.status, 0, `Python validator failed:\n${py.stdout}\n${py.stderr}`);
});

console.log(`\nSchema Config & Parity Tests: ${passed} passed, ${failed} failed.`);
if (failed > 0) process.exit(1);
