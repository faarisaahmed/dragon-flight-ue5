#!/usr/bin/env python3
"""Inherited-IP grep (IMPL_M3 §6.1.3, STORY_BIBLE §11 and §13): no film-derived or interim name ships.

    python3 Tools/ip_grep.py [--all] [--json] [paths...]          exit 0 clean, 1 findings, 2 usage error

Two scopes, because a word that is banned from the player's eyes can still be a fine internal identifier:
  player  every term: Content/UI/Strings/**/*.csv (text columns; the notes column is the translator's),
          Content/UI/*.json, Data/Story/**/*.json, Data/Input/bindings.json, Data/Dragon/look.json
  all     only the name terms (not plasma, bola...: `Plasma*` stays a code identifier, ROADMAP C1):
          Source/**/*.{h,cpp,inl} string literals only (TEXT("...") and "...", comments ignored), Config/*.ini,
          Data/World/{World,Hunt,Settlements,Places,TerrainPatches}.json, README.md, Docs/World.md, Docs/Guides/*.md

Terms: a built-in core (so the tool works alone) plus Tools/WorldBake/rename.json `terms` (each with scope, a `now`
suggestion, `i` for case-insensitive, `field: "id"` for a string table's key column). Proper nouns match
case-sensitively as whole words, and also (M3 fix round 2) in the forms a name takes in titles, data keys and
file names: ALL CAPS, plural ("Furies"), joined or separated by _ or - ("NightFury", "Night_Fury"), and inside an
identifier at a _ or CamelCase boundary ("T_Toothless_Body", "ToothlessTail"). Names no ordinary word shares
(DISTINCT below: "Berk", "Toothless", "Night Fury"...) match in any case ("night fury", "berk"). Source literals that
read as prose (two words or more, not a log line) are also checked against the player terms ("Plasma blast").
Tools/ip_allow.json lists the files and literals that may say them, with reasons.

  paths...   scan only these files/folders (a file outside both scopes is scanned whole, as scope all)
  --all      audit: apply every term to the all-scope files too, and list allowlisted hits (marked) as well;
             the exit status still counts only hits that are not allowlisted
  --json     machine-readable output

Output: `path:line: term "…" (scope) → suggestion`, then where in the file (JSON path, string id) when that helps.
Python 3 standard library only.
"""

import argparse
import csv
import io
import json
import os
import re
import sys
import unicodedata

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TABLE = os.path.join(ROOT, "Tools", "WorldBake", "rename.json")
ALLOW = os.path.join(ROOT, "Tools", "ip_allow.json")

# The core, from STORY_BIBLE §11.1, §11.4, §13 and ROADMAP C4: enough to keep the tool meaningful if rename.json is
# missing or broken. rename.json's entries extend it and override an entry with the same `was`.
CORE_TERMS = [
    {"was": "Night Fury", "now": "brimdreki (species) / Gestr", "scope": "all"},
    {"was": "Nightwake", "now": "Gestr", "scope": "all"},
    {"was": "Hush", "now": "Gestr", "scope": "all"},
    {"was": "Toothless", "now": "Gestr", "scope": "all"},
    {"was": "Hiccup", "now": "remove", "scope": "all"},
    {"was": "Berk", "now": "Varðey / Varðvík", "scope": "all"},
    {"was": "Outcasts", "now": "remove", "scope": "all"},
    {"was": "Berserkers", "now": "remove", "scope": "all"},
    {"was": "Dragon Hunters", "now": "the Tíund / the Tithe", "scope": "all"},
    {"was": "Grimmel", "now": "remove", "scope": "all"},
    {"was": "Viggo", "now": "remove", "scope": "all"},
    {"was": "Drago", "now": "remove", "scope": "all"},
    {"was": "Johann", "now": "remove", "scope": "all"},
    {"was": "Eret", "now": "remove", "scope": "all"},
    {"was": "Nettle", "now": "Jaðarey", "scope": "all"},
    {"was": "Skerryhold", "now": "Varðvík", "scope": "all"},
    {"was": "Sigrún", "now": "Steðji", "scope": "all"},
    {"was": "Sigrun", "now": "Steðji", "scope": "all"},
    {"was": "Eyvi", "now": "remove", "scope": "all"},
    {"was": "Wrack", "now": "remove", "scope": "all"},
    {"was": "Halvard", "now": "the Tíund", "scope": "all"},
    {"was": "Bellows", "now": "remove", "scope": "all"},
    {"was": "Kilnback", "now": "remove", "scope": "all"},
    {"was": "Freewing", "now": "Mávastakkr", "scope": "all"},
    {"was": "riders", "now": "none: a creel (§13)", "scope": "player", "i": True},
    {"was": "Hearthholm", "now": "Varðey", "scope": "all"},
    {"was": "Trapper", "now": "Ketill", "scope": "all"},
    {"was": "Windfree", "now": "Mávastakkr", "scope": "all"},
    {"was": "Barbaric", "now": "Brimeyjar", "scope": "all"},
    {"was": "bola", "now": "hand fleyg-net", "scope": "player", "i": True},
    {"was": "dart", "now": "remove", "scope": "player", "i": True},
    {"was": "ballista", "now": "fleyg-net frame", "scope": "player", "i": True},
    {"was": "springald", "now": "fleyg-net frame", "scope": "player", "i": True},
    {"was": "plasma", "now": "spark", "scope": "player", "i": True},
    {"was": "first film", "now": "remove", "scope": "all", "i": True},
    {"was": "Strike class", "now": "remove", "scope": "all", "i": True},
]

