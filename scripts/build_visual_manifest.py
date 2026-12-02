#!/usr/bin/env python3
"""Build a complete screenshot manifest and report unexpected duplicates."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "artifacts/product-ui-refinement/final-review")
records = []
by_hash: dict[str, list[str]] = {}
for image in sorted(root.rglob("*.png")):
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    sidecar = image.with_suffix(".json")
    record = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {
        "image": str(image), "route": image.stem, "loading": "unknown"
    }
    record["image"] = str(image.relative_to(root))
    record["sha256"] = digest
    records.append(record)
    by_hash.setdefault(digest, []).append(record["image"])

duplicates = [paths for paths in by_hash.values() if len(paths) > 1]
expected = [paths for paths in duplicates if {Path(p).stem for p in paths} == {"extensions", "extensions_detail"}]
unexpected = [paths for paths in duplicates if paths not in expected]
manifest = {
    "root": str(root),
    "generated_by": "scripts/build_visual_manifest.py",
    "images": records,
    "duplicate_hashes": duplicates,
    "expected_duplicate_hashes": expected,
    "unexpected_duplicate_hashes": unexpected,
    "image_count": len(records),
    "unique_image_count": len(by_hash),
}
(root / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(root / "SHA256SUMS").write_text("".join(f"{digest}  {paths[0]}\n" for digest, paths in sorted(by_hash.items())), encoding="utf-8")
print(json.dumps({"image_count": len(records), "unique_image_count": len(by_hash), "duplicates": duplicates, "unexpected_duplicates": unexpected}, ensure_ascii=False))
