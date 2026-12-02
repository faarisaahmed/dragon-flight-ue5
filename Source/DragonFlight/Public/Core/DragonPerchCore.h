#pragma once

// UE-free (see DragonCoreTypes.h). Perch points, the 4 Hz places probe, and perch-and-listen (ROADMAP M4 "Perch
// points and perch-and-listen (Listen beats and ambient barks)", "DragonPlaces.* (perch, viewpoint, stone and cairn
// proximity at 4 Hz)"; SYS_OpenWorld §7.3; STORY_BIBLE §3.4 "Perch-and-listen: landing quietly near people lets him
// overhear. This is the story's main delivery channel", Ch II beats 3 and 5). Docs/Design/IMPL_M4.md §11.3;
// Tests/Core/test_animal.cpp ("perch", "listen").
//
//   Perch assist   flying slower than 30 m/s within 25 m (horizontally) of a perch top no more than 6 m above him
//                  and no more than 60 m below: "Hold R to perch". Holding Land flies a guided 1.2 s arc (ArcPoint)
//                  onto the top and sets him down perched. Perches are Places.json's perch and viewpoint places
//                  (605 found on the bake, 33 island viewpoints, 5 settlement roof ridges flagged "roof"/"listen").
//   Probe          the nearest perch, viewpoint, picture stone, cairn and story lair within 300 m, at 4 Hz.
//   Listen         perched on a "listen" roof (or any roof inside a settlement), still, having ARRIVED QUIETLY (the
//                  islanders' watcher never reached Flee: DragonApproachCore), after 2.5 s a Listen beat begins:
//                  three lines of the settlement's pool, one every 6.5 s, the pool's order rotated by the perch and
//                  the day so a second visit hears something else. A loud arrival (Flee) hushes the house: one hush
//                  line and no beat there for 60 s.
//   Barks          near a settlement (inside its radius + 150 m), low and slow, at most one ambient bark per 25 s:
//                  the village's own life when he is unseen (calm/alert), alarm barks when he is loud (flee).
//   Lines are string keys "ui.listen.<pool>.<n>" (n = 1..PoolSize) and "ui.bark.<calm|alarm>.<n>" in
//   Content/UI/Strings/UI/animal.csv; speakers are part of the line ("A fisherman, low: ...").

#include "Core/DragonCoreTypes.h"
#include "Core/DragonPlacesCore.h"
#include "Core/DragonApproachCore.h"
#include <cstdint>
#include <string>

namespace DragonCore
{
	namespace Perch
	{
		constexpr double AssistRadiusM = 25.0;
		constexpr double AssistMaxSpeedMS = 30.0;
		constexpr double AssistAboveM = 6.0;      // a top this far above him is still reachable
		constexpr double AssistBelowM = 60.0;
		constexpr double ArcS = 1.2;
		constexpr double LeaveRadiusExtraM = 2.5; // walking further than r + this off the top ends the perch

		/** The kinds he perches on. */
		uint32_t PerchKinds();
		/** The best perch for the assist: nearest (3D) reachable top, nullptr when none. */
		const Places::Place* PickPerch(const Places::Index& Idx, const Vec3& PosM, double SpeedMS);
		/** The guided flare onto a perch: T 0..1 from From to To, a smooth ease with a 2.5 m lift in the middle. */
		Vec3 ArcPoint(const Vec3& From, const Vec3& To, double T);

		struct ProbeResult
		{
			const Places::Place* Perch = nullptr;  double PerchM = 1e9;
			const Places::Place* View = nullptr;   double ViewM = 1e9;
			const Places::Place* Stone = nullptr;  double StoneM = 1e9;
			const Places::Place* Cairn = nullptr;  double CairnM = 1e9;
			const Places::Place* Lair = nullptr;   double LairM = 1e9;
			const Places::Settlement* Settlement = nullptr;  // the settlement whose radius (+150 m) holds him
		};
		/** What is near PosM (horizontal distances), each the nearest within RadiusM. */
		ProbeResult Probe(const Places::Index& Idx, const Vec3& PosM, double RadiusM = 300.0);

		// --- Listen -----------------------------------------------------------------------------------------------

		/** The talk he can overhear, by settlement (Skarfasker's fowlers) and type (Settlements.json "type"). */
		const char* PoolFor(const std::string& SettlementId, const std::string& SettlementType, bool bHallRoof);
		/** Lines in a pool ("harbour" 6, "hall" 5, ...); 0 for an unknown pool. */
		int PoolSize(const std::string& Pool);
		/** "ui.listen.<pool>.<n>" (n 1-based). */
		std::string LineKey(const std::string& Pool, int N);
		/** The bark tables: "calm" (the village's own life) and "alarm". */
		int BarkSize(bool bAlarm);
		std::string BarkKey(bool bAlarm, int N);

		/** The rotation of a pool for one perch on one day: line n of the beat is LinesOrder(...)[n]. */
		int BeatLine(const std::string& PerchId, int64_t Day, int BeatIndex, int LineInBeat, int PoolN);

		struct ListenFrame
		{
			double Dt = 0.0;
			bool bPerched = false;       // perched on THIS perch
			bool bListenPerch = false;   // a listen roof (or a roof inside a settlement)
			bool bStill = true;          // not walking, not aiming
			Approach::Level Islanders = Approach::Level::Calm;  // the house's watcher now
		};

		/** One perch-and-listen session (the UE side keeps one, reset when he perches somewhere new). */
		class Listener
		{
		public:
			enum class Event : uint8_t { None, Line, Hush };
			void Begin(const std::string& PerchId, const std::string& Pool, int64_t Day);
			/** Returns Line (OutKey = the line to say), Hush (OutKey = "ui.listen.hush"), or None. */
			Event Tick(const ListenFrame& F, std::string& OutKey);
			bool IsActive() const { return !PerchId.empty(); }
			int LinesSaid() const { return Said; }
			double HushLeftS() const { return HushS; }
			const std::string& GetPool() const { return Pool; }

			static constexpr double SettleS = 2.5;
			static constexpr double LineEveryS = 6.5;
			static constexpr int LinesPerBeat = 3;
			static constexpr double HushHoldS = 60.0;

		private:
			std::string PerchId, Pool;
			int64_t Day = 0;
			double StillT = 0.0, NextT = 0.0, HushS = 0.0;
			int Beat = 0, InBeat = 0, Said = 0;
			bool bHushed = false;
		};

		/** At most one bark per 25 s while he is near a settlement, low (AGL < 60 m) and slow (< 15 m/s). */
		class Barker
		{
		public:
			/** True when a bark is due: OutKey is the line. Seed advances deterministically. */
			bool Tick(double Dt, bool bNearSettlement, bool bLowAndSlow, Approach::Level Islanders, std::string& OutKey);
			static constexpr double EveryS = 25.0;
		private:
			double Since = 15.0;   // the first bark comes ~10 s after he arrives
			uint32_t Seed = 0x2545F491u;
			Approach::Level Last = Approach::Level::Calm;
		};
	}
}
