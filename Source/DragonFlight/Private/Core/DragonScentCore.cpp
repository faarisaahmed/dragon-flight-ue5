#include "Core/DragonScentCore.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Scent
		{
			namespace
			{
				double D2(const Vec3& A, const Vec3& B) { return Dist2D(A, B); }

				/** An exact bounded move toward Target (never overshoots), in the plane; Z follows the target. */
				void MoveToward(Mind& H, const Vec3& Target, double Speed, double Dt)
				{
					const double DX = Target.X - H.Pos.X, DY = Target.Y - H.Pos.Y;
					const double L = std::sqrt(DX * DX + DY * DY);
					if (!(L > 1e-6) || !(Speed > 0.0) || !(Dt > 0.0)) { H.Vel = Vec3(); return; }
					const double Stp = std::min(L, Speed * Dt);
					const double UX = DX / L, UY = DY / L;
					H.Pos.X += UX * Stp;
					H.Pos.Y += UY * Stp;
					H.Pos.Z = Target.Z;
					H.Vel = Vec3(UX * Stp / Dt, UY * Stp / Dt, 0.0);
					if (Stp > 1e-4) H.YawRad = std::atan2(UY, UX);
				}

				void Face(Mind& H, const Vec3& At)
				{
					const double DX = At.X - H.Pos.X, DY = At.Y - H.Pos.Y;
					if (DX * DX + DY * DY > 1e-6) H.YawRad = std::atan2(DY, DX);
				}

				void Enter(Mind& H, Mode M) { if (H.M != M) { H.M = M; H.ModeT = 0.0; } }

				/** Each dog runs a little to one side of the line (Hríð on it, Él right, Þoka left). */
				Vec3 Fan(const Mind& H, const Vec3& From, const Vec3& To, double Spread)
				{
					const double Side = H.Index == 0 ? 0.0 : (H.Index == 1 ? 1.0 : -1.0);
					const double DX = To.X - From.X, DY = To.Y - From.Y;
					const double L = std::sqrt(DX * DX + DY * DY);
					if (L < 1e-6 || Side == 0.0) return To;
					return Vec3(To.X - DY / L * Side * Spread, To.Y + DX / L * Side * Spread, To.Z);
				}

				/** A deterministic ranging loop round a centre (no random source: AutoShots repeat). */
				Vec3 Loop(const Mind& H, const Vec3& Centre, double R, double Period)
				{
					const double A = (H.ModeT / Period) * 2.0 * Pi + H.Index * 2.1;
					return Vec3(Centre.X + std::cos(A) * R, Centre.Y + std::sin(A) * R, Centre.Z);
				}

				void SubStep(Mind& H, const Trail& T, const Senses& S, const HoundParams& P, double Dt, StepOut& Out)
				{
					H.ModeT += Dt;
					const double SpeedMul = P.SpeedMul > 0.0 ? P.SpeedMul : 1.0;
					if (S.bFear && H.M != Mode::Flee) { Enter(H, Mode::Flee); H.FleeT = P.FleeS; }
					if (S.bRecall && H.M != Mode::Flee && H.M != Mode::Heel && H.M != Mode::Recall) Enter(H, Mode::Recall);

					switch (H.M)
					{
					case Mode::Flee:
					{
						H.FleeT -= Dt;
						Vec3 Away = H.Pos - S.Dragon;
						const double L = Away.Length2D();
						Away = L > 1e-3 ? Vec3(Away.X / L, Away.Y / L, 0.0) : Vec3(1.0, 0.0, 0.0);
						MoveToward(H, H.Pos + Away * 30.0, P.GallopSpeed * SpeedMul, Dt);
						Out.Speed = std::max(Out.Speed, P.GallopSpeed * SpeedMul);
						if (H.FleeT <= 0.0) Enter(H, Mode::Recall);
						break;
					}
					case Mode::Heel:
					{
						const double Ang = 2.4 + H.Index * 0.8;
						const Vec3 Spot(S.Handler.X + std::cos(Ang) * 2.5, S.Handler.Y + std::sin(Ang) * 2.5, S.Handler.Z);
						if (D2(H.Pos, Spot) > 1.0) { MoveToward(H, Spot, P.HeelSpeed * SpeedMul * (D2(H.Pos, Spot) > 12.0 ? 2.0 : 1.0), Dt); Out.Speed = std::max(Out.Speed, H.Vel.Length2D()); }
						else H.Vel = Vec3();
						if (S.bCast) Enter(H, Mode::Cast);
						break;
					}
					case Mode::Recall:
					{
						MoveToward(H, S.Handler, P.TrackSpeed * SpeedMul, Dt);
						Out.Speed = std::max(Out.Speed, H.Vel.Length2D());
						if (D2(H.Pos, S.Handler) < 4.0) { Enter(H, Mode::Heel); H.OnSeq = 0; H.ScentNow = 0.0; }
						break;
					}
					case Mode::Cast:
					{
						Out.bSniffing = true;
						const int Idx = Acquire(H, T, S, P, false);
						if (Idx >= 0)
						{
							H.OnSeq = T.At(Idx).Seq;
							Enter(H, Mode::Track);
							break;
						}
						MoveToward(H, Loop(H, S.Handler, 26.0 + 8.0 * H.Index, 20.0), P.CastSpeed * SpeedMul, Dt);
						Out.Speed = std::max(Out.Speed, H.Vel.Length2D());
						break;
					}
					case Mode::Track:
					{
						if (S.bDragonOnFeet && D2(H.Pos, S.Dragon) < P.BayR)
						{
							Enter(H, Mode::Bay);
							Out.bStartedBay = true;
							break;
						}
						int I = T.IndexOfSeq(H.OnSeq);
						if (I < 0) { Enter(H, Mode::Lost); Out.bLostRun = true; break; }
						// Cut the corners: a dog runs the line, not each footprint. Skip ahead while the next point
						// (same run) is no farther than the one it is running to.
						while (I + 1 < T.Num() && !T.At(I + 1).bBreakBefore && D2(H.Pos, T.At(I + 1).Pos) <= D2(H.Pos, T.At(I).Pos)) ++I;
						const Point& Pt = T.At(I);
						H.OnSeq = Pt.Seq;
						const double Sc = Trail::ScentOf(Pt, S.Now, S.Rain01) * (P.ScentMul > 0.0 ? P.ScentMul : 1.0);
						H.ScentNow = std::min(1.0, Sc);
						if (Sc < P.MinScent) { Enter(H, Mode::Lost); Out.bLostRun = true; break; }
						if (D2(H.Pos, Pt.Pos) < P.ReachM)
						{
							H.LastSeq = Pt.Seq;
							if (I + 1 < T.Num())
							{
								if (T.At(I + 1).bBreakBefore) { Enter(H, Mode::Lost); Out.bLostRun = true; break; }
								H.OnSeq = T.At(I + 1).Seq;
							}
							else
							{
								// The head of the line: he stood here a moment ago. Nose down, round and round.
								Out.bSniffing = true;
								MoveToward(H, Loop(H, Pt.Pos, 6.0, 6.0), P.CastSpeed * SpeedMul, Dt);
								if (!S.bDragonOnFeet && H.ModeT > 4.0) { Enter(H, Mode::Lost); Out.bLostRun = true; }
								break;
							}
						}
						const bool bHot = S.Now - Pt.T < P.HotH;
						const double Sp = (bHot ? P.GallopSpeed : P.TrackSpeed) * SpeedMul;
						Out.bSniffing = !bHot;
						MoveToward(H, Fan(H, H.Pos, Pt.Pos, std::min(3.0, D2(H.Pos, Pt.Pos) * 0.2)), Sp, Dt);
						Out.Speed = std::max(Out.Speed, H.Vel.Length2D());
						break;
					}
					case Mode::Bay:
					{
						const double D = D2(H.Pos, S.Dragon);
						if (!S.bDragonOnFeet || D > P.BayR * 1.5)
						{
							// He went up, or broke away: back on the line from where it stands (or lose it).
							int Best = -1;
							for (int k = T.Num() - 1; k >= 0 && k >= T.Num() - 400; --k)
								if (D2(H.Pos, T.At(k).Pos) < 40.0 && Trail::ScentOf(T.At(k), S.Now, S.Rain01) * P.ScentMul >= P.MinScent) { Best = k; break; }
							if (Best >= 0 && S.bDragonOnFeet) { H.OnSeq = T.At(Best).Seq; Enter(H, Mode::Track); }
							else { if (Best >= 0) H.LastSeq = T.At(Best).Seq; Enter(H, Mode::Lost); Out.bLostRun = true; }
							break;
						}
						Out.bBaying = true;
						// Hold him at bay: never closer than HoldMinR, never farther than HoldMaxR. No bite, ever.
						const double Want = D < P.HoldMinR ? P.HoldMinR + 1.0 : (D > P.HoldMaxR ? P.HoldMaxR - 1.0 : D);
						if (std::fabs(Want - D) > 0.25)
						{
							Vec3 Dir = H.Pos - S.Dragon;
							const double L = Dir.Length2D();
							Dir = L > 1e-3 ? Vec3(Dir.X / L, Dir.Y / L, 0.0) : Vec3(std::cos(H.Index * 2.1), std::sin(H.Index * 2.1), 0.0);
							const Vec3 Spot(S.Dragon.X + Dir.X * Want, S.Dragon.Y + Dir.Y * Want, H.Pos.Z);
							MoveToward(H, Spot, P.GallopSpeed * SpeedMul, Dt);
							Out.Speed = std::max(Out.Speed, H.Vel.Length2D());
						}
						else H.Vel = Vec3();
						Face(H, S.Dragon);
						break;
					}
					case Mode::Lost:
					{
						Out.bSniffing = true;
						const int Idx = Acquire(H, T, S, P, true);
						if (Idx >= 0) { H.OnSeq = T.At(Idx).Seq; Enter(H, Mode::Track); break; }
						const int L = T.IndexOfSeq(H.LastSeq);
						const Vec3 Centre = L >= 0 ? T.At(L).Pos : H.Pos;
						MoveToward(H, Loop(H, Centre, 10.0 + 4.0 * H.Index + std::min(20.0, H.ModeT), 9.0), P.CastSpeed * SpeedMul, Dt);
						Out.Speed = std::max(Out.Speed, H.Vel.Length2D());
						if (H.ModeT > P.LostCastS) { ++H.Breaks; Out.bGaveUp = true; Enter(H, Mode::Recall); }
						break;
					}
					default: Enter(H, Mode::Heel); break;
					}
				}
			}

			const char* ModeName(Mode M)
			{
				switch (M)
				{
				case Mode::Heel: return "heel";
				case Mode::Cast: return "cast";
				case Mode::Track: return "track";
				case Mode::Bay: return "bay";
				case Mode::Lost: return "lost";
				case Mode::Recall: return "recall";
				case Mode::Flee: return "flee";
				default: return "?";
				}
			}

			double TrackLifeH(Ground G)
			{
				switch (G)
				{
				case Ground::Snow: return 6.0;
				case Ground::Moor: return 3.0;
				case Ground::Sand: return 2.0;
				case Ground::Grass: case Ground::Bracken: return 1.0;
				default: return 0.0;
				}
			}

			double GroundScentMul(Ground G) { return G == Ground::Water ? 0.0 : (G == Ground::Rock ? 0.25 : 1.0); }

			void Trail::Clear()
			{
				for (Point& P : Ring) P = Point();
				Head = 0; Count = 0; NextSeq = 1; bBroken = true; bHaveLast = false;
			}

			void Trail::Lay(const Vec3& PosM, double T, Ground G, bool bWet, PointKind Kind)
			{
				if (!std::isfinite(PosM.X) || !std::isfinite(PosM.Y) || !std::isfinite(T)) return;
				if (G == Ground::Water) { bBroken = true; return; }   // a burn waded, a lake dived: nothing to follow
				if (bHaveLast && D2(PosM, LastPos) > BreakGapM) bBroken = true;
				Point P;
				P.Pos = PosM; P.T = T; P.G = G; P.Kind = Kind; P.Seq = NextSeq++;
				P.Strength = static_cast<float>((bWet ? 0.4 : 1.0) * GroundScentMul(G));
				P.bBreakBefore = bBroken;
				Ring[static_cast<size_t>(Head)] = P;
				Head = (Head + 1) % TrailSize;
				Count = std::min(Count + 1, TrailSize);
				bBroken = false;
				bHaveLast = true;
				LastPos = PosM;
			}

			int Trail::IndexOfSeq(uint32_t Seq) const
			{
				if (Seq == 0 || Count == 0) return -1;
				const uint32_t First = At(0).Seq;
				if (Seq < First || Seq > At(Count - 1).Seq) return -1;
				const int I = static_cast<int>(Seq - First);
				return (I < Count && At(I).Seq == Seq) ? I : -1;
			}

			double Trail::ScentOf(const Point& P, double Now, double Rain01)
			{
				if (P.Seq == 0) return 0.0;
				const double Age = std::max(0.0, Now - P.T);
				const double Decay = 1.0 + 2.0 * Clamp(Rain01, 0.0, 1.0);   // x3 in steady rain
				return P.Strength * std::pow(0.5, Age * Decay / HalfLifeH);
			}

			bool Trail::TrackVisible(const Point& P, double Now, double Rain01)
			{
				const double Life = TrackLifeH(P.G) / (1.0 + 2.0 * Clamp(Rain01, 0.0, 1.0));
				return P.Seq != 0 && Life > 0.0 && Now - P.T < Life;
			}

			bool InScentCone(const Vec3& HoundM, const Vec3& PtM, const Vec3& WindTo, double WindSpeed, double UpwindR, double DownwindR)
			{
				const double DX = HoundM.X - PtM.X, DY = HoundM.Y - PtM.Y;
				const double D = std::sqrt(DX * DX + DY * DY);
				if (D <= UpwindR) return true;
				if (D > DownwindR || WindSpeed < 0.5) return false;
				const double WL = std::sqrt(WindTo.X * WindTo.X + WindTo.Y * WindTo.Y);
				if (WL < 1e-6) return false;
				// The scent drifts with the wind: the hound must lie within ~35 degrees downwind of the point,
				// and the cone reaches farther in a steadier wind (full reach from 4 m/s).
				const double Cos = (DX * WindTo.X + DY * WindTo.Y) / (D * WL);
				const double Reach = DownwindR * Clamp(WindSpeed / 4.0, 0.25, 1.0);
				return Cos > 0.82 && D <= Reach;
			}

			int Acquire(const Mind& H, const Trail& T, const Senses& S, const HoundParams& P, bool bGroundOnly)
			{
				const double Min = P.MinScent / (P.ScentMul > 0.0 ? P.ScentMul : 1.0);
				// Newest first (the freshest line it can own wins); 600 points is ~2.4 km of walking.
				for (int k = T.Num() - 1; k >= 0 && k >= T.Num() - 600; --k)
				{
					const Point& Pt = T.At(k);
					if (bGroundOnly && Pt.Seq <= H.LastSeq) break;
					const double Sc = Trail::ScentOf(Pt, S.Now, S.Rain01);
					if (Sc < Min) continue;
					const bool bIn = bGroundOnly ? D2(H.Pos, Pt.Pos) <= P.LostSniffR
						: InScentCone(H.Pos, Pt.Pos, S.WindTo, S.WindSpeed, P.UpwindR, P.DownwindR);
					if (bIn) return k;
				}
				return -1;
			}

			void Step(Mind& H, const Trail& T, const Senses& S, const HoundParams& P, double Dt, StepOut& Out)
			{
				Out = StepOut();
				if (!std::isfinite(Dt) || Dt <= 0.0) return;
				if (!std::isfinite(H.Pos.X) || !std::isfinite(H.Pos.Y)) { H.Pos = S.Handler; H.Vel = Vec3(); Enter(H, Mode::Heel); }
				double Left = std::min(Dt, 5.0);
				while (Left > 1e-9)
				{
					const double D = std::min(0.25, Left);
					Left -= D;
					SubStep(H, T, S, P, D, Out);
				}
			}

			void Ribbon(const Trail& T, double Now, double Rain01, double MaxDistM, const Vec3& From, std::vector<RibbonPoint>& Out)
			{
				Out.clear();
				bool bPrev = false;
				for (int k = 0; k < T.Num(); ++k)
				{
					const Point& Pt = T.At(k);
					const double Sc = Trail::ScentOf(Pt, Now, Rain01);
					const bool bIn = Sc >= 0.02 && D2(Pt.Pos, From) <= MaxDistM;
					if (!bIn) { bPrev = false; continue; }
					RibbonPoint R;
					R.Pos = Pt.Pos;
					R.Alpha = static_cast<float>(std::min(1.0, Sc));
					R.bStart = !bPrev || Pt.bBreakBefore;
					Out.push_back(R);
					bPrev = true;
				}
			}
		}
	}
}
