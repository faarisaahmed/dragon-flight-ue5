#pragma once

// UE-free (see DragonCoreTypes.h). The flight HUD's decisions that are pure arithmetic, so they can
// be unit-tested on the dev Mac (Tests/Core/test_hud_core.cpp) and the UE side only draws:
//
//  - Machine: SYS_UI §5.2 "minimal diegetic" context fade. Which context is active (highest wins),
//    each element's presence target, and the eased alpha (fast in, slow out, after a hold).
//  - Manoeuvre: SYS_UI §5.2's "manoeuvring" detector (speed change > 15 % in 1 s, low AGL, knife
//    edge or roll, stamina use, mode change), with its 6 s hold.
//  - Readout: numerals that never jitter: updated at most 10 times a second, eased at 12/s.
//  - EdgePin / CompassOffset: marker geometry (SYS_UI §5.3, §5.5).

#include <cstdint>
#include <string>

namespace DragonCore
{
	namespace Hud
	{
		/** The HUD's elements that fade by context. Same order as EHudElement (UI/DragonUITypes.h). */
		enum class Element : uint8_t
		{
			Compass,        // ribbon + heading
			Region,         // island name, top left
			Clock,          // clock and weather, top right
			Objective,      // the three-line tracker
			Instruments,    // speed, altitude, spark diamonds, mode
			Condition,      // vigour, bind, injuries (bottom right)
			Prompts,        // the pill
			Toasts,
			Subtitles,
			Reticle,
			Stamina,
			Markers,        // projected world markers
			Count
		};
		constexpr int NumElements = static_cast<int>(Element::Count);

		/** EDragonHudMode. */
		enum class Mode : uint8_t
		{
			Contextual,
			Full,
			Minimal,
			Off
		};

		/** Per-element setting (SYS_UI §4.2 HUD rows). */
		enum class Rule : uint8_t
		{
			Auto,
			Always,
			Never
		};

		/** SYS_UI §5.2, highest first. "Bound" and "Hunted" have no producer before M2 (always false in M1C). */
		enum class Context : uint8_t
		{
			Cutscene,
			Bound,
			Hunted,
			NearPeople,
			Aiming,
			Manoeuvring,
			Grounded,
			Objective,
			Calm,
			Count
		};

		/** What the machine needs each frame (the UE side fills it from FUiHudFrame). */
		struct Inputs
		{
			bool bCutscene = false;         // a scene plays (or dialogue focus)
			bool bBound = false;            // M2
			bool bHunted = false;           // M2
			bool bNearPeople = false;       // M2 (< 600 m of a hunter or settlement)
			bool bAiming = false;
			bool bManoeuvring = false;      // Manoeuvre::IsActive()
			bool bGrounded = false;
			bool bObjectiveChanged = false; // the objective's Serial changed this frame
			bool bNearObjective = false;    // within 1 km of the objective target
			bool bHasObjective = false;
			bool bGlance = false;           // Glance was pressed this frame (shows everything for GlanceSeconds)
			bool bConditionNominal = true;  // vigour > 99 %, bind 0, no injuries: the cluster is not drawn at all
			bool bSparkLow = false;         // fewer than 6 charges or recharging: instruments always drawn
			bool bStaminaUsed = false;      // stamina < 100 %
		};

		/** Starting values from SYS_UI; Content/UI/Tune.json overrides them (Hud.* keys). */
		struct Tuning
		{
			double FadeInS = 0.18;          // HudIn
			double FadeOutS = 0.9;          // HudOut
			double HoldS = 0.6;             // a target that drops waits this long before fading
			double CalmAfterS = 6.0;        // none of the louder contexts for this long = Calm
			double CompassCalmAlpha = 0.35; // compass in calm cruise ...
			double CompassCalmOffS = 20.0;  // ... fading to 0 after this long calm
			double ObjectiveHideS = 30.0;   // calm this long hides the objective entirely
			double ObjectiveFullS = 8.0;    // full tracker for this long after a change
			double GlanceS = 4.0;
			double FullModeFloor = 0.85;    // Full mode: every target at least this
		};

