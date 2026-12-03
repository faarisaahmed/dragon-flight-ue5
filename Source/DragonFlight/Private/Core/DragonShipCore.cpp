#include "Core/DragonShipCore.h"
#include "Core/DragonHuntCore.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <queue>
#include <unordered_map>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Ship
		{
			const char* KindName(Kind K)
			{
				switch (K)
				{
				case Kind::NetKnarr: return "net_knarr";
				case Kind::HarpoonFaering: return "harpoon_faering";
				case Kind::SupplyKnarr: return "supply_knarr";
				case Kind::WordBoat: return "word_boat";
				default: return "?";
				}
			}

			Params ParamsFor(Kind K)
			{
				Params P;
				switch (K)
				{
				case Kind::NetKnarr:       P.CruiseSpeed = 5.5; P.MaxSpeed = 7.5; P.Accel = 0.35; P.TurnRadius = 60.0; P.MinTurnRate = 0.03; P.MinDepthM = 3.0; P.ProbeM = 60.0; break;
				case Kind::SupplyKnarr:    P.CruiseSpeed = 6.0; P.MaxSpeed = 8.0; P.Accel = 0.3; P.TurnRadius = 70.0; P.MinTurnRate = 0.03; P.MinDepthM = 3.0; P.ProbeM = 60.0; break;
				case Kind::HarpoonFaering: P.CruiseSpeed = 4.5; P.MaxSpeed = 6.5; P.Accel = 0.8; P.TurnRadius = 25.0; P.MinTurnRate = 0.25; P.MinDepthM = 1.0; P.ProbeM = 20.0; break;
				case Kind::WordBoat:       P.CruiseSpeed = 3.2; P.MaxSpeed = 4.0; P.Accel = 0.6; P.TurnRadius = 18.0; P.MinTurnRate = 0.3; P.MinDepthM = 0.8; P.ProbeM = 15.0; break;
				default: break;
				}
				return P;
			}

			bool ClearLine(const Vec3& A, const Vec3& B, double MinDepth, const DepthFn& Depth, double StepM)
			{
				const double L = Dist2D(A, B);
				const int N = std::max(1, static_cast<int>(std::ceil(L / std::max(1.0, StepM))));
				for (int i = 0; i <= N; ++i)
				{
					const double T = static_cast<double>(i) / N;
					if (Depth(A.X + (B.X - A.X) * T, A.Y + (B.Y - A.Y) * T) < MinDepth) return false;
				}
				return true;
			}

			bool PlanRoute(const Vec3& A, const Vec3& B, double MinDepth, const DepthFn& Depth, std::vector<Vec3>& Out, double CellM, double PadM)
			{
				Out.clear();
				if (Depth(B.X, B.Y) < MinDepth) return false;
				if (ClearLine(A, B, MinDepth, Depth)) { Out.push_back(B); return true; }
				const double X0 = std::min(A.X, B.X) - PadM, Y0 = std::min(A.Y, B.Y) - PadM;
				const int NX = static_cast<int>(std::ceil((std::max(A.X, B.X) + PadM - X0) / CellM)) + 1;
				const int NY = static_cast<int>(std::ceil((std::max(A.Y, B.Y) + PadM - Y0) / CellM)) + 1;
				if (NX * NY > 250000) return false;
				auto Idx = [NX](int I, int J) { return J * NX + I; };
				auto Centre = [&](int I, int J) { return Vec3(X0 + I * CellM, Y0 + J * CellM, 0.0); };
				std::vector<signed char> Wet(static_cast<size_t>(NX * NY), -1);
				auto IsWet = [&](int I, int J) -> bool
				{
					if (I < 0 || J < 0 || I >= NX || J >= NY) return false;
					signed char& W = Wet[static_cast<size_t>(Idx(I, J))];
					if (W < 0) { const Vec3 C = Centre(I, J); W = Depth(C.X, C.Y) >= MinDepth ? 1 : 0; }
					return W == 1;
				};
				const int SI = static_cast<int>(std::lround((A.X - X0) / CellM)), SJ = static_cast<int>(std::lround((A.Y - Y0) / CellM));
				const int GI = static_cast<int>(std::lround((B.X - X0) / CellM)), GJ = static_cast<int>(std::lround((B.Y - Y0) / CellM));
				std::vector<double> G(static_cast<size_t>(NX * NY), 1e18);
				std::vector<int> From(static_cast<size_t>(NX * NY), -1);
				using QE = std::pair<double, int>;
				std::priority_queue<QE, std::vector<QE>, std::greater<QE>> Open;
				const int S = Idx(std::clamp(SI, 0, NX - 1), std::clamp(SJ, 0, NY - 1));
				const int Goal = Idx(std::clamp(GI, 0, NX - 1), std::clamp(GJ, 0, NY - 1));
				G[static_cast<size_t>(S)] = 0.0;
				Open.push({ 0.0, S });
				int Found = -1, Expanded = 0;
				while (!Open.empty() && Expanded < 200000)
				{
					const QE Top = Open.top(); Open.pop();
					const int C = Top.second;
					const int CI = C % NX, CJ = C / NX;
					if (C == Goal) { Found = C; break; }
					++Expanded;
					for (int dj = -1; dj <= 1; ++dj)
						for (int di = -1; di <= 1; ++di)
						{
							if (!di && !dj) continue;
							const int NI = CI + di, NJ = CJ + dj;
							if (!IsWet(NI, NJ)) continue;
							if (di && dj && (!IsWet(CI + di, CJ) || !IsWet(CI, CJ + dj))) continue;   // no corner-cutting past rock
							const int N = Idx(NI, NJ);
							const double Ng = G[static_cast<size_t>(C)] + CellM * ((di && dj) ? 1.41421356 : 1.0);
							if (Ng < G[static_cast<size_t>(N)])
							{
								G[static_cast<size_t>(N)] = Ng;
								From[static_cast<size_t>(N)] = C;
								const double H = std::hypot((NI - GI) * CellM, (NJ - GJ) * CellM);
								Open.push({ Ng + H, N });
							}
						}
				}
				if (Found < 0) return false;
				std::vector<Vec3> Cells;
				for (int C = Found; C >= 0 && C != S; C = From[static_cast<size_t>(C)]) Cells.push_back(Centre(C % NX, C / NX));
				std::reverse(Cells.begin(), Cells.end());
				// string-pull: keep a point only when the straight line past it would cross shallows
				Vec3 Cur = A;
				size_t k = 0;
				while (k < Cells.size())
				{
					size_t Far = k;
					for (size_t m = k; m < Cells.size(); ++m) if (ClearLine(Cur, Cells[m], MinDepth, Depth)) Far = m;
					Out.push_back(Cells[Far]);
					Cur = Cells[Far];
					k = Far + 1;
				}
				if (Out.empty() || Dist2D(Out.back(), B) > 1.0) Out.push_back(B);
				return true;
			}

			void Step(Boat& B, const Params& P, const DepthFn& Depth, double Dt, StepOut& Out)
			{
				Out = StepOut();
				if (!(Dt > 0.0) || !std::isfinite(Dt)) return;
				if (!std::isfinite(B.Pos.X) || !std::isfinite(B.Pos.Y) || !std::isfinite(B.Yaw) || !std::isfinite(B.Speed)) { B.Speed = 0.0; return; }
				Dt = std::min(Dt, 5.0);
				double T = Dt;
				while (T > 1e-9)
				{
					const double H = std::min(0.25, T);
					T -= H;
					double Want = 0.0;
					double TurnRate = 0.0;
					if (!B.bArrived && B.Next < static_cast<int>(B.Route.size()))
					{
						const Vec3& To = B.Route[static_cast<size_t>(B.Next)];
						const double D = Dist2D(B.Pos, To);
						const bool bLast = B.Next + 1 >= static_cast<int>(B.Route.size());
						if (D < (bLast ? std::max(4.0, P.ArriveR * 0.4) : P.ArriveR))
						{
							++B.Next;
							Out.bReachedPoint = true;
							if (B.Next >= static_cast<int>(B.Route.size())) { B.bArrived = true; Out.bArrivedNow = true; }
							continue;
						}
						const double WantYaw = std::atan2(To.Y - B.Pos.Y, To.X - B.Pos.X);
						const double DYaw = WrapAngle(WantYaw - B.Yaw);
						const double MaxRate = std::max(P.MinTurnRate, std::fabs(B.Speed) / std::max(1.0, P.TurnRadius));
						const double Turn = std::clamp(DYaw, -MaxRate * H, MaxRate * H);
						B.Yaw = WrapAngle(B.Yaw + Turn);
						TurnRate = Turn / H;
						const double Cruise = B.WantSpeed >= 0.0 ? std::min(B.WantSpeed, P.MaxSpeed) : P.CruiseSpeed;
						// slow for a hard turn and for the last point
						Want = Cruise * std::clamp(1.0 - std::fabs(DYaw) / Pi, 0.25, 1.0);
						if (bLast) Want = std::min(Want, std::max(0.6, D * 0.25));
					}
					// the depth ahead (the probe scales with speed): shallows stop it
					const double Probe = std::max(P.ProbeM * 0.4, P.ProbeM * std::min(1.0, std::fabs(B.Speed) / std::max(0.1, P.CruiseSpeed)));
					const double AX = B.Pos.X + std::cos(B.Yaw) * Probe, AY = B.Pos.Y + std::sin(B.Yaw) * Probe;
					const bool bShoal = Depth(AX, AY) < P.MinDepthM;
					if (bShoal && Want > 0.0)
					{
						Want = 0.0;
						if (!B.bBlocked) Out.bBlockedNow = true;
						B.bBlocked = true;
						B.BlockedS += H;
					}
					else if (!bShoal) { B.bBlocked = false; B.BlockedS = 0.0; }
					// exact bounded speed change
					const double DV = std::clamp(Want - B.Speed, -P.Accel * 2.0 * H, P.Accel * H);
					B.Speed = std::max(0.0, B.Speed + DV);
					B.Pos.X += std::cos(B.Yaw) * B.Speed * H;
					B.Pos.Y += std::sin(B.Yaw) * B.Speed * H;
					// oars: a stroke ~ every 2.4 s at cruise
					B.OarPhase = std::fmod(B.OarPhase + H * (0.25 + 0.17 * B.Speed / std::max(0.1, P.CruiseSpeed)), 1.0);
					Out.TurnRate = TurnRate;
				}
			}

			// --- the tether -------------------------------------------------------------------------------------

			const char* TetherEndName(TetherEnd E)
			{
				switch (E)
				{
				case TetherEnd::None: return "holds";
				case TetherEnd::Snapped: return "snapped";
				case TetherEnd::Dived: return "dived";
				case TetherEnd::Burnt: return "burnt";
				case TetherEnd::WorkedLoose: return "worked_loose";
				case TetherEnd::Shed: return "shed";
				default: return "?";
				}
			}

			void Strike(Tether& T, const Vec3& DrogueAt)
			{
				T = Tether();
				T.bOn = true;
				T.Drogue = DrogueAt;
			}

			TetherEnd StepTether(Tether& T, const TetherParams& P, const Vec3& DragonPos, const Vec3& DragonVel, double SeaZ,
				bool bDragonInSea, bool bLineBurnt, double Dt)
			{
				if (!T.bOn) return TetherEnd::None;
				if (!(Dt > 0.0) || !std::isfinite(Dt)) return TetherEnd::None;
				auto End = [&T](TetherEnd E) { T.bOn = false; T.bTaut = false; T.DragFrac = 0.0; return E; };
				if (bLineBurnt) return End(TetherEnd::Burnt);
				if (bDragonInSea) return End(TetherEnd::Dived);
				T.Age += Dt;
				if (T.Age > P.MaxS) return End(TetherEnd::WorkedLoose);
				// the drogue: dragged along the sea toward him once the line is taut (an exact constraint: it never
				// lies further than LineM horizontally from the point under him), else it drifts where it is
				const Vec3 Under(DragonPos.X, DragonPos.Y, SeaZ);
				const double H = std::max(0.0, DragonPos.Z - SeaZ);
				const double Reach = std::sqrt(std::max(0.0, P.LineM * P.LineM - std::min(H, P.LineM) * std::min(H, P.LineM)));
				const double D = Dist2D(T.Drogue, Under);
				T.bTaut = D >= Reach - 0.5 || H >= P.LineM * 0.98;
				if (D > Reach && D > 1e-6)
				{
					const double K = (D - Reach) / D;
					T.Drogue.X += (Under.X - T.Drogue.X) * K;
					T.Drogue.Y += (Under.Y - T.Drogue.Y) * K;
				}
				T.Drogue.Z = H >= P.LineM ? SeaZ + (H - P.LineM) : SeaZ;   // lifted clear once he is higher than the line
				const double V = std::sqrt(DragonVel.X * DragonVel.X + DragonVel.Y * DragonVel.Y);
				T.DragFrac = T.bTaut ? Clamp(1.0 - std::exp(-P.DrogueDragK * V / 30.0), 0.0, 0.85) : 0.0;
				// climbing hard with the float lifted out of the water: the line parts
				if (T.bTaut && DragonVel.Z > P.SnapClimbMS && H > P.SnapLiftM) T.ClimbHeld += Dt;
				else T.ClimbHeld = std::max(0.0, T.ClimbHeld - Dt);
				if (T.ClimbHeld >= P.SnapHoldS) return End(TetherEnd::Snapped);
				return TetherEnd::None;
			}
		}
	}
}
