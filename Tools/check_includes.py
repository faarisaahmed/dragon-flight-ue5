#!/usr/bin/env python3
"""Tools/check_includes.py - catch the include mistakes a blind UE compile would hit (IMPL_M1AB §9.2).

    python3 Tools/check_includes.py [paths...]      (default: Source/)

The dev Mac cannot compile the UE side, unity builds are off, and the mini is a slow round trip,
so a missing include is the most likely blind-compile failure. Checks:

  1. symbols   a table of engine symbol -> acceptable headers (and every project type -> its own
               header, for .cpp files). A symbol counts as covered if the file includes a listed
               header, or includes a project header that does (one level, project headers only).
               In a header, a forward declaration ("class UWorld;") also covers a type.
  2. generated every header with UCLASS/USTRUCT/UENUM includes "<Name>.generated.h", last, and the
               name matches the file
  3. own first every .cpp under Private/ includes its own header first, when one exists
  4. core      Public/Core and Private/Core stay UE-free: no UE include, no non-Core Dragon*.h, no
               throw/try/catch, no std::sto*, no dynamic_cast/typeid, no identifier a UE macro eats
               (PI, check, verify, ensure, TEXT, IN, OUT, OPTIONAL, DELTA, SMALL_NUMBER, ...)
  5. using     no "using namespace DragonCore" outside Private/Core and Tests/

Prints "path:line: message" for each finding and ends with "check_includes: clean" or a count;
exit status 1 on findings. Python 3 standard library only.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- 1. engine symbols -> headers that provide them -----------------------------------------
# Each entry: (regex on comment- and string-free code, display name, acceptable headers). A header
# is matched by path suffix, so "Engine/World.h" accepts "Runtime/Engine/Classes/Engine/World.h".
# Keep it to symbols whose header is certain: a false positive here trains people to ignore it.
SYMBOLS = [
    (r"\bTActorIterator\b", "TActorIterator", ["EngineUtils.h"]),
    (r"\bTActorRange\b", "TActorRange", ["EngineUtils.h"]),
    (r"\bUGameplayStatics\b", "UGameplayStatics", ["Kismet/GameplayStatics.h"]),
    (r"\bUKismetMathLibrary\b", "UKismetMathLibrary", ["Kismet/KismetMathLibrary.h"]),
    (r"\bFJsonObject\b", "FJsonObject", ["Dom/JsonObject.h"]),
    (r"\bFJsonValue(?:Number|String|Boolean|Array|Object|Null)?\b", "FJsonValue", ["Dom/JsonValue.h", "Dom/JsonObject.h"]),
    (r"\bFJsonSerializer\b", "FJsonSerializer", ["Serialization/JsonSerializer.h"]),
    (r"\bTJsonReaderFactory\b", "TJsonReaderFactory", ["Serialization/JsonReader.h", "Serialization/JsonSerializer.h"]),
    (r"\bTJsonWriterFactory\b", "TJsonWriterFactory", ["Serialization/JsonWriter.h", "Serialization/JsonSerializer.h"]),
    (r"\bFFileHelper\b", "FFileHelper", ["Misc/FileHelper.h"]),
    (r"\bFPaths\b", "FPaths", ["Misc/Paths.h"]),
    (r"\bIFileManager\b", "IFileManager", ["HAL/FileManager.h"]),
    (r"\bFPlatformFileManager\b", "FPlatformFileManager", ["HAL/PlatformFileManager.h"]),
    (r"\bFCommandLine\b", "FCommandLine", ["Misc/CommandLine.h"]),
    # FParse::Param on the process command line is caught by FCommandLine above; on a commandlet's own
    # Params string it needs only Misc/Parse.h.
    (r"\bFParse\s*::\s*Param\b", "FParse::Param", ["Misc/CommandLine.h", "Misc/Parse.h"]),
    (r"\bUCanvas\b", "UCanvas", ["Engine/Canvas.h"]),
    (r"\bAPlayerController\b", "APlayerController", ["GameFramework/PlayerController.h"]),
    (r"\bUGameInstance\b", "UGameInstance", ["Engine/GameInstance.h"]),
    (r"\bGEngine\b", "GEngine", ["Engine/Engine.h"]),
    (r"\bUWorld\b", "UWorld", ["Engine/World.h"]),
    (r"\bIConsoleManager\b", "IConsoleManager", ["HAL/IConsoleManager.h"]),
    (r"\bFAutoConsole(?:Command|CommandWithWorld|CommandWithWorldAndArgs|CommandWithArgsAndOutputDevice|CommandWithWorldArgsAndOutputDevice|Variable|VariableRef)\b", "FAutoConsoleCommand*", ["HAL/IConsoleManager.h"]),
    (r"\bTAutoConsoleVariable\b", "TAutoConsoleVariable", ["HAL/IConsoleManager.h"]),
    (r"\bUSaveGame\b", "USaveGame", ["GameFramework/SaveGame.h"]),
    (r"\bACameraActor\b", "ACameraActor", ["Camera/CameraActor.h"]),
    (r"\bUCameraComponent\b", "UCameraComponent", ["Camera/CameraComponent.h"]),
    (r"\bUSoundWaveProcedural\b", "USoundWaveProcedural", ["Sound/SoundWaveProcedural.h"]),
    (r"\bUAudioComponent\b", "UAudioComponent", ["Components/AudioComponent.h"]),
    (r"\bIMPLEMENT_SIMPLE_AUTOMATION_TEST\b", "IMPLEMENT_SIMPLE_AUTOMATION_TEST", ["Misc/AutomationTest.h"]),
    (r"\bIMPLEMENT_COMPLEX_AUTOMATION_TEST\b", "IMPLEMENT_COMPLEX_AUTOMATION_TEST", ["Misc/AutomationTest.h"]),
    (r"\bFFunctionLatentCommand\b", "FFunctionLatentCommand", ["Misc/AutomationTest.h"]),
    (r"\bADD_LATENT_AUTOMATION_COMMAND\b", "ADD_LATENT_AUTOMATION_COMMAND", ["Misc/AutomationTest.h"]),
    (r"\bFTickableGameObject\b", "FTickableGameObject", ["Tickable.h"]),
    # M1C Slate interface (IMPL_M1C §10 L)
    (r"\bFSlateApplication\b", "FSlateApplication", ["Framework/Application/SlateApplication.h"]),
    (r"\bFSlateDrawElement\b", "FSlateDrawElement", ["Rendering/DrawElements.h"]),
    (r"\bFWidgetRenderer\b", "FWidgetRenderer", ["Slate/WidgetRenderer.h"]),
    (r"\bGetMoviePlayer\b", "GetMoviePlayer", ["MoviePlayer.h"]),
    (r"\bUTextureRenderTarget2D\b", "UTextureRenderTarget2D", ["Engine/TextureRenderTarget2D.h"]),
    (r"\bFImageUtils\b", "FImageUtils", ["ImageUtils.h"]),
    (r"\bUTickableWorldSubsystem\b", "UTickableWorldSubsystem", ["Subsystems/WorldSubsystem.h"]),
    (r"\bUWorldSubsystem\b", "UWorldSubsystem", ["Subsystems/WorldSubsystem.h"]),
    (r"\bUGameInstanceSubsystem\b", "UGameInstanceSubsystem", ["Subsystems/GameInstanceSubsystem.h"]),
    (r"(?<![\w:.>])Async\s*\(", "Async(", ["Async/Async.h"]),
    (r"(?<![\w:.>])AsyncTask\s*\(", "AsyncTask(", ["Async/Async.h"]),
    (r"\bFPlatformTime\b", "FPlatformTime", ["HAL/PlatformTime.h"]),
    (r"\bFImageUtils\b", "FImageUtils", ["ImageUtils.h"]),
    (r"\bIImageWrapperModule\b", "IImageWrapperModule", ["IImageWrapperModule.h"]),
    (r"\bFScreenshotRequest\b", "FScreenshotRequest", ["UnrealClient.h"]),
    (r"\bFApp\b", "FApp", ["Misc/App.h"]),
    (r"\bFCoreDelegates\b", "FCoreDelegates", ["Misc/CoreDelegates.h"]),
    (r"\bFMemoryWriter\b", "FMemoryWriter", ["Serialization/MemoryWriter.h"]),
    (r"\bFMemoryReader\b", "FMemoryReader", ["Serialization/MemoryReader.h"]),
    (r"\bFBufferArchive\b", "FBufferArchive", ["Serialization/BufferArchive.h"]),
    (r"\bFObjectAndNameAsStringProxyArchive\b", "FObjectAndNameAsStringProxyArchive", ["Serialization/ObjectAndNameAsStringProxyArchive.h"]),
    (r"\bUStaticMeshComponent\b", "UStaticMeshComponent", ["Components/StaticMeshComponent.h"]),
    (r"\bUProceduralMeshComponent\b", "UProceduralMeshComponent", ["ProceduralMeshComponent.h"]),
    (r"\bUPointLightComponent\b", "UPointLightComponent", ["Components/PointLightComponent.h"]),
    (r"\bUInstancedStaticMeshComponent\b", "UInstancedStaticMeshComponent", ["Components/InstancedStaticMeshComponent.h"]),
    (r"\bUHierarchicalInstancedStaticMeshComponent\b", "UHierarchicalInstancedStaticMeshComponent", ["Components/HierarchicalInstancedStaticMeshComponent.h"]),
    (r"\bUSkeletalMeshComponent\b", "USkeletalMeshComponent", ["Components/SkeletalMeshComponent.h"]),
    (r"\bUMaterialInstanceDynamic\b", "UMaterialInstanceDynamic", ["Materials/MaterialInstanceDynamic.h"]),
    (r"\bDrawDebug(?:Line|Sphere|Box|Point|String|DirectionalArrow|Capsule|Circle|CoordinateSystem)\s*\(", "DrawDebug*", ["DrawDebugHelpers.h"]),
]

# Types whose use in a header is fine with only a forward declaration (pointer / reference members).
FORWARD_DECLARABLE = re.compile(r"^[UAF][A-Z]\w*$")

# --- 4. Core purity --------------------------------------------------------------------------
# Identifiers a UE macro eats (IMPL §2 rule 3); any UE_* and MAX_int32-style name as well.
MACRO_IDENTIFIERS = {"PI", "check", "verify", "ensure", "TEXT", "IN", "OUT", "OPTIONAL", "DELTA",
                     "SMALL_NUMBER", "KINDA_SMALL_NUMBER", "BIG_NUMBER", "MAX_FLT", "checkf", "checkSlow",
                     "verifyf", "ensureMsgf", "ensureAlways"}
MACRO_PATTERNS = [re.compile(r"^UE_\w+$"), re.compile(r"^(?:MAX|MIN)_(?:u?int(?:8|16|32|64)|flt|dbl|FLT|DBL|uint|int)$")]
STD_HEADERS = set("""
algorithm any array atomic bitset cassert cctype cerrno cfloat charconv chrono cinttypes climits clocale
cmath codecvt complex condition_variable csetjmp csignal cstdarg cstddef cstdint cstdio cstdlib cstring
ctime cuchar cwchar cwctype deque exception execution filesystem forward_list fstream functional future
initializer_list iomanip ios iosfwd iostream istream iterator limits list locale map memory memory_resource
mutex new numeric optional ostream queue random ratio regex scoped_allocator set shared_mutex sstream stack
stdexcept streambuf string string_view system_error thread tuple type_traits typeindex typeinfo
unordered_map unordered_set utility valarray variant vector
assert.h ctype.h errno.h float.h inttypes.h limits.h locale.h math.h setjmp.h signal.h stdarg.h stddef.h
stdint.h stdio.h stdlib.h string.h time.h wchar.h wctype.h
""".split())


# --- source text helpers ---------------------------------------------------------------------

def strip_comments(text, keep_strings=True):
    """Comments (and, without keep_strings, string/char literals) blanked; newlines kept."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif c == "/" and nxt == "*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(ch if ch == "\n" else " " for ch in text[i:j]))
            i = j
        elif c == "R" and nxt == '"' and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            m = re.match(r'R"([^()\\ ]{0,16})\(', text[i:])
            if not m:
                out.append(c)
                i += 1
                continue
            end = text.find(")" + m.group(1) + '"', i)
            end = n if end < 0 else end + len(m.group(1)) + 2
            seg = text[i:end]
            out.append(seg if keep_strings else "".join(ch if ch == "\n" else " " for ch in seg))
            i = end
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            seg = text[i:j]
            out.append(seg if keep_strings else c + " " * max(0, len(seg) - 2) + (c if len(seg) > 1 else ""))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def drop_if0(text):
    """Blanks '#if 0 ... #endif' blocks (keeping newlines)."""
    lines = text.split("\n")
    depth = 0
    for k, ln in enumerate(lines):
        s = ln.strip()
        if depth:
            if re.match(r"#\s*(if|ifdef|ifndef)\b", s):
                depth += 1
            elif re.match(r"#\s*endif\b", s):
                depth -= 1
            elif depth == 1 and re.match(r"#\s*(else|elif)\b", s):
                depth = 0
            lines[k] = ""
        elif re.match(r"#\s*if\s+0\b", s):
            depth = 1
            lines[k] = ""
    return "\n".join(lines)