# Proper nouns no ordinary word shares: these match in any case too ("night fury", "berk", "toothless_tail").
# Words that are also plain English (hush, nettle, bellows, trapper, outcast, villainy...) stay case-sensitive.
DISTINCT = {
    "Night Fury", "Light Fury", "Nightwake", "Toothless", "Hiccup", "Berk", "Grimmel", "Viggo", "Stoick", "Astrid",
    "Gobber", "Fishlegs", "Snotlout", "Ruffnut", "Tuffnut", "Valka", "Nadder", "Zippleback", "Monstrous Nightmare",
    "Hookfang", "Meatlug", "Stormfly", "Cloudjumper", "Bewilderbeast", "Dagur", "Stormcutter", "Skrill", "Thunderdrum",
    "Whispering Death", "Typhoomerang", "Snaptrapper", "Gronckle", "Hobblegrunt", "Changewing", "Scuttleclaw",
    "Sandbuster", "Fireworm", "Wingmaiden", "Bog-Burglar", "Hearthholm", "Skerryhold", "Kilnback", "Freewing",
    "Windfree", "Wyrmspire", "Marketstead", "Crowhead", "Wrathholm", "Mossback Isle", "Quietmoor", "Dunebreak Isle",
    "Clawshore", "Sirenstone", "Reedthief Isle", "Wildwing Cliffs", "Mirefall Bog", "Boulderback Isle",
}

PLAYER_GLOBS = ["Content/UI/Strings/**/*.csv", "Content/UI/*.json", "Data/Story/**/*.json", "Data/Input/bindings.json",
                "Data/Dragon/look.json"]
ALL_GLOBS = ["Source/**/*.h", "Source/**/*.cpp", "Source/**/*.inl", "Config/*.ini",
             "Data/World/World.json", "Data/World/Hunt.json", "Data/World/Settlements.json", "Data/World/Places.json",
             "Data/World/TerrainPatches.json", "README.md", "Docs/World.md", "Docs/Guides/*.md"]

SKIP_DIRS = {".git", "Intermediate", "Binaries", "Saved", "DerivedDataCache", "node_modules", "__pycache__", ".vs", ".idea"}
TEXT_EXT = {".h", ".hpp", ".cpp", ".inl", ".cs", ".py", ".js", ".mjs", ".json", ".csv", ".md", ".ini", ".txt", ".sh",
            ".ts", ".html", ".css", ".xml", ".yaml", ".yml", ".usf", ".ush"}
SOURCE_EXT = {".h", ".hpp", ".cpp", ".inl", ".cs"}

# String-table columns that are never shown to the player.
CSV_SKIP_COLS = {"id", "kind", "notes", "note"}


# --- terms and the allowlist -------------------------------------------------------------------------------

def nfc(s):
    return unicodedata.normalize("NFC", s)


