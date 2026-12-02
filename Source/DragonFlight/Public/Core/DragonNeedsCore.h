#pragma once

// UE-free (see DragonCoreTypes.h). Gestr as an animal (ROADMAP M4, C5, C6; SYS_OpenWorld §3; STORY_BIBLE §3.5):
// the four needs the flight model, the rig and the HUD read, and their "Needs" save blob.
// UDragonNeedsComponent (DragonNeedsComponent.h) is the thin UE wrapper; Tests/Core/test_needs.cpp covers
// every rule below. Docs/Design/IMPL_M4.md §2 is the spec.
//
//   Fed 0..100      drains with time (x1.5 flat out, x2 turbo, x0.6 lying down); a herring is +6.
//                   Sated > 70 (Wind regen +15 %), Hungry < 35 (Wind regen -20 %), Starving < 15
//                   (no turbo, burst capped at 70 %, chill gathers x1.5). Never lethal.
//   Wind 0..100     seconds-scale flight stamina (the HUD's stamina arc): burst -9/s, turbo -24/s
//                   (not started below 30), hover -3.5/s, zoom -6/s, a barrel roll -12 once; level cruise
//                   +8/s, glide or descent +14/s, soaring in lift +22/s, standing +25/s. Empty: burst
//                   refused until a quarter is back (the latch). The tuning halves every drain on Gentle.
//   Wet 0..1        wings soaked by the sea (to 1), rain (to 0.5 .. 0.8); dries in the air, faster in sun,
//                   much faster sprawled wings-out on warm sand, by a lit cairn or over a vent. Wet wings
//                   are heavier: a gentle sink and less climb.
//   Weariness 0..100  missed sleep (hours awake past a threshold) plus chill (cold, worse wet). C6: no input
//                   lag, ever: it shows as slower wingbeats and a light vignette.
//
// Tuning (SYS_OpenWorld D3; ROADMAP Q11): Off pins Fed at 80 and Weariness at 0 (Wind and Wet still work),
// Gentle (the default) halves the drains, Natural is the full table. -NoNeeds (the UE side) turns every
// effect off: the flight model then runs its pre-M4 instructions (the parity golden).

#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include <cstdint>
#include <string>

namespace DragonCore
{
	namespace Needs
	{
		enum class Tuning : uint8_t { Off, Gentle, Natural };
		const char* TuningName(Tuning T);                    // "off", "gentle", "natural"
		bool TuningFromName(const std::string& Name, Tuning& Out);

		// Thresholds and food values the UI, the forage code and the tests share.
		constexpr double SatedFed = 70.0;
		constexpr double HungryFed = 35.0;
		constexpr double StarvingFed = 15.0;
		constexpr double HerringFed = 6.0;                   // one herring per plunge ("[Forage] catch=herring fed=+6")
		constexpr double TurboStartWind = 30.0;
		constexpr double SpentUntilWind = 25.0;              // the latch: burst refused from empty until this is back
		constexpr double LiftSoarMS = 0.5;                   // lift above this counts as soaring (+22/s Wind)
		constexpr double CruiseMaxMS = 70.0;                 // level flight up to this is "cruise" (+8/s Wind)

		/** What happened to him this frame (filled by UDragonNeedsComponent from the pawn). Game seconds. */
		struct Frame
		{
			double Dt = 0.0;
			double GameHours = 0.0;      // sky hours that passed this frame (0 while the clock is held)
			// how he moved
			bool bAirborne = false;      // flying or flying in to land
			bool bBurst = false;
			bool bTurbo = false;
			bool bHover = false;         // airborne and slower than 3 m/s
			bool bZoom = false;          // the zoom climb
			bool bDescending = false;    // gliding down (ClimbVel < -2) or a dive
			bool bCruising = false;      // level flight at <= 70 m/s
			bool bGrounded = false;      // on his feet (not swimming)
			bool bSwimming = false;
			bool bResting = false;       // lying down spent, or asleep (M4b's lair rest)
			bool bCaptive = false;       // caged: nothing drains, nothing heals but the wind
			double LiftMS = 0.0;         // the updraft at him (Lift::Sample::TotalMS)
			// where he is
			double Soak01 = 0.0;         // in the water this frame: wet to at least this
			double Rain01 = 0.0;         // ADragonSky weather Rain
			double Sun01 = 0.0;          // warm sun on him (day, not overcast)
			double Cold01 = 0.0;         // climate, altitude over the snow line, night
			double SandWarm01 = 0.0;     // lying on warm sand (shore, sun)
			double CairnHeat01 = 0.0;    // by a lit cairn's fire
			double VentHeat01 = 0.0;     // by or low over a vent
			bool bSprawled = false;      // wings spread out to dry
			// M4b
			bool bClimbing = false;      // scrambling up a slope: Wind -4/s (DragonGroundCore.h Climb::WindPerS)
			double LoadWindPerS = 0.0;   // carrying a heavy load in flight (Carry::Limits::WindPerS)
		};

