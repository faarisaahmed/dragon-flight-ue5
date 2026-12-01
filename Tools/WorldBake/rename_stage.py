#!/usr/bin/env python3
"""The bake's rename stage (IMPL_M3 §6.1.2): World.json names -> stable ids, in place.

    python3 Tools/WorldBake/rename_stage.py [--world Data/World/World.json] [--check] [--write-keys] [--dry-run]
                                            [--keys Content/UI/Strings/WorldKeys.csv] [--places Content/UI/Strings/Places.csv]

The table is Tools/WorldBake/rename.json (STORY_BIBLE §11). Display names live only in Places.csv; World.json
carries ids so no film-derived or interim name ships, and no code ever compares a display name.

  (no flag)       rename World.json: every string value or object key equal to a `was` name becomes the id
                  (islands[].name, home.name, the biomes keys, the cliffs/erosion preview rows), the preview file
                  stems get the new ASCII name (hearthholm_north -> vardey_north), every island gains "id" (= name),
                  and a top-level "renamed" stamp. Idempotent: a second run changes nothing.
  --write-keys    also rewrite WorldKeys.csv as the identity table (isle_vardey,isle_vardey ...; header kept),
                  which is what FDragonIds::ToWorldIsland needs once World.json names are ids.
  --check         write nothing; exit 1 if any `was` name remains in World.json or WorldKeys.csv, or Places.csv
                  disagrees with the table or lacks a row the M3 bake needs (the missing rows are printed as CSV,
                  ready to append). With --write-keys/--dry-run the check runs on the result instead.
  --dry-run       print what would change and write nothing.

Python 3 standard library only. Exit 0 ok, 1 check failed, 2 usage or input error.
"""

import argparse
import csv
import io
import json
import math
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
TABLE = os.path.join(HERE, "rename.json")
DEFAULT_WORLD = os.path.join(ROOT, "Data", "World", "World.json")
DEFAULT_KEYS = os.path.join(ROOT, "Content", "UI", "Strings", "WorldKeys.csv")
DEFAULT_PLACES = os.path.join(ROOT, "Content", "UI", "Strings", "Places.csv")

# An island moved by more than this between the table and World.json means the name map is wrong (two islands
# swapped), not that someone nudged a centre: the bible's (x, z) are the bake's own centres.
COORD_TOLERANCE_M = 50.0

# First words of old names that are ordinary English: never treated as a preview-stem token on their own
# ("glacier_x" is not necessarily Glacier Island's preview).
STEM_STOP = {"the", "glacier", "sheep", "eel", "dark", "dragon", "wild", "death", "thunder", "odin", "odins", "outcast",
             "impossible", "healer", "melody", "auction", "raven", "peaceable", "sullen", "shifting", "vanishing"}


class StageError(Exception):
    pass


def nfc(s):
    return unicodedata.normalize("NFC", s)


