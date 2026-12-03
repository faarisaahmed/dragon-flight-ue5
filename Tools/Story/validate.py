#!/usr/bin/env python3
"""Tools/Story/validate.py - check Data/Story on the dev Mac before it reaches the mini.

    python3 Tools/Story/validate.py [--dot OUT_DIR] [--strict] [--quiet]

The game's parsers (DragonCore::LoadStory, DialogueTable, SceneData) reject bad data at load time on
the mini, which costs a build-and-run round trip. This script runs the same rules here, plus the
ones only a whole-story view can check (IMPL_M1AB.md §9.1):

  1. schema      story.json, every chapter, dialogue, scene and endings file (IMPL §5 formats;
                 unknown keys are errors, archetype params are checked per type)
  2. reach       every beat reachable from 'start'; every beat has a way to the chapter end;
                 every goto / failGoto / option goto / start / next resolves
  3. keys        every line id exists in every language; every '@key' exists in dialogue strings
                 or Content/UI/Strings/DragonUI.csv; every speaker id exists in Places.csv;
                 subtitles fit 2 x 42 characters per card (a warning when a line needs two cards)
  4. sites       'site:' references are errors until Data/Sites/<id>.json exists (M4)
  5. bounds      every point within +-22 km (inside the world-edge current)
  6. fallbacks   every search beat has fallback.after; every choice default names an option
  7. ip          franchise names (whole words, case-sensitive) in Data/Story and Content/UI/Strings;
                 player-facing text also may not say plasma / Hearthholm / Trapper / Windfree
  8. pacing      straight legs between consecutive beat targets on every path: more than 90 s at
                 cruise with no 'incidents' on the arriving beat is an error

Outputs: <OUT_DIR>/<chapter>.dot (default Saved/Story; beats coloured by type, the autoplay path
in bold) and a printed minimum-path estimate. Exit status 1 on any error (with --strict, on any
warning too). When DragonUI.csv or Places.csv does not exist yet, the checks that need it are
reported as SKIPPED rather than failed. Python 3 standard library only.
"""

import argparse
import csv
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORY = os.path.join(ROOT, "Data", "Story")
STRINGS = os.path.join(ROOT, "Content", "UI", "Strings")
WORLD_JSON = os.path.join(ROOT, "Data", "World", "World.json")
SITES = os.path.join(ROOT, "Data", "Sites")

WORLD_LIMIT_M = 22000.0          # the world-edge current starts here (45 km terrain, +-22.5 km)
LEG_LIMIT_S = 90.0               # ROADMAP C29: no straight leg longer than this at cruise without an incident
SUB_CHARS, SUB_LINES = 42, 2     # SYS_UI §5.12: two lines of 42 per card
DEFAULT_HOLD_S, DEFAULT_ADVANCE_S = 0.35, 1.4   # DragonCore::Beat defaults

WEATHERS = ("clear", "fair", "overcast", "rain", "storm", "fog")
COMPARE_KEYS = ("eq", "ne", "ge", "le", "gt", "lt")

# Per-archetype params (DragonStoryModel.cpp AllowedParams; IMPL §5.3's table).
ARCHETYPE_PARAMS = {
    "custom": (),
    "search": ("at", "r", "aglMax", "warmth"),
    "approach": ("at", "r", "speedMax", "scareR", "scareSpeed", "onScare"),
    "recon": ("points", "r", "dwell", "need", "showMarks"),
    "liberate": ("points", "r", "need", "hold", "grounded", "prompt"),
    "escape": ("from", "distance", "timeLimit", "failGoto"),
    "choice": ("options", "default"),
    "interact": ("at", "r", "hold", "grounded", "prompt"),
    "inspect": ("points", "r", "restAt", "restR", "rest"),
    "deliver": ("at", "r", "aglMax", "requireFlag"),
    "listen": ("at", "r", "lines", "still", "gap"),
}
# Param defaults the estimate needs (DragonCore::BeatParams).
PARAM_DEFAULTS = {"r": 30.0, "hold": 1.0, "dwell": 1.5, "rest": 3.0, "distance": 500.0, "gap": 0.6, "need": 0}

BEAT_KEYS = ("id", "type", "objective", "sub", "directions", "sky", "params", "enter", "trigger",
             "hold", "advance", "hints", "fallback", "exit", "next", "noSave", "incidents", "autoplay", "par")
CAST_ACTS = ("idle", "walk", "tend", "sit", "work", "kneel", "point", "chat", "row", "stand", "brace", "lying", "cower")
STORY_SFX = ("horn_lyngey", "horn_saetrey", "horn_vardvik", "calving", "bell", "bark", "wind_rush", "wings_open", "falcon_bells", "seal_cry", "crank")

# The keys the code itself reads from DragonUI.csv (IMPL §5.7).
UI_REQUIRED_KEYS = (["warm.lower", "warm.close", "warm.closer", "warm.here"]
                    + ["dir." + d for d in ("n", "ne", "e", "se", "s", "sw", "w", "nw")]
                    + ["hint.compass", "ui.prompt.interact", "ui.prompt.free", "ui.prompt.hold_still",
                       "ui.scene.skip", "ui.save.saving", "ui.subtitle.distant", "ui.chapter.eyebrow",
                       "ui.story.weather_held", "toast.journal", "toast.hoard", "toast.discovery", "story.scared"])

# IMPL §9.1 check 7. Hard list: anywhere in the files, whole words, case-sensitive.
IP_NAMES = ("Night Fury", "Light Fury", "Toothless", "Hiccup", "Stoick", "Astrid", "Gobber", "Fishlegs",
            "Snotlout", "Ruffnut", "Tuffnut", "Valka", "Drago", "Grimmel", "Berk", "Gronckle", "Nadder",
            "Zippleback", "Monstrous Nightmare", "Hookfang", "Meatlug", "Stormfly", "Cloudjumper",
            "Bewilderbeast", "Dagur", "Viggo", "Ryker", "Hooligan", "Barbaric Archipelago")
# Soft list: player-facing text only (STORY_BIBLE §11.4). "plasma" is matched in any case.
IP_PLAYER_WORDS = ("plasma", "Hearthholm", "Trapper", "Windfree")

TYPE_COLOURS = {
    "custom": "#d9d9d9", "search": "#9ecae1", "approach": "#a1d99b", "recon": "#c6dbef",
    "liberate": "#fdae6b", "escape": "#fc9272", "choice": "#fff2a8", "interact": "#bcbddc",
    "inspect": "#c7e9c0", "deliver": "#fdd0a2", "listen": "#f2c4de",
}


# --- reporting ------------------------------------------------------------------------------

class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.skipped = []
        self.counts = {}          # check name -> errors found by it

    def error(self, check, where, msg):
        self.errors.append("%s: %s" % (where, msg) if where else msg)
        self.counts[check] = self.counts.get(check, 0) + 1

    def warn(self, where, msg):
        self.warnings.append("%s: %s" % (where, msg) if where else msg)

    def skip(self, msg):
        if msg not in self.skipped:
            self.skipped.append(msg)


def rel(path):
    return os.path.relpath(path, ROOT)


# --- strict JSON (no comments, no trailing commas, no duplicate keys, no NaN) ---------------

class DuplicateKey(ValueError):
    pass


def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise DuplicateKey("duplicate key '%s'" % k)
        out[k] = v
    return out


def _no_constants(name):
    raise ValueError("'%s' is not JSON" % name)


def load_json(path, rep, check="schema"):
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        rep.error(check, rel(path), "cannot be read (%s)" % e.strerror)
        return None
    except UnicodeDecodeError:
        rep.error(check, rel(path), "is not UTF-8")
        return None
    if text.startswith("﻿"):
        rep.error(check, rel(path), "starts with a byte-order mark (the game's parser rejects it)")
        text = text[1:]
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
    except DuplicateKey as e:
        rep.error(check, rel(path), str(e))
    except ValueError as e:
        rep.error(check, rel(path), "invalid JSON: %s" % e)
    return None


def read_csv(path, rep, columns):
    """Rows as dicts, or None when the file does not exist yet."""
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        rep.error("keys", rel(path), "cannot be read as UTF-8 CSV (%s)" % e)
        return []
    if not rows:
        rep.error("keys", rel(path), "is empty")
        return []
    header = [h.strip().lstrip("﻿") for h in rows[0]]
    if header[:len(columns)] != list(columns):
        rep.error("keys", rel(path), "header must start %s (got %s)" % (",".join(columns), ",".join(header)))
        return []
    out = []
    for i, r in enumerate(rows[1:], start=2):
        if not r or all(not c.strip() for c in r):
            continue
        d = {c: (r[k] if k < len(r) else "") for k, c in enumerate(header)}
        d["_line"] = i
        out.append(d)
    return out


# --- small type helpers ---------------------------------------------------------------------

def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_int(v):
    return is_num(v) and float(v) == int(v)


def is_str(v, nonempty=False):
    return isinstance(v, str) and (bool(v) or not nonempty)


def unknown_keys(obj, allowed):
    return [k for k in obj if k != "_note" and k not in allowed]


def real_keys(obj):
    return [k for k in obj if k != "_note"]


def valid_ref(s):
    # M5: "lair:<id>[.part]" and "place:<Places.json id>" are resolved by the game (IMPL_M5 §3.3).
    return (s in ("home", "spawn") or (s.startswith("pt:") and len(s) > 3) or (s.startswith("isle:") and len(s) > 5)
            or (s.startswith("lair:") and len(s) > 5) or (s.startswith("place:") and len(s) > 6))


def point_error(v):
    """None when v is a valid point ([x,y], [x,y,z] or a reference string)."""
    if isinstance(v, str):
        return None if valid_ref(v) else "point '%s' must be [x,y], [x,y,z], \"pt:<name>\", \"home\", \"spawn\" or \"isle:<id>\"" % v
    if isinstance(v, list) and len(v) in (2, 3) and all(is_num(c) for c in v):
        return None
    return "a point must be [x,y], [x,y,z] or a reference string"


def vec_ok(v):
    return isinstance(v, list) and len(v) in (2, 3) and all(is_num(c) for c in v)


# --- what the data uses (filled while checking the schema) ----------------------------------

class Uses:
    def __init__(self):
        self.lines = []        # (line id, where)
        self.keys = []         # ('@key' without @, where)
        self.literals = []     # (text, where): player-facing text written without '@'
        self.scenes = []       # (scene id, where)
        self.discover = []     # (place id, where)
        self.points = []       # (point json, where)

    def text(self, v, where):
        if not is_str(v) or not v:
            return
        if v.startswith("@"):
            self.keys.append((v[1:], where))
        else:
            self.literals.append((v, where))


# --- conditions (DragonCondEval.h grammar) --------------------------------------------------

