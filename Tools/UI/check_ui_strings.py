#!/usr/bin/env python3
"""Tools/UI/check_ui_strings.py - the interface's string tables, checked before a blind build (IMPL_M1C §11).

    python3 Tools/UI/check_ui_strings.py [--root DIR] [--calls-only] [-v]

Checks:
  1. parse      every Content/UI/Strings/*.csv and Content/UI/Strings/UI/*.csv reads as UTF-8 CSV
                ('#' starting a line is a comment, as in DragonCore's reader), every row has the
                header's column count, string tables have id,text columns and no empty ids
  2. unique     no string key appears twice, within a file or across files (the loader keeps the
                first and warns; a silent shadow is a bug waiting to happen)
  3. used       every key the UI code asks for exists: FDragonStrings::Get/Format(TEXT("...")) under
                Source/DragonFlight/Private/UI, and (unless --calls-only) every other full "ui.*" key
                literal there (the Str(TEXT("ui...")) helpers); keys built at run time ("ui.tip.%d",
                "ui.boot.proverb.") are skipped. Content/UI/Credits.json's "@key" lines too
  4. forbidden  player-facing text (string tables' text column, Places.csv display and gloss,
                Credits.json) never says: plasma, Night Fury, bola, dart, springald, ballista, Berk,
                Hearthholm, Barbaric (case-insensitive, whole words). Notes columns are exempt: they
                are for us. WorldKeys.csv is a rename table of the old names and is exempt
  5. prefixes   each Strings/UI/<area>.csv holds only its package's key prefixes (IMPL_M1C §11); the
                longest matching prefix decides the owner, so ui.credits.ui.* is frontend.csv's
                even though ui.credits.* is data.csv's

Prints "path:line: message" per finding and ends with "check_ui_strings: clean" or a count; exit
status 1 on findings. Python 3 standard library only.
"""

import argparse
import csv
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# IMPL_M1C §11: Strings/UI/<file> -> key prefixes it owns
OWNERS = {
    "core.csv": ["ui.core.", "ui.fmt."],
    "input.csv": ["ui.act.", "ui.key.", "ui.group."],
    "widgets.csv": ["ui.w."],
    "hud.csv": ["ui.hud."],
    "frontend.csv": ["ui.fe.", "ui.title.", "ui.slots.", "ui.newsaga.", "ui.chapters.", "ui.credits.ui.", "ui.veil."],
    "hub.csv": ["ui.hub.", "ui.journey.", "ui.sky.", "ui.dragon.", "ui.chart.", "ui.codex.", "ui.modal.", "ui.taken."],
    "settings.csv": ["ui.set."],
    "data.csv": ["ui.data.", "ui.boot.", "ui.tip.", "ui.credits.", "ui.fake."],
    "hunt.csv": ["ui.hunt."],
    # M3 (IMPL_M3 §4.3, §5.3): Mór's Chart and the minimap; the brimdreki's fin hides
    "chart.csv": ["ui.chart.title_", "ui.chart.unknown_isle", "ui.chart.charcoal_note", "ui.chart.unfinished", "ui.chart.style", "ui.chart.layer.",
                  "ui.chart.count", "ui.chart.legend", "ui.chart.pin", "ui.chart.unpin", "ui.chart.track", "ui.chart.untrack",
                  "ui.chart.inspect", "ui.chart.me", "ui.chart.choose", "ui.chart.set_pin", "ui.chart.cancel", "ui.chart.toggle",
                  "ui.chart.picker.", "ui.chart.peak", "ui.chart.bearing", "ui.chart.heat_seen", "ui.chart.when.", "ui.chart.readout",
                  "ui.chart.open_sea", "ui.chart.kind.", "ui.chart.ink_reveal", "ui.chart.mor_note.", "ui.hud.tracking", "ui.set.minimap.desc_m3"],
    "look.csv": ["ui.dragon.fin.basalt", "ui.dragon.fin.tideworn", "ui.dragon.fin.storm", "ui.dragon.fin.desc_m3"],
    # M4b (IMPL_M4 §11): perch-and-listen, barks, the lairs and the Hoard's items
    "animal.csv": ["ui.listen.", "ui.bark.", "ui.lair.", "ui.hoard."],
}

