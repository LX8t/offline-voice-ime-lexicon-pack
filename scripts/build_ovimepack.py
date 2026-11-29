#!/usr/bin/env python3
"""
Clean-room zero-dependency offline compiler for OfflineVoiceIme external lexicon packs.
Reads Rime `.dict.yaml` dictionaries (such as gaboolic/rime-frost) and emits:
  1. `OVPK-v1` binary pack (`dist/rime-frost.ovimepack`) for zero-copy mmap mounting
  2. Merged standard text dictionary (`dist/rime-frost.dict.yaml`)
  3. SHA-256 checksum file (`dist/rime-frost.ovimepack.sha256`)
"""

import argparse
import hashlib
import os
import re
import struct
import sys
from collections import defaultdict

MAGIC = b"OVPK0001"
VERSION = 1
KIND_EXACT = 0
KIND_SINGLE_SYLLABLE = 1
KIND_INITIALS = 2
MAX_CODE_LEN = 32

ASCII_WORD_SYLLABLE = re.compile(r"^[a-z]+$")


CORE_FILES = (
    "8105.dict.yaml",
    "base.dict.yaml",
    "ext.dict.yaml",
    "others.dict.yaml",
    "tencent.dict.yaml",
)


def iter_yaml_files(rime_frost_dir: str, preset: str, extra_dicts: list[str]) -> list[str]:
    paths: list[str] = []
    cn_dir = os.path.join(rime_frost_dir, "cn_dicts")
    if preset == "core":
        for name in CORE_FILES:
            p = os.path.join(cn_dir, name)
            if os.path.isfile(p):
                paths.append(p)
    else:
        for sub in ("cn_dicts", "cn_dicts_cell"):
            d = os.path.join(rime_frost_dir, sub)
            if not os.path.isdir(d):
                continue
            for name in sorted(os.listdir(d)):
                if name.endswith(".dict.yaml"):
                    paths.append(os.path.join(d, name))
    for extra in extra_dicts:
        if os.path.isfile(extra):
            paths.append(extra)
    return paths


def parse_entries(yaml_paths: list[str]):
    """Deduplicates (word, pinyin) keeping highest weight."""
    best: dict[tuple[str, str], int] = {}
    single_syllables: set[str] = set()

    for path in yaml_paths:
        in_entries = False
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for raw_line in f:
                line = raw_line.rstrip("\r\n")
                if not in_entries:
                    if line == "...":
                        in_entries = True
                    continue
                if not line or line.startswith("#"):
                    continue
                cols = line.split("\t")
                if len(cols) < 2:
                    continue
                word = cols[0].strip()
                if not word:
                    continue
                syllables = [
                    re.sub(r"[^a-z]", "", tok.lower())
                    for tok in cols[1].strip().split()
                ]
                syllables = [s for s in syllables if s and ASCII_WORD_SYLLABLE.match(s)]
                if not syllables:
                    continue
                try:
                    weight = int(cols[2].strip()) if len(cols) >= 3 and cols[2].strip() else 100
                except ValueError:
                    weight = 100
                if len(syllables) == 1:
                    single_syllables.add(syllables[0])
                pinyin = " ".join(syllables)
                k = (word, pinyin)
                if weight > best.get(k, -1):
                    best[k] = weight

    return best, single_syllables