def check_cond(c, where, rep, uses):
    """Returns an error message, or None. Collects what the tree references."""
    if not isinstance(c, dict):
        return "a condition must be an object"
    keys = real_keys(c)
    if len(keys) != 1:
        return "a condition object needs exactly one key (got %d)" % len(keys)
    k = keys[0]
    v = c[k]
    if k in ("all", "any"):
        if not isinstance(v, list):
            return "%s: must be an array of conditions" % k
        bare = [i for i, m in enumerate(v) if isinstance(m, dict) and real_keys(m) == ["held"] and is_num(m["held"])]
        if bare and k == "any":
            return "any[%d]: held: a bare number is only allowed inside \"all\"" % bare[0]
        if len(bare) > 1:
            return "all: more than one bare \"held\""
        if bare and v[bare[0]]["held"] < 0:
            return "all: held: seconds must be >= 0"
        if bare and len(v) == 1:
            return "all: held: nothing else in the \"all\" to hold"
        for i, m in enumerate(v):
            if i in bare:
                continue
            e = check_cond(m, where, rep, uses)
            if e:
                return "%s[%d]: %s" % (k, i, e)
        return None
    if k == "not":
        e = check_cond(v, where, rep, uses)
        return "not: " + e if e else None
    if k in ("always", "never"):
        return None if v is True else "%s: must be true" % k
    if k == "near":
        if not isinstance(v, dict):
            return "near: must be an object {at, r, aglMax}"
        u = unknown_keys(v, ("at", "r", "aglMax"))
        if u:
            return "near: unknown key '%s'" % u[0]
        if "at" not in v:
            return "near: 'at' is required"
        pe = point_error(v["at"])
        if pe:
            return "near: 'at': " + pe
        uses.points.append((v["at"], where))
        if not is_num(v.get("r")):
            return "near: 'r' is required (a number)"
        if v["r"] < 0:
            return "near: 'r' must be >= 0"
        if "aglMax" in v and not is_num(v["aglMax"]):
            return "near: 'aglMax' must be a number"
        return None
    if k in ("aglMax", "aglMin", "speedMax", "speedMin", "elapsed"):
        return None if is_num(v) else "%s: must be a number" % k
    if k in ("grounded", "airborne", "swimming", "interact", "perched", "sprawled"):
        return None if isinstance(v, bool) else "%s: must be true or false" % k
    if k == "need":
        if not isinstance(v, dict):
            return "need: must be {\"name\":fed|wind|wear|wet,\"<op>\":value}"
        if v.get("name") not in ("fed", "wind", "wear", "wet"):
            return "need: 'name' must be fed, wind, wear or wet"
        found = 0
        for kk in real_keys(v):
            if kk == "name":
                continue
            if kk not in COMPARE_KEYS:
                return "need: unknown key '%s'" % kk
            if not is_num(v[kk]):
                return "need: '%s' must be a number" % kk
            found += 1
        return None if found == 1 else "need: needs exactly one of eq, ne, ge, le, gt, lt"
    if k == "held":
        if is_num(v):
            return "held: a bare number is only allowed inside \"all\" (use {\"s\":..,\"cond\":..})"
        if not isinstance(v, dict):
            return "held: must be {\"s\":seconds,\"cond\":condition}"
        u = unknown_keys(v, ("s", "cond"))
        if u:
            return "held: unknown key '%s'" % u[0]
        if not is_num(v.get("s")) or v["s"] < 0:
            return "held: 's' (seconds >= 0) is required"
        if "cond" not in v:
            return "held: 'cond' is required"
        e = check_cond(v["cond"], where, rep, uses)
        return "held: cond: " + e if e else None
    if k == "timeOfDay":
        if not isinstance(v, dict):
            return "timeOfDay: must be {\"from\":h,\"to\":h}"
        u = unknown_keys(v, ("from", "to"))
        if u:
            return "timeOfDay: unknown key '%s'" % u[0]
        for h in ("from", "to"):
            if not is_num(v.get(h)):
                return "timeOfDay: '%s' is required" % h
            if not 0 <= v[h] <= 24:
                return "timeOfDay: hours must be within 0..24"
        return None
    if k in ("flag", "regard", "kinCount"):
        if k == "flag" and isinstance(v, str):
            return None if v else "flag: the name is empty"
        if not isinstance(v, dict):
            return "%s: must be an object with one of eq, ne, ge, le, gt, lt" % k
        named = {"flag": "name", "regard": "place"}.get(k)
        if named and not is_str(v.get(named), True):
            return "%s: '%s' (a string) is required" % (k, named)
        found = 0
        for kk in real_keys(v):
            if kk == named:
                continue
            if kk not in COMPARE_KEYS:
                return "%s: unknown key '%s'" % (k, kk)
            if not is_num(v[kk]):
                return "%s: '%s' must be a number" % (k, kk)
            found += 1
        return None if found == 1 else "%s: needs exactly one of eq, ne, ge, le, gt, lt" % k
    if k in ("sceneDone", "said", "discovered", "visited"):
        if not is_str(v, True):
            return "%s: must be a non-empty id string" % k
        if k == "said":
            uses.lines.append((v, where))
        elif k == "sceneDone":
            uses.scenes.append((v, where))
        return None
    if k == "choice":
        if not isinstance(v, dict):
            return "choice: must be {\"beat\":id,\"is\":option}"
        u = unknown_keys(v, ("beat", "is"))
        if u:
            return "choice: unknown key '%s'" % u[0]
        if not is_str(v.get("beat"), True) or not is_str(v.get("is"), True):
            return "choice: 'beat' and 'is' (strings) are required"
        return None
    return "unknown condition '%s'" % k


def cond_near_points(c):
    """Every near.at in a condition tree, depth-first (autoplay's choice and custom goals)."""
    out = []
    if isinstance(c, dict):
        for k, v in c.items():
            if k == "near" and isinstance(v, dict) and "at" in v:
                out.append(v)
            elif k in ("all", "any") and isinstance(v, list):
                for m in v:
                    out.extend(cond_near_points(m))
            elif k == "not":
                out.extend(cond_near_points(v))
            elif k == "held" and isinstance(v, dict):
                out.extend(cond_near_points(v.get("cond")))
    return out


def cond_held_seconds(c):
    """The top-level hold of a trigger ({"held":s} in an all, or {"held":{"s":..}})."""
    if not isinstance(c, dict):
        return 0.0
    if isinstance(c.get("held"), dict):
        return float(c["held"].get("s", 0.0))
    if isinstance(c.get("all"), list):
        for m in c["all"]:
            if isinstance(m, dict) and is_num(m.get("held")):
                return float(m["held"])
    return 0.0


# --- actions (DragonStoryModel.h grammar) ---------------------------------------------------

def check_sky(v):
    if not isinstance(v, dict):
        return "sky: must be an object"
    u = unknown_keys(v, ("hour", "weather", "lockWeather", "hold"))
    if u:
        return "sky: unknown key '%s'" % u[0]
    if "hour" in v and (not is_num(v["hour"]) or not 0 <= v["hour"] < 24):
        return "sky: 'hour' must be a number in [0, 24)"
    if "weather" in v and v["weather"] not in WEATHERS:
        return "sky: 'weather' must be one of " + ", ".join(WEATHERS)
    for b in ("lockWeather", "hold"):
        if b in v and not isinstance(v[b], bool):
            return "sky: '%s' must be true or false" % b
    if v.get("lockWeather") and "weather" not in v:
        return "sky: 'lockWeather' needs a 'weather'"
    return None


def check_actions(lst, where, rep, uses):
    if not isinstance(lst, list):
        return "actions must be an array of one-key objects"
    for i, a in enumerate(lst):
        w = "[%d] " % i
        if not isinstance(a, dict):
            return w + "an action must be an object"
        keys = real_keys(a)
        if len(keys) != 1:
            return w + "an action object needs exactly one key"
        k = keys[0]
        v = a[k]
        if k in ("say", "scene", "unmarker", "journal", "hoard", "discover"):
            if not is_str(v, True):
                return w + "%s: must be a non-empty string" % k
            if k == "say":
                uses.lines.append((v, where))
            elif k == "scene":
                uses.scenes.append((v, where))
            elif k == "discover":
                uses.discover.append((v, where))
        elif k in ("checkpoint", "log"):
            if not is_str(v):
                return w + "%s: must be a string" % k
        elif k == "marker":
            if not isinstance(v, dict):
                return w + "marker: must be an object"
            u = unknown_keys(v, ("id", "at", "label", "r", "precise"))
            if u:
                return w + "marker: unknown key '%s'" % u[0]
            if not is_str(v.get("id"), True):
                return w + "marker: 'id': must be a non-empty string"
            if v["id"] == "*" or "." in v["id"]:
                return w + "marker: 'id' may not be '*' or contain '.' (reserved for the beats' own markers)"
            pe = point_error(v.get("at"))
            if pe:
                return w + "marker: 'at': " + pe
            uses.points.append((v["at"], where))
            if "label" in v:
                if not is_str(v["label"]):
                    return w + "marker: 'label' must be a string"
                uses.text(v["label"], where)
            if "r" in v and (not is_num(v["r"]) or v["r"] < 0):
                return w + "marker: 'r' must be a number >= 0"
            if "precise" in v and not isinstance(v["precise"], bool):
                return w + "marker: 'precise' must be true or false"
        elif k in ("flag", "flagAdd"):
            if not isinstance(v, dict) or not real_keys(v):
                return w + "%s: must be an object {\"name\": value, ...}" % k
            for n in real_keys(v):
                if not is_int(v[n]):
                    return w + "%s: '%s' must be a whole number" % (k, n)
        elif k == "regard":
            if not isinstance(v, dict):
                return w + "regard: must be an object"
            u = unknown_keys(v, ("place", "delta"))
            if u:
                return w + "regard: unknown key '%s'" % u[0]
            if not is_str(v.get("place"), True):
                return w + "regard: 'place': must be a non-empty string"
            if not is_num(v.get("delta")):
                return w + "regard: 'delta' must be a number"
        elif k == "sky":
            e = check_sky(v)
            if e:
                return w + e
        elif k == "unlockWeather":
            if v is not True:
                return w + "unlockWeather: must be true"
        elif k == "toast":
            if not isinstance(v, dict):
                return w + "toast: must be {\"kind\":..,\"text\":..}"
            u = unknown_keys(v, ("kind", "text"))
            if u:
                return w + "toast: unknown key '%s'" % u[0]
            if not is_str(v.get("kind"), True) or not is_str(v.get("text"), True):
                return w + "toast: 'kind' and 'text' must be non-empty strings"
            uses.text(v["text"], where)
        elif k == "teleport":
            if not isinstance(v, dict):
                return w + "teleport: must be an object"
            u = unknown_keys(v, ("at", "yaw", "ground", "agl"))
            if u:
                return w + "teleport: unknown key '%s'" % u[0]
            pe = point_error(v.get("at"))
            if pe:
                return w + "teleport: 'at': " + pe
            uses.points.append((v["at"], where))
            if "yaw" in v and not is_num(v["yaw"]):
                return w + "teleport: 'yaw' must be a number"
            if "ground" in v and not isinstance(v["ground"], bool):
                return w + "teleport: 'ground' must be true or false"
            if "agl" in v and (not is_num(v["agl"]) or v["agl"] < 0):
                return w + "teleport: 'agl' must be a number >= 0"
        # --- M5 (IMPL_M5 §3.2) ---
        elif k in ("rest", "music", "uncast", "deed", "sketch"):
            if not is_str(v, True):
                return w + "%s: must be a non-empty string" % k
            if k == "music" and v not in ("explore", "wonder", "silence", "tension", "hunt") and not v.startswith("mus_"):
                return w + "music: must be explore, wonder, silence, tension, hunt or a cue id (mus_...)"
            if k == "deed":
                uses.keys.append(("deed." + v, where))
            if k == "sketch":
                uses.keys.append((v, where))
        elif k == "perch":
            if not isinstance(v, str):
                return w + "perch: must be a perch id (\"\" = the nearest)"
        elif k == "hunt":
            # M6a (IMPL_M6 §5.1) + M6b (IMPL_M6 §19.1): one hunt command
            m6b = ("ketill:night", "ketill:day", "falcon:fonn", "falcon:recall", "dropnets:on", "dropnets:off", "lure:arm", "lure:off",
                   "lure:spring", "relay:off", "douse:next", "boats:chase", "boats:home",
                   # M8a (IMPL_M8 §5.1): Ch VI
                   "myrey:brands", "myrey:off", "fire:douse", "fire:off", "fowlers:on", "fowlers:off", "capelin:on", "capelin:off",
                   "storm:on", "storm:off", "kolbeinn:part", "kolbeinn:auto", "sinker:wash", "act2:off")
            if not is_str(v, True) or not (v in ("quiet", "wake", "kennel", "hounds", "recall", "thoka", "off") or v in m6b
                                           or (v.startswith("reach:") and v[6:].isdigit() and 0 <= int(v[6:]) <= 4)
                                           or (v.startswith("gear:") and v[5:] in ("fleyg", "harpoon", "sinker"))
                                           or (v.startswith("snuff:") and v[6:].isdigit() and 1 <= int(v[6:]) <= 16)
                                           or (v.startswith("relay:") and v[6:] in ("hestr", "stedji", "varpa", "ketill", "lundr", "hagey"))):
                return w + ("hunt: unknown command %r (reach:0-4, quiet, wake, kennel, hounds, recall, thoka, off, gear:fleyg|harpoon|sinker; "
                            "M6b: ketill:night|day, snuff:N, falcon:fonn|recall, dropnets:on|off, lure:arm|off|spring, relay:<post>|off, "
                            "douse:next, boats:chase|home; M8a: myrey:brands|off, fire:douse|off, fowlers:on|off, capelin:on|off, storm:on|off, "
                            "kolbeinn:part|auto, sinker:wash, act2:off)" % (v,))
        elif k == "chartInk":
            if v is not True:
                return w + "chartInk: must be true"
        elif k == "beacon":
            if not isinstance(v, dict):
                return w + "beacon: must be {\"id\":place,\"lit\":bool}"
            u = unknown_keys(v, ("id", "lit"))
            if u:
                return w + "beacon: unknown key '%s'" % u[0]
            if not is_str(v.get("id"), True) or not isinstance(v.get("lit"), bool):
                return w + "beacon: 'id' (a string) and 'lit' (true/false) are required"
        elif k == "cast":
            if not isinstance(v, dict):
                return w + "cast: must be an object"
            u = unknown_keys(v, ("id", "at", "yaw", "act", "body"))
            if u:
                return w + "cast: unknown key '%s'" % u[0]
            if not is_str(v.get("id"), True) or v["id"] == "*":
                return w + "cast: 'id' must be a non-empty string other than '*'"
            pe = point_error(v.get("at"))
            if pe:
                return w + "cast: 'at': " + pe
            uses.points.append((v["at"], where))
            if "act" in v and v["act"] not in CAST_ACTS:
                return w + "cast: 'act' must be one of " + ", ".join(CAST_ACTS)
            if "yaw" in v and not is_num(v["yaw"]):
                return w + "cast: 'yaw' must be a number"
            if "body" in v and not is_str(v["body"]):
                return w + "cast: 'body' must be a string"
        elif k == "needs":
            if not isinstance(v, dict):
                return w + "needs: must be {\"fed\":0..100,\"wet\":0..1}"
            u = unknown_keys(v, ("fed", "wet"))
            if u:
                return w + "needs: unknown key '%s'" % u[0]
            if "fed" in v and (not is_num(v["fed"]) or not 0 <= v["fed"] <= 100):
                return w + "needs: 'fed' must be 0..100"
            if "wet" in v and (not is_num(v["wet"]) or not 0 <= v["wet"] <= 1):
                return w + "needs: 'wet' must be 0..1"
        else:
            return w + "unknown action '%s'" % k
    return None


