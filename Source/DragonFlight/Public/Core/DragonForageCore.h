#pragma once

// UE-free (see DragonCoreTypes.h). Herring shoals for the fishing dive (ROADMAP M4; C7 fish only; SYS_OpenWorld
// §4.2; STORY_BIBLE §4 Síldargrunn, Ch I "the herring"). M4a's field is a handful of deterministic shoals that
// wander slowly round fixed spots near the coasts; M4b's flocks (gannet rafts, the herring HISM) read the same
// field (ShoalField::PositionAt) so the birds dive where the fish are. Tests/Core/test_needs.cpp ("forage");
// Docs/Design/IMPL_M4.md §4.
//
//   - A shoal is a disc RadiusM wide whose centre wanders on a slow closed loop (WanderM, PeriodS) round its spot.
//   - A plunge into the sea inside a shoal catches one herring (TakeCatch), +6 Fed; a shoal holds Fish and
//     recovers RecoverPerS fish a second, so a few dives in a row never empty it in play, but a test can.
//   - SeedCoastal picks the spots: Síldargrunn first (the story's shoal, fixed), then one spot off each of the
//     chosen islands, at a hashed bearing, the first point outward from the shore with >= MinDepthM of water.

#include "Core/DragonCoreTypes.h"
#include "Core/DragonLiftCore.h"
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Forage
	{
		struct Shoal
		{
			std::string Id;              // "shoal_sildargrunn", "shoal_isle_hagey"
			Vec3 SpotM;                  // where it wanders round (Z = 0, the sea)
			double RadiusM = 70.0;
			double WanderM = 120.0;
			double PeriodS = 900.0;
			double Phase = 0.0;          // 0..1 along the loop at time 0
			double Fish = 400.0;         // fish in it now
			double MaxFish = 400.0;
			double RecoverPerS = 0.2;
		};

		struct Isle
		{
			std::string Id;              // isle_* (World.json islands[].id)
			double X = 0.0, Y = 0.0;     // centre, metres, UE axes
			double RadiusM = 1000.0;
		};

		class ShoalField
		{
		public:
			void Clear() { Shoals.clear(); }
			int Add(const Shoal& S) { Shoals.push_back(S); return static_cast<int>(Shoals.size()) - 1; }
			int Num() const { return static_cast<int>(Shoals.size()); }
			const Shoal& Get(int I) const { return Shoals[static_cast<size_t>(I)]; }

			/** The shoal's centre at TimeS (game seconds), Z = 0. */
			Vec3 PositionAt(int I, double TimeS) const;
			/** The shoal whose disc (plus SlackM) holds PosM at TimeS (the nearest when two overlap), -1 none. */
			int IndexAt(const Vec3& PosM, double TimeS, double SlackM = 0.0) const;
			bool IsShoalAt(const Vec3& PosM, double TimeS) const { return IndexAt(PosM, TimeS) >= 0; }
			/** One fish from shoal I: 1, or 0 when it is fished out (or I is not a shoal). */
			int TakeCatch(int I);
			/** Stocks recover. */
			void Tick(double Dt);

		private:
			std::vector<Shoal> Shoals;
		};

		/** FNV-1a 32 of a string (the deterministic bearing per island). */
		uint32_t Hash(const std::string& S);

		/**
		 * The coastal spots, deterministic for a given terrain: Síldargrunn (9360, 10440) first, then for each isle
		 * whose id is in Pick (in Pick's order) the first point along a hashed bearing, from 1.05 R to 2.5 R in 50 m
		 * steps, with at least MinDepthM of water under it. Isles not found, or with no such point, are skipped.
		 */
		void SeedCoastal(const std::vector<Isle>& Isles, const std::vector<std::string>& Pick, const Lift::HeightQuery& H,
			double MinDepthM, std::vector<Shoal>& Out);

		/** The isles M4a seeds shoals off (Ch I's Hagey and the fishing coasts; IMPL_M4 §4). */
		const std::vector<std::string>& DefaultPick();
	}
}
