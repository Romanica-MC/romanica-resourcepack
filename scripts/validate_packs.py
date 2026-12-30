#!/usr/bin/env python3
"""Validate every resource pack in the repo.

    python scripts/validate_packs.py [root]

Checks, for loose files in the tree and for every entry inside every *.zip:
  - each .json / .mcmeta parses as JSON
  - each .png is structurally well-formed: PNG signature, a chunk walk whose
    lengths stay within the data and whose CRCs match, an IHDR first chunk
    with non-zero width/height and legal bit-depth/color-type/compression/
    filter/interlace fields, at least one IDAT whose concatenated payload
    inflates as a zlib stream to exactly the raw length the IHDR geometry
    (dimensions, bit depth, color type, interlace passes) requires with
    every scanline filter byte (including each Adam7 pass) in 0 to 4
    (issue #103), an
    IEND with no trailing data, and chunk semantics (issue #58): no unknown
    critical chunks, PLTE at most once before IDAT with a length that is a
    multiple of 3 (required for color type 3, forbidden for color types
    0/4), and tRNS at most once before IDAT and forbidden for the alpha
    color types 4 and 6, and ancillary singletons (issue #73: gAMA, cHRM,
    iCCP, sBIT, sRGB, bKGD, hIST, pHYs and tIME at most once each, bKGD
    after PLTE when PLTE is present and before IDAT, hIST after PLTE and
    before IDAT), with spec payload shapes (issue #74: gAMA 4 bytes, sRGB
    1 byte with intent 0-3, cHRM 32 bytes, pHYs 9 bytes with unit 0/1,
    tIME 7 bytes with month 1-12, day 1-31, hour 0-23, minute 0-59 and
    second 0-60 (issue #111; year and calendar validity out of scope),
    bKGD length by color type with sample values
    0..(2^bitdepth)-1 (color types 0/2/4/6) and a palette index
    within the PLTE entries (color type 3, issue #115), sBIT length
    by channel count, hIST 2 bytes per PLTE entry, iCCP NUL-terminated
    name plus a zero compression byte and a profile that inflates as
    zlib); chunk ordering (issue #64): the IDAT chunks must be
    consecutive, with no other chunk between them
  - each .ogg is structurally well-formed: a page walk (OggS capture pattern
    per page, version byte 0, segment-table lengths within the data, per-page
    CRC-32 with the Ogg polynomial 0x04c11db7, no truncation or trailing data)
    and stream-semantically a Vorbis stream (issues #51, #63): the first three
    packets (reassembled across continuation pages) are the Vorbis header
    packets (>=30-byte identification header 0x01 + "vorbis", comment header
    0x03 + "vorbis", setup header 0x05 + "vorbis" at least 8 bytes, so the
    vorbis_codebook_count byte at offset 7 is present, issue #89), and a stream
    ending before the third packet completes is truncated; the identification
    header's
    fixed-offset fields are valid (issue #70: version uint32 LE at offset 7
    is 0, channels at offset 11 and sample rate uint32 LE at offset 12 are
    at least 1, blocksize byte at offset 28 has both exponents in 6..13
    with blocksize_0 <= blocksize_1 per issue #99, framing bit at offset
    29 has its LSB set); the comment
    header's length-prefixed fields are in bounds and its framing byte
    has its LSB set (issue #82: vendor and per-comment lengths and the
    comment count must fit the packet, the framing byte must be present
    with its low bit set; trailing bytes after the framing byte are
    tolerated, as libvorbis accepts them); BOS only on the
    first page,
    sequence numbers starting at 0 and incrementing by one, a constant serial
    per stream, and the continued-packet flag agreeing with whether the
    previous page ended mid-packet (last segment 255)
  - each zip entry uses STORED or DEFLATED compression (the only methods the
    Java client reads) and reads back cleanly — corrupt, truncated, bad-CRC,
    or unsupported-method entries are named ERRORs, never a crash, and the
    remaining entries/zips are still checked; an entry name stored more than
    once is an ERROR, since which copy the client loads is loader-dependent
    (issue #27)
  - each zip has pack.mcmeta at its root, and that pack.mcmeta is semantically
    sane (min/max/supported format majors consistent, not min > max, no
    over-promising ceiling past the known format) per the Minecraft Wiki
    "pack.mcmeta" spec: min_format/max_format are Int or Int Array (scalar
    min = [major, 0]; scalar/[major] max = any minor), supported_formats is
    Int, Int Array or {min_inclusive, max_inclusive} matching the min/max
    majors, and the deprecated pack_format/supported_formats fields are
    required when the pack supports old resource formats (< 65) and
    supported_formats must be absent when it does not. ``description``
    is a required text component (String, JSON Array, or JSON Object).
    The overlays
    section (root ``overlays.entries`` per the wiki; validated in any
    placement) is an array of overlay objects, each requiring a string
    ``directory`` that exists in the pack and a ``min_format`` <=
    ``max_format`` range in the same shapes (legacy ``formats`` accepted
    in place of the range).
    The features section (``enabled`` array of feature flag identifiers),
    filter section (mandatory ``block`` array of pattern objects with
    optional string ``namespace``/``path`` regexes) and language section
    (language code -> object with string ``name``/``region`` and optional
    boolean ``bidirectional``) are type-shape checked too; regex validity
    (Java regex semantics), lang-file existence and unknown keys inside
    them are out of scope.
    https://minecraft.wiki/w/Pack.mcmeta
  - sounds.json sits at assets/<namespace>/sounds.json (not the ignored
    assets/<namespace>/sounds/sounds.json) and every file it references
    resolves to an .ogg in the same pack, per the Wiki "sounds.json" spec.
    The client appends ".ogg" unconditionally (issue #88), so a name
    ending in ".ogg" resolves to a ".ogg.ogg" file, not to itself.
    A sound entry's type must be "file" (the default) or "event"; an
    "event" entry's name must resolve to an event defined in the target
    namespace's sounds.json when that file is in the same pack (references
    into namespaces with no sounds.json here are defined elsewhere).
    Entry 'volume'/'pitch' must be numbers, 'weight' an integer,
    'stream'/'preload' booleans and 'attenuation_distance' a non-zero
    integer within the signed 32-bit range; event-level 'replace' must
    be a boolean and 'subtitle' a string. Top-level sound event keys
    must be valid resource locations ([namespace:]path — namespace
    [a-z0-9_.-], path [a-z0-9_./-]; issue #97): a key the client can
    never register is dead configuration that silently never plays.
    https://minecraft.wiki/w/Sounds.json
  - each zip entry name is addressable as a resource location (lowercase a-z,
    0-9 and / . _ - only; anything else, e.g. uppercase, a space or a backslash
    separator, is a name the Java client can never load), and its segments are
    addressable too: no leading slash, no empty segment, and no '.' or '..'
    segment — the client looks entries up by constructed paths such as
    assets/<namespace>/<path>, so such a name can never be matched (a single
    trailing slash on a directory entry is fine)
  - each .png.mcmeta has its sibling .png (same path minus .mcmeta) in the
    same pack; an orphan .png.mcmeta whose sibling is absent is an error
    (issue #71)
  - each .mcmeta is one the client can actually read (issue #141): its
    lowercased name ends in .png.mcmeta, or its basename is pack.mcmeta
    (the root one, or an overlay directory's own). The client associates
    texture metadata by exact name, so any other .mcmeta is dead weight
    however well-formed its JSON
  - each .png.mcmeta "animation" object is semantically valid against its
    sibling PNG: animation is an object, width/height/frametime are positive
    ints when present, the effective frame size (width defaults to the image
    height if height is defined, or the smaller dimension if it is not;
    height defaults to the image width if width is defined, or the smaller
    dimension) divides the image dimensions, frames entries are ints or
    {index, time} objects (a missing index defaults to the entry's position
    and a missing time to frametime), and every frame index is in range with
    frame times positive ints, per the Wiki "Texture animation" spec.
    https://minecraft.wiki/w/Resource_pack#Texture_animation
  - each items/, equipment/ and atlases/ JSON definition under
    assets/<namespace>/ is semantically valid (issue #86), per the Wiki
    "Items model definition", "Equipment" and "Atlas" specs: items roots
    carry a "model" object whose string "type" is a known minecraft:*
    item model type (with per-type required fields for minecraft:model,
    minecraft:special and minecraft:select); equipment roots carry an
    optional "layers" object of layer lists whose entries have a string
    "texture" (with optional "dyeable"/"use_player_texture" scalars).
    A texture name that is overtaken by a shipped custom texture in the
    same namespace (for example `minecraft:chainmail` while the pack ships
    `textures/entity/equipment/humanoid/chainmail.png`) must resolve to a
    PNG in this pack; otherwise the custom art silently loses to vanilla
    (issue #289);
    atlas roots carry a "sources" list of typed source objects
    (minecraft: prefix optional) with per-type required fields for
    directory/single/paletted_permutations (whose "permutations" values
    and "textures" elements must be strings, issue #123). A
    paletted_permutations source's palette_key, permutations values and
    textures elements must also resolve to a texture in the same pack
    (assets/<namespace>/textures/<path>.png, or for palettes also the
    26.3+ assets/<namespace>/textures/palettes/<path>.png): the source
    derives sprites from those inputs, so a missing one cannot load and
    silently loses every derived sprite. A `single` source that names a
    texture this pack ships under the same resource location must resolve
    that PNG: an unresolved name silently falls back to a lower pack.
    Sources that refer to generated sprites or vanilla-only textures may
    resolve from a lower pack (vanilla), since the game merges the sprite
    sources of all active packs per atlas (issue #20). Unknown extra
    fields and unknown equipment layer keys are client-ignored and
    accepted.
    https://minecraft.wiki/w/Items_model_definition
    https://minecraft.wiki/w/Equipment
    https://minecraft.wiki/w/Atlas
  - each blockstates definition at assets/<namespace>/blockstates/<name>.json
    is semantically valid (issue #105): the root is an object with exactly
    one of "variants"/"multipart"; "variants" is an object whose values are
    variant objects or non-empty arrays of them, each requiring a string
    "model" with numeric "x"/"y"/"z" rotations that are multiples of
    90 and a boolean "uvlock" when present (angle-range normalization
    such as 360 or -90 is out of scope);
    "multipart" is an array of objects each requiring "apply" in that same
    variant shape, with "when" required only to be an object when present
    (condition semantics and model-reference resolution are out of scope),
    per the Wiki "Blockstates definition" spec.
    https://minecraft.wiki/w/Blockstates_definition
  - each model definition at assets/<namespace>/models/<path>.json is
    type-shape sane (issue #110): the root is an object (an empty {}
    root is a loadable empty model and passes); "parent", "credit" and
    "gui_light" are strings when present; "ambientocclusion" is a
    boolean when present; "textures" is an object of strings when
    present; "elements" is an array of objects when present, each with
    "from"/"to" arrays of exactly 3 numbers when present and "faces" an
    object when present whose values are objects with a string
    "texture" when present. Display transforms, overrides, element
    rotation objects, uv/tintindex and parent/texture reference
    resolution are out of scope, per the Wiki "Model" spec.
    https://minecraft.wiki/w/Model
  - each font definition at assets/<namespace>/font/<path>.json is
    type-shape sane (issue #135): the root is an object; "providers",
    when present, is a list of provider objects (an empty root and an
    empty providers list pass); a provider's optional "filter"
    is an object with boolean "uniform"/"jp", and its string "type"
    (bitmap/space/ttf/unihex/reference, minecraft: prefix optional)
    carries the type's required fields: bitmap a string "file", a list
    of strings "chars", an int "ascent" and an optional int "height";
    space an "advances" object of numbers; ttf a string "file", an int
    "size", an optional int "oversample", a "shift" of exactly two ints
    and a "skip" string or list of strings; unihex a string "hex_file"
    and an optional "size_overrides" list of objects with one-character
    string "from"/"to" and 0..32 int "left"/"right"; reference a string
    "id". Reference resolution (bitmap file -> shipped texture,
    reference id -> font file, hex_file -> archive) is out of scope,
    per the Wiki "Font definition" spec.
    https://minecraft.wiki/w/Font_definition
Then prints a size report plus a per-zip size-budget report: exact-content
duplicate PNGs, oversize PNGs split static-vs-animated, PBR (_n/_s) totals, and
the largest entries. The budget is report-only — it never affects the exit code
and nothing is dropped based on it; it is the measured baseline later drop PRs
cite. Exits 1 on any error, and also when it found no zip to check, so a broken
checkout can't pass by checking nothing.
"""
import hashlib
import json
import os
import re
import struct
import sys
import zipfile
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
OGG_SIGNATURE = b"OggS"
OGG_PAGE_HEADER_LEN = 27  # capture(4)+version(1)+type(1)+granule(8)+serial(4)+seq(4)+crc(4)+n_segments(1)
OGG_CRC_POLY = 0x04C11DB7


def _make_ogg_crc_table():
    table = []
    for i in range(256):
        crc = i << 24
        for _ in range(8):
            crc = ((crc << 1) ^ OGG_CRC_POLY) if crc & 0x80000000 else crc << 1
            crc &= 0xFFFFFFFF
        table.append(crc)
    return table


_OGG_CRC_TABLE = _make_ogg_crc_table()
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
ENTRY_NAME_RE = re.compile(r"[a-z0-9_.\-/]+")
# Sound event keys are registered by the client as resource locations:
# optional namespace ([a-z0-9_.-]+) + path ([a-z0-9_./-]+), issue #97.
SOUND_EVENT_KEY_RE = re.compile(r"(?:[a-z0-9_.-]+:)?[a-z0-9_./-]+")
# Feature flag identifiers are resource locations too, so they share the
# same shape (issue #140).
FEATURE_FLAG_RE = SOUND_EVENT_KEY_RE
OVERSIZE_PX = 1024
# .png.mcmeta texture section: mipmap_strategy is one of these enum strings
# (default auto) and alpha_cutoff_bias is a number (default 0), per the wiki
# Resource pack properties tree (issue #148).
MIPMAP_STRATEGIES = ("auto", "mean", "cutout", "strict_cutout", "dark_cutout")
PBR_SUFFIXES = ("_n.png", "_s.png", "_n.png.mcmeta", "_s.png.mcmeta")
TOP_ENTRIES = 10

# Highest resource pack format known to exist: Java Edition 26.4 is format
# 104.0 (official 26.4 client jar version.json: resource_major 104,
# resource_minor 0; 26.4.1-rc-1 is also 104.0). A max_format past this ceiling
# over-promises compatibility with versions nobody has tested against.
# Bump together with the pack's target Minecraft version.
KNOWN_MAX_MAJOR = 104
KNOWN_MAX_MINOR = 0
# Resource pack formats below this are the "old" scheme in the wiki
# footnotes: packs whose min_format major is below it must carry the
# deprecated pack_format/supported_formats fields for old clients.
OLD_FORMAT_MAX_MAJOR = 65
ANY_MINOR = 0x7FFFFFFF  # wiki: scalar/[major] max_format means any minor

# Asset type -> (minimum pack format major that understands it, why). What the
# pack actually ships can require a newer format than min_format advertises.
FEATURE_FLOORS = (
    ("assets/minecraft/items/", 46, "items/ item definitions (1.21.4)"),
    ("assets/minecraft/equipment/", 42, "equipment/ (1.21.2)"),
    ("assets/minecraft/atlases/", 22, "atlases/ (1.19.3)"),
)

errors = []
warnings = []


