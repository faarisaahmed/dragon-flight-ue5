#pragma once

// UE-free (see DragonCoreTypes.h). The rules that make the hunt fair and readable: the person's
// mind (the web game's calm -> suspicious -> investigate -> search -> alert machine), morale, the
// encounter stages, the throw scheduler (cap, stagger, no chain-lock, mercy window), ring slots and
// the lead-aim. UDragonHuntEncounter and DragonHuntBrain.cpp are thin wrappers over these;
// Tests/Core/test_director_rules.cpp proves every fair-play rule.
//
// Spec: Docs/Design/IMPL_M2.md §5; SYS_Hunters §5.1, §5.2, §12; web hunters.js update().

#include "Core/DragonHuntCore.h"
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Brain
		{
			constexpr double SuspiciousLostS = 1.8;     // lost him this long while suspicious -> investigate
			constexpr double SuspiciousGiveUpS = 4.5;   // immobile: back to calm (aware capped at 0.15)
			constexpr double InvestigateMaxS = 25.0;    // [INVESTIGATE_MAX]
			constexpr double SearchMinS = 4.0;          // [SEARCH_TIME]
			constexpr double SearchMaxS = 7.0;
			constexpr double PoiArriveM = 4.0;
			constexpr double ShoutM = 150.0;            // [SHOUT] an alert man brings the others within this
			constexpr double WakeM = 170.0;             // [WAKE_RANGE]
			constexpr double ShoutAware = 0.75;
			constexpr double TurnCalm = 3.0;            // rad/s (web: calm 3, suspicious 2.2, alert 8)
			constexpr double TurnSuspicious = 2.2;
			constexpr double TurnAlert = 8.0;

			/** One person's mind. The UE record (FHuntPerson) embeds one. */
			struct Mind
			{
				State St = State::Calm;
				double Aware = 0.0;
				double StateT = 0.0;
				double LostT = 99.0;
				bool bHasPoi = false;
				Vec3 Poi;
				double SearchFor = 5.0;
				double SearchYaw = 0.0;
				bool bArrived = false;          // investigate reached the POI (set by movement)
				double KnockLeft = 0.0;         // Knocked: seconds left on the ground
				double KnockTotal = 0.0;
				double StaggerLeft = 0.0;
				double GetUpLeft = 0.0;
				double Morale = 0.6;
			};

			enum class Event : uint8_t { None, BecameSuspicious, BecameAlert, LostHim, GaveUp, GotUp };

			/**
			 * One step (web update(), "what he makes of it"), for a person who is not Knocked/GettingUp/
			 * Staggered/Fleeing/Duty (those are timers the caller runs with StepTimers):
			 *   if Aware >= 1 and bSees: Alert
			 *   Alert and Aware < 1: -> Investigate if bMobile else Suspicious (StateT 0)
			 *   Calm and Aware >= 0.3: Suspicious (POI = DragonPos if none)
			 *   Suspicious: Aware < 0.1 and StateT > 1 -> Calm; !bSees and StateT > 1.8 -> Investigate if
			 *     bMobile and |Self - Poi| > 4, else after 4.5 s Calm with Aware = min(Aware, 0.15)
			 *   Investigate: Aware = max(Aware, 0.32); StateT > 25 or bArrived -> Search (SearchFor = Rng 4..7)
			 *   Search: Aware = max(Aware, 0.3 (1 - StateT / SearchFor)); StateT > SearchFor -> Calm, Aware 0
			 *   bSees: Poi = DragonPos, LostT = 0; else LostT += Dt
			 * StateT advances by Dt first.
			 */
			Event Step(Mind& M, bool bSees, double Dt, bool bMobile, const Vec3& SelfPos, const Vec3& DragonPos, Rng& R);
			/** Knocked / Sprawled -> GettingUp -> Search (Aware 0.5, SearchFor 6); Staggered -> previous keen state. */
			Event StepTimers(Mind& M, double Dt);
			/** Something caught his attention (a noise, a shout, a snuffed light): web notice(). */
			void Notice(Mind& M, const Vec3& At, double Level);
			/** Knock him flat for KnockMinS..KnockMaxS (Rng); never shorter, never longer (C9). */
			void Knock(Mind& M, Rng& R);
			void Stagger(Mind& M, Rng& R);
			/** Thrown off his feet (the struggle's throw-off): SprawlMinS..SprawlMaxS flat, then the get-up. A knocked man stays knocked. */
			void Sprawl(Mind& M, Rng& R);
			bool IsDown(const Mind& M);         // Knocked, Sprawled or GettingUp
			bool IsStanding(const Mind& M);     // not down, not fleeing: counts for capture
			double TurnRate(const Mind& M);
		}

		namespace Morale
		{
			/**
			 * SYS_Hunters §5.1: base 0.6; huff within 60 m -0.6; knocked -0.3; squad-mate fled -0.15;
			 * structure burning within 20 m -0.2; dragon within 10 m and facing -0.25/s; recovery +0.08/s
			 * out of contact (no event for 3 s), up to base. < 0: flee 40-80 m, then Regroup.
			 */
			constexpr double Base = 0.6;
			constexpr double Huff = -0.6;
			constexpr double Knocked = -0.3;
			constexpr double MateFled = -0.15;
			constexpr double Burning = -0.2;
			constexpr double LoomPerS = -0.25;
			constexpr double RecoverPerS = 0.08;
		}

		namespace Director
		{
			/** The dragon as the director sees him (once per 0.5 s evaluation). */
			struct DragonView
			{
				Vec3 PosM;
				Vec3 VelM;
				double SpeedMS = 0.0;
				double AglM = 0.0;
				bool bGrounded = false;
				bool bSwimming = false;
				double Bind = 0.0;
				double SinceSeenS = 0.0;        // by any member
				double DistToCampM = 0.0;
				double SinceThrowS = 0.0;       // since the lag's last throw (or since the Bind stage began, if later)
				bool bCaptureClock = false;     // the capture clock is running (Bind full, grounded, men close)
			};

			struct SquadView
			{
				int Members = 0;
				int Standing = 0;
				int Down = 0;                   // knocked or getting up
				int Fled = 0;
				int StandingWithin25 = 0;
				double NearestThrowerM = 1e9;   // nearest standing NetThrower
				bool bCaptureConditions = false;
				bool bCaptureAllowed = true;
			};

			/**
			 * Stage rules (SYS_Hunters §5.2), first match wins:
			 *   Fallback  : Fled + 0.5 Down >= 60 % of Members (a man flat for a minute is half a loss: he gets
			 *               up), or (DistToCamp > 1500 and SinceSeen > 14)
			 *   Secure    : bCaptureConditions and bCaptureAllowed
			 *   Bind      : Bind >= 70
			 *   Close     : bGrounded or bSwimming (any Bind), or Bind >= 40
			 *   Shadow    : AGL > 150 or Speed > 90
			 *   Pin       : AGL < 40 and Speed < 60 and NearestThrower <= 90
			 *   (else)    : Shadow
			 * Hysteresis: leaving a stage for a LOWER-numbered stage needs the new rule to hold for 0.5 s
			 * (StageT is the current stage's age); Fallback and Secure are immediate. Fallback is final
			 * (the encounter ends after the "Away" horn).
			 * The Bind stage's exit (playtest round 1: a lag stood round a netted dragon for minutes): in Bind,
			 * with Bind < 100, no capture clock and nobody having thrown for BindGiveUpS, the lag gives up
			 * (Fallback, "Away"), so his nets decay. (At BindRearmS the encounter first sends a man to re-arm.)
			 */
			constexpr double BindRearmS = 15.0;
			constexpr double BindGiveUpS = 25.0;
			Stage Evaluate(Stage Current, double StageT, double& PendingT, const DragonView& D, const SquadView& S, double Dt);

			/** The horn the lag sounds on entering a stage (None-equivalent: Count). */
			HornCall HornOnEnter(Stage From, Stage To, bool& bOutSound);

			/** Why a throw is refused (for telemetry and tests). */
			enum class Refusal : uint8_t { None, Cap, Stagger, FreshSnare, Mercy, Struggle, Captive, NotPinStage, Full };

			/**
			 * The fair-play rules (SYS_Hunters §5.2 + §12):
			 *   at most T.MaxInFlight projectiles in the air at him;
			 *   no throw within T.Stagger s of the last (encounter-wide);
			 *   no throw while the newest restraint is < 1.0 s old (no chain-lock; grounded: T.GroundChainLockS);
			 *   no throw within T.MercyS of any restraint being shed;
			 *   no throws during the last struggle or captivity;
			 *   Full: no throw once Bind >= 100 or while the capture clock runs (no piling on: a net thrown at
			 *     a dragon already held is stock wasted and reads as cruelty);
			 *   once Bind >= 70 (the Bind stage), one net in the air at a time: they finish, they do not pile.
			 */
			class ThrowScheduler
			{
			public:
				void SetTuning(const Tuning& InT) { T = InT; }
				Refusal Check(double Now, int InFlightAtDragon, double YoungestRestraintAgeS, bool bStruggle, bool bCaptive,
					double Bind = 0.0, bool bCaptureClock = false, bool bGrounded = false) const;
				void NoteThrow(double Now) { LastThrow = Now; }
				void NoteShed(double Now) { LastShed = Now; }
				void Reset() { LastThrow = -99.0; LastShed = -99.0; }
				double GetLastThrow() const { return LastThrow; }
				double GetLastShed() const { return LastShed; }

			private:
				Tuning T;
				double LastThrow = -99.0;
				double LastShed = -99.0;
			};

			/** Gear windows (C4). HandNet: d <= 55 and his speed < 60. ThrowNet: d <= 14 and (grounded, swimming or AGL < 6). */
			bool HandNetWindow(double DistM, double SpeedMS);
			bool ThrowNetWindow(double DistM, bool bGrounded, bool bSwimming, double AglM);

			/**
			 * Ring slots for net-throwers (Pin): 12 candidates on a ring of radius IdealM (60) round him;
			 *   score = 0.6 rear + 0.3 cover + 0.1 (1 - |dist from thrower to slot| / IdealM, clamped 0..1)
			 *   rear = (1 - cos(angle between his facing and the slot direction)) / 2   (1 straight behind)
			 * Returns slot indices best first; the encounter hands them out, one thrower per slot.
			 */
			struct SlotCandidate { Vec3 PosM; double Cover = 0.0; double Score = 0.0; };
			void ScoreSlots(const Vec3& DragonPos, double DragonFacingYaw, const Vec3& ThrowerPos, double IdealM, std::vector<SlotCandidate>& InOutSlots);
			void MakeRing(const Vec3& DragonPos, double RadiusM, int N, std::vector<SlotCandidate>& Out);

			/**
			 * Accuracy (web archer formula, with the THROWER's own vis: SYS_Hunters §3.2 fix):
			 *   clamp(vis (1 - d / range) (1 - 0.5 speedT) + 0.15, 0.08, 0.95) * AimMul, clamp 0.08..0.95
			 * speedT = his speed / 335.
			 */
			double Accuracy(double Vis, double DistM, double RangeM, double SpeedT, double AimMul);

			/**
			 * Lead aim for a ballistic throw (gravity 9.81): solves the launch velocity of a projectile
			 * leaving From at speed Speed that meets Target + TargetVel * t, by 4 fixed-point iterations of
			 * t = |aim - From|_xy / (Speed cos(theta)), aim = Target + TargetVel * t * 0.92 (web lead),
			 * theta from the low-arc solution (falls back to 35 deg when out of range). Spread: aim is
			 * offset by (1 - Accuracy) * AimSpreadK * d in x/y and 0.6 of that in z, from Rng, BEFORE solving.
			 * Returns the velocity; OutTti = time of flight.
			 * AimSpreadK was 0.09 (web); playtest round 2 raised it to 0.22: against the catch volume (a
			 * 1.4 m chest-hip capsule and 1.5 m wing capsules grown by 0.4 of the net's radius) a hover pass
			 * at 40 m is netted about 2 times in 3 and a fast straight pass rarely, so accuracy decides.
			 */
			constexpr double AimSpreadK = 0.22;
			/**
			 * The spread no thrower beats (a 6 m net flung from a pole is not a bolt): AimFloorK * d is added
			 * to (1 - Accuracy) * AimSpreadK * d (faded in over accuracy 1.0 -> 0.95, so 1.0 stays exact). Round 2's numbers alone left a hovering dragon (accuracy
			 * saturates at 0.95 there) netted 8 times in 8 (the autoplay "rate" run); with the floor a hover
			 * at 30-50 m is netted about 2 times in 3, the playtest's 55-70 %.
			 */
			constexpr double AimFloorK = 0.10;
			Vec3 LeadThrow(const Vec3& From, double Speed, const Vec3& Target, const Vec3& TargetVel, double Accuracy, Rng& R, double& OutTti);
		}
	}
}
