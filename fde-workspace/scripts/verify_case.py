#!/usr/bin/env python3
"""Read-only verification of local fde.case.v1 manifests, using Python 3.9+."""
import argparse
import hashlib
import json
import re
from pathlib import Path


def local(root, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:
        raise ValueError(f"Invalid relative path {name!r}")
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Not a file inside the library: {name!r}")
    return path


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def text_fields(row, fields):
    for field in fields:
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f"Expected non-empty text for {field}")


def verify(root, manifest):
    manifest = manifest.resolve(strict=True)
    if not manifest.is_relative_to(root) or not manifest.is_file():
        raise ValueError("Manifest must be inside the library")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    items = data.get("files") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items or data.get("schema") != "fde.case.v1":
        raise ValueError("Expected fde.case.v1 with a non-empty files list")
    text_fields(data, ("case_id", "date", "version"))
    seen = {}
    for row in items:
        if not isinstance(row, dict):
            raise ValueError("Each file entry must be an object")
        text_fields(row, ("path", "role", "use", "sha256"))
        if type(row.get("bytes")) is not int or row["bytes"] < 0:
            raise ValueError("Expected a non-negative integer for bytes")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", row["sha256"]):
            raise ValueError("Expected a 64-digit SHA-256 hex string")
        file = local(root, row.get("path"))
        if "link" in row and local(root, row["link"]) != file:
            raise ValueError(f"Wrong case link for {file.name}")
        if file not in seen:
            seen[file] = (file.stat().st_size, digest(file))
        if seen[file] != (row["bytes"], row["sha256"].lower()):
            raise ValueError(f"Content mismatch: {file.name}")
    print(f"{data['case_id']}  OK  files only: {len(items)} entries, {len(seen)} distinct paths")
    if "external" in data or "source_note" in data:
        print("Source notes and external dependencies have not been checked.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        base = args.root.resolve(strict=True)
        for path in args.manifest:
            verify(base, path)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Not verified: {exc}\n")
