'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const vm = require('vm');
const { spawnSync } = require('child_process');
const { checkSchemas, syncSchemas, SCHEMA_FILES } = require('../scripts/sync-schemas');

const REPO_ROOT = path.resolve(__dirname, '..');
const ESKAY_DIR = path.join(REPO_ROOT, 'eskay');
const MANIFEST_PATH = path.join(ESKAY_DIR, 'manifest.json');
const PANEL_HTML_PATH = path.join(ESKAY_DIR, 'panel.html');
const PANEL_CSS_PATH = path.join(ESKAY_DIR, 'styles', 'panel.css');
const BACKGROUND_JS_PATH = path.join(ESKAY_DIR, 'src', 'background.js');

const FORBIDDEN_URL_RE = /https?:\/\/|\/\/[a-z0-9.-]+\.[a-z]{2,}|jsdelivr\.net|unpkg\.com|huggingface\.co|fonts\.googleapis\.com/i;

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

function loadManifest() {
  return JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf8'));
}

function normalize(value) {
  return JSON.parse(JSON.stringify(value));
}

function runBackgroundInSandbox(chromeMock) {
  const code = fs.readFileSync(BACKGROUND_JS_PATH, 'utf8');
  const context = {
    chrome: chromeMock,
    console: { warn: () => {}, error: () => {}, log: () => {} }
  };
  vm.runInNewContext(code, context, { filename: 'eskay/src/background.js' });
}