class Term:
    def __init__(self, d):
        self.was = nfc(str(d["was"]))
        self.now = d.get("now", "")
        self.scope = d.get("scope", "player")
        if self.scope not in ("player", "all"):
            raise ValueError("term %r: scope %r (want player or all)" % (self.was, self.scope))
        self.nocase = bool(d.get("i", False))
        self.field = d.get("field", "text")
        self.variants = []
        if self.field == "id":
            self.rx = None      # an exact string-table id, not a word
        else:
            words = self.was.split()
            body = r"\s+".join(re.escape(w) for w in words)
            # A cheap substring test first: 150 regexes over every literal of the Source tree is slow otherwise.
            # (A trailing y is dropped so the plural "Furies" still passes it.)
            self.needle = re.split(r"[-']", words[0].lower())[0]
            if len(words) == 1 and len(self.needle) > 3 and self.needle.endswith("y"):
                self.needle = self.needle[:-1]
            # Whole words: no letter, digit or underscore either side (Unicode-aware, so "Berk" is not in "Berkø").
            self.rx = re.compile(r"(?<!\w)" + body + r"(?!\w)", re.IGNORECASE if self.nocase else 0)
            if not self.nocase:
                self.variants = [re.compile(v, f) for v, f in variant_patterns(words, self.was in DISTINCT)]


# Identifier-aware edges for the variants: not inside a word, but a _ / digit / CamelCase hump is an edge
# ("T_Toothless_Body", "ToothlessTail", "skToothless"). (?-i:...) keeps the hump test case-sensitive.
_LEFT = r"(?:(?<![^\W\d_])|(?-i:(?<=[a-z])(?=[A-Z])))"
_RIGHT = r"(?:(?![^\W\d_])|(?-i:(?<=[a-z])(?=[A-Z])))"
_JOIN = r"[\s_-]*"


def _plural(word, upper):
    """The last word with an optional plural: Fury -> Fur(?:y|ies), Berk -> Berk(?:e?s)?."""
    if len(word) > 3 and word[-1] in "yY" and word[-2].lower() not in "aeiou":
        stem, y, ies = word[:-1], word[-1], ("IES" if upper else "ies")
        return re.escape(stem) + "(?:%s|%s)" % (re.escape(y), ies)
    return re.escape(word) + ("(?:E?S)?" if upper else "(?:e?s)?")


def variant_patterns(words, distinct):
    """(pattern, flags) for the forms a proper noun takes outside prose (see the module docstring)."""
    out = []
    for upper in (False, True):
        ws = [w.upper() for w in words] if upper else list(words)
        # Words already joined by a hyphen ("Bog-Burglar") may also be joined by _ or nothing.
        parts = [_JOIN.join(re.escape(p) for p in w.split("-")) for w in ws[:-1]]
        last = ws[-1].split("-")
        parts.append(_JOIN.join([re.escape(p) for p in last[:-1]] + [_plural(last[-1], upper)]))
        out.append((_LEFT + _JOIN.join(parts) + _RIGHT, 0))
    if distinct:
        parts = [_JOIN.join(re.escape(p) for p in w.split("-")) for w in words[:-1]]
        last = words[-1].split("-")
        parts.append(_JOIN.join([re.escape(p) for p in last[:-1]] + [_plural(last[-1], False)]))
        out.append((_LEFT + _JOIN.join(parts) + _RIGHT, re.IGNORECASE))
    return out


def load_terms(table_path, problems):
    by_key = {}
    for d in CORE_TERMS:
        t = Term(d)
        by_key[(t.was.lower() if t.nocase else t.was, t.field)] = t
    try:
        with open(table_path, "r", encoding="utf-8") as f:
            extra = json.load(f).get("terms", [])
    except (OSError, ValueError) as e:
        problems.append("%s: %s (using the built-in core terms only)" % (os.path.relpath(table_path, ROOT), e))
        extra = []
    for d in extra:
        try:
            t = Term(d)
        except (KeyError, ValueError, re.error) as e:
            problems.append("rename.json terms: %s" % e)
            continue
        # The same word listed case-sensitively and -insensitively would report twice; the insensitive one wins.
        if t.nocase:
            by_key.pop((t.was, t.field), None)
            by_key[(t.was.lower(), t.field)] = t
        elif not ((t.was.lower(), t.field) in by_key and by_key[(t.was.lower(), t.field)].nocase):
            by_key[(t.was, t.field)] = t
    return list(by_key.values())


