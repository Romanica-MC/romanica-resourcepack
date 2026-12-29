# Pack inventory — `resourcepack.zip`

Snapshot of the current tree's BASE pack (`resourcepack.zip`). Every number below
was produced by a command shown in this document; rerun those commands after any
rebuild. This is a snapshot, not a permanent identity — the zip's bytes and hash
change on every rebuild (zlib output varies across Python builds), so its
identity is always taken from `python scripts/release_manifest.py resourcepack.zip`,
never from a value written here.

Override-vs-pack-only split (925 files override vanilla 26.4 paths; 592 files are
pack-only) is **quoted** from `docs/resourcepack-26.4-prep.md` (computed at the
1,519-entry snapshot) and is **not** recomputed here — it requires the vanilla
26.4 client jar.

## Snapshot identity (regenerate; not permanent)

Captured at commit `b127952` (2026-12-29). Run to refresh:

```sh
python scripts/release_manifest.py resourcepack.zip
```

```
file: resourcepack.zip
entries: 1523
zip bytes: 45985999
unpacked bytes: 53343462
sha1: 2af8ca9d441df570b20a5305d1cd84cd53be852a
sha256: 8214aacbd8da01d42cc20ff0d2ec2f553b43c2de25439011e0ddbb78ceb3f6ca
```

## Entry counts by top-level area

`assets/minecraft/` areas (file entries only; directory entries are not counted):

| Area | Entries |
|---|---:|
| `textures/` (total) | 1442 |
| `items/` | 45 |
| `sounds/` | 19 |
| `models/` | 4 |
| `equipment/` | 6 |
| `blockstates/` | 3 |
| `atlases/` | 2 |
| root `pack.mcmeta` | 1 |
| root `pack.png` | 1 |
| **Total** | **1523** |

`assets/minecraft/textures/<subdir>` breakdown:

| Subdir | Entries |
|---|---:|
| `block` | 842 |
| `item` | 253 |
| `entity` | 146 |
| `gui` | 123 |
| `painting` | 51 |
| `misc` | 12 |
| `environment` | 6 |
| `font` | 2 |
| `particle` | 2 |
| `colormap` | 2 |
| `map` | 2 |
| `models` | 1 |
| **Total** | **1442** |

`.mcmeta` companions: 357 `*.png.mcmeta` files plus the root `pack.mcmeta` = 358
`.mcmeta` entries total. `models/` above holds JSON model definitions (4
`block/*.json`); the single `textures/models/armor/horse_armor_netherite.png`
is counted under `textures/models`.

## Entry counts by extension

| Extension | Entries |
|---|---:|
| `png` | 1086 |
| `mcmeta` | 358 |
| `json` | 60 |
| `ogg` | 19 |
| **Total** | **1523** |

## 20 largest entries (by unpacked size)

| # | Unpacked bytes | Compressed bytes | Entry |
|---:|---:|---:|---|
| 1 | 4198757 | 688031 | `assets/minecraft/textures/gui/container/hopper.png` |
| 2 | 4198757 | 936953 | `assets/minecraft/textures/gui/container/horse.png` |
| 3 | 1796508 | 1796294 | `assets/minecraft/textures/gui/title/background/panorama_5.png` |
| 4 | 1630240 | 1630740 | `assets/minecraft/textures/gui/title/background/panorama_2.png` |
| 5 | 1612186 | 1612681 | `assets/minecraft/textures/gui/title/background/panorama_0.png` |
| 6 | 1575669 | 1576149 | `assets/minecraft/textures/gui/title/background/panorama_1.png` |
| 7 | 1565316 | 1565796 | `assets/minecraft/textures/gui/title/background/panorama_3.png` |
| 8 | 1361158 | 1361573 | `assets/minecraft/textures/gui/title/background/panorama_4.png` |
| 9 | 1308338 | 1287459 | `assets/minecraft/textures/block/lava_flow.png` |
| 10 | 1199376 | 1198579 | `assets/minecraft/textures/gui/container/beacon.png` |
| 11 | 897904 | 891243 | `assets/minecraft/textures/gui/container/creative_inventory/tab_items.png` |
| 12 | 896091 | 889521 | `assets/minecraft/textures/gui/container/creative_inventory/tab_item_search.png` |
| 13 | 852749 | 850498 | `assets/minecraft/textures/gui/container/anvil.png` |
| 14 | 847123 | 834868 | `assets/minecraft/textures/block/water_flow.png` |
| 15 | 826465 | 826720 | `assets/minecraft/textures/gui/title/mojang.png` |
| 16 | 681865 | 679869 | `assets/minecraft/textures/gui/container/villager.png` |
| 17 | 681559 | 679085 | `assets/minecraft/textures/gui/container/creative_inventory/tab_inventory.png` |
| 18 | 642783 | 642983 | `assets/minecraft/textures/block/portal.png` |
| 19 | 618025 | 608063 | `assets/minecraft/textures/block/soul_sand.png` |
| 20 | 594184 | 590753 | `assets/minecraft/textures/gui/book.png` |

