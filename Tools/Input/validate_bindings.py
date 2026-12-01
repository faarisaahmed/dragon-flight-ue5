#!/usr/bin/env python3
"""Tools/Input/validate_bindings.py - check Data/Input/bindings.json on the dev Mac (IMPL_M1C §2.7, §5.2).

    python3 -I Tools/Input/validate_bindings.py [--check-builtin] [--write-builtin] [--quiet] [--file PATH]

bindings.json is the single source of the default controls: the game (FDragonActions), the
Controls page and this script all read it. The game rejects a broken file at load time on the mini
(and falls back to its built-in copy), which costs a build-and-run round trip; this runs the same
rules here, plus the ones only a whole-repo view can check:

  1. schema     the DragonCore::Bindings::ParseDefaults rules: format 1, known members only (and
                "_note"), unique ids, known contexts (air, ground, menu, global, dev) and groups
  2. enum       every EDragonAction (Public/UI/DragonInput.h) present, in enum order (the Controls
                page order); the six axes present
  3. keys       known UE FKey names; no duplicates in a list; keyboard/mouse keys only in "kbm",
                "Gamepad_*" only in "pad"; axes are pad axes
  4. conflicts  a key on two actions whose contexts overlap ("global" and "dev" count as air,
                ground and menu) is an error unless either lists the other in "shares"
  5. protected  Pause, Chart, MenuAccept and MenuBack are protected and bound on keyboard and pad
  6. strings    every "@ui.act.*" label, every ui.group.<group> and a ui.key.<key> for every key
                used exist in Content/UI/Strings/UI/input.csv; no UI text says "plasma"
  7. parity     the flight and controller keys equal the old DragonPawn.cpp GatherInput lists (a
                table copied from the code before M1C); while DragonPawn.cpp still has its literal
                AnyDown/AnyPressed lists, they are read and compared too
  8. builtin    --check-builtin: the copy compiled into Private/UI/DragonInput.cpp (between the
                BEGIN/END BUILTIN BINDINGS markers) is byte-identical to the file;
                --write-builtin rewrites that copy from the file (then checks it)

Prints one line per problem and ends with "validate_bindings: OK ..." or a count; exit status 1 on
any error. Python 3 standard library only.
"""

import argparse
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BINDINGS = os.path.join(ROOT, "Data", "Input", "bindings.json")
INPUT_H = os.path.join(ROOT, "Source", "DragonFlight", "Public", "UI", "DragonInput.h")
INPUT_CPP = os.path.join(ROOT, "Source", "DragonFlight", "Private", "UI", "DragonInput.cpp")
PAWN_CPP = os.path.join(ROOT, "Source", "DragonFlight", "Private", "DragonPawn.cpp")
STRINGS_CSV = os.path.join(ROOT, "Content", "UI", "Strings", "UI", "input.csv")

CONTEXTS = {"air": 1, "ground": 2, "menu": 4, "global": 8, "dev": 16}
GROUPS = ["flight", "camera", "verbs", "global", "menu", "dev"]
ACTION_MEMBERS = {"id", "label", "group", "contexts", "kbm", "pad", "rebind", "protected", "hold", "shares", "_note"}
AXES = ["MoveY", "TurnX", "LookX", "LookY", "TriggerR", "TriggerL"]
PROTECTED = ["Pause", "Chart", "MenuAccept", "MenuBack"]
BUILTIN_BEGIN = "// BEGIN BUILTIN BINDINGS"
BUILTIN_END = "// END BUILTIN BINDINGS"
RAW_OPEN = 'R"DFJSON('
RAW_CLOSE = ')DFJSON"'
MSVC_LITERAL_LIMIT = 16000

