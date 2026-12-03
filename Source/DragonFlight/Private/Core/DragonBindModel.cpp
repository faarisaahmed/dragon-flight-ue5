#include "Core/DragonBindModel.h"

#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntCore.h"

#include <cmath>
#include <cstddef>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Bind
		{
			namespace
			{
				// SYS_Hunters §6.1 re-slotted by C4 (the header's table, row for row).
				const KindDef BmDefs[static_cast<int>(RestraintKind::Count)] =
				{
					// BindValue SnareS WearinessOnHit WrenchPerCross bRollSheds BiteS BurnS
					{ 24.0, 2.5, 6.0, 0.12, true, 1.2, 1.5 },   // HandNet
					{ 30.0, 4.0, 6.0, 0.06, false, 3.0, 1.5 },  // ThrowNet
					{ 60.0, 0.0, 0.0, 0.0, false, 3.0, 2.0 },   // Hobble
					{ 20.0, 0.0, 0.0, 0.0, false, 2.0, 2.0 },   // Jesses
					{ 0.0, 0.0, 0.0, 0.0, false, 0.0, 0.0 }     // Hood
				};
				const KindDef BmNone;

				constexpr double BmCrossThreshold = 0.55;   // FDragonFlightModel AXIS_THRESHOLD: the SNARE_SHAKE crossing
				constexpr double BmDecayPerS = 0.02;        // nobody within 60 m
				constexpr double BmGone = 0.001;
				constexpr double BmRollMaxBind = 35.0;
				constexpr double BmBurstMaxBind = 40.0;
				constexpr double BmKnifeWing = 0.3;
				constexpr double BmManoeuvreLift = 0.7;
				constexpr double BmTakeOffLegs = 0.5;

				bool BmIsNet(RestraintKind K) { return K == RestraintKind::HandNet || K == RestraintKind::ThrowNet; }

				double BmValue(const Restraint& R) { return Def(R.Kind).BindValue * R.BindMul * R.Integrity; }

				/** Bite order among equal time left: the header's "HandNet first, then Jesses, Hobble, ThrowNet". */
				int BmBiteRank(RestraintKind K)
				{
					switch (K)
					{
					case RestraintKind::HandNet: return 0;
					case RestraintKind::Jesses: return 1;
					case RestraintKind::Hobble: return 2;
					case RestraintKind::ThrowNet: return 3;
					default: return 4;
					}
				}

				/**
				 * "Weakest": the lowest integrity, then the least Bind, then the oldest id. A total order,
				 * so the same frame always picks the same net (tests and replays repeat).
				 */
				bool BmWeaker(const Restraint& A, const Restraint& B)
				{
					if (A.Integrity != B.Integrity) return A.Integrity < B.Integrity;
					const double VA = BmValue(A), VB = BmValue(B);
					if (VA != VB) return VA < VB;
					return A.Id < B.Id;
				}

				/** The kind a restraint attaches to whatever the caller says: only a hand net picks its wing. */
				Attach BmCanonicalAttach(RestraintKind K, Attach Asked)
				{
					switch (K)
					{
					case RestraintKind::HandNet: return (Asked == Attach::WingR) ? Attach::WingR : Attach::WingL;
					case RestraintKind::ThrowNet: return Attach::Body;
					case RestraintKind::Hobble: return Attach::Body;
					case RestraintKind::Jesses: return Attach::Legs;
					case RestraintKind::Hood: return Attach::Head;
					default: return Asked;
					}
				}
			}

			const KindDef& Def(RestraintKind K)
			{
				const int I = static_cast<int>(K);
				return (I >= 0 && I < static_cast<int>(RestraintKind::Count)) ? BmDefs[I] : BmNone;
			}

			// --- Model -----------------------------------------------------------------------------

			int Model::Add(RestraintKind K, Attach Where, double BindMul)
			{
				Restraint R;
				R.Id = NextId++;
				R.Kind = K;
				R.Where = BmCanonicalAttach(K, Where);
				R.Integrity = 1.0;
				R.BindMul = BindMul > 0.0 ? BindMul : 0.0;
				R.Age = 0.0;
				R.BiteProgress = 0.0;
				Items.push_back(R);
				return R.Id;
			}

			bool Model::Remove(int Id)
			{
				for (size_t i = 0; i < Items.size(); ++i)
				{
					if (Items[i].Id == Id)
					{
						Items.erase(Items.begin() + static_cast<std::ptrdiff_t>(i));
						if (Items.empty()) LastCross = 0;
						return true;
					}
				}
				return false;
			}

			void Model::Clear()
			{
				Items.clear();
				LastCross = 0;
			}

			void Model::BurnNets(double Dt)
			{
				if (Dt <= 0.0) return;
				for (Restraint& R : Items)
				{
					const KindDef& D = Def(R.Kind);
					if (!BmIsNet(R.Kind) || D.BurnS <= 0.0) continue;
					R.Integrity = std::fmax(0.0, R.Integrity - Dt / D.BurnS);
				}
				// Spent nets are swept (and reported as shed) by the next Tick.
			}

			void Model::Relieve(double Amount)
			{
				// What he feels is the clamped Bind (the HUD's 100), not the raw sum: on Relentless five
				// nets sum to ~165, and relieving 70 of that left him at 95 after a perfect struggle. So the
				// nets first shrink in proportion until the raw sum is the 100 shown, then the relief comes off.
				double Raw = 0.0, NetRaw = 0.0;
				for (const Restraint& R : Items)
				{
					Raw += BmValue(R);
					if (BmIsNet(R.Kind)) NetRaw += BmValue(R);
				}
				if (Raw > 100.0 && NetRaw > 1e-12)
				{
					const double Keep = std::fmax(0.0, NetRaw - (Raw - 100.0)) / NetRaw;
					for (Restraint& R : Items)
						if (BmIsNet(R.Kind)) R.Integrity *= Keep;
				}
				double Left = Amount;
				while (Left > 1e-12)
				{
					Restraint* Weakest = nullptr;
					for (Restraint& R : Items)
					{
						if (!BmIsNet(R.Kind) || R.Integrity <= 0.0) continue;
						if (Def(R.Kind).BindValue * R.BindMul <= 0.0) continue;
						if (!Weakest || BmWeaker(R, *Weakest)) Weakest = &R;
					}
					if (!Weakest) break;
					const double Full = Def(Weakest->Kind).BindValue * Weakest->BindMul;
					const double Has = Full * Weakest->Integrity;
					const double Take = Has < Left ? Has : Left;
					Weakest->Integrity = std::fmax(0.0, Weakest->Integrity - Take / Full);
					if (Take >= Has) Weakest->Integrity = 0.0;   // no float crumb keeps a net alive
					Left -= Take;
				}
			}

			void Model::Tick(const Frame& F, Events& Out)
			{
				Out.Shed.clear();
				Out.WrenchCrossings = 0;
				Out.bBitingNow = false;
				Out.BitingId = 0;

				const double Dt = F.Dt > 0.0 ? F.Dt : 0.0;
				for (Restraint& R : Items) R.Age += Dt;

				// Wrench: the SNARE_SHAKE crossing. Counted only while something holds him, so the first
				// reversal after a net lands only arms (the flight model's own rule).
				if (Items.empty())
				{
					LastCross = 0;
				}
				else
				{
					const int Cross = F.Turn > BmCrossThreshold ? 1 : (F.Turn < -BmCrossThreshold ? -1 : 0);
					if (Cross != 0 && Cross != LastCross)
					{
						if (LastCross != 0)
						{
							++Out.WrenchCrossings;
							const bool bGround = F.bGrounded || F.bSwimming;
							Restraint* Target = nullptr;
							for (Restraint& R : Items)
							{
								const KindDef& D = Def(R.Kind);
								if (D.WrenchPerCross <= 0.0 || R.Integrity <= 0.0) continue;
								// In the air only a hand net on a wing can be thrashed off; on the ground any net.
								if (!bGround && R.Kind != RestraintKind::HandNet) continue;
								if (!Target || BmWeaker(R, *Target)) Target = &R;
							}
							if (Target) Target->Integrity = std::fmax(0.0, Target->Integrity - Def(Target->Kind).WrenchPerCross);
						}
						LastCross = Cross;
					}
				}

				// Barrel roll: while the bind is light, the roll flings every hand net off at once.
				if (F.bRollStarted && GetBind() < BmRollMaxBind)
				{
					for (Restraint& R : Items)
					{
						if (Def(R.Kind).bRollSheds) R.Integrity = 0.0;
					}
				}

				// Bite: the one that will come off soonest, ties by the canonical order.
				if (F.bInteractHeld && (F.bGrounded || F.bSwimming) && Dt > 0.0)
				{
					Restraint* Target = nullptr;
					double TargetLeft = 0.0;
					for (Restraint& R : Items)
					{
						const KindDef& D = Def(R.Kind);
						if (D.BiteS <= 0.0 || R.Integrity <= 0.0) continue;
						const double LeftS = R.Integrity * D.BiteS;
						bool bBetter = !Target;
						if (Target)
						{
							if (LeftS != TargetLeft) bBetter = LeftS < TargetLeft;
							else if (BmBiteRank(R.Kind) != BmBiteRank(Target->Kind)) bBetter = BmBiteRank(R.Kind) < BmBiteRank(Target->Kind);
							else bBetter = R.Id < Target->Id;
						}
						if (bBetter)
						{
							Target = &R;
							TargetLeft = LeftS;
						}
					}
					if (Target)
					{
						Target->Integrity = std::fmax(0.0, Target->Integrity - Dt / Def(Target->Kind).BiteS);
						Target->BiteProgress += Dt;
						Out.bBitingNow = true;
						Out.BitingId = Target->Id;
					}
				}

				// Left alone, he works free: every restraint weakens. (Captivity keeps hunters near, so
				// its straps only decay if the caller says nobody is there.)
				if (!F.bHuntersWithin60)
				{
					for (Restraint& R : Items) R.Integrity = std::fmax(0.0, R.Integrity - BmDecayPerS * Dt);
				}

				// Sweep: anything spent this frame (or burnt or relieved since the last Tick) comes off.
				for (size_t i = 0; i < Items.size();)
				{
					if (Items[i].Integrity <= BmGone)
					{
						Out.Shed.push_back(Items[i].Id);
						Items.erase(Items.begin() + static_cast<std::ptrdiff_t>(i));
					}
					else
					{
						++i;
					}
				}
				if (Items.empty()) LastCross = 0;
			}

			double Model::GetBind() const
			{
				double Sum = 0.0;
				for (const Restraint& R : Items) Sum += BmValue(R);
				return Clamp(Sum, 0.0, 100.0);
			}

			FlightGates Model::Gates() const
			{
				FlightGates G;
				double WingL = 0.0, WingR = 0.0, Legs = 0.0;
				bool bBodyNet = false, bHobble = false, bJesses = false;
				for (const Restraint& R : Items)
				{
					const double V = BmValue(R);
					switch (R.Where)
					{
					case Attach::WingL: WingL += V / 40.0; break;
					case Attach::WingR: WingR += V / 40.0; break;
					case Attach::Body:
						WingL += V / 80.0;
						WingR += V / 80.0;
						Legs += V / 30.0;
						break;
					case Attach::Legs: Legs += V / 30.0; break;
					default: break;
					}
					if (R.Kind == RestraintKind::ThrowNet) bBodyNet = true;
					if (R.Kind == RestraintKind::Hobble) bHobble = true;
					if (R.Kind == RestraintKind::Jesses) bJesses = true;
				}
				G.WingL = Clamp(WingL, 0.0, 1.0);
				G.WingR = Clamp(WingR, 0.0, 1.0);
				G.LegBind = Clamp(Legs, 0.0, 1.0);

				const double B = GetBind();
				G.bNoBurst = B >= BmBurstMaxBind;
				G.bNoRoll = B >= BmRollMaxBind;
				G.bNoKnife = G.WingL > BmKnifeWing || G.WingR > BmKnifeWing;
				G.bNoManoeuvre = G.Lift() < BmManoeuvreLift;
				G.bNoTakeOff = bBodyNet || bHobble || G.LegBind >= BmTakeOffLegs;
				// A net over the body is worse than straps on the legs: he crawls under it.
				G.WalkScale = bBodyNet ? 0.25 : (bJesses ? 0.4 : 1.0);
				return G;
			}

			bool Model::Has(RestraintKind K) const
			{
				for (const Restraint& R : Items)
				{
					if (R.Kind == K) return true;
				}
				return false;
			}

			bool Model::SetBindMul(int Id, double BindMul)
			{
				for (Restraint& R : Items)
				{
					if (R.Id != Id) continue;
					if (std::isfinite(BindMul)) R.BindMul = BindMul < 0.0 ? 0.0 : BindMul;
					return true;
				}
				return false;
			}

			const Restraint* Model::Find(int Id) const
			{
				for (const Restraint& R : Items)
				{
					if (R.Id == Id) return &R;
				}
				return nullptr;
			}

			double Model::YoungestAge() const
			{
				double Youngest = 99.0;
				for (const Restraint& R : Items)
				{
					if (R.Age < Youngest) Youngest = R.Age;
				}
				return Youngest;
			}

			// --- Condition ---------------------------------------------------------------------------

			namespace
			{
				constexpr double CdStrainPerS = 4.0;
				constexpr double CdBurstBoundPerS = 3.0;
				constexpr double CdBurstLongPerS = 0.6;
				constexpr double CdBurstLongAfterS = 8.0;
				constexpr double CdRecoverPerS = 7.0;
				constexpr double CdRecoverAfterS = 6.0;
				constexpr double CdRestAfterS = 4.0;
				constexpr double CdStrainHealPerS = 0.05;
				constexpr double CdSafeClosing = 26.0;      // ADragonPawn SAFE_CLOSING
				constexpr double CdLethalClosing = 130.0;   // ADragonPawn LETHAL_CLOSING (the name stays; nothing is lethal now)
			}

			void Condition::AddWeariness(double V)
			{
				Weariness = Clamp(Weariness + V, 0.0, 100.0);
				if (V > 0.0) SinceWearyGain = 0.0;
			}

			void Condition::AddStrain(double V)
			{
				Strain = Clamp(Strain + V, 0.0, 100.0);
			}

			void Condition::Tick(const Frame& F)
			{
				const double Dt = F.Dt > 0.0 ? F.Dt : 0.0;
				SinceWearyGain += Dt;

				BurstHeldS = F.bBurst ? BurstHeldS + Dt : 0.0;
				StillS = F.bGroundedStill ? StillS + Dt : 0.0;

				double Gain = 0.0;
				if (F.bStraining && F.Bind > 0.0) Gain += CdStrainPerS * Dt;
				if (F.bBurst && F.Bind > 0.0) Gain += CdBurstBoundPerS * Dt;
				if (F.bBurst && BurstHeldS > CdBurstLongAfterS) Gain += CdBurstLongPerS * Dt;
				if (Gain > 0.0)
				{
					AddWeariness(Gain);
				}
				else if (SinceWearyGain >= CdRecoverAfterS && F.Bind <= 0.0)
				{
					// x0 while bound; x2 lying still on the ground.
					const double Rate = CdRecoverPerS * (StillS > CdRestAfterS ? 2.0 : 1.0);
					Weariness = Clamp(Weariness - Rate * Dt, 0.0, 100.0);
				}

				if (F.bCalm && F.Bind <= 0.0) Strain = Clamp(Strain - CdStrainHealPerS * Dt, 0.0, 100.0);
			}

			double Condition::ImpactDamage(double ClosingMS, bool bWater, bool bBellyFlop)
			{
				if (ClosingMS <= CdSafeClosing) return 0.0;
				const double T = Clamp((ClosingMS - CdSafeClosing) / (CdLethalClosing - CdSafeClosing), 0.0, 1.0);
				double Dmg = 100.0 * std::pow(T, 1.5);
				if (bWater) Dmg *= 0.5;
				if (bBellyFlop) Dmg *= 1.25;
				return Dmg;
			}

			int Condition::StrainBand() const
			{
				if (Strain >= 75.0) return 3;
				if (Strain >= 50.0) return 2;
				if (Strain >= 25.0) return 1;
				return 0;
			}

			bool Condition::WantsCollapse(bool bHuntersWithin60) const
			{
				return Strain >= 100.0 || (Weariness >= 100.0 && !bHuntersWithin60);
			}

			// --- CaptureClock ------------------------------------------------------------------------

			bool CaptureClock::Tick(double Dt, double Bind, double Weariness, bool bGrounded, bool bAtShip, int StandingWithin25, bool bAllowed)
			{
				const double Need = Weariness >= 100.0 ? 60.0 : 100.0;
				const bool bHeld = Bind >= Need && (bGrounded || bAtShip) && StandingWithin25 >= 3 && bAllowed;
				if (!bHeld)
				{
					HeldS = 0.0;
					return false;
				}
				const double Before = HeldS;
				HeldS += Dt > 0.0 ? Dt : 0.0;
				return Before < NeedS && HeldS >= NeedS;
			}

			// --- Struggle ----------------------------------------------------------------------------

			namespace
			{
				constexpr double SgReliefPerWin = 15.0;
				constexpr double SgThrowOffRelief = 25.0;
				constexpr double SgThrowOffBelow = 85.0;

				/** The k-th heave (0-based): after the letterbox and one lead-in beat, every other beat. */
				double SgHeaveAt(int K)
				{
					return Struggle::LetterboxS + Struggle::BeatS + K * 2.0 * Struggle::BeatS;
				}
			}

			void Struggle::Start(double InBind, StruggleMode InMode, uint32_t Seed, double AutoChance)
			{
				AutoP = Clamp(AutoChance, 0.0, 1.0);
				bActive = true;
				Mode = InMode;
				T = 0.0;
				Bind = InBind;
				HoldS = 0.0;
				Done = 0;
				Wins = 0;
				bPulseWon = false;
				R = Rng(Seed);
			}

			StruggleResult Struggle::Tick(double Dt, bool bCross, bool bHold)
			{
				if (!bActive) return StruggleResult::None;
				T += Dt > 0.0 ? Dt : 0.0;
				HoldS = bHold ? HoldS + (Dt > 0.0 ? Dt : 0.0) : 0.0;

				// Input lands on the pulse whose window is open now.
				if (Done < Pulses && Mode != StruggleMode::Auto)
				{
					const double H = SgHeaveAt(Done);
					if (T >= H - WindowS && T <= H + WindowS)
					{
						// A crossing on the heave always counts; Hold-assist adds the held heave.
						if (bCross) bPulseWon = true;
						if (Mode == StruggleMode::HoldAssist && HoldS >= HoldNeedS) bPulseWon = true;
					}
				}

				// Close every window this frame has passed (a long frame can pass more than one).
				while (Done < Pulses && T > SgHeaveAt(Done) + WindowS)
				{
					if (Mode == StruggleMode::Auto) bPulseWon = R.U() < AutoP;
					if (bPulseWon)
					{
						++Wins;
						Bind -= SgReliefPerWin;
					}
					bPulseWon = false;
					++Done;
				}

				if (Done < Pulses) return StruggleResult::Ongoing;

				bActive = false;
				if (Bind < SgThrowOffBelow)
				{
					Bind -= SgThrowOffRelief;
					if (Bind < 0.0) Bind = 0.0;
					return StruggleResult::ThrewOff;
				}
				return StruggleResult::Captured;
			}

			double Struggle::BeatPhase01() const
			{
				if (T < LetterboxS) return 0.0;
				const double Ph = std::fmod(T - LetterboxS, BeatS) / BeatS;
				return Clamp(Ph, 0.0, 1.0);
			}

			double Struggle::SecondsToNextHeave() const
			{
				if (Done >= Pulses) return 0.0;
				const double Left = SgHeaveAt(Done) - T;
				return Left > 0.0 ? Left : 0.0;
			}
		}
	}
}
