#!/bin/bash
# Tools/mini.sh - drive the build/test Mac mini from the dev Mac (which can't run UE 5.8).
#
#   Tools/mini.sh sync                 rsync Source, Config, Tools, Docs, small Data and Content/UI to the mini
#   Tools/mini.sh assets               rsync the big generated kit (Data/Village/*.glb) and T_Gestr_* textures (M3)
#   Tools/mini.sh people-assets        rsync the skeletal people (LOD FBX, textures, clips; ~280 MB)
#   Tools/mini.sh animal-assets        rsync the M4b wildlife and lair kits (Data/Wildlife, Data/LairKit *.glb; ~0.1 MB), then builder X -AnimalKitOnly
#   Tools/mini.sh hound-assets         rsync the M6a elkhound and the M6b gyrfalcon (Data/Hound, Data/Falcon: FBX + textures; ~6 MB), then builder X -HoundOnly
#   Tools/mini.sh music-assets         rsync the composed music's full mixes (intro + loop of mus_x_sea_day, mus_title; ~125 MB) to Data/Audio/Music (M5)
#   Tools/mini.sh world-assets         rsync the FIX_WorldRealism cliff scans (Data/Downloads/Textures/{Basalt,CliffMacro}; ~70 MB), then builder X -MaterialsOnly
#   Tools/mini.sh build                sync + compile DragonFlightEditor (prints errors/warnings from our code)
#   Tools/mini.sh game TAG [args...]   sync is NOT done; run the game (-game, offscreen) with args, log -> Saved/mini/TAG.log
#   Tools/mini.sh shot ONLY TAG [args] run -AutoShot -AutoShotOnly=ONLY -AutoShotTag=_TAG, fetch PNGs -> Saved/mini/shots/
#   Tools/mini.sh test FILTER [TAG]    run automation tests (Automation RunTests FILTER), log -> Saved/mini/TAG.log
#   Tools/mini.sh builder TAG [args]   run the BuildArchipelago commandlet (e.g. -HuntOnly), log -> Saved/mini/TAG.log
#   Tools/mini.sh cmd '...'            run a shell command in the project dir on the mini
#   Tools/mini.sh fetch REMOTE [LOCAL] copy a file from the project dir on the mini
#   Game runs are killed after DF_MAXSEC seconds (default 900). Compare shots with Tools/imgdiff.py A B:
#   AutoShot frames are NOT deterministic (base-vs-base meanAbs ~3-19), so judge against that band.
#
# Builds and game runs take a lock on the mini (one at a time across agents) and wait for free memory.
set -u
HOST=${DF_MINI:-claudine@Claudines-Mac-mini.local}
RP=Projects/dragon-flight-ue5                     # project dir, relative to the mini's home
UE="/Users/Shared/Epic Games/UE_5.8"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/Saved/mini"; mkdir -p "$OUT/shots"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=15 $HOST"