def action_ids(lst, kind):
    return [a[kind] for a in (lst or []) if isinstance(a, dict) and kind in a and is_str(a[kind])]


# --- beats and chapters ---------------------------------------------------------------------

def check_params(beat, btype, where, rep, uses):
    p = beat.get("params", {})
    if p is None:
        p = {}
    if not isinstance(p, dict):
        rep.error("schema", where, "'params' must be an object")
        return {}
    allowed = ARCHETYPE_PARAMS[btype]
    for k in real_keys(p):
        v = p[k]
        if k not in allowed:
            rep.error("schema", where, "params: '%s' does not belong to %s %s beat" % (k, "an" if btype[0] in "aeiou" else "a", btype))
            continue
        if k in ("at", "restAt"):
            pe = point_error(v)
            if pe:
                rep.error("schema", where, "params: '%s': %s" % (k, pe))
            else:
                uses.points.append((v, where))
        elif k == "from":
            if v != "start":
                pe = point_error(v)
                if pe:
                    rep.error("schema", where, "params: 'from': %s (or \"start\")" % pe)
                else:
                    uses.points.append((v, where))
        elif k in ("r", "aglMax", "speedMax", "scareR", "scareSpeed", "dwell", "hold", "restR", "rest", "timeLimit", "still", "gap"):
            if not is_num(v) or v < 0:
                rep.error("schema", where, "params: '%s' must be a number >= 0" % k)
            elif k == "hold" and btype == "interact" and v <= 0:
                # the runner would count the beat done on entry, from anywhere
                rep.error("schema", where, "params: an interact beat's 'hold' must be more than 0 seconds")
        elif k == "distance":
            if not is_num(v) or v < 1:
                rep.error("schema", where, "params: 'distance' must be a number >= 1")
        elif k == "need":
            if not is_int(v) or v < 0:
                rep.error("schema", where, "params: 'need' must be a whole number >= 0")
        elif k in ("showMarks", "grounded"):
            if not isinstance(v, bool):
                rep.error("schema", where, "params: '%s' must be true or false" % k)
        elif k in ("prompt", "failGoto", "default", "requireFlag"):
            if not is_str(v):
                rep.error("schema", where, "params: '%s' must be a string" % k)
            elif k == "prompt":
                uses.text(v, where)
        elif k == "warmth":
            if not isinstance(v, list):
                rep.error("schema", where, "params: 'warmth' must be an array of {r, word}")
                continue
            for i, band in enumerate(v):
                if (not isinstance(band, dict) or unknown_keys(band, ("r", "word")) or not is_num(band.get("r"))
                        or not is_str(band.get("word"), True)):
                    rep.error("schema", where, "params: warmth[%d] must be {\"r\": metres, \"word\": \"@key\"}" % i)
                else:
                    uses.text(band["word"], where)
        elif k == "onScare":
            e = check_actions(v, where, rep, uses)
            if e:
                rep.error("schema", where, "params: onScare: " + e)
        elif k == "points":
            if not isinstance(v, list) or not v:
                rep.error("schema", where, "params: 'points' must be a non-empty array of points")
                continue
            for i, pt in enumerate(v):
                pe = point_error(pt)
                if pe:
                    rep.error("schema", where, "params: points[%d]: %s" % (i, pe))
                else:
                    uses.points.append((pt, where))
        elif k == "lines":
            if not isinstance(v, list) or not v:
                rep.error("schema", where, "params: 'lines' must be a non-empty array of line ids")
                continue
            for i, ln in enumerate(v):
                if not is_str(ln, True):
                    rep.error("schema", where, "params: lines[%d] must be a line id" % i)
                else:
                    uses.lines.append((ln, where))
        elif k == "options":
            if not isinstance(v, list) or not v:
                rep.error("schema", where, "params: 'options' must be a non-empty array")
                continue
            seen = set()
            for i, op in enumerate(v):
                ow = "params: options[%d]: " % i
                if not isinstance(op, dict):
                    rep.error("schema", where, ow + "must be an object")
                    continue
                u = unknown_keys(op, ("id", "when", "goto", "prompt"))
                if u:
                    rep.error("schema", where, ow + "unknown key '%s'" % u[0])
                    continue
                if not is_str(op.get("id"), True):
                    rep.error("schema", where, ow + "'id' (a string) is required")
                elif op["id"] in seen:
                    rep.error("schema", where, ow + "duplicate id '%s'" % op["id"])
                else:
                    seen.add(op["id"])
                if not is_str(op.get("goto"), True):
                    rep.error("schema", where, ow + "'goto' (a beat id) is required")
                if "when" not in op:
                    rep.error("schema", where, ow + "'when' is required")
                else:
                    e = check_cond(op["when"], where, rep, uses)
                    if e:
                        rep.error("schema", where, ow + "when: " + e)
                if "prompt" in op:
                    uses.text(op["prompt"], where)

    # What each archetype cannot run without (DragonStoryModel.cpp CheckArchetype).
    pts = p.get("points") if isinstance(p.get("points"), list) else []
    if btype == "custom" and "trigger" not in beat:
        rep.error("schema", where, "a custom beat needs a 'trigger'")
    if btype in ("search", "approach", "interact", "deliver", "listen") and "at" not in p:
        rep.error("schema", where, "params: 'at' is required")
    if btype == "listen" and "lines" not in p:
        rep.error("schema", where, "params: 'lines' is required")
    if btype in ("recon", "liberate", "inspect"):
        if not pts:
            rep.error("schema", where, "params: 'points' is required")
        elif is_int(p.get("need", 0)) and p.get("need", 0) > len(pts):
            rep.error("schema", where, "params: 'need' is more than there are points")
        if btype == "inspect" and "restAt" not in p:
            rep.error("schema", where, "params: 'restAt' is required")
    if btype == "escape":
        if "from" not in p:
            rep.error("schema", where, "params: 'from' is required (a point or \"start\")")
        if "distance" not in p:
            rep.error("schema", where, "params: 'distance' is required")
        if p.get("failGoto") and not (is_num(p.get("timeLimit")) and p["timeLimit"] > 0):
            rep.error("schema", where, "params: 'failGoto' needs a 'timeLimit'")
    return p


def check_beat(b, where_file, rep, uses):
    """Schema of one beat. Returns (id, type, params) or None when it cannot be used further."""
    if not isinstance(b, dict):
        rep.error("schema", where_file, "a beat must be an object")
        return None
    bid = b.get("id") if is_str(b.get("id"), True) else "?"
    where = "%s: beat %s" % (where_file, bid)
    if bid == "?":
        rep.error("schema", where, "'id' (a string) is required")
    for k in unknown_keys(b, BEAT_KEYS):
        rep.error("schema", where, "unknown key '%s'" % k)
    btype = b.get("type", "custom")
    if btype not in ARCHETYPE_PARAMS:
        rep.error("schema", where, "unknown type '%s'" % btype)
        return None
    for k in ("objective", "sub", "directions"):
        if k in b:
            if not is_str(b[k]):
                rep.error("schema", where, "'%s' must be a string" % k)
            else:
                uses.text(b[k], where)
    if "sky" in b:
        e = check_sky(b["sky"])
        if e:
            rep.error("schema", where, e)
    params = check_params(b, btype, where, rep, uses)
    for k in ("enter", "exit"):
        if k in b:
            e = check_actions(b[k], where, rep, uses)
            if e:
                rep.error("schema", where, "%s: %s" % (k, e))
    if "trigger" in b:
        e = check_cond(b["trigger"], where, rep, uses)
        if e:
            rep.error("schema", where, "trigger: " + e)
    for k in ("hold", "advance"):
        if k in b and (not is_num(b[k]) or b[k] < 0):
            rep.error("schema", where, "'%s' must be seconds >= 0" % k)
    if "hints" in b:
        if not isinstance(b["hints"], list):
            rep.error("schema", where, "'hints' must be an array")
        else:
            prev = -1.0
            for i, h in enumerate(b["hints"]):
                hw = "hints[%d]: " % i
                if not isinstance(h, dict):
                    rep.error("schema", where, hw + "must be an object")
                    continue
                u = unknown_keys(h, ("after", "sub", "say", "compass", "preciseMarker"))
                if u:
                    rep.error("schema", where, hw + "unknown key '%s'" % u[0])
                    continue
                if not is_num(h.get("after")) or h["after"] < 0:
                    rep.error("schema", where, hw + "'after' (seconds >= 0) is required")
                    continue
                if h["after"] < prev:
                    rep.error("schema", where, hw + "hints must be in order of 'after'")
                prev = h["after"]
                if "sub" in h:
                    if not is_str(h["sub"]):
                        rep.error("schema", where, hw + "'sub' must be a string")
                    else:
                        uses.text(h["sub"], where)
                elif h.get("compass") is True:
                    uses.keys.append(("hint.compass", where))
                if "say" in h:
                    if not is_str(h["say"]):
                        rep.error("schema", where, hw + "'say' must be a line id")
                    elif h["say"]:
                        uses.lines.append((h["say"], where))
                for f in ("compass", "preciseMarker"):
                    if f in h and not isinstance(h[f], bool):
                        rep.error("schema", where, hw + "'%s' must be true or false" % f)
    if "fallback" in b:
        f = b["fallback"]
        if not isinstance(f, dict) or unknown_keys(f, ("after", "actions", "complete")):
            rep.error("schema", where, "fallback: must be {after, actions, complete}")
        else:
            if not is_num(f.get("after")) or f["after"] <= 0:
                rep.error("schema", where, "fallback: 'after' (seconds > 0) is required")
            if "actions" in f:
                e = check_actions(f["actions"], where, rep, uses)
                if e:
                    rep.error("schema", where, "fallback: actions: " + e)
            if "complete" in f and not isinstance(f["complete"], bool):
                rep.error("schema", where, "fallback: 'complete' must be true or false")
    if "next" in b:
        nx = b["next"]
        if isinstance(nx, str):
            if not nx:
                rep.error("schema", where, "'next' is an empty string")
        elif isinstance(nx, list):
            for i, r in enumerate(nx):
                rw = "next[%d]: " % i
                if not isinstance(r, dict):
                    rep.error("schema", where, rw + "must be an object")
                    continue
                u = unknown_keys(r, ("if", "goto", "end"))
                if u:
                    rep.error("schema", where, rw + "unknown key '%s'" % u[0])
                    continue
                if "if" in r:
                    e = check_cond(r["if"], where, rep, uses)
                    if e:
                        rep.error("schema", where, rw + "if: " + e)
                if ("goto" in r) == ("end" in r):
                    rep.error("schema", where, rw + "needs exactly one of 'goto' and 'end'")
                elif "goto" in r and not is_str(r["goto"], True):
                    rep.error("schema", where, rw + "'goto' must be a beat id")
                elif "end" in r and not is_str(r["end"]):
                    rep.error("schema", where, rw + "'end' must be a string (an ending id, \"auto\" or \"\")")
        else:
            rep.error("schema", where, "'next' must be a beat id or an array of rules")
    if "noSave" in b and not isinstance(b["noSave"], bool):
        rep.error("schema", where, "'noSave' must be true or false")
    if "incidents" in b and (not isinstance(b["incidents"], list) or not all(is_str(i) for i in b["incidents"])):
        rep.error("schema", where, "'incidents' must be an array of ids")
    # M5: actions autoplay runs when it takes the beat on, and the player-activity par for the estimate.
    if "autoplay" in b:
        e = check_actions(b["autoplay"], where, rep, uses)
        if e:
            rep.error("schema", where, "autoplay: " + e)
    if "par" in b and (not is_num(b["par"]) or b["par"] < 0):
        rep.error("schema", where, "'par' must be seconds >= 0")

    # Check 6, fallbacks (the never-soft-lock rules).
    if btype == "search":
        f = b.get("fallback")
        if not (isinstance(f, dict) and is_num(f.get("after")) and f["after"] > 0):
            rep.error("fallbacks", where, "a search beat needs 'fallback.after' (never soft-lock)")
    if btype == "choice":
        opts = [o.get("id") for o in params.get("options", []) if isinstance(o, dict)] if isinstance(params.get("options"), list) else []
        d = params.get("default")
        if not is_str(d, True):
            rep.error("fallbacks", where, "params: 'default' (an option id) is required")
        elif d not in opts:
            rep.error("fallbacks", where, "params: default '%s' is not one of the options" % d)
    return bid, btype, params


