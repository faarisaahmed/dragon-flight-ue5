#pragma once

// UE-free (see DragonCoreTypes.h). The Tíund's memory of him (ROADMAP M6, Hunters H2; IMPL_M6 §2):
//
//   - Island Heat H[i] in [0, 5] (SYS_Hunters §4.2): events add, the hours he is unseen there take away;
//   - the stick-wall (STORY_BIBLE §6.5): one notched stick per WITNESSED sign of him (place, hour, height,
//     what he did), pegged on Ragnfríðr's chart; from the sticks: the habit map (250 m cells, §4.4), the
//     flyways (1 km cells of low passes), his favoured hours, his roost, and the counters (§4.5);
//   - doctrines: a habit crossing its threshold unlocks a doctrine that ARRIVES two in-game days later
//     (news travels by boat); Dawn Raid is locked until after Ch VIII;
//   - Reach (STORY_BIBLE §6.6): the story's tier, and per island where the Tíund actually is;
//   - the free-roam hunt planner with the fair-play caps (IMPL_M6 §2.6) and the difficulty multipliers.
//
// Time: T is ABSOLUTE GAME HOURS (saga day * 24 + hour), so "two in-game days" is T + 48 whatever the
// sky's speed. Rate limits ("<= 1 glimpse per 60 s per island") use the play clock S in seconds.
// Positions are metres on UE axes (X east, Y south). Nothing here allocates per call once warm except
// the stick list (capped) and the event queue (drained by the game every tick).

