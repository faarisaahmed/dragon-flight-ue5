#!/bin/bash
# Tools/nightly.sh - the nightly loop, run ON the build mini itself (ROADMAP M1A; IMPL_M1AB §9.3):
#   pull -> build DragonFlightEditor -> automation tests DragonFlight.Save and DragonFlight.Story ->
#   AutoShot 40+41+42+43+44+scene_ (never the full gallery) -> Saved/nightly/<date>/summary.txt
#
#   Tools/nightly.sh              one night (launchd runs it from Tools/com.dragonflight.nightly.plist)
#   Tools/nightly.sh --no-pull    build what is already there (the mini is usually fed by Tools/mini.sh sync)
#   Tools/nightly.sh --dry-run    print what it would run, touch nothing but Saved/nightly
#
# The mini is low on disk, so the script keeps only the last 3 nights of its own output, of
# Saved/Screenshots/Auto and of Saved/Logs, and moves (not copies) tonight's shots into the night's
# folder. It takes the same ~/df_mini.lock as Tools/mini.sh, so it never runs over an agent's build.
# Installing the launchd agent is a human step (see the plist); this script installs nothing.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UE="${DF_UE:-/Users/Shared/Epic Games/UE_5.8}"
EDITOR="$UE/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
PROJECT="$ROOT/DragonFlight.uproject"
KEEP_NIGHTS=3
MIN_FREE_GB=${DF_NIGHTLY_MIN_FREE_GB:-12}     # below this the AutoShot step is skipped (the build still runs)
SHOTS="40+41+42+43+44+scene_"
NIGHT=$(date +%Y-%m-%d)
BASE="$ROOT/Saved/nightly"
OUT="$BASE/$NIGHT"
SUMMARY="$OUT/summary.txt"
PULL=1
DRY=0
for a in "$@"; do
  case "$a" in
    --no-pull) PULL=0 ;;
    --dry-run) DRY=1 ;;
    *) sed -n 2,13p "$0"; exit 2 ;;
  esac
done

mkdir -p "$OUT"
: > "$SUMMARY"
say() { echo "$*" | tee -a "$SUMMARY"; }
run() { if [ $DRY = 1 ]; then echo "[dry-run] $*" | cut -c1-240; return 0; fi; "$@"; }
free_gb() { df -g "$ROOT" | awk 'NR==2 {print $4}'; }
FAILED=0

say "nightly $NIGHT on $(hostname -s), started $(date +%H:%M:%S)"

# --- the lock shared with Tools/mini.sh (stale after 90 min, as there) ----------------------------
LOCK="$HOME/df_mini.lock"
if [ $DRY = 0 ]; then
  GOT=0
  for i in $(seq 1 1440); do                      # wait up to 2 h for an agent's run to finish
    if mkdir "$LOCK" 2>/dev/null; then GOT=1; break; fi
    if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +90 2>/dev/null)" ]; then rm -rf "$LOCK"; fi
    sleep 5
  done
  if [ $GOT = 0 ]; then say "SKIPPED: the mini stayed busy (lock held for 2 h)"; exit 1; fi
  trap 'rm -rf "$LOCK"' EXIT
fi

# --- prune first, so tonight has room ------------------------------------------------------------
prune() {
  # Night folders: keep the newest KEEP_NIGHTS (names sort by date).
  local nights; nights=$(ls -1d "$BASE"/20??-??-?? 2>/dev/null | sort)
  local n; n=$(printf '%s\n' "$nights" | grep -c . || true)
  if [ "$n" -gt $KEEP_NIGHTS ]; then
    printf '%s\n' "$nights" | head -n $((n - KEEP_NIGHTS)) | while read -r d; do run rm -rf "$d"; done
  fi
  # Engine output older than KEEP_NIGHTS days: screenshots (any tag) and logs.
  for d in "$ROOT/Saved/Screenshots/Auto" "$ROOT/Saved/Logs"; do
    [ -d "$d" ] && run find "$d" -type f -mtime +$KEEP_NIGHTS -delete
  done
  # launchd's own log only ever grows: cut it back past 1 MB.
  local L="$BASE/launchd.log"
  if [ $DRY = 0 ] && [ -f "$L" ] && [ "$(wc -c < "$L")" -gt 1048576 ]; then tail -c 262144 "$L" > "$L.tmp" && mv "$L.tmp" "$L"; fi
}
prune
say "disk: $(free_gb) GB free"

# --- pull ----------------------------------------------------------------------------------------
if [ $PULL = 1 ] && [ -d "$ROOT/.git" ]; then
  if run git -C "$ROOT" pull --ff-only -q > "$OUT/pull.log" 2>&1; then say "pull: ok"; else say "pull: FAILED (see pull.log); building what is there"; fi
elif [ $PULL = 1 ]; then
  say "pull: not a git checkout (fed by Tools/mini.sh sync); building what is there"
fi
[ -d "$ROOT/.git" ] && say "rev: $(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null) $(git -C "$ROOT" log -1 --format=%s 2>/dev/null | cut -c1-80)"