def next_rules(b):
    """The beat's next rules as dicts {if?, goto?|end?}."""
    nx = b.get("next")
    if isinstance(nx, str) and nx:
        return [{"goto": nx}]
    if isinstance(nx, list):
        return [r for r in nx if isinstance(r, dict)]
    return []


def check_chapter(path, entry, rep, uses):
    """Schema of a chapter file. Returns the chapter JSON (or None)."""
    ch = load_json(path, rep)
    if ch is None:
        return None
    where = rel(path)
    if not isinstance(ch, dict):
        rep.error("schema", where, "a chapter must be an object")
        return None
    for k in unknown_keys(ch, ("id", "title", "start", "points", "beats")):
        rep.error("schema", where, "unknown key '%s'" % k)
    if not is_str(ch.get("id"), True):
        rep.error("schema", where, "'id' (a string) is required")
    elif ch["id"] != entry.get("id"):
        rep.error("schema", where, "id '%s' does not match story.json's '%s'" % (ch["id"], entry.get("id")))
    if "title" in ch:
        uses.text(ch["title"], where)
    if not is_str(ch.get("start"), True):
        rep.error("schema", where, "'start' (a beat id) is required")
    pts = ch.get("points", {})
    if not isinstance(pts, dict):
        rep.error("schema", where, "'points' must be an object of name: [x,y(,z)]")
        pts = {}
    for name in real_keys(pts):
        if not vec_ok(pts[name]):
            rep.error("schema", where, "points: '%s' must be [x,y] or [x,y,z] metres" % name)
    beats = ch.get("beats")
    if not isinstance(beats, list) or not beats:
        rep.error("schema", where, "'beats' must be a non-empty array")
        beats = []
    ids = set()
    parsed = []
    for b in beats:
        r = check_beat(b, where, rep, uses)
        if r is None:
            continue
        if r[0] in ids:
            rep.error("schema", where, "beat %s: duplicate beat id" % r[0])
        ids.add(r[0])
        parsed.append(b)
    ch["_beats"] = parsed
    ch["_ids"] = ids
    # "pt:" names resolve within the chapter.
    for pv, w in list(uses.points):
        if w.startswith(where) and isinstance(pv, str) and pv.startswith("pt:") and pv[3:] not in pts:
            rep.error("schema", w, "unknown point '%s' (not in the chapter's \"points\")" % pv)
    return ch


# --- story.json, endings, dialogue, scenes --------------------------------------------------

def check_story(rep, uses):
    path = os.path.join(STORY, "story.json")
    s = load_json(path, rep)
    if s is None:
        return None
    where = rel(path)
    if not isinstance(s, dict):
        rep.error("schema", where, "must be an object")
        return None
    for k in unknown_keys(s, ("format", "id", "title", "start", "chapters", "dialogue", "scenes", "endings", "pacing")):
        rep.error("schema", where, "unknown key '%s'" % k)
    if s.get("format") != 1:
        rep.error("schema", where, "'format' must be 1")
    if "title" in s:
        uses.text(s["title"], where)
    if not is_str(s.get("start"), True):
        rep.error("schema", where, "'start' (a chapter id) is required")
    chs = s.get("chapters")
    if not isinstance(chs, list) or not chs:
        rep.error("schema", where, "'chapters' must be a non-empty array")
        chs = []
    seen = set()
    for i, c in enumerate(chs):
        cw = "%s: chapters[%d]" % (where, i)
        if not isinstance(c, dict):
            rep.error("schema", cw, "must be an object")
            continue
        for k in unknown_keys(c, ("id", "file", "act", "number", "title", "calendar", "next")):
            rep.error("schema", cw, "unknown key '%s'" % k)
        if not is_str(c.get("id"), True) or not is_str(c.get("file"), True):
            rep.error("schema", cw, "'id' and 'file' are required")
            continue
        if c["id"] in seen:
            rep.error("schema", cw, "duplicate chapter id '%s'" % c["id"])
        seen.add(c["id"])
        for k in ("act", "number"):
            if k in c and not is_int(c[k]):
                rep.error("schema", cw, "'%s' must be a whole number" % k)
        if "title" in c:
            uses.text(c["title"], cw)
        if "next" in c and not is_str(c["next"]):
            rep.error("schema", cw, "'next' must be a chapter id or \"\"")
        if "calendar" in c:
            cal = c["calendar"]
            if not isinstance(cal, dict) or unknown_keys(cal, ("declination", "seasonShift", "startDay", "label")):
                rep.error("schema", cw, "calendar: must be {declination, seasonShift, startDay, label}")
            else:
                if "declination" in cal and (not is_num(cal["declination"]) or not -30 <= cal["declination"] <= 30):
                    rep.error("schema", cw, "calendar: 'declination' must be degrees within -30..30")
                if "seasonShift" in cal and (not is_num(cal["seasonShift"]) or not 0 <= cal["seasonShift"] <= 1):
                    rep.error("schema", cw, "calendar: 'seasonShift' must be 0..1")
                if "startDay" in cal and not is_int(cal["startDay"]):
                    rep.error("schema", cw, "calendar: 'startDay' must be a whole number")
                if "label" in cal:
                    uses.text(cal["label"], cw)
    for k in ("dialogue", "scenes"):
        v = s.get(k, [])
        if not isinstance(v, list) or not all(is_str(x, True) for x in v):
            rep.error("schema", where, "'%s' must be an array of paths" % k)
            s[k] = []
    if "endings" in s and not is_str(s["endings"]):
        rep.error("schema", where, "'endings' must be a path")
    if "pacing" in s:
        pc = s["pacing"]
        if not isinstance(pc, dict) or unknown_keys(pc, ("cruise", "flatOut")) or not all(is_num(pc.get(x, 1)) and pc.get(x, 1) > 0 for x in ("cruise", "flatOut")):
            rep.error("schema", where, "'pacing' must be {cruise, flatOut} in m/s")
    ids = [c.get("id") for c in chs if isinstance(c, dict)]
    if is_str(s.get("start"), True) and s["start"] not in ids:
        rep.error("reach", where, "start '%s' is not a listed chapter" % s["start"])
    for c in chs:
        if isinstance(c, dict) and is_str(c.get("next"), True) and c["next"] not in ids:
            rep.error("reach", where, "chapter %s: next '%s' is not a listed chapter" % (c.get("id"), c["next"]))
    return s


def check_endings(s, rep, uses):
    if not is_str(s.get("endings"), True):
        return None
    path = os.path.join(STORY, s["endings"])
    e = load_json(path, rep)
    if e is None:
        return None
    where = rel(path)
    if not isinstance(e, dict):
        rep.error("schema", where, "endings must be an object")
        return None
    for k in unknown_keys(e, ("format", "thresholds", "endings", "default")):
        rep.error("schema", where, "unknown key '%s'" % k)
    if e.get("format") != 1:
        rep.error("schema", where, "'format' must be 1")
    t = e.get("thresholds", {})
    if not isinstance(t, dict) or unknown_keys(t, ("kinHigh", "kinMidMin")) or not all(is_int(t.get(x, 0)) for x in ("kinHigh", "kinMidMin")):
        rep.error("schema", where, "'thresholds' must be {kinHigh, kinMidMin} whole numbers")
    lst = e.get("endings")
    if not isinstance(lst, list) or not lst:
        rep.error("schema", where, "'endings' must be a non-empty array")
        lst = []
    seen = set()
    for i, o in enumerate(lst):
        ow = "%s: endings[%d]" % (where, i)
        if not isinstance(o, dict):
            rep.error("schema", ow, "must be an object")
            continue
        for k in unknown_keys(o, ("id", "title", "when")):
            rep.error("schema", ow, "unknown key '%s'" % k)
        if not is_str(o.get("id"), True):
            rep.error("schema", ow, "'id' is required")
        elif o["id"] in seen:
            rep.error("schema", ow, "duplicate ending '%s'" % o["id"])
        else:
            seen.add(o["id"])
        if "title" in o:
            uses.text(o["title"], ow)
        if "when" in o:
            err = check_cond(o["when"], ow, rep, uses)
            if err:
                rep.error("schema", ow, "when: " + err)
    if not is_str(e.get("default"), True):
        rep.error("schema", where, "'default' (an ending id) is required")
    return e


def subtitle_rows(text, max_chars=SUB_CHARS):
    """DragonCore::SplitSubtitle: greedy wrap at spaces, author newlines kept, long words cut."""
    rows, cur = [], ""
    for para in text.split("\n"):
        for word in re.split(r"[ \t\r]+", para):
            if not word:
                continue
            if cur and len(cur) + 1 + len(word) <= max_chars:
                cur += " " + word
                continue
            if cur:
                rows.append(cur)
            while len(word) > max_chars:
                rows.append(word[:max_chars])
                word = word[max_chars:]
            cur = word
        if cur:
            rows.append(cur)
            cur = ""
    return rows


def subtitle_seconds(text, dur=0.0):
    """SYS_UI §5.12 / DragonCore::SubtitleSeconds (no voice files exist in M1B)."""
    s = max(1.6, 0.065 * len(text) + 0.6)
    return dur if dur > 0 else s