INCLUDE_RE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*([<"])([^>"]+)[>"]', re.M)


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


class Source:
    def __init__(self, path):
        self.path = path
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            self.raw = f.read()
        self.nocomment = drop_if0(strip_comments(self.raw, keep_strings=True))
        self.code = drop_if0(strip_comments(self.raw, keep_strings=False))
        self.includes = [(m.group(2).strip(), m.group(1) == "<", line_of(self.nocomment, m.start()))
                         for m in INCLUDE_RE.finditer(self.nocomment)]
        self.forward = set(re.findall(r"^\s*(?:class|struct)\s+(?:\w+_API\s+)?(\w+)\s*;", self.code, re.M))


# --- project index ---------------------------------------------------------------------------

class Project:
    """Every .h under the scanned module roots, by include spelling, with what each declares."""

    def __init__(self, roots):
        self.headers = {}          # include spelling ("DragonSky.h", "Core/DragonJson.h") -> path
        self.by_base = {}          # basename -> [paths]
        self.types = {}            # project type name -> header path
        self.core_types = {}       # DragonCore::Name -> header path
        self._cache = {}
        for root in roots:
            for dirpath, _, files in os.walk(root):
                for fn in files:
                    if not fn.endswith(".h"):
                        continue
                    p = os.path.join(dirpath, fn)
                    self.by_base.setdefault(fn, []).append(p)
                    for anchor in ("Public", "Private", "Classes"):
                        parts = p.split(os.sep)
                        if anchor in parts:
                            spelled = "/".join(parts[len(parts) - 1 - parts[::-1].index(anchor) + 1:])
                            self.headers.setdefault(spelled, p)
                    self.headers.setdefault(fn, p)
        for spelled, p in list(self.headers.items()):
            src = self.source(p)
            is_core = "/Core/" in p.replace(os.sep, "/")
            for m in re.finditer(r"^\s*(?:UCLASS\([^)]*\)\s*|USTRUCT\([^)]*\)\s*)?(?:class|struct)\s+(?:\w+_API\s+)?([AUF]Dragon\w*|Dragon\w+)\b(?!\s*;)", src.code, re.M):
                self.types.setdefault(m.group(1), p)
            if is_core:
                for m in re.finditer(r"^\s*(?:class|struct|enum class|using)\s+(\w+)\b(?!\s*;)", src.code, re.M):
                    self.core_types.setdefault(m.group(1), p)

    def source(self, path):
        if path not in self._cache:
            self._cache[path] = Source(path)
        return self._cache[path]

    def resolve(self, spelled, from_path):
        """The project header an include names, or None for engine/std headers."""
        local = os.path.normpath(os.path.join(os.path.dirname(from_path), spelled))
        if os.path.isfile(local):
            return local
        return self.headers.get(spelled)


def header_matches(spelled, wanted):
    spelled = spelled.replace("\\", "/")
    return spelled == wanted or spelled.endswith("/" + wanted)


def covered(src, project, headers):
    """True if src includes one of headers, directly or through one project header."""
    for spelled, _, _ in src.includes:
        if any(header_matches(spelled, h) for h in headers):
            return True
    for spelled, angle, _ in src.includes:
        if angle:
            continue
        p = project.resolve(spelled, src.path)
        if p is None:
            continue
        inner = project.source(p)
        for s2, _, _ in inner.includes:
            if any(header_matches(s2, h) for h in headers):
                return True
    return False


def includes_path(src, project, target):
    """True if src includes the project header at target, directly or one level down."""
    target = os.path.normpath(target)
    if os.path.normpath(src.path) == target:
        return True
    for spelled, angle, _ in src.includes:
        p = project.resolve(spelled, src.path)
        if p is None:
            continue
        if os.path.normpath(p) == target:
            return True
        for s2, _, _ in project.source(p).includes:
            p2 = project.resolve(s2, p)
            if p2 is not None and os.path.normpath(p2) == target:
                return True
    return False


# --- the checks ------------------------------------------------------------------------------

def norm(path):
    return path.replace(os.sep, "/")


def in_core(path):
    p = norm(path)
    return "/Public/Core/" in p or "/Private/Core/" in p


def in_tests(path):
    p = norm(os.path.relpath(path, ROOT))
    return p.startswith("Tests/") or "/Tests/" in p


POINTER_WRAPPERS = r"(?:TObjectPtr|TWeakObjectPtr|TSharedPtr|TSharedRef|TWeakPtr|TSubclassOf|TSoftObjectPtr|TSoftClassPtr|TScriptInterface)"


def only_by_pointer(code, name):
    """
    True when every use of the type in a header needs no definition: 'X*', 'X&', 'class X ...'
    (an elaborated name declares it), or inside a pointer wrapper ('TObjectPtr<X>', 'TSharedPtr<X>').
    """
    uses = list(re.finditer(r"\b%s\b" % re.escape(name), code))
    if not uses:
        return False
    for m in uses:
        before = code[max(0, m.start() - 64):m.start()]
        after = code[m.end():m.end() + 8]
        if re.search(r"\b(?:class|struct)\s+$", before):
            continue
        if re.match(r"\s*[*&]", after):
            continue
        if re.search(POINTER_WRAPPERS + r"\s*<\s*(?:const\s+)?$", before) and re.match(r"\s*>", after):
            continue
        return False
    return True


def own_header(path, project):
    """The header a Private/ .cpp implements, or None."""
    p = norm(path)
    if "/Private/" not in p:
        return None
    stem = os.path.splitext(os.path.basename(path))[0]
    sub = p.split("/Private/", 1)[1]
    subdir = os.path.dirname(sub)
    module = p.split("/Private/", 1)[0]
    for cand in ([module + "/Public/" + (subdir + "/" if subdir else "") + stem + ".h",
                  module + "/Private/" + (subdir + "/" if subdir else "") + stem + ".h",
                  module + "/Classes/" + (subdir + "/" if subdir else "") + stem + ".h"]):
        if os.path.isfile(cand):
            return cand
    return None


def check_file(path, project, findings):
    src = project.source(path)
    rel = os.path.relpath(path, ROOT) if os.path.abspath(path).startswith(ROOT + os.sep) else path
    is_header = path.endswith(".h")
    core = in_core(path)

    def add(line, msg):
        findings.append("%s:%d: %s" % (rel, line, msg))

    # 1. engine symbols (Core files have their own, stricter rule below)
    if not core:
        for rx, name, headers in SYMBOLS:
            m = re.search(rx, src.code)
            if not m:
                continue
            if covered(src, project, headers):
                continue
            bare = name.rstrip("(")
            if is_header and FORWARD_DECLARABLE.match(bare) and (bare in src.forward or only_by_pointer(src.code, bare)):
                continue
            add(line_of(src.code, m.start()), "uses %s but does not include %s" % (name, " or ".join(headers)))
        # project types used in a .cpp need their header (a header may forward-declare them)
        if not is_header:
            seen = set()
            for m in re.finditer(r"\b([AUF]Dragon\w+)\b", src.code):
                t = m.group(1)
                if t in seen or t not in project.types:
                    continue
                seen.add(t)
                h = project.types[t]
                if not includes_path(src, project, h):
                    add(line_of(src.code, m.start()), "uses %s but does not include %s" % (t, os.path.basename(h)))
            for m in re.finditer(r"\bDragonCore\s*::\s*(\w+)", src.code):
                t = m.group(1)
                if t in seen or t not in project.core_types:
                    continue
                seen.add(t)
                h = project.core_types[t]
                if not includes_path(src, project, h):
                    add(line_of(src.code, m.start()), "uses DragonCore::%s but does not include Core/%s" % (t, os.path.basename(h)))

    # 2. generated.h last and matching
    if is_header:
        m = re.search(r"^\s*(UCLASS|USTRUCT|UENUM|UINTERFACE)\s*\(", src.code, re.M)
        if m:
            stem = os.path.splitext(os.path.basename(path))[0]
            gens = [(s, ln) for s, _, ln in src.includes if s.endswith(".generated.h")]
            if not gens:
                add(line_of(src.code, m.start()), "has %s but does not include \"%s.generated.h\"" % (m.group(1), stem))
            else:
                for s, ln in gens:
                    if os.path.basename(s) != stem + ".generated.h":
                        add(ln, "includes \"%s\" but the file is %s.h (must be \"%s.generated.h\")" % (s, stem, stem))
                last = src.includes[-1]
                if not last[0].endswith(".generated.h"):
                    add(last[2], "\"%s\" comes after the .generated.h include (it must be last)" % last[0])

    # 3. own header first
    if not is_header and path.endswith(".cpp"):
        own = own_header(path, project)
        if own and src.includes:
            first = project.resolve(src.includes[0][0], path)
            if first is None or os.path.normpath(first) != os.path.normpath(own):
                add(src.includes[0][2], "the first include must be its own header \"%s\"" % own_spelling(own))
        elif own and not src.includes:
            add(1, "does not include its own header \"%s\"" % own_spelling(own))

    # 4. Core purity
    if core:
        for spelled, angle, ln in src.includes:
            if angle:
                if spelled not in STD_HEADERS:
                    add(ln, "Core code may include only the standard library and Core/ headers (<%s>)" % spelled)
            elif not spelled.startswith("Core/"):
                if os.path.basename(spelled).startswith("Dragon"):
                    add(ln, "Core code may not include the UE-side header \"%s\" (only \"Core/...\")" % spelled)
                else:
                    add(ln, "Core code may include only the standard library and Core/ headers (\"%s\")" % spelled)
        for m in re.finditer(r"\b(throw|try|catch|dynamic_cast|typeid)\b", src.code):
            add(line_of(src.code, m.start()), "'%s' in Core (UE builds without exceptions and RTTI)" % m.group(1))
        for m in re.finditer(r"\bstd\s*::\s*(sto(?:i|l|ll|ul|ull|f|d|ld))\b", src.code):
            add(line_of(src.code, m.start()), "std::%s throws; use strtol/strtod" % m.group(1))
        for m in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)\b", src.code):
            ident = m.group(1)
            if ident in MACRO_IDENTIFIERS or any(p.match(ident) for p in MACRO_PATTERNS):
                add(line_of(src.code, m.start()), "identifier '%s' is a UE macro (IMPL §2 rule 3)" % ident)

    # 5. using namespace DragonCore
    if not (norm(path).find("/Private/Core/") >= 0 or in_tests(path)):
        for m in re.finditer(r"\busing\s+namespace\s+DragonCore\b", src.code):
            add(line_of(src.code, m.start()), "'using namespace DragonCore' outside Private/Core and Tests/ (Json, Vec3 collide with UE names)")


