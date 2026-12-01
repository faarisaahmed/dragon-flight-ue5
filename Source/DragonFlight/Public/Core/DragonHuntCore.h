#pragma once

// UE-free (see DragonCoreTypes.h). The hunt's shared vocabulary: roles, states, acts, gear,
// restraints, stages, horn calls, difficulty, and a tiny deterministic random source. The UE side
// uses these enums directly through aliases in DragonHuntTypes.h (EHuntRole = DragonCore::Hunt::Role,
// ...), so there is exactly one list of each and the Core tests and the game can never disagree.
//
// Spec: Docs/Design/IMPL_M2.md §2; SYS_Hunters.md §2, §3, §5; ROADMAP C4, C9, C10, C14.
// Player-facing words live in Content/UI/Strings/UI/hunt.csv; the names below are code names only
// (the UI never says "net-thrower", it says what STORY_BIBLE §6 says).

#include "Core/DragonCoreTypes.h"
#include <cstdint>

namespace DragonCore
{
	namespace Hunt
	{
		/** Who a person is in the net-lag (ROADMAP M2: lag-leader, 2 net-throwers, 2 throw-net men, a horn-man, a watch; + crew). */
		enum class Role : uint8_t
		{
			LagLeader,      // commands; mail shirt; measuring cord; counts as a thrower of last resort (throw-net)
			NetThrower,     // hand fleyg-net on a forked pole (the bola slot, C4): 55 m, dragon < 60 m/s, 0.8 s wind-up
			ThrowNetter,    // weighted throw-net: 14 m cast, grounded or hovering AGL < 6 m
			HornMan,        // cow-horn: the calls (Sighted, Converge, Down, Away, Rise)
			Watch,          // stands a post; +20 % sight on a raised post; never leaves it (> 2.2 m above ground)
			Crew,           // hood-man: hauls, tends fires, carries; the cart's haulers come from here first
			Count
		};

		/** The brain's state (SYS_Hunters §5.1; web hunters.js "calm/suspicious/investigate/search/alert"). */
		enum class State : uint8_t
		{
			Calm,
			Suspicious,     // stopped, turned to the POI ("?")
			Investigate,    // walking (x1.2) to where it WAS, at most 25 s
			Search,         // poking about 4-7 s, then gives up
			Alert,          // has him: joins the encounter
			Knocked,        // flat on his back 45-75 s, visibly breathing (STORY_BIBLE §2.1); then GetUp
			GettingUp,      // 2.2 s groggy get-up, then Search with awareness 0.5 (web)
			Staggered,      // 1.5-3 s on his feet, reeling (spark within 25 m, huff within 60 m)
			Fleeing,        // morale < 0: runs 40-80 m away, then Regroup
			Regroup,        // walks back toward the lag-leader / camp centre
			Duty,           // captivity duties (hauling the cart, escorting, guarding the cage)
			Sprawled,       // thrown off his feet (the last struggle's throw-off): 4-8 s down, then GettingUp.
			                // Not a knock-down (C9's 45-75 s is the spark's); counts as down while it lasts.
			Count
		};

		/**
		 * What a person is doing, which drives the pose (DragonPersonAnim) and the attention multiplier.
		 * The first twelve are the web game's ATTN table, same values.
		 */
		enum class Act : uint8_t
		{
			Sleep, Eat, Sit, Chat, Work, Tend, Stoop, Haul, Walk, Patrol, Guard, Roused,
			Run,            // sprinting to a slot / fleeing
			WindUp,         // hand fleyg-net: 0.8 s swing round the head (the tell; audible 120 m)
			Throw,          // the release (0.35 s follow-through)
			Cast,           // throw-net: 0.5 s spread-and-cast
			HornBlow,       // horn to the mouth for the call's length
			Point,          // arm out at the dragon, shouting
			Brace,          // on a rope or at the cage, leaning back
			CartHaul,       // pulling the cart's drag-rope (2-beat chant)
			Lying,          // knocked down: on his back, breathing
			GetUp,          // groggy get-up
			Stagger,
			Cower,
			Count
		};

		/** web ATTN (hunters.js:104) plus the M2 acts. Sleep 0 ... guard/roused 1. */
		double AttentionFor(Act A);
		const char* RoleName(Role R);
		const char* StateName(State S);
		const char* ActName(Act A);

