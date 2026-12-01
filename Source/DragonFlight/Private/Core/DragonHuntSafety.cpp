#include "Core/DragonHuntSafety.h"

#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonPerception.h"

#include <cmath>
#include <initializer_list>
#include <vector>

// NOBODY DIES (STORY_BIBLE §2.1). Every function here answers one question with geometry only, so
// the answer is the same in the game, in the tests and in the autoplay soak.

namespace DragonCore
{
	namespace Hunt
	{
		namespace Safety
		{
			namespace
			{
				constexpr double SfSampleM = 0.5;
				constexpr double SfStepBackM = 0.5;
				constexpr double SfDegToRad = Pi / 180.0;

				/** Shove directions to try, relative to the wanted one (deg): straight, then fanning out, + before -. */
				const double SfFanDeg[12] = { 0.0, 30.0, -30.0, 60.0, -60.0, 90.0, -90.0, 120.0, -120.0, 150.0, -150.0, 180.0 };
				constexpr int SfFanStanding = 9;   // a standing shove tries the first nine; a lying one all twelve

				/** Closest point parameter (0..1) on A->B to P. */
				double SfClosestT(const Vec3& A, const Vec3& B, const Vec3& P)
				{
					const Vec3 Ab = B - A;
					const double L2 = Dot(Ab, Ab);
					if (L2 <= 1e-18) return 0.0;
					return Clamp(Dot(P - A, Ab) / L2, 0.0, 1.0);
				}

				double SfDist2D(double X, double Y, const Obstacle& O)
				{
					return std::sqrt((X - O.X) * (X - O.X) + (Y - O.Y) * (Y - O.Y));
				}

				/**
				 * The obstacle test for one point of a shove (a sample or the end): outside every footprint by
				 * its clearance, or no nearer to it than the start was (shoved away from the fire he stood by).
				 */
				bool SfClearOf(const std::vector<Obstacle>* Obstacles, const Vec3& Start, double X, double Y)
				{
					if (!Obstacles) return true;
					for (const Obstacle& O : *Obstacles)
					{
						const double D = SfDist2D(X, Y, O);
						if (D >= O.RadiusM + (O.bHot ? HotClearM : ObstacleClearM)) continue;
						if (D >= SfDist2D(Start.X, Start.Y, O) - 1e-6) continue;
						return false;
					}
					return true;
				}

				/**
				 * The S2 tests along a straight shove of DistM from Start along Dir (unit, horizontal): every
				 * 0.5 m sample (and the end itself) not below the start by more than MaxDropM, no step over
				 * MaxStepM between samples, no water deeper than MaxWadeM; and at the end no drop of more
				 * than MaxDropM within LedgeLookM (8 directions at 1.25 m and 2.5 m).
				 */
				bool SfPathSafe(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, const Vec3& Dir, double DistM, const ShoveRules& Rules)
				{
					const double H0 = T.HeightAt(Start.X, Start.Y);
					double Prev = H0;
					const int N = static_cast<int>(std::ceil(DistM / SfSampleM - 1e-9));
					for (int i = 1; i <= N; ++i)
					{
						const double S = std::fmin(i * SfSampleM, DistM);
						const double X = Start.X + Dir.X * S;
						const double Y = Start.Y + Dir.Y * S;
						const double H = T.HeightAt(X, Y);
						if (H < H0 - MaxDropM) return false;
						if (std::fabs(H - Prev) > MaxStepM) return false;
						if (W.DepthAt(X, Y) > MaxWadeM) return false;
						if (!SfClearOf(Rules.Obstacles, Start, X, Y)) return false;
						Prev = H;
					}

					const double Ex = Start.X + Dir.X * DistM;
					const double Ey = Start.Y + Dir.Y * DistM;
					const double He = T.HeightAt(Ex, Ey);
					if (Rules.bLying && !IsSafeToLie(W, Vec3(Ex, Ey, He), Rules.Obstacles)) return false;
					for (int k = 0; k < 8; ++k)
					{
						const double A = k * (Pi / 4.0);
						for (double R : { LedgeLookM * 0.5, LedgeLookM })
						{
							if (T.HeightAt(Ex + std::cos(A) * R, Ey + std::sin(A) * R) < He - MaxDropM) return false;
						}
					}
					return true;
				}
			}

			double NearestPersonM(const Vec3& P, const std::vector<Vec3>& People)
			{
				double Best = 1e9;
				for (const Vec3& Q : People)
				{
					const double D = Dist(P, Q);
					if (D < Best) Best = D;
				}
				return Best;
			}

