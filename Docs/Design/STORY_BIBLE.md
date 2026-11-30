# GESTR: A Guest of the Brimeyjar
## Story bible, v2 (editor pass)

> *Gefendr heilir! Gestr er inn kominn,*
> *hvar skal sitja sjá?*
>
> "Hail to the givers! A guest has come in. Where shall he sit?"
> *Hávamál*, stanza 2. Public domain, about a thousand years old. This is the verse Mór recites.

**Status:** this is the canonical story bible for the UE5 build. It keeps the winning pitch (GESTR), grafts in the best systems from *Brimfire* and *The Unsold Sky*, and fixes every IP problem the judges flagged. Where it disagrees with an earlier pitch, the bible wins. v2 applies the 58-point adversarial edit (franchise echoes, implied deaths, plot holes, geography, pacing, realism and pipeline limits).

**Coordinates** are web metres (x, z), as in `Docs/World.md`. To get UE centimetres, use `DragonUnits::FromWeb`, which is ×100 with x→X and z→Y. North is −z.

---

## 1. Logline and theme

**Logline.** A late-Viking-age archipelago has not seen his kind for generations. A surf-dragon, alone, wakes in his winter shelter to hear the old herd-horns answering each other across the sea. A chartered company of live-catchers has come to take him for a far king, alive and unmarked. They plan to tame him the way a falconer mans a hawk: by never letting him sleep. He cannot speak. All he can do, again and again, is choose whom to trust. In the end a whole people must choose whether to give him peace.

**Theme.** *A wild thing can't be owned, only given peace, and peace is something a whole people has to choose.*

**The game's verbs reverse across the three acts.** This is how the dragon's wordless arc reaches the player's hands:

| Act I: The Guest | Act II: The Hood | Act III: Grið |
|---|---|---|
| hide from people | be taken by them | stand among them |
| snuff lights | endure the dark | light the way |
| flee the crews | refuse the fist | shield the crowd |
| douse the beacon chain | be carried by it | carry the Thing's summons himself |

**What kind of game this is.** It is a systemic open-world flight game with authored chapters. The story sets up situations and seldom scripts their solutions. Each chapter adds at least one new **verb**, **place** or **relationship**. Free flight is always available between chapters. **Geography is never gated:** the whole archipelago is open from Chapter I. Only the Tithe's Reach tier (§6.6) and story systems gate what is out there.

---

## 2. Tone rules

### 2.1 Nobody dies (hard rule)
- **No person is ever killed.** That covers the dragon, the hunters, falls, drowning, fire and engines. The rule is diegetic: the Tithe's charter reads *"No blood on the catch"*, so the hunters never try to kill him. His own **spark** stuns people and never burns flesh.
- **Knockdowns.** A man hit by a spark, a wing-buffet or a tail-sweep goes down for 45–75 s. He gets up groggy, searches, and then calls for help. There are no ragdoll deaths or limp bodies, and every downed person shows visible breathing.
- **Falls and water.** A person who falls into the sea is a timed **rescue opportunity** (see the *Lost: 0* rule in Ch XI). If the player ignores them, their crew or a boat pulls them out: half-drowned, angry, alive. A person can be hurt (a broken arm, cold, shame), and those injuries carry story weight. Nothing heavy is ever dropped where people stand, and no crewed boat is ever swamped or sunk.
- **No gore.** He eats fish, gulped whole or cut away in the edit. He never eats sheep, and he never takes prey that a household owns. Raiding the fish racks is the "bad" way to eat. No carcass is ever used as bait or shown on screen.
- **Animals.** Wildlife is never killed by the hunters either. Lure-beasts are tethered and frightened, never hurt. A hurt animal is worth nothing to a king, and no tribute animal has ever died in the Tithe's care on screen or in dialogue.

### 2.2 Danger is the loss of freedom
- **Capture is the stake.** Bind and Weariness replace health (§3.5). When either fills, he is **taken**, which is a playable state and never a game-over screen.
- **How the player feels the threat.** The game avoids red vignettes and blood splatter. It uses these instead:
  - **Sound.** Horns, the bells on falcon jesses, hounds giving tongue, rope creaking on a windlass, and the dull *whump* of a torsion sling.
  - **Light.** Beacons walk from headland to headland, braziers bloom, and a lantern line climbs a cliff path.
  - **The body.** A net drags visibly on a wing, the wingbeat grows heavier, the breathing turns ragged, the neck drops heron-low, a gular flutter runs in the throat, and the camera tightens and lowers.
  - **The world.** Doors bar as he passes, gulls lift off a stack where something waits, and a sea eagle circles over an empty heath where a crew lies hidden.

### 2.3 Realism
- The material culture is real late Viking-age North Atlantic: wadmal, sealskin, walrus hide, soapstone, bog iron, turf, tar, horn, bone and wool dyed with lichen. Boats are clinker-built knarrs and six-oared færings. There is no plate armour, no horned helmets, no "studded leather" (a fantasy myth) and no fantasy metal.
- Physics and distance are honest. It takes 2.4 minutes at cruise to fly from the default lair (Mávastakkr) to the Kettle, and that flight is the decompression between beats. Torsion engines throw at real speeds (about 60 m/s). Weather, wet wings, cold and hunger have real effects.
- People are workers before they are villains. Every named human wants something reasonable, and pursued alone, each of those wants ends with him in a cage.

### 2.4 Register
- Dialogue is plain, dry and northern, with understatement and gallows humour. Old Norse and Gaelic words are used sparingly, about one flavour word per scene, and only where the meaning is clear from context.
- **Nobody narrates the dragon's thoughts.** He has no voice-over and no subtitles. His feelings show in his body, in where he sleeps and in what he keeps.

---

## 3. The dragon

### 3.1 Name
**Gestr** (English *Gest*) is Old Norse for "guest" or "stranger." In Norse custom a guest was owed fire, food and a seat, and harming a guest under your roof was among the worst shames there was. Mór gives him the name in Chapter II. Others call him different things:

| Who | What they call him |
|---|---|
| The Tithe's stick-wall | *"the Catch"*, then *"Item the forty-second"* |
| Gaelic households | *an t-Aoigh* ("the Guest") |
| Children | *"the Summer-guest"*, or *"Gesti"* |

The HUD's name banner shows what the nearest island calls him, which makes Regard visible.

### 3.2 Species: the brimdreki
***Brimdreki*** (plural *brimdrekar*) means **"surf-dragon,"** from Old Norse *brim* (surf) and *dreki* (dragon). In ordinary speech the islanders say ***sumargestir***, the **summer-guests**. Gaelic households say *aoighean an t-samhraidh*.

**The lore** is folk memory, told on picture stones and in Mór's songs:
- **They came with the herring.** Each spring the summer-guests followed the great herring shoals in from the open sea. They rested on the stacks, fished the shallows and drove the shoals into the fjords, and the boats filled behind them.
- **The cairns guided them.** The islanders lit headland cairns in spring so the guests could find the skerry-free sounds. They left a share of the catch on the cairn stones and swore **grið** to them ("peace, sanctuary", a real Old Norse legal word): no net, no rope and no iron on a guest.
- **The guests left with the autumn gales.** They never wintered in the isles. Then one generation they stopped coming, and no stone says why. The herring changed its runs at around the same time, and the two failed together. Mór, when she learns where he has been sleeping (Ch II): *"They never wintered here. This one did."*
- **Unexplained by design.** The game never explains why he is alone. It does not reveal an extinction plot, a hidden egg or a villain who emptied the sky. The vanishing is a mystery the islanders argue about. Why he is here is his own business.
- **An optional guilt thread.** Three or four of the 20 picture stones show that, in a famine year, the islanders once roped a guest to a king's tribute ship. The stones show the guest **breaking the ship's tow and flying off**; what became of him afterwards is not the point, and no stone shows. The shame is the islanders' betrayal of grið. This makes Act III's grið partly a people repaying an old wrong. It is secondary lore, never the plot, and the Tithe had nothing to do with it.

**The name Brimeyjar** ("the Surf Isles") is the islands' name for themselves. Mór claims it is short for *Brimdrekaeyjar*, "the surf-dragons' isles." Sǫlvi says that is beacon-keeper's nonsense. Either may be right.

### 3.3 What he looks like in the fiction

> **Art note.** The mesh in code is a fan-made model of a film species, used as a **development stand-in only** (see §3.7: it must be replaced before any public build). In-fiction text, marketing and the codex must **never list that species' signature traits** as his identity. Describe what is *his*. Make these cheap changes to the stand-in so he already reads as his own animal while the replacement is built.

| Feature | Fiction and art direction | Cost |
|---|---|---|
| Hide | Dark as wet basalt, with a **cormorant's green-bronze sheen** that shows only in low sun. Dull and matte when dry, glossy when wet, which gives a visible "wet wings" state. | Material (wetness param) |
| **Stroke-bars** | A row of **pale bone-grey bars** along each wing's leading edge, like notches cut on a tally stick. The picture stones show the same bars, which is how Mór knows the stones are about his kind. | Texture mask / vertex colour |
| Throat | A pale, mottled **tide-mark** patch under the jaw, like a high-water line on rock. It is also where his **gular flutter** shows. | Texture |
| Eyes | **Peat-amber** with a dark ring, like a gyrfalcon's. They are **not green**. Pupils are **fixed round**; they never dilate or slit with mood. A **nictitating membrane** blinks across them. | Eye material retint |
| Breath | The **spark** (see 3.4). Its colour is **white-gold with a copper fringe**, **not blue or violet**. | Niagara colour + SFX |
| Voice | Low, chesty, seal-like barks and huffs, a throat-click when curious and **a low seal-grumble** when settled. He never shrieks. | Audio |

**Silhouette and behaviour cues** are written as an animal's habits, taken from seabirds, herons and seals:
- he hangs his wings out to dry like a cormorant, and **sprawls wings-out on warm sand like a cormorant** after a cold dive;
- he stands with his neck heron-low when he is wary, and upright when alert;
- he **mantles** his wings over food, the way a raptor covers a kill;
- a **gular flutter** in the throat shows heat, effort or nerves;
- he **shakes out spray** from head to tail like a seal leaving the water;
- **seal huffs** through the nose are his warnings.

**Ear-fins (stand-in mesh only) move with the wind and nothing else.** They never rise, flatten or droop to show emotion.

### 3.4 His body, grounded in the existing flight model
The flight model is the fiction's physics, so lore never contradicts the controls.

- **Flight.**
  - Cruise is **55 m/s** and flat out is **335 m/s**. Flat out is loud: a pressure-thump flattens the swell and leaves a vapour cone. Every hunter within kilometres hears it, so speed costs stealth.
  - **Silent glide.** With the wings set and no beats, he makes almost no sound. A glide is the stealth move from the air; a wingbeat is a noise event.
  - **Knife-edge, slips and sinks** (Q/E, Z/X, Ctrl) thread fjords and net gaps. **Barrel roll** (double-tap) dodges thrown nets.
  - **Ridge and vent lift:** he soars on the westerly against windward cliffs and on fumarole updrafts. Glóðfell's updrafts are where he goes to feel good, which is exactly why the Tithe poisons them in Ch VII.
- **The spark** (*neisti*; called "plasma bolt" in code only and **never in UI**).
  - A short, violent bolt with a flat, cracking *clap* like a sail snapping taut, and **no shriek**.
  - What it does:
    - it **stuns people**, knocking them flat for about a minute;
    - it splits nets, snaps hide lines, jams torsion skeins and shatters smoke-pots;
    - it blows out braziers and lanterns (the core stealth tool);
    - it lights dry tinder, so heather fires can spread (§9), and lights fire-marks (Ch X);
    - it cracks ice and heats stone.
  - It never kills and never burns flesh. Firing near people raises Fear (§5.3).
  - Firing a spark costs a little Weariness. It is not a machine gun.
- **Swimming and diving.**
  - He dives for fish (the fishing dive) and swims on the surface like a cormorant.
  - Diving breaks a scent trail and drains smoke-Weariness.
  - Wet wings weigh more (see 3.5).
- **Walking and climbing.**
  - On the ground he is a heavy quadruped. He creeps, stalks and climbs roofs and cliff ledges.
  - **Perch-and-listen:** landing quietly near people lets him overhear. This is the story's main delivery channel.
  - Walking leaves prints, and hounds follow them. Prints and wing-drag marks are also what the Tithe measures him by (Ch I–III).
- **Carrying.**
  - He grips objects, fish, stones and lines in his forefeet.
  - **People ride only in a creel or net-basket held in his claws, like an osprey with a fish. Never on his back. No one rides him, ever.**
  - A **passenger-comfort** meter (§3.5) governs carrying people.

### 3.5 What the player manages
All of these are pressures, never countdown timers.

| Meter | Fills from | Drains with | When full / empty |
|---|---|---|---|
| **Bind** (the capture meter) | Fleyg-nets, throw-nets, harpoon lines, drogue floats | Barrel rolls, waggling (snare shake-off), biting or sparking lines, diving | Full in the air: he is forced down at snare-sink. Full on the ground near a crew: **pin-down** struggle, then **Taken** |
| **Weariness** | Henbane smoke, missed sleep, cold soaking, sustained flat-out, spark use | Rest at the lair, rain, vent updrafts, climbing above the smoke, sun-drying | Full: vision blurs, wingbeats slow and input lag rises. Asleep in the open: **Taken** |
| **Fed** | Time and flight | Fishing dives, herring-boils, the Síldargrunn shoal, stolen racks (raise Fear), fish left on the cairns (Regard) | Hungry: slower and **louder**, a larger hearing radius for hunters. Starving: Weariness rises faster |
| **Wet wings** | Dives, rain, surf | Sun, wind, sprawling wings-out on warm sand, a lit cairn's heat, Brennisteinsey's vents | Heavier climb and sink, and slower takeoff from the water |
| **Strain** (injury, the only "damage") | Hard impacts, a harpoon caught in the wing, a long tug-of-war | Sleep at the lair (heals one band per night) | Torn webbing: less climb and a wobble in roll. Never fatal |
| **Passenger comfort** (only when carrying a person) | Rolls, hard climbs, sharp turns, rough landings | Steady flight | Zero: the passenger panics. Regard drops, and they will not ride again that day |

- **Saving.** Sleeping at the lair saves the game, heals Strain, clears Weariness and advances the night.
- **Capture is not death.** From Ch IV, being Taken sends him to wherever he was caught, and each place has a short escape sequence of its own (§6.6). Every capture feeds the stick-wall (§6.5).
  - **Before Ch VII:** Taken leads only to a **net-pen on a knarr** or a **cage cart** at a camp.
  - **After Ch VIII:** the **Great Mew** at Ketill opens to the system too, as a compressed **one-night** escape. The Mew is never visited by the system before the scripted captivity of Ch VII–VIII.

### 3.6 His arc without words
**Solitude → curiosity → wariness → captivity → refusal → choice → belonging (or a chosen solitude).**

The player reads the arc through four things:
1. **Where he sleeps.** At every lair he sleeps in one specific hollow: a **bracken bed in a cleft about 30 m across**, out of the westerly. It changes over the game: bare at first, then the Hoard shelf beside it, then a scorched patch where he lies, then, in the Peace epilogue, the lee wall of Mór's cairn hut on Varðfell.
2. **Who he lets near.** The **approach-gently** mechanic (§9) is the only "dialogue system."
3. **His body language** (bird and seal cues only, §3.3).
   - Wary: neck heron-low, wings half-mantled, a seal huff through the nose.
   - Curious: neck upright, a throat-click, the nictitating membrane blinking slowly.
   - Strained or frightened: gular flutter in the throat, spray shaken out again and again.
   - Settled: a low seal-grumble, wings sprawled out on warm rock.
   - After Ch VIII he flinches at bells, and the flinch fades only in the Peace ending.
4. **The Hoard.** A shelf of rock in his lair holds what people gave him or lost near him: Mór's tar-pot lid, Kolbeinn's clay cast of his own footprint, a falcon bell, Tóki's gull-egg basket, a herring-boat's carved tholepin, and so on. **The Hoard is the journal.** Each object, when inspected, plays a three-line memory. Mór's **deed-post** (§5.4) is its mirror: the Hoard records what people gave him, and the deed-post records what he did for them.