# STORY_BIBLE §11.1 and §13: franchise and weapon words never reach the player
FORBIDDEN = ["plasma", "night fury", "bola", "bolas", "dart", "darts", "springald", "springalds", "ballista", "ballistae",
             "berk", "hearthholm", "barbaric"]
FORBIDDEN_RE = re.compile(r"(?<![\w])(" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in FORBIDDEN) + r")(?![\w])", re.I)

# Tables of strings (id,text,notes). Places.csv and WorldKeys.csv are other kinds of table.
NON_STRING_TABLES = {"Places.csv", "WorldKeys.csv"}

CALL_RE = re.compile(r"FDragonStrings\s*::\s*(?:Get|Format)\s*\(\s*(?:FName\s*\(\s*)?TEXT\s*\(\s*\"([^\"]+)\"\s*\)")
LITERAL_RE = re.compile(r"TEXT\s*\(\s*\"(ui\.[A-Za-z0-9_.]+)\"\s*\)")


class Report:
    def __init__(self, root):
        self.n = 0
        self.root = root

    def __call__(self, path, line, msg):
        self.n += 1
        rel = os.path.relpath(path, self.root) if os.path.isabs(path) else path
        print("%s:%s: %s" % (rel, line, msg))


def read_csv(path, report):
    """Rows as (line number, dict); None when the file cannot be read at all."""
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        report(path, 1, "cannot read as UTF-8: %s" % e)
        return None, None
    # DragonCore's reader (Private/Core/DragonCsv.cpp) treats '#' as the first character of a line as
    # a comment; blank those lines (keeping the numbering) so the csv module sees the same table.
    text = "\n".join("" if ln.startswith("#") else ln for ln in text.split("\n"))
    reader = csv.reader(io.StringIO(text))
    try:
        rows = list(reader)
    except csv.Error as e:
        report(path, reader.line_num, "CSV error: %s" % e)
        return None, None
    if not rows:
        report(path, 1, "empty file")
        return None, None
    header = [h.strip() for h in rows[0]]
    out = []
    # csv.reader's line_num counts physical lines; recount so quoted newlines keep numbers right
    line = 1
    for raw in rows[1:]:
        line += 1
        if not raw or all(not c.strip() for c in raw):
            continue
        if len(raw) != len(header):
            report(path, line, "%d columns, the header has %d" % (len(raw), len(header)))
            continue
        out.append((line, dict(zip(header, raw))))
    return header, out


def owner_of(key):
    best, best_len = None, -1
    for fname, prefixes in OWNERS.items():
        for p in prefixes:
            if key.startswith(p) and len(p) > best_len:
                best, best_len = fname, len(p)
    return best


def scan_sources(src_dir):
    """(path, line, key, is_call) for every key the code names."""
    found = []
    for dirpath, _, files in os.walk(src_dir):
        for fn in sorted(files):
            if not fn.endswith((".cpp", ".h", ".inl")):
                continue
            path = os.path.join(dirpath, fn)
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, 1):
                    stripped = line.lstrip()
                    if stripped.startswith("//") or stripped.startswith("*"):
                        continue
                    calls = set()
                    for m in CALL_RE.finditer(line):
                        calls.add(m.group(1))
                        found.append((path, i, m.group(1), True))
                    for m in LITERAL_RE.finditer(line):
                        k = m.group(1)
                        if k in calls:
                            continue
                        found.append((path, i, k, False))
    return found


def is_full_key(k):
    # "ui.boot.proverb." (a prefix the code completes) and printf patterns are not keys; every
    # string key has an area and a name under "ui." (ui.hud.x), so a two-part "ui.objective" is
    # some other id (a marker's) that happens to start the same way
    return "%" not in k and not k.endswith(".") and "{" not in k and k.count(".") >= 2