def slug(s):
    """lowercase ASCII tokens joined by '_' ("Rogue's Isle" -> "rogues_isle", "Varðey" handled by the ascii field)."""
    s = nfc(s).replace("'", "").replace("’", "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    return "_".join(t for t in re.split(r"[^a-z0-9]+", s) if t)


# --- the table ---------------------------------------------------------------------------------------------

class Table:
    def __init__(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                self.raw = json.load(f)
        except (OSError, ValueError) as e:
            raise StageError("%s: %s" % (path, e))
        t = self.raw
        self.version = t.get("version", 0)
        self.islands = t.get("islands", [])
        self.landmarks = t.get("landmarks", [])
        self.region = t.get("region")
        self.places = t.get("places", [])
        self.problems = []
        if len(self.islands) != 33:
            self.problems.append("rename.json: %d islands, the Brimeyjar have 33" % len(self.islands))

        # was name -> id over every entry kind; a name claimed twice would make the rename depend on order.
        self.to_id = {}
        self.ids = set()
        entries = list(self.islands) + list(self.landmarks) + ([self.region] if self.region else [])
        for e in entries:
            eid = e.get("id", "")
            if not eid or eid in self.ids:
                self.problems.append("rename.json: missing or duplicate id %r" % eid)
            self.ids.add(eid)
            for w in e.get("was", []):
                w = nfc(w)
                if w in self.to_id and self.to_id[w] != eid:
                    self.problems.append("rename.json: %r is a former name of both %s and %s" % (w, self.to_id[w], eid))
                self.to_id[w] = eid

        # Preview stems: token sequences of every island's old names -> the island's ASCII name (lower, '_').
        self.stem_map = []
        for isl in self.islands:
            new = slug(isl.get("ascii", ""))
            seqs = set()
            for w in isl.get("was", []):
                toks = slug(w).split("_")
                if len(toks) > 1 or toks[0] not in STEM_STOP:
                    seqs.add(tuple(toks))
                if len(toks) > 1 and toks[0] not in STEM_STOP and len(toks[0]) >= 5:
                    seqs.add((toks[0],))     # "wildwing" stands for Wildwing Cliffs in a stem
                # A stem may also split the possessive ("rogue_s_isle" rather than "rogues_isle").
                alt = tuple(t for t in re.split(r"[^a-z0-9]+", w.lower()) if t)
                if alt != tuple(toks):
                    seqs.add(alt)
            for s in seqs:
                if s and s != tuple(new.split("_")):
                    self.stem_map.append((s, tuple(new.split("_"))))
        # Longest first, so "wildwing_cliffs" wins over "wildwing".
        self.stem_map.sort(key=lambda p: -len(p[0]))

    def island_ids(self):
        return [i["id"] for i in self.islands]


def rename_stem(stem, table):
    """hearthholm_north -> vardey_north; a stem with no old-name token comes back unchanged."""
    toks = stem.split("_")
    out = []
    i = 0
    while i < len(toks):
        for old, new in table.stem_map:
            n = len(old)
            if tuple(toks[i:i + n]) == old:
                out.extend(new)
                i += n
                break
        else:
            out.append(toks[i])
            i += 1
    return "_".join(out)


def stem_has_old(stem, table):
    return rename_stem(stem, table) != stem


# --- World.json --------------------------------------------------------------------------------------------

def detect_format(text, data):
    """The dump settings that reproduce `text` byte for byte (bake.mjs writes compact JSON), so a rename leaves
    every untouched byte alone and the diff shows only the names."""
    ascii_only = all(ord(c) < 128 for c in text)
    trail = text[len(text.rstrip("\r\n")):]
    body = text.rstrip("\r\n")
    candidates = [dict(separators=(",", ":"), indent=None)]
    for ind in (2, 1, 4, "\t"):
        candidates.append(dict(separators=(",", ": "), indent=ind))
    candidates.append(dict(separators=(", ", ": "), indent=None))
    for c in candidates:
        if json.dumps(data, ensure_ascii=ascii_only, **c) == body:
            return dict(ensure_ascii=ascii_only, **c), trail
    # Unknown layout: keep the spirit (pretty if it had newlines) rather than fail.
    if "\n" in body:
        return dict(ensure_ascii=ascii_only, separators=(",", ": "), indent=2), trail or "\n"
    return dict(ensure_ascii=ascii_only, separators=(",", ":"), indent=None), trail


class Changes:
    def __init__(self):
        self.items = []

    def add(self, where, old, new):
        self.items.append((where, old, new))


def rename_world(world, table, changes):
    """A renamed copy of the World.json object (key order kept)."""

    def walk(o, path, in_previews=False):
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                nk = table.to_id.get(nfc(k), k)
                if nk != k:
                    changes.add(path + "{" + k + "}", k, nk)
                if nk in out:
                    raise StageError("%s: renaming key %r to %r collides with an existing key" % (path, k, nk))
                out[nk] = walk(v, "%s.%s" % (path, nk) if path else nk, k == "previews")
            # A preview row as an object: {"name": "hearthholm_north", "web": {...}}
            if in_previews and isinstance(out.get("name"), str):
                new = rename_stem(out["name"], table)
                if new != out["name"]:
                    changes.add(path + ".name", out["name"], new)
                    out["name"] = new
            return out
        if isinstance(o, list):
            # Rows of a "previews" list are previews themselves (their name is a file stem).
            out = [walk(v, "%s[%d]" % (path, i), in_previews and isinstance(v, dict)) for i, v in enumerate(o)]
            # A preview row as a list: ["hearthholm_north", "Hearthholm", 90, ["sea", "air"]] (cliffs.mjs params)
            if in_previews:
                for i, row in enumerate(out):
                    if isinstance(row, list) and row and isinstance(row[0], str):
                        new = rename_stem(row[0], table)
                        if new != row[0]:
                            changes.add("%s[%d][0]" % (path, i), row[0], new)
                            row[0] = new
            return out
        if isinstance(o, str):
            n = table.to_id.get(nfc(o))
            if n is not None and n != o:
                changes.add(path, o, n)
                return n
        return o

    out = walk(world, "")

    # Every island carries its id, right after its name (equal to it: the name *is* the id now).
    for i, isl in enumerate(out.get("islands", [])):
        if not isinstance(isl, dict):
            continue
        name = isl.get("name")
        if not (isinstance(name, str) and name in table.ids):
            continue     # unknown island: --check reports it; never invent an id
        if isl.get("id") == name:
            continue
        rebuilt = {}
        for k, v in isl.items():
            if k == "id":
                continue
            rebuilt[k] = v
            if k == "name":
                rebuilt["id"] = name
        changes.add("islands[%d].id" % i, isl.get("id"), name)
        out["islands"][i] = rebuilt

    stamp = {"tool": "rename_stage.py", "table": "rename.json v%s" % table.version}
    if out.get("renamed") != stamp:
        changes.add("renamed", out.get("renamed"), stamp)
        out["renamed"] = stamp
    return out


# --- CSV ---------------------------------------------------------------------------------------------------

def read_csv(path):
    """(header, rows as dicts, newline) — '#' comment lines skipped like DragonCsv.cpp."""
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise StageError("%s: %s" % (path, e))
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = [ln for ln in text.splitlines() if not ln.startswith("#")]
    rows = list(csv.reader(io.StringIO("\n".join(lines))))
    if not rows:
        raise StageError("%s: empty" % path)
    header = [h.strip() for h in rows[0]]
    out = []
    for r in rows[1:]:
        if not r or all(not c.strip() for c in r):
            continue
        out.append(dict(zip(header, [nfc(c) for c in r])))
    return header, out, nl


def csv_line(values):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="").writerow(values)
    return buf.getvalue()


def identity_keys_text(table, header, nl):
    lines = [",".join(header)]
    for iid in table.island_ids():
        lines.append(csv_line([iid, iid]))
    return nl.join(lines) + nl


# --- checks ------------------------------------------------------------------------------------------------

def check(world, keys_rows, keys_header, places_rows, table):
    """Every problem as a printable line; empty when the world, the keys and Places.csv agree with the table."""
    errs = list(table.problems)
    was = table.to_id

    # 1. World.json: no former name as a value or key; preview stems free of old tokens; every island an id.
    def walk(o, path, in_previews=False):
        if isinstance(o, dict):
            for k, v in o.items():
                if nfc(k) in was:
                    errs.append("World.json %s: key %r is a former name of %s" % (path or "/", k, was[nfc(k)]))
                walk(v, "%s.%s" % (path, k) if path else k, k == "previews")
            if in_previews and isinstance(o.get("name"), str) and stem_has_old(o["name"], table):
                errs.append("World.json %s.name: preview stem %r still has an old name (-> %r)"
                            % (path, o["name"], rename_stem(o["name"], table)))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, "%s[%d]" % (path, i), in_previews and isinstance(v, dict))
                if in_previews and isinstance(v, list) and v and isinstance(v[0], str) and stem_has_old(v[0], table):
                    errs.append("World.json %s[%d][0]: preview stem %r still has an old name (-> %r)"
                                % (path, i, v[0], rename_stem(v[0], table)))
        elif isinstance(o, str) and nfc(o) in was:
            errs.append("World.json %s: %r is a former name of %s" % (path, o, was[nfc(o)]))

    walk(world, "")

    isl_ids = set(table.island_ids())
    seen = set()
    by_id = {i["id"]: i for i in table.islands}
    for i, isl in enumerate(world.get("islands", [])):
        name = isl.get("name")
        iid = table.to_id.get(nfc(name), name) if isinstance(name, str) else None
        if iid not in isl_ids:
            errs.append("World.json islands[%d]: %r is no island of rename.json" % (i, name))
            continue
        if isl.get("id") != name:
            errs.append("World.json islands[%d]: id %r, want %r (equal to name)" % (i, isl.get("id"), name))
        seen.add(iid)
        t = by_id[iid]
        d = math.hypot(float(isl.get("x", 0)) - t["x"], float(isl.get("z", 0)) - t["z"])
        if d > COORD_TOLERANCE_M:
            errs.append("World.json islands[%d] %s: at (%s, %s), rename.json says (%s, %s) — the name map is wrong"
                        % (i, iid, isl.get("x"), isl.get("z"), t["x"], t["z"]))
    for iid in table.island_ids():
        if iid not in seen:
            errs.append("World.json: no island %s" % iid)
    home = (world.get("home") or {}).get("name")
    if home not in isl_ids:
        errs.append("World.json home.name: %r is not an island id" % home)
    for k in (world.get("biomes") or {}):
        if k not in isl_ids:
            errs.append("World.json biomes: key %r is not an island id" % k)
    if not isinstance(world.get("renamed"), dict):
        errs.append("World.json: no \"renamed\" stamp (rename_stage.py has not run)")

    # 2. WorldKeys.csv: the identity table over the 33 islands.
    if keys_header is not None:
        if keys_header[:2] != ["world_key", "id"]:
            errs.append("WorldKeys.csv: header %r, want world_key,id" % ",".join(keys_header))
        got = {}
        for r in keys_rows:
            wk, iid = r.get("world_key", ""), r.get("id", "")
            if wk in was:
                errs.append("WorldKeys.csv: %s,%s — %r is a former name (want %s,%s)" % (wk, iid, wk, iid, iid))
            elif wk != iid:
                errs.append("WorldKeys.csv: %s,%s is not an identity row" % (wk, iid))
            got[iid] = wk
        for iid in table.island_ids():
            if iid not in got:
                errs.append("WorldKeys.csv: no row for %s" % iid)

    # 3. Places.csv: the single display source agrees with the table and has every row M3 needs.
    if places_rows is not None:
        rows = {r.get("id", ""): r for r in places_rows}
        entries = list(table.islands) + list(table.landmarks) + ([table.region] if table.region else [])
        for e in entries:
            r = rows.get(e["id"])
            if r is None:
                errs.append("Places.csv: no row %s" % e["id"])
                continue
            for f in ("display", "ascii", "gloss"):
                if f in e and nfc(r.get(f, "")) != nfc(e[f]):
                    errs.append("Places.csv %s %s: %r, rename.json says %r" % (e["id"], f, r.get(f, ""), e[f]))
        missing = []
        for p in table.places:
            r = rows.get(p["id"])
            if r is None:
                missing.append(p)
                continue
            for f in ("kind", "display", "ascii", "gloss"):
                if nfc(r.get(f, "")) != nfc(p.get(f, "")):
                    errs.append("Places.csv %s %s: %r, IMPL_M3 §6.2 says %r" % (p["id"], f, r.get(f, ""), p.get(f, "")))
        if missing:
            errs.append("Places.csv: %d row(s) the M3 bake needs are missing; append:\n%s" % (
                len(missing), "\n".join("    " + csv_line([p["id"], p["kind"], p["display"], p["ascii"], p["gloss"]])
                                        for p in missing)))
    return errs


