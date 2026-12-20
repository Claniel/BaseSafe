import copy
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from basesafe import build as b

FIX = Path(__file__).parent / "fixtures"


def fixture(name):
    return json.loads((FIX / f"{name}.json").read_text())


def no_lists(state):
    for v in (state.get("variants") or {}).values():
        if isinstance(v, list):
            return False
    for part in state.get("multipart") or []:
        if isinstance(part.get("apply"), list):
            return False
    return True


# ------------------------------------------------------------ detection

@pytest.mark.parametrize("name,expected", [
    ("grass_block", True), ("stone", True), ("chorus_plant", True), ("sea_pickle", True), ("oak_planks", False),
])
def test_has_random_on_real_game_files(name, expected):
    assert b.has_random(fixture(name)) is expected


def test_single_item_list_is_not_random():
    assert not b.has_random({"variants": {"": [{"model": "a"}]}})


# ------------------------------------------------------------ the fix

def test_flatten_grass_keeps_every_state_and_uses_the_first_model():
    original = fixture("grass_block")
    fixed = b.flatten(original)
    assert set(fixed["variants"]) == set(original["variants"])
    assert fixed["variants"]["snowy=false"] == {"model": "minecraft:block/grass_block"}
    assert fixed["variants"]["snowy=true"] == original["variants"]["snowy=true"]
    assert no_lists(fixed)


def test_flatten_stone_drops_the_mirrored_models():
    fixed = b.flatten(fixture("stone"))
    assert fixed == {"variants": {"": {"model": "minecraft:block/stone"}}}


def test_flatten_multipart_keeps_conditions():
    original = fixture("chorus_plant")
    fixed = b.flatten(original)
    assert len(fixed["multipart"]) == len(original["multipart"])
    for a, c in zip(original["multipart"], fixed["multipart"]):
        assert a.get("when") == c.get("when")
        assert isinstance(c["apply"], dict)
    assert no_lists(fixed)


def test_flatten_drops_weight_and_does_not_touch_the_input():
    state = {"variants": {"": [{"model": "a", "weight": 3}, {"model": "b"}]}}
    before = copy.deepcopy(state)
    assert b.flatten(state) == {"variants": {"": {"model": "a"}}}
    assert state == before


# ------------------------------------------------------------ formats

@pytest.mark.parametrize("vj,vid,expected", [
    ({"pack_version": 15}, "1.20.1", (15, 0)),
    ({"pack_version": {"resource": 22, "data": 26}}, "1.20.3", (22, 0)),
    ({"pack_version": {"resource_major": 104, "resource_minor": 0}}, "26.4.1", (104, 0)),
    ({}, "1.8.9", (1, 0)),
    ({}, "1.12.2", (3, 0)),
])
def test_resource_format(vj, vid, expected):
    assert b.resource_format(vj, vid) == expected


def test_unknown_format_is_an_error():
    with pytest.raises(ValueError):
        b.resource_format({}, "0.30")


def test_releases_are_oldest_first_and_skip_snapshots():
    manifest = {"versions": [
        {"id": "26.1", "type": "release"}, {"id": "26.1-snapshot-1", "type": "snapshot"},
        {"id": "1.21.11", "type": "release"}, {"id": "1.8.9", "type": "release"}, {"id": "1.8.8", "type": "release"},
    ]}
    assert [v["id"] for v in b.releases(manifest, "1.8.9")] == ["1.8.9", "1.21.11", "26.1"]


# ------------------------------------------------------------ grouping

def data(vid, major, states):
    return {"id": vid, "format": [major, 0], "blockstates": states}


GRASS = {"grass_block": fixture("grass_block")}
MORE = {"grass_block": fixture("grass_block"), "stone": fixture("stone")}


def test_same_files_share_one_overlay_and_gaps_are_covered():
    gs = b.groups([data("1.20.2", 18, GRASS), data("1.20.4", 22, GRASS), data("1.21", 34, MORE), data("26.4.1", 104, MORE)])
    assert [(g["min"], g["max"], g["versions"]) for g in gs] == [(18, 33, ["1.20.2", "1.20.4"]), (34, 104, ["1.21", "26.4.1"])]


def test_newest_release_wins_for_one_format():
    gs = b.groups([data("1.20.5", 32, GRASS), data("1.20.6", 32, MORE)])
    assert len(gs) == 1 and gs[0]["versions"] == ["1.20.5", "1.20.6"]
    assert any(n.endswith("stone.json") for n in gs[0]["files"])