lock() {   # $1 = remote command; runs under ~/df_mini.lock (stale after 90 min)
  $SSH "bash -lc '
    for i in \$(seq 1 720); do
      if mkdir ~/df_mini.lock 2>/dev/null; then break; fi
      if [ -n \"\$(find ~/df_mini.lock -maxdepth 0 -mmin +90 2>/dev/null)\" ]; then rm -rf ~/df_mini.lock; fi
      sleep 5
    done
    trap \"rm -rf ~/df_mini.lock\" EXIT
    cd ~/$RP && $1
  '"
}

sync() {
  cd "$ROOT"
  rsync -rlt --delete --exclude .DS_Store Source/ "$HOST:$RP/Source/"
  rsync -rlt --exclude .DS_Store --exclude __pycache__ Config Tools Docs Tests DragonFlight.uproject "$HOST:$RP/" 2>/dev/null
  # small runtime data (story, input, sites, hunt): never the big world/dragon downloads
  for d in Data/Story Data/Input Data/Sites Data/Hunt; do
    [ -d "$d" ] && rsync -rlt --exclude .DS_Store --exclude Previews "$d/" "$HOST:$RP/$d/"
  done
  [ -f Data/World/World.json ] && rsync -t Data/World/World.json "$HOST:$RP/Data/World/"
  [ -f Data/World/Hunt.json ] && rsync -t Data/World/Hunt.json "$HOST:$RP/Data/World/"
  # M3: settlements, places (and Tier 2 patches if baked); the dragon's look
  for f in Settlements.json Places.json TerrainPatches.json GroundNoise_1024.png CampWear_camp_lundr.png CampWear_camp_lundr.json LairKit.json Masks2_4096.png; do [ -f Data/World/$f ] && rsync -t Data/World/$f "$HOST:$RP/Data/World/"; done
  [ -f Data/People/people_runtime.json ] && { $SSH "mkdir -p $RP/Data/People"; rsync -t Data/People/people_runtime.json "$HOST:$RP/Data/People/"; }
  [ -f Data/Dragon/look.json ] && { $SSH "mkdir -p $RP/Data/Dragon"; rsync -t Data/Dragon/look.json "$HOST:$RP/Data/Dragon/"; }
  # M4b: the wildlife tuning (the kits' .glb go with animal-assets)
  [ -f Data/Wildlife/Species.json ] && { $SSH "mkdir -p $RP/Data/Wildlife"; rsync -t Data/Wildlife/Species.json "$HOST:$RP/Data/Wildlife/"; }
  # Content/UI source images/fonts/json (never uassets: the builder makes those on the mini)
  rsync -rlt --exclude .DS_Store --exclude '*.uasset' Content/UI/ "$HOST:$RP/Content/UI/"
}

case "${1:-}" in
  sync) sync; echo "synced" ;;
  assets)
    # M3: the big generated kit and look files (run once per kit change; not part of sync)
    cd "$ROOT"
    $SSH "mkdir -p $RP/Data/Village $RP/Data/Dragon/Fulo/Textures"
    rsync -t Data/Village/*.glb Data/Village/kit_norse_*.json "$HOST:$RP/Data/Village/"
    rsync -t Data/Dragon/Fulo/Textures/T_Gestr_*.png "$HOST:$RP/Data/Dragon/Fulo/Textures/"
    # M3 round 1: the two-natural-fin mesh (Tools/DragonModel/gestr_fin.py); re-import with builder -DragonFulo -ReimportFulo
    rsync -t Data/Dragon/Fulo/SK_DragonFulo.glb "$HOST:$RP/Data/Dragon/Fulo/"
    echo "assets synced" ;;
  people-assets)
    # the skeletal people (IMPL_People2 §4.1): LOD FBX, textures, clips, the runtime table (~280 MB)
    cd "$ROOT"
    $SSH "mkdir -p $RP/Data/People/Anims $RP/Data/People/textures"
    rsync -t Data/People/*_LOD?.fbx Data/People/people_runtime.json Data/People/cast_built.json Data/People/rig_spec.json "$HOST:$RP/Data/People/"
    rsync -rt --exclude .DS_Store Data/People/Anims/ "$HOST:$RP/Data/People/Anims/"
    rsync -rt --exclude .DS_Store Data/People/textures/ "$HOST:$RP/Data/People/textures/"
    echo "people assets synced" ;;
  animal-assets)
    # M4b (IMPL_M4 §11): the flocks' birds and fish and the lairs' modelled pieces; then builder X -AnimalKitOnly
    cd "$ROOT"
    $SSH "mkdir -p $RP/Data/Wildlife $RP/Data/LairKit"
    rsync -t Data/Wildlife/*.glb Data/Wildlife/Species.json "$HOST:$RP/Data/Wildlife/"
    rsync -t Data/LairKit/*.glb "$HOST:$RP/Data/LairKit/"
    echo "animal assets synced" ;;
  hound-assets)
    # M6a (IMPL_M6 §3.4): the elkhound built by Tools/Hound/build_hound.py (gitignored); then builder X -HoundOnly
    cd "$ROOT"
    $SSH "mkdir -p $RP/Data/Hound $RP/Data/Falcon"
    rsync -t Data/Hound/SK_Elkhound_LOD?.fbx Data/Hound/T_Elkhound_*.png "$HOST:$RP/Data/Hound/"
    # M6b (IMPL_M6 §12): the gyrfalcon built by Tools/Falcon/build_falcon.py (gitignored), imported with it by -HoundOnly
    [ -f Data/Falcon/SK_Gyrfalcon_LOD0.fbx ] && rsync -t Data/Falcon/SK_Gyrfalcon_LOD?.fbx Data/Falcon/T_Gyrfalcon_*.png "$HOST:$RP/Data/Falcon/"
    echo "hound assets synced" ;;
  music-assets)
    # M5 (IMPL_M5 §5.3): the music director plays the composed cues' full mixes (Tools/Music renders, gitignored)
    cd "$ROOT"
    $SSH "mkdir -p $RP/Data/Audio/Music"
    for c in mus_x_sea_day mus_title; do
      for seg in intro loop; do
        f=Data/Downloads/MusicRenders/$c/deliver/${c}_${seg}_mix.wav
        [ -f "$f" ] && rsync -t "$f" "$HOST:$RP/Data/Audio/Music/"
      done
    done
    echo "music assets synced" ;;
  world-assets)
    # FIX_WorldRealism: the sea cliffs' rock scans (Poly Haven dark_rock_02, marble_cliff_04; CC0), imported by the builder
    cd "$ROOT"
    for k in Basalt CliffMacro; do
      $SSH "mkdir -p $RP/Data/Downloads/Textures/$k"
      rsync -t Data/Downloads/Textures/$k/T_${k}_*.jpg "$HOST:$RP/Data/Downloads/Textures/$k/"
    done
    echo "world assets synced" ;;
  build)
    sync
    lock "\"$UE/Engine/Build/BatchFiles/Mac/Build.sh\" DragonFlightEditor Mac Development -Project=\"\$PWD/DragonFlight.uproject\" > ~/Projects/build.log 2>&1; echo EXIT=\$?" | tail -1
    $SSH "cd ~/Projects && grep -E '(error|warning)( [A-Z]+[0-9]+)?:|: Error:|Undefined symbols|ld: ' build.log | grep -v '/Engine/' | sed 's#/Users/claudine/$RP/##' | sort -u | head -80; grep -E '^Result:|Total execution time' build.log"
    ;;
  game|shot|test)
    MODE=$1; shift
    if [ "$MODE" = shot ]; then ONLY=$1; TAG=$2; shift 2; ARGS="-AutoShot -AutoShotOnly=$ONLY -AutoShotTag=_$TAG -RenderOffscreen"
    elif [ "$MODE" = test ]; then FILTER=$1; TAG=${2:-test}; shift; [ $# -gt 0 ] && shift; ARGS="-ExecCmds=\"Automation RunTests $FILTER; Quit\" -TestExit=\"Automation Test Queue Empty\" -RenderOffscreen -NoSound"
      # (one level of \" only: lock() wraps this in bash -lc '...', where a literal quote must reach the inner shell)
    else TAG=$1; shift; ARGS="-RenderOffscreen"; fi
    EXTRA="$*"
    MAXSEC=${DF_MAXSEC:-900}   # every run is killed after this (a hung game would hold the lock)
    $SSH "touch ~/Projects/.shotstamp_$TAG"
    lock "~/df_quiet.sh true; \"$UE/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor\" \"\$PWD/DragonFlight.uproject\" /Game/Maps/Archipelago -game $ARGS -ResX=1600 -ResY=900 -Windowed -unattended -nosplash -stdout $EXTRA > ~/Projects/mini_$TAG.log 2>&1 & G=\$!; for s in \$(seq 1 $MAXSEC); do kill -0 \$G 2>/dev/null || break; sleep 1; done; if kill -0 \$G 2>/dev/null; then echo TIMEOUT after ${MAXSEC}s - killing; kill \$G; sleep 5; kill -9 \$G 2>/dev/null; fi; wait \$G; echo EXIT=\$?" | tail -2
    scp -q "$HOST:Projects/mini_$TAG.log" "$OUT/$TAG.log"
    grep -E "LogDragon|Error:|Fatal|Assertion|ensure|Automation Test|Test Completed|\[(Save|Story|UI|Hunt|Body|Fly|Village|Cast|Music|Regard)\]" "$OUT/$TAG.log" | cut -c1-300 | tail -60
    if [ "$MODE" = shot ]; then
      $SSH "cd ~/$RP/Saved/Screenshots/Auto && find . -name '*_$TAG.png' -newer ~/Projects/.shotstamp_$TAG" | while read f; do
        scp -q "$HOST:$RP/Saved/Screenshots/Auto/$f" "$OUT/shots/"; echo "shot: $OUT/shots/$(basename "$f")"; done
    fi
    echo "log: $OUT/$TAG.log"
    ;;
  builder)
    TAG=$2; shift 2; MAXSEC=${DF_MAXSEC:-3600}
    sync
    lock "~/df_quiet.sh true; \"$UE/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor\" \"\$PWD/DragonFlight.uproject\" -run=BuildArchipelago -unattended -nosplash -stdout $* > ~/Projects/mini_$TAG.log 2>&1 & G=\$!; for s in \$(seq 1 $MAXSEC); do kill -0 \$G 2>/dev/null || break; sleep 1; done; if kill -0 \$G 2>/dev/null; then echo TIMEOUT; kill \$G; sleep 5; kill -9 \$G 2>/dev/null; fi; wait \$G; echo EXIT=\$?" | tail -2
    scp -q "$HOST:Projects/mini_$TAG.log" "$OUT/$TAG.log"
    grep -E "LogDragon|Error|Warning: .*Dragon|Commandlet" "$OUT/$TAG.log" | cut -c1-300 | tail -40; echo "log: $OUT/$TAG.log"
    ;;
  cmd) shift; $SSH "cd ~/$RP && $*" ;;
  fetch) scp -q "$HOST:$RP/$2" "${3:-$OUT/}" && echo "fetched ${3:-$OUT/}" ;;
  *) sed -n 2,15p "$0" ;;
esac