# --- main --------------------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="World.json names -> stable ids (IMPL_M3 §6.1.2).")
    ap.add_argument("--world", default=DEFAULT_WORLD, help="World.json to rename in place (default %(default)s)")
    ap.add_argument("--keys", default=DEFAULT_KEYS, help="WorldKeys.csv (default %(default)s)")
    ap.add_argument("--places", default=DEFAULT_PLACES, help="Places.csv, read only (default %(default)s)")
    ap.add_argument("--table", default=TABLE, help=argparse.SUPPRESS)
    ap.add_argument("--check", action="store_true", help="verify only (on the result when combined with other flags)")
    ap.add_argument("--write-keys", action="store_true", help="also rewrite WorldKeys.csv as the identity table")
    ap.add_argument("--dry-run", action="store_true", help="print the changes, write nothing")
    a = ap.parse_args(argv)

    try:
        table = Table(a.table)
        try:
            with open(a.world, "r", encoding="utf-8") as f:
                text = f.read()
            world = json.loads(text)
        except (OSError, ValueError) as e:
            raise StageError("%s: %s" % (a.world, e))
        keys_header, keys_rows, keys_nl = read_csv(a.keys)
        places_header, places_rows, _ = read_csv(a.places)
    except StageError as e:
        print("rename_stage: %s" % e, file=sys.stderr)
        return 2

    check_only = a.check and not a.write_keys and not a.dry_run
    if check_only:
        errs = check(world, keys_rows, keys_header, places_rows, table)
        for e in errs:
            print("rename_stage --check: %s" % e)
        print("rename_stage --check: %s" % ("FAIL, %d problem(s)" % len(errs) if errs else "ok (World.json, WorldKeys.csv, Places.csv agree with rename.json v%s)" % table.version))
        return 1 if errs else 0

    # Rename World.json.
    changes = Changes()
    try:
        fmt, trail = detect_format(text, world)
        out = rename_world(world, table, changes)
    except StageError as e:
        print("rename_stage: %s" % e, file=sys.stderr)
        return 2
    new_text = json.dumps(out, **fmt) + trail
    world_changed = new_text != text

    # WorldKeys.csv as the identity table.
    keys_changed = False
    new_keys_rows = keys_rows
    if a.write_keys:
        with open(a.keys, "r", encoding="utf-8-sig", newline="") as f:
            old_keys_text = f.read()
        new_keys_text = identity_keys_text(table, keys_header, keys_nl)
        keys_changed = new_keys_text != old_keys_text
        new_keys_rows = [{"world_key": i, "id": i} for i in table.island_ids()]

    verb = "would change" if a.dry_run else "changed"
    for where, old, new in changes.items:
        print("  %s: %s -> %s" % (where or "/", json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False)))
    print("rename_stage: %s: %s" % (os.path.relpath(a.world, ROOT) if a.world.startswith(ROOT) else a.world,
                                    "%s %d value(s)" % (verb, len(changes.items)) if world_changed else "already renamed, no change"))
    if a.write_keys:
        print("rename_stage: %s: %s" % (os.path.relpath(a.keys, ROOT) if a.keys.startswith(ROOT) else a.keys,
                                        "%s to the identity table (%d islands)" % (verb, len(table.island_ids()))
                                        if keys_changed else "already the identity table, no change"))

    if not a.dry_run:
        try:
            if world_changed:
                write_atomic(a.world, new_text)
            if keys_changed:
                write_atomic(a.keys, new_keys_text)
        except OSError as e:
            print("rename_stage: write failed: %s" % e, file=sys.stderr)
            return 2

    # Places.csv is the display source: report disagreement even without --check (the rename itself is fine).
    errs = check(out, new_keys_rows if a.write_keys else keys_rows, keys_header, places_rows, table)
    if a.check:
        for e in errs:
            print("rename_stage --check: %s" % e)
        print("rename_stage --check: %s" % ("FAIL, %d problem(s)" % len(errs) if errs else "ok"))
        return 1 if errs else 0
    keys_errs = [e for e in errs if e.startswith("WorldKeys.csv")]
    for e in errs:
        if e not in keys_errs:
            print("rename_stage: warning: %s" % e)
    if keys_errs:
        # Renamed World.json + the old WorldKeys.csv = FDragonIds::ToWorldIsland mapping ids to names that no
        # longer exist: the two must change together.
        print("rename_stage: warning: WorldKeys.csv: %d row(s) are not the identity table; run with --write-keys"
              % len(keys_errs))
    return 0


def write_atomic(path, text):
    """Write beside the target and rename over it, so a crash never leaves half a World.json for the game."""
    tmp = path + ".rename_stage.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


if __name__ == "__main__":
    sys.exit(main())