def check_dialogue(s, rep, uses):
    """Loads every listed dialogue file for every language directory. Returns {lang: table}."""
    base = os.path.join(STORY, "dialogue")
    langs = sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d))) if os.path.isdir(base) else []
    patterns = s.get("dialogue", []) if isinstance(s.get("dialogue"), list) else []
    if patterns and not langs:
        rep.error("schema", rel(base), "no language directories (expected dialogue/en/...)")
    tables = {}
    for lang in langs:
        t = {"lines": {}, "strings": {}, "speakers": {}, "files": []}
        for pat in patterns:
            if "{lang}" not in pat:
                rep.error("schema", rel(os.path.join(STORY, "story.json")), "dialogue path '%s' has no {lang} placeholder" % pat)
            path = os.path.join(STORY, pat.replace("{lang}", lang))
            if not os.path.isfile(path):
                rep.error("keys", rel(path), "missing for language '%s' (story.json lists it)" % lang)
                continue
            d = load_json(path, rep)
            if d is None:
                continue
            where = rel(path)
            t["files"].append(where)
            if not isinstance(d, dict):
                rep.error("schema", where, "the file must be a JSON object")
                continue
            for k in unknown_keys(d, ("format", "lang", "speakers", "strings", "lines")):
                rep.error("schema", where, "unknown key '%s'" % k)
            if d.get("format") != 1:
                rep.error("schema", where, "'format' must be 1")
            if d.get("lang") != lang:
                rep.error("schema", where, "'lang' must be \"%s\" (its directory)" % lang)
            sp = d.get("speakers", {})
            if not isinstance(sp, dict):
                rep.error("schema", where, "'speakers' must be an object")
                sp = {}
            for sid in real_keys(sp):
                sw = "%s: speaker '%s'" % (where, sid)
                v = sp[sid]
                if not isinstance(v, dict):
                    rep.error("schema", sw, "must be an object")
                    continue
                for k in unknown_keys(v, ("colour", "role", "wordless")):
                    rep.error("schema", sw, "unknown key '%s'" % k)
                if "colour" in v and (not is_int(v["colour"]) or not 0 <= v["colour"] <= 5):
                    rep.error("schema", sw, "'colour' must be a whole number 0..5")
                if "role" in v:
                    if not is_str(v["role"]):
                        rep.error("schema", sw, "'role' must be a string")
                    else:
                        uses.text(v["role"], sw)
                if "wordless" in v and not isinstance(v["wordless"], bool):
                    rep.error("schema", sw, "'wordless' must be true or false")
                if sid in t["speakers"]:
                    rep.warn(sw, "redefined (the later definition wins)")
                t["speakers"][sid] = v
            st = d.get("strings", {})
            if not isinstance(st, dict):
                rep.error("schema", where, "'strings' must be an object")
                st = {}
            for k in real_keys(st):
                if k.startswith("@"):
                    rep.error("schema", where, "string key '%s' is written without its '@'" % k)
                elif not is_str(st[k]):
                    rep.error("schema", where, "string '%s' must be a string" % k)
                else:
                    if k in t["strings"]:
                        rep.warn(where, "string '%s' redefined (the later definition wins)" % k)
                    t["strings"][k] = st[k]
            ln = d.get("lines", {})
            if not isinstance(ln, dict):
                rep.error("schema", where, "'lines' must be an object")
                ln = {}
            for lid in real_keys(ln):
                lw = "%s: line '%s'" % (where, lid)
                v = ln[lid]
                if not isinstance(v, dict):
                    rep.error("schema", lw, "must be an object")
                    continue
                for k in unknown_keys(v, ("speaker", "text", "audio", "mood", "dur", "priority", "interrupt", "ambient", "tag")):
                    rep.error("schema", lw, "unknown key '%s'" % k)
                if not is_str(v.get("speaker"), True):
                    rep.error("schema", lw, "'speaker' must be a speaker id")
                if not is_str(v.get("text")):
                    rep.error("schema", lw, "'text' must be a string")
                for k in ("audio", "mood", "tag"):
                    if k in v and not is_str(v[k]):
                        rep.error("schema", lw, "'%s' must be a string" % k)
                if "dur" in v and (not is_num(v["dur"]) or not 0 <= v["dur"] <= 600):
                    rep.error("schema", lw, "'dur' must be a number 0..600")
                if "priority" in v and (not is_int(v["priority"]) or not 0 <= v["priority"] <= 3):
                    rep.error("schema", lw, "'priority' must be a whole number 0..3")
                for k in ("interrupt", "ambient"):
                    if k in v and not isinstance(v[k], bool):
                        rep.error("schema", lw, "'%s' must be true or false" % k)
                if lid in t["lines"]:
                    rep.warn(lw, "redefined (the later definition wins)")
                v = dict(v)
                v["_where"] = lw
                t["lines"][lid] = v
        tables[lang] = t
    return tables


def check_scenes(s, rep, uses):
    """Returns {scene id: scene json}."""
    scenes = {}
    for pat in s.get("scenes", []) if isinstance(s.get("scenes"), list) else []:
        path = os.path.join(STORY, pat)
        sc = load_json(path, rep)
        if sc is None:
            continue
        where = rel(path)
        if not isinstance(sc, dict):
            rep.error("schema", where, "must be an object")
            continue
        for k in unknown_keys(sc, ("format", "id", "duration", "skipTo", "letterbox", "anchor", "sky", "dragon", "shots", "events")):
            rep.error("schema", where, "unknown key '%s'" % k)
        if sc.get("format") != 1:
            rep.error("schema", where, "'format' must be 1")
        sid = sc.get("id")
        if not is_str(sid, True):
            rep.error("schema", where, "'id' must be the scene id")
            continue
        if sid in scenes:
            rep.error("schema", where, "duplicate scene id '%s'" % sid)
        dur = sc.get("duration")
        if not is_num(dur) or dur <= 0:
            rep.error("schema", where, "'duration' must be a positive number of seconds")
            dur = 0.0
        if "skipTo" in sc and (not is_num(sc["skipTo"]) or not 0 <= sc["skipTo"] <= dur):
            rep.error("schema", where, "'skipTo' must be a number 0..duration")
        if "letterbox" in sc and not isinstance(sc["letterbox"], bool):
            rep.error("schema", where, "'letterbox' must be true or false")
        a = sc.get("anchor")
        if a is not None:
            if not isinstance(a, dict):
                rep.error("schema", where, "anchor must be an object")
            else:
                for k in unknown_keys(a, ("at", "yaw")):
                    rep.error("schema", where, "anchor: unknown key '%s'" % k)
                at = a.get("at")
                if at is not None and not (isinstance(at, str) and (at in ("dragon", "home", "spawn") or (at.startswith("isle:") and len(at) > 5)
                                                                   or (at.startswith("lair:") and len(at) > 5) or (at.startswith("place:") and len(at) > 6))) and not vec_ok(at):
                    rep.error("schema", where, "anchor: 'at' must be \"dragon\", \"home\", \"spawn\", \"isle:<id>\", \"lair:<id>\", \"place:<id>\" or [x, y, z]")
                elif vec_ok(at):
                    uses.points.append((at, where + ": anchor"))
                elif isinstance(at, str) and at.startswith("isle:"):
                    uses.points.append((at, where + ": anchor"))
                if "yaw" in a and not is_num(a["yaw"]):
                    rep.error("schema", where, "anchor: 'yaw' must be degrees")
        sk = sc.get("sky")
        if sk is not None:
            if not isinstance(sk, dict) or unknown_keys(sk, ("hour", "weather")):
                rep.error("schema", where, "sky: must be {hour, weather}")
            else:
                if "hour" in sk and (not is_num(sk["hour"]) or not 0 <= sk["hour"] <= 24):
                    rep.error("schema", where, "sky: 'hour' must be a number 0..24")
                if "weather" in sk and sk["weather"] not in WEATHERS:
                    rep.error("schema", where, "sky: 'weather' must be one of " + ", ".join(WEATHERS))
        dg = sc.get("dragon")
        if dg is not None:
            if not isinstance(dg, dict):
                rep.error("schema", where, "dragon must be an object")
            else:
                for k in unknown_keys(dg, ("mode", "at", "yaw", "speed")):
                    rep.error("schema", where, "dragon: unknown key '%s'" % k)
                mode = dg.get("mode", "keep")
                if mode not in ("keep", "air", "ground"):
                    rep.error("schema", where, "dragon: 'mode' must be \"keep\", \"air\" or \"ground\"")
                if (mode != "keep" or "at" in dg) and not vec_ok(dg.get("at")):
                    rep.error("schema", where, "dragon: 'at' must be [x, y] or [x, y, z] in metres")
                if "yaw" in dg and not is_num(dg["yaw"]):
                    rep.error("schema", where, "dragon: 'yaw' must be degrees")
                if "speed" in dg and (not is_num(dg["speed"]) or not 0 <= dg["speed"] <= 400):
                    rep.error("schema", where, "dragon: 'speed' must be 0..400 m/s")
        shots = sc.get("shots")
        if not isinstance(shots, list) or not shots:
            rep.error("schema", where, "'shots' must be a non-empty array")
            shots = []
        for i, sh in enumerate(shots):
            sw = "%s: shots[%d]" % (where, i)
            if not isinstance(sh, dict):
                rep.error("schema", sw, "must be an object")
                continue
            for k in unknown_keys(sh, ("t", "dur", "rail", "orbit", "static", "lookAt", "lookOffset", "fov", "ease")):
                rep.error("schema", sw, "unknown key '%s'" % k)
            if not is_num(sh.get("t")) or not 0 <= sh["t"] <= dur:
                rep.error("schema", sw, "'t' must be a number 0..duration")
            if not is_num(sh.get("dur")) or sh["dur"] <= 0:
                rep.error("schema", sw, "'dur' must be a positive number")
            modes = [m for m in ("rail", "orbit", "static") if m in sh]
            if len(modes) != 1:
                rep.error("schema", sw, "needs exactly one of 'rail', 'orbit', 'static'")
            if "rail" in sh:
                r = sh["rail"]
                if not isinstance(r, dict) or unknown_keys(r, ("from", "to")) or not vec_ok(r.get("from")) or not vec_ok(r.get("to")):
                    rep.error("schema", sw, "rail: must be {from: [x,y,z], to: [x,y,z]}")
            if "orbit" in sh:
                o = sh["orbit"]
                if not isinstance(o, dict) or unknown_keys(o, ("centre", "radius", "height", "from", "to")):
                    rep.error("schema", sw, "orbit: must be {centre, radius, height, from, to}")
                else:
                    c = o.get("centre")
                    if c is not None and c != "dragon" and not vec_ok(c):
                        rep.error("schema", sw, "orbit: 'centre' must be \"dragon\" or [x, y, z]")
                    if "radius" in o and (not is_num(o["radius"]) or o["radius"] < 0.01):
                        rep.error("schema", sw, "orbit: 'radius' must be > 0")
                    for k in ("height", "from", "to"):
                        if k in o and not is_num(o[k]):
                            rep.error("schema", sw, "orbit: '%s' must be a number" % k)
            if "static" in sh:
                st = sh["static"]
                if not isinstance(st, dict) or unknown_keys(st, ("at",)) or not vec_ok(st.get("at")):
                    rep.error("schema", sw, "static: must be {at: [x,y,z]}")
            if "lookAt" in sh and sh["lookAt"] != "dragon" and not vec_ok(sh["lookAt"]):
                rep.error("schema", sw, "'lookAt' must be \"dragon\" or [x, y, z]")
            if "lookOffset" in sh and not vec_ok(sh["lookOffset"]):
                rep.error("schema", sw, "'lookOffset' must be [x, y, z]")
            if "fov" in sh:
                f = sh["fov"]
                good = lambda x: is_num(x) and 5 <= x <= 170
                if not (good(f) or (isinstance(f, list) and len(f) == 2 and all(good(x) for x in f))):
                    rep.error("schema", sw, "'fov' must be degrees 5..170 or [from, to]")
            if "ease" in sh and sh["ease"] not in ("linear", "in", "out", "inout"):
                rep.error("schema", sw, "'ease' must be \"linear\", \"in\", \"out\" or \"inout\"")
        evs = sc.get("events", [])
        if not isinstance(evs, list):
            rep.error("schema", where, "'events' must be an array")
            evs = []
        for i, ev in enumerate(evs):
            ew = "%s: events[%d]" % (where, i)
            if not isinstance(ev, dict):
                rep.error("schema", ew, "must be an object")
                continue
            for k in unknown_keys(ev, ("t", "say", "fade", "letterbox", "log", "dragon", "sfx", "cast", "uncast", "beacon", "music", "lamp")):
                rep.error("schema", ew, "unknown key '%s'" % k)
            if not is_num(ev.get("t")) or not 0 <= ev["t"] <= dur:
                rep.error("schema", ew, "'t' must be a number 0..duration")
            kinds = [k for k in ("say", "fade", "letterbox", "log", "dragon", "sfx", "cast", "uncast", "beacon", "music", "lamp") if k in ev]
            if len(kinds) != 1:
                rep.error("schema", ew, "needs exactly one of 'say', 'fade', 'letterbox', 'log', 'dragon', 'sfx', 'cast', 'uncast', 'beacon', 'music', 'lamp'")
                continue
            k = kinds[0]
            v = ev[k]
            if k in ("say", "log"):
                if not is_str(v, True):
                    rep.error("schema", ew, "'%s' must be a non-empty string" % k)
                elif k == "say":
                    uses.lines.append((v, ew))
            elif k in ("fade", "letterbox"):
                if not isinstance(v, dict) or unknown_keys(v, ("to", "dur")):
                    rep.error("schema", ew, "%s must be an object {\"to\": 0..1, \"dur\": seconds}" % k)
                else:
                    if not is_num(v.get("to")) or not 0 <= v["to"] <= 1:
                        rep.error("schema", ew, "%s: 'to' must be a number 0..1" % k)
                    if "dur" in v and (not is_num(v["dur"]) or not 0 <= v["dur"] <= 600):
                        rep.error("schema", ew, "%s: 'dur' must be 0..600 s" % k)
            elif k == "dragon":
                # M5: re-pose him mid-scene (IMPL_M5 §3.4)
                if not isinstance(v, dict) or unknown_keys(v, ("mode", "at", "yaw", "speed")) or not vec_ok(v.get("at")):
                    rep.error("schema", ew, "dragon must be {mode: air|ground, at: [x,y,z], yaw, speed}")
                elif v.get("mode", "air") not in ("air", "ground"):
                    rep.error("schema", ew, "dragon: 'mode' must be \"air\" or \"ground\"")
            elif k == "sfx":
                if v not in STORY_SFX:
                    rep.error("schema", ew, "sfx must be one of " + ", ".join(STORY_SFX))
            elif k in ("uncast", "music"):
                if not is_str(v, True):
                    rep.error("schema", ew, "%s must be a non-empty string" % k)
            elif k == "beacon":
                if not isinstance(v, dict) or unknown_keys(v, ("id", "lit")) or not is_str(v.get("id"), True) or not isinstance(v.get("lit"), bool):
                    rep.error("schema", ew, "beacon must be {id: place, lit: bool}")
            elif k == "lamp":
                # FIX_Pass2: a light held for the scene (a lantern): {at: [x,y,z], cd, r, color: [r,g,b]} or {off: true}
                if not isinstance(v, dict) or unknown_keys(v, ("at", "cd", "r", "color", "off")):
                    rep.error("schema", ew, "lamp must be {at: [x,y,z], cd, r, color: [r,g,b]} or {off: true}")
                elif v.get("off") is not True and not vec_ok(v.get("at")):
                    rep.error("schema", ew, "lamp: 'at' ([x,y,z], anchor-local) is required")
                elif ("cd" in v and (not is_num(v["cd"]) or not 0 < v["cd"] <= 5000)) or ("r" in v and (not is_num(v["r"]) or not 0 < v["r"] <= 500)) or ("color" in v and not vec_ok(v["color"])):
                    rep.error("schema", ew, "lamp: 'cd' 0..5000, 'r' 0..500 m, 'color' [r,g,b]")
            elif k == "cast":
                if not isinstance(v, dict) or unknown_keys(v, ("id", "at", "yaw", "act", "body", "to", "speed")):
                    rep.error("schema", ew, "cast must be {id, at, yaw, act, body, to, speed}")
                elif not is_str(v.get("id"), True) or not vec_ok(v.get("at")) or ("to" in v and not vec_ok(v["to"])):
                    rep.error("schema", ew, "cast: 'id' and 'at' ([x,y,z], anchor-local) are required; 'to' is [x,y,z]")
                elif "act" in v and v["act"] not in CAST_ACTS:
                    rep.error("schema", ew, "cast: 'act' must be one of " + ", ".join(CAST_ACTS))
        sc["_where"] = where
        scenes[sid] = sc
    return scenes


