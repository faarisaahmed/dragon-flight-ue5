#include "Core/DragonTrapCore.h"
#include "Core/DragonHuntCore.h"

#include <algorithm>
#include <cmath>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Trap
		{
			double CurtainBind(double SpeedMS)
			{
				if (!(SpeedMS >= 0.0) || SpeedMS > CurtainTearMS) return 0.0;
				return 20.0 + 0.35 * SpeedMS;
			}

			bool CrossesDropNet(const DropNet& N, const Vec3& From, const Vec3& To)
			{
				if (N.bDropped || N.bBurnt) return false;
				const double Z = N.Centre.Z + N.HangM;
				// the net's plane: he must pass down through Z (a plunge), or be under it inside the square (low through)
				const double C = std::cos(-N.YawRad), S = std::sin(-N.YawRad);
				auto Inside = [&](const Vec3& P)
				{
					const double DX = P.X - N.Centre.X, DY = P.Y - N.Centre.Y;
					const double LX = DX * C - DY * S, LY = DX * S + DY * C;
					return std::fabs(LX) <= N.SizeM * 0.5 && std::fabs(LY) <= N.SizeM * 0.5;
				};
				if (From.Z >= Z && To.Z < Z)
				{
					const double T = (From.Z - Z) / std::max(1e-9, From.Z - To.Z);
					return Inside(Lerp(From, To, T));
				}
				// low through the hanging sheet's edge: under it, entering the square from outside
				if (To.Z < Z && To.Z > N.Centre.Z - 0.5 && Inside(To) && !Inside(From)) return true;
				return false;
			}

			bool CrossesCurtain(const Curtain& Cu, const Vec3& From, const Vec3& To, Vec3* OutAt)
			{
				if (Cu.bTorn || Cu.bBurnt) return false;
				// the vertical plane through A-B: signed side of From and To
				const double NX = -(Cu.B.Y - Cu.A.Y), NY = Cu.B.X - Cu.A.X;
				const double SF = (From.X - Cu.A.X) * NX + (From.Y - Cu.A.Y) * NY;
				const double ST = (To.X - Cu.A.X) * NX + (To.Y - Cu.A.Y) * NY;
				if ((SF > 0.0) == (ST > 0.0) || SF == ST) return false;
				const double T = SF / (SF - ST);
				const Vec3 P = Lerp(From, To, T);
				const double L2 = NX * NX + NY * NY;
				if (L2 < 1e-9) return false;
				const double U = ((P.X - Cu.A.X) * (Cu.B.X - Cu.A.X) + (P.Y - Cu.A.Y) * (Cu.B.Y - Cu.A.Y)) / L2;
				if (U < 0.0 || U > 1.0) return false;
				const double Base = 0.5 * (Cu.A.Z + Cu.B.Z);
				if (P.Z < Base + Cu.Z0 || P.Z > Base + Cu.Z1) return false;
				if (OutAt) *OutAt = P;
				return true;
			}

			double GlintAt(const Vec3& NetAt, const Vec3& Eye, double SunElevDeg, double SunYawRad)
			{
				// low sun (0-12 degrees) behind the net from the eye: the wet cords flash
				if (SunElevDeg < -2.0 || SunElevDeg > 25.0) return 0.0;
				const double Low = 1.0 - Smoothstep(SunElevDeg, 8.0, 25.0);
				const Vec3 ToNet = Normalised(Vec3(NetAt.X - Eye.X, NetAt.Y - Eye.Y, 0.0));
				const Vec3 Sun(std::cos(SunYawRad), std::sin(SunYawRad), 0.0);
				const double Back = Clamp(Dot(ToNet, Sun), 0.0, 1.0);   // looking toward the sun across the net
				return Clamp(Low * (0.35 + 0.65 * Back), 0.0, 1.0);
			}

			const char* FrameStateName(FrameState S)
			{
				switch (S)
				{
				case FrameState::Idle: return "idle";
				case FrameState::Winding: return "winding";
				case FrameState::Loosed: return "loosed";
				case FrameState::Reloading: return "reloading";
				case FrameState::Jammed: return "jammed";
				default: return "?";
				}
			}

			Vec3 Lead(const Vec3& From, const Vec3& To, const Vec3& Vel, double Speed, double* OutTti)
			{
				// |To + Vel t - From| = Speed t  ->  (V.V - s^2) t^2 + 2 D.V t + D.D = 0
				const Vec3 D = To - From;
				const double A = Dot(Vel, Vel) - Speed * Speed;
				const double B = 2.0 * Dot(D, Vel);
				const double C = Dot(D, D);
				double T = -1.0;
				if (std::fabs(A) < 1e-6) T = B < -1e-9 ? -C / B : -1.0;
				else
				{
					const double Disc = B * B - 4.0 * A * C;
					if (Disc >= 0.0)
					{
						const double R = std::sqrt(Disc);
						const double T1 = (-B - R) / (2.0 * A), T2 = (-B + R) / (2.0 * A);
						T = std::min(T1, T2) > 0.0 ? std::min(T1, T2) : std::max(T1, T2);
					}
				}
				if (!(T > 0.0) || !std::isfinite(T)) T = D.Length() / std::max(1.0, Speed);   // cannot catch him: aim where he is
				if (OutTti) *OutTti = T;
				const Vec3 Aim = To + Vel * T;
				return Normalised(Aim - From) * Speed;
			}

			void StepFrame(Frame& F, const FrameSenses& S, const FrameParams& P, double Dt, std::vector<Shot>& Out)
			{
				if (!(Dt > 0.0) || !std::isfinite(Dt)) return;
				F.T += Dt;
				const double D = Dist(F.Pos, S.Dragon);
				const bool bInRange = D <= P.RangeM && D >= P.MinRangeM;
				const bool bSees = bInRange && S.bLos;
				if (bSees) F.YawRad = std::atan2(S.Dragon.Y - F.Pos.Y, S.Dragon.X - F.Pos.X);
				switch (F.S)
				{
				case FrameState::Idle:
					if (F.bArmed && (bSees || (F.bCued && bInRange))) { F.S = FrameState::Winding; F.T = 0.0; F.NoLosT = 0.0; }
					break;
				case FrameState::Winding:
					if (!bSees && !F.bCued) F.NoLosT += Dt; else F.NoLosT = 0.0;
					if (F.NoLosT > P.LoseLosS || !bInRange) { F.S = FrameState::Idle; F.T = 0.0; break; }   // let down
					if (F.T >= P.WindS && bSees)
					{
						Shot Sh;
						Sh.From = F.Pos;
						Sh.Target = S.Dragon;
						Sh.Vel = Lead(F.Pos, S.Dragon, S.DragonVel, P.NetSpeed, &Sh.Tti);
						Out.push_back(Sh);
						if (S.bBracketing)
						{
							// the partner throws at the side he would roll to (perpendicular to his course, alternating)
							const Vec3 H = Normalised(Vec3(S.DragonVel.X, S.DragonVel.Y, 0.0));
							const Vec3 Side(-H.Y, H.X, 0.0);
							Shot B2 = Sh;
							B2.bPartner = true;
							const double Sign = (static_cast<int>(F.T * 10.0) & 1) ? 1.0 : -1.0;
							B2.Target = S.Dragon + Side * (P.LeadOffsetM * Sign);
							B2.Vel = Lead(F.Pos, B2.Target, S.DragonVel, P.NetSpeed, &B2.Tti);
							Out.push_back(B2);
						}
						F.S = FrameState::Loosed;
						F.T = 0.0;
						F.bCued = false;
					}
					break;
				case FrameState::Loosed:
					if (F.T > 0.6) { F.S = FrameState::Reloading; F.T = 0.0; }
					break;
				case FrameState::Reloading:
					if (F.T >= P.ReloadS) { F.S = FrameState::Idle; F.T = 0.0; }
					break;
				case FrameState::Jammed:
					if (F.T >= P.JamS) { F.S = FrameState::Idle; F.T = 0.0; }
					break;
				default: break;
				}
			}

			bool SparkFrame(Frame& F, const Vec3& P, const FrameParams& Prm)
			{
				(void)Prm;
				if (Dist(F.Pos, P) > 5.0) return false;
				F.S = FrameState::Jammed;
				F.T = 0.0;
				F.bCued = false;
				return true;
			}

			bool InsideRing(const Ring& R, const Vec3& DragonPos, double DragonAglM)
			{
				if (R.bSprung || R.bCut) return false;
				return DragonAglM < 4.0 && Dist2D(DragonPos, R.Centre) < R.RadiusM;
			}

			bool AtTether(const Ring& R, const Vec3& StakePos, const Vec3& DragonPos, double DragonAglM)
			{
				if (R.bSprung || R.bCut) return false;
				return DragonAglM < 3.0 && Dist2D(DragonPos, StakePos) < 5.0;
			}

			void DryHide(Hide& H, double Sun01, double WindMS, double Hours)
			{
				if (!(Hours > 0.0)) return;
				// a soaked hide is dry in ~4 h of full sun, ~6 h of a stiff wind; exact exponential drying
				const double K = 0.45 * Clamp(Sun01, 0.0, 1.0) + 0.03 * Clamp(WindMS, 0.0, 20.0);
				H.Wet01 = Clamp(H.Wet01 * std::exp(-K * Hours), 0.0, 1.0);
			}

			bool HideTakesSpark(const Hide& H, const Vec3& P)
			{
				return H.Wet01 > 0.35 && Dist(H.Pos, P) < 3.5;
			}
		}
	}
}
