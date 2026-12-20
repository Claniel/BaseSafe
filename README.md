<div align="center">

<img src="pack/pack.png" width="96" alt="BaseSafe icon">

# BaseSafe

**Stream, record and post screenshots without leaking where your base is.**

A tiny resource pack for Minecraft Java Edition that stops block textures from giving away your coordinates.
Works with any texture pack, needs no mods, and is rebuilt automatically for every new Minecraft version.

[![Tests](https://github.com/Claniel/BaseSafe/actions/workflows/ci.yml/badge.svg)](https://github.com/Claniel/BaseSafe/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/Claniel/BaseSafe?label=download&color=3dffa2)](https://github.com/Claniel/BaseSafe/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-3dffa2)](LICENSE)
[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/Claniel)

### [⬇️ Download for your version](https://claniel.github.io/BaseSafe/)

</div>

<img src="docs/arrows.png" alt="The same patch of grass, sand and stone in Minecraft. Left, vanilla: arrows drawn on each block point in different directions. Right, with BaseSafe: every arrow points the same way.">

<sub>Real screenshots from the automated in-game test. The arrows are a test texture so you can see each block's rotation; with normal textures the pack looks just like vanilla.</sub>

With your normal textures nothing looks different, the blocks simply stop turning:

<img src="docs/normal-textures.png" alt="Stone, sand and grass with normal textures, vanilla on the left and BaseSafe on the right. They look the same.">

## Why streamers need this

Minecraft turns grass, sand, stone, dirt, deepslate, netherrack, bedrock and a few more blocks by a "random" angle. That angle is not random at all: it is calculated from the block's exact coordinates. Each patch of ground has a pattern that exists in only one place in the world.

So a single screenshot, a clip or one frame of your stream can be enough. People compare the rotations they see with the formula and get your X, Y and Z, no F3 needed. Bases on anarchy servers and SMPs have been found exactly like this.

BaseSafe makes every one of those blocks face the same way, everywhere. There is no pattern left to read.

## What you get

- 🛡️ **38 blocks fixed**: grass blocks, dirt, podzol, mycelium, rooted dirt, dirt path, sand, red sand, all 16 concrete powders, stone, deepslate, infested stone and deepslate, netherrack, bedrock, sculk, lily pads, sea pickles, turtle eggs, chorus plants, bamboo, fire and soul fire.
- 🎨 **Works with any texture pack.** BaseSafe only changes which rotation is used, never the textures themselves.
- 🧩 **No mods.** It is a normal resource pack, so it works on any launcher or client that loads resource packs.
- 🔄 **Always up to date.** A bot checks for new Minecraft releases every day and builds the pack straight from Mojang's own game files.
- 🖥️ **Server ready.** Servers can send it to every player automatically.
- 📦 **About 25 KB.** No performance cost at all.

## Install

1. Get the zip for your version from the [download page](https://claniel.github.io/BaseSafe/) or the [latest release](https://github.com/Claniel/BaseSafe/releases/latest).
2. In Minecraft open **Options > Resource Packs > Open Pack Folder** and drop the zip in. Do not unzip it.
3. Click the arrow on BaseSafe to move it to the right side, and put it **at the top** of the list.
4. Click **Done**. That's it.

| Your Minecraft version | File |
|---|---|
| 1.20.2 to the newest | `BaseSafe-1.20.2-to-<newest>.zip` (also as `BaseSafe.zip`) |
| 1.8.9 to 1.20.1 | the zip with your version in its name, for example `BaseSafe-1.16.2-1.16.5.zip` |

## For server owners

Send BaseSafe to every player who joins. In `server.properties`:

```properties
resource-pack=https://github.com/Claniel/BaseSafe/releases/download/mc-26.4.1/BaseSafe.zip
resource-pack-sha1=<sha1 from the release notes>
resource-pack-prompt="This server hides your base from screenshots"
require-resource-pack=false
```

Use the release that matches your server version, and copy its SHA-1 from the release notes. The prompt is a JSON text, so keep the quotes. `server.properties` only takes one pack: if your server already has one, add the BaseSafe files to it or send both with a plugin (Minecraft 1.20.3 and newer accept several server packs).

## What it does not hide

Be honest with yourself about the rest of the screen:

- **Plant offsets.** Flowers, short grass, ferns, bamboo, pointed dripstone and a few others are shifted a little by their position. That is in the game code, and no resource pack can change it. Keep them out of shot, or on Fabric add [NoTextureRotations](https://modrinth.com/mod/notexturerotations), which also removes offsets.
- **F3 and coordinates** in chat, maps, minimaps, death messages or server plugins.
- **The world itself.** If people know the seed, the shape of the bedrock floor, ores, structures and terrain can still be matched.
- **Another pack that adds its own random variants** for these blocks. Put BaseSafe above it.

## How it is made and tested

- [`basesafe/build.py`](basesafe/build.py) downloads the official client of every release from 1.8.9 on, checks it against Mojang's SHA-1, finds every blockstate that picks a random model, and writes a copy that always uses the first one. Nothing is hand written, so a new version can't be missed.
- One zip covers 1.20.2 to the newest version with overlays, so each version gets exactly its own files. Older versions get one zip per pack format.
- **Unit tests** check the conversion, the pack format rules and that builds are reproducible.
- **In-game tests** start the real Minecraft client on 1.21.4 and 26.4.1 ([Fabric client game tests](gametest)). They confirm vanilla grass, sand and stone change with position, then load BaseSafe and check all 648 block states use one model at 256 different positions. Then they start a real server that sends the pack through a redirect like a GitHub link, join it, accept the prompt and check again. The screenshots above come from this test.

To build it yourself: `python3 -m basesafe.build` (Python 3.10+, no other dependencies). The packs land in `dist/`.

## License

MIT for the code in this repository. The blockstate files in the packs are generated from Minecraft's own files. NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.

If BaseSafe kept your base safe, a ⭐ helps other players find it. 💖 [Sponsoring](https://github.com/sponsors/Claniel) keeps it free.