# --- world reference (points that are not literal) ------------------------------------------

class World:
    """Resolves "home", "spawn" and "isle:<id>" from World.json (web x,z = UE X,Y in metres)."""

    def __init__(self, rep, worldkeys):
        self.home = self.spawn = None
        self.isles = {}
        if not os.path.isfile(WORLD_JSON):
            rep.skip("World.json is missing: home/spawn/isle points are not resolved")
            return
        w = load_json(WORLD_JSON, rep, check="world")
        if not isinstance(w, dict):
            return
        if isinstance(w.get("home"), dict):
            self.home = (float(w["home"].get("x", 0)), float(w["home"].get("z", 0)))
        if isinstance(w.get("spawn"), dict):
            self.spawn = (float(w["spawn"].get("x", 0)), float(w["spawn"].get("z", 0)))
        by_name = {i.get("name"): (float(i.get("x", 0)), float(i.get("z", 0))) for i in w.get("islands", []) if isinstance(i, dict)}
        for row in worldkeys or []:
            if row.get("world_key") in by_name:
                self.isles[row.get("id")] = by_name[row["world_key"]]
        # M5: "place:<id>" from Places.json; "lair:<id>[.part]" from the lair table (DragonLairCore.cpp: the story
        # lairs stand at their Places.json story_lair places, Kistan's shelter at its fixed spot). The game fits each
        # lair within 140 m of its place, so pacing here is good to a few seconds.
        self.places = {}
        pj = os.path.join(ROOT, "Data", "World", "Places.json")
        if os.path.isfile(pj):
            pl = load_json(pj, rep, check="world")
            for x in (pl or {}).get("places", []) if isinstance(pl, dict) else []:
                if isinstance(x, dict) and is_str(x.get("id")):
                    self.places[x["id"]] = (float(x.get("x", 0)), float(x.get("z", 0)))
        self.lairs = {"lair_mavastakkr": self.places.get("isle_mavastakkr_lair"), "lair_snaelda": self.places.get("stack_snaelda_lair"),
                      "lair_stedji": self.places.get("stack_stedji_lair"), "shelter_kistan": (-17890.0, 10955.0)}
        self.lairs["home"] = self.lairs["near"] = self.lairs["lair_mavastakkr"]

    def resolve(self, ref):
        if ref == "home":
            return self.home
        if ref == "spawn":
            return self.spawn
        if ref.startswith("isle:"):
            return self.isles.get(ref[5:])
        if ref.startswith("place:"):
            return self.places.get(ref[6:])
        if ref.startswith("lair:"):
            return self.lairs.get(ref[5:].split(".")[0])
        return None


def resolve_point(v, chapter_points, world):
    """(x, y) metres, or None when it cannot be resolved here."""
    if vec_ok(v):
        return (float(v[0]), float(v[1]))
    if isinstance(v, str):
        if v.startswith("pt:"):
            p = chapter_points.get(v[3:])
            return (float(p[0]), float(p[1])) if vec_ok(p) else None
        return world.resolve(v)
    return None


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# --- reachability ---------------------------------------------------------------------------

def chapter_graph(ch):
    """{beat: [(target or None for the chapter end, label, kind)]} with kind goto|option|fail|end."""
    g = {}
    for b in ch["_beats"]:
        bid = b["id"]
        edges = []
        p = b.get("params", {}) if isinstance(b.get("params"), dict) else {}
        if b.get("type") == "choice":
            for o in p.get("options", []) if isinstance(p.get("options"), list) else []:
                if isinstance(o, dict) and is_str(o.get("goto"), True):
                    edges.append((o["goto"], o.get("id", "?"), "option"))
        else:
            rules = next_rules(b)
            unconditional = False
            for r in rules:
                if "goto" in r:
                    edges.append((r["goto"], "if" if "if" in r else "", "goto"))
                elif "end" in r:
                    edges.append((None, "end:" + (r["end"] or "next"), "end"))
                if "if" not in r:
                    unconditional = True
                    break
            if not unconditional:
                edges.append((None, "end:auto", "end"))
        if b.get("type") == "escape" and is_str(p.get("failGoto"), True):
            edges.append((p["failGoto"], "fail", "fail"))
        g[bid] = edges
    return g


def check_reach(ch, where, rep):
    g = chapter_graph(ch)
    ids = ch["_ids"]
    start = ch.get("start")
    if is_str(start, True) and start not in ids:
        rep.error("reach", where, "start '%s' is not a beat of this chapter" % start)
        return g
    for bid, edges in g.items():
        for to, label, kind in edges:
            if to is not None and to not in ids:
                what = {"option": "option goto", "fail": "failGoto"}.get(kind, "goto")
                rep.error("reach", where, "beat %s: %s '%s' is not a beat of this chapter" % (bid, what, to))
    if not is_str(start, True):
        return g
    seen, stack = set(), [start]
    while stack:
        b = stack.pop()
        if b in seen or b not in g:
            continue
        seen.add(b)
        stack.extend(to for to, _, _ in g[b] if to is not None)
    for b in ch["_beats"]:
        if b["id"] not in seen:
            rep.error("reach", where, "beat %s is not reachable from start '%s'" % (b["id"], start))
    # Dead ends: beats from which the chapter end cannot be reached. A goto that does not resolve
    # was reported above; it counts as an exit here so one typo is not reported as a dozen dead ends.
    can_end = {b for b, edges in g.items() if any(to is None or to not in ids for to, _, _ in edges)}
    changed = True
    while changed:
        changed = False
        for b, edges in g.items():
            if b not in can_end and any(to in can_end for to, _, _ in edges if to is not None):
                can_end.add(b)
                changed = True
    for b in ch["_beats"]:
        if b["id"] not in can_end:
            rep.error("reach", where, "beat %s has no way to the end of the chapter (a loop with no exit)" % b["id"])
    return g


# --- paths, pacing, the estimate ------------------------------------------------------------

def beat_stops(b, choice_option, prev, pts, world):
    """
    Where autoplay takes him in this beat (IMPL §6.9), in order: [(x, y)], possibly empty (he stays).
    prev: his position on entry (for escape).
    """
    t = b.get("type", "custom")
    p = b.get("params", {}) if isinstance(b.get("params"), dict) else {}
    rp = lambda v: resolve_point(v, pts, world)
    if t in ("search", "approach", "interact", "deliver", "listen"):
        q = rp(p.get("at"))
        return [q] if q else []
    if t in ("recon", "liberate", "inspect"):
        lst = [rp(v) for v in p.get("points", []) if v is not None]
        need = int(p.get("need", 0) or 0) if t != "inspect" else 0
        if need > 0:
            lst = lst[:need]
        if t == "inspect":
            lst.append(rp(p.get("restAt")))
        return [q for q in lst if q]
    if t == "escape":
        d = float(p.get("distance", PARAM_DEFAULTS["distance"])) + 50.0
        frm = prev if p.get("from", "start") == "start" else rp(p.get("from"))
        if frm is None:
            return []
        if prev is not None and dist(frm, prev) > 1.0:
            ux, uy = (prev[0] - frm[0]) / dist(frm, prev), (prev[1] - frm[1]) / dist(frm, prev)
        else:
            ux, uy = 1.0, 0.0
        return [(frm[0] + ux * d, frm[1] + uy * d)]
    if t == "choice":
        opts = [o for o in p.get("options", []) if isinstance(o, dict)]
        want = choice_option or p.get("default")
        for o in opts:
            if o.get("id") == want:
                near = cond_near_points(o.get("when"))
                q = rp(near[0]["at"]) if near else None
                return [q] if q else []
        return []
    if t == "custom":
        near = cond_near_points(b.get("trigger"))
        q = rp(near[0]["at"]) if near else None
        return [q] if q else []
    return []


def line_seconds(tables, lid):
    for t in tables.values():
        ln = t["lines"].get(lid)
        if ln is not None:
            return subtitle_seconds(ln.get("text", "") if is_str(ln.get("text")) else "", float(ln.get("dur", 0) or 0))
    return 0.0


def beat_fixed_seconds(b, tables, scenes):
    """Holds, advance, archetype waits, lines and scenes of one beat (travel excluded)."""
    t = b.get("type", "custom")
    p = b.get("params", {}) if isinstance(b.get("params"), dict) else {}
    s = {"hold": float(b.get("hold", DEFAULT_HOLD_S)), "advance": float(b.get("advance", DEFAULT_ADVANCE_S)),
         "wait": 0.0, "lines": 0.0, "scenes": 0.0, "par": float(b.get("par", 0.0) or 0.0)}
    pts = p.get("points", []) if isinstance(p.get("points"), list) else []
    need = int(p.get("need", 0) or 0) or len(pts)
    if t == "recon":
        s["wait"] += float(p.get("dwell", PARAM_DEFAULTS["dwell"])) * need
    elif t == "liberate":
        s["wait"] += float(p.get("hold", PARAM_DEFAULTS["hold"])) * need
    elif t == "interact":
        s["wait"] += float(p.get("hold", PARAM_DEFAULTS["hold"]))
    elif t == "inspect":
        s["wait"] += float(p.get("rest", PARAM_DEFAULTS["rest"]))
    elif t == "listen":
        lines = [l for l in p.get("lines", []) if is_str(l)]
        s["lines"] += sum(line_seconds(tables, l) for l in lines)
        s["wait"] += float(p.get("gap", PARAM_DEFAULTS["gap"])) * max(0, len(lines) - 1)
    elif t == "custom":
        s["wait"] += cond_held_seconds(b.get("trigger"))
    for key in ("enter", "exit"):
        for lid in action_ids(b.get(key), "say"):
            s["lines"] += line_seconds(tables, lid)
        for sid in action_ids(b.get(key), "scene"):
            sc = scenes.get(sid)
            if sc and is_num(sc.get("duration")):
                s["scenes"] += float(sc["duration"])
    return s