### 3.7 Mesh replacement milestone
- **The fan mesh is a development stand-in only.** It is the silhouette (head, ear-fins, twin tail fins, hip-wings) that makes a film species identifiable, and a fan model of a film species cannot ship as an original IP. **It must be replaced before any public build**, trailer, screenshot or store page.
- **Replacement brief:**
  - a **longer cormorant- or loon-like neck** and a **beak-like snout**;
  - **no ear-fins**: a crest of short spines instead;
  - **one fused tail fluke**, not paired fins;
  - **no secondary hip-wings**;
  - a **14.8 m span**, to match `HALF_SPAN` 7.4 m in DragonPawn.cpp, so the flight model, the Tithe's "thirty ells" and the Great Mew all stay true;
  - the stroke-bars, tide-mark throat, amber round-pupilled eyes and green-bronze sheen of §3.3 carried over.
- **Until then**, every in-fiction description, codex entry and marketing line describes the replacement, never the stand-in.

---

## 4. The world: the Brimeyjar

The Brimeyjar ("the Surf Isles") are a late-Viking-age archipelago at 64°N.
- **Season.** The story runs from late March to late September (the chapter calendar is in §4.3).
- **People.** Norse and Gaelic-Norse fishers, fowlers, sheep-farmers and turf-cutters. Gaelic is spoken in the older households of the south-west isles.
- **Overlord.** They pay a hide-tax to **the King in Austrlǫnd** ("the East-lands"), who lives across the whale-road and never appears. His power arrives as ships, reeves and tally-sticks.
- **Name changes.** "The Barbaric Archipelago" (terrain.js) and every film-derived island name are retired. The full mapping is in §11.

### 4.1 Islands and story roles
In the "Was" column, the first name is the current UE name and the second, in brackets, is the web/film-derived source key.

**Home and the centre-north**

| New name | Meaning | Was | Where (x, z) | What is there |
|---|---|---|---|---|
| **Varðey** | "beacon isle" | Hearthholm (Berk) | 0, −5850 | The largest island, with forested fjord country. Its south-coast harbour village is **Varðvík**. |
| ↳ **Varðvík** | "beacon bay" | the village | −807…731, −2669…−1471 | The only large built village, seat of Headman Sǫlvi. The setting for perch-and-listen, Mór and the Ch IX blockade. |
| **Glóðfell** | "ember fell" | Wyrmspire (Dragon Peak) | −11925, −6750 | The highest volcano, at 985 m, with fumaroles, an ice cap and 230 m falls. His favourite updrafts. The Ch VII smoke trap. |
| **Grasey** | "grass isle" | Reedthief Isle (Bog-Burglar) | −18450, −6075 | Low and green, with two stacks. Sheep summering. A minor cairn. |
| **Skarfasker** | "cormorant skerry" | Rogue's Isle (Villainy) | 10575, −8550 | Fowlers' crofts near home, and **Tóki's** home. A cairn. |
| **Kaupangr** | "market bay" | Marketstead (Auction) | 18450, −5175 | The summer market and the Tithe's resupply depot, a hub for rumours. A cairn. |
| **Hjallnes** | "terrace ness" | Crowhead (Raven Point) | 15075, −225 | The second-largest island, terraced and with deep upland lakes. A Tithe beacon tower, and later a cairn. |

**The arctic north**

| New name | Meaning | Was | Where | What is there |
|---|---|---|---|---|
| **Hrímey** | "rime isle" | Wrathholm (Berserker) | −16425, −15750 | Big and arctic, with 47 falls and the largest lake. A winter cairn; the **Lost Valley** picture stone. Mór's one creel ride (Ch IX). |
| **Fuglabjarg** | "bird cliff" | Wildwing Cliffs (Wild Dragon Cliffs) | −6750, −17775 | A 3 km arctic sea-cliff. The fowlers' chase in Ch VI. |
| **Mýrey** | "mire isle" | Mirefall Bog (Breakneck Bog) | −7650, −12375 | Peat bog and turf-cutters. The Ch VI heather-fire event, and heather-fire side events. |
| **Ísasandr** | "ice sands" | Thunder Strand (Thor's Beach) | 3375, −18675 | Arctic beaches with drift ice offshore. |
| **Kópey** | "seal-pup isle" | Mossback Isle (Hobblegrunt) | 11925, −18225 | Drift ice, white bears and seal haul-outs. The **Ch X** ice lane, and its shore. |
| **Rostungsey** | "walrus isle" | Eel Isle (Eel Isle) | 10575, −14175 | Arctic walrus haul-out, and the Tithe's walrus pens (Ch X loads its calves here). |
| **Jaðarey** | "edge isle" | Nettle Hollow (Itchy Armpit) | 18225, −12150 | The edge of the cold band. The Tithe's northern net-camp. |

**The west**

| New name | Meaning | Was | Where | What is there |
|---|---|---|---|---|
| **Hvítserkr** | "white shirt", for its ice | Glacier Island (Glacier Island) | −18000, 1575 | Ice cap, nine calving fronts and two fjords. The **Ch I** flight tutorial and ice-slot trials. |
| **Hellisey** | "cave isle" | Blackwater Deep (Dark Deep) | −10575, 675 | Sheer and terraced, with deep lakes. Its caves are a name and a story, not a place he can enter (§14). |
| **Sætrey** | "shieling isle" | Exile's Rock (Outcast) | −9900, 7650 | Varðvík's summer pastures: herders' bothies and milking pens. A cairn. **Not an outlaw isle.** |
| **Lyngey** | "heather isle" | Greywater Sound (Sullen Sound) | −15525, 8325 | Moorland with a midsummer shieling fair. The prologue's herd-horn. |
| **Kistan** | "the coffer" | Vanishing Isle (Impossible) | −19125, 10575 | A sheer, chest-shaped block with a flat top. **His winter shelter** (the prologue) and the Coffer ending. **Not a lair option.** |

**The centre**

| New name | Meaning | Was | Where | What is there |
|---|---|---|---|---|
| **Lundr** | "the grove" | Quietmoor (Peaceable Country) | 5625, 6750 | Moor round a forced deep wood. The **Ch III measuring camp** in the clearing at (4190, 6953). |
| **Mávastakkr** | "gull stack" | Windfree Rock (Freewing Rock) | 7650, 11475 | A wooded stack with a 104 m plateau and gulls. The **default lair**. |
| **Varpa** | "the cast-heap" (a pile each passer throws a stone on) | Odin's Rest (Odin's Respite) | 11925, 10350 | A bare rock in an open-water lane. The Tithe's picket post and the last relay fire before Ketill. |
| **Hagey** | "pasture isle" | Sheep Island (Sheep Island) | −2025, 9900 | Sheep farms, Gormlaith's home, and the **Ch V herring-boil lure** in its bay. A cairn. |
| **Langeyrr** | "long gravel-bank" | Dunebreak Isle (Sandbuster) | 19350, 3600 | Shingle and sand. A wreck-strewn bank with Tóki's side runs. |
| **Brennisteinsey** | "brimstone isle" | Emberwick (Fireworm) | 19350, 9225 | Volcanic vents and black sand: drying wings, losing hounds in the steam. |

**The south**

| New name | Meaning | Was | Where | What is there |
|---|---|---|---|---|
| **Urðey** | "scree isle" | Boulderback (Gronckle) | −2250, 13950 | Scree and a lake. Lure-ring side events. |
| **Skógey** | "wood isle" | Shifting Isle (Changewing) | 1350, 15300 | Woodland and two fjords. Freed animals turn up here. |
| **Inis Chaorainn** | Gaelic, "rowan isle" | Clawshore (Scuttleclaw) | −8775, 17325 | Gaelic woodland households. A cairn. |
| **Inis Ghiuthais** | Gaelic, "pine isle" | Mender's Isle (Healer) | −15750, 14625 | The thickest forest, good for hiding on the ground. Gaelic. A cairn. |
| **Eilean nan Eas** | Gaelic, "isle of the waterfalls" | Vanaheim (Vanaheim) | −17775, 18675 | Steep woods and 210 m falls. A flight trial. |
| **Selvær** | "seal-station" | Lullaby Isle (Melody) | −2925, 20025 | Woodland. A porpoise pod offshore (ambient). |
| **Nálin** | "the needle" | Sirenstone (Death Song) | 6525, 20250 | A sheer, bare needle island. A flight trial. |
| **Hamarsey** | "crag isle" | Shieldmaiden Isle (Wingmaiden) | 20025, 19575 | Steep and terraced. Fowling, and sea-eagle eyries. |
| **Ketill** | "the Kettle" | Trapper's Hold (Dragon Hunter Island) | 13050, 17100 | The caldera pit. **The Tithe's works**, then the **Thing-field**. |

**Stacks and sea features**

| New name | Meaning | Was | Where | Role |
|---|---|---|---|---|
| **Snælda** | "the spindle" | the 250 m stack | 8550, −7200 | The tallest needle. A lair option and a dive trial. |
| **Steðji** | "the anvil" | "Sigrún's stack" | 9900, 9000 | A 134 m stack with a 17 m shelf near the top, near the Shoal. A **lair option**, the lookout over the Kettle approaches, and an Act I relay post on its lower shoulder. It **cannot** see into the Kettle's pit. |
| **Kerlingin** | "the old woman" | the 130 m stack | 4500, 1800 | Kin islands leave fish **on the skerry at her foot**. Her foot-beach is where he dries in Ch I, and where the Tithe reads his span from the wing-drag marks. |
| **Karlinn** | "the old man" | the 95 m stack | −3375, 4275 | Her partner in the folk tale. A picture stone. |
| **Drangr** | "the lone rock" | the 75 m stack | −6525, −675 | A race marker. |
| **Hestr** | "the horse" | the 88 m stack | −1350, 8100 | The first fire of the Tithe's Act I signal relay. |
| **Mjóstakkr** | "slender stack" | Hearthholm stack | −820, −1150 | Off Varðvík. Children dare each other to row round it. |
| **Gylta** | "the sow" | Hearthholm stack | 560, −1170 | Off Varðvík. |
| **Síldargrunn** | "herring shallows" | "The Shoal" | 9360, 10440 | The fishing dive, where Tóki first sees him (Ch I), and the Ch V drop-nets. |