# PNG IHDR legal values (PNG specification, IHDR chunk): color type ->
# channels per pixel and bit depths legal for that color type. Compression
# and filter methods must be 0; interlace must be 0 or 1.
PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
PNG_BIT_DEPTHS = {
    0: {1, 2, 4, 8, 16},
    2: {8, 16},
    3: {1, 2, 4, 8},
    4: {8, 16},
    6: {8, 16},
}
# Adam7 interlace passes: (first pixel x, first pixel y, x step, y step).
PNG_ADAM7_PASSES = (
    (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
    (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2),
)
# Ancillary chunk types that may appear at most once per file (PNG
# specification, chunk multiplicity rules); all other ancillary types
# (tEXt, zTXt, iTXt, sPLT, ...) may repeat.
PNG_SINGLETON_CHUNKS = {
    b"gAMA", b"cHRM", b"iCCP", b"sBIT", b"sRGB",
    b"bKGD", b"hIST", b"pHYs", b"tIME",
}
# Ancillary colour/metric chunks the PNG specification's chunk-ordering
# table (Table 7) constrains (issue #83): gAMA, cHRM, iCCP, sBIT and sRGB
# must precede both PLTE and IDAT; pHYs must precede IDAT (it may sit
# between PLTE and IDAT). sPLT (not a singleton) shares the IDAT bound.
PNG_BEFORE_PLTE_CHUNKS = frozenset({
    b"gAMA", b"cHRM", b"iCCP", b"sBIT", b"sRGB",
})
PNG_BEFORE_IDAT_CHUNKS = frozenset({
    b"gAMA", b"cHRM", b"iCCP", b"sBIT", b"sRGB", b"pHYs",
})


def _scanline_segments(width, height, bit_depth, color_type, interlace):
    """(row length, row count) per pass, in inflated-stream order.

    Every scanline costs one filter byte plus ceil(pixels * channels *
    bit_depth / 8) data bytes; interlaced images have one segment per
    non-empty Adam7 pass. Compact (at most 7 entries) however tall the
    IHDR claims to be, so a crafted declaration cannot force a huge
    per-row list.
    """
    channels = PNG_CHANNELS[color_type]

    def row_len(pw):
        return 1 + (pw * channels * bit_depth + 7) // 8

    if not interlace:
        if width <= 0 or height <= 0:
            return []
        return [(row_len(width), height)]
    segments = []
    for x0, y0, dx, dy in PNG_ADAM7_PASSES:
        pw = (width - x0 + dx - 1) // dx if width > x0 else 0
        ph = (height - y0 + dy - 1) // dy if height > y0 else 0
        if pw > 0 and ph > 0:
            segments.append((row_len(pw), ph))
    return segments


def _expected_inflated_len(width, height, bit_depth, color_type, interlace):
    """Raw (inflated IDAT) byte count the IHDR geometry requires."""
    return sum(row_len * count for row_len, count in
               _scanline_segments(width, height, bit_depth, color_type,
                                  interlace))


def _inflate_idat(idat_data: bytes, expected: int, scanlines=()):
    """(inflated length, error or None, filter error or None).

    Streams the inflation in bounded chunks and stops once the output
    exceeds `expected`, so a crafted entry cannot force unbounded
    allocation. A stream that errors, never reaches its end, or has
    trailing bytes after its end is not a well-formed zlib stream.

    When `scanlines` ((row length, row count) segments from
    _scanline_segments) is given, the first byte of every scanline is
    value-checked as the data streams past (PNG defines filter types
    0-4 only, issue #103); the first offending filter type is returned
    as the third value instead of failing mid-stream, so the caller
    can report a length mismatch first when the scanline boundaries
    cannot be trusted. Only the bytes at scanline starts are
    inspected, and at most one 64 KiB chunk is held at a time.
    """
    inflater = zlib.decompressobj()
    total = 0
    pos = 0
    filter_problem = None
    seg_index = 0
    rows_left = scanlines[0][1] if scanlines else 0
    col = 0  # offset within the current scanline; 0 = next byte is a filter byte
    scanline = 0  # stream-order scanline index of the current row

    def check_filters(chunk):
        nonlocal seg_index, rows_left, col, scanline, filter_problem
        if filter_problem is not None:
            return
        i = 0
        while i < len(chunk) and seg_index < len(scanlines):
            row_len = scanlines[seg_index][0]
            if col == 0 and chunk[i] > 4:
                filter_problem = (
                    f"invalid scanline filter type {chunk[i]} at offset "
                    f"{total + i} (scanline {scanline}, expected 0 to 4)")
                return
            take = min(row_len - col, len(chunk) - i)
            i += take
            col += take
            if col == row_len:
                col = 0
                scanline += 1
                rows_left -= 1
                if rows_left == 0:
                    seg_index += 1
                    if seg_index < len(scanlines):
                        rows_left = scanlines[seg_index][1]

    try:
        while not inflater.eof:
            if inflater.unconsumed_tail:
                # Output limit hit: resubmit the unconsumed input, or it
                # is discarded and the stream corrupts.
                chunk = inflater.unconsumed_tail
            elif pos < len(idat_data):
                chunk = idat_data[pos:pos + 65536]
                pos += len(chunk)
            else:
                break
            inflated_chunk = inflater.decompress(chunk, 65536)
            check_filters(inflated_chunk)
            total += len(inflated_chunk)
            if total > expected:
                return total, (f"IDAT inflated length exceeds expected "
                               f"{expected} bytes for IHDR geometry"), \
                    filter_problem
    except zlib.error as e:
        return total, f"IDAT data is not a valid zlib stream ({e})", \
            filter_problem
    if not inflater.eof:
        return total, "IDAT data is a truncated zlib stream", filter_problem
    if inflater.unused_data or pos < len(idat_data):
        return total, "IDAT zlib stream has trailing data after its end", \
            filter_problem
    return total, None, filter_problem


def _png_structure_error(data: bytes):
    """None if data is a well-formed PNG, else a short reason it is not.

    Walks the chunk stream: every chunk needs a complete header, a declared
    length that fits in the data, and a CRC matching its type+data; IHDR
    must be the first chunk (13 bytes, non-zero dimensions, legal
    bit-depth/color-type combination, compression/filter 0, interlace
    0 or 1) and appear once; at least one IDAT and a terminating IEND are
    required, with no data after IEND; the concatenated IDAT payloads must
    inflate to exactly the raw length the IHDR geometry requires.

    Chunk semantics (issue #58): an unknown critical chunk (uppercase
    first letter, but not IHDR/PLTE/IDAT/IEND) is an error, while unknown
    ancillary chunks are skipped; PLTE may appear at most once, must
    precede IDAT, must be a multiple of 3 bytes long (1-256 entries, and
    at most 2^bit_depth entries for color type 3), is required for color
    type 3 and forbidden for color types 0 and 4; tRNS may appear at most
    once, must precede IDAT (and follow PLTE for color type 3), must be
    2 bytes for color type 0 and 6 for color type 2 (1..256 bytes, not
    exceeding the palette, for color type 3), and is forbidden for the
    alpha color types 4 and 6.

    Chunk ordering (issue #64): the IDAT chunks form one contiguous
    sequence, so no other chunk may appear between them; once a non-IDAT
    chunk follows an IDAT, any later IDAT is an error. A chunk after the
    final IDAT does not intervene and is unaffected by this rule.

    Scanline filters (issue #103): the first byte of every scanline in
    the inflated IDAT — including each Adam7 pass of an interlaced
    image — must be a filter type 0 to 4; the PNG specification
    defines no others and decoders reject them. The check runs while
    streaming the inflation (bounded, as above) and is reported once
    the inflated length matches the geometry, so a length mismatch
    is still named as one when the boundaries cannot be trusted.

    Ancillary singletons (issue #73): gAMA, cHRM, iCCP, sBIT, sRGB, bKGD,
    hIST, pHYs and tIME may appear at most once each; bKGD must precede
    IDAT and follow PLTE when a PLTE chunk is present (a bKGD seen before
    any PLTE is an error only once a PLTE does appear), and hIST must
    follow PLTE and precede IDAT.

    Chunk ordering (issue #83): per the PNG specification's chunk-
    ordering table, gAMA, cHRM, iCCP, sBIT and sRGB must precede both
    PLTE and IDAT, and pHYs (and sPLT, which is not a singleton) must
    precede IDAT; pHYs and sPLT may sit between PLTE and IDAT. tIME and
    the text chunks carry no ordering constraint and may follow IDAT.

    Text chunk framing (issue #87): tEXt is a 1-79 byte keyword, a NUL
    separator, then the text; zTXt is the same keyword framing followed
    by a compression-method byte that must be 0 (zlib) and compressed
    text; iTXt is a keyword, NUL, a compression-flag byte (0 or 1), a
    compression-method byte (0), a NUL-terminated language tag, a
    NUL-terminated translated keyword, then the text. Decompressing
    zTXt/iTXt text and decoding the UTF-8/Latin-1 field bytes are out
    of scope, as inflating iCCP profiles is for #114.

    Ancillary payload shapes (issue #74): gAMA is 4 bytes, sRGB is
    1 byte with rendering intent 0-3, cHRM is 32 bytes, pHYs is
    9 bytes with unit specifier 0 or 1 (and non-zero pixel counts on
    both axes when the unit specifier is 1, issue #116), tIME is 7 bytes with month
    1-12, day 1-31, hour 0-23, minute 0-59 and second 0-60 (issue
    #111; year and calendar validity out of scope), bKGD is
    2 bytes for color types 0 and 4 / 1 for color type 3 / 6 for
    color types 2 and 6, and (issue #115) its values are in range:
    the 1 (gray) or 3 (red, green, blue) two-byte samples for color
    types 0/2/4/6 lie in 0..(2^bitdepth)-1, and the color type 3
    palette index is below the PLTE entry count when a PLTE is
    present. sBIT is one byte per channel of the color type, hIST
    is 2 bytes per PLTE entry, and iCCP carries a NUL-terminated
    non-empty profile name followed by a compression-method byte
    that must be 0 and profile data that inflates as a zlib stream
    (issue #114; deeper ICC semantics are out of scope). The profile
    name itself follows the PNG spec 11.3.2.3 keyword grammar: 1-79
    bytes of printable Latin-1 with no leading, trailing or
    consecutive spaces (issue #121).

    Payload values (issue #172): sBIT values are significant-bit
    counts and must lie in 1..bit depth (1..8 for color type 3);
    tRNS samples for color types 0 and 2 are stored like image
    samples and must lie in 0..(2^bitdepth)-1; and each sPLT payload
    is a NUL-terminated 1-79 byte palette name, a sample-depth byte
    of 8 or 16, then entry data a multiple of the matching entry
    size (6 bytes for depth 8, 10 for depth 16).
    """
    if not data.startswith(PNG_SIGNATURE):
        return "not a PNG (bad signature)"
    pos = len(PNG_SIGNATURE)
    seen_ihdr = seen_idat = seen_iend = seen_plte = seen_trns = False
    idat_gap = None  # (type, offset) of first non-IDAT chunk after an IDAT
    seen_singletons = set()
    bkgd_before_plte = None  # offset of a bKGD seen before any PLTE chunk
    plte_entries = 0
    ihdr_fields = None  # (width, height, bit_depth, color_type, interlace)
    idat_parts = []
    first = True
    while pos < len(data):
        if len(data) - pos < 8:
            return f"truncated PNG (incomplete chunk header at offset {pos})"
        length, ctype = struct.unpack_from(">I4s", data, pos)
        if not ctype.isalpha():
            return f"invalid PNG chunk type {ctype!r} at offset {pos}"
        end = pos + 8 + length + 4
        if end > len(data):
            return (f"truncated PNG (chunk {ctype.decode()} at offset {pos} declares "
                    f"{length} data bytes but only {len(data) - pos - 8} bytes remain)")
        payload = data[pos + 8: pos + 8 + length]
        stored_crc, = struct.unpack_from(">I", data, pos + 8 + length)
        if zlib.crc32(payload, zlib.crc32(ctype)) & 0xFFFFFFFF != stored_crc:
            return f"bad CRC in {ctype.decode()} chunk at offset {pos}"
        if seen_idat and ctype != b"IDAT" and idat_gap is None:
            idat_gap = (ctype.decode(), pos)
        if first:
            if ctype != b"IHDR":
                return (f"missing IHDR chunk (first chunk is {ctype.decode()}, "
                        f"IHDR must come first)")
            if length != 13:
                return f"invalid IHDR chunk length {length} (expected 13)"
            (width, height, bit_depth, color_type, compression,
             filter_method, interlace) = struct.unpack_from(">IIBBBBB", payload)
            if not width or not height:
                return f"IHDR width and height must be non-zero (got {width}x{height})"
            if color_type not in PNG_CHANNELS:
                return (f"invalid IHDR color type {color_type} "
                        f"(expected one of 0, 2, 3, 4, 6)")
            if bit_depth not in PNG_BIT_DEPTHS[color_type]:
                return (f"invalid IHDR bit depth {bit_depth} for color type "
                        f"{color_type} (expected one of "
                        f"{sorted(PNG_BIT_DEPTHS[color_type])})")
            if compression != 0:
                return f"invalid IHDR compression method {compression} (expected 0)"
            if filter_method != 0:
                return f"invalid IHDR filter method {filter_method} (expected 0)"
            if interlace not in (0, 1):
                return f"invalid IHDR interlace method {interlace} (expected 0 or 1)"
            ihdr_fields = (width, height, bit_depth, color_type, interlace)
            seen_ihdr = True
        elif ctype == b"IHDR":
            return "duplicate IHDR chunk"
        elif ctype == b"PLTE":
            # ihdr_fields is set: PLTE cannot be the first chunk.
            bit_depth, color_type = ihdr_fields[2], ihdr_fields[3]
            if seen_plte:
                return "duplicate PLTE chunk (PLTE may appear at most once)"
            if bkgd_before_plte is not None:
                return (f"bKGD chunk must appear after PLTE "
                        f"(bKGD at offset {bkgd_before_plte} precedes PLTE "
                        f"at offset {pos})")
            if seen_idat:
                return (f"PLTE chunk must precede IDAT (PLTE at offset {pos} "
                        f"appears after IDAT)")
            if color_type in (0, 4):
                return (f"PLTE chunk is forbidden for color type {color_type} "
                        f"(PLTE must not appear for color types 0 or 4)")
            if length % 3:
                return (f"invalid PLTE chunk length {length} "
                        f"(length must be a multiple of 3)")
            if not 3 <= length <= 768:
                return (f"invalid PLTE chunk length {length} "
                        f"(expected 3 to 768 bytes, 1 to 256 palette entries)")
            if color_type == 3 and length // 3 > (1 << bit_depth):
                return (f"invalid PLTE chunk length {length} "
                        f"({length // 3} palette entries exceeds the "
                        f"{1 << bit_depth} entries color type 3 with bit depth "
                        f"{bit_depth} can address)")
            seen_plte = True
            plte_entries = length // 3
        elif ctype == b"tRNS":
            color_type = ihdr_fields[3]
            if color_type in (4, 6):
                return (f"tRNS chunk is forbidden for color type {color_type} "
                        f"(the alpha color types 4 and 6 must not carry tRNS)")
            if seen_trns:
                return "duplicate tRNS chunk (tRNS may appear at most once)"
            if seen_idat:
                return (f"tRNS chunk must precede IDAT (tRNS at offset {pos} "
                        f"appears after IDAT)")
            if color_type == 0 and length != 2:
                return (f"invalid tRNS chunk length {length} for color type 0 "
                        f"(expected 2)")
            if color_type == 2 and length != 6:
                return (f"invalid tRNS chunk length {length} for color type 2 "
                        f"(expected 6)")
            # For color types 0 and 2 the samples are stored like image
            # samples, so each must lie in 0..(2^bitdepth)-1 (issue #172).
            if color_type in (0, 2):
                bit_depth = ihdr_fields[2]
                max_sample = (1 << bit_depth) - 1
                for sample in struct.unpack(">" + "H" * (length // 2),
                                            payload):
                    if sample > max_sample:
                        return (f"invalid tRNS sample value {sample} for "
                                f"color type {color_type} (expected 0 to "
                                f"{max_sample} for bit depth {bit_depth})")
            if color_type == 3:
                if not seen_plte:
                    return ("tRNS chunk must appear after PLTE for color type 3 "
                            f"(tRNS at offset {pos} precedes any PLTE chunk)")
                if not 1 <= length <= plte_entries:
                    return (f"invalid tRNS chunk length {length} for color type 3 "
                            f"(expected 1 to {plte_entries} bytes, at most the "
                            f"number of PLTE palette entries)")
            seen_trns = True
        elif ctype in PNG_SINGLETON_CHUNKS:
            name = ctype.decode()
            if ctype in seen_singletons:
                return (f"duplicate {name} chunk ({name} may appear at "
                        f"most once)")
            if ctype in PNG_BEFORE_IDAT_CHUNKS and seen_idat:
                return (f"{name} chunk must precede IDAT ({name} at offset "
                        f"{pos} appears after IDAT)")
            if ctype in PNG_BEFORE_PLTE_CHUNKS and seen_plte:
                return (f"{name} chunk must precede PLTE ({name} at offset "
                        f"{pos} appears after PLTE)")
            if ctype == b"bKGD":
                if seen_idat:
                    return (f"bKGD chunk must precede IDAT (bKGD at offset "
                            f"{pos} appears after IDAT)")
                if not seen_plte:
                    # Legal only if no PLTE chunk appears later; the PLTE
                    # branch above rejects it if one does.
                    bkgd_before_plte = pos
                expected = {0: 2, 4: 2, 3: 1}.get(ihdr_fields[3], 6)
                if length != expected:
                    return (f"invalid bKGD chunk length {length} for "
                            f"color type {ihdr_fields[3]} (expected "
                            f"{expected} bytes)")
                if ihdr_fields[3] == 3:
                    # No PLTE yet: placement/missing PLTE is rejected
                    # below, so only bound the index against a palette
                    # that is already present (issue #115).
                    if seen_plte and payload[0] >= plte_entries:
                        return (f"invalid bKGD palette index {payload[0]} "
                                f"for color type 3 (expected 0 to "
                                f"{plte_entries - 1}, PLTE has "
                                f"{plte_entries} entries)")
                else:
                    max_sample = (1 << ihdr_fields[2]) - 1
                    for sample in struct.unpack(
                            ">" + "H" * (length // 2), payload):
                        if sample > max_sample:
                            return (f"invalid bKGD sample value {sample} "
                                    f"for color type {ihdr_fields[3]} "
                                    f"(expected 0 to {max_sample} for "
                                    f"bit depth {ihdr_fields[2]})")
            elif ctype == b"hIST":
                if seen_idat:
                    return (f"hIST chunk must precede IDAT (hIST at offset "
                            f"{pos} appears after IDAT)")
                if not seen_plte:
                    return (f"hIST chunk must appear after PLTE (hIST at "
                            f"offset {pos} precedes any PLTE chunk)")
                if length != 2 * plte_entries:
                    return (f"invalid hIST chunk length {length} "
                            f"(expected {2 * plte_entries} bytes, 2 per "
                            f"PLTE entry for {plte_entries} entries)")
            elif ctype == b"gAMA":
                if length != 4:
                    return (f"invalid gAMA chunk length {length} "
                            f"(expected 4)")
                # A zero gamma is meaningless (the PNG spec: "A gAMA
                # chunk containing zero is meaningless but could appear
                # by mistake") (issue #116).
                gamma, = struct.unpack(">I", payload)
                if gamma == 0:
                    return ("invalid gAMA value 0 "
                            "(a gamma of zero is meaningless)")
            elif ctype == b"sRGB":
                if length != 1:
                    return (f"invalid sRGB chunk length {length} "
                            f"(expected 1)")
                if payload[0] > 3:
                    return (f"invalid sRGB rendering intent {payload[0]} "
                            f"(expected 0 to 3)")
            elif ctype == b"cHRM":
                if length != 32:
                    return (f"invalid cHRM chunk length {length} "
                            f"(expected 32)")
            elif ctype == b"pHYs":
                if length != 9:
                    return (f"invalid pHYs chunk length {length} "
                            f"(expected 9)")
                if payload[8] not in (0, 1):
                    return (f"invalid pHYs unit specifier {payload[8]} "
                            f"(expected 0 or 1)")
                # With unit specifier 1 the two counts are pixels per
                # metre, so a zero count on either axis is meaningless;
                # the unit=0 aspect-ratio form is spec-silent and stays
                # unchecked (issue #116).
                if payload[8] == 1:
                    x_count, y_count = struct.unpack_from(">II", payload)
                    if x_count == 0 or y_count == 0:
                        return (f"invalid pHYs count "
                                f"({x_count}, {y_count}) pixels per metre "
                                f"with unit specifier 1 (neither count "
                                f"may be zero)")
            elif ctype == b"tIME":
                if length != 7:
                    return (f"invalid tIME chunk length {length} "
                            f"(expected 7)")
                # Year is not range-checked, and calendar validity
                # (e.g. Feb 30) is out of scope; the PNG spec ranges
                # for the other fields (issue #111) are not.
                _year, month, day, hour, minute, second = (
                    struct.unpack(">HBBBBB", payload))
                if not 1 <= month <= 12:
                    return (f"invalid tIME month {month} "
                            f"(expected 1 to 12)")
                if not 1 <= day <= 31:
                    return (f"invalid tIME day {day} "
                            f"(expected 1 to 31)")
                if hour > 23:
                    return (f"invalid tIME hour {hour} "
                            f"(expected 0 to 23)")
                if minute > 59:
                    return (f"invalid tIME minute {minute} "
                            f"(expected 0 to 59)")
                if second > 60:
                    return (f"invalid tIME second {second} "
                            f"(expected 0 to 60)")
            elif ctype == b"sBIT":
                expected = PNG_CHANNELS[ihdr_fields[3]]
                if length != expected:
                    return (f"invalid sBIT chunk length {length} for "
                            f"color type {ihdr_fields[3]} (expected "
                            f"{expected} bytes, one per channel)")
                # Each value is a significant-bit count for one channel
                # and must lie in 1..bit depth (1..8 for color type 3,
                # whose entries are 8-bit) (issue #172).
                bit_depth = ihdr_fields[2]
                for value in payload:
                    if not 1 <= value <= bit_depth:
                        return (f"invalid sBIT value {value} for color "
                                f"type {ihdr_fields[3]} (expected 1 to "
                                f"{bit_depth})")
            elif ctype == b"iCCP":
                nul = payload.find(b"\x00")
                if nul < 0:
                    return ("invalid iCCP chunk (profile name is not "
                            "NUL-terminated)")
                if nul == 0:
                    return ("invalid iCCP chunk (profile name must not "
                            "be empty)")
                # Profile name grammar (PNG spec 11.3.2.3, issue #121):
                # 1-79 bytes of printable Latin-1 (0x20-0x7E and
                # 0xA1-0xFF) with no leading, trailing or consecutive
                # spaces.
                name_bytes = payload[:nul]
                if len(name_bytes) > 79:
                    return (f"invalid iCCP profile name is {len(name_bytes)} "
                            f"bytes (expected at most 79)")
                for byte in name_bytes:
                    if not (0x20 <= byte <= 0x7E or 0xA1 <= byte <= 0xFF):
                        return (f"invalid iCCP profile name byte "
                                f"0x{byte:02x} (expected printable "
                                f"Latin-1: 0x20-0x7E or 0xA1-0xFF)")
                if (name_bytes.startswith(b" ") or name_bytes.endswith(b" ")
                        or b"  " in name_bytes):
                    return ("invalid iCCP profile name (must have no "
                            "leading, trailing or consecutive spaces)")
                if nul + 1 >= length:
                    return ("invalid iCCP chunk (missing compression "
                            "method byte after profile name)")
                if payload[nul + 1] != 0:
                    return (f"invalid iCCP compression method "
                            f"{payload[nul + 1]} (expected 0)")
                inflater = zlib.decompressobj()
                try:
                    inflater.decompress(payload[nul + 2:])
                except zlib.error as e:
                    return (f"invalid iCCP profile data is not a valid "
                            f"zlib stream ({e})")
                if not inflater.eof or inflater.unused_data:
                    return ("invalid iCCP profile data is not a valid "
                            "zlib stream")
            seen_singletons.add(ctype)
        elif ctype == b"tEXt":
            # Text chunks (issue #87): framing only — decompressing
            # zTXt/iTXt text is out of scope, as is byte-range checking
            # of the keyword characters. tEXt is a 1-79 byte keyword,
            # a NUL separator, then the text.
            nul = payload.find(b"\x00")
            if nul < 0:
                return "invalid tEXt chunk (keyword is not NUL-separated from the text)"
            if nul == 0:
                return "invalid tEXt chunk (keyword must not be empty)"
            if nul > 79:
                return (f"invalid tEXt chunk (keyword is {nul} bytes, "
                        f"expected at most 79)")
        elif ctype == b"zTXt":
            # zTXt is a 1-79 byte keyword, a NUL separator, one
            # compression-method byte (0 = zlib only), then compressed
            # text (inflation out of scope, like iCCP in #114).
            nul = payload.find(b"\x00")
            if nul < 0:
                return "invalid zTXt chunk (keyword is not NUL-separated from the compressed text)"
            if nul == 0:
                return "invalid zTXt chunk (keyword must not be empty)"
            if nul > 79:
                return (f"invalid zTXt chunk (keyword is {nul} bytes, "
                        f"expected at most 79)")
            if nul + 1 >= length:
                return ("invalid zTXt chunk (missing compression method "
                        "byte after keyword)")
            if payload[nul + 1] != 0:
                return (f"invalid zTXt compression method {payload[nul + 1]} "
                        f"(expected 0)")
        elif ctype == b"iTXt":
            # iTXt is a UTF-8 keyword, NUL, a compression-flag byte
            # (0 or 1), a compression-method byte (0), a NUL-terminated
            # language tag, a NUL-terminated translated keyword, then
            # the UTF-8 text. UTF-8 decoding of the fields is out of
            # scope here (framing only).
            nul = payload.find(b"\x00")
            if nul < 0:
                return "invalid iTXt chunk (keyword is not NUL-separated from the text)"
            if nul == 0:
                return "invalid iTXt chunk (keyword must not be empty)"
            if nul > 79:
                return (f"invalid iTXt chunk (keyword is {nul} bytes, "
                        f"expected at most 79)")
            if nul + 2 >= length:
                return ("invalid iTXt chunk (missing compression flag or "
                        "method byte after keyword)")
            flag, method = payload[nul + 1], payload[nul + 2]
            if flag not in (0, 1):
                return (f"invalid iTXt compression flag {flag} "
                        f"(expected 0 or 1)")
            if method != 0:
                return (f"invalid iTXt compression method {method} "
                        f"(expected 0)")
            cursor = nul + 3
            lang_end = payload.find(b"\x00", cursor)
            if lang_end < 0:
                return ("invalid iTXt chunk (language tag is not "
                        "NUL-terminated)")
            translated_end = payload.find(b"\x00", lang_end + 1)
            if translated_end < 0:
                return ("invalid iTXt chunk (translated keyword is not "
                        "NUL-terminated)")
        elif ctype == b"sPLT":
            # sPLT is repeatable, so it is not a singleton; it must
            # precede IDAT (issue #83).
            if seen_idat:
                return (f"sPLT chunk must precede IDAT (sPLT at offset "
                        f"{pos} appears after IDAT)")
            # Payload structure (issue #172): a NUL-terminated palette
            # name of 1-79 bytes, then a sample-depth byte of 8 or 16,
            # then entries of 6 bytes (depth 8) or 10 bytes (depth 16).
            nul = payload.find(b"\x00")
            if nul < 0:
                return ("invalid sPLT chunk (palette name is not "
                        "NUL-terminated)")
            if nul == 0:
                return ("invalid sPLT chunk (palette name must not be "
                        "empty)")
            if nul > 79:
                return (f"invalid sPLT chunk (palette name is {nul} bytes, "
                        f"expected at most 79)")
            if nul + 1 >= length:
                return ("invalid sPLT chunk (missing sample-depth byte "
                        "after palette name)")
            depth = payload[nul + 1]
            if depth not in (8, 16):
                return (f"invalid sPLT sample depth {depth} "
                        f"(expected 8 or 16)")
            entry_len = 6 if depth == 8 else 10
            if (length - nul - 2) % entry_len:
                return (f"invalid sPLT chunk (entry data of "
                        f"{length - nul - 2} bytes is not a multiple of "
                        f"the {entry_len}-byte entries sample depth "
                        f"{depth} requires)")
        elif ctype == b"IDAT":
            if idat_gap is not None:
                return (f"non-consecutive IDAT chunk at offset {pos} "
                        f"(IDAT chunks must be consecutive; "
                        f"{idat_gap[0]} chunk at offset {idat_gap[1]} "
                        f"appears between IDAT chunks)")
            seen_idat = True
            idat_parts.append(payload)
        elif ctype == b"IEND":
            if length:
                return f"invalid IEND chunk length {length} (expected 0)"
            seen_iend = True
            pos = end
            break
        elif 65 <= ctype[0] <= 90:
            # Uppercase first letter = critical; the known critical chunks
            # (IHDR/PLTE/IDAT/IEND) are handled above. Unknown ancillary
            # chunks (lowercase first letter) fall through and are skipped.
            return (f"unknown critical chunk {ctype.decode()} at offset {pos} "
                    f"(critical chunks must be IHDR, PLTE, IDAT or IEND)")
        first = False
        pos = end
    if not seen_ihdr:
        return "missing IHDR chunk"
    if not seen_idat:
        return "missing IDAT chunk"
    if not seen_iend:
        return "missing IEND chunk (truncated PNG)"
    if pos != len(data):
        return "trailing data after IEND chunk"
    width, height, bit_depth, color_type, interlace = ihdr_fields
    if color_type == 3 and not seen_plte:
        return ("missing PLTE chunk (PLTE is required for color type 3 "
                "indexed-color images)")
    scanlines = _scanline_segments(width, height, bit_depth, color_type,
                                   interlace)
    expected = _expected_inflated_len(width, height, bit_depth, color_type,
                                      interlace)
    inflated, problem, filter_problem = _inflate_idat(
        b"".join(idat_parts), expected, scanlines)
    if problem is not None:
        return problem
    if inflated != expected:
        return (f"IDAT inflated length {inflated} does not match expected "
                f"{expected} bytes for {width}x{height} IHDR (bit depth "
                f"{bit_depth}, color type {color_type}, interlace {interlace})")
    if filter_problem is not None:
        return filter_problem
    return None


VORBIS_ID_HEADER_PREFIX = b"\x01vorbis"
VORBIS_ID_HEADER_LEN = 30  # packet type (1) + "vorbis" (6) + header fields (23)
VORBIS_COMMENT_HEADER_PREFIX = b"\x03vorbis"
VORBIS_SETUP_HEADER_PREFIX = b"\x05vorbis"
# Setup decoding begins by reading the 8-bit vorbis_codebook_count at
# offset 7 (Vorbis I spec), so a setup packet that ends right after the
# 7-byte magic cannot be decoded at all (issue #89).
VORBIS_SETUP_HEADER_LEN = 8  # packet type (1) + "vorbis" (6) + codebook count (1)
# The three mandatory Vorbis header packets, in order: (prefix, minimum
# length, ordinal, name, packet-type byte as shown in error messages).
# Only the type+magic prefix is checked (plus, for setup, that the byte
# at offset 7 exists); the setup header body needs a Vorbis decoder to
# parse and is out of scope (issues #63, #89). The comment header's
# length fields and framing bit are checked in bounds only (issue #82).
VORBIS_HEADER_PACKETS = (
    (VORBIS_ID_HEADER_PREFIX, VORBIS_ID_HEADER_LEN, "first",
     "identification header", "0x01"),
    (VORBIS_COMMENT_HEADER_PREFIX, len(VORBIS_COMMENT_HEADER_PREFIX), "second",
     "comment header", "0x03"),
    (VORBIS_SETUP_HEADER_PREFIX, VORBIS_SETUP_HEADER_LEN, "third",
     "setup header", "0x05"),
)
OGG_FLAG_CONTINUED = 0x01
OGG_FLAG_BOS = 0x02
OGG_FLAG_EOS = 0x04


def _ogg_incomplete_header_error(header_packets_done, header_packet):
    """None if the current logical stream has all three Vorbis headers,
    else the truncation reason (shared by stream end and chained links)."""
    if header_packets_done >= len(VORBIS_HEADER_PACKETS):
        return None
    if header_packets_done == 0:
        return (f"first packet is shorter than the {VORBIS_ID_HEADER_LEN}-byte "
                f"Vorbis identification header (incomplete first packet of "
                f"{len(header_packet)} bytes at end of stream)")
    _, min_len, ordinal, name, type_byte = (
        VORBIS_HEADER_PACKETS[header_packets_done])
    if header_packet:
        return (f"truncated Vorbis stream: incomplete {ordinal} packet "
                f"(Vorbis {name} of {len(header_packet)} bytes at end "
                f"of stream, expected at least the {min_len}-byte header "
                f"starting with packet type {type_byte} followed by "
                f"'vorbis'; a Vorbis stream begins with identification, "
                f"comment and setup header packets)")
    return (f"truncated Vorbis stream: ended after "
            f"{header_packets_done} complete packet(s), missing "
            f"{ordinal} packet (Vorbis {name}, expected at least the "
            f"{min_len}-byte header starting with packet type "
            f"{type_byte} followed by 'vorbis'; a Vorbis stream begins "
            f"with identification, comment and setup header packets)")


def _ogg_structure_error(data: bytes):
    """None if data is a well-formed Ogg/Vorbis stream, else a short reason.

    Structural walk (issue #33): every page needs the OggS capture pattern,
    version byte 0, and a segment table whose declared body length fits in
    the data; the per-page CRC-32 (Ogg polynomial 0x04c11db7, computed with
    the CRC field zeroed) must match the stored value. Any truncation or
    trailing bytes that do not form a complete page are an error.
    Structural errors are reported before semantic ones on the same page.

    Stream semantics (issues #51, #63): packets, reassembled across
    continuation pages until a segment below 255 terminates them, must
    begin with the three mandatory Vorbis header packets (identification
    0x01 + "vorbis" at least 30 bytes, comment 0x03 + "vorbis", setup
    0x05 + "vorbis" at least 8 bytes -- the vorbis_codebook_count byte
    at offset 7 must be present (issue #89); setup content past that
    byte is deliberately not checked, as full setup parsing needs a
    Vorbis decoder); a stream ending before the third packet completes
    is truncated. The identification header's fixed-offset fields are
    checked on the reassembled packet (issue #70): version (uint32 LE
    at offset 7) must be 0, channels (offset 11) and sample rate
    (uint32 LE at offset 12) must be at least 1, the blocksize byte
    (offset 28) must have both exponents in 6..13 with blocksize_0's
    exponent not exceeding blocksize_1's (issue #99), and the framing
    bit (offset 29) must have its LSB set; the packet must be exactly
    30 bytes (issue #129), where trailing bytes are not part of the
    format. The comment
    header's internals are checked on the reassembled packet (issue
    #82): the uint32LE vendor length at offset 7, the uint32LE
    user-comment count after the vendor bytes, and each comment's
    uint32LE length must stay within the packet, and the framing byte
    after the last comment must be present with its LSB set. Bounds
    and framing-bit only: trailing bytes after the framing byte are
    tolerated (shipped blaze files carry them) and the framing byte
    need not equal 0x01. The vendor and comment strings must decode
    as UTF-8 (issue #130); KEY=value grammar stays out of scope. BOS (0x02)
    marks only the first page of each logical stream; sequence numbers
    start at 0 and increment by one per page; the serial is constant for
    a logical stream; the continued-packet flag (0x01) on each page must
    agree with whether the previous page ended mid-packet (its last
    segment being 255). EOS (0x04, issue #104) marks only the last page
    of a logical stream: a stream whose final page lacks EOS is an error
    (the stream is unterminated), and a page after EOS must be the BOS
    of a chained link.

    Chaining (issue #96, Vorbis I section 1.3.2): a BOS page immediately
    after an EOS-terminated link starts a new logical stream. Each link
    restarts the serial, sequence-at-0, continued-packet and three
    header-packet checks. A BOS with no preceding EOS, a non-BOS page
    after EOS, and a link ending before its third header packet are
    errors.

    Granule positions (issue #120): a page's granulepos (bytes 6-13,
    signed) is the end PCM sample position of the last packet completed
    on that page, -1 when no packet completes; within one logical
    stream the non-(-1) positions cannot decrease (equal values pass,
    e.g. header pages repeating 0, and -1 pages neither reset nor
    violate monotonicity). Tracking restarts at each BOS with the
    chained-link state. Packet-completion semantics for audio packets
    (whether -1 is required or allowed on a given page) stay out of
    scope - the walker only reassembles the header packets.
    """
    if not data.startswith(OGG_SIGNATURE):
        return "not an Ogg file (missing OggS header)"
    pos = 0
    page = 0
    link_serial = None
    expected_seq = 0
    prev_ended_mid_packet = False
    last_page_pos = 0
    last_page_had_eos = False
    last_granulepos = None  # last non-(-1) granulepos in the logical stream
    header_packet = bytearray()
    header_packets_done = 0  # mandatory header packets completed so far (of 3)
    while pos < len(data):
        if len(data) - pos < OGG_PAGE_HEADER_LEN:
            return (f"truncated Ogg page {page} at offset {pos} "
                    f"(incomplete page header: {len(data) - pos} of "
                    f"{OGG_PAGE_HEADER_LEN} bytes remain)")
        if data[pos:pos + 4] != OGG_SIGNATURE:
            return f"missing OggS capture pattern at offset {pos} (Ogg page {page})"
        version = data[pos + 4]
        if version != 0:
            return (f"unsupported Ogg version {version} at offset {pos} "
                    f"(Ogg page {page}, expected 0)")
        n_segments = data[pos + 26]
        header_end = pos + OGG_PAGE_HEADER_LEN + n_segments
        if header_end > len(data):
            return (f"truncated Ogg page {page} at offset {pos} (segment table "
                    f"declares {n_segments} segments but only "
                    f"{len(data) - pos - OGG_PAGE_HEADER_LEN} bytes remain)")
        body_len = sum(data[pos + OGG_PAGE_HEADER_LEN:header_end])
        page_end = header_end + body_len
        if page_end > len(data):
            return (f"truncated Ogg page {page} at offset {pos} (segment table "
                    f"declares {body_len} data bytes but only "
                    f"{len(data) - header_end} bytes remain)")
        stored_crc, = struct.unpack_from("<I", data, pos + 22)
        page_bytes = bytearray(data[pos:page_end])
        page_bytes[22:26] = b"\x00\x00\x00\x00"
        crc = 0
        for byte in page_bytes:
            crc = ((crc << 8) & 0xFFFFFFFF) ^ _OGG_CRC_TABLE[((crc >> 24) ^ byte) & 0xFF]
        if crc != stored_crc:
            return (f"bad CRC in Ogg page {page} at offset {pos} "
                    f"(stored 0x{stored_crc:08x}, computed 0x{crc:08x})")
        # Stream semantics (issue #51), after this page's structural checks.
        header_type = data[pos + 5]
        serial, seq = struct.unpack_from("<II", data, pos + 14)
        # Granule position (issue #120): bytes 6-13, the end PCM sample
        # position of the last packet completed on the page, -1 when no
        # packet completes. Within one logical stream these cannot
        # decrease for pages that carry a position; a decrease hands
        # decoders a negative duration / broken seek position.
        granulepos, = struct.unpack_from("<q", data, pos + 6)
        segments = data[pos + OGG_PAGE_HEADER_LEN:header_end]
        is_bos = bool(header_type & OGG_FLAG_BOS)
        if page == 0:
            if not is_bos:
                return (f"missing BOS (beginning-of-stream) flag on first Ogg "
                        f"page at offset {pos} (Ogg page {page})")
        elif is_bos:
            if not last_page_had_eos:
                return (f"unexpected BOS (beginning-of-stream) flag on Ogg "
                        f"page {page} at offset {pos}: BOS marks only the "
                        f"first page of a logical stream (a chained link "
                        f"may start only after the previous link's EOS)")
            problem = _ogg_incomplete_header_error(
                header_packets_done, header_packet)
            if problem is not None:
                return problem
        elif last_page_had_eos:
            return (f"unexpected Ogg page {page} at offset {pos} after EOS "
                    f"(end-of-stream): a chained logical stream must begin "
                    f"with a BOS page")
        if is_bos:
            # First page of a logical stream; each chained link restarts
            # serial, sequence, continuation and header-packet state.
            link_serial = serial
            expected_seq = 0
            prev_ended_mid_packet = False
            header_packet = bytearray()
            header_packets_done = 0
            last_granulepos = None
        is_eos = bool(header_type & OGG_FLAG_EOS)
        if seq != expected_seq:
            return (f"bad sequence number {seq} in Ogg page {page} at "
                    f"offset {pos} (expected {expected_seq}: sequence "
                    f"numbers start at 0 and increment by one per page "
                    f"of a logical stream)")
        if serial != link_serial:
            return (f"serial number changed in Ogg page {page} at offset "
                    f"{pos} (serial {serial}, expected {link_serial} from "
                    f"the start of the logical stream: serial is constant "
                    f"per logical stream)")
        if granulepos == -1:
            # No packet completes on this page: no constraint, and the
            # last position is not reset (issue #120).
            pass
        elif last_granulepos is not None and granulepos < last_granulepos:
            return (f"granule position decreased in Ogg page {page} at "
                    f"offset {pos} (granulepos {granulepos} follows "
                    f"{last_granulepos}: within one logical stream the "
                    f"end PCM sample position cannot decrease)")
        else:
            last_granulepos = granulepos
        is_continued = bool(header_type & OGG_FLAG_CONTINUED)
        if is_continued != prev_ended_mid_packet:
            return (f"continued-packet flag mismatch (continuation flag) "
                    f"in Ogg page {page} at offset {pos}: flag is "
                    f"{'set' if is_continued else 'clear'} but the previous "
                    f"page {'ended mid-packet' if prev_ended_mid_packet else 'did not end mid-packet'}")
        if header_packets_done < len(VORBIS_HEADER_PACKETS):
            body = data[header_end:page_end]
            offset = 0
            for seg_len in segments:
                if header_packets_done >= len(VORBIS_HEADER_PACKETS):
                    break  # remaining packets on this page are audio data
                header_packet += body[offset:offset + seg_len]
                offset += seg_len
                if seg_len < 255:  # segment below 255 terminates the packet
                    prefix, min_len, ordinal, name, type_byte = (
                        VORBIS_HEADER_PACKETS[header_packets_done])
                    if (len(header_packet) < min_len
                            or not header_packet.startswith(prefix)):
                        return (f"{ordinal} packet is not the Vorbis "
                                f"{name} in Ogg page {page} "
                                f"at offset {pos} (packet is "
                                f"{len(header_packet)} bytes, expected at "
                                f"least the {min_len}-byte "
                                f"header starting with packet type {type_byte} "
                                f"followed by 'vorbis')")
                    if header_packets_done == 0:
                        # Identification-header fixed fields (issue #70),
                        # checked on the reassembled packet; the check
                        # above guarantees at least 30 bytes are present.
                        # The Vorbis I specification fixes the packet at
                        # exactly 30 bytes: trailing bytes are not part
                        # of the format (issue #129).
                        if len(header_packet) != VORBIS_ID_HEADER_LEN:
                            return (f"invalid Vorbis identification header "
                                    f"length in Ogg page {page} at offset "
                                    f"{pos} (packet is "
                                    f"{len(header_packet)} bytes, expected "
                                    f"exactly {VORBIS_ID_HEADER_LEN})")
                        version, = struct.unpack_from(
                            "<I", header_packet, 7)
                        if version != 0:
                            return (f"invalid Vorbis identification "
                                    f"header version {version} in Ogg "
                                    f"page {page} at offset {pos} "
                                    f"(version at offset 7 must be 0)")
                        if header_packet[11] == 0:
                            return (f"invalid Vorbis identification "
                                    f"header channels 0 in Ogg page "
                                    f"{page} at offset {pos} (channels "
                                    f"at offset 11 must be at least 1)")
                        sample_rate, = struct.unpack_from(
                            "<I", header_packet, 12)
                        if sample_rate == 0:
                            return (f"invalid Vorbis identification "
                                    f"header sample rate 0 in Ogg page "
                                    f"{page} at offset {pos} (sample "
                                    f"rate at offset 12 must be at "
                                    f"least 1)")
                        # Blocksize byte (issue #99): low nibble is
                        # blocksize_0's exponent, high nibble blocksize_1's;
                        # each final blocksize is 2^exponent samples.
                        blocksize_byte = header_packet[28]
                        blocksize_0_exp = blocksize_byte & 0x0F
                        blocksize_1_exp = (blocksize_byte >> 4) & 0x0F
                        if not (6 <= blocksize_0_exp <= 13
                                and 6 <= blocksize_1_exp <= 13):
                            return (f"invalid Vorbis identification "
                                    f"header blocksize byte "
                                    f"0x{blocksize_byte:02x} in Ogg "
                                    f"page {page} at offset {pos} "
                                    f"(blocksize exponents "
                                    f"{blocksize_0_exp}/{blocksize_1_exp} "
                                    f"at offset 28 must be in 6..13, "
                                    f"i.e. 64..8192 samples)")
                        if blocksize_0_exp > blocksize_1_exp:
                            return (f"invalid Vorbis identification "
                                    f"header blocksize order in Ogg "
                                    f"page {page} at offset {pos} "
                                    f"(blocksize_0 exponent "
                                    f"{blocksize_0_exp} at offset 28 "
                                    f"must not exceed blocksize_1 "
                                    f"exponent {blocksize_1_exp}: "
                                    f"blocksize_0 must be less than or "
                                    f"equal to blocksize_1)")
                        if not (header_packet[29] & 0x01):
                            return (f"invalid Vorbis identification "
                                    f"header framing bit clear in Ogg "
                                    f"page {page} at offset {pos} "
                                    f"(framing byte "
                                    f"0x{header_packet[29]:02x} at "
                                    f"offset 29 must have its LSB set)")
                    elif header_packets_done == 1:
                        # Comment-header internals (issue #82), checked
                        # on the reassembled packet: length-prefixed
                        # fields in bounds, framing byte present with
                        # its LSB set. Trailing bytes after the framing
                        # byte are tolerated (libvorbis accepts them).
                        packet_len = len(header_packet)
                        if packet_len < 11:
                            return (f"invalid Vorbis comment header "
                                    f"vendor length missing in Ogg "
                                    f"page {page} at offset {pos} "
                                    f"(packet is {packet_len} bytes, "
                                    f"vendor length at offset 7 needs "
                                    f"4 bytes)")
                        vendor_len, = struct.unpack_from(
                            "<I", header_packet, 7)
                        if vendor_len > packet_len - 11:
                            return (f"invalid Vorbis comment header "
                                    f"vendor length {vendor_len} in "
                                    f"Ogg page {page} at offset {pos} "
                                    f"(vendor length at offset 7 "
                                    f"overruns the {packet_len}-byte "
                                    f"packet)")
                        cursor = 11 + vendor_len
                        if packet_len - cursor < 4:
                            return (f"invalid Vorbis comment header "
                                    f"comment count missing in Ogg "
                                    f"page {page} at offset {pos} "
                                    f"(comment count at offset "
                                    f"{cursor} needs 4 bytes in the "
                                    f"{packet_len}-byte packet)")
                        comment_count, = struct.unpack_from(
                            "<I", header_packet, cursor)
                        cursor += 4
                        # The Vorbis I spec defines the vendor and
                        # comment strings as UTF-8; invalid sequences
                        # hand decoders undefined text (issue #130).
                        try:
                            header_packet[11:11 + vendor_len].decode(
                                "utf-8")
                        except UnicodeDecodeError:
                            return (f"invalid Vorbis comment header vendor "
                                    f"string is not valid UTF-8 in Ogg "
                                    f"page {page} at offset {pos}")
                        for index in range(comment_count):
                            if packet_len - cursor < 4:
                                return (f"invalid Vorbis comment "
                                        f"header comment {index} "
                                        f"length missing in Ogg page "
                                        f"{page} at offset {pos} "
                                        f"(comment count "
                                        f"{comment_count} exceeds the "
                                        f"comments present in the "
                                        f"{packet_len}-byte packet)")
                            comment_len, = struct.unpack_from(
                                "<I", header_packet, cursor)
                            cursor += 4
                            if comment_len > packet_len - cursor:
                                return (f"invalid Vorbis comment "
                                        f"header comment {index} "
                                        f"length {comment_len} in Ogg "
                                        f"page {page} at offset {pos} "
                                        f"(comment length overruns "
                                        f"the {packet_len}-byte "
                                        f"packet)")
                            try:
                                header_packet[cursor:cursor + comment_len].\
                                    decode("utf-8")
                            except UnicodeDecodeError:
                                return (f"invalid Vorbis comment header "
                                        f"comment {index} is not valid "
                                        f"UTF-8 in Ogg page {page} at "
                                        f"offset {pos}")
                            cursor += comment_len
                        if cursor >= packet_len:
                            return (f"invalid Vorbis comment header "
                                    f"framing byte missing in Ogg "
                                    f"page {page} at offset {pos} "
                                    f"(packet ends at offset "
                                    f"{packet_len} before the framing "
                                    f"byte)")
                        if not (header_packet[cursor] & 0x01):
                            return (f"invalid Vorbis comment header "
                                    f"framing bit clear in Ogg page "
                                    f"{page} at offset {pos} "
                                    f"(framing byte "
                                    f"0x{header_packet[cursor]:02x} "
                                    f"at offset {cursor} must have "
                                    f"its LSB set)")
                    header_packets_done += 1
                    header_packet = bytearray()
        last_page_pos = pos
        last_page_had_eos = is_eos
        prev_ended_mid_packet = bool(segments) and segments[-1] == 255
        expected_seq = (expected_seq + 1) & 0xFFFFFFFF
        pos = page_end
        page += 1
    if page == 0:
        return "not an Ogg file (missing OggS header)"
    problem = _ogg_incomplete_header_error(header_packets_done, header_packet)
    if problem is not None:
        return problem
    if not last_page_had_eos:
        return (f"missing EOS (end-of-stream) flag on final Ogg "
                f"page {page - 1} at offset {last_page_pos}: stream is "
                f"unterminated (EOS, 0x04, must be set on the last page)")
    return None


def check_entry(where: str, name: str, data: bytes) -> None:
    lower = name.lower()
    if lower.endswith((".json", ".mcmeta")):
        if data.startswith(b"\xef\xbb\xbf"):
            warnings.append(f"{where}: {name}: starts with a UTF-8 BOM")
            data = data[3:]
        try:
            json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
            errors.append(f"{where}: {name}: invalid JSON ({e})")
    elif lower.endswith(".png"):
        problem = _png_structure_error(data)
        if problem is not None:
            errors.append(f"{where}: {name}: {problem}")
    elif lower.endswith(".ogg"):
        problem = _ogg_structure_error(data)
        if problem is not None:
            errors.append(f"{where}: {name}: {problem}")


def _is_int(value) -> bool:
    return type(value) is int  # bool is an int subclass; it is not a format


def _is_number(value) -> bool:
    return type(value) in (int, float)  # bool excluded: type(True) is bool


# Distinct from None: json.loads("null") is None, and a parsed null
# root must reach the semantic root checks, not be mistaken for
# unparseable input already reported by check_entry.
_UNPARSEABLE = object()


def _parse_json(data: bytes):
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        return _UNPARSEABLE  # already reported by check_entry


def norm_format(value, is_max: bool = False):
    """(major, minor, explicit_minor) or None if not a legal format shape.

    The single implementation of the integer-or-[major, minor] rule,
    shared with fix_effects_pack (issue #65). Pure: callers report a
    None result their own way. Scalar/[major] min means minor 0;
    scalar/[major] max means ANY_MINOR.
    """
    if _is_int(value):
        return (value, ANY_MINOR if is_max else 0, False) if value >= 1 else None
    if isinstance(value, list):
        if not (1 <= len(value) <= 2) or any(
                not _is_int(v) or v < (1 if i == 0 else 0)
                for i, v in enumerate(value)):
            return None
        if len(value) == 1:
            return (value[0], ANY_MINOR if is_max else 0, False)
        return (value[0], value[1], True)
    return None


def _norm_format(where: str, field: str, value, is_max: bool, label=None):
    """(major, minor, explicit_minor) or None (error already recorded)."""
    result = norm_format(value, is_max)
    if result is None:
        shape = f"{label or f'pack.{field}'} must be an integer or [major, minor] integer array"
        errors.append(f"{where}: {shape}, got {value!r}")
    return result


def _norm_supported(where: str, value, label="pack.supported_formats"):
    """(min_major, max_major) or None (error already recorded)."""
    shape = (f"{label} must be an integer, a [min, max] "
             "integer array, or {\"min_inclusive\": ..., \"max_inclusive\": ...}")
    if _is_int(value):
        if value < 1:
            errors.append(f"{where}: {shape}, got {value!r}")
            return None
        return (value, value)
    if isinstance(value, list):
        if not (1 <= len(value) <= 2) or any(
                not _is_int(v) or v < 1 for v in value):
            errors.append(f"{where}: {shape}, got {value!r}")
            return None
        return (value[0], value[-1])
    if isinstance(value, dict):
        lo, hi = value.get("min_inclusive"), value.get("max_inclusive")
        if not (_is_int(lo) and _is_int(hi)) or lo < 1 or hi < 1:
            errors.append(f"{where}: {shape}, got {value!r}")
            return None
        return (lo, hi)
    errors.append(f"{where}: {shape}, got {value!r}")
    return None


def _check_overlay_entries(where: str, label: str, value, entries) -> None:
    """Validate one overlays entry list (wiki: root overlays.entries)."""
    if not isinstance(value, list):
        errors.append(
            f"{where}: pack.mcmeta: overlays {label} must be an array of "
            f"overlay objects, got {value!r}")
        return
    for index, entry in enumerate(value):
        at = f"overlays {label}[{index}]"
        if not isinstance(entry, dict):
            errors.append(
                f"{where}: pack.mcmeta: {at} must be an object, got {entry!r}")
            continue
        directory = entry.get("directory")
        clean = directory.strip("/") if isinstance(directory, str) else ""
        if not clean:
            errors.append(
                f"{where}: pack.mcmeta: {at}: overlay 'directory' is required "
                f"and must be a non-empty string, got {directory!r}")
        elif entries and not any(
                name == clean or name.startswith(clean + "/")
                for name in entries):
            errors.append(
                f"{where}: pack.mcmeta: {at}: overlay directory "
                f"{directory!r} has no entries in the pack (directory does "
                f"not exist in the pack)")
        formats = None
        if "formats" in entry:
            formats = _norm_supported(
                where, entry["formats"], label=f"{at}.formats")
            if formats and formats[0] > formats[1]:
                errors.append(
                    f"{where}: pack.mcmeta: {at}: overlay formats "
                    f"{entry['formats']!r} has min_inclusive greater than "
                    f"max_inclusive")
        lo = hi = None
        if "min_format" in entry:
            lo = _norm_format(where, "min_format", entry["min_format"], False,
                              label=f"{at}.min_format")
        if "max_format" in entry:
            hi = _norm_format(where, "max_format", entry["max_format"], True,
                              label=f"{at}.max_format")
        if "formats" not in entry:
            for field in ("min_format", "max_format"):
                if field not in entry:
                    errors.append(
                        f"{where}: pack.mcmeta: {at}: overlay {field} is "
                        f"required (or use the legacy 'formats' field)")
        if lo and hi and lo[:2] > hi[:2]:
            errors.append(
                f"{where}: pack.mcmeta: {at}: overlay min_format "
                f"{entry['min_format']!r} is greater than overlay max_format "
                f"{entry['max_format']!r} (min_format > max_format)")
        if formats and lo and hi and formats != (lo[0], hi[0]):
            errors.append(
                f"{where}: pack.mcmeta: {at}: overlay formats "
                f"{entry['formats']!r} is inconsistent with overlay "
                f"min_format/max_format majors ({lo[0]}, {hi[0]})")


def _check_overlays(where: str, parsed, pack, entries) -> None:
    """Validate overlays wherever they appear (issue #59).

    Wiki shape: root ``overlays`` object with an ``entries`` array. The
    array shorthand (``overlays`` itself, or ``pack.overlays``) is
    validated the same way, so a malformed overlay fails in any placement
    instead of passing unchecked.
    """
    containers = []
    if "overlays" in parsed:
        containers.append(("overlays", parsed["overlays"]))
    if "overlays" in pack:
        containers.append(("pack.overlays", pack["overlays"]))
    for label, value in containers:
        if isinstance(value, dict):
            if "entries" not in value:
                errors.append(
                    f"{where}: pack.mcmeta: overlays {label}.entries is "
                    f"required and must be an array of overlay objects")
            else:
                _check_overlay_entries(
                    where, f"{label}.entries", value["entries"], entries)
        else:
            _check_overlay_entries(where, label, value, entries)


def _check_features(where: str, value) -> None:
    """Validate the optional root features section (wiki: features.enabled)."""
    if not isinstance(value, dict):
        errors.append(
            f"{where}: pack.mcmeta: features must be an object with an "
            f"'enabled' array of feature flag identifiers, got {value!r}")
        return
    enabled = value.get("enabled")
    if not isinstance(enabled, list):
        errors.append(
            f"{where}: pack.mcmeta: features.enabled must be an array of "
            f"feature flag identifiers, got {enabled!r}")
        return
    for index, flag in enumerate(enabled):
        if not isinstance(flag, str) or not FEATURE_FLAG_RE.fullmatch(flag):
            errors.append(
                f"{where}: pack.mcmeta: features.enabled[{index}] must be a "
                f"feature flag identifier ([namespace:]path with namespace "
                f"[a-z0-9_.-] and path [a-z0-9_./-]), got {flag!r}")


def _check_filter(where: str, value) -> None:
    """Validate the optional root filter section (wiki: filter.block).

    Pattern objects only need optional string ``namespace``/``path``
    fields: their regex validity (Java regex semantics) is out of scope,
    as the client compiles them.
    """
    if not isinstance(value, dict):
        errors.append(
            f"{where}: pack.mcmeta: filter must be an object with a 'block' "
            f"array of pattern objects, got {value!r}")
        return
    block = value.get("block")
    if not isinstance(block, list):
        errors.append(
            f"{where}: pack.mcmeta: filter.block must be an array of pattern "
            f"objects, got {block!r}")
        return
    for index, pattern in enumerate(block):
        at = f"filter.block[{index}]"
        if not isinstance(pattern, dict):
            errors.append(
                f"{where}: pack.mcmeta: {at} must be an object with optional "
                f"'namespace'/'path' regular expressions, got {pattern!r}")
            continue
        for field in ("namespace", "path"):
            if field in pattern and not isinstance(pattern[field], str):
                errors.append(
                    f"{where}: pack.mcmeta: {at}.{field} must be a string "
                    f"regular expression, got {pattern[field]!r}")


def _check_language(where: str, value) -> None:
    """Validate the optional root language section (wiki: language.<code>).

    The client codec requires string ``region`` and ``name`` and defaults
    ``bidirectional`` to false, so that field is only type-checked when
    present. Whether each language code has a matching lang file is out
    of scope.
    """
    if not isinstance(value, dict):
        errors.append(
            f"{where}: pack.mcmeta: language must be an object keyed by "
            f"language code, got {value!r}")
        return
    for code, entry in value.items():
        at = f"language.{code}"
        if not isinstance(entry, dict):
            errors.append(
                f"{where}: pack.mcmeta: {at} must be an object with string "
                f"'name' and 'region' and an optional boolean "
                f"'bidirectional', got {entry!r}")
            continue
        for field in ("name", "region"):
            if field not in entry:
                errors.append(f"{where}: pack.mcmeta: {at}.{field} is required")
            elif not isinstance(entry[field], str):
                errors.append(
                    f"{where}: pack.mcmeta: {at}.{field} must be a string, "
                    f"got {entry[field]!r}")
        if "bidirectional" in entry and type(entry["bidirectional"]) is not bool:
            errors.append(
                f"{where}: pack.mcmeta: {at}.bidirectional must be a boolean, "
                f"got {entry['bidirectional']!r}")


def check_pack_mcmeta(where: str, data: bytes, entries=()) -> None:
    """Validate one pack.mcmeta: pack.*, overlays, features, filter, language.

    Type-shape only, per the Wiki "pack.mcmeta" spec
    (https://minecraft.wiki/w/Pack.mcmeta). Out of scope: regex validity
    (Java regex semantics) of filter patterns, lang-file existence for
    language codes, and unknown keys inside each section.
    """
    parsed = _parse_json(data)
    if parsed is _UNPARSEABLE:
        return
    pack = parsed.get("pack") if isinstance(parsed, dict) else None
    if not isinstance(pack, dict):
        errors.append(f"{where}: pack.mcmeta: root object must contain a 'pack' object")
        return

    if "description" not in pack:
        errors.append(f"{where}: pack.mcmeta: pack.description is required")
    elif not isinstance(pack["description"], (str, list, dict)):
        errors.append(
            f"{where}: pack.mcmeta: pack.description must be a string, "
            f"array, or object (text component), got {pack['description']!r}")

    norms = {}
    has_min = "min_format" in pack
    has_max = "max_format" in pack
    # Legacy-style packs (pre-1.21.9) use only pack_format/supported_formats.
    # min_format/max_format are required only for the 1.21.9+ format system.
    legacy_style = (not has_min and not has_max and "pack_format" in pack)
    if not legacy_style:
        for field, is_max in (("min_format", False), ("max_format", True)):
            if field not in pack:
                errors.append(f"{where}: pack.mcmeta: pack.{field} is required")
            else:
                norms[field] = _norm_format(where, field, pack[field], is_max)
    else:
        # Synthesize lo/hi from pack_format for downstream checks.
        pf = pack.get("pack_format")
        if _is_int(pf) and pf >= 1:
            norms["min_format"] = (pf, 0, False)
            # Use supported_formats max if present, else pack_format.
            sf = pack.get("supported_formats")
            sf_norm = _norm_supported(where, sf) if sf is not None else None
            if sf_norm:
                norms["max_format"] = (sf_norm[1], ANY_MINOR, False)
            else:
                norms["max_format"] = (pf, 0, False)
    lo = norms.get("min_format")
    hi = norms.get("max_format")

    if lo and hi and lo[:2] > hi[:2]:
        errors.append(
            f"{where}: pack.mcmeta: pack.min_format {pack['min_format']!r} is "
            f"greater than pack.max_format {pack['max_format']!r} (min_format > max_format)")
    if hi and hi[0] > KNOWN_MAX_MAJOR:
        errors.append(
            f"{where}: pack.mcmeta: pack.max_format {pack['max_format']!r} over-promises: "
            f"exceeds the known resource pack format ceiling {KNOWN_MAX_MAJOR}."
            f"{KNOWN_MAX_MINOR} (Java Edition 26.4)")
    elif hi and hi[2] and hi[0] == KNOWN_MAX_MAJOR and hi[1] > KNOWN_MAX_MINOR:
        errors.append(
            f"{where}: pack.mcmeta: pack.max_format {pack['max_format']!r} over-promises: "
            f"exceeds the known resource pack format ceiling {KNOWN_MAX_MAJOR}.{KNOWN_MAX_MINOR} "
            f"(Java Edition 26.4)")
    if lo and lo[0] > KNOWN_MAX_MAJOR:
        errors.append(
            f"{where}: pack.mcmeta: pack.min_format {pack['min_format']!r} exceeds the known "
            f"resource pack format ceiling {KNOWN_MAX_MAJOR} (Java Edition 26.4)")

    # Deprecated fields: required only when old formats (< 65) are supported.
    supports_old = lo[0] < OLD_FORMAT_MAX_MAJOR if lo else None
    supported = None
    if "supported_formats" in pack:
        supported = _norm_supported(where, pack["supported_formats"])
        if supported and supported[0] > supported[1]:
            errors.append(
                f"{where}: pack.mcmeta: pack.supported_formats {pack['supported_formats']!r} "
                f"has min_inclusive greater than max_inclusive")
        if supports_old is False:
            errors.append(
                f"{where}: pack.mcmeta: pack.supported_formats must be absent when "
                f"min_format major >= {OLD_FORMAT_MAX_MAJOR} (pack does not support old formats)")
        if supported and lo and hi and supported != (lo[0], hi[0]):
            errors.append(
                f"{where}: pack.mcmeta: pack.supported_formats {pack['supported_formats']!r} "
                f"is inconsistent with pack.min_format/pack.max_format majors "
                f"({lo[0]}, {hi[0]}); supported_formats must match the min/max majors")
    elif supports_old and not legacy_style:
        errors.append(
            f"{where}: pack.mcmeta: pack.supported_formats is required when min_format "
            f"major < {OLD_FORMAT_MAX_MAJOR} (pack supports old resource pack formats)")

    if "pack_format" in pack:
        pf = pack["pack_format"]
        if not _is_int(pf) or pf < 1:
            errors.append(
                f"{where}: pack.mcmeta: pack.pack_format must be an integer, got {pf!r}")
        else:
            if lo and hi and not (lo[0] <= pf <= hi[0]):
                errors.append(
                    f"{where}: pack.mcmeta: pack.pack_format {pf} is outside the "
                    f"min_format/max_format major range ({lo[0]}, {hi[0]})")
            if supported and not (supported[0] <= pf <= supported[1]):
                errors.append(
                    f"{where}: pack.mcmeta: pack.pack_format {pf} is not contained in "
                    f"pack.supported_formats {pack['supported_formats']!r}")
    elif supports_old and not legacy_style:
        errors.append(
            f"{where}: pack.mcmeta: pack.pack_format is required when min_format "
            f"major < {OLD_FORMAT_MAX_MAJOR} (pack supports old resource pack formats)")

    _check_overlays(where, parsed, pack, entries)
    for section, check in (
            ("features", _check_features),
            ("filter", _check_filter),
            ("language", _check_language)):
        if section in parsed:
            check(where, parsed[section])

    if lo:
        floor, why = None, ""
        for prefix, minimum, reason in FEATURE_FLOORS:
            if any(name.startswith(prefix) for name in entries) and (
                    floor is None or minimum > floor):
                floor, why = minimum, reason
        if floor is not None and lo[0] < floor:
            declared = pack.get('min_format', pack.get('pack_format'))
            warnings.append(
                f"{where}: pack.mcmeta: declared min format {declared!r} is below the "
                f"pack's feature floor {floor} ({why})")


def _check_sound_event_scalars(where: str, name: str, event: str,
                               definition: dict) -> None:
    if "replace" in definition and type(definition["replace"]) is not bool:
        errors.append(
            f"{where}: {name}: sounds.json sound event {event!r}: "
            f"'replace' must be a boolean, got {definition['replace']!r}")
    if "subtitle" in definition and not isinstance(definition["subtitle"], str):
        errors.append(
            f"{where}: {name}: sounds.json sound event {event!r}: "
            f"'subtitle' must be a string, got {definition['subtitle']!r}")


def _check_sound_entry_scalars(where: str, name: str, event: str,
                               entry: dict) -> None:
    for field in ("volume", "pitch"):
        if field in entry and not _is_number(entry[field]):
            errors.append(
                f"{where}: {name}: sounds.json sound event {event!r}: "
                f"sound entry {entry!r}: '{field}' must be a number, "
                f"got {entry[field]!r}")
    if "weight" in entry and not _is_int(entry["weight"]):
        errors.append(
            f"{where}: {name}: sounds.json sound event {event!r}: "
            f"sound entry {entry!r}: 'weight' must be an integer, "
            f"got {entry['weight']!r}")
    if "stream" in entry and type(entry["stream"]) is not bool:
        errors.append(
            f"{where}: {name}: sounds.json sound event {event!r}: "
            f"sound entry {entry!r}: 'stream' must be a boolean, "
            f"got {entry['stream']!r}")
    if "attenuation_distance" in entry:
        value = entry["attenuation_distance"]
        if not _is_int(value):
            errors.append(
                f"{where}: {name}: sounds.json sound event {event!r}: "
                f"sound entry {entry!r}: 'attenuation_distance' must be "
                f"an integer, got {value!r}")
        elif value == 0:
            errors.append(
                f"{where}: {name}: sounds.json sound event {event!r}: "
                f"sound entry {entry!r}: 'attenuation_distance' cannot "
                f"be 0, got {value!r}")
        elif not -(2**31) <= value <= 2**31 - 1:
            errors.append(
                f"{where}: {name}: sounds.json sound event {event!r}: "
                f"sound entry {entry!r}: 'attenuation_distance' {value!r} "
                f"exceeds the signed 32-bit integer limit "
                f"(expected {-(2**31)} to {2**31 - 1})")
    if "preload" in entry and type(entry["preload"]) is not bool:
        errors.append(
            f"{where}: {name}: sounds.json sound event {event!r}: "
            f"sound entry {entry!r}: 'preload' must be a boolean, "
            f"got {entry['preload']!r}")


def check_sounds(where: str, entries: dict) -> None:
    """entries: name -> bytes for one pack (zip contents or loose tree)."""
    # Events defined per namespace by the sounds.json files in this pack,
    # for resolving type:event references. Only correctly located files
    # count (Minecraft ignores the rest). A namespace with no parseable
    # sounds.json here defines its events elsewhere (vanilla or another
    # pack), so references into it cannot be checked and are not errors.
    defined_events = {}
    for name in entries:
        parts = name.split("/")
        if (len(parts) == 3 and parts[0] == "assets" and parts[1]
                and parts[2].lower() == "sounds.json"):
            parsed_ns = _parse_json(entries[name])
            if isinstance(parsed_ns, dict):
                defined_events[parts[1]] = set(parsed_ns)
    for name in sorted(entries):
        if name.rsplit("/", 1)[-1].lower() != "sounds.json":
            continue
        parts = name.split("/")
        if not (len(parts) == 3 and parts[0] == "assets" and parts[1]):
            errors.append(
                f"{where}: {name}: sounds.json in wrong location — Minecraft only reads "
                f"assets/<namespace>/sounds.json and ignores this file")
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(f"{where}: {name}: sounds.json root must be an object")
            continue
        for event, definition in parsed.items():
            if SOUND_EVENT_KEY_RE.fullmatch(event) is None:
                errors.append(
                    f"{where}: {name}: sounds.json sound event {event!r} is "
                    f"not a valid resource location (expected [namespace:]path "
                    f"with namespace [a-z0-9_.-] and path [a-z0-9_./-])")
            if not isinstance(definition, dict):
                errors.append(
                    f"{where}: {name}: sounds.json sound event {event!r} must be an object")
                continue
            _check_sound_event_scalars(where, name, event, definition)
            sounds = definition.get("sounds", [])
            if not isinstance(sounds, list):
                errors.append(
                    f"{where}: {name}: sounds.json sound event {event!r}: "
                    f"'sounds' must be an array")
                continue
            for entry in sounds:
                if isinstance(entry, dict):
                    _check_sound_entry_scalars(where, name, event, entry)
                    entry_type = entry.get("type", "file")
                    if entry_type not in ("file", "event"):
                        errors.append(
                            f"{where}: {name}: sounds.json sound event {event!r}: "
                            f"sound entry {entry!r} has invalid 'type' {entry_type!r} "
                            f"(must be 'file' or 'event')")
                        continue
                    ref = entry.get("name")
                    if not isinstance(ref, str) or not ref:
                        errors.append(
                            f"{where}: {name}: sounds.json sound event {event!r}: "
                            f"sound entry {entry!r} has no string 'name'")
                        continue
                    if entry_type == "event":
                        # Names another sound event, not a file. Resolve it
                        # when the target namespace's sounds.json is in this
                        # pack (bare names default to the minecraft
                        # namespace, as for file references below).
                        if ":" in ref:
                            ns, path = ref.split(":", 1)
                        else:
                            ns, path = "minecraft", ref
                        if ns in defined_events and path not in defined_events[ns]:
                            errors.append(
                                f"{where}: {name}: sounds.json references unresolved "
                                f"sound event {ref!r} (sound event {event!r}) — expected "
                                f"{path!r} in assets/{ns}/sounds.json")
                        continue
                elif isinstance(entry, str):
                    ref = entry
                else:
                    errors.append(
                        f"{where}: {name}: sounds.json sound event {event!r}: "
                        f"malformed sound entry {entry!r}")
                    continue
                if ":" in ref:
                    ns, path = ref.split(":", 1)
                else:
                    ns, path = "minecraft", ref
                expected = f"assets/{ns}/sounds/{path}.ogg"
                if expected not in entries:
                    errors.append(
                        f"{where}: {name}: sounds.json references unresolved sound {ref!r} "
                        f"(sound event {event!r}) — expected {expected}")


def png_dims(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def check_png_mcmeta(where: str, entries: dict) -> None:
    """entries: name -> bytes for one pack (zip contents or loose tree)."""
    for name in sorted(entries):
        if not name.lower().endswith(".png.mcmeta"):
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(f"{where}: {name}: texture mcmeta root must be an object")
            continue
        # Orphan check (issue #71): the sibling .png must ship in the same
        # pack. Reported here, after the parse/root guards above, so an
        # unparseable mcmeta is not double-reported; the animation type
        # checks below still run (dimension checks skip without a sibling).
        sibling = name[:-len(".mcmeta")]
        if sibling not in entries:
            errors.append(
                f"{where}: {name}: orphan .png.mcmeta — sibling PNG "
                f"{sibling} is missing from the pack")
        # Texture section (issue #109): blur/clamp are booleans in the
        # client; wrong-typed values fail deserialization and the texture
        # silently loses the behaviour. Checked independently of the
        # animation branch below, which a texture-only file would skip.
        # mipmap_strategy (enum string, default auto) and alpha_cutoff_bias
        # (float, default 0) are the section's other client fields (issue
        # #148): a wrong type or unknown strategy drops the whole section
        # the same way. Unknown keys inside texture are out of scope (as
        # for animation).
        if "texture" in parsed:
            texture = parsed["texture"]
            if not isinstance(texture, dict):
                errors.append(
                    f"{where}: {name}: texture must be an object, "
                    f"got {texture!r}")
            else:
                for field in ("blur", "clamp"):
                    if field in texture and type(texture[field]) is not bool:
                        errors.append(
                            f"{where}: {name}: texture.{field} must be a "
                            f"boolean, got {texture[field]!r}")
                if "mipmap_strategy" in texture:
                    strategy = texture["mipmap_strategy"]
                    if (not isinstance(strategy, str)
                            or strategy not in MIPMAP_STRATEGIES):
                        errors.append(
                            f"{where}: {name}: texture.mipmap_strategy must be "
                            f"one of {', '.join(MIPMAP_STRATEGIES)}, "
                            f"got {strategy!r}")
                if ("alpha_cutoff_bias" in texture
                        and not _is_number(texture["alpha_cutoff_bias"])):
                    errors.append(
                        f"{where}: {name}: texture.alpha_cutoff_bias must be a "
                        f"number, got {texture['alpha_cutoff_bias']!r}")
        if "animation" not in parsed:
            continue
        anim = parsed["animation"]
        if not isinstance(anim, dict):
            errors.append(
                f"{where}: {name}: animation must be an object, got {anim!r}")
            continue

        if "interpolate" in anim and type(anim["interpolate"]) is not bool:
            errors.append(
                f"{where}: {name}: animation.interpolate must be a boolean, "
                f"got {anim['interpolate']!r}")

        if "frametime" in anim:
            frametime = anim["frametime"]
            if not _is_int(frametime) or frametime < 1:
                errors.append(
                    f"{where}: {name}: animation.frametime must be a positive "
                    f"integer, got {frametime!r}")

        frame_dims = {}
        dims_bad = False
        for field in ("width", "height"):
            if field not in anim:
                continue
            value = anim[field]
            if not _is_int(value) or value < 1:
                errors.append(
                    f"{where}: {name}: animation.{field} must be a positive "
                    f"integer, got {value!r}")
                dims_bad = True
            else:
                frame_dims[field] = value

        # Effective frame size against the sibling PNG (wiki defaults:
        # width defaults to the image height if height is defined, or the
        # smaller dimension if it is not; height defaults to the image width
        # if width is defined, or the smaller dimension). Dimension-dependent
        # checks are skipped when there is no usable sibling PNG (the orphan
        # itself was already reported above).
        dims = png_dims(entries[sibling]) if sibling in entries else None
        frame_count = None
        if dims is not None and not dims_bad and dims[0] > 0 and dims[1] > 0:
            img_w, img_h = dims
            if "width" in frame_dims and "height" in frame_dims:
                frame_w, frame_h = frame_dims["width"], frame_dims["height"]
            elif "width" in frame_dims:
                frame_w, frame_h = frame_dims["width"], img_w
            elif "height" in frame_dims:
                frame_w, frame_h = img_h, frame_dims["height"]
            else:
                frame_w = frame_h = min(img_w, img_h)
            if img_w % frame_w or img_h % frame_h:
                errors.append(
                    f"{where}: {name}: animation frame size "
                    f"{frame_w}x{frame_h} (width={anim.get('width')!r}, "
                    f"height={anim.get('height')!r}) does not divide the PNG "
                    f"dimensions {img_w}x{img_h}")
            else:
                frame_count = (img_w // frame_w) * (img_h // frame_h)

        if "frames" not in anim:
            continue
        frames = anim["frames"]
        if not isinstance(frames, list):
            errors.append(
                f"{where}: {name}: animation.frames must be an array, "
                f"got {frames!r}")
            continue
        if not frames:
            errors.append(
                f"{where}: {name}: animation.frames must contain at least "
                "one frame")
            continue

        def _range_error(pos, index):
            if frame_count is not None:
                errors.append(
                    f"{where}: {name}: animation.frames[{pos}] index "
                    f"{index!r} out of range for {frame_count} frame(s)")
            else:
                errors.append(
                    f"{where}: {name}: animation.frames[{pos}] index "
                    f"{index!r} out of range (negative)")

        for pos, entry in enumerate(frames):
            if _is_int(entry):
                if entry < 0 or (frame_count is not None and entry >= frame_count):
                    _range_error(pos, entry)
            elif isinstance(entry, dict):
                # A missing index defaults to the entry's position and a
                # missing time to frametime (AnimationMetadataSection.Frame).
                if "index" in entry:
                    index = entry["index"]
                    if not _is_int(index):
                        errors.append(
                            f"{where}: {name}: animation.frames[{pos}].index "
                            f"must be an integer, got {index!r}")
                    elif index < 0 or (frame_count is not None
                                       and index >= frame_count):
                        _range_error(pos, index)
                elif frame_count is not None and pos >= frame_count:
                    _range_error(pos, pos)
                if "time" in entry:
                    time = entry["time"]
                    if not _is_int(time) or time < 1:
                        errors.append(
                            f"{where}: {name}: animation.frames[{pos}].time "
                            f"must be a positive integer, got {time!r}")
            else:
                errors.append(
                    f"{where}: {name}: animation.frames[{pos}] must be an "
                    f"integer or an object with index/time, got {entry!r}")


def check_mcmeta_names(where: str, entries: dict) -> None:
    """Every .mcmeta must be one the client reads (issue #141).

    entries: name -> bytes for one pack (zip contents or loose tree).

    The client associates texture metadata by exact name
    (<texture>.png.mcmeta beside the texture) and reads pack.mcmeta at the
    pack root (overlay directories may conventionally carry their own).
    Any other .mcmeta name is never looked up - valid JSON or not - so it
    is reported as an error instead of silently ignored. Checked on the
    lowercased name, like the .png.mcmeta checks above.
    """
    for name in sorted(entries):
        lower = name.lower()
        if not lower.endswith(".mcmeta"):
            continue
        if lower.endswith(".png.mcmeta"):
            continue
        if lower.rsplit("/", 1)[-1] == "pack.mcmeta":
            continue
        errors.append(
            f"{where}: {name}: stray .mcmeta entry - the client only reads "
            f"pack.mcmeta and <texture>.png.mcmeta, so this file is never used")


# Known minecraft:* item model types (wiki "Items model definition").
ITEM_MODEL_TYPES = frozenset({
    "minecraft:model", "minecraft:composite", "minecraft:condition",
    "minecraft:select", "minecraft:range_dispatch", "minecraft:empty",
    "minecraft:bundle/selected_item", "minecraft:special",
})
# Known atlas source types, bare (after stripping an optional
# "minecraft:" prefix) (wiki "Atlas").
ATLAS_SOURCE_TYPES = frozenset({
    "directory", "single", "filter", "unstitch", "paletted_permutations",
})
# Known special-model subtypes and their required fields (wiki
# "Items model definition" 2.8, shipped-shape table).
SPECIAL_MODEL_TYPES = frozenset({
    "banner", "bell", "book", "chest", "conduit",
    "copper_golem_statue", "decorated_pot", "end_cube", "head",
    "player_head", "shield", "shulker_box", "trident",
})
SPECIAL_MODEL_REQUIRED = {
    "banner": "color",
    "chest": "texture",
    "head": "kind",
    "shulker_box": "texture",
}


def _is_definition_path(name: str, category: str) -> bool:
    """assets/<namespace>/<category>/.../*.json (any namespace, any depth)."""
    parts = name.split("/")
    return (len(parts) >= 4 and parts[0] == "assets" and bool(parts[1])
            and parts[2] == category and parts[-1].lower().endswith(".json"))


def check_items(where: str, entries: dict) -> None:
    """entries: name -> bytes for one pack (zip contents or loose tree)."""
    for name in sorted(entries):
        if not _is_definition_path(name, "items"):
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(
                f"{where}: {name}: items definition root must be an object, "
                f"got {parsed!r}")
            continue
        model = parsed.get("model")
        if not isinstance(model, dict):
            errors.append(
                f"{where}: {name}: items definition 'model' must be an "
                f"object, got {model!r}")
            continue
        mtype = model.get("type")
        if not isinstance(mtype, str):
            errors.append(
                f"{where}: {name}: items definition model.type must be a "
                f"string, got {mtype!r}")
            continue
        if mtype not in ITEM_MODEL_TYPES:
            errors.append(
                f"{where}: {name}: items definition model.type {mtype!r} "
                f"is not a known minecraft:* item model type "
                f"({', '.join(sorted(ITEM_MODEL_TYPES))})")
            continue
        if mtype == "minecraft:model":
            inner = model.get("model")
            if not isinstance(inner, str):
                errors.append(
                    f"{where}: {name}: items definition minecraft:model "
                    f"'model' field must be a string, got {inner!r}")
        elif mtype == "minecraft:special":
            base = model.get("base")
            if not isinstance(base, str):
                errors.append(
                    f"{where}: {name}: items definition minecraft:special "
                    f"'base' must be a string, got {base!r}")
            nested = model.get("model")
            if not isinstance(nested, dict):
                errors.append(
                    f"{where}: {name}: items definition minecraft:special "
                    f"'model' must be an object with a string 'type', "
                    f"got {nested!r}")
            elif not isinstance(nested.get("type"), str):
                errors.append(
                    f"{where}: {name}: items definition minecraft:special "
                    f"nested model.type must be a string, "
                    f"got {nested.get('type')!r}")
            else:
                nested_type = nested["type"]
                bare_nested = (nested_type[len("minecraft:"):]
                               if nested_type.startswith("minecraft:")
                               else nested_type)
                if bare_nested not in SPECIAL_MODEL_TYPES:
                    errors.append(
                        f"{where}: {name}: items definition "
                        f"minecraft:special nested model.type {nested_type!r} "
                        f"is not a known special model type "
                        f"({', '.join(sorted(SPECIAL_MODEL_TYPES))})")
                else:
                    required = SPECIAL_MODEL_REQUIRED.get(bare_nested)
                    if required is not None:
                        if required not in nested:
                            errors.append(
                                f"{where}: {name}: items definition "
                                f"minecraft:special nested {bare_nested} "
                                f"requires string '{required}'")
                        elif not isinstance(nested[required], str):
                            errors.append(
                                f"{where}: {name}: items definition "
                                f"minecraft:special nested {bare_nested} "
                                f"'{required}' must be a string, "
                                f"got {nested[required]!r}")
        elif mtype == "minecraft:select":
            prop = model.get("property")
            if not isinstance(prop, str):
                errors.append(
                    f"{where}: {name}: items definition minecraft:select "
                    f"'property' must be a string, got {prop!r}")
            cases = model.get("cases")
            if not isinstance(cases, list):
                errors.append(
                    f"{where}: {name}: items definition minecraft:select "
                    f"'cases' must be a list, got {cases!r}")
            else:
                for pos, case in enumerate(cases):
                    case_label = f"minecraft:select cases[{pos}]"
                    if not isinstance(case, dict):
                        errors.append(
                            f"{where}: {name}: items definition "
                            f"{case_label} must be an "
                            f"object, got {case!r}")
                        continue
                    if "when" not in case:
                        errors.append(
                            f"{where}: {name}: items definition "
                            f"{case_label}: 'when' is required")
                    elif not isinstance(case["when"], (str, list)):
                        errors.append(
                            f"{where}: {name}: items definition "
                            f"{case_label}: 'when' must be a string or list, "
                            f"got {case['when']!r}")
                    if "model" not in case:
                        errors.append(
                            f"{where}: {name}: items definition "
                            f"{case_label}: 'model' is required")
                    elif not isinstance(case["model"], dict):
                        errors.append(
                            f"{where}: {name}: items definition "
                            f"{case_label}: 'model' must be an object, "
                            f"got {case['model']!r}")


def check_equipment(where: str, entries: dict) -> None:
    """entries: name -> bytes for one pack (zip contents or loose tree)."""
    shipped_names = _shipped_texture_basename(entries)
    for name in sorted(entries):
        if not _is_definition_path(name, "equipment"):
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(
                f"{where}: {name}: equipment definition root must be an "
                f"object, got {parsed!r}")
            continue
        if "layers" not in parsed:
            continue
        layers = parsed["layers"]
        if not isinstance(layers, dict):
            errors.append(
                f"{where}: {name}: equipment definition 'layers' must be "
                f"an object, got {layers!r}")
            continue
        for layer_key, layer_value in layers.items():
            if not isinstance(layer_value, list):
                errors.append(
                    f"{where}: {name}: equipment definition "
                    f"layers[{layer_key!r}] must be a list, "
                    f"got {layer_value!r}")
                continue
            for pos, layer in enumerate(layer_value):
                at = f"layers[{layer_key!r}][{pos}]"
                if not isinstance(layer, dict):
                    errors.append(
                        f"{where}: {name}: equipment definition {at} "
                        f"must be an object, got {layer!r}")
                    continue
                if not isinstance(layer.get("texture"), str):
                    errors.append(
                        f"{where}: {name}: equipment definition {at}: "
                        f"'texture' must be a string, "
                        f"got {layer.get('texture')!r}")
                else:
                    _check_shipped_texture_ref(
                        where, name, at, layer["texture"], entries,
                        "equipment definition", shipped_names)
                if "dyeable" in layer:
                    dyeable = layer["dyeable"]
                    if not isinstance(dyeable, dict):
                        errors.append(
                            f"{where}: {name}: equipment definition {at}: "
                            f"'dyeable' must be an object, got {dyeable!r}")
                    elif ("color_when_undyed" in dyeable
                          and not _is_int(dyeable["color_when_undyed"])):
                        errors.append(
                            f"{where}: {name}: equipment definition {at}: "
                            f"'color_when_undyed' must be an integer, "
                            f"got {dyeable['color_when_undyed']!r}")
                if ("use_player_texture" in layer
                        and type(layer["use_player_texture"]) is not bool):
                    errors.append(
                        f"{where}: {name}: equipment definition {at}: "
                        f"'use_player_texture' must be a boolean, "
                        f"got {layer['use_player_texture']!r}")


def _shipped_texture_basename(entries: dict) -> dict:
    """Map texture basename -> shipped PNG paths, per namespace.

    A resource location whose basename matches a shipped texture under a
    different path is an override the pack cannot afford to lose: the
    client resolves the bare name independently, so if it is missing the
    shipped art is silently ignored in favour of vanilla (issue #289).
    """
    by_name = {}
    for path in entries:
        if not path.startswith("assets/") or not path.endswith(".png"):
            continue
        parts = path.split("/")
        if len(parts) < 4 or parts[2] != "textures":
            continue
        by_name.setdefault((parts[1], parts[-1][:-4]), []).append(path)
    return by_name


def _check_shipped_texture_ref(where: str, name: str, at: str, ref: str,
                               entries: dict, kind: str,
                               shipped_names: dict) -> None:
    """Flag an overridden texture name that does not resolve in-pack.

    Only references whose basename matches a shipped PNG in the same
    namespace are checked: generated sprites (`trim_base`) and textures
    a lower pack legitimately supplies are left alone, per issue #20.
    When the basename does match, the reference is a custom override and
    must resolve to a real PNG here or the client falls back to vanilla
    art (issues #266, #289).
    """
    paths = _texture_reference_paths(ref, palette=False)
    if any(path in entries for path in paths):
        return
    ns, _, path = ref.partition(":")
    if not path:
        ns, path = "minecraft", ns
    if (ns, path.rsplit("/", 1)[-1]) not in shipped_names:
        return
    errors.append(
        f"{where}: {name}: {kind} {at}: texture {ref!r} does not resolve "
        f"to a texture in this pack (expected {' or '.join(paths)})")


def _texture_reference_paths(ref: str, *, palette: bool) -> list:
    """Candidate texture entry paths for an atlas resource location.

    Resource locations default to the minecraft namespace and resolve to
    assets/<namespace>/textures/<path>.png. Palette textures additionally
    accept the 26.3+ textures/palettes/ location: the pack supports both
    sides of that move.
    """
    ns, _, path = ref.partition(":")
    if not path:
        ns, path = "minecraft", ns
    paths = [f"assets/{ns}/textures/{path}.png"]
    if palette:
        paths.append(f"assets/{ns}/textures/palettes/{path}.png")
    return paths


def _check_paletted_texture_ref(where: str, name: str, at: str, field: str,
                               ref, entries: dict, *, palette: bool) -> None:
    """A paletted_permutations input must be a texture this pack ships.

    The source derives its sprites from these inputs, so a reference the
    pack does not ship cannot load from here (and if it resolves from a
    lower pack, this source is only a duplicate of that pack's). Other
    atlas reference types are not checked: they add an already-named
    sprite, which a lower pack may legitimately provide (issue #20).
    """
    if not isinstance(ref, str):
        return  # already reported as a type error
    paths = _texture_reference_paths(ref, palette=palette)
    if not any(path in entries for path in paths):
        errors.append(
            f"{where}: {name}: atlas definition {at} paletted_permutations: "
            f"{field} {ref!r} does not resolve to a texture in this pack "
            f"(expected {' or '.join(paths)})")


def check_atlases(where: str, entries: dict) -> None:
    """entries: name -> bytes for one pack (zip contents or loose tree)."""
    shipped_names = _shipped_texture_basename(entries)
    for name in sorted(entries):
        if not _is_definition_path(name, "atlases"):
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(
                f"{where}: {name}: atlas definition root must be an "
                f"object, got {parsed!r}")
            continue
        sources = parsed.get("sources")
        if not isinstance(sources, list):
            errors.append(
                f"{where}: {name}: atlas definition 'sources' must be a "
                f"list, got {sources!r}")
            continue
        for pos, source in enumerate(sources):
            at = f"sources[{pos}]"
            if not isinstance(source, dict):
                errors.append(
                    f"{where}: {name}: atlas definition {at} must be an "
                    f"object, got {source!r}")
                continue
            stype = source.get("type")
            if not isinstance(stype, str):
                errors.append(
                    f"{where}: {name}: atlas definition {at}: 'type' "
                    f"must be a string, got {stype!r}")
                continue
            bare = (stype[len("minecraft:"):]
                    if stype.startswith("minecraft:") else stype)
            if bare not in ATLAS_SOURCE_TYPES:
                errors.append(
                    f"{where}: {name}: atlas definition {at}: 'type' "
                    f"{stype!r} is not a known atlas source type "
                    f"({', '.join(sorted(ATLAS_SOURCE_TYPES))})")
                continue
            if bare == "directory":
                for field in ("source", "prefix"):
                    if not isinstance(source.get(field), str):
                        errors.append(
                            f"{where}: {name}: atlas definition {at} "
                            f"directory: '{field}' must be a string, "
                            f"got {source.get(field)!r}")
            elif bare == "filter":
                for field in ("namespace", "path"):
                    if field in source and not isinstance(source[field], str):
                        errors.append(
                            f"{where}: {name}: atlas definition {at} "
                            f"filter: '{field}' must be a string, "
                            f"got {source[field]!r}")
            elif bare == "single":
                if not isinstance(source.get("resource"), str):
                    errors.append(
                        f"{where}: {name}: atlas definition {at} single: "
                        f"'resource' must be a string, "
                        f"got {source.get('resource')!r}")
                else:
                    _check_shipped_texture_ref(
                        where, name, f"{at} single",
                        source["resource"], entries,
                        "atlas definition", shipped_names)
                if "sprite" in source and not isinstance(source["sprite"], str):
                    errors.append(
                        f"{where}: {name}: atlas definition {at} single: "
                        f"'sprite' must be a string, "
                        f"got {source['sprite']!r}")
            elif bare == "paletted_permutations":
                if "separator" in source and not isinstance(source["separator"], str):
                    errors.append(
                        f"{where}: {name}: atlas definition {at} "
                        f"paletted_permutations: 'separator' must be a "
                        f"string, got {source['separator']!r}")
                if not isinstance(source.get("palette_key"), str):
                    errors.append(
                        f"{where}: {name}: atlas definition {at} "
                        f"paletted_permutations: 'palette_key' must be a "
                        f"string, got {source.get('palette_key')!r}")
                else:
                    _check_paletted_texture_ref(
                        where, name, at, "'palette_key'",
                        source["palette_key"], entries, palette=True)
                if not isinstance(source.get("permutations"), dict):
                    errors.append(
                        f"{where}: {name}: atlas definition {at} "
                        f"paletted_permutations: 'permutations' must be an "
                        f"object, got {source.get('permutations')!r}")
                else:
                    for key, value in source["permutations"].items():
                        if not isinstance(value, str):
                            errors.append(
                                f"{where}: {name}: atlas definition {at} "
                                f"paletted_permutations: 'permutations'"
                                f"[{key!r}] must be a string, "
                                f"got {value!r}")
                        else:
                            _check_paletted_texture_ref(
                                where, name, at, f"'permutations'[{key!r}]",
                                value, entries, palette=True)
                if not isinstance(source.get("textures"), list):
                    errors.append(
                        f"{where}: {name}: atlas definition {at} "
                        f"paletted_permutations: 'textures' must be a "
                        f"list, got {source.get('textures')!r}")
                else:
                    for tpos, texture in enumerate(source["textures"]):
                        if not isinstance(texture, str):
                            errors.append(
                                f"{where}: {name}: atlas definition {at} "
                                f"paletted_permutations: 'textures'"
                                f"[{tpos}] must be a string, "
                                f"got {texture!r}")
                        else:
                            _check_paletted_texture_ref(
                                where, name, at, f"'textures'[{tpos}]",
                                texture, entries, palette=False)


def _check_blockstate_variant(where: str, name: str, label: str, value) -> None:
    if not isinstance(value, dict):
        errors.append(
            f"{where}: {name}: blockstate {label} must be an object, "
            f"got {value!r}")
        return
    if "model" not in value:
        errors.append(
            f"{where}: {name}: blockstate {label}: 'model' is required "
            f"and must be a string")
    elif not isinstance(value["model"], str) or not value["model"]:
        errors.append(
            f"{where}: {name}: blockstate {label}: 'model' must be a "
            f"string, got {value['model']!r}")
    for field in ("x", "y", "z"):
        if field not in value:
            continue
        if not _is_number(value[field]):
            errors.append(
                f"{where}: {name}: blockstate {label}: '{field}' must be "
                f"a number, got {value[field]!r}")
        elif value[field] % 90 != 0:
            errors.append(
                f"{where}: {name}: blockstate {label}: '{field}' must be "
                f"a multiple of 90, got {value[field]!r}")
    if "uvlock" in value and type(value["uvlock"]) is not bool:
        errors.append(
            f"{where}: {name}: blockstate {label}: 'uvlock' must be a "
            f"boolean, got {value['uvlock']!r}")
    if "weight" in value:
        weight = value["weight"]
        if not _is_int(weight) or weight <= 0:
            errors.append(
                f"{where}: {name}: blockstate {label}: 'weight' must be "
                f"a positive integer, got {weight!r}")


def _check_blockstate_variant_key(where: str, name: str, key) -> None:
    """Validate the syntax of a variants key (issue #162)."""
    if key == "":
        return
    if not isinstance(key, str):
        errors.append(
            f"{where}: {name}: blockstate variant key {key!r} must be a "
            f"string")
        return
    seen = set()
    for part in key.split(","):
        if part.count("=") != 1:
            errors.append(
                f"{where}: {name}: blockstate variant key {key!r}: "
                f"malformed property=value part {part!r}")
            return
        prop, value = part.split("=", 1)
        if not prop or not value:
            errors.append(
                f"{where}: {name}: blockstate variant key {key!r}: "
                f"property and value must be non-empty")
            return
        if prop in seen:
            errors.append(
                f"{where}: {name}: blockstate variant key {key!r}: "
                f"repeated property {prop!r}")
            return
        seen.add(prop)


def _check_blockstate_variant_value(where: str, name: str, label: str,
                                    value) -> None:
    """One variant: a variant object, or a non-empty array of them."""
    if isinstance(value, dict):
        _check_blockstate_variant(where, name, label, value)
    elif isinstance(value, list):
        if not value:
            errors.append(
                f"{where}: {name}: blockstate {label} must be a non-empty "
                f"array of variant objects, got {value!r}")
            return
        for index, entry in enumerate(value):
            _check_blockstate_variant(
                where, name, f"{label}[{index}]", entry)
    else:
        errors.append(
            f"{where}: {name}: blockstate {label} must be an object or a "
            f"non-empty array of variant objects, got {value!r}")


def check_blockstates(where: str, entries: dict) -> None:
    """Blockstates definitions (issue #105): exactly one of variants/multipart.

    entries: name -> bytes for one pack (zip contents or loose tree).
    Per the Wiki "Blockstates definition" spec
    (https://minecraft.wiki/w/Blockstates_definition): the root is an
    object with exactly one of "variants"/"multipart"; "variants" is an
    object whose values are variant objects or non-empty arrays of them,
    each requiring a string "model" with numeric "x"/"y"/"z" rotations
    that are multiples of 90 and a boolean "uvlock" when present;
    "multipart" is an array of objects each
    requiring "apply" in that same variant shape (the wiki allows "apply"
    to be one model object or an array of them), with "when" required
    only to be an object when present. Condition semantics inside "when"
    and model-reference resolution (models/ files) are out of scope.
    """
    for name in sorted(entries):
        parts = name.split("/")
        if not (len(parts) == 4 and parts[0] == "assets" and parts[1]
                and parts[2] == "blockstates"
                and parts[3].lower().endswith(".json") and parts[3][:-5]):
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(
                f"{where}: {name}: blockstate root must be an object, "
                f"got {parsed!r}")
            continue
        has_variants = "variants" in parsed
        has_multipart = "multipart" in parsed
        if has_variants == has_multipart:
            errors.append(
                f"{where}: {name}: blockstate root must contain exactly "
                f"one of 'variants' or 'multipart', got keys "
                f"{sorted(parsed)!r}")
            continue
        if has_variants:
            variants = parsed["variants"]
            if not isinstance(variants, dict):
                errors.append(
                    f"{where}: {name}: blockstate 'variants' must be an "
                    f"object, got {variants!r}")
                continue
            for variant, value in variants.items():
                _check_blockstate_variant_key(where, name, variant)
                _check_blockstate_variant_value(
                    where, name, f"variant {variant!r}", value)
        else:
            multipart = parsed["multipart"]
            if not isinstance(multipart, list):
                errors.append(
                    f"{where}: {name}: blockstate 'multipart' must be an "
                    f"array, got {multipart!r}")
                continue
            for index, case in enumerate(multipart):
                label = f"multipart[{index}]"
                if not isinstance(case, dict):
                    errors.append(
                        f"{where}: {name}: blockstate {label} must be an "
                        f"object, got {case!r}")
                    continue
                if "when" in case and not isinstance(case["when"], dict):
                    errors.append(
                        f"{where}: {name}: blockstate {label}: 'when' "
                        f"must be an object, got {case['when']!r}")
                if "apply" not in case:
                    errors.append(
                        f"{where}: {name}: blockstate {label}: 'apply' "
                        f"is required")
                else:
                    _check_blockstate_variant_value(
                        where, name, f"{label}.apply", case["apply"])


def check_models(where: str, entries: dict) -> None:
    """Model definitions (issues #110, #165, #170), per the Wiki
    "Model" spec (https://minecraft.wiki/w/Model): the root is an
    object; "parent", "credit" and "gui_light" are strings when
    present; "ambientocclusion" is a boolean when present; "textures"
    is an object whose values are strings or, since 26.1, compounds
    with a required string "sprite" and an optional boolean
    "force_translucent" when present; "display" and element "rotation"
    have the documented transform shapes; "elements" is an array of
    objects when present, each with "from"/"to" arrays of exactly 3
    numbers when present and "faces" an object when present whose
    values are objects with a string "texture" when present. In-pack
    parent chains and texture variables are resolved; a parent outside
    this pack stops resolution quietly. An empty {} root is loadable.
    Overrides and uv/tintindex stay out of scope.

    entries: name -> bytes for one pack (zip contents or loose tree).
    """
    models = []
    for name in sorted(entries):
        parts = name.split("/")
        if not (len(parts) >= 4 and parts[0] == "assets" and parts[1]
                and parts[2] == "models"
                and parts[-1].lower().endswith(".json")
                and parts[-1][:-5]):
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(
                f"{where}: {name}: model root must be an object, "
                f"got {parsed!r}")
            continue
        models.append((name, parsed))
        for field in ("parent", "credit", "gui_light"):
            if field in parsed and not isinstance(parsed[field], str):
                errors.append(
                    f"{where}: {name}: model '{field}' must be a string, "
                    f"got {parsed[field]!r}")
        if "ambientocclusion" in parsed and type(parsed["ambientocclusion"]) is not bool:
            errors.append(
                f"{where}: {name}: model 'ambientocclusion' must be a "
                f"boolean, got {parsed['ambientocclusion']!r}")
        if "textures" in parsed:
            textures = parsed["textures"]
            if not isinstance(textures, dict):
                errors.append(
                    f"{where}: {name}: model 'textures' must be an "
                    f"object of strings or compounds, got {textures!r}")
            else:
                for var, value in textures.items():
                    if isinstance(value, str):
                        continue
                    if not isinstance(value, dict):
                        errors.append(
                            f"{where}: {name}: model textures[{var!r}] "
                            f"must be a string or an object with a string "
                            f"'sprite', got {value!r}")
                        continue
                    if "sprite" not in value:
                        errors.append(
                            f"{where}: {name}: model textures[{var!r}]: "
                            f"missing required 'sprite'")
                    elif not isinstance(value["sprite"], str):
                        errors.append(
                            f"{where}: {name}: model textures[{var!r}]: "
                            f"'sprite' must be a string, "
                            f"got {value['sprite']!r}")
                    if ("force_translucent" in value
                            and type(value["force_translucent"]) is not bool):
                        errors.append(
                            f"{where}: {name}: model textures[{var!r}]: "
                            f"'force_translucent' must be a boolean, "
                            f"got {value['force_translucent']!r}")
        if "elements" in parsed:
            elements = parsed["elements"]
            if not isinstance(elements, list):
                errors.append(
                    f"{where}: {name}: model 'elements' must be an array "
                    f"of objects, got {elements!r}")
            else:
                for index, element in enumerate(elements):
                    label = f"elements[{index}]"
                    if not isinstance(element, dict):
                        errors.append(
                            f"{where}: {name}: model {label} must be an "
                            f"object, got {element!r}")
                        continue
                    for field in ("from", "to"):
                        if field in element:
                            value = element[field]
                            if (not isinstance(value, list)
                                    or len(value) != 3
                                    or any(not _is_number(v) for v in value)):
                                errors.append(
                                    f"{where}: {name}: model {label}: "
                                    f"'{field}' must be an array of "
                                    f"exactly 3 numbers, got {value!r}")
                    if "rotation" in element:
                        rotation = element["rotation"]
                        rotation_label = f"{label}.rotation"
                        if not isinstance(rotation, dict):
                            errors.append(
                                f"{where}: {name}: model {rotation_label} "
                                f"must be an object, got {rotation!r}")
                        else:
                            if "origin" in rotation:
                                origin = rotation["origin"]
                                if (not isinstance(origin, list)
                                        or len(origin) != 3
                                        or any(not _is_number(v)
                                               for v in origin)):
                                    errors.append(
                                        f"{where}: {name}: model "
                                        f"{rotation_label}: 'origin' must be "
                                        f"an array of exactly 3 numbers, "
                                        f"got {origin!r}")
                            if ("axis" in rotation
                                    and rotation["axis"] not in ("x", "y", "z")):
                                errors.append(
                                    f"{where}: {name}: model "
                                    f"{rotation_label}: 'axis' must be x, y "
                                    f"or z, got {rotation['axis']!r}")
                            for field in ("angle", "x", "y", "z"):
                                if (field in rotation
                                        and not _is_number(rotation[field])):
                                    errors.append(
                                        f"{where}: {name}: model "
                                        f"{rotation_label}: '{field}' must "
                                        f"be a number, "
                                        f"got {rotation[field]!r}")
                            if ("rescale" in rotation
                                    and type(rotation["rescale"]) is not bool):
                                errors.append(
                                    f"{where}: {name}: model "
                                    f"{rotation_label}: 'rescale' must be a "
                                    f"boolean, got {rotation['rescale']!r}")
                    if "faces" in element:
                        faces = element["faces"]
                        if not isinstance(faces, dict):
                            errors.append(
                                f"{where}: {name}: model {label}.faces "
                                f"must be an object, got {faces!r}")
                        else:
                            for face_name, face in faces.items():
                                face_label = f"{label}.faces[{face_name!r}]"
                                if not isinstance(face, dict):
                                    errors.append(
                                        f"{where}: {name}: model {face_label} "
                                        f"must be an object, got {face!r}")
                                elif "texture" in face and not isinstance(face["texture"], str):
                                    errors.append(
                                        f"{where}: {name}: model {face_label}: "
                                        f"'texture' must be a string, "
                                        f"got {face['texture']!r}")
        if "display" in parsed:
            _check_model_display(where, name, parsed["display"])
    _check_model_references(where, models)


MODEL_DISPLAY_POSITIONS = frozenset({
    "thirdperson_righthand", "thirdperson_lefthand",
    "firstperson_righthand", "firstperson_lefthand", "gui", "head",
    "ground", "fixed", "on_shelf",
})


def _check_model_display(where: str, name: str, display) -> None:
    if not isinstance(display, dict):
        errors.append(
            f"{where}: {name}: model 'display' must be an object, "
            f"got {display!r}")
        return
    for position, transform in display.items():
        if position not in MODEL_DISPLAY_POSITIONS:
            errors.append(
                f"{where}: {name}: model display position {position!r} "
                f"is not one of {', '.join(sorted(MODEL_DISPLAY_POSITIONS))}")
            continue
        if not isinstance(transform, dict):
            errors.append(
                f"{where}: {name}: model display[{position!r}] must be "
                f"an object, got {transform!r}")
            continue
        for field in ("rotation", "translation", "scale"):
            if field not in transform:
                continue
            value = transform[field]
            if (not isinstance(value, list) or len(value) != 3
                    or any(not _is_number(v) for v in value)):
                errors.append(
                    f"{where}: {name}: model display[{position!r}] "
                    f"'{field}' must be an array of exactly 3 numbers, "
                    f"got {value!r}")


def _normalize_model_id(ref: str) -> str:
    if ":" in ref:
        return ref
    return f"minecraft:{ref}"


def _model_id_from_entry(name: str) -> str:
    parts = name.split("/")
    return f"{parts[1]}:{'/'.join(parts[3:])[:-5]}"


def _check_model_references(where: str, models: list) -> None:
    model_by_id = {
        _model_id_from_entry(name): (name, parsed)
        for name, parsed in models
    }
    for name, parsed in models:
        model_id = _model_id_from_entry(name)
        chain = [model_id]
        current = parsed
        external_parent = False
        while True:
            parent = current.get("parent")
            if not isinstance(parent, str):
                break
            parent_id = _normalize_model_id(parent)
            if parent_id not in model_by_id:
                external_parent = True
                break
            if parent_id in chain:
                cycle = chain + [parent_id]
                errors.append(
                    f"{where}: {name}: model parent cycle: "
                    f"{' -> '.join(cycle)}")
                break
            chain.append(parent_id)
            current = model_by_id[parent_id][1]
        if external_parent:
            continue
        defined = {}
        references = []
        for chain_id in reversed(chain):
            chain_name, chain_model = model_by_id[chain_id]
            textures = chain_model.get("textures")
            if isinstance(textures, dict):
                for var, value in textures.items():
                    defined[var] = value
                    if isinstance(value, str) and value.startswith("#"):
                        references.append((chain_name, value))
            elements = chain_model.get("elements")
            if isinstance(elements, list):
                for element in elements:
                    if not isinstance(element, dict):
                        continue
                    faces = element.get("faces")
                    if not isinstance(faces, dict):
                        continue
                    for face in faces.values():
                        if (isinstance(face, dict)
                                and isinstance(face.get("texture"), str)
                                and face["texture"].startswith("#")):
                            references.append((chain_name, face["texture"]))
        for ref_name, ref in references:
            if ref[1:] not in defined:
                errors.append(
                    f"{where}: {ref_name}: model undefined texture "
                    f"variable {ref!r}")
        for var, value in defined.items():
            if not (isinstance(value, str) and value.startswith("#")):
                continue
            visited = [var]
            target = value[1:]
            while target in defined:
                target_value = defined[target]
                if not (isinstance(target_value, str)
                        and target_value.startswith("#")):
                    break
                if target in visited:
                    cycle = visited[visited.index(target):] + [target]
                    errors.append(
                        f"{where}: {name}: model texture variable cycle: "
                        f"{' -> '.join('#' + v for v in cycle)}")
                    break
                visited.append(target)
                target = target_value[1:]


# Known font provider types, bare (after stripping an optional
# "minecraft:" prefix) (wiki "Font definition").
FONT_PROVIDER_TYPES = frozenset({
    "bitmap", "space", "ttf", "unihex", "reference",
})


def _check_font_provider(where: str, name: str, pos: int, provider) -> None:
    label = f"providers[{pos}]"
    if not isinstance(provider, dict):
        errors.append(
            f"{where}: {name}: font definition {label} must be an object, "
            f"got {provider!r}")
        return
    if "filter" in provider:
        filt = provider["filter"]
        if not isinstance(filt, dict):
            errors.append(
                f"{where}: {name}: font definition {label}: 'filter' must "
                f"be an object, got {filt!r}")
        else:
            for key in ("uniform", "jp"):
                if key in filt and type(filt[key]) is not bool:
                    errors.append(
                        f"{where}: {name}: font definition {label}: filter "
                        f"'{key}' must be a boolean, got {filt[key]!r}")
    ptype = provider.get("type")
    if not isinstance(ptype, str):
        errors.append(
            f"{where}: {name}: font definition {label}: 'type' must be a "
            f"string, got {ptype!r}")
        return
    bare = (ptype[len("minecraft:"):]
            if ptype.startswith("minecraft:") else ptype)
    if bare not in FONT_PROVIDER_TYPES:
        errors.append(
            f"{where}: {name}: font definition {label}: 'type' {ptype!r} "
            f"is not a known font provider type "
            f"({', '.join(sorted(FONT_PROVIDER_TYPES))})")
        return

    def field_error(field, expected, value):
        errors.append(
            f"{where}: {name}: font definition {label} {bare}: '{field}' "
            f"must be {expected}, got {value!r}")

    if bare == "bitmap":
        if not isinstance(provider.get("file"), str):
            field_error("file", "a string", provider.get("file"))
        chars = provider.get("chars")
        if not isinstance(chars, list):
            field_error("chars", "a list of strings", chars)
        else:
            for cpos, line in enumerate(chars):
                if not isinstance(line, str):
                    errors.append(
                        f"{where}: {name}: font definition {label} bitmap: "
                        f"'chars'[{cpos}] must be a string, got {line!r}")
        if not _is_int(provider.get("ascent")):
            field_error("ascent", "an integer", provider.get("ascent"))
        if "height" in provider and not _is_int(provider["height"]):
            field_error("height", "an integer", provider["height"])
    elif bare == "space":
        advances = provider.get("advances")
        if not isinstance(advances, dict):
            field_error("advances", "an object of numbers", advances)
        else:
            for char, width in advances.items():
                if not _is_number(width):
                    errors.append(
                        f"{where}: {name}: font definition {label} space: "
                        f"'advances'[{char!r}] must be a number, "
                        f"got {width!r}")
    elif bare == "ttf":
        if not isinstance(provider.get("file"), str):
            field_error("file", "a string", provider.get("file"))
        if not _is_int(provider.get("size")):
            field_error("size", "an integer", provider.get("size"))
        if "oversample" in provider and not _is_int(provider["oversample"]):
            field_error("oversample", "an integer", provider["oversample"])
        shift = provider.get("shift")
        if (not isinstance(shift, list) or len(shift) != 2
                or any(not _is_int(v) for v in shift)):
            field_error("shift", "an array of exactly 2 integers", shift)
        skip = provider.get("skip")
        if not (isinstance(skip, str) or (
                isinstance(skip, list)
                and all(isinstance(s, str) for s in skip))):
            field_error("skip", "a string or a list of strings", skip)
    elif bare == "unihex":
        if not isinstance(provider.get("hex_file"), str):
            field_error("hex_file", "a string", provider.get("hex_file"))
        if "size_overrides" in provider:
            overrides = provider["size_overrides"]
            if not isinstance(overrides, list):
                field_error("size_overrides", "a list of objects", overrides)
            else:
                for opos, override in enumerate(overrides):
                    olabel = f"size_overrides[{opos}]"
                    if not isinstance(override, dict):
                        errors.append(
                            f"{where}: {name}: font definition {label} "
                            f"unihex: {olabel} must be an object, "
                            f"got {override!r}")
                        continue
                    for key in ("from", "to"):
                        value = override.get(key)
                        if not isinstance(value, str) or len(value) != 1:
                            errors.append(
                                f"{where}: {name}: font definition {label} "
                                f"unihex: {olabel}: '{key}' must be a "
                                f"one-character string, got {value!r}")
                    for key in ("left", "right"):
                        value = override.get(key)
                        if not _is_int(value) or not 0 <= value <= 32:
                            errors.append(
                                f"{where}: {name}: font definition {label} "
                                f"unihex: {olabel}: '{key}' must be an "
                                f"integer between 0 and 32, got {value!r}")
    elif bare == "reference":
        if not isinstance(provider.get("id"), str):
            field_error("id", "a string", provider.get("id"))


def check_fonts(where: str, entries: dict) -> None:
    """Font definitions (issue #135): type-shape only, per the Wiki
    "Font definition" spec (https://minecraft.wiki/w/Font_definition).
    The root is an object; "providers", when present, is a list of
    provider objects (an empty root and an empty providers list pass),
    each with an optional "filter" object (boolean
    "uniform"/"jp") and a string "type" whose per-type required fields
    are checked by _check_font_provider. Reference resolution (bitmap
    "file" -> shipped texture, "reference" id -> font file, unihex
    "hex_file" -> archive) is out of scope, like check_models leaves
    parent/texture resolution out.

    entries: name -> bytes for one pack (zip contents or loose tree).
    """
    for name in sorted(entries):
        if not _is_definition_path(name, "font"):
            continue
        parsed = _parse_json(entries[name])
        if parsed is _UNPARSEABLE:
            continue  # already reported by check_entry
        if not isinstance(parsed, dict):
            errors.append(
                f"{where}: {name}: font definition root must be an object, "
                f"got {parsed!r}")
            continue
        providers = parsed.get("providers", [])
        if not isinstance(providers, list):
            errors.append(
                f"{where}: {name}: font definition 'providers' must be a "
                f"list, got {providers!r}")
            continue
        for pos, provider in enumerate(providers):
            _check_font_provider(where, name, pos, provider)


def is_animated_mcmeta(name: str, data: bytes) -> bool:
    if not name.lower().endswith(".png.mcmeta"):
        return False
    try:
        parsed = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        return False
    return isinstance(parsed, dict) and "animation" in parsed


def check_zip(path: str):
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, EOFError, OSError) as e:
        errors.append(f"{path}: not a zip ({e})")
        return 0, 0, 0, None
    with zf:
        infos = zf.infolist()
        # A name stored twice is ambiguous: the Java client's choice between
        # the copies is loader-dependent, so never bless such a pack (#27).
        counts = {}
        for info in infos:
            counts[info.filename] = counts.get(info.filename, 0) + 1
        for name, count in sorted(counts.items()):
            if count > 1:
                errors.append(
                    f"{path}: {name}: duplicate zip entry ({count} copies)")
        for info in infos:
            # orig_filename is the name as stored in the archive; filename has OS
            # separators folded to "/" on Windows, which would hide a backslash entry.
            raw_name = getattr(info, "orig_filename", info.filename)
            if ENTRY_NAME_RE.fullmatch(raw_name) is None:
                # Legacy .lang files (1.8-1.12) legitimately use mixed-case
                # names like en_US.lang; modern packs use lowercase .json.
                is_legacy_lang = (raw_name.lower().endswith('.lang')
                                  and re.fullmatch(r"[a-zA-Z0-9_.\-/]+", raw_name) is not None)
                if not is_legacy_lang:
                    errors.append(
                        f"{path}: {raw_name}: invalid zip entry name "
                        "(only a-z, 0-9, '/', '.', '_', '-' allowed; "
                        "mixed case is accepted only for legacy .lang files)"
                    )
                    continue
            # Charset alone lets through names no constructed lookup can match:
            # a leading slash, an empty (//) segment, or a '.'/'..' segment (#48).
            segments = raw_name.split("/")
            if info.is_dir() and segments[-1] == "":
                segments.pop()  # the single trailing slash of a directory entry
            if any(seg in ("", ".", "..") for seg in segments):
                errors.append(
                    f"{path}: {raw_name}: invalid zip entry name "
                    "(must not be absolute or contain empty, '.' or '..' segments)"
                )
        names = [i for i in infos if not i.is_dir()]
        if "pack.mcmeta" not in {i.filename for i in names}:
            errors.append(f"{path}: no pack.mcmeta at the zip root")
        entries = {}        # name -> bytes, for the pack.mcmeta/sounds checks
        budget_entries = []  # (name, compress_size, file_size) for every entry
        pngs = []            # budget entries + (sha256, dims) for .png entries
        animated = set()
        for info in names:
            budget_entries.append((info.filename, info.compress_size, info.file_size))
            # STORED/DEFLATED are the only methods the Java client reads; any
            # other method is a named error, never a read attempt.
            if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                errors.append(
                    f"{path}: {info.filename}: unsupported compression method "
                    f"{info.compress_type} (only STORED and DEFLATED are supported)")
                continue
            # zf.read verifies CRC-32 and raises on corrupt/truncated data;
            # report the entry and move on instead of aborting the run.
            try:
                data = zf.read(info)
            except (zipfile.BadZipFile, NotImplementedError, zlib.error,
                    EOFError, OSError, RuntimeError, ValueError,
                    struct.error) as e:
                errors.append(
                    f"{path}: {info.filename}: corrupt or unreadable entry ({e})")
                continue
            entries[info.filename] = data
            check_entry(path, info.filename, data)
            if info.filename.lower().endswith(".png.mcmeta"):
                if is_animated_mcmeta(info.filename, data):
                    animated.add(info.filename[: -len(".mcmeta")])
            elif info.filename.lower().endswith(".png"):
                pngs.append((info.filename, info.compress_size, info.file_size,
                             hashlib.sha256(data).hexdigest(), png_dims(data)))
        if "pack.mcmeta" in entries:
            check_pack_mcmeta(path, entries["pack.mcmeta"], entries)
        check_sounds(path, entries)
        check_png_mcmeta(path, entries)
        check_mcmeta_names(path, entries)
        check_items(path, entries)
        check_equipment(path, entries)
        check_atlases(path, entries)
        check_models(path, entries)
        check_blockstates(path, entries)
        check_fonts(path, entries)
        budget = (budget_entries, pngs, animated)
        return len(names), sum(i.file_size for i in names), sum(i.compress_size for i in names), budget


def print_size_budget(path: str, entries, pngs, animated) -> None:
    print(f"size budget for {path}:")

    by_hash = {}
    for png in pngs:
        by_hash.setdefault(png[3], []).append(png)
    dup_groups = []
    for sha, group in by_hash.items():
        if len(group) < 2:
            continue
        group = sorted(group)
        total = sum(p[1] for p in group)
        dup_groups.append((total - min(p[1] for p in group), total, sha, group))
    dup_groups.sort(key=lambda g: (-g[0], g[3][0][0]))
    extra = sum(len(g[3]) - 1 for g in dup_groups)
    print(f"  duplicate PNGs: {len(dup_groups)} groups, {extra} extra files, "
          f"{sum(g[0] for g in dup_groups):,} compressed bytes wasted beyond one copy per group")
    for waste, total, sha, group in dup_groups:
        print(f"    x{len(group)} waste {waste:,} compressed bytes "
              f"({total:,} compressed, sha256 {sha[:12]}): {', '.join(p[0] for p in group)}")

    big = sorted(
        (p for p in pngs if p[4] and (p[4][0] >= OVERSIZE_PX or p[4][1] >= OVERSIZE_PX)),
        key=lambda p: (-p[1], p[0]),
    )
    static = [p for p in big if p[0] not in animated]
    anim = [p for p in big if p[0] in animated]
    print(f"  oversize PNGs (>= {OVERSIZE_PX}px either dimension): {len(big)} files, "
          f"{sum(p[1] for p in big):,} compressed bytes")
    print(f"    static: {len(static)} files, {sum(p[1] for p in static):,} compressed bytes")
    print(f"    animated: {len(anim)} files, {sum(p[1] for p in anim):,} compressed bytes")
    for name, comp, _size, _sha, (w, h) in big:
        kind = "animated" if name in animated else "static"
        print(f"    {w}x{h} {kind} {comp:,} compressed bytes {name}")

    pbr = [e for e in entries if e[0].lower().endswith(PBR_SUFFIXES)]
    print(f"  PBR maps (_n/_s): {len(pbr)} entries, {sum(e[1] for e in pbr):,} compressed bytes, "
          f"{sum(e[2] for e in pbr):,} unpacked bytes")

    print("  largest entries by compressed size:")
    for name, comp, _size in sorted(entries, key=lambda e: (-e[1], e[0]))[:TOP_ENTRIES]:
        print(f"    {comp:,} compressed bytes {name}")



def main() -> int:
    if sys.argv[1:] in (["-h"], ["--help"]):
        # The usage text lives only in the module docstring above: print it
        # verbatim to stdout and exit 0, before any scan starts (issue #238).
        print(__doc__.strip())
        return 0
    # Pack-controlled strings (zip entry names, sounds.json references)
    # reach every report print raw; under a stdout encoding that cannot
    # represent them (cp1252, or strict UTF-8 for lone surrogates) a plain
    # print raises UnicodeEncodeError and truncates the rest of the report
    # (issue #84). backslashreplace leaves representable text unchanged
    # and escapes the rest (\u2588, \ud800) instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    zips = []
    loose = 0
    loose_entries = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            if fn.lower().endswith(".zip"):
                zips.append(path)
            elif fn.lower().endswith((".json", ".mcmeta", ".png", ".ogg")):
                loose += 1
                with open(path, "rb") as f:
                    data = f.read()
                rel = os.path.relpath(path, root)
                check_entry("tree", rel, data)
                loose_entries[rel.replace(os.sep, "/")] = data

    if "pack.mcmeta" in loose_entries:
        check_pack_mcmeta("tree", loose_entries["pack.mcmeta"], loose_entries)
    check_sounds("tree", loose_entries)
    check_png_mcmeta("tree", loose_entries)
    check_mcmeta_names("tree", loose_entries)
    check_items("tree", loose_entries)
    check_equipment("tree", loose_entries)
    check_atlases("tree", loose_entries)
    check_models("tree", loose_entries)
    check_blockstates("tree", loose_entries)
    check_fonts("tree", loose_entries)

    if not zips:
        errors.append(f"no *.zip found under {root}")

    print(f"{'pack':<34} {'files':>6} {'zip bytes':>12} {'unpacked':>12}")
    for path in zips:
        count, unpacked, _, budget = check_zip(path)
        print(f"{os.path.relpath(path, root):<34} {count:>6} {os.path.getsize(path):>12,} {unpacked:>12,}")
        if budget is not None:
            print_size_budget(os.path.relpath(path, root), *budget)
    print(f"loose json/mcmeta/png/ogg files checked: {loose}")

    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"{len(zips)} zip(s), {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