(async () => {
  await test('TC-011-1a: manifest.json is valid MV3 with v3 identity and minimal permissions', () => {
    const manifest = loadManifest();
    assert.strictEqual(manifest.manifest_version, 3);
    assert.strictEqual(manifest.version, '3.0.0');
    assert.strictEqual(manifest.name, 'Eskay — On-Device Prompt Expander');
    assert.deepStrictEqual(
      [...(manifest.permissions || [])].sort(),
      ['clipboardWrite', 'sidePanel', 'storage']
    );
    assert.strictEqual(manifest.host_permissions, undefined, 'ESK-011 must not declare host_permissions');
    assert.strictEqual(manifest.content_scripts, undefined, 'v3 primary flow must not require claude.ai content_scripts');
    assert.strictEqual(manifest.web_accessible_resources, undefined, 'internal assets must remain private');
    assert.strictEqual(manifest.minimum_chrome_version, undefined, 'do not block older Chromium fallback');
  });

  await test('TC-011-1b: Side Panel is primary with no default_popup conflict', () => {
    const manifest = loadManifest();
    assert.deepStrictEqual(manifest.side_panel, { default_path: 'panel.html' });
    assert.ok(manifest.action && typeof manifest.action === 'object');
    assert.strictEqual(manifest.action.default_popup, undefined, 'action.default_popup suppresses action.onClicked');
    assert.deepStrictEqual(manifest.background, { service_worker: 'src/background.js' });
  });

  await test('TC-011-1c: extension_pages CSP enables local wasm-unsafe-eval without unsafe-inline/eval or CDNs', () => {
    const manifest = loadManifest();
    const csp = manifest.content_security_policy && manifest.content_security_policy.extension_pages;
    assert.strictEqual(typeof csp, 'string');
    assert.ok(csp.includes("script-src 'self' 'wasm-unsafe-eval'"), `Unexpected CSP: ${csp}`);
    assert.ok(csp.includes("object-src 'self'"), `Missing object-src 'self': ${csp}`);
    assert.ok(!/unsafe-inline|'unsafe-eval'/i.test(csp), `Unsafe CSP directive found: ${csp}`);
    assert.ok(!FORBIDDEN_URL_RE.test(csp), `External URL found in CSP: ${csp}`);
  });

  await test('TC-011-1d: all manifest, panel.html, and panel.css file references exist', () => {
    const manifest = loadManifest();
    const relPaths = [
      manifest.background.service_worker,
      manifest.side_panel.default_path,
      ...Object.values(manifest.icons || {}),
      ...Object.values((manifest.action && manifest.action.default_icon) || {})
    ];
    for (const rel of relPaths) {
      assert.ok(fs.existsSync(path.join(ESKAY_DIR, rel)), `Missing manifest target: eskay/${rel}`);
    }

    const html = fs.readFileSync(PANEL_HTML_PATH, 'utf8');
    const attrMatches = [...html.matchAll(/\b(?:href|src)="([^"]+)"/g)].map((m) => m[1]);
    assert.ok(attrMatches.length >= 2, 'Expected panel.html to reference local stylesheet and icon');
    for (const ref of attrMatches) {
      assert.ok(!FORBIDDEN_URL_RE.test(ref), `External asset reference in panel.html: ${ref}`);
      assert.ok(fs.existsSync(path.join(ESKAY_DIR, ref)), `Missing panel.html target: eskay/${ref}`);
    }
    assert.ok(!/<script\b(?![^>]*\bsrc=)[^>]*>/i.test(html), 'Inline <script> violates MV3 CSP');
    assert.ok(!/\son[a-z]+\s*=/i.test(html), 'Inline event handler violates MV3 CSP');

    const css = fs.readFileSync(PANEL_CSS_PATH, 'utf8');
    assert.ok(css.includes('@media (prefers-color-scheme: dark)'), 'panel.css must follow OS dark/light theme');
    assert.ok(!/@import\b/i.test(css), 'Unexpected @import in panel.css');
    const urlMatches = [...css.matchAll(/url\((['"]?)([^'")]+)\1\)/g)].map((m) => m[2]);
    for (const u of urlMatches) {
      assert.ok(!FORBIDDEN_URL_RE.test(u), `External CSS url(): ${u}`);
    }
  });

  await test('TC-011-1e: zero external/CDN URLs in new ESK-011 files', () => {
    const filesToScan = [
      MANIFEST_PATH,
      PANEL_HTML_PATH,
      PANEL_CSS_PATH,
      BACKGROUND_JS_PATH
    ];
    for (const file of filesToScan) {
      const content = fs.readFileSync(file, 'utf8');
      assert.ok(!FORBIDDEN_URL_RE.test(content), `Forbidden external URL detected in ${path.relative(REPO_ROOT, file)}`);
    }
  });

  await test('Syntax: background.js and scripts/sync-schemas.js pass node --check', () => {
    for (const target of [BACKGROUND_JS_PATH, path.join(REPO_ROOT, 'scripts', 'sync-schemas.js')]) {
      const res = spawnSync(process.execPath, ['--check', target], { encoding: 'utf8' });
      assert.strictEqual(res.status, 0, `Syntax check failed for ${target}: ${res.stderr}`);
    }
  });

  await test('Background: uses setPanelBehavior({ openPanelOnActionClick: true }) when available', () => {
    const calls = [];
    const chromeMock = {
      runtime: { onInstalled: { addListener: () => {} }, onStartup: { addListener: () => {} } },
      sidePanel: {
        setPanelBehavior: (cfg) => {
          calls.push(['setPanelBehavior', cfg]);
          return Promise.resolve();
        },
        open: () => calls.push(['open'])
      },
      action: {
        onClicked: { addListener: () => calls.push(['onClicked']) },
        setPopup: () => calls.push(['setPopup'])
      }
    };
    runBackgroundInSandbox(chromeMock);
    assert.deepStrictEqual(normalize(calls), [['setPanelBehavior', { openPanelOnActionClick: true }]]);
  });

  await test('Background: falls back to action.onClicked + sidePanel.open when setPanelBehavior is absent', () => {
    const calls = [];
    let clickedHandler = null;
    const chromeMock = {
      runtime: { onInstalled: { addListener: () => {} }, onStartup: { addListener: () => {} } },
      sidePanel: {
        open: (opts) => {
          calls.push(['open', opts]);
          return Promise.resolve();
        }
      },
      action: {
        onClicked: { addListener: (fn) => { clickedHandler = fn; } },
        setPopup: (cfg) => calls.push(['setPopup', cfg])
      }
    };
    runBackgroundInSandbox(chromeMock);
    assert.strictEqual(typeof clickedHandler, 'function');
    clickedHandler({ windowId: 42 });
    assert.deepStrictEqual(normalize(calls), [['open', { windowId: 42 }]]);
  });

  await test('Background: falls back to action.setPopup when chrome.sidePanel is unavailable', () => {
    const calls = [];
    const chromeMock = {
      runtime: { onInstalled: { addListener: () => {} }, onStartup: { addListener: () => {} } },
      action: {
        onClicked: { addListener: () => calls.push(['onClicked']) },
        setPopup: (cfg) => {
          calls.push(['setPopup', cfg]);
          return Promise.resolve();
        }
      }
    };
    runBackgroundInSandbox(chromeMock);
    assert.deepStrictEqual(normalize(calls), [['setPopup', { popup: 'panel.html' }]]);
  });

  await test('Background: handles rejected setPanelBehavior gracefully via fallback', async () => {
    const calls = [];
    const chromeMock = {
      runtime: { onInstalled: { addListener: () => {} }, onStartup: { addListener: () => {} } },
      sidePanel: {
        setPanelBehavior: () => Promise.reject(new Error('unsupported'))
      },
      action: {
        onClicked: { addListener: () => calls.push(['onClicked']) },
        setPopup: (cfg) => {
          calls.push(['setPopup', cfg]);
          return Promise.resolve();
        }
      }
    };
    runBackgroundInSandbox(chromeMock);
    await new Promise((resolve) => setImmediate(resolve));
    assert.deepStrictEqual(normalize(calls), [['setPopup', { popup: 'panel.html' }]]);
  });

  await test('Schema Sync: eskay/schemas matches schemas byte-for-byte and validates cleanly', () => {
    const status = checkSchemas();
    assert.strictEqual(status.ok, true, JSON.stringify(status.results));
    assert.strictEqual(status.results.length, SCHEMA_FILES.length);

    const syncedPack = JSON.parse(fs.readFileSync(path.join(ESKAY_DIR, 'schemas', 'schemas.v1.json'), 'utf8'));
    const syncedValidator = require('../eskay/schemas/schema_validator');
    assert.deepStrictEqual(syncedValidator.validateSchemaPack(syncedPack), []);
  });

  await test('Schema Sync: drift detector catches missing and modified target files', () => {
    const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'eskay-schema-sync-'));
    try {
      const targetDir = path.join(tmpRoot, 'schemas');
      const missingRes = checkSchemas(path.join(REPO_ROOT, 'schemas'), targetDir);
      assert.strictEqual(missingRes.ok, false);
      assert.ok(missingRes.results.every((r) => r.status === 'target_missing'));

      syncSchemas(path.join(REPO_ROOT, 'schemas'), targetDir);
      assert.strictEqual(checkSchemas(path.join(REPO_ROOT, 'schemas'), targetDir).ok, true);

      const driftedPath = path.join(targetDir, 'schemas.v1.json');
      fs.writeFileSync(driftedPath, fs.readFileSync(driftedPath, 'utf8') + '\n');
      const driftRes = checkSchemas(path.join(REPO_ROOT, 'schemas'), targetDir);
      assert.strictEqual(driftRes.ok, false);
      const schemaItem = driftRes.results.find((r) => r.filename === 'schemas.v1.json');
      assert.strictEqual(schemaItem.status, 'drift_detected');
    } finally {
      fs.rmSync(tmpRoot, { recursive: true, force: true });
    }
  });

  await test('Legacy preservation: v1 source files remain in original locations', () => {
    const legacyFiles = [
      'src/content.js',
      'src/inject.js',
      'src/optimizer.js',
      'src/o200k_base.js',
      'src/tokenizer.js',
      'src/ui.js',
      'src/usageTracker.js',
      'src/contextExporter.js',
      'src/trajectoryVisualizer.js',
      'memory/schema.js',
      'memory/vectorStore.js',
      'memory/consolidate.js'
    ];
    for (const rel of legacyFiles) {
      assert.ok(fs.existsSync(path.join(ESKAY_DIR, rel)), `Legacy file unexpectedly missing: eskay/${rel}`);
    }
  });

  console.log(`\nManifest & ESK-011 Tests: ${passed} passed, ${failed} failed.`);
  if (failed > 0) process.exit(1);
})();
