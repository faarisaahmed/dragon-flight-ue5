#include "Core/DragonLairCore.h"

#include <algorithm>
#include <cmath>

// The lairs, rest-to-time and the Hoard shelf (DragonLairCore.h; Docs/Design/IMPL_M4.md §11.2).

namespace DragonCore
{
	namespace Lair
	{
		const std::vector<LairDef>& All()
		{
			// Kistan's overhang: the east face of the coffer (STORY_BIBLE Prologue), the steepest lip on the M3 bake's
			// east face, (-17890, 10955): ground ~80 m on top of a 170 m drop to the sea floor, opening east (yaw 0).
			static const std::vector<LairDef> Defs = {
				{ "lair_mavastakkr", "isle_mavastakkr_lair", "isle_mavastakkr", "cleft", true, 1, 0.0, 0.0, 0.0 },
				{ "lair_snaelda", "stack_snaelda_lair", "stack_snaelda", "needle", true, 2, 0.0, 0.0, 0.0 },
				{ "lair_stedji", "stack_stedji_lair", "stack_stedji", "anvil", true, 3, 0.0, 0.0, 0.0 },
				{ "shelter_kistan", "", "isle_kistan", "coffer", false, 0, -17890.0, 10955.0, 0.0 },
			};
			return Defs;
		}

		const LairDef* Find(const std::string& Id)
		{
			for (const LairDef& D : All()) if (Id == D.Id) return &D;
			return nullptr;
		}

		const LairDef* FromFlag(int FlagValue)
		{
			if (FlagValue <= 0) return nullptr;
			for (const LairDef& D : All()) if (D.FlagIndex == FlagValue) return &D;
			return nullptr;
		}

		double SleepHours(double NowH, double* OutWakeH)
		{
			double Now = std::fmod(NowH, 24.0);
			if (Now < 0.0) Now += 24.0;
			double Best = 1e9, BestWake = DawnH;
			for (const double Wake : { DawnH, DuskH })
			{
				double H = Wake - Now;
				while (H < MinSleepH) H += 24.0;
				if (H < Best) { Best = H; BestWake = Wake; }
			}
			if (OutWakeH) *OutWakeH = BestWake;
			return Best;
		}

		const std::vector<HoardItem>& Catalogue()
		{
			// STORY_BIBLE §3.6 item 4 and §9: the keepsakes named in the story, in the order the main path gives them.
			static const std::vector<HoardItem> Items = {
				{ "hoard_tarpot_lid", "lid" },        // Ch II, Mór's tar-pot lid
				{ "hoard_footprint_cast", "cast" },   // Ch III, Kolbeinn's clay cast of his footprint
				{ "hoard_egg_basket", "basket" },     // Tóki's gull-egg basket
				{ "hoard_tholepin", "tholepin" },     // a herring-boat's carved tholepin
				{ "hoard_net_sinker", "sinker" },     // Ch VI, Kolbeinn's soapstone net-sinker
				{ "hoard_falcon_bell", "bell" },      // Ch VIII, Ylva's falcon bell
				{ "hoard_ring_pin", "ringpin" },      // Gormlaith's Gaelic ring-pin
				{ "hoard_stone_rubbing", "rubbing" },  // a picture-stone rubbing
				{ "hoard_wolf_tuft", "tuft" },        // a wolf-grey tuft from Gauti's cloak
			};
			return Items;
		}

		const HoardItem* FindItem(const std::string& Id)
		{
			for (const HoardItem& I : Catalogue()) if (Id == I.Id) return &I;
			return nullptr;
		}

		std::vector<std::pair<std::string, int>> ShelfLayout(const std::set<std::string>& Held)
		{
			std::vector<std::pair<std::string, int>> Out;
			int Next = 0;
			for (const HoardItem& I : Catalogue())
				if (Held.count(I.Id)) Out.emplace_back(I.Id, Next++);
			for (const std::string& Id : Held)   // std::set: by name
				if (!FindItem(Id)) Out.emplace_back(Id, Next++);
			return Out;
		}

		std::string ItemKey(const std::string& Id, int Line)
		{
			static const char* const Suffix[4] = { ".name", ".m1", ".m2", ".m3" };
			const int L = Line < 0 ? 0 : (Line > 3 ? 3 : Line);
			return "ui.hoard." + Id + Suffix[L];
		}
	}
}
