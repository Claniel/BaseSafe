"""Release notes for a build: which file is for which version, SHA-1s and the server setup."""
import json
import sys
from pathlib import Path


def notes(report: dict, tag: str) -> str:
    latest = report["latest"]
    universal = report["packs"][0]
    lines = [
        f"BaseSafe for Minecraft Java Edition, built from Mojang's own files up to **{latest}**.",
        "",
        "**Players:** download the zip for your version, put it in your `resourcepacks` folder (don't unzip it) and move it to the top of the list.",
        "",
        "| Minecraft | File | SHA-1 |",
        "|---|---|---|",
    ]
    for p in report["packs"]:
        v = p["versions"]
        span = v[0] if len(v) == 1 else f"{v[0]} to {v[-1]}"
        lines.append(f"| {span} | `{p['file']}` | `{p['sha1']}` |")
    lines.append(f"| {universal['versions'][0]} to {universal['versions'][-1]} | `BaseSafe.zip` (same as the first one) | `{universal['sha1']}` |")
    lines += [
        "",
        "**Servers:** send it to every player in `server.properties`:",
        "",
        "```properties",
        f"resource-pack=https://github.com/Claniel/BaseSafe/releases/download/{tag}/BaseSafe.zip",
        f"resource-pack-sha1={universal['sha1']}",
        'resource-pack-prompt="This server hides your base from screenshots"',
        "require-resource-pack=false",
        "```",
        "",
        "For servers older than 1.20.2 use the zip for your version and its SHA-1 instead.",
        "",
        "<!-- versions: " + ",".join(v for p in report["packs"] for v in p["versions"]) + " -->",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    report = json.loads(Path(sys.argv[1]).read_text())
    sys.stdout.write(notes(report, sys.argv[2]))
