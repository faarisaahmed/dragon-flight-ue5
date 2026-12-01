#include "Core/DragonHuntDirector.h"

#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntCore.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Brain
		{
			namespace
			{
				constexpr double BrNotice = 0.3;            // Perception::Notice (web NOTICE)
				constexpr double BrCalmBelow = 0.1;
				constexpr double BrCalmAfterS = 1.0;
				constexpr double BrInvestigateFloor = 0.32;
				constexpr double BrSearchPeak = 0.3;
				constexpr double BrGiveUpCap = 0.15;
				constexpr double BrGotUpAware = 0.5;
				constexpr double BrGotUpSearchS = 6.0;

				bool BrIsTimerState(State S)
				{
					return S == State::Knocked || S == State::Sprawled || S == State::GettingUp || S == State::Staggered ||
						S == State::Fleeing || S == State::Regroup || S == State::Duty;
				}

				void BrEnter(Mind& M, State S)
				{
					M.St = S;
					M.StateT = 0.0;
				}
			}

			Event Step(Mind& M, bool bSees, double Dt, bool bMobile, const Vec3& SelfPos, const Vec3& DragonPos, Rng& R)
			{
				if (BrIsTimerState(M.St)) return Event::None;

				M.StateT += Dt;
				// Where he last had it, before he decides anything (web order): a man who sees it now
				// looks where it is.
				if (bSees)
				{
					M.Poi = DragonPos;
					M.bHasPoi = true;
					M.LostT = 0.0;
				}
				else
				{
					M.LostT += Dt;
				}

				if (M.Aware >= 1.0 && bSees)
				{
					if (M.St != State::Alert)
					{
						BrEnter(M, State::Alert);
						return Event::BecameAlert;
					}
					return Event::None;
				}

				switch (M.St)
				{
				case State::Alert:
					if (M.Aware < 1.0)
					{
						// He has lost it: a man who can walk goes to where it was; a watch on his post keeps staring.
						BrEnter(M, bMobile ? State::Investigate : State::Suspicious);
						M.bArrived = false;
						return Event::LostHim;
					}
					return Event::None;

				case State::Calm:
					if (M.Aware >= BrNotice)
					{
						BrEnter(M, State::Suspicious);
						if (!M.bHasPoi)
						{
							M.Poi = DragonPos;
							M.bHasPoi = true;
						}
						return Event::BecameSuspicious;
					}
					return Event::None;

				case State::Suspicious:
					if (M.Aware < BrCalmBelow && M.StateT > BrCalmAfterS)
					{
						BrEnter(M, State::Calm);
						return Event::GaveUp;
					}
					if (!bSees && M.StateT > SuspiciousLostS)
					{
						if (bMobile && Dist(SelfPos, M.Poi) > PoiArriveM)
						{
							BrEnter(M, State::Investigate);
							M.bArrived = false;
							return Event::None;
						}
						if (M.StateT > SuspiciousGiveUpS)
						{
							BrEnter(M, State::Calm);
							M.Aware = std::min(M.Aware, BrGiveUpCap);
							return Event::GaveUp;
						}
					}
					return Event::None;

				case State::Investigate:
					// He keeps the meter up while he goes to look; he will not forget on the way.
					M.Aware = std::max(M.Aware, BrInvestigateFloor);
					if (M.StateT > InvestigateMaxS || M.bArrived)
					{
						BrEnter(M, State::Search);
						M.bArrived = false;
						M.SearchFor = R.Range(SearchMinS, SearchMaxS);
					}
					return Event::None;

				case State::Search:
					M.Aware = std::max(M.Aware, BrSearchPeak * (1.0 - M.StateT / M.SearchFor));
					if (M.StateT > M.SearchFor)
					{
						// Must have been the wind. Back to it.
						BrEnter(M, State::Calm);
						M.Aware = 0.0;
						M.bHasPoi = false;
						return Event::GaveUp;
					}
					return Event::None;

				default:
					return Event::None;
				}
			}

			Event StepTimers(Mind& M, double Dt)
			{
				switch (M.St)
				{
				case State::Knocked:
				case State::Sprawled:
					M.StateT += Dt;
					M.KnockLeft -= Dt;
					if (M.KnockLeft <= 0.0)
					{
						M.KnockLeft = 0.0;
						BrEnter(M, State::GettingUp);
						M.GetUpLeft = GetUpS;
					}
					return Event::None;

				case State::GettingUp:
					M.StateT += Dt;
					M.GetUpLeft -= Dt;
					if (M.GetUpLeft <= 0.0)
					{
						// Gets up wondering what hit him, and has a look round where he fell (web).
						M.GetUpLeft = 0.0;
						BrEnter(M, State::Search);
						M.Aware = BrGotUpAware;
						M.SearchFor = BrGotUpSearchS;
						return Event::GotUp;
					}
					return Event::None;

				case State::Staggered:
					M.StateT += Dt;
					M.StaggerLeft -= Dt;
					if (M.StaggerLeft <= 0.0)
					{
						// Mind holds no "state before"; something just shoved him, so he is keen either way:
						// still alert if the meter says so, else stopped and looking about (Suspicious walks
						// on to Investigate/Search by the ordinary rules).
						M.StaggerLeft = 0.0;
						BrEnter(M, M.Aware >= 1.0 ? State::Alert : State::Suspicious);
					}
					return Event::None;

				default:
					return Event::None;
				}
			}

			void Notice(Mind& M, const Vec3& At, double Level)
			{
				M.Poi = At;
				M.bHasPoi = true;
				M.Aware = std::max(M.Aware, Level);
				if (M.St == State::Calm || M.St == State::Search) BrEnter(M, State::Suspicious);
			}

			void Knock(Mind& M, Rng& R)
			{
				// C9 / S4: always inside 45..75 s, whatever the random source does at its ends.
				const double S = Clamp(R.Range(KnockMinS, KnockMaxS), KnockMinS, KnockMaxS);
				BrEnter(M, State::Knocked);
				M.KnockTotal = S;
				M.KnockLeft = S;
				M.StaggerLeft = 0.0;
				M.GetUpLeft = 0.0;
				M.bArrived = false;
			}

			void Stagger(Mind& M, Rng& R)
			{
				// A man on the ground cannot be staggered; he is already down.
				if (IsDown(M)) return;
				const double S = Clamp(R.Range(StaggerMinS, StaggerMaxS), StaggerMinS, StaggerMaxS);
				if (M.St == State::Staggered)
				{
					M.StaggerLeft = std::max(M.StaggerLeft, S);
					return;
				}
				BrEnter(M, State::Staggered);
				M.StaggerLeft = S;
			}

			void Sprawl(Mind& M, Rng& R)
			{
				// Already flat for a minute: a heave does not make that shorter or longer.
				if (M.St == State::Knocked) return;
				const double S = Clamp(R.Range(SprawlMinS, SprawlMaxS), SprawlMinS, SprawlMaxS);
				BrEnter(M, State::Sprawled);
				M.KnockTotal = S;
				M.KnockLeft = S;
				M.StaggerLeft = 0.0;
				M.GetUpLeft = 0.0;
				M.bArrived = false;
			}

			bool IsDown(const Mind& M)
			{
				return M.St == State::Knocked || M.St == State::Sprawled || M.St == State::GettingUp;
			}

			bool IsStanding(const Mind& M)
			{
				return !IsDown(M) && M.St != State::Fleeing;
			}

			double TurnRate(const Mind& M)
			{
				switch (M.St)
				{
				case State::Alert: return TurnAlert;
				case State::Suspicious: return TurnSuspicious;
				case State::Knocked:
				case State::Sprawled:
				case State::GettingUp: return 0.0;
				default: return TurnCalm;
				}
			}
		}

		namespace Director
		{
			namespace
			{
				/** PendingT's "the lower rule has just started to hold" mark (0 means nothing is pending). */
				constexpr double DrPendingStart = 1e-9;
				constexpr double DrHoldS = 0.5;

				Stage DrRule(const DragonView& D, const SquadView& S)
				{
					// Fled + 0.5 Down >= 60 %: in integers, 10 Fled + 5 Down >= 6 Members.
					const bool bMoraleGone = S.Members > 0 && 10 * S.Fled + 5 * S.Down >= 6 * S.Members;
					if (bMoraleGone || (D.DistToCampM > 1500.0 && D.SinceSeenS > 14.0)) return Stage::Fallback;
					if (S.bCaptureConditions && S.bCaptureAllowed) return Stage::Secure;
					if (D.Bind >= 70.0) return Stage::Bind;
					if (D.bGrounded || D.bSwimming || D.Bind >= 40.0) return Stage::Close;
					if (D.AglM > 150.0 || D.SpeedMS > 90.0) return Stage::Shadow;
					if (D.AglM < 40.0 && D.SpeedMS < 60.0 && S.NearestThrowerM <= 90.0) return Stage::Pin;
					return Stage::Shadow;
				}
			}

			Stage Evaluate(Stage Current, double StageT, double& PendingT, const DragonView& D, const SquadView& S, double Dt)
			{
				(void)StageT;   // the hold is measured on PendingT; StageT is for the caller's telemetry
				if (Current == Stage::Fallback)
				{
					PendingT = 0.0;
					return Stage::Fallback;
				}

				Stage Want = DrRule(D, S);
				// Bound but not taken, and nobody has a net to finish it: they give it up rather than stand
				// round him (the nets then decay with nobody near). At Bind 100 the same holds whenever the
				// capture clock cannot run at all (capture not yet allowed, C10; or he is in the water, where
				// M2 has no ship to take him): nothing more may be thrown (Full), so without this the lag
				// would stand round a netted dragon for ever.
				const bool bClockCannotRun = !S.bCaptureAllowed || !D.bGrounded;
				if (Current == Stage::Bind && Want == Stage::Bind && (D.Bind < 100.0 || bClockCannotRun) && !D.bCaptureClock && D.SinceThrowS > BindGiveUpS)
					Want = Stage::Fallback;
				if (Want == Current)
				{
					PendingT = 0.0;
					return Current;
				}
				if (Want == Stage::Fallback || Want == Stage::Secure || static_cast<int>(Want) > static_cast<int>(Current))
				{
					PendingT = 0.0;
					return Want;
				}

				// Easing off (a lower stage): only once the new rule has held for 0.5 s, so a dragon on
				// the edge of a threshold does not make the lag dance between duties.
				if (PendingT <= 0.0)
				{
					PendingT = DrPendingStart;
					return Current;
				}
				PendingT += Dt > 0.0 ? Dt : 0.0;
				if (PendingT >= DrHoldS)
				{
					PendingT = 0.0;
					return Want;
				}
				return Current;
			}

			HornCall HornOnEnter(Stage From, Stage To, bool& bOutSound)
			{
				bOutSound = false;
				const int F = static_cast<int>(From);
				switch (To)
				{
				case Stage::Shadow:
					// The first sighting only: a dragon climbing back out of reach is not news.
					if (From == Stage::None)
					{
						bOutSound = true;
						return HornCall::Sighted;
					}
					break;
				case Stage::Pin:
					if (F < static_cast<int>(Stage::Pin))
					{
						bOutSound = true;
						return HornCall::Converge;
					}
					break;
				case Stage::Close:
				case Stage::Bind:
					// "He is grounded or bound": one Down as the lag first closes; Close -> Bind does not repeat it.
					if (F < static_cast<int>(Stage::Close))
					{
						bOutSound = true;
						return HornCall::Down;
					}
					break;
				case Stage::Fallback:
					bOutSound = true;
					return HornCall::Away;
				default:
					break;
				}
				return HornCall::Count;
			}

			Refusal ThrowScheduler::Check(double Now, int InFlightAtDragon, double YoungestRestraintAgeS, bool bStruggle, bool bCaptive,
				double Bind, bool bCaptureClock, bool bGrounded) const
			{
				constexpr double AirChainLockS = 1.0;
				constexpr double FinishBind = 70.0;    // the Bind stage's threshold: from here one net at a time
				if (bCaptive) return Refusal::Captive;
				if (bStruggle) return Refusal::Struggle;
				if (Bind >= 100.0 || bCaptureClock) return Refusal::Full;
				if (InFlightAtDragon >= T.MaxInFlight || (Bind >= FinishBind && InFlightAtDragon >= 1)) return Refusal::Cap;
				if (Now - LastThrow < T.Stagger) return Refusal::Stagger;
				// On the ground he cannot fly out of the next net, so the lag gives each one time to be seen
				// landing (and fought) before the next: the chain-lock is the difficulty's.
				if (YoungestRestraintAgeS < (bGrounded ? T.GroundChainLockS : AirChainLockS)) return Refusal::FreshSnare;
				if (Now - LastShed < T.MercyS) return Refusal::Mercy;
				return Refusal::None;
			}

			bool HandNetWindow(double DistM, double SpeedMS)
			{
				return DistM <= 55.0 && SpeedMS < 60.0;
			}

			bool ThrowNetWindow(double DistM, bool bGrounded, bool bSwimming, double AglM)
			{
				return DistM <= 14.0 && (bGrounded || bSwimming || AglM < 6.0);
			}

			void MakeRing(const Vec3& DragonPos, double RadiusM, int N, std::vector<SlotCandidate>& Out)
			{
				Out.clear();
				if (N <= 0) return;
				Out.reserve(static_cast<size_t>(N));
				for (int i = 0; i < N; ++i)
				{
					const double A = 2.0 * Pi * i / N;
					SlotCandidate C;
					C.PosM = DragonPos + Vec3(std::cos(A) * RadiusM, std::sin(A) * RadiusM, 0.0);
					Out.push_back(C);
				}
			}

			void ScoreSlots(const Vec3& DragonPos, double DragonFacingYaw, const Vec3& ThrowerPos, double IdealM, std::vector<SlotCandidate>& InOutSlots)
			{
				const Vec3 Facing = DirOfYaw(DragonFacingYaw);
				for (SlotCandidate& C : InOutSlots)
				{
					Vec3 To = C.PosM - DragonPos;
					To.Z = 0.0;
					const Vec3 Dir = Normalised(To);
					const double Rear = (1.0 - Dot(Facing, Dir)) / 2.0;
					const double Near = IdealM > 0.0 ? Clamp(1.0 - Dist2D(ThrowerPos, C.PosM) / IdealM, 0.0, 1.0) : 0.0;
					C.Score = 0.6 * Rear + 0.3 * C.Cover + 0.1 * Near;
				}
				// Best first; stable so equal slots keep ring order (the same thrower picks the same slot).
				std::stable_sort(InOutSlots.begin(), InOutSlots.end(),
					[](const SlotCandidate& A, const SlotCandidate& B) { return A.Score > B.Score; });
			}

			double Accuracy(double Vis, double DistM, double RangeM, double SpeedT, double AimMul)
			{
				const double Falloff = RangeM > 0.0 ? 1.0 - DistM / RangeM : 0.0;
				const double Raw = Clamp(Vis * Falloff * (1.0 - 0.5 * SpeedT) + 0.15, 0.08, 0.95);
				return Clamp(Raw * AimMul, 0.08, 0.95);
			}

			Vec3 LeadThrow(const Vec3& From, double Speed, const Vec3& Target, const Vec3& TargetVel, double Acc, Rng& R, double& OutTti)
			{
				constexpr double G = 9.81;
				constexpr double LeadK = 0.92;              // web lead: a man throws a little behind a moving thing
				constexpr double FallbackTheta = 35.0 * Pi / 180.0;
				const double V = Speed > 0.1 ? Speed : 0.1;

				// Spread first: he throws at where he thinks it is, and then leads that. 0.22 of the range at
				// zero accuracy (playtest round 2: at 0.09 the error was at most 2.2 m at 40 m against a 3.6 m
				// catch sphere, so 47 throws of 48 hit and accuracy was cosmetic).
				const double D0 = Dist(From, Target);
				// (The floor fades in over the last 0.05 of accuracy, so an exact 1.0 - a test's, a probe's - is
				// still on the nose; Accuracy() itself never returns more than 0.95.)
				const double Miss = 1.0 - Clamp(Acc, 0.0, 1.0);
				const double Off = (Miss * AimSpreadK + AimFloorK * Clamp(Miss * 20.0, 0.0, 1.0)) * D0;
				const double OffX = R.Range(-1.0, 1.0) * Off;
				const double OffY = R.Range(-1.0, 1.0) * Off;
				const double OffZ = R.Range(-1.0, 1.0) * Off * 0.6;
				const Vec3 Aimed = Target + Vec3(OffX, OffY, OffZ);

				double Theta = 0.0;
				double Tti = (Aimed - From).Length2D() / V;
				Vec3 Aim = Aimed;
				Vec3 Flat;
				for (int Iter = 0; Iter < 4; ++Iter)
				{
					Aim = Aimed + TargetVel * (Tti * LeadK);
					Flat = Vec3(Aim.X - From.X, Aim.Y - From.Y, 0.0);
					const double Dx = Flat.Length2D();
					const double Dz = Aim.Z - From.Z;
					if (Dx < 1e-6)
					{
						// Straight up or down: no horizontal leg to solve.
						Theta = Dz >= 0.0 ? Pi / 2.0 : -Pi / 2.0;
						Tti = std::fabs(Dz) / V;
						continue;
					}
					const double V2 = V * V;
					const double Disc = V2 * V2 - G * (G * Dx * Dx + 2.0 * Dz * V2);
					Theta = Disc >= 0.0 ? std::atan((V2 - std::sqrt(Disc)) / (G * Dx)) : FallbackTheta;
					Tti = Dx / (V * std::cos(Theta));
				}
				OutTti = Tti;

				const Vec3 Horiz = Normalised(Flat);
				return Vec3(Horiz.X * V * std::cos(Theta), Horiz.Y * V * std::cos(Theta), V * std::sin(Theta));
			}
		}
	}
}