#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonJson.h"
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Wall
		{
			/** The six doctrines (STORY_BIBLE §6.5). */
			enum class Doctrine : uint8_t
			{
				LanternSeason,   // he hunts mostly at night: chained fire-baskets, hounds after dark, torches on every patrol
				Curtains,        // he relies on gaps and speed: net-curtains across the gaps he uses most
				Bracketing,      // he rolls to dodge: throwers in offset pairs
				HidesAndStraw,   // he sparks freely: wet hides and straw decoys
				DawnRaid,        // he keeps one roost: smoke and climbers at his lair at first light (locked until after Ch VIII)
				LuresAndSilver,  // he stays unseen: lure-rings, a silver bounty for sightings
				Count
			};
			const char* DoctrineId(Doctrine D);              // "lantern_season", ...
			bool DoctrineFromId(const std::string& Id, Doctrine& Out);

			/** What a stick records (the sign he left, as a hood-man would cut it). */
			enum class Sign : uint8_t
			{
				Sighting,        // seen (in flight or on his feet)
				Landing,         // came down (habit +1.0)
				Eating,          // fed (habit +1.5)
				Sleeping,        // slept (habit +3)
				Perch,           // a long perch (habit +0.5)
				Drinking,        // drank (habit +0.5)
				LowPass,         // a low pass, AGL < 80 m (flyway)
				FastPass,        // flat out (> 90 m/s) through
				Roll,            // rolled clear of a net
				Spark,           // sparked
				Snuffed,         // put a light out
				NetBurnt,        // burnt a net
				Escaped,         // got away from a lag
				Tracks,          // tracks read later (a tracker, a hound)
				Count
			};
			const char* SignName(Sign S);

			/** Heat events (SYS_Hunters §4.2 table). */
			enum class HeatEvent : uint8_t
			{
				Glimpse,         // +0.3, <= 1 per 60 s per island
				Sighted,         // +1.0 ("Sighted" horn)
				SparkHeard,      // +0.2, <= 1 per 30 s
				GearDestroyed,   // +0.4, <= 1.2 per minute
				StructureDestroyed, // +1.0
				LivestockTaken,  // +0.7
				BeaconLit,       // +1.5
				Escaped,         // +2.0
				LostHim,         // +0.1 (a tracker: "lost, went up")
				Goodwill,        // -0.5 (villagers who shelter him)
				Count
			};
			const char* HeatEventName(HeatEvent E);

			constexpr double MaxHeat = 5.0;
			constexpr double HoursPerDay = 24.0;
			constexpr double DoctrineDelayHours = 48.0;      // "two in-game days later"
			constexpr int HabitRes = 192;                    // 250 m cells over +-24 km
			constexpr double HabitCellM = 250.0;
			constexpr int FlywayRes = 48;                    // 1 km cells
			constexpr double FlywayCellM = 1000.0;
			constexpr double HalfExtentM = 24000.0;
			constexpr size_t MaxSticks = 600;                // the wall is big, not endless: the oldest fall off

			/** Difficulty multipliers (SYS_Hunters §12 extended for H2; IMPL_M6 §2.7). */
			struct Params
			{
				double HeatGain = 1.0;          // every positive Heat event
				double HeatDecay = 1.0;         // the unseen decay
				double ThresholdMul = 1.0;      // doctrine thresholds (counter-learning x0.6 on Relentless)
				double HuntCooldownMul = 1.0;   // free-roam party spacing
				double HuntHeatGate = 3.0;      // island Heat a free-roam party needs (SYS_Hunters §4.2: tier 3 "Hunt")
				double HoundSpeedMul = 1.0;
				double ScentMul = 1.0;          // how faint a trail the hounds still own
				bool bDoctrines = true;         // Gentle: doctrines still arrive (the story needs them), later
			};
			Params ParamsFor(Difficulty D);

			/** One notched stick. */
			struct Stick
			{
				double T = 0.0;                 // game hours
				double X = 0.0, Y = 0.0;        // metres
				double AglM = 0.0;
				Sign What = Sign::Sighting;
				std::string Island;
				bool bNight = false;
				bool bFalse = false;            // fouled (false sign; M6b word-boats)
				bool operator==(const Stick& O) const;
			};

			struct DoctrineState
			{
				bool bUnlocked = false;         // the threshold was crossed
				double ThresholdT = -1.0;       // game hours when it was crossed
				double ArriveT = -1.0;          // ThresholdT + 48
				bool bArrived = false;
				bool bHeld = false;             // crossed while locked (Dawn Raid before Ch VIII): waits for the unlock
				bool operator==(const DoctrineState& O) const;
			};

			/** What the wall makes of the sticks (recomputed on every new stick; cheap: <= 600). */
			struct Reading
			{
				int Sticks = 0;                 // true sticks (fouled ones count in the clusters but are marked)
				int NightSticks = 0;
				double NightFrac = 0.0;
				int LowOrFast = 0;              // low passes + flat-out passes
				int TopFlywayCount = 0;         // crossings in the busiest flyway cell
				int Rolls = 0;
				int Sparks = 0;
				int RoostSleeps = 0;            // sleeps in the busiest sleeping cell
				int RoostCell = -1;
				double UnseenDays = 0.0;        // whole days since the last stick, while the Tíund watches
				int FavouredHour = -1;          // the busiest of 24 hours, -1 with no sticks
				int Fouled = 0;                 // M6b: false sticks on the wall (word-boats, false sign)
			};

			/** A line the game logs and toasts (drained with TakeEvents). */
			struct Event
			{
				enum class Kind : uint8_t { Threshold, Arrived, Held, Released, Stick, HeatTier, Reach } What = Kind::Stick;
				Doctrine Doc = Doctrine::Count;
				double T = 0.0;
				std::string Island;
				int Value = 0;
				std::string Text;
			};

			/** Doctrine thresholds (before ThresholdMul). Public so the Folk page can say how near each is. */
			struct Thresholds
			{
				int LanternSticks = 6;          // at least this many sticks ...
				double LanternNight = 0.6;      // ... most of them at night
				int CurtainsPasses = 8;         // low or flat-out passes ...
				int CurtainsFlyway = 4;         // ... and one gap used this often
				int BracketingRolls = 5;
				int HidesSparks = 10;
				int DawnRoost = 4;              // sleeps in one cell
				double LuresUnseenDays = 3.0;   // days unseen while they look ...
				int LuresMinSticks = 3;         // ... after they know he exists
			};

			class StickWall
			{
			public:
				Params P;
				Thresholds Th;

				// --- inputs ----------------------------------------------------------------------------
				/**
				 * A sign of him. Witnessed (an observer, a villager, a hound, tracks read): a stick, the
				 * habit map and flyways learn it. Unwitnessed: nothing (the Tíund cannot know what nobody saw).
				 */
				void Record(Sign What, double T, double S, const Vec3& PosM, double AglM, const std::string& Island, bool bNight, bool bWitnessed);
				/**
				 * M6b (STORY_BIBLE §6.5 "foul it"): a FALSE stick: a word-boat's false sighting, his decoy wing-marks on a
				 * beach he never uses. It counts where the wall clusters (habit cells, flyways: crews row to empty beaches,
				 * curtains go up across gaps he never flies) but never in the reading's true counts (no doctrine learns
				 * from it). No rate limit: each word-boat is one stick.
				 */
				void RecordFalse(Sign What, double T, const Vec3& PosM, double AglM, const std::string& Island, bool bNight);
				/** Heat on an island (rate limits on the play clock S, seconds). */
				void AddHeat(const std::string& Island, HeatEvent E, double S);
				/**
				 * Hourly upkeep, called as often as the game likes: Heat decay per game hour he is not on that
				 * island (x2 at night elsewhere), habit decay per game day, the doctrine thresholds and arrivals.
				 * T must not run backwards (a load restores it through FromJson).
				 */
				void Tick(double T, const std::string& DragonIsland, bool bNight);
				void SetStoryReach(int Tier);                    // 0..4, from the story (Ch III: 1)
				/** An island's Heat set outright (an M5 save's stored "heat"; the console). Clamped to [0, 5]. */
				void SetHeat(const std::string& Island, double H);
				void SetDawnRaidUnlocked(bool bUnlocked);        // after Ch VIII
				/** Shots and debugging only: the doctrine has arrived at T (its threshold two days before). */
				void DebugArrive(Doctrine D, double T);
				void Reset();

				// --- queries ---------------------------------------------------------------------------
				double GetHeat(const std::string& Island) const;
				int HeatTier(const std::string& Island) const;   // floor(H): 0 Quiet .. 5 Great Hunt
				int GetStoryReach() const { return StoryReach; }
				/** Reach on an island: the story tier where the Tíund is (Heat >= 1, a camp, or a stick there), else one less. */
				int ReachAt(const std::string& Island) const;
				void MarkPresence(const std::string& Island);    // a camp stands there (Hunt.json)
				const DoctrineState& GetDoctrine(Doctrine D) const { return Docs[static_cast<int>(D)]; }
				bool Arrived(Doctrine D) const { return Docs[static_cast<int>(D)].bArrived; }
				/** 0..1+ progress toward a doctrine's threshold (the Folk page; 1 = crossed). */
				double Progress(Doctrine D) const;
				const Reading& Read() const { return R; }
				const std::vector<Stick>& GetSticks() const { return Sticks; }
				const std::map<std::string, double>& HeatMap() const { return Heat; }
				double LastT() const { return LastTickT; }

				float Habit(int I, int J) const { return HabitCells[static_cast<size_t>(J) * HabitRes + I]; }
				static bool HabitCellOf(double XM, double YM, int& OutI, int& OutJ);
				static Vec3 HabitCellCentre(int I, int J);
				/** The N best habit cells (score >= MinScore), best first: where snares and hides would go. */
				void TopHabitCells(int N, std::vector<int>& OutCells, double MinScore = 0.5) const;
				int Flyway(int I, int J) const { return FlywayCells[static_cast<size_t>(J) * FlywayRes + I]; }

				/** Drained by the game each tick ([Hunt] lines, toasts). */
				std::vector<Event> TakeEvents();

				// --- save -----------------------------------------------------------------------------
				/** The "wall" member of the Hunt blob. {} is a fresh wall. Habit cells as a sparse list. */
				Json ToJson() const;
				static bool FromJson(const Json& J, StickWall& Out, std::string* OutError = nullptr);
				bool SameState(const StickWall& O) const;

			private:
				std::map<std::string, double> Heat;
				std::map<std::string, double> LastGlimpseS, LastSparkS;
				std::map<std::string, std::vector<double>> GearS;   // gear-destroyed times in the last minute
				std::map<std::string, bool> Presence;
				std::vector<Stick> Sticks;
				std::vector<float> HabitCells = std::vector<float>(static_cast<size_t>(HabitRes) * HabitRes, 0.f);
				std::vector<int> FlywayCells = std::vector<int>(static_cast<size_t>(FlywayRes) * FlywayRes, 0);
				std::map<int, int> SleepCells;                      // habit cell -> witnessed sleeps
				DoctrineState Docs[static_cast<int>(Doctrine::Count)];
				int StoryReach = 0;
				bool bDawnRaidUnlocked = false;
				double LastTickT = -1.0;
				double LastHabitDayT = -1.0;
				double LastStickT = -1.0;
				double WatchSinceT = -1.0;                          // Reach >= 1 since (unseen days count from here)
				std::string LastDragonIsland;
				Reading R;
				std::vector<Event> Events;

				void Recount();
				bool Crossed(Doctrine D) const;
				void Push(Event::Kind K, Doctrine D, double T, const std::string& Island, int Value, const std::string& Text);
			};

			// --- free-roam hunts (IMPL_M6 §2.6: the fair-play caps) ------------------------------------------

			struct FreeRoamInput
			{
				int Reach = 0;                  // ReachAt(his island)
				double Heat = 0.0;              // GetHeat(his island)
				bool bStoryOwnsMoment = false;  // a scene, a listen/approach beat, a cutscene, the title, captivity
				bool bAtLair = false;           // on a lair's bed or within its mouth (a sanctuary until Dawn Raid)
				bool bResting = false;          // asleep / resting
				bool bPartyOut = false;         // a hunt party is already out (the cap is one)
				double SinceLastPartyS = 1e9;   // play seconds since the last party went home
				double SinceEscapeS = 1e9;      // since he last escaped a capture or a lag
				double FreshSpoorAgeH = 1e9;    // game hours since the freshest spoor point near a party origin
				double FreshSpoorDistM = 1e9;   // its distance from the nearest origin (a camp, a settlement's shore)
				double Hour = 12.0;
				bool bLanternSeason = false;    // hounds work after dark only once it has arrived
				bool bDawnRaid = false;         // the lair is no sanctuary once it has
				bool bOverWaterOrAir = false;   // nothing to follow (still allowed if there is fresh spoor ashore)
			};
			struct FreeRoamDecision
			{
				bool bLaunch = false;
				const char* Why = "";           // the first cap that held it back ("cooldown", "heat", ...), or "launch"
				int Hounds = 3;
				int NetMen = 0;                 // Reach 1: none (a chase, never a capture by a handler and dogs)
				double GiveUpS = 480.0;         // a party goes home after this long without contact
			};
			/** The caps, in order (the first that holds decides). Base spacing 600 s x HuntCooldownMul; 900 s after an escape. */
			FreeRoamDecision PlanFreeRoam(const FreeRoamInput& In, const Params& P);
			constexpr double FreeRoamBaseCooldownS = 600.0;
			constexpr double FreeRoamEscapeGraceS = 900.0;
			constexpr double FreeRoamSpoorMaxAgeH = 0.5;
			constexpr double FreeRoamSpoorMaxDistM = 1500.0;
		}
	}
}
