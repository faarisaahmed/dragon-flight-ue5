#pragma once

// UE-free (see DragonCoreTypes.h). The Tíund's gyrfalcon spotters (ROADMAP M6; STORY_BIBLE §6.4 "Gyrfalcon
// spotters: belled birds circle above him and mark him for crews within 2 km. Lose them in cloud (above
// 1,200 m), fog or canopy. A spark near (not at) a falcon flushes it home"; §8 IV beat 5; IMPL_M6 §12).
//
//   Block    on her block or the austringer's fist (Home), hooded or watching
//   Climb    cast off: she climbs and flies out toward where he was last seen
//   Mark     "waiting on": she circles 50-70 m above him, belled, and every crew within MarkR knows where he is
//   Lost     she cannot see him (cloud, smoke, fog, canopy, or he outflew her): she rings up over where she lost
//            him, then gives up after LostSearchS
//   Return   back to Home (the lure swung), then Block
//   Flushed  a spark burst near her (not at her: the bolt never aims at a bird): she bolts home and will not
//            go up again for RestS
//
// Sight (CanSee): within SightR in clear air; inside the cloud deck (he is above its base and the cover is
// thick) only within CloudVisR, and she never flies into the cloud herself (she holds CloudHoldM under its
// base); in smoke (the tar-boilers) only within SmokeVisR; in fog within the fog's visibility; under canopy
// within CanopyVisR. Flight is an exact first-order steer of the velocity toward a wanted velocity
// (v = vd + (v - vd) e^(-k dt)) in 0.1 s sub-steps: the same flight at 3 fps and at 60 fps. Units: metres,
// seconds, UE axes (Z up).

#include "Core/DragonCoreTypes.h"
#include <cstdint>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Falcon
		{
			enum class Mode : uint8_t { Block, Climb, Mark, Lost, Return, Flushed, Count };
			const char* ModeName(Mode M);

			struct Params
			{
				double CruiseSpeed = 22.0;     // m/s, ringing up, returning
				double ChaseSpeed = 34.0;      // level pursuit (a gyrfalcon's dash)
				double StoopSpeed = 52.0;      // dropping onto a point below her
				double SteerK = 1.6;           // 1/s: how fast her velocity follows the wanted one
				double SightR = 2000.0;        // clear air
				double MarkR = 2000.0;         // crews this near her know where he is while she marks
				double CloudVisR = 45.0;       // he is in the cloud deck
				double SmokeVisR = 25.0;       // he is in thick smoke
				double CanopyVisR = 40.0;      // he is under trees
				double CloudHoldM = 25.0;      // she stays this far under the cloud base
				double WaitOnAboveM = 55.0;    // circling above him
				double WaitOnR = 70.0;         // the circle's radius
				double MinAglM = 35.0;         // she never flies lower over the ground (except Block / landing home)
				double LoseS = 5.0;            // unseen this long while marking: Lost
				double LostSearchS = 25.0;     // ringing up where she lost him, then Return
				double FlushR = 30.0;          // a spark burst within this (and beyond FlushMinR) flushes her
				double FlushMinR = 3.0;
				double RestS = 120.0;          // after a flush she will not go up again for this long
				double HomeR = 3.0;            // reached the fist / block
			};

			struct Mind
			{
				Mode M = Mode::Block;
				Vec3 Pos;
				Vec3 Vel;
				double ModeT = 0.0;            // seconds in this mode
				double UnseenS = 0.0;          // seconds since she last saw him
				Vec3 LastSeen;                 // where she last saw him
				bool bEverSeen = false;
				double OrbitPhase = 0.0;       // radians round the circle
				double RestLeft = 0.0;         // seconds she will not go up (after a flush)
				int Losses = 0;                // times she lost him this flight
				uint32_t Seed = 1;
			};

			struct Senses
			{
				Vec3 Dragon;
				Vec3 DragonVel;
				Vec3 Home;                     // the austringer's fist or her block
				bool bLaunch = false;          // cast off this step (from Block)
				bool bRecall = false;          // the lure swung: come home
				bool bDragonInCloud = false;   // he is above the cloud base and the cover is thick
				double CloudBaseM = 1e9;       // the deck's base (absolute Z): she holds under it
				double SmokeAtDragon01 = 0.0;  // smoke density round him (the tar-boilers' plumes)
				double FogVisM = 1e9;          // how far one sees in fog at his height (1e9: no fog)
				bool bDragonUnderCanopy = false;
				double GroundZ = 0.0;          // the ground under her (one sample a frame is enough at her height)
				double SparkBurstDistM = 1e9;  // a spark burst this frame this far from her (1e9: none)
			};

			struct StepOut
			{
				bool bSees = false;            // she has him in sight now
				bool bMarking = false;         // Mark and in sight: crews within MarkR know where he is
				bool bLostHim = false;         // she went from Mark to Lost this step
				bool bGaveUp = false;          // Lost ran out this step (she turns for home)
				bool bFlushed = false;         // a spark flushed her this step
				bool bHome = false;            // she reached the fist / block this step
				double Speed = 0.0;
				double Bank = 0.0;             // radians, + = right wing down (the body's roll for the pose)
				bool bFlap = true;             // flapping (climbing, chasing) vs gliding (circling, stooping)
			};

			/** Can she see him from where she is now? (The rule above, for the HUD and the tests.) */
			bool CanSee(const Mind& F, const Senses& S, const Params& P);

			/** One bird, one step (0.1 s sub-steps inside). */
			void Step(Mind& F, const Senses& S, const Params& P, double Dt, StepOut& Out);

			/** Puts her on her block / fist (Block, no velocity). */
			void Hood(Mind& F, const Vec3& Home);
		}
	}
}