def eval_static(c, flags, said, scenes_done, visited):
    """Statically evaluates the parts of a condition the validator can know; others are False."""
    if not isinstance(c, dict):
        return False
    k = next((x for x in c if x != "_note"), None)
    v = c.get(k)
    if k == "all":
        return all(eval_static(m, flags, said, scenes_done, visited) for m in v if not (isinstance(m, dict) and is_num(m.get("held"))))
    if k == "any":
        return any(eval_static(m, flags, said, scenes_done, visited) for m in v)
    if k == "not":
        return not eval_static(v, flags, said, scenes_done, visited)
    if k == "always":
        return True
    if k == "flag":
        if isinstance(v, str):
            return flags.get(v, 0) != 0
        val = flags.get(v.get("name"), 0)
        for op in COMPARE_KEYS:
            if op in v:
                r = v[op]
                return {"eq": val == r, "ne": val != r, "ge": val >= r, "le": val <= r, "gt": val > r, "lt": val < r}[op]
    if k == "said":
        return v in said
    if k == "sceneDone":
        return v in scenes_done
    if k == "visited":
        return v in visited
    return False


def apply_flags(actions, flags, said, scenes_done):
    for a in actions or []:
        if not isinstance(a, dict):
            continue
        if isinstance(a.get("flag"), dict):
            for n in real_keys(a["flag"]):
                flags[n] = a["flag"][n]
        if isinstance(a.get("flagAdd"), dict):
            for n in real_keys(a["flagAdd"]):
                flags[n] = flags.get(n, 0) + a["flagAdd"][n]
        if is_str(a.get("say")):
            said.add(a["say"])
        if is_str(a.get("scene")):
            scenes_done.add(a["scene"])


def autoplay_path(ch, endings):
    """The default path: default choices, next rules evaluated over the flags set on the way."""
    beats = {b["id"]: b for b in ch["_beats"]}
    flags, said, scenes_done, visited = {}, set(), set(), set()
    path, cur, ending = [], ch.get("start"), None
    while cur in beats and cur not in visited:
        b = beats[cur]
        visited.add(cur)
        p = b.get("params", {}) if isinstance(b.get("params"), dict) else {}
        option = p.get("default") if b.get("type") == "choice" else None
        path.append((cur, option))
        apply_flags(b.get("enter"), flags, said, scenes_done)
        for ln in p.get("lines", []) if isinstance(p.get("lines"), list) else []:
            said.add(ln)
        apply_flags(b.get("exit"), flags, said, scenes_done)
        nxt = None
        if b.get("type") == "choice":
            for o in p.get("options", []):
                if isinstance(o, dict) and o.get("id") == option:
                    nxt = o.get("goto")
        else:
            rules = next_rules(b)
            hit = next((r for r in rules if "if" not in r or eval_static(r["if"], flags, said, scenes_done, visited)), None)
            if hit is None:
                ending = "auto"
            elif "goto" in hit:
                nxt = hit["goto"]
            else:
                ending = hit.get("end", "auto")
        if nxt is None:
            break
        cur = nxt
    if ending == "auto" and isinstance(endings, dict):
        ending = endings.get("default", "auto")
        for e in endings.get("endings", []):
            if isinstance(e, dict) and eval_static(e.get("when", {"never": True}), flags, said, scenes_done, set()):
                ending = e.get("id")
                break
    return path, ending


def all_paths(ch, g, limit=5000):
    """Every simple path from start to the chapter end: [(beat, option or None)]."""
    beats = {b["id"]: b for b in ch["_beats"]}
    out = []

    def walk(bid, trail, seen):
        if len(out) >= limit:
            return
        edges = g.get(bid, [])
        ended = False
        for to, label, kind in edges:
            option = label if kind == "option" else None
            step = trail[:-1] + [(trail[-1][0], option)] if kind == "option" else trail
            if to is None:
                if not ended:
                    out.append(step)
                    ended = True
            elif to not in seen and to in beats:
                walk(to, step + [(to, None)], seen | {to})

    start = ch.get("start")
    if start in beats:
        walk(start, [(start, None)], {start})
    return out


def start_position(ch, scenes, world):
    """Where he is when the chapter starts: a posing scene in the first beat's enter, else spawn."""
    beats = {b["id"]: b for b in ch["_beats"]}
    first = beats.get(ch.get("start"))
    for sid in action_ids(first.get("enter") if first else [], "scene"):
        sc = scenes.get(sid)
        dg = sc.get("dragon") if sc else None
        if not isinstance(dg, dict) or dg.get("mode", "keep") == "keep" or not vec_ok(dg.get("at")):
            continue
        a = sc.get("anchor", {}) if isinstance(sc.get("anchor"), dict) else {}
        at = a.get("at", "dragon")
        base = (float(at[0]), float(at[1])) if vec_ok(at) else (world.resolve(at) if isinstance(at, str) and at != "dragon" else world.spawn)
        if base is None:
            continue
        yaw = math.radians(float(a.get("yaw", 0) or 0))
        lx, ly = float(dg["at"][0]), float(dg["at"][1])
        return (base[0] + lx * math.cos(yaw) - ly * math.sin(yaw), base[1] + lx * math.sin(yaw) + ly * math.cos(yaw)), "scene " + sid
    return world.spawn, "spawn"


def walk_legs(path, beats, pts, world, start):
    """[(beat, arrive leg m, inner travel m, stops)] for a path."""
    out, pos = [], start
    for bid, option in path:
        b = beats[bid]
        stops = beat_stops(b, option, pos, pts, world)
        leg = dist(pos, stops[0]) if (pos and stops) else 0.0
        inner = sum(dist(stops[i], stops[i + 1]) for i in range(len(stops) - 1))
        out.append((bid, leg, inner, stops))
        if stops:
            pos = stops[-1]
    return out


def check_pacing(ch, g, where, rep, world, cruise, scenes):
    beats = {b["id"]: b for b in ch["_beats"]}
    pts = ch.get("points", {}) if isinstance(ch.get("points"), dict) else {}
    paths = all_paths(ch, g)
    start, start_from = start_position(ch, scenes, world)
    reported = set()
    for path in paths:
        legs = walk_legs(path, beats, pts, world, start)
        for i, (bid, leg, inner, stops) in enumerate(legs):
            if i == 0:
                if leg / cruise > LEG_LIMIT_S and (bid, "start") not in reported:
                    reported.add((bid, "start"))
                    rep.warn(where, "pacing: from the chapter start (%s) to beat %s is %.0f m (%.0f s at %g m/s)" % (start_from, bid, leg, leg / cruise, cruise))
                continue
            prev = legs[i - 1][0]
            secs = leg / cruise
            if secs > LEG_LIMIT_S and not beats[bid].get("incidents") and (prev, bid) not in reported:
                reported.add((prev, bid))
                rep.error("pacing", where, "pacing: leg %s -> %s is %.0f m, %.0f s at cruise %g m/s (> %.0f s) and beat %s lists no 'incidents'"
                          % (prev, bid, leg, secs, cruise, LEG_LIMIT_S, bid))
            # A multi-point beat's own legs count as well (recon, liberate, inspect).
            for k in range(len(stops) - 1):
                d = dist(stops[k], stops[k + 1])
                if d / cruise > LEG_LIMIT_S and not beats[bid].get("incidents") and (bid, k) not in reported:
                    reported.add((bid, k))
                    rep.error("pacing", where, "pacing: beat %s: point %d -> %d is %.0f m (%.0f s at cruise) with no 'incidents'" % (bid, k, k + 1, d, d / cruise))
    return paths, start, start_from


def write_dot(ch, g, auto, out_dir):
    beats = {b["id"]: b for b in ch["_beats"]}
    on_path = {bid for bid, _ in auto}
    path_edges = set()
    for i in range(len(auto) - 1):
        path_edges.add((auto[i][0], auto[i + 1][0]))
    lines = ["digraph \"%s\" {" % ch.get("id"),
             "  rankdir=TB; node [shape=box, style=\"rounded,filled\", fontname=\"Helvetica\", fontsize=11];",
             "  edge [fontname=\"Helvetica\", fontsize=9];",
             "  START [shape=circle, label=\"start\", fillcolor=\"#ffffff\"];",
             "  END [shape=doublecircle, label=\"end\", fillcolor=\"#ffffff\"];"]
    for bid, b in beats.items():
        t = b.get("type", "custom")
        bold = ", penwidth=3" if bid in on_path else ""
        lines.append("  \"%s\" [label=\"%s\\n%s\", fillcolor=\"%s\"%s];" % (bid, bid, t, TYPE_COLOURS.get(t, "#ffffff"), bold))
    if ch.get("start") in beats:
        lines.append("  START -> \"%s\" [penwidth=3];" % ch["start"])
    last = auto[-1][0] if auto else None
    for bid, edges in g.items():
        for to, label, kind in edges:
            target = "END" if to is None else "\"%s\"" % to
            attrs = []
            if label:
                attrs.append("label=\"%s\"" % label)
            if kind == "fail":
                attrs.append("style=dashed")
            if (to is not None and (bid, to) in path_edges) or (to is None and bid == last):
                attrs.append("penwidth=3")
            lines.append("  \"%s\" -> %s%s;" % (bid, target, (" [" + ", ".join(attrs) + "]") if attrs else ""))
    lines.append("}")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "%s.dot" % ch.get("id"))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def print_estimate(ch, auto, ending, start, start_from, world, tables, scenes, cruise, flat_out, quiet):
    beats = {b["id"]: b for b in ch["_beats"]}
    pts = ch.get("points", {}) if isinstance(ch.get("points"), dict) else {}
    legs = walk_legs(auto, beats, pts, world, start)
    total = {"travel": 0.0, "hold": 0.0, "advance": 0.0, "wait": 0.0, "lines": 0.0, "scenes": 0.0, "par": 0.0}
    metres = 0.0
    rows = []
    for (bid, leg, inner, _), (_, option) in zip(legs, auto):
        fx = beat_fixed_seconds(beats[bid], tables, scenes)
        travel = (leg + inner) / cruise
        metres += leg + inner
        total["travel"] += travel
        for k in fx:
            total[k] += fx[k]
        rows.append((bid, beats[bid].get("type", "custom"), option, leg + inner, travel, sum(fx.values())))
    s = sum(total.values())
    print("chapter %s: autoplay path %d beats -> ending %s" % (ch.get("id"), len(auto), ending or "?"))
    print("  path: " + " -> ".join(b + ("(%s)" % o if o else "") for b, o in auto))
    if not quiet:
        print("  start: %s at (%.0f, %.0f)" % (start_from, start[0], start[1]) if start else "  start: unknown")
        print("  %-20s %-9s %8s %8s %8s" % ("beat", "type", "travel m", "fly s", "other s"))
        for bid, t, option, m, ts, other in rows:
            print("  %-20s %-9s %8.0f %8.1f %8.1f" % (bid, t, m, ts, other))
    print("  minimum-path estimate: %.0f s (%.1f min): travel %.0f s over %.1f km at %g m/s (%.0f s flat out at %g), "
          "holds %.1f, advances %.1f, waits %.1f, lines %.1f, scenes %.1f, par %.0f"
          % (s, s / 60.0, total["travel"], metres / 1000.0, cruise, metres / flat_out, flat_out,
             total["hold"], total["advance"], total["wait"], total["lines"], total["scenes"], total["par"]))
    return s, legs[-1][3][-1] if legs and legs[-1][3] else start


# --- keys, sites, bounds, IP ----------------------------------------------------------------

