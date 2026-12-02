#include "Core/DragonDriveCore.h"

#include <algorithm>
#include <cmath>

namespace DragonCore
{
	namespace Drive
	{
		double PushFactor(const State& S, const Params& P, const Vec3& DragonM, double DragonAglM)
		{
			if (!(DragonAglM <= P.LowM) || P.PushR <= 0.0) return 0.0;
			const double D = Dist2D(S.PosM, DragonM);
			if (D >= P.PushR) return 0.0;
			const double Near = 1.0 - D / P.PushR;
			const double Low = 1.0 - std::max(0.0, DragonAglM) / std::max(P.LowM, 1e-6);
			return Clamp(Near, 0.0, 1.0) * Clamp(0.35 + 0.65 * Low, 0.0, 1.0);
		}

		bool Step(State& S, const Params& P, const Vec3& DragonM, double DragonAglM, double Dt, const DepthFn& Depth)
		{
			if (S.bDriven || !(Dt > 0.0)) return false;
			Dt = std::min(Dt, 2.0);   // a long hitch is not a long push
			const int N = std::max(1, static_cast<int>(std::ceil(Dt / 0.1)));
			const double H = Dt / N;
			for (int i = 0; i < N; ++i)
			{
				const double F = PushFactor(S, P, DragonM, DragonAglM);
				Vec3 Dir;
				double Speed = 0.0;
				if (F > 0.0)
				{
					Dir = S.PosM - DragonM;
					Speed = P.PushMS * F;
					S.PushedS += H;
				}
				else
				{
					Dir = S.HomeM - S.PosM;
					Speed = std::min(P.DriftMS, Dir.Length2D() / H);
				}
				Dir.Z = 0.0;
				const double L = Dir.Length2D();
				if (L < 1e-6 || Speed <= 0.0) continue;
				const Vec3 U = Dir * (1.0 / L);
				const double Step = Speed * H;
				Vec3 Next = S.PosM + U * Step;
				if (Depth && Depth(Next.X, Next.Y) < P.MinDepthM)
				{
					// The shore: slide along it (the better of the two sideways directions), else stop.
					const Vec3 A(U.Y, -U.X, 0.0), B(-U.Y, U.X, 0.0);
					const Vec3 NA = S.PosM + (A * 0.7 + U * 0.3) * Step, NB = S.PosM + (B * 0.7 + U * 0.3) * Step;
					const double DA = Depth(NA.X, NA.Y), DB = Depth(NB.X, NB.Y);
					if (DA >= P.MinDepthM && DA >= DB) Next = NA;
					else if (DB >= P.MinDepthM) Next = NB;
					else continue;
				}
				S.PosM = Vec3(Next.X, Next.Y, 0.0);
				if (Dist2D(S.PosM, S.GoalM) <= P.GoalR)
				{
					S.bDriven = true;
					return true;
				}
			}
			return false;
		}
	}
}
