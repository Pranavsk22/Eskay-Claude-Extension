'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const REPO_ROOT = path.resolve(__dirname, '..');
const DEFAULT_SOURCE_DIR = path.join(REPO_ROOT, 'schemas');
const DEFAULT_TARGET_DIR = path.join(REPO_ROOT, 'eskay', 'schemas');

const SCHEMA_FILES = [
  'schemas.v1.json',
  'schema_validator.js'
];

function sha256(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function checkSchemas(sourceDir = DEFAULT_SOURCE_DIR, targetDir = DEFAULT_TARGET_DIR) {
  const results = [];
  let inSync = true;

  for (const filename of SCHEMA_FILES) {
    const srcPath = path.join(sourceDir, filename);
    const dstPath = path.join(targetDir, filename);

    if (!fs.existsSync(srcPath)) {
      results.push({ filename, status: 'source_missing', ok: false, srcHash: null, dstHash: null });
      inSync = false;
      continue;
    }

    const srcBuf = fs.readFileSync(srcPath);
    const srcHash = sha256(srcBuf);

    if (!fs.existsSync(dstPath)) {
      results.push({ filename, status: 'target_missing', ok: false, srcHash, dstHash: null });
      inSync = false;
      continue;
    }

    const dstBuf = fs.readFileSync(dstPath);
    const dstHash = sha256(dstBuf);
    const matches = srcBuf.equals(dstBuf);

    results.push({
      filename,
      status: matches ? 'in_sync' : 'drift_detected',
      ok: matches,
      srcHash,
      dstHash
    });
    if (!matches) inSync = false;
  }

  return { ok: inSync, results };
}

function syncSchemas(sourceDir = DEFAULT_SOURCE_DIR, targetDir = DEFAULT_TARGET_DIR) {
  fs.mkdirSync(targetDir, { recursive: true });
  const copied = [];

  for (const filename of SCHEMA_FILES) {
    const srcPath = path.join(sourceDir, filename);
    if (!fs.existsSync(srcPath)) {
      throw new Error(`Missing source schema file: ${srcPath}`);
    }
    const dstPath = path.join(targetDir, filename);
    const data = fs.readFileSync(srcPath);
    fs.writeFileSync(dstPath, data);
    copied.push({ filename, bytes: data.length, sha256: sha256(data) });
  }

  return copied;
}

if (require.main === module) {
  const isCheck = process.argv.includes('--check');
  if (isCheck) {
    const report = checkSchemas();
    for (const item of report.results) {
      if (item.ok) {
        console.log(`IN SYNC: ${item.filename} (${item.srcHash})`);
      } else {
        console.error(
          `OUT OF SYNC [${item.status}]: ${item.filename} (src=${item.srcHash || 'missing'}, dst=${item.dstHash || 'missing'})`
        );
      }
    }
    if (!report.ok) {
      console.error('Run `node scripts/sync-schemas.js` to synchronize eskay/schemas/.');
      process.exit(1);
    }
    console.log('Schema sync check passed.');
  } else {
    const copied = syncSchemas();
    for (const item of copied) {
      console.log(`SYNCED: eskay/schemas/${item.filename} (${item.bytes} bytes, sha256=${item.sha256})`);
    }
    const verify = checkSchemas();
    if (!verify.ok) {
      console.error('Post-sync verification failed.');
      process.exit(1);
    }
  }
}

module.exports = {
  SCHEMA_FILES,
  sha256,
  checkSchemas,
  syncSchemas
};