		/** What the flight model, the rig and the camera read. A neutral Mods changes nothing anywhere. */
		struct Mods
		{
			double UpdraftMS = 0.0;      // lift minus the wet sink (m/s, + up)
			double BurstCap01 = 1.0;     // 0: no burst; < 1: the burst's top speed is cut (DragonNeedsInput.h)
			double TurboCap01 = 1.0;     // 0: no turbo
			double ClimbScale01 = 1.0;   // wet wings climb less
			double BeatRate = 1.0;       // wingbeat frequency (C6)
			double Vignette01 = 0.0;     // C6: a light vignette (0..0.6)

			/** True when the flight model would run its pre-M4 instructions (BeatRate/Vignette are not flight). */
			bool IsFlightNeutral() const { return UpdraftMS == 0.0 && BurstCap01 >= 1.0 && TurboCap01 >= 1.0 && ClimbScale01 >= 1.0; }
		};

		/** The Needs blob, version 1: {"fed","wind","wet","awakeH","chill","spent","tuning"}. Missing members keep defaults. */
		struct State
		{
			double Fed = 80.0;
			double Wind = 100.0;
			double Wet = 0.0;
			double AwakeH = 6.0;         // game hours since he last slept
			double Chill = 0.0;          // the cold part of Weariness
			bool bWindSpent = false;

			Json ToJson(Tuning T) const;
			/** Reads a version-1 blob ({} = a fresh dragon). OutTuning is set only when the blob names one. */
			static bool FromJson(const Json& J, State& Out, Tuning* OutTuning = nullptr, std::string* OutError = nullptr);
			bool operator==(const State& O) const;
			bool operator!=(const State& O) const { return !(*this == O); }
		};

		class Model
		{
		public:
			explicit Model(Tuning T = Tuning::Gentle) : Tune(T) {}

			void SetTuning(Tuning T) { Tune = T; }
			Tuning GetTuning() const { return Tune; }

			/** One frame. Stable at any Dt (the offscreen game runs at ~3 fps): every rate is integrated with clamps. */
			void Tick(const Frame& F);

			/** Food swallowed: returns the Fed actually added (capped at 100). */
			double Eat(double FedValue);
			/** In the water: wet to at least this. */
			void Soak(double Wet01);
			/** M4b: a shake sheds spray: Wet drops to at most this (DragonGroundCore.h Shake::After). */
			void Shed(double ToWet01);
			/** A barrel roll started: -12 Wind once (Gentle -6). */
			void OnRollStarted();
			/** He slept Hours (a collapse's 2 h; M4b's lair rest): each hour asleep pays off 3 awake, chill goes. */
			void OnSlept(double Hours);

			double GetWeariness() const;
			double GetSleepWeariness() const;
			bool IsSated() const { return S.Fed > SatedFed; }
			bool IsHungry() const { return S.Fed < HungryFed; }
			bool IsStarving() const { return S.Fed < StarvingFed; }
			double GetWindMax() const;

			/** The frame's effects, with this frame's lift (m/s) folded into the updraft. */
			Mods GetMods(double LiftMS) const;

			const State& Get() const { return S; }
			State& Edit() { return S; }

		private:
			double DrainScale() const { return Tune == Tuning::Natural ? 1.0 : 0.5; }
			State S;
			Tuning Tune = Tuning::Gentle;
			bool bTurboHeld = false;
		};
	}
}
