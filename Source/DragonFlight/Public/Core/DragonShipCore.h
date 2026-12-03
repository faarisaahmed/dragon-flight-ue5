#pragma once

// UE-free (see DragonCoreTypes.h). The Tíund's boats (ROADMAP M6 "Hunt ships v1"; SYS_Hunters §5.3; STORY_BIBLE
// §6.7; IMPL_M6 §14): kinematic hulls that row or sail a route over water deep enough for them, never into the
// skerries they cannot follow him into, and the harpoon færing's line-and-drogue.
//
//   Boat      a kind (net-knarr, harpoon færing, supply knarr, word-boat), a position on the sea, a heading, a
//             speed; it steers for the next route point with a turn rate of speed / TurnRadius (oars give a
//             minimum: a færing turns on the spot), accelerates and slows exactly, and probes the depth ahead:
//             water shallower than its MinDepthM stops it (bBlocked: "the knarrs can't follow into reefs").
//             The game puts it on ADragonSea::SurfaceM and pitches/rolls it to the swell; it never sinks.
//   Route     PlanRoute: straight when the water is deep all the way, else an A* over 80 m cells of deep water.
//   Tether    the harpoon's barbless spade head tangled in his wing webbing, a walrus-hide line to a sealskin
//             drogue float that drags in the water: while the line is taut it slows him and tires him (the
//             game turns DragFrac into wing bind and weariness: the flight model is not touched). Climbing hard
//             with the drogue lifted out of the water snaps the line; a dive into the sea frees the head; a
//             spark on the line burns it through. Nothing pierces: the head cannot cut (STORY_BIBLE §2.1).
// Units: metres, seconds, UE axes; yaw in radians (0 = +X).

#include "Core/DragonCoreTypes.h"
#include <cstdint>
#include <functional>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Ship
		{
			enum class Kind : uint8_t { NetKnarr, HarpoonFaering, SupplyKnarr, WordBoat, Count };
			const char* KindName(Kind K);

			struct Params
			{
				double CruiseSpeed = 5.0;      // m/s
				double MaxSpeed = 7.0;
				double Accel = 0.6;            // m/s^2
				double TurnRadius = 60.0;      // m at speed
				double MinTurnRate = 0.0;      // rad/s at any speed (oars)
				double MinDepthM = 3.0;        // draft + margin: shallower than this stops it
				double ProbeM = 40.0;          // how far ahead it looks for shallows
				double ArriveR = 25.0;         // a route point is reached
			};
			Params ParamsFor(Kind K);

			/** Depth of water (m, > 0 is water) at a point: the sea or a lake, from the game's heightfield. */
			using DepthFn = std::function<double(double, double)>;

			struct Boat
			{
				Kind K = Kind::NetKnarr;
				Vec3 Pos;                      // on the sea (Z is the game's)
				double Yaw = 0.0;
				double Speed = 0.0;
				std::vector<Vec3> Route;
				int Next = 0;
				bool bArrived = false;
				bool bBlocked = false;         // shallows ahead: it stops (and says so)
				double WantSpeed = -1.0;       // < 0: the kind's cruise
				double OarPhase = 0.0;         // 0..1 the stroke (the oars' pose)
				double BlockedS = 0.0;
			};

			struct StepOut
			{
				bool bReachedPoint = false;
				bool bArrivedNow = false;
				bool bBlockedNow = false;
				double TurnRate = 0.0;         // rad/s (the heel: + = turning toward +Y)
			};

			/** One boat, one step (0.25 s sub-steps inside). */
			void Step(Boat& B, const Params& P, const DepthFn& Depth, double Dt, StepOut& Out);

			/**
			 * A route over water at least MinDepth deep from A to B: the straight line when it is deep all the way
			 * (probed every 20 m), else an A* over CellM cells in the box round A and B (padded by PadM). False when
			 * there is none (B is ashore, or the reefs close it off): Out is then empty.
			 */
			bool PlanRoute(const Vec3& A, const Vec3& B, double MinDepth, const DepthFn& Depth, std::vector<Vec3>& Out,
				double CellM = 80.0, double PadM = 1200.0);

			/** True when the line A-B is at least MinDepth deep everywhere (every StepM). */
			bool ClearLine(const Vec3& A, const Vec3& B, double MinDepth, const DepthFn& Depth, double StepM = 20.0);

			// --- the harpoon's line and drogue ------------------------------------------------------------------

			struct TetherParams
			{
				double LineM = 45.0;           // walrus-hide line
				double DrogueDragK = 0.9;      // the float's drag in the water (per m/s of pull): DragFrac = 1 - e^(-k v / 30)
				double SnapClimbMS = 9.0;      // climbing this fast ...
				double SnapLiftM = 40.0;       // ... with the drogue lifted clear (his height over the sea > this) ...
				double SnapHoldS = 1.2;        // ... for this long snaps the line
				double MaxS = 75.0;            // the head works loose by itself after this
				double WearPerS = 0.35;        // weariness a second while taut
			};

			struct Tether
			{
				bool bOn = false;
				Vec3 Drogue;                   // the float (on the sea while he is low)
				double Age = 0.0;
				double ClimbHeld = 0.0;
				bool bTaut = false;
				double DragFrac = 0.0;         // 0..1 how hard it holds him back now
			};

			enum class TetherEnd : uint8_t { None, Snapped, Dived, Burnt, WorkedLoose, Shed };   // Shed: the game's (the head came out with the net he rolled or bit off)
			const char* TetherEndName(TetherEnd E);

			/** The harpoon struck: the drogue starts where the færing is. */
			void Strike(Tether& T, const Vec3& DrogueAt);
			/**
			 * One step: DragonPos/Vel his, SeaZ the sea under the drogue, bDragonInSea he is in the water, bLineBurnt
			 * a spark crossed the line this frame. Returns how it ended (None while it holds).
			 */
			TetherEnd StepTether(Tether& T, const TetherParams& P, const Vec3& DragonPos, const Vec3& DragonVel, double SeaZ,
				bool bDragonInSea, bool bLineBurnt, double Dt);
		}
	}
}