# UE 5.8 FKey names (InputCoreTypes.cpp) a binding may use. Not every engine key, only the ones a
# keyboard, mouse or common pad produces; a typo ("Spacebar") is the thing to catch.
_LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]
_DIGITS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]
_NUMPAD = ["NumPad" + d for d in _DIGITS] + ["Multiply", "Add", "Subtract", "Decimal", "Divide"]
_FKEYS = ["F%d" % i for i in range(1, 13)]
KEYBOARD_KEYS = set(_LETTERS + _DIGITS + _NUMPAD + _FKEYS + [
    "BackSpace", "Tab", "Enter", "Pause", "CapsLock", "Escape", "SpaceBar", "PageUp", "PageDown", "End", "Home",
    "Left", "Up", "Right", "Down", "Insert", "Delete", "NumLock", "ScrollLock",
    "LeftShift", "RightShift", "LeftControl", "RightControl", "LeftAlt", "RightAlt", "LeftCommand", "RightCommand",
    "Semicolon", "Equals", "Comma", "Underscore", "Hyphen", "Period", "Slash", "Tilde", "LeftBracket", "Backslash",
    "RightBracket", "Apostrophe", "Ampersand", "Asterix", "Caret", "Colon", "Dollar", "Exclamation",
    "LeftParantheses", "RightParantheses", "Quote", "Section",
])
MOUSE_KEYS = {"LeftMouseButton", "RightMouseButton", "MiddleMouseButton", "ThumbMouseButton", "ThumbMouseButton2",
              "MouseScrollUp", "MouseScrollDown", "MouseWheelAxis", "MouseX", "MouseY", "Mouse2D"}
PAD_KEYS = {
    "Gamepad_LeftX", "Gamepad_LeftY", "Gamepad_RightX", "Gamepad_RightY", "Gamepad_Left2D", "Gamepad_Right2D",
    "Gamepad_LeftTriggerAxis", "Gamepad_RightTriggerAxis",
    "Gamepad_LeftThumbstick", "Gamepad_RightThumbstick", "Gamepad_Special_Left", "Gamepad_Special_Right",
    "Gamepad_FaceButton_Bottom", "Gamepad_FaceButton_Right", "Gamepad_FaceButton_Left", "Gamepad_FaceButton_Top",
    "Gamepad_LeftShoulder", "Gamepad_RightShoulder", "Gamepad_LeftTrigger", "Gamepad_RightTrigger",
    "Gamepad_DPad_Up", "Gamepad_DPad_Down", "Gamepad_DPad_Right", "Gamepad_DPad_Left",
    "Gamepad_LeftStick_Up", "Gamepad_LeftStick_Down", "Gamepad_LeftStick_Right", "Gamepad_LeftStick_Left",
    "Gamepad_RightStick_Up", "Gamepad_RightStick_Down", "Gamepad_RightStick_Right", "Gamepad_RightStick_Left",
}
PAD_AXES = {"Gamepad_LeftX", "Gamepad_LeftY", "Gamepad_RightX", "Gamepad_RightY", "Gamepad_LeftTriggerAxis", "Gamepad_RightTriggerAxis"}

KB, MOUSE, PAD = 1, 2, 4
KBM, ALL = KB | MOUSE, KB | MOUSE | PAD

