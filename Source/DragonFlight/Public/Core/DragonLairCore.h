#pragma once

// UE-free (see DragonCoreTypes.h). Where he sleeps (ROADMAP M4 "3 story lairs, each with a bracken cleft, a Hoard
// shelf, rest-to-time and a rest-save"; C19; STORY_BIBLE §3.5 "Saving", §3.6 items 1 and 4, Ch I beat 4 "Choose a
// lair", the Prologue's overhang on Kistan; SYS_OpenWorld §6). Docs/Design/IMPL_M4.md §11.2;
// Tests/Core/test_animal.cpp ("lair", "hoard").
//
//   The lairs   the three roosts of Ch I's choice, at Places.json's story_lair places (places.py's authored sites):
//               Mávastakkr (the default, "isle_mavastakkr_lair"), Snælda ("stack_snaelda_lair"), Steðji
//               ("stack_stedji_lair"); plus the Prologue's winter shelter under the overhang on Kistan's east face,
//               which is a place to sleep but never a lair he can claim (the bible: "Not a lair option").
//               Each is built from a shelter variant of Tools/LairKit (Data/World/LairKit.json: scanned rock pieces
//               composed in Blender, the bracken bed and the Hoard shelf's sockets).
//   Rest        on the bracken bed, hold Interact: he sleeps until the next of dawn (05:30) or dusk (20:30) that is at
//               least MinSleepH away (WakeHour). Sleep pays off weariness (the needs' OnSlept), advances the sky, and
//               writes a Rest save. The first rest at a story lair claims it ("lair.home" in the World flags).
//   The Hoard   the World blob's Hoard set (story actions "hoard") is the journal: each item sits on the shelf at a
//               fixed socket (the catalogue's order, so a load puts every keepsake back where it was) and reads as a
//               three-line memory (strings ui.hoard.<id>.name / .m1 .m2 .m3). Eight shelf sockets; later items
//               stand on the floor of the cleft in front of the shelf (sockets 8..).

#include "Core/DragonCoreTypes.h"
#include <set>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Lair
	{
		struct LairDef
		{
			const char* Id;              // "lair_mavastakkr"
			const char* PlaceId;         // the Places.json place it stands at ("isle_mavastakkr_lair"); "" = AtM below
			const char* NameId;          // Places.csv id that names it ("isle_mavastakkr")
			const char* Variant;         // the shelter in LairKit.json ("cleft", "needle", "anvil", "coffer")
			bool bClaimable;             // a lair (true) or only a shelter (Kistan)
			int FlagIndex;               // "lair.home" value when this is home (1..3; 0 = never)
			double AtX, AtY;             // UE metres, when PlaceId is "" (Kistan's overhang, found on the bake)
			double FaceYawDeg;           // when PlaceId is "": which way the shelter opens (UE yaw)
		};

		/** The four sleeping places, lairs first (Mávastakkr is the default and index 0). */
		const std::vector<LairDef>& All();
		const LairDef* Find(const std::string& Id);
		/** The lair "lair.home" names (1-based FlagIndex), nullptr for 0 or unknown. */
		const LairDef* FromFlag(int FlagValue);

		constexpr double DawnH = 5.5;
		constexpr double DuskH = 20.5;
		constexpr double MinSleepH = 4.0;
		/** How close to the bed (horizontally, metres) and how still he must be to lie down. */
		constexpr double BedReachM = 6.0;
		constexpr double HoldToSleepS = 1.5;

		/**
		 * Hours of sleep from NowH (0..24) to the next dawn or dusk at least MinSleepH ahead, and that hour (OutWakeH,
		 * 0..24). Asleep at 21:00: wakes 05:30 (8.5 h); at 06:00: wakes 20:30 (14.5 h); at 03:00: wakes 20:30 (dawn
		 * is too near).
		 */
		double SleepHours(double NowH, double* OutWakeH = nullptr);

		/** A keepsake on the shelf (STORY_BIBLE §3.6 item 4, §9 "The Hoard"). */
		struct HoardItem
		{
			const char* Id;              // "hoard_tarpot_lid" (the story's hoard action id)
			const char* Shape;           // the LairKit mesh it is drawn with ("lid", "cast", "bell" ...)
		};
		/** The catalogue, in shelf order. */
		const std::vector<HoardItem>& Catalogue();
		const HoardItem* FindItem(const std::string& Id);
		constexpr int ShelfSockets = 8;

		/** Where each held item sits: (item id, socket index), catalogue order first, then unknown ids by name. */
		std::vector<std::pair<std::string, int>> ShelfLayout(const std::set<std::string>& Held);

		/** The strings an item reads with: "ui.hoard.<id>.name", ".m1", ".m2", ".m3" (Line 0 = name). */
		std::string ItemKey(const std::string& Id, int Line);
	}
}