def check_keys(uses, tables, ui_rows, places_rows, scenes, rep):
    ui = {r["id"].strip() for r in ui_rows} if ui_rows is not None else None
    places = {r["id"].strip() for r in places_rows} if places_rows is not None else None
    if ui is None:
        rep.skip("Content/UI/Strings/DragonUI.csv does not exist yet: '@key' checks against it are SKIPPED")
    if places is None:
        rep.skip("Content/UI/Strings/Places.csv does not exist yet: speaker and place id checks are SKIPPED")

    if ui is not None:
        for r in ui_rows:
            if not r["id"].strip():
                rep.error("keys", "Content/UI/Strings/DragonUI.csv:%d" % r["_line"], "a row without an id")
        for k in UI_REQUIRED_KEYS:
            if k not in ui:
                rep.error("keys", "Content/UI/Strings/DragonUI.csv", "missing '%s' (the code reads it, IMPL §5.7)" % k)

    for lid, where in uses.lines:
        for lang, t in tables.items():
            if lid not in t["lines"]:
                rep.error("keys", where, "line '%s' is not in the '%s' dialogue" % (lid, lang))
    for sid, where in uses.scenes:
        if sid not in scenes:
            rep.error("keys", where, "scene '%s' is not in story.json's scenes" % sid)

    skipped_keys = 0
    for key, where in uses.keys:
        for lang, t in tables.items():
            if key in t["strings"]:
                continue
            if ui is None:
                skipped_keys += 1
            elif key not in ui:
                rep.error("keys", where, "'@%s' is in neither the '%s' dialogue strings nor DragonUI.csv" % (key, lang))
        if not tables and ui is not None and key not in ui:
            rep.error("keys", where, "'@%s' is not in DragonUI.csv (and there is no dialogue)" % key)
    if skipped_keys:
        rep.skip("%d '@key' references not in the dialogue strings were not checked against DragonUI.csv" % skipped_keys)
    for text, where in uses.literals:
        rep.warn(where, "literal text '%s' (no '@key': it cannot be translated)" % text)

    for lang, t in tables.items():
        for lid, ln in t["lines"].items():
            sp = ln.get("speaker")
            wordless = isinstance(t["speakers"].get(sp), dict) and t["speakers"][sp].get("wordless") is True
            if is_str(sp, True):
                if places is not None and sp not in places:
                    rep.error("keys", ln["_where"], "speaker '%s' is not an id in Places.csv" % sp)
                if sp not in t["speakers"] and places is None:
                    rep.warn(ln["_where"], "speaker '%s' has no 'speakers' entry" % sp)
            text = ln.get("text") if is_str(ln.get("text")) else ""
            if wordless and text:
                rep.warn(ln["_where"], "speaker '%s' is wordless but the line has text" % sp)
            cards = (len(subtitle_rows(text)) + SUB_LINES - 1) // SUB_LINES
            if cards > 1:
                rep.warn(ln["_where"], "the subtitle needs %d cards of %d x %d characters" % (cards, SUB_LINES, SUB_CHARS))
        for sid in t["speakers"]:
            if places is not None and sid not in places:
                rep.error("keys", "%s: speaker '%s'" % (", ".join(t["files"]), sid), "not an id in Places.csv")
    if places is not None:
        for pid, where in uses.discover:
            if pid not in places:
                rep.error("keys", where, "discover '%s' is not an id in Places.csv" % pid)


def walk_strings(v, path=""):
    if isinstance(v, str):
        yield path, v
    elif isinstance(v, dict):
        for k, x in v.items():
            yield from walk_strings(x, path + "." + k)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            yield from walk_strings(x, "%s[%d]" % (path, i))


def check_sites(docs, rep):
    for where, doc in docs:
        for p, s in walk_strings(doc):
            if s.startswith("site:"):
                sid = s[5:]
                if not os.path.isfile(os.path.join(SITES, sid + ".json")):
                    rep.error("sites", "%s %s" % (where, p.lstrip(".")), "'%s': Data/Sites/%s.json does not exist (sites arrive in M4)" % (s, sid))


def check_bounds(chapters, uses, world, rep):
    for ch, where in chapters:
        pts = ch.get("points", {}) if isinstance(ch.get("points"), dict) else {}
        for name in real_keys(pts):
            p = pts[name]
            if vec_ok(p) and (abs(p[0]) > WORLD_LIMIT_M or abs(p[1]) > WORLD_LIMIT_M):
                rep.error("bounds", where, "point '%s' (%g, %g) is outside +-%g m" % (name, p[0], p[1], WORLD_LIMIT_M))
    for v, where in uses.points:
        if vec_ok(v) and (abs(v[0]) > WORLD_LIMIT_M or abs(v[1]) > WORLD_LIMIT_M):
            rep.error("bounds", where, "point (%g, %g) is outside +-%g m" % (v[0], v[1], WORLD_LIMIT_M))
        elif isinstance(v, str) and v.startswith("isle:") and world.isles and world.resolve(v) is None:
            rep.warn(where, "'%s' is not an island id in WorldKeys.csv" % v)


def word_re(name, ignore_case=False):
    body = r"\s+".join(re.escape(w) for w in name.split())
    return re.compile(r"(?<![A-Za-z0-9_])" + body + r"(?![A-Za-z0-9_])", re.IGNORECASE if ignore_case else 0)


HARD_RES = [(n, word_re(n)) for n in IP_NAMES]
SOFT_RES = [(n, word_re(n, ignore_case=(n == "plasma"))) for n in IP_PLAYER_WORDS]


def grep_ip(text, where, rep, soft):
    for name, rx in SOFT_RES if soft else HARD_RES:
        for m in rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            rep.error("ip", "%s:%d" % (where, line) if "\n" in text else where, "'%s' may not appear (original IP only)" % m.group(0))


def check_ip(tables, ui_rows, places_rows, rep):
    # Hard list over every file, raw text (keys, notes and ids included).
    for base in (STORY, STRINGS):
        if not os.path.isdir(base):
            continue
        for dirpath, _, files in os.walk(base):
            for fn in sorted(files):
                if fn.startswith("."):
                    continue
                path = os.path.join(dirpath, fn)
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        text = f.read()
                except (OSError, UnicodeDecodeError):
                    continue
                grep_ip(text, rel(path), rep, soft=False)
    # Soft list over player-facing text only.
    for lang, t in tables.items():
        for lid, ln in t["lines"].items():
            for k in ("text", "tag"):
                if is_str(ln.get(k)):
                    grep_ip(ln[k], ln["_where"], rep, soft=True)
        for k, v in t["strings"].items():
            grep_ip(v, "%s: string '%s'" % (", ".join(t["files"]), k), rep, soft=True)
    for r in ui_rows or []:
        grep_ip(r.get("text", ""), "Content/UI/Strings/DragonUI.csv:%d" % r["_line"], rep, soft=True)
    for r in places_rows or []:
        for k in ("display", "gloss"):
            grep_ip(r.get(k, ""), "Content/UI/Strings/Places.csv:%d" % r["_line"], rep, soft=True)


# --- main -----------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Validate Data/Story (IMPL_M1AB.md §9.1).")
    ap.add_argument("--dot", metavar="OUT_DIR", default=os.path.join(ROOT, "Saved", "Story"),
                    help="where to write <chapter>.dot (default Saved/Story)")
    ap.add_argument("--strict", action="store_true", help="warnings count as errors")
    ap.add_argument("--quiet", action="store_true", help="only the summary and problems")
    args = ap.parse_args()

    rep = Report()
    uses = Uses()
    if not os.path.isfile(os.path.join(STORY, "story.json")):
        print("validate: %s does not exist" % rel(os.path.join(STORY, "story.json")))
        return 1

    s = check_story(rep, uses)
    ui_rows = read_csv(os.path.join(STRINGS, "DragonUI.csv"), rep, ("id", "text"))
    places_rows = read_csv(os.path.join(STRINGS, "Places.csv"), rep, ("id", "kind", "display", "ascii", "gloss"))
    worldkeys = read_csv(os.path.join(STRINGS, "WorldKeys.csv"), rep, ("world_key", "id"))
    world = World(rep, worldkeys)

    chapters, docs = [], []
    endings, tables, scenes = None, {}, {}
    if s is not None:
        docs.append(("Data/Story/story.json", s))
        for c in s.get("chapters", []):
            if isinstance(c, dict) and is_str(c.get("file"), True):
                path = os.path.join(STORY, c["file"])
                ch = check_chapter(path, c, rep, uses)
                if ch is not None:
                    chapters.append((ch, rel(path)))
                    docs.append((rel(path), {k: v for k, v in ch.items() if not k.startswith("_")}))
        endings = check_endings(s, rep, uses)
        if endings is not None:
            docs.append(("endings", endings))
        tables = check_dialogue(s, rep, uses)
        scenes = check_scenes(s, rep, uses)
        for sc in scenes.values():
            docs.append((sc["_where"], sc))
        if isinstance(endings, dict):
            ids = {e.get("id") for e in endings.get("endings", []) if isinstance(e, dict)} | {endings.get("default")}
            for ch, where in chapters:
                for b in ch["_beats"]:
                    for r in next_rules(b):
                        if is_str(r.get("end"), True) and r["end"] != "auto" and r["end"] not in ids:
                            rep.error("reach", where, "beat %s: ending '%s' is not in %s" % (b["id"], r["end"], s.get("endings")))

    check_keys(uses, tables, ui_rows, places_rows, scenes, rep)
    check_sites(docs, rep)
    check_bounds(chapters, uses, world, rep)
    check_ip(tables, ui_rows, places_rows, rep)

    pacing = s.get("pacing", {}) if isinstance(s, dict) and isinstance(s.get("pacing"), dict) else {}
    cruise = float(pacing.get("cruise", 55.0))
    flat_out = float(pacing.get("flatOut", 335.0))
    outputs = []
    for ch, where in chapters:
        g = check_reach(ch, where, rep)
        _, start, start_from = check_pacing(ch, g, where, rep, world, cruise, scenes)
        auto, ending = autoplay_path(ch, endings)
        outputs.append((ch, g, auto, ending, start, start_from))

    per = {}
    for ch, g, auto, ending, start, start_from in outputs:
        dot = write_dot(ch, g, auto, args.dot)
        per[ch.get("id")] = print_estimate(ch, auto, ending, start, start_from, world, tables, scenes, cruise, flat_out, args.quiet)
        print("  graph: %s" % rel(dot) if dot.startswith(ROOT) else "  graph: %s" % dot)

    # M5: the saga's minimum path from New Saga (story.json "start", chapter by chapter along "next"), with the
    # flight between one chapter's last stop and the next chapter's first (unless a scene poses him there).
    if isinstance(s, dict) and is_str(s.get("start"), True):
        by_id = {c.get("id"): c for c in s.get("chapters", []) if isinstance(c, dict)}
        by_ch = {ch.get("id"): (ch, auto, start, start_from) for ch, g, auto, ending, start, start_from in outputs}
        cur, seen, total, prev_end, parts = s["start"], set(), 0.0, None, []
        while cur in by_id and cur not in seen and cur in per:
            seen.add(cur)
            secs, end = per[cur]
            ch, auto, start, start_from = by_ch[cur]
            link = 0.0
            if prev_end and start and not start_from.startswith("scene"):
                beats = {b["id"]: b for b in ch["_beats"]}
                legs = walk_legs(auto, beats, ch.get("points", {}) if isinstance(ch.get("points"), dict) else {}, world, prev_end)
                link = (legs[0][1] - walk_legs(auto, beats, ch.get("points", {}) if isinstance(ch.get("points"), dict) else {}, world, start)[0][1]) / cruise if legs else 0.0
            total += secs + max(0.0, link)
            parts.append("%s %.1f" % (cur, (secs + max(0.0, link)) / 60.0))
            prev_end = end
            cur = by_id[cur].get("next")
        print("saga from New Saga (%s): minimum-path estimate %.0f s (%.1f min): %s" % (s["start"], total, total / 60.0, ", ".join(parts)))

    for w in rep.warnings:
        print("warning: " + w)
    for e in rep.errors:
        print("error: " + e)
    for sk in rep.skipped:
        print("SKIPPED: " + sk)
    checks = ("schema", "reach", "keys", "sites", "bounds", "fallbacks", "ip", "pacing")
    print("checks: " + ", ".join("%s %s" % (c, "ok" if not rep.counts.get(c) else "%d error(s)" % rep.counts[c]) for c in checks))
    failed = bool(rep.errors) or (args.strict and bool(rep.warnings))
    print("validate: %s (%d error(s), %d warning(s))" % ("FAIL" if failed else "pass", len(rep.errors), len(rep.warnings)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