def main():
    ap = argparse.ArgumentParser(description="Check the interface's string tables.")
    ap.add_argument("--root", default=ROOT, help="repository root (default: this script's)")
    ap.add_argument("--calls-only", action="store_true", help="only FDragonStrings::Get/Format keys must exist")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    strings_dir = os.path.join(root, "Content", "UI", "Strings")
    report = Report(root)

    files = []
    for d in (strings_dir, os.path.join(strings_dir, "UI")):
        if os.path.isdir(d):
            files += [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(".csv")]
    if not files:
        report(strings_dir, 0, "no string tables found")

    keys = {}           # key -> (path, line)
    for path in files:
        header, rows = read_csv(path, report)
        if rows is None:
            continue
        name = os.path.basename(path)
        in_ui = os.path.basename(os.path.dirname(path)) == "UI"
        if name in NON_STRING_TABLES and not in_ui:
            if name == "Places.csv":
                for line, r in rows:
                    for col in ("display", "gloss"):
                        m = FORBIDDEN_RE.search(r.get(col, ""))
                        if m:
                            report(path, line, "player text uses '%s' (%s of %s)" % (m.group(1), col, r.get("id", "?")))
            continue
        if "id" not in header or "text" not in header:
            report(path, 1, "a string table needs id and text columns (has %s)" % ",".join(header))
            continue
        if in_ui and name not in OWNERS:
            report(path, 1, "no owner rule for %s (IMPL_M1C §11): add it to OWNERS" % name)
        for line, r in rows:
            k = r["id"].strip()
            if not k:
                report(path, line, "empty id")
                continue
            if k != r["id"]:
                report(path, line, "id '%s' has surrounding spaces" % r["id"])
            if k in keys:
                p0, l0 = keys[k]
                report(path, line, "duplicate key '%s' (first in %s:%d)" % (k, os.path.relpath(p0, root), l0))
            else:
                keys[k] = (path, line)
            m = FORBIDDEN_RE.search(r["text"])
            if m:
                report(path, line, "player text uses '%s' (%s)" % (m.group(1), k))
            if in_ui and name in OWNERS:
                own = owner_of(k)
                if own != name:
                    report(path, line, "key '%s' belongs in %s, not %s" % (k, own or "(no package's prefix)", name))

    # 3. keys the code uses
    src = os.path.join(root, "Source", "DragonFlight", "Private", "UI")
    used = scan_sources(src) if os.path.isdir(src) else []
    missing = set()
    for path, line, k, is_call in used:
        if not is_full_key(k):
            continue
        if not is_call and a.calls_only:
            continue
        if k not in keys and (path, k) not in missing:
            missing.add((path, k))
            report(path, line, "string key '%s' is in no table%s" % (k, "" if is_call else " (literal)"))

    # Credits.json: "@key" must exist; plain lines are player text too
    credits = os.path.join(root, "Content", "UI", "Credits.json")
    if os.path.isfile(credits):
        try:
            with open(credits, "r", encoding="utf-8") as f:
                doc = json.load(f)
            for si, sec in enumerate(doc.get("sections", [])):
                for s in [sec.get("heading", "")] + list(sec.get("lines", [])):
                    if not isinstance(s, str):
                        report(credits, 0, "section %d: a non-string line" % si)
                    elif s.startswith("@"):
                        if s[1:] not in keys:
                            report(credits, 0, "section %d: '%s' is in no table" % (si, s))
                    else:
                        m = FORBIDDEN_RE.search(s)
                        if m:
                            report(credits, 0, "player text uses '%s'" % m.group(1))
            if doc.get("format") != 1:
                report(credits, 0, "format must be 1")
        except (OSError, ValueError) as e:
            report(credits, 0, "not valid JSON: %s" % e)

    if a.verbose:
        print("check_ui_strings: %d keys in %d files, %d key uses scanned" % (len(keys), len(files), len(used)))
    if report.n:
        print("check_ui_strings: %d finding(s)" % report.n)
        return 1
    print("check_ui_strings: clean (%d keys, %d files)" % (len(keys), len(files)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