def build_ovpk(entries: dict[tuple[str, str], int], single_syllables: set[str], out_path: str):
    buckets: dict[tuple[bytes, int], list[tuple[str, str, int]]] = defaultdict(list)
    for (word, pinyin), weight in entries.items():
        syllables = pinyin.split(" ")
        concat = "".join(syllables)
        if len(syllables) > 1 and concat in single_syllables:
            key = "'".join(syllables)
        else:
            key = concat
        if len(key) > MAX_CODE_LEN:
            continue
        key_bytes = key.encode("utf-8")
        kind = KIND_SINGLE_SYLLABLE if len(syllables) == 1 else KIND_EXACT
        buckets[(key_bytes, kind)].append((word, pinyin, weight))

        if 2 <= len(syllables) <= 6 and weight >= 40 and all(s[0] not in "iuv" for s in syllables):
            abbr = "".join(s[0] for s in syllables).encode("utf-8")
            buckets[(abbr, KIND_INITIALS)].append((word, pinyin, weight))

    sorted_keys = sorted(buckets.keys(), key=lambda item: (item[0], item[1]))

    string_pool = bytearray()
    string_offs: dict[str, int] = {}

    def intern(s: str) -> int:
        existing = string_offs.get(s)
        if existing is not None:
            return existing
        b = s.encode("utf-8")
        blen = min(len(b), 65535)
        off = len(string_pool)
        string_pool.extend(struct.pack("<H", blen))
        string_pool.extend(b[:blen])
        string_offs[s] = off
        return off

    postings_bin = bytearray()
    keys_bin = bytearray()
    post_index = 0
    actual_key_count = 0

    for key_bytes, kind in sorted_keys:
        raw_items = buckets[(key_bytes, kind)]
        raw_items.sort(key=lambda x: (-x[2], x[0]))
        seen_words: set[str] = set()
        limit = 16 if kind == KIND_INITIALS else 100
        kept: list[tuple[str, str, int]] = []
        for w, p, wt in raw_items:
            if w in seen_words:
                continue
            seen_words.add(w)
            kept.append((w, p, wt))
            if len(kept) >= limit:
                break
        if not kept:
            continue

        k_str = key_bytes.decode("utf-8")
        k_off = intern(k_str)
        top_w = kept[0][2]
        start = post_index
        for w, p, wt in kept:
            w_off = intern(w)
            p_off = intern(p)
            postings_bin.extend(struct.pack("<IIi", w_off, p_off, wt))
            post_index += 1
        keys_bin.extend(struct.pack("<IIHBBi", k_off, start, len(kept), kind, 0, top_w))
        actual_key_count += 1

    header_size = 64
    keys_off = header_size
    postings_off = keys_off + len(keys_bin)
    pool_off = postings_off + len(postings_bin)
    bigrams_off = pool_off + len(string_pool)

    header = struct.pack(
        "<8sIIIIQQQIQI",
        MAGIC,
        VERSION,
        len(entries),
        actual_key_count,
        0,
        keys_off,
        postings_off,
        pool_off,
        0,
        bigrams_off,
        0,
    )
    assert len(header) == 64

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp_path = out_path + ".tmp"
    with open(tmp_path, "wb") as out:
        out.write(header)
        out.write(keys_bin)
        out.write(postings_bin)
        out.write(string_pool)
    os.replace(tmp_path, out_path)


def write_merged_yaml(entries: dict[tuple[str, str], int], out_yaml: str):
    os.makedirs(os.path.dirname(os.path.abspath(out_yaml)), exist_ok=True)
    sorted_items = sorted(entries.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
    with open(out_yaml, "w", encoding="utf-8", newline="\n") as f:
        f.write("---\nname: rime_frost_external\nversion: \"1.0\"\nsort: by_weight\n...\n")
        for (word, pinyin), weight in sorted_items:
            f.write(f"{word}\t{pinyin}\t{weight}\n")


def main():
    parser = argparse.ArgumentParser(description="Compile rime-frost YAML into OfflineVoiceIme OVPK-v1 mmap pack.")
    parser.add_argument("--rime-frost-dir", default="vendor/rime-frost", help="Path to gaboolic/rime-frost checkout")
    parser.add_argument("--preset", choices=("core", "full"), default="core", help="core (~550k clean everyday entries) or full (with all cell dicts)")
    parser.add_argument("--extra-dict", action="append", default=[], help="Additional .dict.yaml files to merge")
    parser.add_argument("--output", default="dist/rime-frost.ovimepack", help="Output .ovimepack file path")
    parser.add_argument("--yaml-output", default="dist/rime-frost.dict.yaml", help="Merged .dict.yaml output path")
    args = parser.parse_args()

    yaml_paths = iter_yaml_files(args.rime_frost_dir, args.preset, args.extra_dict)
    if not yaml_paths:
        print(f"Error: no .dict.yaml found under {args.rime_frost_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"Parsing {len(yaml_paths)} dictionary files...")
    entries, single_syllables = parse_entries(yaml_paths)
    print(f"Loaded {len(entries)} unique entries ({len(single_syllables)} single syllables).")

    print(f"Building OVPK-v1 mmap pack -> {args.output}")
    build_ovpk(entries, single_syllables, args.output)

    if args.yaml_output:
        print(f"Writing merged text dictionary -> {args.yaml_output}")
        write_merged_yaml(entries, args.yaml_output)

    h = hashlib.sha256()
    with open(args.output, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    digest = h.hexdigest()
    sha_path = args.output + ".sha256"
    with open(sha_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{digest}  {os.path.basename(args.output)}\n")
    print(f"Done! Size: {os.path.getsize(args.output)} bytes, SHA-256: {digest}")


if __name__ == "__main__":
    main()
