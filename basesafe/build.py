"""Build the BaseSafe resource packs straight from Mojang's own game files.

Minecraft picks a random rotation (or mirrored model) for some blocks, and the
"random" choice is seeded by the block's coordinates. Anyone who can see enough
of those blocks in a screenshot or a stream can work out where it was taken.

This script downloads the official client jar for each release, finds every
blockstate that has a list of random variants and writes a copy that always uses
the first one. Nothing else changes, so it works on top of any texture pack.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
BLOCKSTATES = "assets/minecraft/blockstates/"
OVERLAYS_SINCE = 18          # resource pack format of 1.20.2, the first with overlays
NEW_FORMAT_SINCE = 65        # 1.21.9 switched pack.mcmeta to min_format / max_format
OLDEST = "1.8.9"
# Versions whose version.json does not say its resource pack format.
KNOWN_FORMATS = {
    "1.8": 1, "1.8.1": 1, "1.8.2": 1, "1.8.3": 1, "1.8.4": 1, "1.8.5": 1, "1.8.6": 1, "1.8.7": 1, "1.8.8": 1, "1.8.9": 1,
    "1.9": 2, "1.9.1": 2, "1.9.2": 2, "1.9.3": 2, "1.9.4": 2, "1.10": 2, "1.10.1": 2, "1.10.2": 2,
    "1.11": 3, "1.11.1": 3, "1.11.2": 3, "1.12": 3, "1.12.1": 3, "1.12.2": 3,
    "1.13": 4, "1.13.1": 4, "1.13.2": 4, "1.14": 4, "1.14.1": 4, "1.14.2": 4, "1.14.3": 4, "1.14.4": 4,
    "1.15": 5, "1.15.1": 5, "1.15.2": 5, "1.16": 5, "1.16.1": 5,
}
UA = {"User-Agent": "BaseSafe-builder (https://github.com/Claniel/BaseSafe)"}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


# ---------------------------------------------------------------- game files

def releases(manifest: dict, oldest: str = OLDEST) -> list[dict]:
    """Release versions from `oldest` to the newest, oldest first."""
    rel = [v for v in manifest["versions"] if v["type"] == "release"]
    ids = [v["id"] for v in rel]
    return rel[: ids.index(oldest) + 1][::-1]


def resource_format(version_json: dict, version_id: str) -> tuple[int, int]:
    pv = version_json.get("pack_version")
    if isinstance(pv, int):
        return pv, 0
    if isinstance(pv, dict):
        if "resource_major" in pv:
            return int(pv["resource_major"]), int(pv.get("resource_minor", 0))
        if "resource" in pv:
            return int(pv["resource"]), 0
    if version_id in KNOWN_FORMATS:
        return KNOWN_FORMATS[version_id], 0
    raise ValueError(f"{version_id}: unknown resource pack format")


def has_random(state: dict) -> bool:
    for value in (state.get("variants") or {}).values():
        if isinstance(value, list) and len(value) > 1:
            return True
    for part in state.get("multipart") or []:
        if isinstance(part.get("apply"), list) and len(part["apply"]) > 1:
            return True
    return False


def extract(jar: bytes, version_id: str) -> dict:
    """The resource pack format and every blockstate with random variants."""
    z = zipfile.ZipFile(io.BytesIO(jar))
    names = set(z.namelist())
    vj = json.loads(z.read("version.json")) if "version.json" in names else {}
    states = {}
    for n in sorted(names):
        if n.startswith(BLOCKSTATES) and n.endswith(".json"):
            state = json.loads(z.read(n))
            if has_random(state):
                states[n[len(BLOCKSTATES):-5]] = state
    major, minor = resource_format(vj, version_id)
    return {"id": version_id, "format": [major, minor], "blockstates": states}


def load_version(v: dict, cache: Path) -> dict:
    """Extracted data for one release, cached as small JSON (the jar is not kept)."""
    out = cache / f"{v['id']}.json"
    if out.exists():
        return json.loads(out.read_text())
    meta = json.loads(_get(v["url"]))
    client = meta["downloads"]["client"]
    log(f"  downloading {v['id']} ({client['size'] // 1_000_000} MB)")
    jar = _get(client["url"])
    if hashlib.sha1(jar).hexdigest() != client["sha1"]:
        raise RuntimeError(f"{v['id']}: client jar checksum mismatch")
    data = extract(jar, v["id"])
    cache.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, sort_keys=True))
    return data


# ---------------------------------------------------------------- the fix

def _first(entry):
    if isinstance(entry, list):
        chosen = dict(entry[0])
        chosen.pop("weight", None)
        return chosen
    return entry


def flatten(state: dict) -> dict:
    """Same blockstate, but every random list becomes its first entry."""
    out = copy.deepcopy(state)
    if "variants" in out:
        out["variants"] = {k: _first(v) for k, v in out["variants"].items()}
    if "multipart" in out:
        for part in out["multipart"]:
            if "apply" in part:
                part["apply"] = _first(part["apply"])
    return out


def fixed_files(data: dict) -> dict[str, bytes]:
    return {
        f"{BLOCKSTATES}{name}.json": (json.dumps(flatten(state), indent=1, sort_keys=True) + "\n").encode()
        for name, state in sorted(data["blockstates"].items())
    }


# ---------------------------------------------------------------- packaging

def groups(versions: list[dict]) -> list[dict]:
    """Merge releases that need exactly the same files into one format range.

    Each group is {"min": major, "max": major, "versions": [...], "files": {...}}.
    For one pack format the newest release wins (snapshots can't be downloaded).
    """
    by_format: dict[int, dict] = {}
    for d in versions:
        by_format[d["format"][0]] = {**d, "all": by_format.get(d["format"][0], {}).get("all", []) + [d["id"]]}
    out: list[dict] = []
    for major in sorted(by_format):
        d = by_format[major]
        files = fixed_files(d)
        if out and out[-1]["files"] == files:
            out[-1]["max"] = major
            out[-1]["versions"] += d["all"]
        else:
            out.append({"min": major, "max": major, "versions": list(d["all"]), "files": files})
    # Close the gaps so snapshot formats in between are covered by the older group.
    for a, b in zip(out, out[1:]):
        a["max"] = b["min"] - 1
    return out


def legacy_groups(versions: list[dict]) -> list[dict]:
    """Before 1.20.2 a pack declares exactly one format, so one pack per format."""
    by_format: dict[int, list[dict]] = {}
    for d in versions:
        by_format.setdefault(d["format"][0], []).append(d)
    return [{"min": f, "max": f, "versions": [d["id"] for d in ds], "files": fixed_files(ds[-1])}
            for f, ds in sorted(by_format.items())]


def version_label(group: dict) -> str:
    v = group["versions"]
    return v[0] if len(v) == 1 else f"{v[0]}-{v[-1]}"


def mcmeta_universal(gs: list[dict], description) -> dict:
    lo, hi = gs[0]["min"], gs[-1]["max"]
    pack: dict = {"description": description, "min_format": lo, "max_format": hi}
    if lo < NEW_FORMAT_SINCE:
        pack["pack_format"] = lo
        pack["supported_formats"] = [lo, hi]
    entries = []
    for g in gs:
        e = {"directory": overlay_dir(g), "min_format": g["min"], "max_format": g["max"]}
        if lo < NEW_FORMAT_SINCE:
            e["formats"] = [g["min"], g["max"]]
        entries.append(e)
    return {"pack": pack, "overlays": {"entries": entries}}


def overlay_dir(group: dict) -> str:
    return "mc_" + version_label(group).replace("-", "_to_")


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))  # same input, same zip
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, files[name])
    return buf.getvalue()


def universal_pack(gs: list[dict], icon: bytes | None, description) -> bytes:
    """One pack for 1.20.2 and newer. Every version range lives in its own overlay
    and the root has no blockstates, so an unknown future version is left alone."""
    files: dict[str, bytes] = {"pack.mcmeta": (json.dumps(mcmeta_universal(gs, description), indent=2) + "\n").encode()}
    if icon:
        files["pack.png"] = icon
    for g in gs:
        for name, data in g["files"].items():
            files[f"{overlay_dir(g)}/{name}"] = data
    return _zip(files)


def legacy_pack(group: dict, icon: bytes | None, description) -> bytes:
    """One pack per old pack format (before overlays existed)."""
    meta = {"pack": {"pack_format": group["min"], "description": description}}
    files = {"pack.mcmeta": (json.dumps(meta, indent=2) + "\n").encode(), **group["files"]}
    if icon:
        files["pack.png"] = icon
    return _zip(files)


DESCRIPTION = [{"text": "BaseSafe", "color": "green", "bold": True},
               {"text": " no block rotations\n", "color": "white"},
               {"text": "Screenshots don't leak your coords", "color": "gray"}]
LEGACY_DESCRIPTION = "\u00a7a\u00a7lBaseSafe\u00a7r no block rotations\n\u00a77Screenshots don't leak your coords"


def build(out: Path, cache: Path, oldest: str = OLDEST, icon_path: Path | None = None, manifest: dict | None = None) -> dict:
    vs = releases(manifest if manifest is not None else json.loads(_get(MANIFEST)), oldest)
    log(f"{len(vs)} releases, {vs[0]['id']} to {vs[-1]['id']}")
    data = [load_version(v, cache) for v in vs]
    icon = icon_path.read_bytes() if icon_path and icon_path.exists() else None
    out.mkdir(parents=True, exist_ok=True)

    new = [d for d in data if d["format"][0] >= OVERLAYS_SINCE]
    old = [d for d in data if d["format"][0] < OVERLAYS_SINCE]
    report = {"latest": vs[-1]["id"], "packs": []}

    gs = groups(new)
    name = f"BaseSafe-{gs[0]['versions'][0]}-to-{gs[-1]['versions'][-1]}.zip"
    blob = universal_pack(gs, icon, DESCRIPTION)
    (out / name).write_bytes(blob)
    report["packs"].append({"file": name, "sha1": hashlib.sha1(blob).hexdigest(), "versions": [v for g in gs for v in g["versions"]],
                            "blocks": sorted({n.rsplit("/", 1)[-1][:-5] for g in gs for n in g["files"]})})

    for g in legacy_groups(old):
        if not g["files"]:
            continue
        name = f"BaseSafe-{version_label(g)}.zip"
        blob = legacy_pack(g, icon, LEGACY_DESCRIPTION)
        (out / name).write_bytes(blob)
        report["packs"].append({"file": name, "sha1": hashlib.sha1(blob).hexdigest(), "versions": g["versions"],
                                "blocks": sorted(n.rsplit("/", 1)[-1][:-5] for n in g["files"])})
    (out / "packs.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the BaseSafe resource packs from Mojang's game files.")
    ap.add_argument("-o", "--out", default="dist", help="where to write the packs (default: dist)")
    ap.add_argument("--cache", default=os.environ.get("BASESAFE_CACHE", ".cache/versions"), help="extracted game data cache")
    ap.add_argument("--oldest", default=OLDEST, help=f"oldest release to support (default: {OLDEST})")
    ap.add_argument("--icon", default=str(Path(__file__).resolve().parent.parent / "pack" / "pack.png"))
    a = ap.parse_args(argv)
    report = build(Path(a.out), Path(a.cache), a.oldest, Path(a.icon))
    for p in report["packs"]:
        print(f"{p['file']}: {len(p['blocks'])} blocks, {p['versions'][0]} to {p['versions'][-1]}")


if __name__ == "__main__":
    main()