def glob_rx(pattern):
    """Path glob -> regex: ** crosses folders, * and ? do not."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
            continue
        if pattern.startswith("**", i):
            out += ".*"
            i += 2
            continue
        out += "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
        i += 1
    return re.compile(out + r"\Z")


class Allow:
    def __init__(self, path, problems):
        self.rules = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                rows = json.load(f)
        except (OSError, ValueError) as e:
            problems.append("%s: %s (no allowlist)" % (os.path.relpath(path, ROOT), e))
            rows = []
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict) or "path" not in r or not r.get("reason"):
                problems.append("ip_allow.json: every entry needs path and reason: %r" % (r,))
                continue
            self.rules.append((glob_rx(r["path"]), nfc(r.get("term", "*")), nfc(r.get("literal", "")), r["reason"]))

    def whole_file(self, rel):
        """A file every term is allowed in (term "*", no literal): not even opened."""
        for rx, term, lit, reason in self.rules:
            if term == "*" and not lit and rx.match(rel):
                return reason
        return None

    def reason(self, rel, term, chunk):
        for rx, t, lit, reason in self.rules:
            if (t == "*" or t == term.was or (term.nocase and t.lower() == term.was.lower())) \
                    and (not lit or lit in chunk) and rx.match(rel):
                return reason
        return None


# --- the files ---------------------------------------------------------------------------------------------

def walk_files(base):
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            yield os.path.join(d, f)


def rel_of(p):
    return os.path.relpath(os.path.abspath(p), ROOT).replace(os.sep, "/")


PLAYER_RX = [glob_rx(g) for g in PLAYER_GLOBS]
ALL_RX = [glob_rx(g) for g in ALL_GLOBS]


def scope_of(rel):
    if any(r.match(rel) for r in PLAYER_RX):
        return "player"
    if any(r.match(rel) for r in ALL_RX):
        return "all"
    return None


def scan_roots():
    """The folders and files the default scopes live in (walking the whole repo would list the heightmaps' folder
    and every build product for nothing)."""
    return sorted({g.split("*")[0] for g in PLAYER_GLOBS + ALL_GLOBS})


def default_files():
    seen = set()
    for top in scan_roots():
        p = os.path.join(ROOT, top)
        if os.path.isfile(p):
            cands = [p]
        elif os.path.isdir(p):
            cands = walk_files(p)
        else:
            continue
        for f in cands:
            rel = rel_of(f)
            if rel not in seen and scope_of(rel):
                seen.add(rel)
                yield f, rel, scope_of(rel)


def given_files(paths):
    seen = set()
    for p in paths:
        ap = os.path.abspath(p)
        if not os.path.exists(ap):
            raise FileNotFoundError(p)
        cands = [ap] if os.path.isfile(ap) else walk_files(ap)
        for f in cands:
            if os.path.splitext(f)[1].lower() not in TEXT_EXT:
                continue
            rel = rel_of(f)
            if rel in seen:
                continue
            seen.add(rel)
            yield f, rel, scope_of(rel) or "all"


# --- chunkers: (line, text, where) for every piece of text a file shows --------------------------------------

def chunks_text(text):
    # The whole file at once: a name wrapped across a Markdown line ("Sheep\nIsland") still matches; the scan
    # turns each match's offset back into a line.
    yield 1, text, "", "text"


INCLUDE_RX = re.compile(r"#\s*include\b[^\n]*")
RAW_RX = re.compile(r'(?:u8|[uUL])?R"([^()\\\s"]{0,16})\(')


def chunks_source(text):
    """String literals only, with the line each starts on. Comments and #include paths are skipped; raw strings
    (R"x(...)x") and character literals are understood so a quote inside them does not derail the lexer."""
    i, n, line = 0, len(text), 1
    at_line_start = True
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
            at_line_start = True
            continue
        if c in " \t\r":
            i += 1
            continue
        if at_line_start and c == "#":
            m = INCLUDE_RX.match(text, i)
            if m:
                i = m.end()
                continue
        at_line_start = False
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            line += text.count("\n", i, j)
            i = j
            continue
        m = RAW_RX.match(text, i) if c in "uULR" else None
        if m and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            end = ")" + m.group(1) + '"'
            start = m.end()
            j = text.find(end, start)
            j = n if j < 0 else j
            yield line, text[start:j], "", "literal"
            line += text.count("\n", i, j)
            i = j + len(end)
            continue
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"' and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            lit = text[i + 1:j]
            yield line, lit, "", "prose" if is_prose(lit) and not in_log_call(text, i) else "literal"
            i = j + 1
            continue
        if c == "'":
            # C++14 digit separator (1'000'000): not a character literal.
            if i > 0 and text[i - 1].isalnum() and i + 1 < n and text[i + 1].isalnum() and text[i - 1] not in "uUL":
                i += 1
                continue
            j = i + 1
            while j < n and text[j] != "'" and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        i += 1


PROSE_RX = re.compile(r"[^\W\d_]{2,}[ ,;:.!?]+[^\W\d_]{2,}")
LOG_CALL_RX = re.compile(r"\b(?:UE_LOG|UE_CLOG|checkf|ensureMsgf|verifyf|DragonStoryTrace::Log|DFLOG\w*)\s*\(")


def is_prose(lit):
    """A literal that reads as words for a person ("Plasma blast", "Highest point %d m"), not a key, path or tag."""
    t = lit.strip()
    return bool(PROSE_RX.search(t)) and not t.startswith(("[", "/", "-", "#")) and "/" not in t.split(" ")[0]


def in_log_call(text, pos):
    """Is the literal at pos inside a log or assert call's arguments (the statement up to it names one)?"""
    start = max(text.rfind(";", 0, pos), text.rfind("{", 0, pos), text.rfind("}", 0, pos)) + 1
    return bool(LOG_CALL_RX.search(text, start, pos))