		/**
		 * The context machine. Tick once per frame with real time (the HUD animates while paused);
		 * read Alpha() in paint. Mode and per-element Rules reshape the table as SYS_UI §5.2 says:
		 * Full raises every target to FullModeFloor; Minimal caps compass/objective/instruments at
		 * their context value with calm = 0; Off leaves only Prompts, Subtitles (and in M2 the struggle
		 * and threat ring). Rule Always forces 1, Never forces 0, Auto follows the table.
		 */
		class Machine
		{
		public:
			void Reset();
			void SetTuning(const Tuning& InTuning) { Tune = InTuning; }
			const Tuning& GetTuning() const { return Tune; }

			/** Rules: NumElements entries (nullptr = all Auto). */
			void Tick(double Dt, const Inputs& In, Mode M, const Rule* Rules);

			/** Eased presence 0..1. */
			double Alpha(Element E) const { return Alphas[static_cast<int>(E)]; }
			/** This frame's target 0..1 (before easing). */
			double Target(Element E) const { return Targets[static_cast<int>(E)]; }
			Context Active() const { return ActiveContext; }
			/** The objective tracker: true = only the line (collapsed), false = all three lines. */
			bool IsObjectiveCollapsed() const { return bObjectiveCollapsed; }
			double CalmSeconds() const { return CalmS; }
			double SinceObjectiveChange() const { return SinceObjectiveS; }

		private:
			void ComputeTargets(const Inputs& In, Mode M, const Rule* Rules);

			Tuning Tune;
			double Alphas[NumElements] = {};
			double Targets[NumElements] = {};
			double HoldLeft[NumElements] = {};
			Context ActiveContext = Context::Calm;
			double CalmS = 0.0;              // seconds with no louder context
			double SinceObjectiveS = 1e9;    // seconds since the objective changed
			double GlanceLeftS = 0.0;
			bool bObjectiveCollapsed = true;
		};

		/** SYS_UI §5.2's "manoeuvring": any trigger starts (or restarts) a HoldS window. */
		class Manoeuvre
		{
		public:
			double SpeedFrac = 0.15;         // |speed change| over the last 1 s above this fraction
			double LowAglM = 60.0;
			double HoldS = 6.0;

			void Reset();
			/** Speed m/s, AGL m; bKnifeOrRoll / bStaminaUse / bModeChanged are this frame's events or states. */
			void Tick(double Dt, double SpeedMS, double AglM, bool bGrounded, bool bKnifeOrRoll, bool bStaminaUse, bool bModeChanged);
			bool IsActive() const { return LeftS > 0.0; }

		private:
			static constexpr int Ring = 32;  // speed samples over the last second
			double Samples[Ring] = {};
			double SampleAge[Ring] = {};
			int Head = 0;
			int Count = 0;
			double LeftS = 0.0;
		};

		/**
		 * A numeral that never jitters (SYS_UI §1.4): the target is sampled at most MaxHz times a
		 * second and the shown value eases toward it at Rate per second (exponential), then rounds.
		 */
		struct Readout
		{
			double Shown = 0.0;
			double Target = 0.0;
			double SinceSample = 1e9;
			bool bPrimed = false;

			void Tick(double Dt, double Value, double MaxHz = 10.0, double Rate = 12.0);
			/** Snaps to Value (after a teleport or on first show). */
			void Snap(double Value);
			long long Rounded() const;
		};

		/** Signed offset of a bearing from the heading, degrees in [-180, 180). */
		double CompassOffset(double BearingDeg, double HeadingDeg);

		/**
		 * SYS_UI §5.5's off-screen rule: a point outside the safe box (or behind the camera) is pinned
		 * to the box edge along the ray from the screen centre. In: the projected point (Sx, Sy) in
		 * local pixels (meaningless when bBehind: then the direction is mirrored), view W x H, insets.
		 * Out: the pinned point and the chevron angle (radians, 0 = pointing right, +pi/2 = down).
		 * Returns true when the point was pinned (off-screen), false when it lies inside the box.
		 */
		bool EdgePin(double Sx, double Sy, bool bBehind, double W, double H, double SideInset, double TopBottomInset,
			double& OutX, double& OutY, double& OutAngle);
	}
}
