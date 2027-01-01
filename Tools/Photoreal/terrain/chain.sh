#!/bin/bash
# Everything after a change to cliffs/crust.py, massif.turf or the plug, in order. From the project folder:  bash Tools/Photoreal/terrain/chain.sh
# First part: the skin and the plug built again and placed (place lets the height maps down and takes lone spikes off them); then all that is fitted to the maps.
# The height maps, the water, the masks, the plots and the paths only go together: if it stops half way, run it again from the start.
T=Tools/Photoreal; export PR_TIMEOUT=14000
q() { python3 $T/bl.py "$@"; }
q --cmd bash $T/cliffs/skin.sh || exit 1
q --cmd python3 $T/cliffs/massif.py --tris 2100000 klakkr || exit 1
q --cmd python3 $T/scenes/plots.py --back || exit 1     # the land without the pads of the houses: place looks for spikes on the bare ground
q --cmd python3 $T/cliffs/crust.py place || exit 1
q --cpu $T/terrain/kitlite.py -- klakkr crust || exit 1
q --cpu $T/terrain/fallpath.py || exit 1
q --cmd python3 $T/terrain/waters.py || exit 1
q --cmd python3 $T/terrain/world.py masks || exit 1
q --cmd python3 $T/scenes/plots.py            # leaves with 1 while some houses stand deeper than .95 m
q --cmd python3 $T/scenes/paths.py --apply || exit 1
q --cmd python3 $T/terrain/waters.py || exit 1    # once more: the pads of the houses changed the banks
q --cmd python3 $T/terrain/reseat.py || exit 1    # the small stones back on the ground
python3 $T/terrain/manifest.py; python3 $T/cliffs/manifest.py
for c in buried checks tents slots; do q --cmd python3 $T/terrain/$c.py; done