# --- build (as Tools/mini.sh build does) ---------------------------------------------------------
BUILD_LOG="$OUT/build.log"
T0=$(date +%s)
run "$UE/Engine/Build/BatchFiles/Mac/Build.sh" DragonFlightEditor Mac Development -Project="$PROJECT" > "$BUILD_LOG" 2>&1
BUILD_EXIT=$?
NERR=$(grep -E '(error)( [A-Z]+[0-9]+)?:' "$BUILD_LOG" 2>/dev/null | grep -vc '/Engine/' || true)
NWARN=$(grep -E '(warning)( [A-Z]+[0-9]+)?:' "$BUILD_LOG" 2>/dev/null | grep -vc '/Engine/' || true)
if [ $BUILD_EXIT = 0 ]; then
  say "build: ok in $(( $(date +%s) - T0 )) s ($NWARN warning(s) from our code)"
else
  say "build: FAILED exit=$BUILD_EXIT ($NERR error(s)); first ones:"
  grep -E '(error)( [A-Z]+[0-9]+)?:' "$BUILD_LOG" | grep -v '/Engine/' | sed "s#$ROOT/##" | sort -u | head -15 | tee -a "$SUMMARY"
  FAILED=1
fi

# --- game runs (as Tools/mini.sh game/test/shot do) ----------------------------------------------
game() {   # $1 = tag, rest = extra args; log -> $OUT/<tag>.log
  local TAG=$1; shift
  [ -x "$HOME/df_quiet.sh" ] && run "$HOME/df_quiet.sh" true
  run "$EDITOR" "$PROJECT" /Game/Maps/Archipelago -game -ResX=1600 -ResY=900 -Windowed -unattended -nosplash -stdout "$@" > "$OUT/$TAG.log" 2>&1
}

tests() {  # $1 = filter, $2 = tag
  game "$2" -ExecCmds="Automation RunTests $1; Quit" -RenderOffscreen -NoSound
  local L="$OUT/$2.log"
  local PASS FAIL
  PASS=$(grep -c 'Result={Success}' "$L" 2>/dev/null || true)
  FAIL=$(grep -Ec 'Result=\{(Fail|Error)' "$L" 2>/dev/null || true)
  PASS=${PASS:-0}; FAIL=${FAIL:-0}
  if [ "$PASS" -gt 0 ] && [ "$FAIL" = 0 ]; then
    say "tests $1: PASS ($PASS)"
  else
    say "tests $1: FAIL ($PASS passed, $FAIL failed)"
    grep -E 'Result=\{(Fail|Error)|Error:.*Automation|\[Story\] AUTOPLAY|\[Save\] SELFTEST' "$L" | cut -c1-200 | head -10 | tee -a "$SUMMARY"
    FAILED=1
  fi
}

if [ $BUILD_EXIT = 0 ]; then
  tests DragonFlight.Save save
  tests DragonFlight.Story story

  if [ "$(free_gb)" -lt "$MIN_FREE_GB" ]; then
    say "shots: SKIPPED, only $(free_gb) GB free (< $MIN_FREE_GB)"
  else
    STAMP="$OUT/.shotstamp"
    touch "$STAMP"
    game shots -AutoShot -AutoShotOnly=$SHOTS -AutoShotTag=_nightly -RenderOffscreen
    mkdir -p "$OUT/shots"
    if [ -d "$ROOT/Saved/Screenshots/Auto" ]; then
      find "$ROOT/Saved/Screenshots/Auto" -name '*_nightly.png' -newer "$STAMP" -exec mv {} "$OUT/shots/" \;
    fi
    N=$(ls "$OUT/shots" 2>/dev/null | grep -c '\.png$' || true)
    # Pixel stability (IMPL §3.4): the same shot must give the same file night after night.
    PREV=$(ls -1d "$BASE"/20??-??-?? 2>/dev/null | sort | grep -v "/$NIGHT\$" | tail -1)
    SAME=0; DIFF=0; NEW=0
    for f in "$OUT/shots"/*.png; do
      [ -e "$f" ] || continue
      p="$PREV/shots/$(basename "$f")"
      if [ -n "$PREV" ] && [ -f "$p" ]; then
        if cmp -s "$f" "$p"; then SAME=$((SAME + 1)); else DIFF=$((DIFF + 1)); echo "  differs from $(basename "$PREV"): $(basename "$f")" >> "$SUMMARY"; fi
      else NEW=$((NEW + 1)); fi
    done
    say "shots: $N ($SAME identical to the night before, $DIFF different, $NEW new)"
    [ "$N" = 0 ] && FAILED=1
  fi
else
  say "tests and shots: SKIPPED (no build)"
fi

# Lines worth a glance in the morning, from every game log of the night.
grep -hE '\[(Save|Story)\] (wrote|AUTOPLAY|SELFTEST)|Fatal|Assertion failed|Ensure condition failed' "$OUT"/*.log 2>/dev/null | cut -c1-200 | sort | uniq -c | sort -rn | head -12 > "$OUT/highlights.txt"
[ -s "$OUT/highlights.txt" ] && { echo "highlights:"; cat "$OUT/highlights.txt"; } >> "$SUMMARY"

say "result: $([ $FAILED = 0 ] && echo PASS || echo FAIL), finished $(date +%H:%M:%S), disk $(free_gb) GB free"
cp "$SUMMARY" "$BASE/latest.txt"
exit $FAILED
