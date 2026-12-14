# Eskay v3 On-Device Model Assets (`eskay/model/`)

> **Producer:** Sandosh (`ESK-010`) | **Consumer:** Hitesh (`ESK-014`–`ESK-015`).

This directory holds the quantized ONNX model weights, tokenizer configuration, and `model_manifest.json` bundled with the extension for offline execution via `onnxruntime-web`.

- Use `model_manifest.example.json` as the template conforming to [`Docs/INFERENCE_CONTRACT.md`](../../Docs/INFERENCE_CONTRACT.md).
- Keep unquantized PyTorch training checkpoints out of this directory (commit only production-ready quantized ONNX assets).
- If any `.onnx` file exceeds 50 MB, configure Git LFS (`*.onnx` in `.gitattributes`) or commit a verified fetch script + SHA-256 checksums before merging `ESK-010`.
- When `model_manifest.json` is not yet present (during early UI development prior to `ESK-010`), `mockInferenceAdapter.js` runs cleanly and `validateManifest()` reports `MODEL_MANIFEST_MISSING`.
