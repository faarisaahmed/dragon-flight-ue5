#pragma once

// UE-free (see DragonCoreTypes.h). What holds him and what it costs him: Bind (restraints), the
// C5 condition meters that replace Health (Weariness, Strain), the capture condition (C11) and
// the last struggle (SYS_Hunters §7.2). UDragonRestraintComponent wraps one Model + Condition +
// CaptureClock + Struggle; Tests/Core/test_bind.cpp covers every rule below.
//
// Spec: Docs/Design/IMPL_M2.md §4; SYS_Hunters §6.1, §6.3, §6.5, §7.1, §7.2; ROADMAP C4, C5, C6, C11.

#include "Core/DragonHuntCore.h"
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Bind
		{
			/**
			 * Per-kind numbers (SYS_Hunters §6.1 re-slotted by C4):
			 *
			 *  kind      BindValue  attach         flight Snare(s)  weariness  wrench/crossing  roll sheds   bite s  burn s
			 *  HandNet   24         hit wing       2.5              +6         -0.12 integrity  yes (<35)    1.2     1.5
			 *  ThrowNet  30         Body           4.0              +6         -0.06 (ground)   no           3.0     1.5
			 *  Hobble    60         Body           -                0          -                no           3.0     2.0
			 *  Jesses    20         Legs           -                0          -                no           2.0     2.0
			 *  Hood      0          Head           -                0          -                no           -       -
			 *
			 * HandNet: the hand fleyg-net "drapes and clings to a wing ... forces a glide" (STORY_BIBLE §6.4).
			 * ThrowNet on the ground: "spark to split, or bite through (it takes time)".
			 */
			struct KindDef
			{
				double BindValue = 0.0;
				double SnareS = 0.0;            // FDragonFlightModel::Snare on the hit (the established first-moment feel)
				double WearinessOnHit = 0.0;
				double WrenchPerCross = 0.0;    // integrity taken by one turn-reversal past +-0.55 (SNARE_SHAKE crossing)
				bool bRollSheds = false;        // a barrel roll sheds every one of these while Bind < 35
				double BiteS = 0.0;             // hold Interact on the ground; 0 = cannot be bitten
				double BurnS = 0.0;             // the ground spark-burn (all nets within 4 m)
			};
			const KindDef& Def(RestraintKind K);

			struct Restraint
			{
				int Id = 0;
				RestraintKind Kind = RestraintKind::HandNet;
				Attach Where = Attach::WingL;
				double Integrity = 1.0;         // 1 fresh .. 0 gone
				double BindMul = 1.0;           // difficulty (Tuning::BindMul) at the moment it hit
				double Age = 0.0;
				double BiteProgress = 0.0;      // seconds of biting done on this one
			};

			/** What the flight model and the pawn read each frame (FDragonRestraintInput mirrors it). */
			struct FlightGates
			{
				double WingL = 0.0, WingR = 0.0;    // 0..1 per wing
				double LegBind = 0.0;               // 0..1
				bool bNoBurst = false;              // Bind >= 40
				bool bNoRoll = false;               // Bind >= 35
				bool bNoKnife = false;              // any wing > 0.3
				bool bNoManoeuvre = false;          // Lift < 0.7 (zoom, dive refused)
				bool bNoTakeOff = false;            // body net, hobble, or LegBind >= 0.5
				double WalkScale = 1.0;             // legs bound 0.4; body net 0.25
				double Lift() const { return ((1.0 - 0.8 * WingL) + (1.0 - 0.8 * WingR)) * 0.5; }
				double Asym() const { return (1.0 - 0.8 * WingR) - (1.0 - 0.8 * WingL); }   // > 0: left wing bound
			};

			/** Per frame from the pawn. */
			struct Frame
			{
				double Dt = 0.0;
				bool bGrounded = false;
				bool bSwimming = false;
				double Turn = 0.0;                  // -1..1 (+ left), the raw turn input: wrench crossings
				bool bRollStarted = false;          // the flight model began a barrel roll this frame
				bool bInteractHeld = false;         // biting (grounded or swimming)
				bool bHuntersWithin60 = true;       // nobody within 60 m: every restraint weakens 0.02/s
			};

			/** What happened this frame (for the HUD knots, sounds, and the encounter's mercy window). */
			struct Events
			{
				std::vector<int> Shed;              // ids that came off (integrity reached 0, rolled off, bitten through)
				int WrenchCrossings = 0;
				bool bBitingNow = false;
				int BitingId = 0;
			};

			/**
			 * The restraints.
			 *   Bind = clamp(sum(BindValue * BindMul * Integrity), 0, 100)
			 *   Wing X = clamp(sum over Attach X of v / 40 + sum over Body of v / 80, 0, 1)      v = BindValue * BindMul * Integrity
			 *   LegBind = clamp(sum over Legs and Body of v / 30, 0, 1)
			 * Wrench: Turn past +-0.55 alternating (the first crossing only arms, like SNARE_SHAKE); each later
			 *   crossing takes WrenchPerCross off the weakest restraint that has one (airborne: HandNets only;
			 *   grounded: any net).
			 * Roll: bRollStarted with Bind < 35 sheds every HandNet at once.
			 * Bite: bInteractHeld while grounded or swimming bites the restraint with the smallest BiteS left
			 *   (HandNet first, then Jesses, Hobble, ThrowNet); integrity falls linearly to 0 over BiteS.
			 * Decay: !bHuntersWithin60 -> every integrity -0.02/s (so Bind falls about 2/s).
			 * A restraint at integrity <= 0.001 is removed and reported in Events::Shed.
			 */
			class Model
			{
			public:
				/** Adds one; returns its id (> 0). */
				int Add(RestraintKind K, Attach Where, double BindMul = 1.0);
				bool Remove(int Id);
				/** A restraint's hold changed while it is on him (the harpoon's line pulled taut): false when it is gone. */
				bool SetBindMul(int Id, double BindMul);
				void Clear();
				/** Spark-burn on the ground: every net (HandNet, ThrowNet) burns off over BurnS. */
				void BurnNets(double Dt);
				/**
				 * Takes Amount of Bind off (the last struggle: 15 per won pulse, 25 more on a throw-off): the
				 * nets' integrity falls, weakest first, by Amount / (BindValue * BindMul) each until Amount is
				 * spent. Captivity restraints (Hobble, Jesses, Hood) are never relieved this way.
				 * First, if the raw sum is over 100 (the clamp), the nets are scaled down together until it is
				 * 100: relief comes off the Bind he and the HUD see, so a won struggle always shows.
				 */
				void Relieve(double Amount);
				void Tick(const Frame& F, Events& Out);

				double GetBind() const;
				FlightGates Gates() const;
				bool Has(RestraintKind K) const;
				int Count() const { return static_cast<int>(Items.size()); }
				const std::vector<Restraint>& GetAll() const { return Items; }
				const Restraint* Find(int Id) const;
				/** Seconds since the newest restraint hit (99 when none): the encounter's "no chain-lock" rule. */
				double YoungestAge() const;

			private:
				std::vector<Restraint> Items;
				int NextId = 1;
				int LastCross = 0;
			};

			/**
			 * C5: Weariness (0..100; absorbs Drowse, Rest and exhaustion) and Strain (0..100 in four bands of 25;
			 * absorbs Health's injuries). Neither is ever fatal.
			 *
			 * Weariness gains: +WearinessOnHit per restraint hit; +4/s while straining (wrench crossings in the
			 *   last 0.5 s with Bind > 0); +3/s bursting with Bind > 0; +1.5 per spark shot; +0.6/s flat out (burst)
			 *   held longer than 8 s.
			 * Weariness recovers 7/s once 6 s have passed without a gain AND Bind == 0 (x0 while bound); x2 while
			 *   resting (grounded and still > 4 s).
			 * Strain gains: impacts (the old Health damage curve: 100 * pow(T, 1.5) with T = (closing - 26) / (130 - 26),
			 *   x0.5 into water, x1.25 a belly-flop) scaled by 0.6; scrape (speed - 45) * 0.012 per 0.3 s.
			 * Strain recovers 0.05/s when calm (not bound, nobody alert) — until M4 brings the lair rest.
			 * Bands: 0 [0,25) sound, 1 [25,50) bruised, 2 [50,75) torn webbing (climb x0.85, roll wobble), 3 [75,100] spent.
			 * WantsCollapse(): Strain >= 100, or Weariness >= 100 with no hunter within 60 m.
			 */
			struct Condition
			{
				double Weariness = 0.0;
				double Strain = 0.0;
				double SinceWearyGain = 99.0;
				double BurstHeldS = 0.0;
				double StillS = 0.0;

				struct Frame
				{
					double Dt = 0.0;
					double Bind = 0.0;
					bool bBurst = false;
					bool bStraining = false;
					bool bGroundedStill = false;
					bool bCalm = true;
				};
				void Tick(const Frame& F);
				void AddWeariness(double V);
				void AddStrain(double V);
				void OnSparkShot() { AddWeariness(1.5); }
				/** The old ADragonPawn::Impact damage for a closing speed (m/s), before the 0.6 Strain scale. */
				static double ImpactDamage(double ClosingMS, bool bWater, bool bBellyFlop);
				int StrainBand() const;
				bool WantsCollapse(bool bHuntersWithin60) const;
			};

			/**
			 * C11: all of these held for 1.5 s:
			 *   Bind >= 100 (>= 60 when Weariness >= 100);
			 *   grounded (or, later, in water within 40 m of a hunt ship: bAtShip);
			 *   >= 3 un-knocked hunters within 25 m;
			 *   capture is allowed (C10: from Ch V in Saga; always in free roam).
			 * Any condition dropping resets the clock.
			 */
			struct CaptureClock
			{
				double HeldS = 0.0;
				static constexpr double NeedS = 1.5;
				/** True on the frame the clock completes. */
				bool Tick(double Dt, double Bind, double Weariness, bool bGrounded, bool bAtShip, int StandingWithin25, bool bAllowed);
				void Reset() { HeldS = 0.0; }
			};

			/**
			 * The last struggle (SYS_Hunters §7.2): 3 pulses on the haul chant's beat (0.9 s period), after a
			 * 0.4 s letterbox in and 1 lead-in beat. Pulse k is due at Lead + k * 2 beats (every other beat is
			 * a "heave"). A pulse succeeds on a wrench crossing within +-0.15 s of its heave (Alternate), or a
			 * held Interact/turn covering 1.2 s ending within the window (HoldAssist), or by itself at
			 * AutoChance per pulse from a seeded Rng (Auto: deterministic per seed; the difficulty's
			 * Tuning::StruggleAutoChance, Gentle 0.8 / Watchful 0.6 / Relentless 0.45, so an accessibility mode
			 * throws them off 90 / 65 / 43 % of the time: at a flat 0.4 it was captured 65 % even on Gentle). Each success: Bind -15 and
			 * the men stagger. After the third pulse's window: Bind < 85 -> ThrewOff (everyone within 25 m is
			 * knocked 4-6 m away, safe-knockback; Bind -25 more; 2 s mercy), else Captured.
			 */
			enum class StruggleMode : uint8_t { Alternate, HoldAssist, Auto };
			enum class StruggleResult : uint8_t { None, Ongoing, ThrewOff, Captured };

			class Struggle
			{
			public:
				static constexpr double LetterboxS = 0.4;
				static constexpr double BeatS = 0.9;
				static constexpr double WindowS = 0.15;
				static constexpr double HoldNeedS = 1.2;
				static constexpr int Pulses = 3;

				void Start(double Bind, StruggleMode Mode, uint32_t Seed = 7u, double AutoChance = 0.6);
				/** bCross: a wrench crossing happened this frame. bHold: the hold input is down. */
				StruggleResult Tick(double Dt, bool bCross, bool bHold);
				bool IsActive() const { return bActive; }
				double GetBind() const { return Bind; }
				int Successes() const { return Wins; }
				int PulsesDone() const { return Done; }
				/** 0..1 through the current beat (the HUD knot pulses on it); which pulse is next. */
				double BeatPhase01() const;
				double SecondsToNextHeave() const;
				double Elapsed() const { return T; }
				/** Bind lost to this struggle so far (15 per win). */
				double BindRelief() const { return Wins * 15.0; }

			private:
				bool bActive = false;
				StruggleMode Mode = StruggleMode::Alternate;
				double T = 0.0;
				double Bind = 0.0;
				double HoldS = 0.0;
				int Done = 0;
				int Wins = 0;
				bool bPulseWon = false;
				double AutoP = 0.6;
				Rng R;
			};
		}
	}
}