# The old reads (DragonPawn.cpp GatherInput before M1C, and the controller's PlayerTick keys) and the
# action + device filter that replaces each (IMPL_M1C §10 edits C6 and E2). Same as Tests/Core/test_bindings.cpp.
PARITY = [
    ("W", "Faster", ALL, ["W"]),
    ("S", "Slower", ALL, ["S"]),
    ("A", "TurnLeft", ALL, ["A"]),
    ("D", "TurnRight", ALL, ["D"]),
    ("Vertical up / bUpPressed", "Climb", ALL, ["SpaceBar"]),
    ("Vertical down", "Sink", ALL, ["LeftControl", "C", "K"]),
    ("bSprint", "Sprint", ALL, ["LeftShift", "RightShift"]),
    ("bBurst", "Burst", ALL, ["F", "J", "B", "Gamepad_FaceButton_Bottom"]),
    ("Strafe right", "StrafeRight", ALL, ["X", "P", "Gamepad_FaceButton_Right"]),
    ("Strafe left", "StrafeLeft", ALL, ["Z", "O", "Gamepad_FaceButton_Left"]),
    ("KL", "KnifeLeft", ALL, ["Q", "L", "Gamepad_LeftShoulder"]),
    ("KR", "KnifeRight", ALL, ["E", "Semicolon", "Gamepad_RightShoulder"]),
    ("bLand", "Land", ALL, ["I", "R"]),
    ("bFire", "Fire", ALL, ["One", "U", "LeftMouseButton", "Gamepad_RightTrigger"]),
    ("bFirePressed", "Fire", KBM, ["One", "U", "LeftMouseButton"]),
    ("bFire with climb on R2", "Fire", KBM, ["One", "U", "LeftMouseButton"]),
    ("bAim", "Aim", ALL, ["RightMouseButton", "Two"]),
    ("bAlignDragon", "FaceCamera", ALL, ["G", "H", "Gamepad_DPad_Up"]),
    ("bRecenter", "Recentre", ALL, ["V", "MiddleMouseButton", "Gamepad_DPad_Down", "Gamepad_RightThumbstick"]),
    ("panel open: bFire", "Fire", KB | PAD, ["One", "U", "Gamepad_RightTrigger"]),
    ("panel open: bFirePressed", "Fire", KB, ["One", "U"]),
    ("panel open: bAim", "Aim", KB, ["Two"]),
    ("BoomDelta held +", "BoomOut", PAD, ["Gamepad_DPad_Right"]),
    ("BoomDelta held -", "BoomIn", PAD, ["Gamepad_DPad_Left"]),
    ("BoomDelta wheel +", "BoomOut", KBM, ["MouseScrollDown"]),
    ("BoomDelta wheel -", "BoomIn", KBM, ["MouseScrollUp"]),
    ("cruise reset", "CruiseReset", ALL, ["Gamepad_LeftThumbstick"]),
    ("Esc", "Pause", KBM, ["Escape"]),
    ("Tab / M", "Chart", KBM, ["Tab", "M"]),
    ("T", "SkyTime", KBM, ["T"]),
    ("Slash / F1", "ControlsRef", KBM, ["F1", "Slash"]),
    ("F2", "DevQuality", KBM, ["F2"]),
    ("F3", "DevTime", KBM, ["F3"]),
    ("F4", "DevWeather", KBM, ["F4"]),
    ("F5", "DevRes", KBM, ["F5"]),
    ("F6", "HudCycle", KBM, ["F6"]),
    ("F8", "Report", KBM, ["F8"]),
]