			FuseResult MercyFuse(const Vec3& A, const Vec3& B, const std::vector<Vec3>& People)
			{
				FuseResult R;
				const Vec3 Ab = B - A;
				const double Len = Ab.Length();
				const Vec3 Dir = Len > 1e-12 ? Ab * (1.0 / Len) : Vec3();

				int Trigger = -1;
				double TriggerT = 2.0;
				for (size_t i = 0; i < People.size(); ++i)
				{
					const double T = SfClosestT(A, B, People[i]);
					const double D = Dist(A + Ab * T, People[i]);
					if (D < R.ClosestM)
					{
						R.ClosestM = D;
						R.NearestPerson = static_cast<int>(i);
					}
					// The first person along the bolt's path decides where it bursts.
					if (D < FuseRadiusM && T < TriggerT)
					{
						TriggerT = T;
						Trigger = static_cast<int>(i);
					}
				}
				if (Trigger < 0) return R;

				R.bBurst = true;
				R.NearestPerson = Trigger;
				// A itself too close (the muzzle, or a man who walked up to the last end point): there is no
				// clear point to burst at on this step, so the bolt gutters out without a blast.
				if (NearestPersonM(A, People) < MinBurstClearM)
				{
					R.bFizzle = true;
					R.BurstAt = A;
					return R;
				}
				// FuseShortM back along the path from the closest approach, never behind A.
				const double Along = TriggerT * Len - FuseShortM;
				Vec3 At = Along > 0.0 ? A + Dir * Along : A;
				// Then step back toward A until clear of everyone. A is clear (tested above), so the walk
				// ends there at worst.
				while (NearestPersonM(At, People) < MinBurstClearM)
				{
					const double Back = Dist(At, A);
					if (Back <= SfStepBackM)
					{
						At = A;
						break;
					}
					At = At - Dir * SfStepBackM;
				}
				R.BurstAt = At;
				return R;
			}

			bool IsSafeToLie(const WaterQuery& W, const Vec3& At, const std::vector<Obstacle>* Obstacles)
			{
				if (W.DepthAt(At.X, At.Y) > MaxLieDepthM) return false;
				if (!Obstacles) return true;
				for (const Obstacle& O : *Obstacles)
					if (SfDist2D(At.X, At.Y, O) < O.RadiusM + LieBodyM + (O.bHot ? HotLieClearM : 0.0)) return false;
				return true;
			}

			ShoveResult SafeKnockback(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, double WantYaw, double WantM)
			{
				return SafeKnockback(T, W, Start, WantYaw, WantM, ShoveRules());
			}

			ShoveResult SafeKnockback(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, double WantYaw, double WantM, const ShoveRules& Rules)
			{
				ShoveResult R;
				R.YawRad = WantYaw;
				const int Fans = Rules.bLying ? 12 : SfFanStanding;
				if (WantM > 0.0)
				{
					// Full distance in every direction first, then once at half; never further.
					for (double ShoveM : { WantM, WantM * 0.5 })
					{
						for (int f = 0; f < Fans; ++f)
						{
							const double Yaw = WrapAngle(WantYaw + SfFanDeg[f] * SfDegToRad);
							const Vec3 Dir = DirOfYaw(Yaw);
							if (!SfPathSafe(T, W, Start, Dir, ShoveM, Rules)) continue;
							const double Ex = Start.X + Dir.X * ShoveM;
							const double Ey = Start.Y + Dir.Y * ShoveM;
							R.End = Vec3(Ex, Ey, T.HeightAt(Ex, Ey));
							R.DistM = ShoveM;
							R.YawRad = Yaw;
							return R;
						}
					}
				}
				// Nowhere safe to go: he sits down where he is (if he may lie there at all).
				R.End = Vec3(Start.X, Start.Y, T.HeightAt(Start.X, Start.Y));
				R.DistM = 0.0;
				R.bCanLie = !Rules.bLying || IsSafeToLie(W, R.End, Rules.Obstacles);
				return R;
			}

			bool IsSafeShove(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, const Vec3& End)
			{
				return IsSafeShove(T, W, Start, End, ShoveRules());
			}

			bool IsSafeShove(const Perception::TerrainQuery& T, const WaterQuery& W, const Vec3& Start, const Vec3& End, const ShoveRules& Rules)
			{
				Vec3 Flat = End - Start;
				Flat.Z = 0.0;
				const double D = Flat.Length2D();
				// Sitting down where he stands moves nobody anywhere (but a man may not lie in water or a fire).
				if (D < 1e-6) return !Rules.bLying || IsSafeToLie(W, Vec3(Start.X, Start.Y, T.HeightAt(Start.X, Start.Y)), Rules.Obstacles);
				return SfPathSafe(T, W, Start, Flat * (1.0 / D), D, Rules);
			}

			bool CartTipClear(const Vec3& Centre, double HalfX, double HalfY, double YawRad, const std::vector<Vec3>& People, double ClearM)
			{
				const double C = std::cos(YawRad);
				const double S = std::sin(YawRad);
				for (const Vec3& P : People)
				{
					// Into the box's frame (rotate by -yaw): the grown box is then axis-aligned.
					const double Dx = P.X - Centre.X;
					const double Dy = P.Y - Centre.Y;
					const double Lx = Dx * C + Dy * S;
					const double Ly = -Dx * S + Dy * C;
					if (std::fabs(Lx) <= HalfX + ClearM && std::fabs(Ly) <= HalfY + ClearM) return false;
				}
				return true;
			}
		}
	}
}
