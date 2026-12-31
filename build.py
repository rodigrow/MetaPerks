"""Build a verified UE4.27 PAK and a mod.io ZIP from owned mod sources."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import hud
import mission
import spacerig

VERSION = "1.1.1"
BASE_HASH = "99f192f76d04f8c5fd69d9d846534e19f5710e584c4a4c42939ea1d78d17bddb"
ROOT = Path(__file__).resolve().parent


def generate():
    data = {p.stem: json.loads(p.read_text(encoding="utf-8-sig"))
            for p in sorted((ROOT / "base").glob("*.json"))}
    host = data["InitCave"]
    hud.add_controls(data["WBP_PerkOptions"], data["BP_TeamPerkSettings"], host)
    hud.layout_status(data["WBP_PerkStatus"])
    spacerig.configure(data["InitSpacerig"], host, VERSION)
    mission.host(host)
    mission.guest(data["BP_MetaPerksGuest"])
    return data


def run(*args):
    result = subprocess.run([str(x) for x in args], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=False, timeout=45)
    if result.returncode:
        raise RuntimeError("{} exited {}\n{}".format(
            args[0], result.returncode, result.stderr.decode("utf-8", "replace")[-4000:]))
    return result.stdout


def build(args):
    if hashlib.sha256(args.base.read_bytes()).hexdigest() != BASE_HASH:
        raise ValueError("Expected the original Meta Perks v1.0 PAK")
    data = generate()
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=str(work)) as temp:
        root = Path(temp) / "pack"
        content = root / "FSD/Content/DRGDashTrace"
        content.mkdir(parents=True)
        registry = "FSD/AssetRegistry.bin"
        (root / registry).write_bytes(run(args.repak, "get", args.base, registry))
        for name, source in data.items():
            print("Building", name, flush=True)
            asset = content / (name + ".uasset")
            src = work / (name + ".source.json")
            dst = work / (name + ".check.json")
            src.write_text(json.dumps(source), encoding="utf-8")
            if dst.exists():
                dst.unlink()
            run(args.uassetgui, "fromjson", src, asset)
            run(args.uassetgui, "tojson", asset, dst, "VER_UE4_27")
            converted = json.loads(dst.read_text(encoding="utf-8-sig"))
            verify_roundtrip(name, source, converted)
        pak = Path(temp) / "DRGDashTrace.pak"
        run(args.repak, "pack", "--version", "V11", "-q", root, pak)
        items = run(args.repak, "list", pak).decode().splitlines()
        if len(items) != 13:
            raise ValueError(items)
        for entry in items:
            if run(args.repak, "get", pak, entry) != (root / entry).read_bytes():
                raise ValueError(entry)
        archive = dist / ("Meta-Perks-v" + VERSION + "-modio.zip")
        with ZipFile(str(archive), "w", ZIP_DEFLATED) as out:
            out.write(str(pak), pak.name)
        with ZipFile(str(archive)) as result:
            if result.read(pak.name) != pak.read_bytes():
                raise ValueError("ZIP verification failed")
        pak.replace(dist / pak.name)
        print(archive.name, hashlib.sha256(archive.read_bytes()).hexdigest())


def verify_roundtrip(name, source, converted):
    if source["Imports"] != converted["Imports"] or len(source["Exports"]) != len(converted["Exports"]):
        raise ValueError(name + ": imports/exports mismatch")
    for before, after in zip(source["Exports"], converted["Exports"]):
        for key in ("ObjectName", "ScriptBytecodeSize", "ScriptBytecode", "LoadedProperties", "Data", "FuncMap"):
            if before.get(key) != after.get(key):
                raise ValueError(name + "/" + before["ObjectName"] + "/" + key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for option in ("base", "repak", "uassetgui"):
        parser.add_argument("--" + option, type=Path, required=True)
    build(parser.parse_args())
