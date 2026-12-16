#!/usr/bin/env python3
"""Report the ML/export toolchain and Apple Silicon accelerator availability."""

from __future__ import annotations

import argparse
import importlib
from importlib.metadata import version
import json
import platform
import sys

MODULES = {
    "torch": "torch",
    "transformers": "transformers",
    "datasets": "datasets",
    "onnx": "onnx",
    "onnxruntime": "onnxruntime",
    "optimum": "optimum",
    "anthropic": "anthropic",
}


def inspect_environment() -> dict[str, object]:
    packages: dict[str, dict[str, str]] = {}
    missing: list[str] = []
    for package, module_name in MODULES.items():
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            missing.append(package)
            packages[package] = {"status": "missing", "error": str(exc)}
        else:
            packages[package] = {
                "status": "ok",
                "version": version(package),
            }

    mps_available = False
    cuda_available = False
    if "torch" not in missing:
        import torch

        mps_available = bool(torch.backends.mps.is_available())
        cuda_available = bool(torch.cuda.is_available())
    device = "mps" if mps_available else "cuda" if cuda_available else "cpu"
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": packages,
        "missing_packages": missing,
        "mps_available": mps_available,
        "cuda_available": cuda_available,
        "selected_device": device,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-mps", action="store_true", help="Exit non-zero unless PyTorch MPS is available")
    args = parser.parse_args()
    result = inspect_environment()
    print(json.dumps(result, indent=2))
    if result["missing_packages"]:
        return 1
    if args.require_mps and result["mps_available"] is not True:
        print("ERROR: Apple Silicon MPS is required but unavailable.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
