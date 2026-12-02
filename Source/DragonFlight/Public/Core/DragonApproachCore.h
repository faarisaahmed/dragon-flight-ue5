#pragma once

// UE-free (see DragonCoreTypes.h). "Approach gently" (ROADMAP M4; STORY_BIBLE §3.6 item 2, Ch II beat 4;
// SYS_OpenWorld §5 "reaction to the dragon"): the skittish rule every watcher shares, wildlife and islanders
// alike. How far off a watcher notices him and how far off it bolts both grow with how LOUD his approach is:
// flying flat out, sparking, a hard fast landing and a straight closing run all make him "bigger"; a slow,
// crouched walk with the neck low makes him smaller. A slow approach lets him get near; a fast one empties the
// cliff. Docs/Design/IMPL_M4.md §11.4; Tests/Core/test_animal.cpp ("approach").
//
//   Loudness L >= 0.35   = Base(how he moves) x (1 + Closing/12) x Spark x Landing, clamped 0.35 .. 4
//       Base:  on foot: 0.4 still, 0.45 crouched and slow (< 2.5 m/s, "stalking"), 0.7 walking, 1.0 running;
//              flying:  0.45 a silent glide (< 15 m/s: heard, not seen coming, so no closing term), 0.8 gliding
//              (< 25 m/s), 1.0 cruising, 1.8 flat out, 3.0 turbo; hovering low (the downwash) 1.3; swimming 0.6.
//       Spark: x2.5 for 8 s after a spark (Glow/flash and the clap).
//       Landing: x(1 + max(0, touchdown sink - 3)/4) for 4 s after he touched down (a thump, not a set-down).
//   A watcher (Observer) has AlertM and FleeM at L = 1. Its reaches are AlertM*L and FleeM*L.
//       dist > AlertM*L            Calm
//       FleeM*L < dist <= AlertM*L  Alert (heads up; people stop talking, birds shuffle)
//       dist <= FleeM*L            Flee
//   Threat01 = clamp((AlertM*L - dist) / (AlertM*L - FleeM*L), 0, 1) (1 at the flee line and inside).
//
// Watcher adds hysteresis so a watcher does not flicker at a boundary: Alert holds 4 s after the last alerting
// frame; Flee holds SettleS (the species' "settle back" time; 0 = until it has flown off and returns).
// Mór (Ch II): FleeM 30, AlertM 90 at L 1, so a slow crouched walk (L 0.45) is noticed at 40 m and only bolts her
// at 13.5 m: "land within 40 m without spooking her" works when he lands softly and walks in low.

#include "Core/DragonCoreTypes.h"
#include <cstdint>

namespace DragonCore
{
	namespace Approach
	{
		/** How he moves this frame (filled from the pawn). */
		struct Stimulus
		{
			double DistM = 1e9;          // from the watcher to him (3D)
			double SpeedMS = 0.0;        // his speed (ground speed on foot, airspeed flying)
			double ClosingMS = 0.0;      // + toward the watcher
			bool bAirborne = false;
			bool bSwimming = false;
			bool bCrouched = false;      // the crouch (C) on foot
			bool bBurst = false;         // flat out
			bool bTurbo = false;
			bool bHoverLow = false;      // slow and low: the downwash
			double SinceSparkS = 1e9;    // seconds since his last spark
			double SinceLandS = 1e9;     // seconds since he touched down
			double LandSinkMS = 0.0;     // how hard he touched down (m/s down)
		};

		/** A kind of watcher at loudness 1 (Species.json "alertM"/"fleeM"; the islanders' table). */
		struct Observer
		{
			double AlertM = 120.0;
			double FleeM = 50.0;
			double SettleS = 25.0;       // how long a bolted watcher stays off before it settles back
		};

		enum class Level : uint8_t { Calm, Alert, Flee };
		const char* LevelName(Level L);  // "calm", "alert", "flee"

		/** His loudness for this frame (see the header comment). */
		double Loudness(const Stimulus& S);
		/** The level the rule gives right now (no memory). OutThreat01 optional. */
		Level Classify(const Observer& O, const Stimulus& S, double* OutThreat01 = nullptr);
		/** The distance at which this stimulus starts to alert / bolt the watcher. */
		inline double AlertReachM(const Observer& O, const Stimulus& S) { return O.AlertM * Loudness(S); }
		inline double FleeReachM(const Observer& O, const Stimulus& S) { return O.FleeM * Loudness(S); }

		/** One watcher's memory: hysteresis on top of Classify. Stable at any Dt. */
		class Watcher
		{
		public:
			/** Returns the level after this frame. bJustFled is true on the frame it bolts. */
			Level Tick(const Observer& O, const Stimulus& S, double Dt);
			Level Get() const { return Lvl; }
			double GetThreat01() const { return Threat; }
			bool JustFled() const { return bJustFled; }
			/** Seconds since it bolted (0 while not fled). */
			double FledForS() const { return Lvl == Level::Flee ? FleeT : 0.0; }
			void Reset() { Lvl = Level::Calm; AlertHoldS = 0.0; FleeT = 0.0; Threat = 0.0; bJustFled = false; }
			/** Something else bolted it (a neighbour's alarm, the colony's wave). */
			void ForceFlee();

		private:
			Level Lvl = Level::Calm;
			double AlertHoldS = 0.0;
			double FleeT = 0.0;
			double Threat = 0.0;
			bool bJustFled = false;
		};

		/** The islanders' watcher (STORY_BIBLE Ch II: Mór at her cairn; perch-and-listen on roofs). */
		Observer Islander();
	}
}