### 4.2 Varðvík in detail (and the re-theme)
The aim is to break every inherited silhouette: no twin monuments flanking the harbour, no village stacked on a rock, no hall framed at the top of a long stair.
- **Demolish the two harbour colossi. Build one cairn.**
  - On the **east** headland, at about (145, −1480), build **Austrvarða** (East Beacon): a **stacked dry-stone cairn about 40 m tall**, tapering, in the courses of a real Shetland broch or Faroese varða, with a timber walkway spiralling round it and an **iron fire-basket** on top. It is a single squat, wide-based cone. It holds nothing.
  - **Austrvarða has been cold for a hundred years.** Mór lights it the night Tóki reports a summer-guest at the Shoal (Ch I's hook).
  - **Lower the west headland**, at about (−205, −1480), to a low **turf skerry** with a **naust** (a stone-and-turf boathouse) on it: **Vestrnaust**.
- **Klakkr** ("the lump"), the craggy stack at (205, −2060), was the Great Rock. Re-theme it: lower its saddle, put sheep-walls and fish-drying racks on its ledges, and add a **lookout hut** on top. The village does not climb it.
- **Houses.** Cut the `stilt` house count in `berklayout.js` by **80%** (from about 105). Replace them with **turf houses on terraced garths** (walled home-fields) stepping up from the shore.
- **Fjallskáli** ("the fell-hall"), Sǫlvi's hall, moves **300 m west**, from (−20, −2790) to about **(−320, −2790)**, off the axis of the stair, so the harbour approach does not frame the hall. Break the single monumental front into a **cluster**: a hall, a byre and a smithy round a stone-walled yard, with turf roofs that let the hall settle into the slope instead of looming over it.
- **Skálastigr** ("the hall stair") at (−70, −2378): keep the climb, but make it a **switchback path of laid flagstones with sheep-gates** that bends west to the moved hall, not a grand staircase.
- **Varðfell**, the mountain behind the village at (−60, −3480), is **Mór's beacon hut**, her **small cairn** (lit every spring for fifty years) and her **deed-post** (a carved tally post).
- **Lækr** ("the burn") is the stream falling into the cove.
- The three squares are **Naust-torg** (shore, 84, −2330), **Klakkr-torg** (333, −1647) and **Brunnr** ("the well", −426, −1976).

### 4.3 Climate and time as story tools
- **The day.** 48 real minutes.
- **Chapter calendar.** The sun's path is set per chapter through the `Declination` property on `ADragonSky` (DragonSky.h; currently a fixed 18°):

| Part | Date | Declination | Nights |
|---|---|---|---|
| Prologue | late March | **−2°** | Real dark; long blue dusk |
| Act I (I–V) | June | **+20°** | **No real dark.** A bright white night. Night-stealth beats (Ch II, Ch IV) rely on **overcast, sea fog and rain**, not darkness or stars |
| Act II (VI–VIII) | mid-August | **+10°** | **2–3 h of real dark** a night. Stars are back |
| Act III (IX–XI) | late September | **−2°** | Long nights, aurora. The **snow line and the cold band creep south** through the act |

- **Fog** comes on mornings between 04:30 and 08:00, and sits in the Kettle's pit on still nights. It hides him **and** the net-boats.
- **Storms** ground the Tithe's torsion slings but swamp fishing boats, which means more people to rescue and more Regard.
- **Rain** washes out scent, kills henbane smoke and wets his wings.
- **The cold band** (z < −9000 in Acts I–II, creeping south in Act III) is where white bears and drift ice live, and where the Act III voyage goes.
- **Aurora** is introduced for Act III nights, the autumn coming on. The Thing is called at the turn of the season.
- **The cloud deck** starts at **1,200 m** (`DragonSky` `LayerBottomAltitude` = 1.2 km). Losing a falcon "in the cloud" means climbing above 1,200 m.

---

## 5. Cultures and factions

### 5.1 The islanders (*Brimverjar*, "surf-dwellers")
- **Who they are.** Norse settlers mixed with Gaelic incomers and some older families. They farm sheep, fish herring and cod, fowl the bird cliffs for eggs and birds on ropes, and cut turf and peat.
- **Law.** A local **Thing** (assembly) has met at midsummer for generations. The old Law Rock was on Varðey, but it has crumbled. Disputes now go to the headman, and the king's reeve overrides him.
  - A Thing is called by a **þingboð** (a *boð*, or *budstikke*): a carved summons-stick passed from farm to farm and island to island. Each household that receives it must carry it on.
  - **Þinghelgi**, the Thing-peace, is real law and older than the King's: **drawing blood at a sitting Thing outlaws the man who does it, even a reeve.** Taking goods by force at a sitting Thing is the same crime. This is why Þrándr comes to the Thing with nets and smoke, never swords (Ch XI).
- **Belief.** Old custom with a few Christian crosses carved beside it. Mór's grið for the summer-guests is the oldest law still remembered and the least obeyed.
- **The pressure.** Two failed herring years have left households in debt to Kaupangr merchants. The king's hide-tax falls due at the end of summer.
- **Dress, for AAA detail.**
  - Undyed grey and brown wadmal, with blues and reds from woad and madder for the better-off.
  - Sealskin boots, sheepskin over-capes, knitted *nálbinding* caps and mittens.
  - Soapstone spindle whorls at the women's belts, and horn spoons.
  - Fishermen wear tar-blackened leather oilskins, and fowlers wear rope harnesses with iron rings.
- **The Gaelic households** of Inis Chaorainn and Inis Ghiuthais wear brat cloaks with ring-pins and lichen-dyed crotal brown, speak Gaelic at home and have their own songs about the summer-guests.

### 5.2 The Tíund ("the Tithe")
The chartered live-capture company. See §6.

### 5.3 Regard: how each island sees him
- **A Fear ↔ Kin value** is held for each **community**: Varðvík, Skarfasker, Hagey, Sætrey's herders, Kaupangr, the Gaelic south-west, Hrímey's winter crofts, Hjallnes and the Tithe's own harbour families at Ketill.
- **What moves it:**

| Moves toward Kin | Moves toward Fear | Mixed |
|---|---|---|
| herding herring into a cove | raiding racks | knocking down Tithe men in front of villagers |
| towing boats | sparking near people | |
| carrying the midwife | flat-out passes over roofs | |
| putting out heather fires | being seen to panic livestock | |
| freeing snared animals | | |
| being **seen** landing calmly | | |

- **Ketill's harbour families** can be won before Ch VIII on the main path: **Kolbeinn's rescue at Fuglabjarg (Ch VI) counts for Ketill**, because his crew are Ketill men. Side routes are **Storm Fleet** rescues of Ketill-registered boats (§9) and one **Ketill harbour-children** beat (barks 17 and 39).
- **It changes behaviour, not just a number:**
  - **Fearful islands** bar doors, light beacons **for** the Tithe, sell his roost and refuse him fish.
  - **Kin islands** leave fish on the skerry at Kerlingin's foot and on their cairns, **lie to catchers**, feed false sightings to the stick-wall (§6.5), douse Tithe beacons, and in Act III answer the boð by putting their boats out.
- **Word-boats.** News travels by boat. Small gossip færings sail real routes between islands, and a deed reaches the next island minutes later. A fearful rumour can be **intercepted**: drop its sail with a buffet, or tow the boat home so the crew arrives having seen something else.
- **Witnesses.** Named people he has helped come to the Thing in person (Ch XI).

### 5.4 Mór's deed-post and chart
- **The deed-post.** On Varðfell, Mór carves a small scene into her beacon post for each notable deed: the herring driven in, the boat towed, the fire lit. The post already carries fifty notches, one for each spring she has lit her cairn. It is visible in the world, it is read at the Thing, and it is the island's half of the journal.
- **Mór's Chart is the world map**, an old calfskin chart of the cairn chain that she keeps in her hut. It fills in two hands:
  - **Prologue to the end of Ch I: charcoal.** Before Mór knows he exists, the map is bare hide filled in only by **his own flight**, as a soft charcoal smudge with no labels, no symbols and no objective markers.
  - **From the end of Ch I: ink.** The night Tóki reports him at the Shoal, Mór's ink takes over. The hand-over is a visual beat: a small inked cairn-with-fire appears on Austrvarða's headland, and her ink spreads out along his charcoal tracks, naming the places fishermen have seen him. From then on, fog of war lifts in **ink, not pixels**.
  - Stolen Tithe charts and code-sticks paste in beacon routes and trap lines in a different, cleaner hand on hide.

### 5.5 The King's levy (Act III)
Þrándr's force:
- **Three warships**, the snekkjur *Hlekkr* ("chain-link"), *Taumr* ("rein") and *Gjǫld* ("payment").
- **Torsion net-casters** on deck mounts, and royal hirðmenn in blue-dyed wool over mail.
- **No deck cages, no ice armour.** The levy carries a plain oak crate for the catch, to be built on arrival.
- The hirðmenn carry swords, but under **þinghelgi** (§5.1) not one is drawn at the Thing.

---

## 6. The hunters: the Tíund

### 6.1 What it is
- **Charter.** The Tíund is a chartered live-capture company. It collects the **King's tithe of living wonders** from the edge of the world: gyrfalcons, white bears, walrus and the occasional sea eagle. Norse kings really prized live white bears and gyrfalcons as gifts and tribute.
- **The first rule** is cut into the lintel of every Tithe hall: **"Ekki blóð á veiði." "No blood on the catch."** A hurt animal is worth nothing to a king, and a dead one is worth less.
- **Manned tribute only.** The King accepts a living tribute only when it is **manned**, sworn on a **manning tally**: a falconer's oath-stick that carries the mark of **the austringer who kept the watch**. Without a sworn tally a catch is not tribute, only **plunder**, and plunder taken at a sitting Thing breaks þinghelgi (§5.1). This is the legal key of the finale (Ch VIII, Ch XI).
- **Ketill** has been the Tithe's falcon-and-bear station for years: its mews, bear pen and rope-walks are old. **Only the dragon commission is new.** A Kaupangr trader saw something huge and dark off Kistan last autumn; the report reached court, and the King wants it. The Tithe arrives in the spring of the game with one measuring crew and a commission.
- **Hire.** The company is about 140 people with families at Ketill's harbour village. Most come from one indebted mainland fjord, along with island fowlers hired by the season for their rope-work.
- **Its sign is a falcon's hood**, a leather hood shape stamped on shields, sleeve-patches and crates. Crews call themselves *hettumenn*, "hood-men."
- **Its method is falconry.** You don't break a hawk; you **man** it. You watch it, wait it out and keep it awake night after night until it takes meat from the glove. Ragnfríðr's part is the watching and the patience; Ásdís supplies the smoke.
- **The Tithe has never caught a brimdreki** and has never hunted one. It is not the reason his kind is gone.

### 6.2 Ranks

| Rank | Old Norse | Who | Role |
|---|---|---|---|
| Tithe-master | *tíundarmeistari* | **Ragnfríðr Hettan** | Commands, keeps the **stick-wall** |
| Hand of nets | *nethǫnd* | **Kolbeinn Netsmiðr** | Net-lags, fleyg-slings, harpoon boats, the Great Mew |
| Hand of hounds | *hundhǫnd* | **Gauti Hundr** | Hound-men, scent, trap lines |
| Hand of smoke | *reykhǫnd* | **Ásdís Reykja** | Smoke-men, beacon-ward, lanterns, the sleeping-draughts |
| Austringers | *haukmenn* | **Ylva** (apprentice) and three more | Falcon spotters |
| Lag-leader | *lagsforingi* | named per crew | Commands a six-person net-lag |
| Hood-men | *hettumenn* | the rank and file | |
| Wrights and smiths | *smiðir* | | Cages, the Mew, sling frames, jesses |

### 6.3 Look: the detail bar, original design
The reference image sets the **level** of detail (layered materials, wear, straps, rivets). These are the Tithe's own designs. **No horned helms, no full-face iron masks and no studded leather** on anyone.

- **The silhouette is fishermen turned catchers.** Wet, practical and heavy: a man in rope and hide, not a soldier.
- **Head.**
  - A rounded **iron cap** (spangenhelm or one-piece) with a **mail curtain** at the neck, blackened with soot so it doesn't flash.
  - Or a **sealskin hood with a stitched falcon-hood crest**.
  - Smoke-men add a **wet felt smoke-mask**: a thick grey felt bag over the lower face with a horn breathing-spout, and a strip of glass-less slit for the eyes. It is the faction's signature silhouette.
- **Body.**
  - **Walrus-hide** jerkins, boiled and laced in panels over a **quilted wadmal coat**.
  - Mail shirts only on lag-leaders and Hands.
  - **Rope-guard sleeves**: forearm sleeves of oiled walrus hide **wound tight with cord**, scuffed white by rope. No studs.
  - Every man has rope burns on his palms.
- **Kit.**
  - **Net-sinkers** (soapstone loom-weights) on a belt bandolier; coils of walrus-hide line at the hip.
  - A folded **fleyg-net** on a forked throwing pole.
  - A cow-horn signal horn with carved stops.
  - A knotted **measuring cord** for the lag-leaders.
  - Sealskin drogue floats slung on the back.
- **Footwear.** Sealskin boots with walrus-hide soles, and iron crampons for the cliff crews.
- **Wear and story.** Salt-stains, tar, singed edges where a spark has passed, and hood stamps half-scrubbed. Each lag sews its own colour of wool tab to the hood patch: the *Rauðlag* (red), *Grálag* (grey) and so on.

### 6.4 Gear and capture methods
Each piece of gear is a gameplay toy with counterplay. The Tithe's **signature tool is the fleyg-net sling**, the fowler's net turned on a dragon.

| Gear | What it does | Counterplay |
|---|---|---|
| **Fleyg-net slings, hand-thrown** (a weighted fowling net of tarred hemp, folded on a forked pole and flung open) | The net blooms in the air with a readable snap of cloth. A hit **drapes and clings to a wing**, adds Bind and forces a glide | Barrel roll, spark the net in flight, waggle to shake it off |
| **Fleyg-net frames** (torsion swivel frames on headlands and decks that throw a larger fleyg-net at about **60 m/s**) | Long range, with a **long telegraph**: the crank-ratchet winds for several seconds before the throw | Break line of sight, or fire at the frame (the skein jams) |
| **Throw-nets** (tarred hemp, lead sinkers) | Ground and low-level capture | Spark to split, or bite through (it takes time) |
| **Drop-nets** (hung from spars or between masts) | Stretched across gaps he uses and over the boil-sites he fishes | Spot the glint at dawn and dusk. Knife-edge through, or burn a spar line |
| **Net-curtains** (doctrine) | Strung across fjord mouths and stack gaps | Fly over, under (at sea level) or burn the anchor ropes |
| **Barbless spade-harpoons** (thrown from færings) | The head tangles in the wing webbing. The line runs to a **sealskin drogue float** that drags in the water and tires him | Climb hard to snap the line, spark the line, or dive to free the head |
| **Windlass lines** (Act III) | A harpoon line to a deck windlass: tug-of-war | Fly *toward* the ship to slacken it and spark the line; Strain risk |
| **Henbane smoke** (Ásdís's pots, rafts and vents; henbane, bog-myrtle and poppy-straw) | Adds Weariness, blurs the screen edges and slows wingbeats | Climb above it, fly into rain, dive, use vent updrafts upwind |
| **Gyrfalcon spotters** | Belled birds circle above him and **mark** him for crews within 2 km | Lose them in cloud (above 1,200 m), fog or canopy. A spark near (not at) a falcon flushes it home |
| **Elkhounds** | Follow a **scent trail** that decays on the map | Water, surf, streams, steam and rain break it |
| **Lure-beasts** | A tethered seal pup crying on a beach inside a hidden net ring | Spot the ring pattern from altitude. Cut the tether from the edge |
| **Bell-lines and ash-beds** | Trip-cords with bells across gullies; sifted ash on paths shows tracks | Fly over, or sweep the ash with a wing |
| **Beacon relay** | A sighting lights fires headland to headland toward Ketill | Outrun it to the next cairn and douse it (dive, then shake spray over it) |
| **Wet hides** (doctrine) | Water-soaked ox-hides on frames. Crews stand behind them and shrug off sparks | Flank them, or wait for the hides to dry in sun or wind |
| **Straw decoys** (doctrine) | Straw-and-sailcloth dragons on poles that draw his sparks | Look twice: decoys don't breathe |
| **Lanterns on chains** (doctrine) | Fire-baskets hung from iron chains that a spark cannot blow out | Cut the chain post, or drop a wet sail over them |
| **Net-casters** (levy only) | Torsion engines that throw weighted nets 300 m | **Jam the engine**: spark the torsion skeins, or shove the frame **outward** off the rim's sea side. Crews go down, never killed |

### 6.5 The stick-wall: the adaptive director
- **The object.** Ragnfríðr's **stick-wall** (*keflaveggr*, from *kefli*, a rune-stick) is a wall of **notched rune-sticks**, like the merchant tallies found at Bryggen: **one stick per sighting**, cut with place, hour, height and what he did, and **pegged on a great sealskin chart** that covers one wall of her hall on the knoll at Ketill (13131, 17632). Clusters of sticks show:
  - a **sighting heat-map** of where and when he has been seen;
  - his **favoured hours** (day, dusk or night);
  - **roost candidates**, ranked by spoor;
  - his **habits**: roll rate, typical altitude, spark rate, landing rate and fishing grounds (boil-sites).
- **Reading it.** Perched at her hall's open door at night, the player can read the wall. The HUD's **Tithe Intel** panel mirrors what he saw.
- **Doctrines.** Crossing a threshold unlocks a **doctrine**. It arrives in the world **two in-game days later**, because news travels by boat, and a supply knarr is seen carrying the gear. Six doctrines:

| If he… | Doctrine | In the world |
|---|---|---|
| hunts mostly at night | **Lantern Season** | Chained fire-baskets, hounds working after dark, torches on every patrol |
| relies on gaps and speed | **Curtains** | Net-curtains across the gaps and fjord mouths he uses most |
| rolls to dodge | **Bracketing** | Frames and throwers fire in offset pairs |
| sparks freely | **Hides and Straw** | Wet hides and straw decoys |
| keeps one roost | **Dawn Raid** | Smoke-rafts and climbers at his lair at first light. **Disabled until after Ch VIII**, so Ch VII's capture belongs to Tóki alone |
| stays unseen | **Lures and Silver** | Lure-rings across islands, plus a silver bounty for sightings (it pressures fearful islands) |

- **Counterplay: foul it.** The wall is only as good as its sticks. He can **lay false sign**: drag decoy wing-marks across beaches he never uses, and let Kin islands feed **false sightings** to Tithe men through their word-boats. Fouled sticks point the wall the wrong way: crews row to empty beaches and doctrines go up in the wrong places (curtains across gaps he never flies). Gauti's hounds are not fooled by marks with no scent on them.
- **Caught fouling it twice**, the false sticks are traced to Ylva's tallies, and she is blamed (Act II).
- **Burning the wall** is kept for Ragnfríðr herself, in Ch X.

### 6.6 Escalation: Reach
**Reach** is the Tithe's presence on the map, measured per island and shown as hood-stamps on Mór's Chart.

| Tier | Name | Unlocked by | What appears |
|---|---|---|---|
| 0 | Rumour | start | Nothing. One measuring crew. |
| 1 | Measuring | Ch III | Measuring camps, trap lines, falcon patrols |
| 2 | The Set | Ch V | Lure-rings, fleyg-frame posts, beacon relay, net-camps; free-roam hunts |
| 3 | The Drive | Ch VII | Map-wide drives, smoke-rafts, harpoon færings, doctrines at full strength |
| 4 | The Levy | Ch IX | Warships, net-casters, a blockade, beacon chain under royal men |

- **Taken destinations** follow §3.5: a knarr's net-pen or a cage cart before Ch VII; the Great Mew is added after Ch VIII.
- **Dismantling Reach** is side content: freeing snared animals, cutting trap lines, burning net-camps when they are empty, and seizing beacon posts. Story beats push Reach back up.
- **Gauti's Hunt.** When the Tithe's resolve is high, Gauti stalks him personally with Hríð, Él and Þoka across islands. It is a recurring duel. Losing the dogs in Brennisteinsey's steam or in surf over the drowned reefs ends that day's hunt.

### 6.7 Strongholds, camps and ships
| Place | What it is | Toy |
|---|---|---|
| **Ketill (the Kettle)** | The caldera works. Harbour village on the pad (13124, 17710) and Ragnfríðr's hall, with the stick-wall, on the knoll (13131, 17632), outside the pit. On the pit floor (39 m, inside a 470–540 m rim): the **Great Mew**, the falcon mews, the white-bear pen, rope-walks with their tar-boilers, sling yards, cooperages and 16 braziers. The spiral road climbs four terraces, three gullies lead in, and the supply channel, **Sundit**, cuts through the rim to the sea south-south-west. | The Ch IV recon, the Ch VIII captivity and the Ch XI Thing-field |
| **The Great Mew** | A cage of oak and iron bands built to his measured size (**thirty ells**, wingtip to wingtip; see Ch III), with a hood of **tarred sail-leather**, **iron jesses** for his legs and a **wing-hobble** (a hide strap round the wing-roots). Its door has been widened twice. Torn down for timber before Ch XI, and the Law Rock stands where it stood. | Captivity sequences |
| **Measuring camps** | A lean-to, a clay-cast table, measuring cords and a pole frame marked in ells | Read sign, steal casts |
| **Net-camps** | A tent line, rope-walk, net racks, fleyg-frame and signal horn | Burn the nets (empty camp only), free the lure-beast |
| **Beacon posts** | A cairn with a fire-basket, a watch hut and a horn | Douse it, seize it, light false codes (§9) |
| **Smoke-rafts** | Log rafts with clay smoke-ovens, rowed upwind | Capsize the oven (not the raft), or outclimb |
| **Harpoon færings** | Six-oared boats with a harpooner in the bow and drogues | Lose them in the skerries |
| **Net-knarrs** | Supply and net ships with spars for drop-nets, and a net-pen in the hold | Burn a spar line; they can't follow into reefs |
| **Kaupangr depot** | The rented store-house and resupply quay | Sabotage supply: sink the cargo, not the crew |
| **Jaðarey northern camp** | A winter net-camp for walrus and bear | Act III approach |

---

## 7. Cast

Ten named people, plus their animals. Ages are in years. Eight are **hero characters** at the full detail bar; Ásdís is mid-tier and Gormlaith is side content (§14).

### 7.1 Mór, beacon-keeper of Varðvík
- **Name.** Gaelic *mór*, "great," and for once the name is literal: she stands a head above most men in Varðvík. Her full name, *Mór inghean Fhinn*, she uses only at the Thing.
- **Age.** 71.
- **Look.**
  - About **1.80 m and broad-shouldered**, with an oarswoman's back. A deep **wool hood dyed red-brown with crotal lichen**, frayed at the edge and pinned with two **walrus-ivory pins** carved as seals.
  - A layered wadmal kirtle under a sheepskin over-cape, and sealskin boots bound with thongs.
  - **Hands black to the wrist from beacon tar**, cracked at the knuckles. **Deaf in her left ear**, so she turns her head to listen. A gap-toothed grin.
  - Her **tar-pot** is a soapstone pot on a rope, worn over her shoulder. She **rows her own færing**. Her count of spring firings, **fifty**, is notched on her beacon post on Varðfell.
- **Voice.** Dry, sly and rhythmic. She talks to him like an old neighbour, loudly, because of the ear. She sings in Gaelic when she thinks nobody is listening.
- **Want.** She keeps the last fragments of an older law. She has lit her **small cairn on Varðfell** every spring for fifty years with nothing to see it. **Austrvarða**, the great harbour cairn, has been cold for a century. The night Tóki comes in from the Shoal saying he saw a summer-guest, she rows across the harbour and lights it. She wants to be wrong about how the old songs end, which is in a cage.
- **Arc.** Keeper of a dead custom → the first to answer him (lights Austrvarða, Ch I hook) → the one who names him (Ch II) → the one who cuts the boð and calls the Thing (Ch IX) → speaker at the Law Rock (Ch XI). **She never touches him.** In the whole game she asks for one thing: to ride with him to Hrímey (Ch IX).

### 7.2 Sǫlvi Hersir, headman of Varðvík
- **Name.** Old Norse *Sǫlvi*, "the sallow one"; *hersir*, a local chieftain.
- **Age.** 46.
- **Look.**
  - Broad and thick-necked, with **hands chafed raw by salt**. A brown beard going grey at the chin, cut square.
  - A blue woad-dyed tunic over a linen undershirt, a fox-fur collar, and a belt with a bronze buckle worn smooth.
  - A **silver arm-ring** he wears only when the king's men come, and takes off as soon as they leave.
  - A **split tally-stick** of the village's debt always in his belt. The Tithe holds the other half.
- **Voice.** Slow and careful, a man who counts before he speaks.
- **Want.** Two herring years have failed and the king's hide-tax is due at the end of summer. The Tithe offers to pay it in exchange for **watch**: Varðvík will light Austrvarða and sound its horns for the Tithe at every sighting. He isn't cruel. He is counting mouths.
- **Arc.**
  - He sells the village's watch (Ch II). From then on, in Act I, Austrvarða burns **for the Tithe** whenever Varðvík sees him.
  - He watches his village fed through the blockade by the animal he sold (Ch IX).
  - At the Thing he speaks last. Which way depends on Varðvík's Regard. **His Kin answer is wordless:** he snaps his half of the debt tally across his knee at the Law Rock and sits down.

### 7.3 Ragnfríðr Hettan, Tithe-master
- **Name.** *Ragn* (the counsel of the powers) and *fríðr* (fair, at peace). Her byname *Hettan*, "the Hood," is given because she hoods everything: falcons, lanterns, her own feelings.
- **Age.** 48.
- **Look.**
  - Tall and spare. Dark braids with the first grey, wound under a **dark felt cap** with a gyrfalcon's tail-feather.
  - A **sealskin cloak** fastened with a plain iron penannular brooch, over a short **mail byrnie** on a quilted coat.
  - Her **left gauntlet** is thick elk-hide scored white by thirty years of talons, with the thumb re-sewn three times. A small leather pouch of meat-strips hangs at her hip, and a silver whistle on a cord.
  - Weathered skin, a sharp nose and pale, unblinking eyes.
- **Fǫnn** ("Snowdrift") is a **white gyrfalcon**, always on her fist and belled.
- **Voice.** Brisk and practical, impatient with fools and endlessly patient with birds. She watches more than she talks.
- **Want.** She has carried forty-one living tributes across the whale-road. **Two she could not get across: she let them go at sea, and she remembers both their names.** Her bond to the King's court ends with the forty-second tribute, and **the King has promised her a steading of her own** on the mainland: land, a hall, an end to ships. She also believes a lone wild thing is safer in a mews than among frightened people, and the game **shows** her case before it answers it (Mýrey, Ch VI beat 0).
- **Method.** Watching and patience. She reads the stick-wall, waits, and lets the quarry tire. The smoke and the sleeping-draughts are Ásdís's craft, not hers.
- **Arc.**
  - Teacher (Ch IV) → hunter (Ch V–VII) → keeper (Ch VIII).
  - Doubt: Ylva's refusal to swear the manning tally.
  - Turn (Ch X): she sees him **come back of his own accord**, again and again, to light a ship's way, which no manned bird does. She hands Ylva the knife to cut the tribute loose, voids Ylva's bond, and burns the stick-wall.
  - The finale (Ch XI): she states the law that there is no sworn tally, and she unhoods Fǫnn and throws her into the sky, the first bird she has ever let go.
- **Never says or implies** she has taken others of his kind.

### 7.4 Kolbeinn Netsmiðr, Hand of Nets
- **Name.** *Kol* (coal) and *bein* (bone); *netsmiðr*, "net-smith."
- **Age.** 44.
- **Look.**
  - A huge, quiet man, about 1.95 m. A shaved head under a **rounded iron cap with a riveted brow-band and a mail curtain** to the shoulders.
  - A **wet-felt smoke mask** hanging at his throat, pulled up in smoke.
  - A **walrus-hide** jerkin in laced panels over a quilted coat, and **rope-guard sleeves** of oiled walrus hide wound with cord.
  - A **bandolier of net-sinkers** (soapstone loom-weights), each one incised with a tally mark, and a **knotted measuring cord** wound round his left forearm.
  - Rope-scarred palms and a broken nose set crooked.
- **Voice.** Few words, low, with a precise mind for numbers. He speaks to his niece more softly than to anyone.
- **Want.** The Tithe holds his sister's household's debt, and he stood surety for it. His **niece Ylva** is bonded to the Tithe until it is paid. He means to work the bond off with this one catch and take her home to her mother. He built the Great Mew to Gest's measurements.
- **Arc.**
  - Measurer (Ch III) → catcher (Ch V) → falls at Fuglabjarg (Ch VI).
  - If saved, he is square with Gest and loosens a pin (Ch VIII). If not, he is the levy's best guide (Ch IX), until Ch X's ice, where he stands aboard *Byrðr* as Ylva's guard and watches Gest guide the ship home by fire. That is his shame.
  - At the Thing, he **sets his net down**.

### 7.5 Ylva Hallsdóttir, apprentice austringer
- **Name.** "She-wolf." Her father Hallr's debt bonded her to the Tithe; her mother is Kolbeinn's sister.
- **Age.** 17.
- **Look.**
  - Lean and wiry. **Hair hacked short with a knife.**
  - A **right gauntlet** too big for her, scored by talons and re-sewn in her own clumsy stitches.
  - **Falcon bells sewn to her sleeve** so her master always knows where she is.
  - A grey hood with the Tithe stamp and a red lag-tab, and a **hawking bag** with a lure and a coiled creance line.
  - Sealskin boots too big for her, inherited.
- **Voice.** Clipped and defensive. Bursts of honesty she regrets.
- **Want.** Ragnfríðr took her in at nine against her father's debt. Ylva has wanted her master's approval ever since, and manning Gest is meant to be her masterwork.
- **Key difference from the trope she must never become:**
  - She **never cuts him free**, never rides or flies with him, never touches him, and never becomes his companion.
  - Her heroism is **honest testimony**, given quietly. In Ch VIII, at the **tally table** with nobody but Ragnfríðr in front of her, she **refuses to cut her mark on the manning tally**, the falconer's oath that a bird is manned. The reeve's envoy, at the door, overhears.
  - She is **seized for defying the King's business**, then held as a thief if the falcons were freed.
- **In Ch IV** she is the one who **does** shout, sending Fǫnn up. She is competent, and the hunt is real.
- **Arc.**
  - Rival (Ch IV) → keeper (Ch VIII) → truth-teller (Ch VIII) → prisoner (Ch IX–X) → free of her bond (Ch X).
  - In the Peace epilogue she is the first new **beacon-warden** of Varðvík. She lights the cairns instead of hooding anything.

### 7.6 Tóki Ekkjuson, fowler of Skarfasker
- **Name.** *Tóki*, an old Norse nickname-name; *Ekkjuson*, "widow's son." Nobody calls him by his father's name, because nobody knows it.
- **Age.** 19.
- **Look.**
  - Thin and freckled from wind, with salt-white eyebrows. A **fowler's rope harness** of plaited hide with an iron ring, and **rope-burned palms**.
  - A patched sheepskin, a long **fowling pole with a horn-hooped net**, a basket of gull eggs on his back, and bare feet on the cliffs.
  - He sails a **small sail-færing** of his mother's, which carries him anywhere within about 20 km of Skarfasker.
- **Voice.** Quick and joking, a little too eager. He talks to the dragon from a safe distance, constantly.
- **Want.** His mother's croft on Skarfasker is mortgaged to a Kaupangr merchant, and the Tithe offers to buy the note.
- **Arc.**
  - **Ch I:** he is the fisherman who sees Gest at the Shoal, and his report is what makes Mór light Austrvarða.
  - From then on he leaves fish and gull eggs on the rocks below the lair and talks to Gest from his boat. The player will like him.
  - **Ch VI:** he is among the hired fowlers on Fuglabjarg's ropes, and he is the one who **won't** swing his net.
  - **Ch VII:** he sells the Tithe the only thing it can't get without him: **the fish**. The basket he leaves below the lair is laced with Ásdís's henbane, and that is what makes Gest's sleep unbreakable.
  - **Redemption** (Ch IX): if Gest drops his færing's sail with a wing-buffet and tows him home, not exposing him to the levy, Tóki goes home ashamed. Skarfasker then answers the boð first, and in Ch XI the Skarfasker boats come.

### 7.7 Þrándr the Reeve
- **Name.** *Þrándr*, "thriving."
- **Age.** 38.
- **Look.**
  - Neat, clean-shaven and narrow, with cropped dark hair. **Blue wool over a fine mail shirt**, a red-bordered cloak and a silver-mounted sword he has never drawn.
  - **Wax tablets on his belt**, among them the **royal warrant** for the catch; a bone stylus behind his ear, ink on his fingertips and good boots.
- **Voice.** Cold, polite and impatient. He uses the King's "we."
- **Want.** To bring the King a living omen before the autumn ice closes the sea-roads, or be ruined at court. He is not sadistic, only in a hurry, and he does not believe in patience.
- **Arc.**
  - Arrives (Ch IX), overrules Ragnfríðr, holds Ylva for defying the King's business and blockades Varðvík.
  - Ships Ylva and the tribute north-about (Ch X).
  - Springs the Thing ambush with nets and smoke, never swords, because of þinghelgi (Ch XI).
  - Loses his warrant in the ambush. **Gest decides what becomes of it** (Ch XI beat 6, §10.5). Nobody falls.

### 7.8 Gauti Hundr, Hand of Hounds
- **Name.** *Gauti*, an old Odin-name; *Hundr*, "Hound."
- **Age.** 55.
- **Look.**
  - Grizzled and barrel-chested, with a bushy grey beard braided at the tip. A **wolf-grey cloak of shaggy wadmal**, a **cow-horn on a thong**, and a **crooked, twice-broken forefinger** that he points with.
  - Mud to the knees, a pouch of dried liver, and a hazel walking-pole.
- **His hounds** are three grey Norse elkhounds: **Hríð** ("Squall"), the leader; **Él** ("Sleet"), young and stupid; and **Þoka** ("Fog"), the quiet one who always finds him.
- **Voice.** Gruff and comic. He talks to his dogs more than to people.
- **Want.** He secretly admires the quarry. He wants the best hunt of his life, and does not want it to end in a box.
- **Arc.**
  - The comic voice of the Tithe and the recurring personal hunt (§6.6).
  - In Ch VIII he leaves the **gully gate** unwatched to "walk the dogs," if Regard is high enough in the Tithe's own harbour village.
  - At the Thing he **whistles his dogs off**.

### 7.9 Ásdís Reykja, Hand of Smoke
- **Name.** *Ásdís* (god-woman); *Reykja*, "of the smoke," a byname.
- **Age.** 40.
- **Look.**
  - Short and broad-shouldered. **Hair bound in a scorched linen wrap.**
  - A **grey felt smoke-mask** with a horn spout, usually pulled down over her face, and red-rimmed eyes when it's up.
  - A leather apron over walrus-hide, a satchel of herb-bundles (henbane, bog-myrtle, poppy-straw) and burn-mottled forearms.
  - An iron fire-steel and flint on a chain.
- **Voice.** Practical and wry, a craftswoman proud of her recipes.
- **Want.** To do the job well and go home rich. She is the Tithe's engineer of drowsiness: smoke-rafts, smoke-ovens, the beacon-ward, and the henbane draught in Tóki's basket.
- **Arc.**
  - She engineers the Ch VII smoke trap and doses the fish.
  - Her smoke-men drill the horn and smoke codes on Varpa, where Gest can learn them by perch-and-listen (Ch IX, §9).
  - At the Thing she refuses to smoke the crowd: *"I make smoke for beasts, not for neighbours."* Þrándr's men do it anyway. That refusal is her whole turn; she is not a witness.

### 7.10 Gormlaith, midwife of Hagey (side content)
- **Name.** Old Irish *Gormlaith*, "illustrious princess." The name is grander than she is, and she knows it.
- **Age.** 52.
- **Look.**
  - Tall and red-cheeked, with greying red hair in two thick plaits. A **brat cloak in crotal brown** pinned with a bronze ring-pin.
  - A linen apron and a **birch-bark satchel** of herbs and linen strips, and strong hands.
- **Voice.** Gaelic-first. She swears colourfully (*"A Dhia!"*) and laughs with her whole body.
- **Want.** To get where babies are being born, storms or no storms, and that means crossing sounds in weather no boat will take.
- **Arc.**
  - The heart of the **passenger-comfort** side missions. Gest carries her in a creel across a sound in a storm (§9).
  - The voice of the Gaelic households. At the Thing she brings the south-west isles, or doesn't.

### Animals with names
- **Fǫnn**, Ragnfríðr's white gyrfalcon.
- **Hríð, Él and Þoka**, Gauti's elkhounds.
- **"The Bishop"**, the great black-backed gull who rules Mávastakkr and mobs everyone.
- **Bjǫrnunginn** ("the bear-cub"), a white-bear cub on an ice floe off Kópey.
- **The white bear** in the Kettle pen, named **Bersi** ("bear") by the hood-men.

---

## 8. Chapter outline

The main path takes **about 10 hours** (about 8.5 h for a focused player), plus **4–6 hours** of side content. Free flight is available between every chapter, and no island is ever closed. Cutscenes run under 60 seconds, can be skipped by holding a key, and show only what *people* do.

---

### PROLOGUE: The Coffer (about 15 min)
- **When.** Late March (declination −2°).
- **Where.** A **rock-shelter under an overhang** high on the sheer east face of **Kistan**, at the end of winter.
- **New.**
  - **Place:** Kistan.
  - **Verbs:** walk, climb, inspect, launch.
  - **Relationship:** none, which is the point.
- **What happens.**
  1. **Waking.** He wakes from winter torpor under the overhang, frost on his hide, ribs showing. The cold blue light past the lip is the only light. There is no HUD.
  2. **The shelter.** The player walks him: heavy, stiff, claws scraping. He shakes off frost, drinks from a seep, and climbs a ledge to a hollow where a **fallen picture stone** lies half-buried. It is weathered beyond the old islanders' reach and shows a ring of tally-barred wings above a boat and a cairn with fire on it. He looks at it the way an animal looks at something familiar.
  3. **The turn.**
     - The overhang looks out east over the sea. A horn sounds far away, **a shieling herd-horn on Lyngey**.
     - **Then a second horn answers it from another island.** In all his winters here he has heard one at a time. Two means people talking to each other across the water.
     - His neck comes up, upright, and the nictitating membrane flicks once.
  4. **The drop.** He climbs to the lip. Below is a 260 m wall to the surf. The camera holds on the fall: wind noise, the cliff blurring past. **The wings snap open** 30 m above the water, and the HUD fades in for the first time.
- **Set piece.** The first dive off Kistan, and the glide out over a grey sea toward far white ice (Hvítserkr).
- **Ends.** The flight takes control. The chart opens for the first time as bare, scraped hide; behind him a **charcoal smudge** follows his path, with no words and no markers. A title card carries the story to June: the herring are coming in.

---

## ACT I: THE GUEST
*June, declination +20°: bright white nights.*

### I. Herring Year (about 40 min)
- **Where.**
  - **Hvítserkr**'s fjords and calving fronts, for the flight tutorial in morning fog.
  - **Síldargrunn** (the Shoal), for fishing, and the beach at **Kerlingin's foot**, for drying.
  - A **lair choice** among Mávastakkr, Snælda and Steðji.
- **New.**
  - **Places:** Hvítserkr, Síldargrunn, his lair.
  - **Verbs:** dive-fish, glide-silent, ride vent and ridge lift, claim a lair, rest and save.
  - **Relationship:** Tóki, seen from a distance.
- **Beats.**
  1. **The ice slot.** Thread the east fjord of Hvítserkr, past the 355 m calving front at (−16384, 2583), as fog burns off. This teaches knife-edge, slips and sinks. The ice calves with a sound **like a thunderclap**, and the swell rolls through the fjord.
  2. **Follow the birds.** No waypoint. From the fjord mouth, a far **gannet raft** is visible on the eastern horizon as a white flicker of diving birds. The open crossing toward it is the player's own, at any speed (flat out takes about 90 s; nothing is listening yet). The scripted **follow** is only the last **10–12 km, about 3 minutes**: kittiwake and gannet streams pick him up off Hagey and carry him in, teaching cruise, glide and ridge lift on the way.
  3. **The herring.** Diving gannets on a **herring-boil** mark the Shoal. This is the signal he learns to follow, and the Tithe will use it against him in Ch V. He learns the **fishing dive** and fills **Fed**, and learns **wet wings** too.
     - A sail-færing is fishing the edge of the boil. **Tóki** stands up in it and stares.
     - Wet and heavy, he lands to dry **on the beach at Kerlingin's foot**, sprawled wings-out in the sun. When he lifts off he leaves **wet wing-drag marks** on the sand, wingtip to wingtip. (Next day, the Tithe's measuring crew reads his span from them.)
  4. **Choose a lair.** "Somewhere high, near fish, out of the westerly." There are three roosts, each with its sleeping cleft (§3.6), and a warmth hint ("lower… closer…") guides with a fallback, so the player never soft-locks.

     | Lair | Trade-off |
     |---|---|
     | **Mávastakkr** | Wooded plateau, near the fish, balanced. Gulls mob him, which is a comic claiming sequence with the Bishop. |
     | **Snælda** | A 250 m needle near Varðey. Safest from people, exposed to every wind, far from the Shoal. |
     | **Steðji** | A 17 m shelf high on a 134 m stack, right by the Shoal and with a view of the Kettle approaches. Exposed: he sees every boat coming, and from Ch V the Tithe's relay fire burns on its lower shoulder, 100 m below his shelf. |

     The choice feeds the stick-wall's roost-finding and sets where Ch VII happens. All three are within reach of Tóki's sail-færing. The Hoard shelf appears at the chosen lair.
  5. **First sleep.** This teaches rest and save.
- **The hook.** At dusk he wakes on his lair. **On the horizon toward Varðey**, on the harbour's east headland, **Austrvarða is burning**. It has been cold for a hundred years. Tóki came in from the Shoal saying he had seen a summer-guest, and Mór rowed across the harbour and lit it.
- **Ends.** The chart hand-over: a small **inked** cairn-with-fire appears over his charcoal on Varðey's headland, and Mór's ink begins to spread along his tracks.

### II. The Lit Cairn (about 60 min)
- **Where.** **Varðvík** in the short bright night, under low overcast and drizzle: the harbour, Klakkr, the roofs, Fjallskáli and Varðfell.
- **New.**
  - **Place:** Varðvík.
  - **Verbs:** **perch-and-listen**, approach gently, steal or fish or herd (three ways to eat).
  - **Relationships:** Mór, Sǫlvi, the village (Regard goes live).
- **Beats.**
  1. **The harbour run** past Austrvarða, burning on the east headland, over Vestrnaust's turf skerry and into the cove. Low over the cove, the village wakes. **Fear** is shown by doors barring and a dog barking. Too much and the alarm bell rings and the chapter's goal moves. He leaves **prints on the shingle** wherever he lands.
  2. **Three ways to eat.** This is the first Regard test.
     - **Raid the drying racks** on Klakkr's ledges. Fast, and it raises Fear.
     - **Fish the Shoal**, about **15.6 km south-south-east**. Neutral and slow.
     - **Herd herring into the cove.** The hardest. The player has to notice the boats idling at the harbour mouth with empty nets, then fly low passes behind the shoal off Gylta to drive it into the cove. Next morning the boats come back full. Kin.
  3. **Perch-and-listen.** Land silently on turf roofs and hear:
     - fishermen arguing about the second failed herring year;
     - a mother telling a child about summer-guests;
     - two boys daring each other to row round Mjóstakkr.
  4. **Meeting Mór.** Wet from the cove and the drizzle, wings heavy, he sees **firelight on Varðfell** and climbs to it. Mór is tending her small cairn on the fell's shoulder. **He has come for the fire, not for her.** He lands to dry his wings at the cairn's heat.
     - The player must **approach gently**: land within 40 m without spooking her (no sparking, no flat-out, a slow walk, neck low), then close to the heat and sprawl wings-out.
     - She has left **herring on the cairn stones**, as she does every spring. It is incidental; he can eat it or not. She does not move toward him. She recites the guest-verse into the dark in Old Norse, then in Gaelic, then says: *"Gestr. That's what you are, and that's what I'll call you."*
     - The first Hoard item is the **lid of her tar-pot**, which she leaves behind. He takes it.
  5. **The hall.** Perched on Fjallskáli's ridge, he overhears Sǫlvi with the elders:
     - the King's hide-tax is due at summer's end;
     - the two failed herring years;
     - a stranger in a hood-stamped cloak, come on a Kaupangr boat, who will pay the tax in exchange for **watch**: Austrvarða lit and horns sounded for the Tithe whenever Varðvík sees him.
     - A hood-man is already out on the shingle with a lantern, **pressing clay into his prints**.
     - Sǫlvi does not say no.
  6. **Village favours open** (side content):
     - a ram stuck on a ledge of Klakkr;
     - a færing caught in a tide-race off Gylta.
- **Set piece.** Austrvarða blazing over the harbour, the dragon's silhouette crossing it, the whole village at the windows.
- **The hook.** From the hall roof he sees a boat leave by night carrying **half of Sǫlvi's split tally** and the clay casts, rowing south-south-east toward **Lundr**.
- **Ends.** Varðvík Regard is set, and Mór's deed-post gets its first carving.

### III. Straight Lines (about 50 min)
- **Where.** **Lundr**: the moor, the forced deep wood and the clearing at (4190, 6953).
- **New.**
  - **Place:** Lundr.
  - **Verbs:** walk-stealth on the ground, **read sign**, **break a scent trail**, inspect gear (**gear-read**).
  - **Relationships:** Kolbeinn, Gauti and the hounds.
- **Beats.**
  1. **Wrong from the air.** He follows the boat's wake. From 300 m up, straight lines cut through the wood: cord-lines and cleared sight-lanes. Nothing in a forest is straight.
  2. **The measuring camp.** He lands. It is a camp for **measuring him**, and every measurement is something he gave them:
     - casts of **his own footprints in clay**, from Varðvík's shingle last night, on a plank table;
     - a cord knotted at his wingspan, read from **the drag marks at Kerlingin's foot**;
     - a pole frame marked off in ells.
  3. **Gear-read.** Inspecting a **folded fleyg-net on its pole**, a **harpoon head** and a **net-sinker** teaches the HUD to tag those threats with time-to-impact ticks on the compass ring. Every Tithe tool he inspects later adds a tag.
  4. **The hounds.** Hríð, Él and Þoka catch his scent. It is the first chase on foot under the canopy, along carved bracken lanes (§14):
     - the **scent trail** appears on the map as a decaying ribbon;
     - he breaks it by wading the burn, crossing bare rock or diving into the lake;
     - vision fans show where the hunters are looking;
     - undergrowth hides him.
  5. **Overheard.** Kolbeinn, at the camp, winding his cord: *"Thirty ells, wingtip to wingtip. She'll want the door wider."* Gauti, to his dogs: *"Not yet, girls. Not yet. Let it be a hunt."*
  6. **Choice.** He can take a **clay cast of his own footprint** (a Hoard item and a theft the stick-wall records) or leave it.
- **Set piece.** Hounds giving tongue through a pine wood in the white night while he lies flat in the bracken. One dog, Þoka, sees him, and Gauti calls her back, unsure.
- **The hook.** A **drag-road scar** runs from the clearing to the shore, pointing south-east toward the Kettle.
- **Ends.** Reach tier 1: measuring camps and falcon patrols appear across the map.

### IV. The Kettle (about 55 min)
- **Where.** **Ketill** on a June night of **low overcast with sea fog filling the pit**: the rim, the spiral road, the pit floor, the falcon mews, the hall-knoll and the harbour.
- **New.**
  - **Place:** Ketill.
  - **Verbs:** **snuff lights**, recon marks, use fog and cloud as a stealth lane, lose a spotter.
  - **Relationships:** Ragnfríðr, Ylva, Fǫnn.
- **Beats.**
  1. **Recon.** He uses Steðji as the approach lookout, then perches on **the rim crags on the north-north-east gully side**, the only place from which the pit can be seen. Braziers coil through the fog below. He glides in silently and **snuffs lights** to make dark lanes in the fog. Hood-men react with ? and ! states.
  2. **Three marks:**
     - the half-built **Great Mew**, its door being widened by torchlight;
     - the **falcon mews**, with tribute gyrfalcons on blocks;
     - the **white bear** Bersi, chained in a stone pen and pacing.
  3. **The stick-wall glimpse.** Through Ragnfríðr's open hall door on the knoll he sees the wall, with **a fresh cluster of sticks pegged at his Shoal**. This is the first read, and it unlocks the Tithe Intel panel.
  4. **Overheard.** Ragnfríðr teaching Ylva at the mews: *"You don't break a hawk. You wait it out. Three nights without sleep and it takes meat from your glove and thinks it was its own idea."*
  5. **The spotter.** Ylva sees him clearly, a dark shape against the glowing overcast. **She shouts at once.** Fǫnn goes up, belled. This introduces the **spotter**: he must lose the falcon in **the cloud deck at 1,200 m**, or in **the tar-boilers' smoke over the rope-walks**.
  6. **Escape.** Out through any of the three gullies or straight up through the fog.
- **Set piece.** A dark dragon sliding along the spiral road a few metres above the hood-men's heads, braziers dying one by one in the fog, with Fǫnn's bell somewhere above in the cloud.
- **Ends.** Ylva's sticks go onto the wall: *"It snuffs lights. It goes high."* This is the first doctrine-relevant line.

### V. The Lure (about 55 min)
- **Where.** **Síldargrunn** and his logged boil-sites, then a **bay on Hagey** and its dunes, then the skerry fields.
- **New.**
  - **Place:** Hagey.
  - **Verbs:** **barrel-roll dodge**, spark nets from the air, **shake off a snare**, **outrun and douse a beacon**.
  - **Systems:** Bind goes live, and **free-roam hunting** starts.
- **Beats.**
  1. **Hunger.** **Drop-nets glint across every boil-site the stick-wall has logged**, the Shoal included. Fed falls, and fishing gets risky. He is drawn to the one boil that looks clean.
  2. **The bait.** The Tithe uses what Ch I taught him. Boats have driven herring into a Hagey bay, and **gannets diving on the herring-boil**, the signal he learned to follow, mark the spot. It is inside a net-ring.
     - Fleyg-frames are hidden in the dunes, drop-nets hang from spars and the net-ring is staked under the surface.
     - Smart players spot the pattern from altitude: too-straight dune lines again, and the herring boats idling in a crescent with no nets out.
  3. **First capture pressure.** The first frame fires and the **Bind meter** appears. **A weighted net drapes a wing**, and he is forced into a glide. The player waggles out of it.
  4. **The beacon relay.** Spotted, he sees the relay flare: **Hestr → Steðji → Varpa → Ketill**, fires walking across the sea toward the Kettle. If Varðvík is Fearful, Austrvarða lights for the Tithe too, and its horns sound. He can **outrun the signal** to the next post, dive, and shake spray over the fire before it catches. If he fails, net-knarrs converge along the chain.
  5. **Escape.** He loses the boats in the **skerry fields**, the drowned reefs where knarrs can't follow, or in fog, or by outflying them.
  6. **Witness.** Gormlaith's household watches the hunt from Hagey's crofts. If he sparked near the crofts, Fear. If he led the hunt away from them, Kin.
- **Set piece.** Fleyg-nets blooming in from three dunes at once while the player rolls through them low over the boil, then the line of beacons lighting across the sea at dusk.
- **Ends.** **Reach tier 2.** From here the Tithe **hunts him in free roam**: lure-rings, frame posts and net-camps appear according to the stick-wall.

---

## ACT II: THE HOOD
*Mid-August, declination +10°: two or three hours of real dark a night.*

### VI. Fuglabjarg (about 60 min)
- **Where.** **Mýrey**, then **Fuglabjarg**, the 3 km arctic bird cliff, in a forced storm.
- **New.**
  - **Places:** the arctic band, Mýrey.
  - **Verbs:** **cliff-skim**, **carry a person** in his forefeet (a rescue with three solutions).
  - **Relationships:** Kolbeinn, through a choice; Tóki, on the ropes.
- **Beats.**
  0. **Mýrey: the farmers' way.** On his way north he lands on a cliff-ledge above Mýrey's peat banks. The turf-cutters, who have only ever heard of him through fearful word-boats, **fire the heather round him with tar-brands** to drive him off the ledge and over the drop. It is a near thing: smoke, wet wings, a scramble. Nobody is hurt, and nobody is proud of it. The fire then runs on as a **heather-fire event** (§9) that he can put out or leave. This is Ragnfríðr's case, shown before the Mew: frightened people are dangerous.
  1. **The fowlers.** With the Shoal netted, he follows the **capelin run north under Fuglabjarg**, where the seabirds are feeding on it. The Tithe has followed.
     - It has hired island fowlers **for their rope-work**: crews hang on ropes down the cliff with **fleyg-nets scaled up on frames**.
     - **Tóki** is on one of the ropes. When Gest skims past within reach, he is the one who **won't** swing his net. His lag-leader shouts at him.
     - Fleyg-frames stand on the cliff top, and harpoon færings wait below.
     - The seabird colonies explode when he passes, and the clouds of wings give cover.
  2. **The chase.** A storm rolls in from the west and he runs the cliff at surf height, rolling under nets thrust from ledges.
  3. **The fall.** Kolbeinn, leading from a rope, swings out with a frame-net. **His rope frays over a sharp ledge and parts.** He goes into the surf in his mail.
  4. **The choice**, open and timed by the surf:
     - **Hover and take his weight.** Grab the trailing rope and hold him above the swell. This drains wing stamina and raises Weariness.
     - **Pluck him from the water** in his forefeet and set him on a ledge. A precision task at speed and low height.
     - **Leave him.** His crew hauls him out half-drowned with a boathook.
  5. **Consequences.**
     - **Saved:** he lies on the ledge, coughing. He looks at Gest for a long time and says nothing. In Ch VIII he is **square**. **Ketill's Regard rises**, because his crew are Ketill men.
     - **Left:** he lives, he doesn't forgive, and in Ch IX he guides the levy.
  6. **The Hoard.** Either way, his net-sinker bandolier has torn loose in the surf. One incised soapstone **net-sinker** washes onto a ledge, and Gest can take it.
- **Set piece.** Surf-height flight along a cliff wall in lightning, with 100,000 seabirds bursting off the ledges.
- **Ends.** Word-boats carry the story south. What the islands hear depends on what witnesses saw.

### VII. The Hood (about 60 min)
- **Where.** A map-wide **drive** toward **Glóðfell**, then to wherever he lands to sleep (normally **his chosen lair**).
- **New.**
  - **Place:** Glóðfell.
  - **Verbs:** **fight Weariness** (smoke blurs vision and slows wingbeats; rain and climbing clear his head).
  - **Relationship:** Tóki's betrayal.
- **Beats.**
  1. **The drive.** Reach tier 3. The drive is **systemic**, not a corridor.
     - The beacon chain lights from three directions at once. Hounds work the islands, Fǫnn and two more falcons quarter the sky, and net-boats and beacons close **every sound except the westward lanes**.
     - A forced storm crossing soaks him: **wet wings and rising Weariness**. **Glóðfell is the only place with clean lift and a dry-out**, so the player chooses to go there.
     - If he goes elsewhere, the smoke-rafts come to him wherever he is; the chapter still ends wherever he lands to sleep.
  2. **The smoke trap.** Ásdís's smoke-men have built ovens at Glóðfell's fumaroles and are pumping **henbane smoke into the updrafts he loves**.
     - Soaring there now drains him.
     - The player must find the clean air: upwind vents, rain bands, above the summit ice cap.
     - Weariness climbs no matter what. The chapter is about how much he arrives home with.
  3. **Home.** He breaks out exhausted and flies to **his lair**. On the rocks below lies **Tóki's færing**, with a basket of fresh fish and gull eggs as always. (Wherever he lands, Tóki's sail is there within the hour: Tóki has always found him.) Tóki waves from the boat, and doesn't look up.
  4. **The fish.** He eats, or doesn't; if Fed is low the hunger is loud. The fish is **laced with Ásdís's henbane**. The screen dims, and the sleep that comes is **unbreakable**.
  5. **The betrayal.** In the dark hours:
     - **climbers**, fowler crews from Fuglabjarg, rope up the stack and **peg a net over his sleeping cleft**;
     - **smoke-rafts** rowed in on the tide below supply the haze;
     - Tóki's boat is gone, and his empty egg basket is on the rocks.
  6. **The struggle.** Waking, sluggish, at first light. The player drags a heavy, swaying body against the pegged net toward the cleft's lip. The wings won't open properly in the smoke. More nets fall. Darkness.