# Old GatherInput expressions -> the parity row that stands for them (checked against the source
# while it still has the literal lists).
PAWN_LISTS = [
    (r"In\.bUpPressed\s*=\s*AnyPressed\(\{([^}]*)\}\)", "Vertical up / bUpPressed"),
    (r"In\.Vertical\s*=\s*\(AnyDown\(\{[^}]*\}\)\s*\?[^-]*-\s*\(AnyDown\(\{([^}]*)\}\)", "Vertical down"),
    (r"In\.bSprint\s*=\s*AnyDown\(\{([^}]*)\}\)", "bSprint"),
    (r"In\.bBurst\s*=\s*AnyDown\(\{([^}]*)\}\)", "bBurst"),
    (r"In\.Strafe\s*=\s*\(AnyDown\(\{([^}]*)\}\)", "Strafe right"),
    (r"In\.Strafe\s*=\s*\(AnyDown\(\{[^}]*\}\)[^-]*-\s*\(AnyDown\(\{([^}]*)\}\)", "Strafe left"),
    (r"const bool KL\s*=\s*AnyDown\(\{([^}]*)\}\)", "KL"),
    (r"const bool KR\s*=\s*AnyDown\(\{([^}]*)\}\)", "KR"),
    (r"In\.bLand\s*=\s*AnyDown\(\{([^}]*)\}\)", "bLand"),
    (r"In\.bFire\s*=\s*AnyDown\(\{([^}]*)\}\);\s*\n\s*In\.bFirePressed", "bFire"),
    (r"In\.bFirePressed\s*=\s*AnyPressed\(\{([^}]*)\}\);\s*\n\s*In\.bAim", "bFirePressed"),
    (r"if \(bPadClimbInvert\) In\.bFire\s*=\s*AnyDown\(\{([^}]*)\}\)", "bFire with climb on R2"),
    (r"In\.bAim\s*=\s*AnyDown\(\{([^}]*)\}\);\s*\n\s*In\.bAlignDragon", "bAim"),
    (r"In\.bAlignDragon\s*=\s*AnyPressed\(\{([^}]*)\}\)", "bAlignDragon"),
    (r"In\.bRecenter\s*=\s*AnyPressed\(\{([^}]*)\}\)", "bRecenter"),
    # inside the "panel open" block: the first assignment after its opening line
    (r"(?s)bPanelOpen\)\s*\{.*?In\.bFire\s*=\s*AnyDown\(\{([^}]*)\}\)", "panel open: bFire"),
    (r"(?s)bPanelOpen\)\s*\{.*?In\.bFirePressed\s*=\s*AnyPressed\(\{([^}]*)\}\)", "panel open: bFirePressed"),
    (r"(?s)bPanelOpen\)\s*\{.*?In\.bAim\s*=\s*AnyDown\(\{([^}]*)\}\)", "panel open: bAim"),
    (r"In\.BoomDelta\s*=\s*\(AnyDown\(\{([^}]*)\}\)", "BoomDelta held +"),
    (r"In\.BoomDelta\s*=\s*\(AnyDown\(\{[^}]*\}\)[^-]*-\s*\(AnyDown\(\{([^}]*)\}\)", "BoomDelta held -"),
    (r"if \(AnyPressed\(\{([^}]*)\}\)\) In\.BoomDelta \+=", "BoomDelta wheel +"),
    (r"if \(AnyPressed\(\{([^}]*)\}\)\) In\.BoomDelta -=", "BoomDelta wheel -"),
    (r"if \(AnyPressed\(\{([^}]*)\}\)\) Flight\.CurrentForwardSpeed", "cruise reset"),
]


class Report:
    def __init__(self, quiet):
        self.errors = 0
        self.warnings = 0
        self.quiet = quiet

    def error(self, msg):
        self.errors += 1
        print("ERROR: " + msg)

    def warn(self, msg):
        self.warnings += 1
        if not self.quiet:
            print("warning: " + msg)


def device_of(key):
    """DragonCore::Bindings::DeviceOf."""
    if not key:
        return "unknown"
    if key.startswith("Gamepad_"):
        return "pad"
    if key in ("LeftMouseButton", "RightMouseButton", "MiddleMouseButton") or key.startswith("ThumbMouseButton") or key.startswith("Mouse"):
        return "mouse"
    return "keyboard"


def contexts_overlap(a, b):
    def expand(c):
        if c & (CONTEXTS["global"] | CONTEXTS["dev"]):
            # read over the menus too (SDragonUIRoot::OnPreviewKeyDown): DragonBindingsCore.cpp
            c |= CONTEXTS["air"] | CONTEXTS["ground"] | CONTEXTS["menu"]
        return c & (CONTEXTS["air"] | CONTEXTS["ground"] | CONTEXTS["menu"])
    return (expand(a) & expand(b)) != 0