def test_legacy_has_one_pack_per_format():
    gs = b.legacy_groups([data("1.19", 9, GRASS), data("1.19.2", 9, GRASS), data("1.19.3", 12, GRASS)])
    assert [(g["min"], g["max"], g["versions"]) for g in gs] == [(9, 9, ["1.19", "1.19.2"]), (12, 12, ["1.19.3"])]


# ------------------------------------------------------------ pack.mcmeta rules

def test_mcmeta_for_a_range_with_old_formats_has_both_styles():
    gs = b.groups([data("1.20.2", 18, GRASS), data("26.4.1", 104, MORE)])
    meta = b.mcmeta_universal(gs, "x")
    pack = meta["pack"]
    assert pack["pack_format"] == 18 and pack["supported_formats"] == [18, 104]
    assert pack["min_format"] == 18 and pack["max_format"] == 104
    for e, g in zip(meta["overlays"]["entries"], gs):
        assert e["formats"] == [e["min_format"], e["max_format"]] == [g["min"], g["max"]]


def test_mcmeta_for_new_formats_only_has_no_old_fields():
    meta = b.mcmeta_universal(b.groups([data("26.1", 75, GRASS), data("26.4.1", 104, MORE)]), "x")
    assert "pack_format" not in meta["pack"] and "supported_formats" not in meta["pack"]
    assert all("formats" not in e for e in meta["overlays"]["entries"])


# ------------------------------------------------------------ zips

def read_zip(blob):
    z = zipfile.ZipFile(io.BytesIO(blob))
    return {n: z.read(n) for n in z.namelist()}


def test_universal_pack_keeps_the_root_empty_and_is_reproducible():
    gs = b.groups([data("1.20.2", 18, GRASS), data("26.4.1", 104, MORE)])
    one = b.universal_pack(gs, b"PNG", b.DESCRIPTION)
    assert one == b.universal_pack(gs, b"PNG", b.DESCRIPTION)
    files = read_zip(one)
    assert files["pack.png"] == b"PNG"
    assert not any(n.startswith("assets/") for n in files)
    dirs = {e["directory"] for e in json.loads(files["pack.mcmeta"])["overlays"]["entries"]}
    for n in files:
        if n.endswith(".json") and "/blockstates/" in n:
            assert n.split("/")[0] in dirs
            assert no_lists(json.loads(files[n]))


def test_legacy_pack_has_files_at_the_root():
    g = b.legacy_groups([data("1.12.2", 3, GRASS)])[0]
    files = read_zip(b.legacy_pack(g, None, b.LEGACY_DESCRIPTION))
    assert json.loads(files["pack.mcmeta"])["pack"]["pack_format"] == 3
    assert "assets/minecraft/blockstates/grass_block.json" in files


def test_build_from_cache_without_network(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    versions = [("1.12.2", 3, GRASS), ("1.20.2", 18, GRASS), ("26.4.1", 104, MORE)]
    for vid, major, states in versions:
        (cache / f"{vid}.json").write_text(json.dumps(data(vid, major, states)))
    manifest = {"versions": [{"id": v, "type": "release", "url": "unused"} for v, _, _ in reversed(versions)]}
    report = b.build(tmp_path / "out", cache, oldest="1.12.2", manifest=manifest)
    names = [p["file"] for p in report["packs"]]
    assert names == ["BaseSafe-1.20.2-to-26.4.1.zip", "BaseSafe-1.12.2.zip"]
    for p in report["packs"]:
        blob = (tmp_path / "out" / p["file"]).read_bytes()
        assert hashlib.sha1(blob).hexdigest() == p["sha1"]
    assert report["latest"] == "26.4.1"
    assert json.loads((tmp_path / "out" / "packs.json").read_text()) == report


def test_release_notes_list_every_file_and_the_server_setup():
    from basesafe.notes import notes

    report = {
        "latest": "26.4.1",
        "packs": [
            {"file": "BaseSafe-1.20.2-to-26.4.1.zip", "sha1": "a" * 40, "versions": ["1.20.2", "1.21", "26.4.1"], "blocks": 38},
            {"file": "BaseSafe-1.8.9.zip", "sha1": "b" * 40, "versions": ["1.8.9"], "blocks": 9},
        ],
    }
    text = notes(report, "mc-26.4.1")
    assert "| 1.20.2 to 26.4.1 | `BaseSafe-1.20.2-to-26.4.1.zip` |" in text
    assert "| 1.8.9 | `BaseSafe-1.8.9.zip` |" in text
    assert "releases/download/mc-26.4.1/BaseSafe.zip" in text
    assert "resource-pack-sha1=" + "a" * 40 in text
    # The download page reads this hidden list to fill its version menu.
    assert "<!-- versions: 1.20.2,1.21,26.4.1,1.8.9 -->" in text