- **Fairness.** This is the **one scripted capture**, and it is honest. The fight is lost in bed, not in the air. The player has done nothing wrong; someone they trusted sold them. (The Dawn Raid doctrine is held back until after Ch VIII so this capture is Tóki's alone.)
- **Set piece.** The slow-motion struggle under the pegged net in fog and smoke, the familiar view turned into a trap.
- **Ends.** Taken. A black screen, and the sound of oars.

### VIII. Three Nights (about 40 min)
- **Where.** **Inside the Great Mew** at Ketill, with the hood on and off.
- **New.**
  - **Place:** the Mew.
  - **Verbs:** **endure and refuse**, plan an escape around the guards' schedule.
  - **Relationship:** Ylva, plus Kolbeinn, Gauti and Ragnfríðr seen up close.
- **Structure.** Three nights, built for pace:
  - **Night 1, in full** (about 15 min): short **hooded bursts** of 2–4 minutes alternating with **hood-off windows** of 4–6 minutes.
  - **Night 2, a 3-minute montage plus one window**: the bell, the glove, the watch changing, and one hood-off window to act in.
  - **Night 3, in full** (about 15 min), ending in the tally and the breakout.
- **Restraints.** Iron **jesses** on his legs, and a **wing-hobble**, a hide strap round the wing-roots, so he cannot fly even if the door opens.
- **Hooded play.**
  - The screen is the inside of the hood: dark leather texture with seams of light. The player navigates by **sound**: bells, voices, surf, ropes creaking and Ylva breathing.
  - He can shift, listen and strain. Straining is loud and adds Strain.
  - Whenever he nods off, Ylva rings a bell. Weariness rises steadily.
  - **The fist.** Each night Ylva offers meat on her **falconer's glove**, held at the bars, never by hand to his face. **Take it or refuse it.** That is the only dialogue.
- **Hood-off windows.** For minutes at a time the hood comes off.
  - He sees the white bear Bersi pacing, the falcons on their blocks, the guard schedule (a living-camp clock: meals, changes of watch, Gauti walking his dogs) and the lock pins on the Mew door.
  - He can plan: which pin, which guard, which brazier.
  - **Escape attempts on nights 1 and 2 can partly succeed** (a loosened jess, a bent bar) but are always caught. Each one adds a stick to the wall.
- **Ylva's watch.** She talks to him: her mother, her uncle, the debt, being nine, the first hawk she ever watched through.
- **Kolbeinn.**
  - **If saved in Ch VI:** on the second night's watch he loosens one pin of the iron jesses and mutters, *"We're square,"* then walks away.
  - **If not:** he checks the pins twice.
- **Gauti.** If the harbour village's Regard is high, he takes his dogs for a long walk on night three and leaves the **gully gate** unwatched.
- **The third night.** At the **tally table** by the Mew, with nobody but Ragnfríðr in front of her, Ylva is handed the **manning tally**, the falconer's oath-stick that a bird is manned and ready for the King. It must carry the mark of the austringer who kept the watch. Þrándr's envoy, come ahead of the reeve, is at the yard door.
  - Ylva must cut her mark, and she **refuses**, quietly, so that only Ragnfríðr is meant to hear. The line depends on what the player did:
    - **If he took the meat:** *"He takes the meat. He doesn't take the fist. I won't swear a lie to the King."*
    - **If he refused it:** *"He won't take the meat. He won't take the fist. I won't swear a lie to the King."*
  - The envoy **overhears**, and has her seized for defying the King's business. Ragnfríðr says nothing, and her face does the talking.
- **The breakout.** It is not handed to the player. In the confusion of Ylva's arrest the watch thins, and the player uses whatever the three nights gave him: Kolbeinn's pin, Gauti's open gate, a lock bent on night one, or simply **force** (spark the hinge pins, at a big Strain cost).
  - **Optional:** break the falcon mews as he goes, which frees the gyrfalcons and adds a harder route, or the bear pen.
  - The Kettle wakes. Hobbled, he **runs**: out through the gully gate, **down the gully** to the pit floor, across it through rope-walks and net-racks under frame fire, to **Sundit**, the supply channel. In the surf at its mouth he **bites the hobble through** and flies.
  - Goal: **3 km clear**.
- **The cost.** Ylva stays behind in irons. Kolbeinn watches her taken.
- **Set piece.** Unhooded under the stars in the brief August dark, running the pit floor with braziers rushing past, then Sundit's narrow sea-gap with nets dropping behind and the hobble parting in the surf.
- **Ends.** He goes not home (the lair is known) but to the next-best roost, which becomes his new lair. **The Hoard gets a falcon bell**: it fell from Ylva's sleeve when the envoy's men dragged her off, and he found it in the yard mud on his way out.

---

## ACT III: GRIÐ
*Late September, declination −2°: long nights, aurora, the snow line coming south.*

### IX. The Boð (about 45 min)
- **Where.** Varðvík's blockade, **five islands**, and Hrímey in a blizzard.
- **New.**
  - **Verbs:** **carry the boð** (deliver a summons-stick and be seen landing), the herring drive under fire (a callback to Ch II), false signals (optional), carry a person in a creel (a callback to Ch VI's carry, now with the passenger-comfort meter).
  - **Relationships:** Þrándr, and Mór's law.
- **Beats.**
  1. **The levy.** Þrándr arrives with three warships. Reach tier 4.
     - He overrules Ragnfríðr's patience: *"The King doesn't want a hawk, Tithe-master. He wants a wonder before the ice."*
     - He holds Ylva for defying the King's business, and as a thief too if the falcons are gone.
     - He **blockades Varðvík**, and his ships and picket boats stop **every boat** in the sounds until the village hands the dragon over. Sǫlvi is caught between them.
  2. **Mór's answer.** At her cairn on Varðfell she says to Sǫlvi, loud enough for the roof-perched dragon to hear: *"There's older law than the King's. A boð calls a Thing. I'll cut it."*
     - She cuts the **boð**: a tally-stick carved with her deed-post marks (what he has done for the islands) and the day of the Thing. It names no place yet.
     - No boat can carry it, so **Gest carries it**.
  3. **Carrying the boð.** He takes it island to island. At each he must **land calmly where the people can see him** and lay the boð on their cairn stones. They read the marks, cut their own notch and **answer by putting their boats out**.
     - **Five islands** are needed. Four are any four of: Hjallnes, Hagey, Inis Ghiuthais, Sætrey, Kaupangr, Skarfasker, Grasey, Inis Chaorainn and Lyngey. Regard gates which will answer.
     - Each landing is a small situation: a levy guard post at the cairn (stealth or knockdown), a crowd that has to be approached gently, a fearful headman to win over by deed.
     - **Each island that answers plays a short scene** of its people coming out of their doors, looking up, and running their boats down the shingle.
  4. **Hrímey, with Mór.** The fifth island is **Hrímey**: its winter crofts won't take a stick from a beast. **Mór asks to come** (the one thing she ever asks for) and rides in a creel: passenger comfort, no rolls, gentle climbs, through a blizzard to Hrímey's cairn, where she speaks the summons herself.
     - **Optional, on the way:** if he has learned the codes, he can land at a levy-held beacon, and Mór, reading the code-stick, lights a **false signal** that sends the warships the wrong way. He learns the codes by **perch-and-listen at a smoke-men drill on Varpa**, or by stealing a **code-stick** from a Tithe beacon post; only Mór can read the stick.
  5. **The blockade run.** Varðvík is hungry. He feeds it the way he first won it: one **herring drive** at night into the cove, **past the warships' lanterns**, with frames firing from the decks. It is Ch II's hardest option, escalated.
  6. **Tóki's redemption.** Tóki's færing slips out of Skarfasker by night toward the levy's ships, to sell the time of the herring drive, or so it seems. Gest can **drop its sail with a wing-buffet and tow it home**, or **let it pass**.
     - **If towed home, not exposed to the levy:** Tóki goes home ashamed, Skarfasker answers the boð first, and its boats sail in Ch XI.
     - **If let pass:** the levy knows the hour, and the drive runs under heavier fire.
- **Set piece.** First light after the drive: from Fjallskáli's roof, the first answering sails on every horizon running down on Varðvík. The levy cannot stop two hundred færings without a battle at sea, and the blockade parts.
- **Ends.** The Thing will sit, but no island dares host it under the levy's guns, and the boð still names no place. Then word comes that Þrándr is shipping Ylva and the tribute north-about before the Thing can sit.

### X. Drift Ice (about 45 min)
- **Where.** North past **Rostungsey** and **Jaðarey** to **Kópey** and the drift ice, at night, as a gale blows itself out.
- **New.**
  - **Place:** the drift ice.
  - **Verbs:** **break ice** (spark it), **guide by light**: light **fire-marks** on bergs and floes (seal-oil and driftwood) so a ship can steer by them. **Tow** is a short optional assist.
  - **Relationship:** Ragnfríðr.
- **Beats.**
  1. **The voyage.** Þrándr ships Ylva and the tribute north-about aboard the knarr ***Byrðr*** ("burden"). The tribute is **Bersi** (if not freed in Ch VIII) and **walrus calves** loaded en route from the **Rostungsey pens**. Ragnfríðr is aboard, protesting, with the stick-wall's sticks crated as the catch's record for the King. **Kolbeinn** is aboard as Ylva's guard. Þrándr stays with the levy for the Thing.
  2. **Beset.** At nightfall *Byrðr* is **beset in the drift ice** off Kópey. Floes grind at her hull, the lead she was following has closed, and in the dark her crew cannot see a way out.
  3. **The lane.** Gest **reverses the old lore** ("the cairns guided them"): now he guides them.
     - He **breaks a lane** through the floes with sparks.
     - He **lights fires on bergs and floes** along it: seal-oil casks and driftwood from the knarr's deck, lit with sparks. The crew steers by his fires, mark to mark.
     - Optional: a short **tow** on the mooring line through the last tight gap (Strain risk).
     - A white-bear mother prowls the floe edge. **Approach gently** to move her off without a fight. Her cub is Bjǫrnunginn, from the side quest.
  4. **The turn.** Ragnfríðr, at *Byrðr*'s stern, watches him come back again and again of his own accord to light the next mark, which no manned bird ever does.
     - She takes her knife from her belt and **hands it to Ylva**: *"Cut the tribute loose."*
     - Ylva cuts the pen lines. Bersi and the walrus calves go down onto their home ice.
     - Then Ragnfríðr takes Ylva's **bond-tally** from her pouch and splits it with the same knife: *"You're square with me."*
     - Gest never touches either woman.
     - **Kolbeinn**, if he was not saved in Ch VI, stands guard through all of it and watches Gest guide the ship. That is where his shame lands.
- **Set piece.** A line of fires burning across black drift ice, a knarr steering through them, and a dark shape dropping to light the next, under the first aurora of the year.
- **Ends.** *Byrðr* is brought ashore on **Kópey's own shore**. Ragnfríðr burns the stick-wall's sticks on the last of his fires; Ylva watches. Then Ragnfríðr gives the Thing its place: **Ketill's pit**, hers to open, the only ring big enough to hold every island. The Great Mew is torn down for timber for the booths, and **the Law Rock is set on the pit floor where the Mew stood**. Þrándr agrees at once; the rim suits his nets.

### XI. The Thing at the Kettle (about 75 min)
- **Where.** **Ketill as the Thing-field.** The terraces are the benches, the **Law Rock** (*Lǫgberg*) stands on the pit floor where the Mew stood, and the harbour loch fills with island boats.
- **New.**
  - **Verbs:** **shield and scatter**, rescue under fire (**Lost: 0**), **land and trust**, and the warrant choice.
  - **Relationships:** everyone.
- **Beats.**
  1. **The assembly.** Dawn, from 1,000 m: **sails from every compass point converging on Ketill**, the boð's answer made visible.
     - The more islands answered and the higher their Regard, the more boats.
     - **Þinghelgi** is declared: blood drawn at a sitting Thing outlaws the man who draws it, reeve or not.
     - **Witnesses** stand up in person: the herring boats, the towed færing's crew, Gormlaith (if carried), Kolbeinn (if saved), Tóki (if towed home), Gauti, Ragnfríðr and Ylva.
     - Mór reads her **deed-post**, carried in on a boat.
     - The player watches from **the rim crags**, or lands on the terraces, the riskiest act in the game.
  2. **The ambush.** Mid-assembly, Þrándr's levy lines the rim with net-casters and smoke and opens up. No sword is drawn. **The nets meant for Gest come down on the crowd.**
  3. **Gest protects the people instead of escaping.** He has four tasks:
     - **split the nets** thrown over the crowd with sparks;
     - **fan the smoke away** with low wingbeat passes (Ásdís refuses to smoke the crowd; Þrándr's men do it with her ovens);
     - **jam the engines**: spark the torsion skeins, or shove the frames **outward** off the rim's sea side, where nobody stands; crews are knocked flat and never killed;
     - **catch a toppling crane** at the old rope-walk.
  4. **Lost: 0.** Everyone knocked into the harbour loch or under a falling net is counted on screen, and must be pulled out. The counter reads *"Lost: 0"*, and the game holds him to it. If someone would drown, the scene pauses on a near-miss and lets the player retry the rescue, because nobody dies.
  5. **The pressure.** Bind and Weariness run at their highest. The levy's windlass harpoons are live.
  6. **The warrant.** In the ambush, Þrándr's **wax-tablet royal warrant** is knocked from his belt onto the terraces. Gest picks it up. **Choice** (§10.5):
     - **set it on the Law Rock** (judgement: Þrándr is outlawed by the Thing);
     - **drop it in the loch** (the levy is laughed home);
     - **lay it at Þrándr's feet** (mercy).
  7. **The law and the climax.** Þrándr calls for the catch to be taken as the King's tribute. **Ragnfríðr answers him** from the witnesses' bench: the King takes only manned tribute, sworn on a tally; there is no mark on the tally, because Ylva would not cut one; without it he is not tribute but plunder, and plunder taken at a sitting Thing breaks þinghelgi. Then Mór climbs the Law Rock and calls him. *"Gestr. Come in. Where will you sit?"*
     - **He lands among the people**, which leads to the Peace ending if Regard is high enough to protect him.
     - **Or he refuses**, which leads to the Coffer or Hunted ending.
- **Set piece.** The Kettle's terraces full of islanders under falling nets and smoke, with the dragon threading between them, and then the silence when he lands.
- **Ends.** One of the four endings (§10). Free flight continues.

### Epilogue (about 10 min)
Short scenes that vary by ending (§10), then free flight resumes on the same save. The Hoard and the deed-post are complete.

### Runtime summary
| Part | Minutes |
|---|---|
| Prologue | 15 |
| Act I (I–V) | 260 |
| Act II (VI–VIII) | 160 |
| Act III (IX–XI) | 165 |
| Epilogue | 10 |
| **Main path** | **about 610 min (about 10 h), or about 8.5 h for a focused player** |
| Side content | +4–6 h |

---

## 9. Side stories and world activities
Every activity ties back to a relationship or a system. There is no padding.

- **Picture stones (20).**
  - Hidden on cliff ledges, behind falls (Glóðfell's 230 m fall, Eilean nan Eas), in Hrímey's Lost Valley, on Karlinn and under Kistan's top.
  - Find one and bring a **rubbing** (he drags his tally-barred wing over a hide laid on the stone, a mechanic Mór teaches) to Mór's fire at Varðvík. She tells its story in a 30 s scene.
  - The stories are folk memory: the herring years, the first cairns, a child who swore grið, a summer-guest who sheltered in a byre one stormy night, and, in three or four stones, the famine-year tribute ship whose tow the guest broke (§3.2).
  - Finding all 20 adds a final scene at Kistan and a line to the Thing.
- **Dismantle trap lines.** Free snared seals, a lure-tethered seal pup and a gyrfalcon in a bow-net, which cuts the Tithe's Reach on that island.
  - Freed animals **turn up again** in the wild (a sea eagle over Hamarsey, seals hauled out on Skógey).
  - Freed gyrfalcons become wild **allies** that circle over hidden crews.
- **Wildlife trust.** Approach-gently encounters:
  - **Bjǫrnunginn**, the white-bear cub stranded on a floe off Kópey;
  - a **sea eagle** pair on Hamarsey;
  - grey seals in the skerries;
  - **the Bishop** at Mávastakkr.

  Trusted animals **give warnings**: eagles circle over hidden net-crews, seals bark at net-boats, and the Bishop's gulls mob climbers near the lair. Orcas off Langeyrr and porpoises off Selvær are distant ambient life, not encounters (§14).
- **Islanders' favours** (Regard, and they produce Witnesses):
  - Tow a fishing færing home in fog.
  - **Carry Gormlaith across a sound in a storm** in a creel (passenger comfort).
  - Return lost sheep to Sætrey's herders by herding them, not carrying them.
  - Fetch a boy off Mjóstakkr after a dare gone wrong.
  - Drive herring into a hungry fjord.
  - **Put out a heather fire** on Mýrey (from lightning, from his own sparks, or the turf-cutters' fire of Ch VI) with sea spray and lake dives before it reaches the turf roofs.
  - **Storm Fleet** (systemic during storms): swamped boats to tow home before they founder. Boats registered at **Ketill** count for Ketill's harbour families.
  - **Ketill harbour-children:** a færing of Tithe children, playing summer-guest and hood-man (bark 39), drifts out past the harbour mouth on the ebb; tow it back without being seen by the hood-men.
- **Tóki's runs.** Before Ch VII, recover Tóki's lost lobster creels and a cargo of eider-down from the Langeyrr wrecks. This deepens the betrayal and the redemption.
- **Word-boats.** Intercept a fearful rumour-boat: drop its sail with a buffet, or tow it home so the crew sees him help.
- **Beacon play** (Act II–III):
  - Seize Tithe beacon posts to cut relays.
  - Learn the horn and smoke codes by **perch-and-listen at a smoke-men drill on Varpa**, or steal a **code-stick** from a beacon post. Mór reads the stick; lighting a **false code** needs her aboard in the creel. False codes send net-knarrs the wrong way.
  - Steal Tithe charts to add their beacon routes and trap lines to Mór's Chart.
  - **Foul the stick-wall** with false sign (§6.5).
- **Supply sabotage.** Sink a Kaupangr cargo of rope and net-hemp (the cargo, never the crew), cut a supply knarr's tow, or burn an **empty** net-camp.
- **The ice bear on Hagey.** A white bear has come south on the drift ice and is among the sheep. Scare it off, herd it to the shore, or carry it back to the ice edge (**about 25 km** of lifting a furious animal) for a large amount of Kin.
- **Gauti's Hunt.** The recurring personal duel (§6.6).
- **Flight trials.** Mór carves the times on a tally post.
  - Dive from the top of Snælda.
  - Run the nine calving fronts in Hvítserkr's fjords.
  - Drop past the 230 m falls on Glóðfell.
  - Thread the skerry reefs at low water.
  - Circle Nálin.
  - Make a waterfall chain down Eilean nan Eas.
  - Skim the Fuglabjarg cliff at surf height.
- **The Hoard.** Every keepsake is shown on the lair shelf and reads as a three-line memory. There are about 30 items, including Mór's tar-pot lid, the clay footprint cast, Kolbeinn's net-sinker, Ylva's falcon bell, Tóki's egg basket, a herring-boat tholepin, a Gaelic ring-pin from Gormlaith, a picture-stone rubbing and a wolf-grey tuft from Gauti's cloak.

---

## 10. Endings
Endings are earned through play, never picked from a menu. Four hidden measures decide them:
- **Regard**, the total Kin across communities and which islands came to the Thing;
- **Witness**, how much of the world has *seen* him;
- **Tithe Resolve**, set by sabotage, a fouled stick-wall, freed animals and lost hunts;
- the **finale outcome** (landed, refused or taken).

| Regard (communities at Kin) | He lands | He refuses to land |
|---|---|---|
| **High (7 or more)** | **10.1 The Peace** | 10.2 The Coffer |
| **Mid (4–6)** | 10.2 The Coffer | 10.2 The Coffer |
| **Low (3 or fewer)** | 10.4 The King's Hall | 10.3 Hunted |

### 10.1 The Peace (best)
- **Condition.** High Regard (seven or more communities at Kin) and he lands at the Law Rock.
- **What happens.** The people close round him, shoulder to shoulder, facing the reeve.
  - Kolbeinn **sets his net down** (if saved; otherwise he sets it down last and alone).
  - Gauti **whistles his dogs off**.
  - Sǫlvi snaps his half of the debt tally across his knee and sits down (if Varðvík is Kin).
  - Ragnfríðr unhoods Fǫnn and **throws her into the sky**, the first bird she has ever let go.
  - The Thing proclaims ***grið***: whoever lays a net or rope on him is outlaw in the Brimeyjar.
  - Þrándr sails home with no catch: no sworn tally, so no tribute, and no plunder under Thing-peace.
- **Epilogue.**
  - The Hoard is full, and the cairns are lit every spring.
  - **Ylva is Varðvík's new beacon-warden**, with Mór, very old, beside her.
  - Kolbeinn's nets hang on Varðvík's herring boats.
  - Villagers leave fish on the skerry at Kerlingin's foot.
  - Gest sleeps in the lee of the Varðfell cairn hut.

### 10.2 The Coffer (a chosen solitude)
- **Condition.** Mid Regard (four to six communities at Kin), whether he lands or not; **or** high Regard and he refuses to land.
- **What happens.**
  - Enough people stand for him, and the law holds: with no sworn tally, the reeve leaves without him.
  - Gest flies back to **Kistan**, alone by choice.
  - The cairns are lit every spring regardless.
  - **The last shot:** dawn on the skerry at Kerlingin's foot. The fish left there overnight are gone, and wet wing-drag marks are on the rock. A child on the skerry sees him plainly, far out, diving the Shoal. He does not come closer. He is seen, not legendary.
- **Variant, very low Witness** (he stayed unseen nearly all game): the same ending, quieter. The Tithe leaves, few islands know what happened at the Thing, and the child on the skerry is the only one who sees him.
- **Free roam.** Scattered trap lines remain, and some Tithe remnants are still working.

### 10.3 Hunted
- **Condition.** Low Regard (three or fewer communities at Kin) and he refuses to land.
- **What happens.**
  - Too few stand for him to make the Thing a refuge. Þrándr cannot take him at the Thing without a tally, and he cannot wait: **the reeve leaves for the ice** before the sea-roads close.
  - **The Tithe stays.** Its charter still stands, and its hood-men stay for the bounty.
- **Free roam.** **Reach stays at tier 2**, a new stick-wall goes up in the hall at Ketill, and the hunt goes on. The player can keep raising Regard; the cairns are dark.

### 10.4 The King's Hall (the loss state)
- **Condition.** Low Regard and he lands, or he is Taken during the finale with low Regard, so nobody stands.
- **What happens.**
  - With no one to name the crime, the Thing breaks up, and the law does not follow Þrándr to sea. The great crate is hoisted onto *Hlekkr*. The last image is Austrvarða passing astern, unlit.
  - Mór's deed-post is left unfinished. A card reads: *"Not every saga ends where it should."*
- **After it.** Play resumes **before** the finale, at the start of Ch XI's eve, with free roam open so the player can earn more Regard and try again. This is an ending, not a game over.

### 10.5 Variations within endings
- **The warrant** (the Ch XI choice). Nobody falls.
  - **Set on the Law Rock** for judgement: the Thing outlaws Þrándr, and he goes home in disgrace.
  - **Dropped in the loch:** the warrant's wax runs, the island boats jeer, and the levy is laughed home.
  - **Laid at Þrándr's feet**, as mercy: he leaves quietly. **Ragnfríðr**, not Þrándr, leaves the Brimeyjar a stone with the **hood-stamp broken in two**, because only she can promise the Tithe won't come back.
- **Kolbeinn** forgives him or not (Ch VI).
- **Tóki** brings the Skarfasker boats or not (Ch IX).
- **Which islands come to the Thing** (Regard), each with a visible fleet.
- **Freed animals** visible in the epilogue: the gyrfalcons, Bersi on the ice, the eagle.

---

## 11. Name table: every current code/web name → new name

### 11.1 Region and labels
| Context | Current string | New string |
|---|---|---|
| Archipelago (terrain.js header, docs) | "The Barbaric Archipelago" | **Brimeyjar** ("the Surf Isles") |
| berklayout.js title | "Berk, as in the films" | **Varðvík layout** |
| STORY.md village swap | "Skerryhold" | retire; use **Varðvík** |
| Player creature (UI, subtitles, codex) | "Night Fury", "Nightwake", "Hush" | **Gestr** (name), **brimdreki** / summer-guest (species) |
| Breath (UI, subtitles, codex) | "plasma", "plasma blast" | **spark** (*neisti*). `Plasma*` stays only as an internal code identifier |
| Hunter faction | "Dragon Hunters", "the Ledger", Halvard Sten etc. | **the Tíund** ("the Tithe") |
| King | — | **the King in Austrlǫnd** |

### 11.2 Islands (all 33)
| Web / film key (glaciers.js, terrain.js) | Current UE name (World.json, biomes.py) | **New name** | Meaning | Story role |
|---|---|---|---|---|
| Berk | Hearthholm | **Varðey** (village **Varðvík**) | beacon isle / beacon bay | Home village |
| Dragon Peak | Wyrmspire | **Glóðfell** | ember fell | Vents, the smoke trap (Ch VII) |
| Bog-Burglar | Reedthief Isle | **Grasey** | grass isle | Cairn, sheep |
| Villainy | Rogue's Isle | **Skarfasker** | cormorant skerry | Tóki's home, cairn |
| Auction Island | Marketstead | **Kaupangr** | market bay | Tithe depot, cairn |
| Raven Point | Crowhead | **Hjallnes** | terrace ness | Tithe beacon tower, cairn |
| Berserker | Wrathholm | **Hrímey** | rime isle | Winter cairn, Lost Valley, Mór's creel ride |
| Wild Dragon Cliffs | Wildwing Cliffs | **Fuglabjarg** | bird cliff | Ch VI |
| Breakneck Bog | Mirefall Bog | **Mýrey** | mire isle | Turf-cutters, heather fires (Ch VI beat 0) |
| Thor's Beach | Thunder Strand | **Ísasandr** | ice sands | Arctic beaches |
| Hobblegrunt | Mossback Isle | **Kópey** | seal-pup isle | Ch X drift ice and shore |
| Eel Isle | Eel Isle | **Rostungsey** | walrus isle | Walrus pens (Ch X calves) |
| Itchy Armpit | Nettle Hollow | **Jaðarey** | edge isle | Northern net-camp |
| Glacier Island | Glacier Island | **Hvítserkr** | white shirt (ice-clad) | Ch I tutorial, ice trials |
| Dark Deep | Blackwater Deep | **Hellisey** | cave isle | Sheer isle, deep lakes (no lair) |
| Outcast | Exile's Rock | **Sætrey** | shieling isle | Summer pastures, cairn |
| Sullen Sound | Greywater Sound | **Lyngey** | heather isle | Shieling fair, cairn, prologue herd-horn |
| Impossible | Vanishing Isle | **Kistan** | the coffer | Prologue, Coffer ending (not a lair) |
| Peaceable Country | Quietmoor | **Lundr** | the grove | Ch III camp |
| Freewing Rock | Windfree Rock | **Mávastakkr** | gull stack | Default lair |
| Odin's Respite | Odin's Rest | **Varpa** | the cast-heap | Tithe picket, relay, smoke-men drill |
| Sheep Island | Sheep Island | **Hagey** | pasture isle | Ch V herring-boil lure, cairn |
| Sandbuster | Dunebreak Isle | **Langeyrr** | long gravel-bank | Wrecks, orcas (ambient) |
| Fireworm | Emberwick | **Brennisteinsey** | brimstone isle | Vents, drying, steam |
| Gronckle | Boulderback Isle | **Urðey** | scree isle | Lure-rings |
| Changewing | Shifting Isle | **Skógey** | wood isle | Freed animals |
| Scuttleclaw | Clawshore | **Inis Chaorainn** | (Gaelic) rowan isle | Gaelic households, cairn |
| Healer | Mender's Isle | **Inis Ghiuthais** | (Gaelic) pine isle | Gaelic, deep forest, cairn |
| Vanaheim | Vanaheim | **Eilean nan Eas** | (Gaelic) isle of the waterfalls | Falls trial |
| Melody | Lullaby Isle | **Selvær** | seal-station | Porpoise pod (ambient) |
| Death Song | Sirenstone | **Nálin** | the needle | Needle trial |
| Wingmaiden | Shieldmaiden Isle | **Hamarsey** | crag isle | Sea eagles |
| Dragon Hunter Island | Trapper's Hold | **Ketill** | the kettle | Tithe works, Thing-field |

### 11.3 Stacks, sea features and landmarks
| Current / code reference | Where (x, z) | **New name** | Meaning |
|---|---|---|---|
| Hand stack (tallest) | 8550, −7200 | **Snælda** | the spindle |
| "Sigrún's stack" | 9900, 9000 | **Steðji** | the anvil |
| Hand stack | 4500, 1800 | **Kerlingin** | the old woman |
| Hand stack | −3375, 4275 | **Karlinn** | the old man |
| Hand stack | −6525, −675 | **Drangr** | the lone rock |
| Hand stack | −1350, 8100 | **Hestr** | the horse |
| Hearthholm stack | −820, −1150 | **Mjóstakkr** | slender stack |
| Hearthholm stack | 560, −1170 | **Gylta** | the sow |
| "The Shoal" | 9360, 10440 | **Síldargrunn** | herring shallows |
| "The clearing" / snare camp | 4190, 6953 | **the Measuring Camp** (*Málsbúð*) | measure-booth |
| West harbour statue | −205, −1480 | **Vestrnaust** (lower the headland to a turf skerry with a boathouse) | west boathouse |
| East harbour statue | 145, −1480 | **Austrvarða** (rebuild as the one cairn) | east beacon |
| Great Rock | 205, −2060 | **Klakkr** | the lump |
| Great Hall | −20, −2790 → **move to about −320, −2790** | **Fjallskáli** | fell-hall |
| Great Stair | −70, −2378 | **Skálastigr** (bend west to the moved hall) | hall stair |
| Mountain behind village | −60, −3480 | **Varðfell** | beacon fell (Mór's hut, small cairn, deed-post) |
| Burn | −640…−340, −2300 | **Lækr** | the burn |
| Shore square | 84, −2330 | **Naust-torg** | boathouse square |
| Rock square | 333, −1647 | **Klakkr-torg** | |
| Upper square | −426, −1976 | **Brunnr** | the well |
| Trapper's Hold harbour pad | 13124, 17710 | **Ketilshǫfn** | Kettle harbour |
| Hall knoll pad | 13131, 17632 | **Hettuskáli** (Ragnfríðr's hall and the stick-wall) | the Hood's hall |
| Great Mew site, pit floor | (pit floor, Ketill) | **Lǫgberg** (Law Rock, from the end of Ch X) | law rock |
| Supply channel | (rim, SSW) | **Sundit** | the cut |
| Story hub camp (web, not built) | 7600, 11525 | **the Lair** (whichever is chosen) | |

### 11.4 Code touch-points for the rename (implementation note)
- `Tools/WorldBake/bake.mjs`: the `RENAME` table.
- `biomes.py`: the `BIOMES` keys, especially Glóðfell and Brennisteinsey, so `DragonVents` keeps its steam. (Ketill has no vents; its "steam" in Ch IV is tar-boiler smoke.)
- `glaciers.js`: `ICE_ISLANDS`, which uses web keys ("Glacier Island", "Dragon Peak"). Rename the keys, or map them through a new table.
- `terrain.js`: the `findClearing("Peaceable Country")` and `ISLANDS.find("Dragon Hunter Island")` calls, and the header comment.
- `cliffs.mjs`: preview names.
- `berklayout.js`: rename the file to `vardvik_layout.js`; replace the two statues with **one** cairn (Austrvarða) and a turf skerry with a naust; cut `stilt` houses by 80% in favour of turf houses on terraced garths; move Fjallskáli 300 m west; re-theme Klakkr.
- `ADragonSky`: drive `Declination` from the chapter calendar (§4.3).
- `DragonWorldSubsystem::NearestIsland`, `ADragonHUD::DrawMap` and any save-data identifiers: use stable **IDs** (e.g. `isle_vardey`, `npc_thrandr`) with display names in a string table, so names never leak again.
- **Glyph coverage.** Check ǫ, ð, Þ/þ, á, í, ó, ú, ý and æ in every HUD and menu font. The string table stores, for each ID, the **display name** and an **ASCII fallback** used if a glyph is missing:

| ID | Display | ASCII fallback |
|---|---|---|
| `npc_thrandr` | Þrándr | Thrand |
| `npc_ragnfridr` | Ragnfríðr | Ragnfrid |
| `npc_solvi` | Sǫlvi | Solvi |
| `npc_mor` | Mór | Mor |
| `npc_asdis` | Ásdís | Asdis |
| `npc_toki` | Tóki | Toki |
| `animal_fonn` | Fǫnn | Fonn |
| `animal_thoka` | Þoka | Thoka |
| `animal_bjornunginn` | Bjǫrnunginn | Bjornunginn |
| `isle_vardey` / `place_vardvik` | Varðey / Varðvík | Vardey / Vardvik |
| `isle_glodfell` | Glóðfell | Glodfell |
| `stack_stedji` | Steðji | Stedji |
| `place_logberg` | Lǫgberg | Logberg |
| `ship_gjold` / `ship_byrdr` | Gjǫld / Byrðr | Gjold / Byrdr |
| `law_grid` / `law_thinghelgi` | grið / þinghelgi | grid / thinghelgi |

- Grep the UI, subtitle, save and config strings for: `Night Fury`, `plasma`, `Berk`, `Hearthholm`, `Trapper`, `Windfree`, `Barbaric`.

---

## 12. Bark and dialogue sample sheet

The register is grounded and plain, with sparing Old Norse or Gaelic flavour. **[H]** is a Tithe hood-man, **[V]** a villager, and a name marks a named character.

### Tithe crews: search and spotting
1. **[H]** "Horn's gone on Hestr. That's him, or a farmer burning his supper."
2. **[H]** "Look *up*, Hrafn. Beasts don't walk on the water."
3. **[H, lag-leader]** "Six on the net, two on the frame. Nobody throws till I say *hó*."
4. **[H]** "Falcon's stooping on nothing. No — there. Against the cloud. *There.*"
5. **[H]** "Light's gone out on the quay. Wind didn't do that."
6. **[H]** "Smell that? Wet stone and fish. He's been on this ledge, and not long ago."
7. **[H]** "Keep the lanterns hooded. He goes for the light, the old woman says."
8. **[H, losing him]** "Gone into the murk. Tell the Hood we had him a breath."
9. **[H, losing him]** "Skerries. We're not taking a knarr in there for any king."

### Tithe crews: in the hunt
10. **[H]** "Frame's wound. Give me a clean sky and I'll hang a net on his left wing like washing."
11. **[H]** "He rolled it! He *rolled* it, did you see?"
12. **[H, harpooner]** "Line's fast! Pay out, pay out, or he'll have us under!"
13. **[H]** "Drogue's dragging. Let him pull. Let him tire."
14. **[H]** "No blood on the catch, lads. Anyone forgets that, he answers to the Hood."
15. **[H, after a knockdown, groggy]** "…Who put the sky on its side?"
16. **[H, after a knockdown]** "My ears are ringing. Is he gone? Good. Good."
17. **[H, Ketill man, after being pulled from the water]** "…It pulled me *out*. Don't tell the lag-leader. Don't tell my wife either."

### The Hands
18. **Kolbeinn** (measuring) "Thirty ells. She'll want the door wider."
19. **Kolbeinn** (after Fuglabjarg, if saved, Ch VIII) "We're square."
20. **Gauti** (to his dogs) "Not yet, girls. Let it be a hunt. A hunt's no good if it's short."
21. **Gauti** (losing the scent in steam) "Hríð, *heel*. Brimstone. He knows. Gods, he *knows*."
22. **Ásdís** "Henbane, myrtle, poppy-straw, and a bit of wet fleece for the body. It's a recipe, not a crime."
23. **Ásdís** (Act III) "I make smoke for beasts. Not for neighbours."
24. **Ragnfríðr** "You don't break a hawk. You wait it out."
25. **Ragnfríðr** (after Mýrey) "You saw the turf-cutters. A frightened farmer with a tar-brand is crueller than any cage I ever built."
26. **Ylva** (Ch VIII, at the bars) "Take it or don't. I'm not leaving either way."
27. **Ylva** (refusing the tally, if he took the meat) "He takes the meat. He doesn't take the fist. I won't swear a lie to the King."
27b. **Ylva** (refusing the tally, if he refused the meat) "He won't take the meat. He won't take the fist. I won't swear a lie to the King."
27c. **Ragnfríðr** (Ch X, splitting the bond-tally) "You're square with me."

### The levy
28. **[Levy]** "Royal business. Put your nets down, fisherman, and your boat up the shingle."
29. **Þrándr** "The King doesn't want a hawk, Tithe-master. He wants a wonder, before the ice."
30. **[Levy, at the Thing]** "Loose on the crowd? On the *crowd*? …Aye. Aye, sir."

### Villagers: fear
31. **[V]** "Bar the door. Bar it. And put the lamp out, it likes the lamp."
32. **[V]** "That's the racks gone again. Whole winter's cod, and it looks at me like I owe *it*."
33. **[V]** "Silver for where it sleeps, that hooded lot are paying. Silver, Hallkatla."
34. **[V, child, frightened]** "Mam, the roof's breathing."

### Villagers: kin
35. **[V]** "Boats came in full this morning. Full! I don't care what drove them in."
36. **[V]** "Leave a couple of herring at the old woman's foot. Kerlingin. For luck. …For him."
37. **[V]** "Tithe-man asked me where it sleeps. I said Glóðfell. In the crater. With its mother."
38. **[V, Gaelic household]** "*A Dhia*, look at him on the stack, drying his wings like a skarf. Like a great black skarf."
39. **[V, Ketill harbour child]** "I'm the summer-guest, you be the hood-man, and you have to lose."
40. **[V, old fisherman]** "My grandfather's grandfather saw the cairns lit. Never thought I'd see them lit for a reason."

### Mór
41. "Gestr. That's what you are, and that's what I'll call you."
42. "There's older law than the King's. A boð calls a Thing. I'll cut it."
43. (at the Law Rock) "*Gefendr heilir.* A guest has come in. Where will he sit?"
44. (to Sǫlvi) "You counted the mouths, Sǫlvi. Count the boats that came in full."
45. (learning where he winters) "They never wintered here. This one did."

---

## 13. IP guardrails (summary checklist for every department)
- **Never use** Night Fury, plasma (in UI), Berk, Hiccup, Toothless, riders, Outcasts, Berserkers, Dragon Hunters, Grimmel, Viggo, Drago, Johann, Eret, Hush, Nightwake, Nettle, Skerryhold, Sigrún, Eyvi, Wrack, Halvard, Bellows, Kilnback or Freewing.
- **The fan mesh is a stand-in.** It is replaced before any public build (§3.7). Nothing public shows its silhouette.
- **Dragon fiction.** Describe him by his tally-bars, tide-mark throat, amber eyes, cormorant sheen and white-gold spark with its flat clap. Never describe him by ear-fins, hip-wings, green eyes, a blue-violet blast, or a shriek before he is seen.
- **Dragon body language.** Bird and seal cues only (§3.3, §3.6). No ear-fin emotion (ear-fins move only with wind), no purring, no rolling on sand, no tail wrapped round. **No pupil dilation or slit-pupil emotion states; pupils fixed round.**
- **No rider, ever.** People travel in a creel held in his claws.
- **No fish or meat from a bare hand to his face, and no touch at all.** Offerings go on cairn stones or on a falconer's glove at cage bars. First contact is drawn by a fire's heat, not by food.
- **No youth cutting ropes off a downed dragon.** Ylva's act is quiet testimony at a tally table, not a public refusal. The physical escape is the player's.
- **No bolas, and no weapon that wraps a wing and brings him down.** The signature tool is a fleyg-net that drapes and clings.
- **No beacon-chain summons.** The Thing is called by a boð carried hand to hand (or claw to claw); the islands answer with boats, not fires.
- **No "guest-right" framing and no wedding-style massacre framing.** The law is grið; the assembly is protected by þinghelgi.
- **No fall-and-catch climax.** Nobody falls in the finale; the reeve's fate is the warrant choice.
- **No "becomes a legend" ending.** In every ending he is seen.
- **No twin fire-holding colossi** at the harbour, no village stacked on a rock and no hall framed by the harbour stair. One cairn, Austrvarða.
- **No extinction villain and no hidden-egg origin.** Why he is alone stays a mystery. The Tithe never hunted his kind before.
- **No dragon-control tones.** Henbane smoke and henbane-laced fish are the only sedatives.
- **No industrial smelter or alloy motif** at Ketill. It is rope-walks, cooperages, mews and oak cages.
- **No stolen-and-recovered "book of the enemy".** The Tithe's record is a stick-wall that is fouled, not stolen.
- **Avoid the fan STORY.md's beat order.** Ch VIII's escape does not hinge on freeing every caged animal (that is optional), and there is no "one cage left" choice.
- **Hunter design.** Iron caps with mail curtains, felt smoke-masks, rope-guard sleeves and walrus-hide over quilted wadmal. **No horned full-face helms** from the reference image, and **no studded leather**.

---

## 14. Production constraints (to fold into SYS_Tech)
Things the code-driven UE5 pipeline cannot build as first written, and how the story bends to fit. Each item is already reflected in the chapters above.

- **Caves.** Heightmap terrain cannot hold a cave. The Prologue is a **rock-shelter under an overhang** on Kistan's east face, built from a handful of procedural rock meshes. Hellisey's sea cave is **cut as a lair** (Steðji replaces it). A marching-cubes cave commandlet can be scheduled later as its own milestone; nothing in the story depends on it.
- **Humans at the reference detail level** cannot be generated in code. Plan **MetaHuman bodies** plus purchased or contracted **modular garment kits** (walrus-hide panels, rope-guard sleeves, smoke-masks, mail curtains, wadmal layers).
  - **Hero characters capped at 8:** Mór, Sǫlvi, Ragnfríðr, Kolbeinn, Ylva, Tóki, Þrándr, Gauti.
  - **Ásdís** is mid-tier: her smoke-mask is down most of the time, so she needs little facial animation.
  - **Gormlaith** is side content, built from the modular kit with one custom face.
  - **Crowds** (Ch IX island scenes, Ch XI's Thing) come from a modular-parts kit driven by **Mass Entity**.
- **Animal roster.** Ship rigged **gyrfalcon** (also reused for the sea eagle), **elkhound**, **sheep**, **white bear and cub**, **seal**, and **seabirds** (Niagara and boids). **Walrus, orca and porpoise** are distant ambient silhouettes only (the Ch X walrus calves are seen in pens and sliding onto the ice in firelight, at a distance). **Hares, foxes and calves are cut.**
- **Dragon verbs on a fan rig with no animator.** Cap bespoke dragon verbs at **12 animation-backed verbs** that reuse three building blocks: a **grip pose**, a **wing-shake** and a **head-dip**. Rubbing stones, sweeping ash, dropping a wet sail, biting nets and hobbles, grasping and carrying, and roof-walking are all built from those. **Carrying** uses a physics constraint and IK on the forefeet. (When the §3.7 replacement mesh arrives, these are retargeted, not re-authored.)
- **Ships, buoyancy, net cloth and ice floes** are all new systems, and DragonSea is custom, so the Water plugin's buoyancy won't plug in directly.
  - **Boats** are kinematic on splines, with buoyancy faked from the DragonSea height query.
  - **Nets** are pre-skinned skeletal meshes (draped, clinging, split states), not Chaos Cloth over crowds.
  - **Floes** are instanced meshes with scripted break states; Ch X's fire-marks are spawned on them.
- **Forest ground stealth (Ch III).** A 14.8 m-span quadruped needs collision-free lanes in DragonScatter's forest. **Carve lanes and bracken patches** into the forced-wood mask around (4190, 6953).
- **Settlements.** About 12 new settlements and Tithe sites are needed and the Norse kit has only 8 kinds. Add procedural kinds: **cairn, blackhouse, shieling, rope-walk, mew cage, sling frame, net-rack and stick-wall hall**, generated by a berklayout-style script per island.
- **Voice and faces.** About 10 voiced characters plus barks need voice actors or licensed TTS, and facial animation needs MetaHuman Animator (capture hardware) or Audio2Face. Budget for both.
- **Sky.** The per-chapter `Declination` change (§4.3) is cheap. The **aurora** is a new sky material or Niagara system. The southward creep of the snow line and cold band in Act III needs a season parameter on the snow and biome materials.