def chunks_json(text):
    """Every string (keys too: World.json's biomes are keyed by island) with its line and JSON path. A small
    tokenizer rather than json.load so a minified file still reports where a name sits."""
    stack = []          # [kind, key or index, expecting a key]
    i, n, line = 0, len(text), 1

    def path():
        out = ""
        for kind, k, _ in stack:
            if kind == "o":
                if k is not None:
                    out += ("." if out else "") + str(k)
            else:
                out += "[%d]" % k
        return out

    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif c in " \t\r":
            i += 1
        elif c == "{":
            stack.append(["o", None, True])
            i += 1
        elif c == "[":
            stack.append(["a", 0, False])
            i += 1
        elif c in "}]":
            if stack:
                stack.pop()
            i += 1
        elif c == ",":
            if stack:
                if stack[-1][0] == "o":
                    stack[-1][2] = True
                else:
                    stack[-1][1] += 1
            i += 1
        elif c == ":":
            if stack:
                stack[-1][2] = False
            i += 1
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            raw = text[i:j + 1]
            try:
                s = json.loads(raw)
            except ValueError:
                s = raw[1:-1]
            if stack and stack[-1][0] == "o" and stack[-1][2]:
                stack[-1][1] = s
                yield line, s, path() + " (key)", "json"
            elif not (stack and stack[-1][0] == "o" and is_note_key(stack[-1][1])):
                yield line, s, path(), "json"
            line += raw.count("\n")
            i = j + 1
        else:
            i += 1


def is_note_key(k):
    """A developer's note inside a data file ("_note", "notes", World.json's "biomesNote"): like a comment in the
    source or the notes column of a string table, never shown, so exempt."""
    return isinstance(k, str) and (k.startswith("_") or k.lower() in ("note", "notes", "comment", "comments")
                                   or k.endswith("Note"))


def chunks_csv(text):
    """String tables (id,text,notes): the text column, plus the id for `field: id` terms. Other tables
    (Places.csv, WorldKeys.csv): every column but id/kind/notes. '#' lines are DragonCsv.cpp comments."""
    text = "\n".join("" if ln.startswith("#") else ln for ln in text.split("\n"))
    reader = csv.reader(io.StringIO(text))
    header = None
    prev = 0
    for row in reader:
        start = prev + 1
        prev = reader.line_num
        if header is None:
            header = [h.strip() for h in row]
            continue
        if not row or all(not c.strip() for c in row):
            continue
        rec = dict(zip(header, row))
        rid = rec.get("id", rec.get(header[0], ""))
        if "id" in rec:
            yield start, rec["id"], rid, "id"
        cols = ["text"] if "text" in header else [h for h in header if h not in CSV_SKIP_COLS]
        for col in cols:
            if rec.get(col):
                yield start, rec[col], "%s %s" % (rid, col) if col != "text" else rid, "text"


def chunks_for(rel, text):
    ext = os.path.splitext(rel)[1].lower()
    if ext in SOURCE_EXT:
        return chunks_source(text)
    if ext == ".json":
        return chunks_json(text)
    if ext == ".csv":
        return chunks_csv(text)
    return chunks_text(text)


# --- the scan ----------------------------------------------------------------------------------------------