		/** Gear that flies (ROADMAP C4: no bolas, no darts, no ballistae). */
		enum class Gear : uint8_t
		{
			HandNet,        // fleyg-net flung from the forked pole: blooms 0.3 s after release to a 6 m spread
			ThrowNet,       // weighted throw-net: 9 m spread, short flat cast
			Count
		};

		/** What holds him (SYS_Hunters §6.1, re-slotted by C4 and C12). */
		enum class RestraintKind : uint8_t
		{
			HandNet,        // drapes and clings to a wing
			ThrowNet,       // over body and both wings, grounded: no take-off at all
			Hobble,         // captivity: hide strap round the wing-roots (C12)
			Jesses,         // captivity: leg straps
			Hood,           // captivity: tarred sail-leather hood (no spark, no sight)
			Count
		};

		enum class Attach : uint8_t
		{
			WingL,
			WingR,
			Body,           // body and both wings (half to each wing, full to the legs)
			Legs,
			Head,
			Count
		};

		/** Encounter director stages (SYS_Hunters §5.2; Herd is H3, reserved). */
		enum class Stage : uint8_t
		{
			None,
			Shadow,         // high (AGL > 150) or fast (> 90 m/s): nobody throws, horn "Sighted"
			Pin,            // AGL < 40 and speed < 60 within reach: net-throwers on a 40-80 m ring
			Close,          // grounded (any Bind) or Bind >= 40 airborne: throw-netters close to 14 m
			Bind,           // Bind >= 70: everyone not throwing keeps 20-40 m, horn "Down"
			Secure,         // capture conditions held: the last struggle, then captivity
			Fallback,       // morale collapse, or > 1.5 km and unseen 14 s: horn "Away"
			Herd,           // reserved (H3: the drive)
			Count
		};
		const char* StageName(Stage S);

		/** Horn calls (SYS_Hunters §3.7). The synthesised lur patterns live in DragonHuntSfx. */
		enum class HornCall : uint8_t
		{
			Sighted,        // one long (2.5 s)
			Converge,       // two short
			Down,           // three short
			Away,           // long-short-long
			Rise,           // rising glide (beacons: H2)
			Count
		};
		const char* HornName(HornCall C);

		/** Noise kinds (SYS_Hunters §3.6). Radii are the caller's (Perception::Noise* constants). */
		enum class NoiseKind : uint8_t
		{
			Wingbeat, Burst, Turbo, Gait, Splash, SparkShot, SparkImpact, Huff, TailSweep, Horn, Knockdown, Structure, Snuffed,
			Count
		};

		/** The dragon's non-lethal verbs that act on people and things (ROADMAP C32). */
		enum class Verb : uint8_t
		{
			Downwash,       // hover AGL < 18 m: knock within 14 m, stagger within 30 m, snuff lights
			TailSweep,      // grounded, 6 m arc behind him: knock down, tip braziers, scatter piles
			Huff,           // fear radius 60 m (stagger + morale -0.6), noise 1,800 m
			LowPass,        // burst at AGL < 12 m: knock within 18 m of the flight line
			Count
		};

		/** ROADMAP C9 knock-down window (STORY_BIBLE §2.1: 45-75 s with visible breathing). */
		constexpr double KnockMinS = 45.0;
		constexpr double KnockMaxS = 75.0;
		constexpr double StaggerMinS = 1.5;
		constexpr double StaggerMaxS = 3.0;
		constexpr double GetUpS = 2.2;
		constexpr double SprawlMinS = 2.5;   // flat this long (plus the 2.2 s get-up: 4.7-7.7 s off his feet)
		constexpr double SprawlMaxS = 5.5;

		/** Difficulty (the UI's EDragonDifficulty order: Gentle, Watchful, Relentless, Custom). */
		enum class Difficulty : uint8_t { Gentle, Watchful, Relentless, Custom, Count };