## Duplicate-content PNG groups

42 groups of 2+ PNG entries with byte-identical content, covering 167 entries
(42 originals + 125 extra copies):

- Redundant beyond one copy per group: **1,058,024 compressed bytes**
  (matches `python scripts/validate_packs.py .`:
  `duplicate PNGs: 42 groups, 125 extra files, 1,058,024 compressed bytes wasted beyond one copy per group`).
- All copies in those groups: 1,499,495 compressed bytes / 1,552,086 unpacked bytes.

These duplicates are retained intentionally (each path is a distinct resource the
client loads by name); see `docs/asset-diet-audit.md`.

## How to regenerate

Nothing is written outside the terminal; all commands only read `resourcepack.zip`.

Zip identity (also the canonical "is this the same zip?" check):

```sh
python scripts/release_manifest.py resourcepack.zip
```

Full validation (parses every JSON/mcmeta, checks PNGs/OGGs, prints the size
budget including the duplicate-PNG report above):

```sh
python scripts/validate_packs.py .
```

Inventory counts (stdlib only):

```sh
python - <<'PY'
import zipfile
from collections import Counter
z = zipfile.ZipFile("resourcepack.zip")
names = [i.filename for i in z.infolist() if not i.is_dir()]
print("total entries:", len(names))
print("by extension:", dict(sorted(Counter(
    n.rsplit(".", 1)[-1].lower() if "." in n else "(none)" for n in names).items())))
areas = Counter()
for n in names:
    if n.startswith("assets/minecraft/"):
        areas[n[len("assets/minecraft/"):].split("/")[0]] += 1
    else:
        areas["(root)"] += 1
print("by top-level area:", dict(sorted(areas.items())))
subs = Counter()
for n in names:
    if n.startswith("assets/minecraft/textures/"):
        subs[n[len("assets/minecraft/textures/"):].split("/")[0]] += 1
print("texture subdirs:", dict(sorted(subs.items())))
PY
```

20 largest entries:

```sh
python - <<'PY'
import zipfile
z = zipfile.ZipFile("resourcepack.zip")
for i in sorted((x for x in z.infolist() if not x.is_dir()),
                key=lambda x: (-x.file_size, x.filename))[:20]:
    print(f"{i.file_size:8}  {i.compress_size:8}  {i.filename}")
PY
```

Duplicate-content PNG groups:

```sh
python - <<'PY'
import zipfile, hashlib
from collections import defaultdict
z = zipfile.ZipFile("resourcepack.zip")
pngs = [(i.filename, i.compress_size, i.file_size,
         hashlib.sha256(z.read(i)).hexdigest())
        for i in z.infolist()
        if not i.is_dir() and i.filename.lower().endswith(".png")]
groups = defaultdict(list)
for row in pngs:
    groups[row[3]].append(row)
dup = [v for v in groups.values() if len(v) > 1]
print("groups:", len(dup))
print("entries in groups:", sum(map(len, dup)))
print("redundant beyond one copy (compressed):",
      sum(sum(r[1] for r in v) - min(r[1] for r in v) for v in dup))
print("all copies (compressed / unpacked):",
      sum(r[1] for v in dup for r in v),
      sum(r[2] for v in dup for r in v))
PY
```
