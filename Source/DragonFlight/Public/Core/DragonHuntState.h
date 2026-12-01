#pragma once

// UE-free (see DragonCoreTypes.h). The "Hunt" save blob (ROADMAP C28), version 1.
//
// Version 1 was written as {} by M1A (no owner). M2 fills it WITHOUT a version bump: every member is
// optional and a missing member keeps its default, so {} still reads as "nothing has happened".
// Saving is blocked while roused, bound or taken (UDragonHuntSubsystem::IsSaveBlocked), so the blob
// never needs to hold a live encounter or a captivity in progress.
//
// {
//   "captures": 2, "escapes": 2,
//   "lastEscape": { "camp": "camp_lundr", "method": "ford", "day": 5 },
//   "camps": { "camp_lundr": { "scouted": true, "rackBurntDay": 4, "netsStock": 6 } },
//   "heat": { "isle_lundr": 1.5 }          (H2 fills it; M2 writes what it holds)
// }

#include "Core/DragonJson.h"
#include <cstdint>
#include <map>
#include <string>

namespace DragonCore
{
	namespace Hunt
	{
		struct CampState
		{
			bool bScouted = false;          // he has seen the camp (chart pin, M3)
			int64_t RackBurntDay = -1;      // the net rack burnt on this saga day (restocked the next day)
			int NetsStock = -1;             // -1: the camp's default stock

			bool operator==(const CampState& O) const { return bScouted == O.bScouted && RackBurntDay == O.RackBurntDay && NetsStock == O.NetsStock; }
		};

		struct HuntStateData
		{
			int Captures = 0;
			int Escapes = 0;
			std::string LastEscapeCamp;
			std::string LastEscapeMethod;   // "ford", "night", "struggle"
			int64_t LastEscapeDay = -1;
			std::map<std::string, CampState> Camps;
			std::map<std::string, double> Heat;

			Json ToJson() const;
			/** Missing members keep defaults; a member of the wrong type is an error. {} is valid. */
			static bool FromJson(const Json& J, HuntStateData& Out, std::string* OutError = nullptr);
			bool operator==(const HuntStateData& O) const;
			bool operator!=(const HuntStateData& O) const { return !(*this == O); }
		};
	}
}