		/** SYS_Hunters §12, Watchful = "Standard". */
		struct Tuning
		{
			double ReachMul = 1.0;          // perception reach
			double Rate = 1.35;             // awareness RATE
			double Stagger = 0.55;          // seconds between throws (encounter-wide)
			int MaxInFlight = 2;            // projectiles in the air at him at once
			double BindMul = 1.0;           // Bind gained per hit
			double MercyS = 2.0;            // no new throws after any restraint is shed
			double AimMul = 1.0;            // thrower accuracy multiplier
			double PursuitMul = 1.0;        // movement speed of an alerted lag
			// Cadence (playtest round 1): the difficulty curve lives in how OFTEN they throw, not in how
			// much a net holds, so a Gentle lag still finishes a capture instead of standing round a
			// dragon stuck at Bind 76 with its nets spent.
			double OwnCooldownS = 3.0;      // one man's throws at least this far apart
			double GroundChainLockS = 5.0;  // no throw while the newest restraint is younger than this, grounded (air: 1 s):
			                                // THE pace of a ground capture (a passive one, from "Sighted": Gentle ~50 s,
			                                // Watchful ~30 s, Relentless ~15 s)
			double CastWindUpS = 1.0;       // the throw-net's spread-and-cast (its tell; the hand net's is 0.8 s)
			// Playtest round 2: the first net waits for the horn calls to end (the lag is still forming up)
			// and then this long, so the difficulty is felt from the first throw, not only from the third.
			double FirstNetDelayS = 1.0;
			// The last struggle's Auto mode (accessibility): each heave's chance by itself. 2 of 3 throws
			// them off: Gentle 0.8 -> 90 %, Watchful 0.6 -> 65 %, Relentless 0.45 -> 43 %.
			double StruggleAutoChance = 0.6;
		};
		/**
		 *            Reach / Rate / Stagger / InFlight / BindMul / Mercy / Aim / Pursuit / OwnCool / GroundLock / Cast / FirstNet / Auto
		 * Gentle     0.75 / 1.0  / 1.2  / 1 / 1.0  / 3.0 / 0.7  / 0.9 / 5.0 / 10.0 / 1.4 / 2.0 / 0.8
		 * Watchful   1.0  / 1.35 / 0.55 / 2 / 1.0  / 2.0 / 1.0  / 1.0 / 3.0 / 5.0  / 1.0 / 1.0 / 0.6
		 * Relentless 1.2  / 1.7  / 0.4  / 3 / 1.25 / 1.2 / 1.15 / 1.1 / 2.2 / 1.5  / 1.0 / 0.0 / 0.45
		 * Custom: Watchful scaled by the four 0.5-1.5 sliders (HuntSight -> ReachMul, HuntAim -> AimMul,
		 * HuntGrip -> BindMul, HuntPursuit -> PursuitMul and Rate).
		 */
		Tuning TuningFor(Difficulty D, double Sight = 1.0, double Aim = 1.0, double Grip = 1.0, double Pursuit = 1.0);

		/** Deterministic LCG (same constants as ADragonFX::Rand), so tests and AutoShot staging repeat. */
		struct Rng
		{
			uint32_t S = 12345u;
			Rng() = default;
			explicit Rng(uint32_t Seed) : S(Seed * 2654435761u + 1u) {}
			double U() { S = S * 1664525u + 1013904223u; return ((S >> 8) & 0xFFFFu) / 65535.0; }   // 0..1
			double Range(double A, double B) { return A + (B - A) * U(); }
		};

		inline double Smoothstep(double X, double A, double B)
		{
			const double T = Clamp((X - A) / (B - A), 0.0, 1.0);
			return T * T * (3.0 - 2.0 * T);
		}
		/** Wrap to (-pi, pi]. */
		inline double WrapAngle(double A)
		{
			while (A > Pi) A -= 2.0 * Pi;
			while (A <= -Pi) A += 2.0 * Pi;
			return A;
		}
		/** UE yaw in radians of a horizontal direction (0 = +X, +pi/2 = +Y), matching FRotator yaw. */
		inline double YawOf(const Vec3& D) { return std::atan2(D.Y, D.X); }
		inline Vec3 DirOfYaw(double YawRad) { return Vec3(std::cos(YawRad), std::sin(YawRad), 0.0); }
		inline double Dot(const Vec3& A, const Vec3& B) { return A.X * B.X + A.Y * B.Y + A.Z * B.Z; }
		inline Vec3 Normalised(const Vec3& V) { const double L = V.Length(); return L > 1e-12 ? V * (1.0 / L) : Vec3(); }
	}
}
