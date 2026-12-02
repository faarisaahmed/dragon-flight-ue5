#pragma once

// UE-free (see DragonCoreTypes.h). The ground verbs of M4b (ROADMAP M4 "crouch and stalk, climb (scramble), grab and
// carry (a creel prototype with passenger comfort), shake spray, wet wing-drag marks on sand (an evidence decal the
// Tíund can read later)"; SYS_OpenWorld §4.3, §4.5, §7.1; STORY_BIBLE §3.3-§3.5, Ch I beat 3). The pawn and
// UDragonGrabComponent are the thin UE side. Docs/Design/IMPL_M4.md §11.5; Tests/Core/test_animal.cpp ("climb",
// "carry", "shake", "evidence").

#include "Core/DragonCoreTypes.h"
#include <cstdint>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Climb
	{
		// SYS_OpenWorld §7.1: walking into rock steeper than 0.75 (37 deg) and no steeper than 1.6 (58 deg) for 0.3 s
		// at a walk (> 1 m/s wanted) starts a scramble; 2 m/s up, 3 across; Wind -4/s; off at the top (< 0.6), with
		// Space (a leap, wings open), or when the Wind is spent (he slides back down to where he started at 4 m/s).
		constexpr double EnterMin = 0.75, EnterMax = 1.6, ExitBelow = 0.6;
		constexpr double EnterHoldS = 0.3, EnterMinWishMS = 1.0;
		constexpr double UpMS = 2.0, AcrossMS = 3.0, SlideMS = 4.0, WindPerS = 4.0;

		/** Slope (rise over run) the scramble can take: EnterMin .. EnterMax. */
		inline bool IsClimbable(double Slope) { return Slope >= EnterMin && Slope <= EnterMax; }
		/** The scramble's speed along the slope for a wish (Up 0..1 along the fall line, Across -1..1). */
		double SpeedFor(double Up, double Across);
	}

	namespace Carry
	{
		/** SYS_OpenWorld §4.5: what a load does to his flight. */
		struct Limits
		{
			bool bCanLift = true;
			bool bNoBurst = false;
			double ClimbScale = 1.0;
			double WindPerS = 0.0;       // extra Wind drain while flying with it
		};
		Limits LimitsFor(double MassKg);

		/** The creel prototype: a willow creel (14 kg) with one islander in it (~62 kg). */
		constexpr double CreelKg = 14.0;
		constexpr double PassengerKg = 62.0;

		/** One frame of carrying someone (degrees, m/s, g). */
		struct ComfortFrame
		{
			double Dt = 0.0;
			double RollDeg = 0.0;        // his bank
			double RollRateDps = 0.0;
			double TurnRateDps = 0.0;    // heading change
			double ClimbMS = 0.0;        // + up
			double VertAccelG = 1.0;     // felt g (1 in level flight)
			bool bBurst = false;
			bool bHardLanding = false;   // this frame: set down harder than 4 m/s
		};

		/**
		 * STORY_BIBLE §3.5 "Passenger comfort (only when carrying a person): rolls, hard climbs, sharp turns, rough
		 * landings drain it; steady flight restores it; zero: the passenger panics." 0..100; drains (per second):
		 *   bank past 25 deg: (|roll| - 25) x 0.8;  roll rate past 45 deg/s: (rate - 45) x 0.12;
		 *   turn past 20 deg/s: (turn - 20) x 0.25;  climb past 5 m/s: (climb - 5) x 2.5;  sink past 9 m/s: (sink - 9) x 2;
		 *   felt g past 1.4: (g - 1.4) x 40;  flat out: 5;  a hard landing: 25 at once.
		 * Steady flight (nothing draining) gives back 3/s. Zero latches Panic until he sets the creel down.
		 */
		class Comfort
		{
		public:
			void Reset() { Value = 100.0; bPanic = false; Worst = 100.0; }
			void Tick(const ComfortFrame& F);
			double Get() const { return Value; }
			double GetWorst() const { return Worst; }
			bool IsPanicking() const { return bPanic; }
			/** What drained it most this frame ("roll", "turn", "climb", "sink", "g", "burst", "landing", "" none). */
			const char* LastCause() const { return Cause; }
		private:
			double Value = 100.0;
			double Worst = 100.0;
			bool bPanic = false;
			const char* Cause = "";
		};
	}

	namespace Shake
	{
		// STORY_BIBLE §3.3: "he shakes out spray from head to tail like a seal leaving the water". A shake sheds
		// ShedShare of the Wet he carries (at least MinShed), takes ShakeS, and cannot repeat for CooldownS.
		constexpr double ShedShare = 0.35, MinShed = 0.08, ShakeS = 1.1, CooldownS = 4.0;
		/** The needs' Wet after one shake from Wet01. */
		double After(double Wet01);
		/** A shake is worth doing (automatic when he climbs out of the water onto his feet): Wet above this. */
		constexpr double AutoAboveWet = 0.3;
	}

	namespace Evidence
	{
		/**
		 * Wet wing-drag marks (STORY_BIBLE Ch I beat 3: "When he lifts off he leaves wet wing-drag marks on the sand,
		 * wingtip to wingtip. Next day, the Tithe's measuring crew reads his span from them"). Laid when he takes off
		 * from sand (the warm-shore test) with wings wetter than 0.3 after a sprawl. M6's Tíund reads the list.
		 */
		struct DragMark
		{
			Vec3 PosM;                   // the middle of the marks (his feet at take-off)
			double YawDeg = 0.0;         // his heading: the marks run across it, tip to tip
			double SpanM = 0.0;          // tip to tip as laid (the sprawl's spread x his span)
			double Wet01 = 0.0;
			int64_t Day = 0;
			double Hours = 0.0;
		};

		constexpr double MinWet = 0.3;
		constexpr size_t Capacity = 16;

		/** A small ring of the latest marks (oldest dropped first). */
		class Log
		{
		public:
			void Add(const DragMark& M);
			const std::vector<DragMark>& All() const { return Marks; }
			void Clear() { Marks.clear(); }
		private:
			std::vector<DragMark> Marks;
		};

		/** The span the marks show: full span sprawled (wings out), less when he only half spread them. */
		inline double SpanFromSprawl(double SpanM, double Sprawl01) { return SpanM * (0.55 + 0.45 * Clamp(Sprawl01, 0.0, 1.0)); }
	}
}
