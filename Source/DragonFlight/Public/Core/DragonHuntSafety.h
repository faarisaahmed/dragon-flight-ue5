#pragma once

// UE-free (see DragonCoreTypes.h). NOBODY DIES (STORY_BIBLE §2.1, ROADMAP C9). The geometric rules
// that keep every person whole, in one place so they are unit-tested (Tests/Core/test_hunt_safety.cpp)
// and the UE side asserts them with ensureMsgf (Docs/Design/IMPL_M2.md §7):
//
//   S1  no spark bursts within 3 m of a person                 (MercyFuse; ensure in ADragonPlasma::Explode)
//   S2  no knock-back over a drop > 2.2 m, nor into deep water, nor into a structure or a fire; a man
//       knocked flat lies on dry ground clear of every fire      (SafeKnockback + ShoveRules; ensure after every shove)
//   S3  nothing heavy comes down where people stand             (CartTipClear, CanCollapse)
//   S4  a knock-down lasts 45-75 s and ends in a get-up         (Brain::Knock; ensure on every Knocked)
//   S5  a bound dragon is never driven into the ground faster than 24 m/s (< SAFE_CLOSING 26)
//
// There is no "dead" state anywhere in the hunt code, no ragdoll, and person meshes never simulate physics.

#include "Core/DragonPerception.h"
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Safety
		{
			constexpr double FuseRadiusM = 3.5;     // a bolt passing this close to a person air-bursts
			constexpr double FuseShortM = 4.0;      // ... this far back along its path from the closest approach
			constexpr double MinBurstClearM = 3.0;  // S1: the burst point is at least this far from every person
			constexpr double KnockRadiusM = 10.0;   // C9: knocked flat within 10 m of a spark burst
			constexpr double StaggerRadiusM = 25.0; // ... staggered within 25 m
			constexpr double MaxDropM = 2.2;        // S2 (web hunters.js ledge refusal)
			constexpr double LedgeLookM = 2.5;      // the end of a shove keeps this far from any such drop
			constexpr double MaxStepM = 1.0;        // per 0.5 m sample along the shove path
			constexpr double MaxWadeM = 0.8;        // never shoved into water deeper than this
			// A man knocked flat lies on his back: his face is a hand off the ground, so standing-wading
			// depths do not apply. Dry ground only (a film of rain-soaked turf is not water).
			constexpr double MaxLieDepthM = 0.05;
			constexpr double LieBodyM = 1.0;        // a lying man reaches this far round his end point (half his length)
			constexpr double ObstacleClearM = 0.3;  // a shove's path keeps this far outside a structure's footprint ...
			constexpr double HotClearM = 0.8;       // ... and this far outside a lit fire, brazier or burning thing
			constexpr double HotLieClearM = 0.3;    // a lying man's body keeps this far outside a fire's footprint
			constexpr double BoundSinkMaxMS = 24.0; // S5

			/** A bolt's sub-step A -> B against the people (their chest points, m). */
			struct FuseResult
			{
				bool bBurst = false;
				/**
				 * Nowhere on A->B is 3 m clear of everyone (a man within 3 m of A itself: the muzzle on a bolt's
				 * first sub-step, or a man who walked up to its last end point). The bolt gutters out with no
				 * blast at all; BurstAt is A, for the fizzle's puff.
				 */
				bool bFizzle = false;
				Vec3 BurstAt;               // where to air-burst (on the segment, or at A)
				int NearestPerson = -1;
				double ClosestM = 1e9;      // closest approach of the segment to any person
			};

			/**
			 * For every person, the closest approach of segment A->B. If any is < FuseRadiusM: take the one
			 * with the smallest parameter t along the segment; the burst point is P(t) - dir * FuseShortM,
			 * clamped to A; then, while the burst point is closer than MinBurstClearM to ANY person, step it
			 * back toward A by 0.5 m. A is NOT always clear (the muzzle on the first sub-step; a man who walked
			 * up to the last sub-step's end): when A itself is within MinBurstClearM of someone, bFizzle.
			 */
			FuseResult MercyFuse(const Vec3& A, const Vec3& B, const std::vector<Vec3>& People);

			/** Distance from P to the nearest person (1e9 when none). */
			double NearestPersonM(const Vec3& P, const std::vector<Vec3>& People);

			/** Water depth at a point (m, 0 on dry land): the UE side reads lakes and the sea. */
			class WaterQuery
			{
			public:
				virtual ~WaterQuery() = default;
				virtual double DepthAt(double X, double Y) const = 0;
			};

			/** A structure's footprint (a circle on the ground, m); bHot: a lit fire, a lit brazier, a burning thing. */
			struct Obstacle
			{
				double X = 0.0;
				double Y = 0.0;
				double RadiusM = 0.0;
				bool bHot = false;
			};

			/**
			 * What else a shove must respect. Obstacles: the path and the end keep ObstacleClearM (HotClearM)
			 * outside every footprint, unless that sample is no nearer than he started (a man standing at the
			 * fire may be shoved away from it, never toward it). bLying (a knock-down or a sprawl: he will lie
			 * where it ends): the end is dry (MaxLieDepthM) and his body (LieBodyM round the end) clear of
			 * every footprint, by HotLieClearM for a hot one.
			 */
			struct ShoveRules
			{
				const std::vector<Obstacle>* Obstacles = nullptr;
				bool bLying = false;
			};

			struct ShoveResult
			{
				Vec3 End;                   // feet, on the ground
				double DistM = 0.0;         // 0: no safe direction, he sits down where he is
				double YawRad = 0.0;        // direction actually used
				/**
				 * bLying only: false when there is nowhere safe to lie, not even where he stands (in water, by
				 * the fire). The caller must not knock him flat then: he staggers instead.
				 */
				bool bCanLie = true;
			};

			/**
			 * S2. A shove of WantM metres from Start (feet) away along WantYaw. Candidate directions in this
			 * order: WantYaw, then +-30, +-60, +-90, +-120 deg (+ first). A direction is safe when, for every
			 * 0.5 m sample s along it up to WantM: H(s) >= H(start) - MaxDropM, |H(s) - H(s - 0.5)| <= MaxStepM,
			 * and Depth(s) <= MaxWadeM; and at the end point, none of 8 points at 1.25 m and 2.5 m round it is
			 * lower than H(end) - MaxDropM. The first safe direction wins; if none, the distance is halved once
			 * and tried again; then DistM = 0 (he sits down). End.z = H(end).
			 */
			ShoveResult SafeKnockback(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, double WantYaw, double WantM);
			/**
			 * The same with ShoveRules. bLying also tries 150, -150 and 180 deg (a man knocked in the shallows
			 * goes out of them if any way does) before sitting him down where he is.
			 */
			ShoveResult SafeKnockback(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, double WantYaw, double WantM, const ShoveRules& Rules);
			/** The ensure: true when Start -> End respects S2 (the same tests as above along the straight line). */
			bool IsSafeShove(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, const Vec3& End);
			bool IsSafeShove(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, const Vec3& End, const ShoveRules& Rules);
			/** Where a man lies (feet At): dry, and his body clear of every footprint (the per-second S2 check). */
			bool IsSafeToLie(const WaterQuery& W, const Vec3& At, const std::vector<Obstacle>* Obstacles);

			/**
			 * S3. A cart (or any heavy thing) may tip or fall onto a box (centre, half extents in m, yaw) only
			 * when no person stands within the box grown by ClearM (3 m).
			 */
			bool CartTipClear(const Vec3& Centre, double HalfX, double HalfY, double YawRad, const std::vector<Vec3>& People, double ClearM = 3.0);
			/** S3 for structures: CanCollapse == no occupants. */
			inline bool CanCollapse(int Occupants) { return Occupants == 0; }
			/** S4: a knock-down's length is legal. */
			inline bool IsLegalKnock(double Seconds) { return Seconds >= KnockMinS - 1e-6 && Seconds <= KnockMaxS + 1e-6; }
		}
	}
}