def own_spelling(path):
    p = norm(path)
    for anchor in ("/Public/", "/Private/", "/Classes/"):
        if anchor in p:
            return p.split(anchor, 1)[1]
    return os.path.basename(path)


def module_roots(paths):
    """The Source/<Module> directories that hold the scanned files (for the project header index)."""
    roots = set()
    for p in paths:
        ap = os.path.abspath(p)
        parts = ap.split(os.sep)
        if "Source" in parts:
            i = parts.index("Source")
            if len(parts) > i + 1 and os.path.isdir(os.sep.join(parts[:i + 2])):
                roots.add(os.sep.join(parts[:i + 2]))
            else:
                src = os.sep.join(parts[:i + 1])
                for d in os.listdir(src):
                    if os.path.isdir(os.path.join(src, d)):
                        roots.add(os.path.join(src, d))
    if not roots:
        src = os.path.join(ROOT, "Source")
        roots = {os.path.join(src, d) for d in os.listdir(src) if os.path.isdir(os.path.join(src, d))}
    return sorted(roots)


def main(argv):
    paths = argv[1:] or [os.path.join(ROOT, "Source")]
    files = []
    for p in paths:
        p = os.path.abspath(p)
        if os.path.isfile(p):
            files.append(p)
        elif os.path.isdir(p):
            for dirpath, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in ("build", "Intermediate", "Binaries"))
                files.extend(os.path.join(dirpath, n) for n in sorted(names) if n.endswith((".h", ".cpp")))
        else:
            print("check_includes: no such file or directory: %s" % p)
            return 2
    project = Project(module_roots(files or paths))
    findings = []
    for f in files:
        check_file(f, project, findings)
    for line in findings:
        print(line)
    if findings:
        print("check_includes: %d finding(s) in %d file(s)" % (len(findings), len({l.split(":", 1)[0] for l in findings})))
        return 1
    print("check_includes: clean (%d files)" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
