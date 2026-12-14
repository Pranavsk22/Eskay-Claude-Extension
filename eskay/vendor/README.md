# Bundled Browser Runtime Dependencies (`eskay/vendor/`)

> **Owner:** Hitesh (`ESK-014`).

This directory stores **local, offline-bundled** runtime binaries required by Manifest V3 extension pages (`NFR-SEC-1`, `NFR-REL-1`):
- `ort/` — `onnxruntime-web` JS bundle (`ort.min.js`) and local WebAssembly binaries (`ort-wasm*.wasm`).

**Strict Policy:** Do not load scripts or `.wasm` binaries from remote CDNs (`cdn.jsdelivr.net`, `unpkg.com`, `huggingface.co`). Everything needed for default on-device inference must load from local extension resources under `'wasm-unsafe-eval'` CSP.
