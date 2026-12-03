#include "Core/DragonFalconCore.h"
#include "Core/DragonHuntCore.h"

#include <algorithm>
#include <cmath>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Falcon
		{
			namespace
			{
				constexpr double SubStep = 0.1;

				bool Finite(const Vec3& V) { return std::isfinite(V.X) && std::isfinite(V.Y) && std::isfinite(V.Z); }

				/** The wanted velocity toward a point at a speed, slowing in the last few metres (arrival). */
				Vec3 Seek(const Vec3& From, const Vec3& To, double Speed, double SlowR)
				{
					const Vec3 D = To - From;
					const double L = D.Length();
					if (!(L > 1e-6)) return Vec3();
					const double S = SlowR > 1e-6 ? Speed * std::min(1.0, L / SlowR) : Speed;
					return D * (S / L);
				}

				/** Keep a target point above the ground and under the cloud base. */
				Vec3 Clamp_(const Vec3& T, const Senses& S, const Params& P)
				{
					Vec3 R = T;
					R.Z = std::max(R.Z, S.GroundZ + P.MinAglM);
					R.Z = std::min(R.Z, S.CloudBaseM - P.CloudHoldM);
					return R;
				}

				void Enter(Mind& F, Mode M) { F.M = M; F.ModeT = 0.0; }
			}

			const char* ModeName(Mode M)
			{
				switch (M)
				{
				case Mode::Block: return "block";
				case Mode::Climb: return "climb";
				case Mode::Mark: return "mark";
				case Mode::Lost: return "lost";
				case Mode::Return: return "return";
				case Mode::Flushed: return "flushed";
				default: return "?";
				}
			}

			bool CanSee(const Mind& F, const Senses& S, const Params& P)
			{
				if (F.M == Mode::Block || F.M == Mode::Flushed) return false;
				const double D = Dist(F.Pos, S.Dragon);
				if (!(D < P.SightR)) return false;
				if (S.bDragonInCloud && D > P.CloudVisR) return false;
				if (S.SmokeAtDragon01 > 0.5 && D > P.SmokeVisR) return false;
				if (D > S.FogVisM) return false;
				if (S.bDragonUnderCanopy && D > P.CanopyVisR) return false;
				return true;
			}

			void Hood(Mind& F, const Vec3& Home)
			{
				F.Pos = Home;
				F.Vel = Vec3();
				Enter(F, Mode::Block);
				F.UnseenS = 0.0;
				F.Losses = 0;
			}

			void Step(Mind& F, const Senses& S, const Params& P, double Dt, StepOut& Out)
			{
				Out = StepOut();
				if (!(Dt > 0.0) || !std::isfinite(Dt)) return;
				Dt = std::min(Dt, 2.0);
				if (!Finite(F.Pos) || !Finite(F.Vel)) { F.Pos = S.Home; F.Vel = Vec3(); Enter(F, Mode::Return); }

				// Events that act once per frame (before the sub-steps).
				F.RestLeft = std::max(0.0, F.RestLeft - Dt);
				if (F.M != Mode::Block && F.M != Mode::Flushed && S.SparkBurstDistM < P.FlushR && S.SparkBurstDistM > P.FlushMinR)
				{
					Enter(F, Mode::Flushed);
					F.RestLeft = P.RestS;
					Out.bFlushed = true;
				}
				if (S.bRecall && F.M != Mode::Block && F.M != Mode::Flushed && F.M != Mode::Return) Enter(F, Mode::Return);
				if (F.M == Mode::Block && S.bLaunch && F.RestLeft <= 0.0)
				{
					Enter(F, Mode::Climb);
					F.Losses = 0;
					F.UnseenS = 0.0;
					F.LastSeen = S.Dragon;
					F.bEverSeen = false;
					F.Vel = Vec3(0.0, 0.0, 6.0);   // off the fist: up first
				}

				double T = Dt;
				while (T > 1e-9)
				{
					const double H = std::min(SubStep, T);
					T -= H;
					F.ModeT += H;
					if (F.M == Mode::Block)
					{
						F.Pos = S.Home;
						F.Vel = Vec3();
						continue;
					}
					const bool bSee = CanSee(F, S, P);
					if (bSee) { F.LastSeen = S.Dragon; F.UnseenS = 0.0; F.bEverSeen = true; }
					else F.UnseenS += H;
					Out.bSees = bSee;

					Vec3 Want;
					double K = P.SteerK;
					switch (F.M)
					{
					case Mode::Climb:
					{
						// up and out toward him; she has him once she is within the circle's reach and sees him
						const Vec3 Tgt = Clamp_(F.LastSeen + Vec3(0.0, 0.0, P.WaitOnAboveM), S, P);
						Want = Seek(F.Pos, Tgt, P.ChaseSpeed, 20.0);
						if (bSee && Dist(F.Pos, Tgt) < P.WaitOnR * 2.5) Enter(F, Mode::Mark);
						else if (F.ModeT > 8.0 && F.UnseenS > P.LoseS) { Enter(F, Mode::Lost); ++F.Losses; Out.bLostHim = true; }
						Out.bFlap = true;
						break;
					}
					case Mode::Mark:
					{
						if (F.UnseenS > P.LoseS) { Enter(F, Mode::Lost); ++F.Losses; Out.bLostHim = true; Want = F.Vel; break; }
						// waiting on: a circle over where he is (or was), led a little by his velocity
						const double OmegaR = P.CruiseSpeed / std::max(10.0, P.WaitOnR);
						F.OrbitPhase = WrapAngle(F.OrbitPhase + OmegaR * H);
						const Vec3 Lead = F.LastSeen + (bSee ? S.DragonVel * 1.5 : Vec3());
						const Vec3 OnCircle = Lead + Vec3(std::cos(F.OrbitPhase) * P.WaitOnR, std::sin(F.OrbitPhase) * P.WaitOnR, P.WaitOnAboveM);
						const Vec3 Tgt = Clamp_(OnCircle, S, P);
						const double Below = F.Pos.Z - Tgt.Z;
						const double Spd = Dist(F.Pos, Tgt) > P.WaitOnR * 2.0 ? (Below > 30.0 ? P.StoopSpeed : P.ChaseSpeed) : P.CruiseSpeed;
						Want = Seek(F.Pos, Tgt, Spd, 0.0);
						Out.bFlap = Spd >= P.ChaseSpeed && Below <= 30.0;
						Out.bMarking = bSee;
						break;
					}
					case Mode::Lost:
					{
						if (bSee) { Enter(F, Mode::Mark); Want = F.Vel; break; }
						if (F.ModeT > P.LostSearchS) { Enter(F, Mode::Return); Out.bGaveUp = true; Want = F.Vel; break; }
						// ringing up over where she lost him: a wider, higher circle
						const double R = P.WaitOnR * 1.6;
						F.OrbitPhase = WrapAngle(F.OrbitPhase + (P.CruiseSpeed / R) * H);
						const Vec3 Tgt = Clamp_(F.LastSeen + Vec3(std::cos(F.OrbitPhase) * R, std::sin(F.OrbitPhase) * R, P.WaitOnAboveM * 2.0), S, P);
						Want = Seek(F.Pos, Tgt, P.CruiseSpeed, 0.0);
						Out.bFlap = false;
						break;
					}
					case Mode::Return:
					case Mode::Flushed:
					{
						const double Spd = F.M == Mode::Flushed ? P.ChaseSpeed : P.CruiseSpeed;
						const double D = Dist(F.Pos, S.Home);
						Vec3 Tgt = S.Home;
						if (D > 60.0) Tgt.Z = std::max(Tgt.Z, S.GroundZ + P.MinAglM);   // high until she is near
						Want = Seek(F.Pos, Tgt, Spd, 25.0);
						K = D < 40.0 ? P.SteerK * 2.5 : P.SteerK;
						Out.bFlap = true;
						if (D < P.HomeR)
						{
							Out.bHome = true;
							Hood(F, S.Home);
							continue;
						}
						break;
					}
					default: Want = Vec3(); break;
					}
					const Vec3 V0 = F.Vel;
					const double A = std::exp(-K * H);
					const double I = K > 1e-9 ? (1.0 - A) / K : H;
					F.Vel = Want + (V0 - Want) * A;
					F.Pos = F.Pos + Want * H + (V0 - Want) * I;
					// never below the ground (an arrival at the fist is the only way down)
					if (F.M != Mode::Return && F.M != Mode::Flushed && F.Pos.Z < S.GroundZ + 2.0) { F.Pos.Z = S.GroundZ + 2.0; if (F.Vel.Z < 0.0) F.Vel.Z = 0.0; }
				}
				Out.Speed = F.Vel.Length();
				// bank from the turn: lateral acceleration over g (a circling bird leans into the circle)
				if (F.M == Mode::Mark || F.M == Mode::Lost)
				{
					const double R = F.M == Mode::Mark ? P.WaitOnR : P.WaitOnR * 1.6;
					Out.Bank = std::atan2(Out.Speed * Out.Speed / std::max(10.0, R), 9.81);
				}
			}
		}
	}
}