def scan_file(path, rel, scope, terms, allow, audit):
    whole = allow.whole_file(rel)
    if whole and not audit:
        return [], None
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            text = nfc(f.read())
    except OSError as e:
        return [], "%s: %s" % (rel, e)
    active = [t for t in terms if audit or scope == "player" or t.scope == "all"]
    text_terms = [t for t in active if t.rx is not None]
    # A Source literal that reads as prose may reach the player (a legacy HUD label, an FText): every term applies.
    prose_terms = [t for t in terms if t.rx is not None]
    id_terms = {t.was: t for t in active if t.field == "id"}
    out = []
    for line, chunk, where, kind in chunks_for(rel, text):
        if kind == "id":
            t = id_terms.get(chunk)
            if t:
                out.append(finding(rel, line, t, chunk, where, allow.reason(rel, t, chunk)))
            continue
        hits = []
        low = chunk.lower()
        for t in (prose_terms if kind == "prose" else text_terms):
            if t.needle not in low:
                continue
            for rx in [t.rx] + t.variants:
                for m in rx.finditer(chunk):
                    hits.append((m.start(), m.end(), t))
        # Longest match wins where terms overlap ("Trapper's Hold" over "Trapper"): one report per spot.
        hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
        taken_end = -1
        for s, e, t in hits:
            if s < taken_end:
                continue
            taken_end = e
            # The allowlist's `literal` is tested against the string literal, or the match's own line in a text file.
            ctx = chunk if kind != "text" else line_around(chunk, s)
            out.append(finding(rel, line + chunk.count("\n", 0, s), t, ctx, where, allow.reason(rel, t, ctx), chunk[s:e],
                               s - (chunk.rfind("\n", 0, s) + 1) if kind == "text" else s))
    return out, None


def line_around(text, pos):
    a = text.rfind("\n", 0, pos) + 1
    b = text.find("\n", pos)
    return text[a:] if b < 0 else text[a:b]


def finding(rel, line, term, chunk, where, allowed, matched=None, col=0):
    lo = max(0, col - 40)
    snippet = chunk[lo:col + 60].replace("\n", " ").strip()
    return {"path": rel, "line": line, "term": term.was, "matched": " ".join((matched or term.was).split()), "scope": term.scope,
            "now": term.now, "where": where, "snippet": snippet, "allowed": allowed}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find inherited-IP names in shipped strings (IMPL_M3 §6.1.3).")
    ap.add_argument("paths", nargs="*", help="files or folders (default: the player and all scopes)")
    ap.add_argument("--all", action="store_true", help="audit: every term everywhere, allowlisted hits listed too")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--table", default=TABLE, help=argparse.SUPPRESS)
    ap.add_argument("--allow", default=ALLOW, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)

    problems = []
    terms = load_terms(a.table, problems)
    allow = Allow(a.allow, problems)
    try:
        files = list(given_files(a.paths) if a.paths else default_files())
    except FileNotFoundError as e:
        print("ip_grep: no such path: %s" % e, file=sys.stderr)
        return 2

    findings, scanned = [], 0
    for path, rel, scope in files:
        got, err = scan_file(path, rel, scope, terms, allow, a.all)
        scanned += 1
        if err:
            problems.append(err)
        findings.extend(got)

    bad = [f for f in findings if not f["allowed"]]
    shown = findings if a.all else bad
    if a.json:
        json.dump({"findings": shown, "count": len(bad), "allowed": len(findings) - len(bad), "scanned": scanned,
                   "terms": len(terms), "problems": problems}, sys.stdout, ensure_ascii=False, indent=1)
        print()
    else:
        for f in shown:
            where = "  @ %s" % f["where"] if f["where"] else ""
            if not f["where"] and f["snippet"] != f["matched"]:
                where = "  … %s" % f["snippet"]
            tag = "  [allowed: %s]" % f["allowed"] if f["allowed"] else ""
            seen = "" if f["matched"] == f["term"] else " (as \"%s\")" % f["matched"]
            print('%s:%d: term "%s"%s (%s) → %s%s%s' % (f["path"], f["line"], f["term"], seen, f["scope"], f["now"], where, tag))
        for p in problems:
            print("ip_grep: warning: %s" % p, file=sys.stderr)
        nfiles = len({f["path"] for f in bad})
        print("ip_grep: %s (%d files scanned, %d terms%s)" % (
            "%d finding(s) in %d file(s)" % (len(bad), nfiles) if bad else "clean", scanned, len(terms),
            ", %d allowlisted hit(s)" % (len(findings) - len(bad)) if a.all else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