def no_duplicate_members(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise ValueError("member '%s' appears twice in one object" % k)
        seen[k] = v
    return seen


def load_json_strict(text, what, rep):
    def bad_constant(name):
        raise ValueError("%s is not JSON" % name)
    try:
        return json.loads(text, object_pairs_hook=no_duplicate_members, parse_constant=bad_constant)
    except ValueError as e:
        rep.error("%s: %s" % (what, e))
        return None


def is_str_list(v):
    return isinstance(v, list) and all(isinstance(x, str) and x for x in v)


def check_schema(data, rep):
    """ParseDefaults' rules. Returns the actions that parsed (dicts with defaults filled)."""
    if not isinstance(data, dict):
        rep.error("bindings.json: the top level must be an object")
        return [], []
    for k in data:
        if k not in ("format", "_note", "actions", "axes"):
            rep.error("bindings.json: unknown member '%s'" % k)
    fmt = data.get("format")
    if not isinstance(fmt, (int, float)) or isinstance(fmt, bool) or round(fmt) != 1:
        rep.error("format: must be 1")
    actions = data.get("actions")
    if not isinstance(actions, list):
        rep.error("actions: must be an array")
        actions = []
    out, ids = [], set()
    for i, a in enumerate(actions):
        where = "actions[%d]" % i
        if not isinstance(a, dict):
            rep.error(where + ": must be an object")
            continue
        for k in a:
            if k not in ACTION_MEMBERS:
                rep.error("%s: unknown member '%s'" % (where, k))
        aid = a.get("id")
        if not isinstance(aid, str) or not aid:
            rep.error(where + ".id: must be a non-empty string")
            continue
        if aid in ids:
            rep.error("%s.id: '%s' appears twice" % (where, aid))
        ids.add(aid)
        if not isinstance(a.get("label"), str) or not a.get("label"):
            rep.error(where + ".label: must be a non-empty string")
        if a.get("group") not in GROUPS:
            rep.error("%s.group: unknown '%s'" % (where, a.get("group")))
        ctx = a.get("contexts")
        bits = 0
        if not is_str_list(ctx) or not ctx:
            rep.error(where + ".contexts: must be a non-empty array of strings")
        else:
            for c in ctx:
                if c not in CONTEXTS:
                    rep.error("%s.contexts: unknown '%s'" % (where, c))
                else:
                    bits |= CONTEXTS[c]
        for lst in ("kbm", "pad", "shares"):
            if lst in a and not is_str_list(a[lst]):
                rep.error("%s.%s: must be an array of non-empty strings" % (where, lst))
        for flag in ("rebind", "protected", "hold"):
            if flag in a and not isinstance(a[flag], bool):
                rep.error("%s.%s: must be true or false" % (where, flag))
        out.append({
            "id": aid, "label": a.get("label", ""), "group": a.get("group", ""), "contexts": bits,
            "kbm": list(a.get("kbm", [])) if is_str_list(a.get("kbm", [])) else [],
            "pad": list(a.get("pad", [])) if is_str_list(a.get("pad", [])) else [],
            "shares": list(a.get("shares", [])) if is_str_list(a.get("shares", [])) else [],
            "rebind": a.get("rebind", True) is True, "protected": a.get("protected", False) is True,
            "hold": a.get("hold", False) is True,
        })
    axes_out, axis_ids = [], set()
    axes = data.get("axes", [])
    if not isinstance(axes, list):
        rep.error("axes: must be an array")
        axes = []
    for i, x in enumerate(axes):
        where = "axes[%d]" % i
        if not isinstance(x, dict):
            rep.error(where + ": must be an object")
            continue
        for k in x:
            if k not in ("id", "key", "_note"):
                rep.error("%s: unknown member '%s'" % (where, k))
        if not isinstance(x.get("id"), str) or not x.get("id") or not isinstance(x.get("key"), str) or not x.get("key"):
            rep.error(where + ": needs a non-empty 'id' and 'key'")
            continue
        if x["id"] in axis_ids:
            rep.error("%s.id: '%s' appears twice" % (where, x["id"]))
        axis_ids.add(x["id"])
        axes_out.append(x)
    return out, axes_out


def enum_actions(rep):
    """EDragonAction's names in order, from Public/UI/DragonInput.h."""
    try:
        text = open(INPUT_H, encoding="utf-8").read()
    except OSError:
        rep.warn("DragonInput.h not found: enum check SKIPPED")
        return None
    m = re.search(r"enum class EDragonAction\s*:\s*uint8\s*\{(.*?)\n\s*Count", text, re.S)
    if not m:
        rep.error("DragonInput.h: EDragonAction not found")
        return None
    body = re.sub(r"//[^\n]*", "", m.group(1))
    return [n.strip() for n in body.split(",") if n.strip()]


def check_actions(actions, axes, rep):
    by_id = {a["id"]: a for a in actions}

    names = enum_actions(rep)
    if names is not None:
        for n in names:
            if n not in by_id:
                rep.error("EDragonAction::%s has no entry in bindings.json" % n)
        for a in actions:
            if a["id"] not in names:
                rep.error("'%s' is not an EDragonAction (the game would ignore it)" % a["id"])
        listed = [a["id"] for a in actions if a["id"] in names]
        expected = [n for n in names if n in by_id]
        if listed != expected:
            rep.error("actions are not in EDragonAction order (the Controls page order)")

    for axis in AXES:
        if not any(x["id"] == axis for x in axes):
            rep.error("axis '%s' is missing" % axis)
    for x in axes:
        if x["key"] not in PAD_AXES:
            rep.error("axis %s: '%s' is not a pad stick or trigger axis" % (x["id"], x["key"]))

    for a in actions:
        for lst, pad_list in (("kbm", False), ("pad", True)):
            seen = set()
            for k in a[lst]:
                dev = device_of(k)
                if pad_list and dev != "pad":
                    rep.error("%s: '%s' is not a pad key but is in \"pad\"" % (a["id"], k))
                elif not pad_list and dev == "pad":
                    rep.error("%s: '%s' is a pad key but is in \"kbm\"" % (a["id"], k))
                known = PAD_KEYS if dev == "pad" else MOUSE_KEYS if dev == "mouse" else KEYBOARD_KEYS
                if k not in known:
                    rep.error("%s: '%s' is not a UE key name" % (a["id"], k))
                if k in seen:
                    rep.error("%s: %s has '%s' twice" % (a["id"], lst, k))
                seen.add(k)
        for s in a["shares"]:
            if s == a["id"]:
                rep.error("%s: shares with itself" % a["id"])
            elif s not in by_id:
                rep.error("%s: shares names unknown action '%s'" % (a["id"], s))
        if a["protected"] and not a["kbm"] and not a["pad"]:
            rep.error("%s: protected but bound to nothing" % a["id"])

    for pid in PROTECTED:
        a = by_id.get(pid)
        if not a:
            continue
        if not a["protected"]:
            rep.error("%s must be protected (it must never be left unbound)" % pid)
        if not a["kbm"] or not a["pad"]:
            rep.error("%s must have a keyboard key and a pad button" % pid)

    conflicts = 0
    for i, a in enumerate(actions):
        for b in actions[i + 1:]:
            if not contexts_overlap(a["contexts"], b["contexts"]):
                continue
            if b["id"] in a["shares"] or a["id"] in b["shares"]:
                continue
            for k in a["kbm"] + a["pad"]:
                if k in b["kbm"] or k in b["pad"]:
                    conflicts += 1
                    rep.error("conflict: %s and %s both use %s" % (a["id"], b["id"], k))
    return by_id, conflicts


def keys_for(a, devices):
    out = []
    for k in a["kbm"]:
        bit = MOUSE if device_of(k) == "mouse" else KB
        if devices & bit:
            out.append(k)
    if devices & PAD:
        out.extend(a["pad"])
    return out


def check_parity(by_id, rep):
    for where, aid, devices, keys in PARITY:
        a = by_id.get(aid)
        if not a:
            rep.error("parity: no action %s (%s)" % (aid, where))
            continue
        got = sorted(keys_for(a, devices))
        if got != sorted(keys):
            rep.error("parity: %s (%s): table %s, old code %s" % (where, aid, ",".join(got), ",".join(sorted(keys))))
    for aid in ("Faster", "Slower", "TurnLeft", "TurnRight", "Climb", "Sink", "Sprint", "Land", "Aim"):
        a = by_id.get(aid)
        if a and a["pad"]:
            rep.error("parity: %s has pad buttons; the old code read none (the pad uses the sticks and triggers)" % aid)

    # While DragonPawn.cpp still has the literal lists, read them: this proves the table above.
    try:
        pawn = open(PAWN_CPP, encoding="utf-8").read()
    except OSError:
        return "SKIPPED (no DragonPawn.cpp)"
    if "AnyDown({" not in pawn:
        return "source lists gone (FDragonActions in place); the copied table stands"
    by_where = {row[0]: row for row in PARITY}
    found = 0
    for pattern, where in PAWN_LISTS:
        m = re.search(pattern, pawn)
        if not m:
            rep.warn("parity: could not find the old '%s' list in DragonPawn.cpp" % where)
            continue
        found += 1
        src = sorted(k.strip().replace("EKeys::", "") for k in m.group(1).split(",") if k.strip())
        want = sorted(by_where[where][3])
        if src != want:
            rep.error("parity: DragonPawn.cpp '%s' reads %s, the parity table says %s" % (where, ",".join(src), ",".join(want)))
    for letter, aid in (("W", "Faster"), ("S", "Slower"), ("A", "TurnLeft"), ("D", "TurnRight")):
        if "AnyDown({ EKeys::%s })" % letter not in pawn:
            rep.warn("parity: DragonPawn.cpp no longer reads %s alone (%s)" % (letter, aid))
    return "%d source lists compared" % found


def check_strings(actions, rep):
    try:
        with open(STRINGS_CSV, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    except OSError:
        rep.error("%s is missing" % os.path.relpath(STRINGS_CSV, ROOT))
        return
    if not rows or "id" not in rows[0] or "text" not in rows[0]:
        rep.error("input.csv: needs the columns id,text,notes")
        return
    ids = {}
    for r in rows:
        key = (r.get("id") or "").strip()
        if not key:
            continue
        if key in ids:
            rep.error("input.csv: '%s' appears twice" % key)
        ids[key] = r.get("text") or ""
        if not (key.startswith("ui.act.") or key.startswith("ui.key.") or key.startswith("ui.group.")):
            rep.error("input.csv: '%s' is outside the input package's prefixes (ui.act., ui.key., ui.group.)" % key)
        if not ids[key].strip():
            rep.error("input.csv: '%s' has no text" % key)
        for col in ("text", "notes"):
            if re.search(r"plasma", r.get(col) or "", re.I):
                rep.error("input.csv: '%s' says plasma (STORY_BIBLE 11.1: Fire is 'Spark', Burst 'Flat out')" % key)
    used_keys = set()
    for a in actions:
        label = a["label"]
        want = "@ui.act." + a["id"].lower()
        if label != want:
            rep.error("%s: label '%s', expected '%s'" % (a["id"], label, want))
        elif label[1:] not in ids:
            rep.error("%s: label %s is not in input.csv" % (a["id"], label))
        used_keys.update(a["kbm"])
        used_keys.update(a["pad"])
    for g in GROUPS:
        if "ui.group." + g not in ids:
            rep.error("input.csv: no ui.group.%s (the Controls page header)" % g)
    for k in sorted(used_keys):
        if "ui.key." + k.lower() not in ids:
            rep.error("input.csv: no ui.key.%s (the keycap label for %s)" % (k.lower(), k))


def builtin_block(cpp_text):
    """(start, end) offsets of the raw literal's content in DragonInput.cpp, or None."""
    b = cpp_text.find(BUILTIN_BEGIN)
    e = cpp_text.find(BUILTIN_END)
    if b < 0 or e < 0 or e < b:
        return None
    o = cpp_text.find(RAW_OPEN, b, e)
    c = cpp_text.find(RAW_CLOSE, b, e)
    if o < 0 or c < 0 or c < o:
        return None
    return o + len(RAW_OPEN), c


def builtin(file_text, write, rep):
    try:
        cpp = open(INPUT_CPP, encoding="utf-8").read()
    except OSError:
        rep.error("%s is missing (--check-builtin)" % os.path.relpath(INPUT_CPP, ROOT))
        return
    span = builtin_block(cpp)
    if span is None:
        rep.error("DragonInput.cpp: no %s ... %s block with an R\"DFJSON(...)DFJSON\" literal" % (BUILTIN_BEGIN, BUILTIN_END))
        return
    # The literal starts with a newline after R"DFJSON( so the JSON lines up in the source.
    want = "\n" + file_text
    if RAW_CLOSE in file_text:
        rep.error("bindings.json contains %s: it cannot be embedded" % RAW_CLOSE)
        return
    if len(want.encode("utf-8")) > MSVC_LITERAL_LIMIT:
        rep.error("bindings.json is %d bytes: over the %d a single C++ string literal may hold on MSVC" % (len(want.encode("utf-8")), MSVC_LITERAL_LIMIT))
    if write:
        if cpp[span[0]:span[1]] != want:
            cpp = cpp[:span[0]] + want + cpp[span[1]:]
            with open(INPUT_CPP, "w", encoding="utf-8", newline="\n") as f:
                f.write(cpp)
            print("wrote the built-in table into %s" % os.path.relpath(INPUT_CPP, ROOT))
        span = builtin_block(cpp)
    got = cpp[span[0]:span[1]]
    if got != want:
        if got.strip() and json.loads(got) == json.loads(file_text):
            rep.error("built-in table: same data as bindings.json but not byte-identical (run --write-builtin)")
        else:
            rep.error("built-in table in DragonInput.cpp differs from bindings.json (run --write-builtin)")


def main():
    ap = argparse.ArgumentParser(description="Check Data/Input/bindings.json (IMPL_M1C 2.7, 5.2).")
    ap.add_argument("--file", default=BINDINGS, help="bindings file (default Data/Input/bindings.json)")
    ap.add_argument("--check-builtin", action="store_true", help="compare the copy compiled into DragonInput.cpp")
    ap.add_argument("--write-builtin", action="store_true", help="rewrite the copy in DragonInput.cpp from the file")
    ap.add_argument("--quiet", action="store_true", help="errors only")
    args = ap.parse_args()
    rep = Report(args.quiet)

    try:
        with open(args.file, encoding="utf-8", newline="") as f:
            text = f.read()
    except OSError as e:
        print("ERROR: %s" % e)
        return 1
    if text.startswith("﻿"):
        rep.error("bindings.json starts with a BOM (write plain UTF-8)")
    data = load_json_strict(text, "bindings.json", rep)
    if data is None:
        print("validate_bindings: %d error(s)" % rep.errors)
        return 1
    actions, axes = check_schema(data, rep)
    by_id, conflicts = check_actions(actions, axes, rep)
    parity_note = check_parity(by_id, rep)
    check_strings(actions, rep)
    if args.check_builtin or args.write_builtin:
        builtin(text, args.write_builtin, rep)

    if not args.quiet:
        print("parity: %s" % parity_note)
    if rep.errors:
        print("validate_bindings: %d error(s), %d warning(s)" % (rep.errors, rep.warnings))
        return 1
    print("validate_bindings: OK (%d actions, %d axes, %d conflicts, %d warning(s)%s)" % (
        len(actions), len(axes), conflicts, rep.warnings, ", built-in identical" if (args.check_builtin or args.write_builtin) else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
