#include "Core/DragonLiftCore.h"

// Ridge and vent lift (DragonLiftCore.h; Docs/Design/IMPL_M4.md §3).

namespace DragonCore
{
	namespace Lift
	{
		namespace
		{
			double Fade(double Z, double Full, double Top)
			{
				if (Z <= Full) return 1.0;
				if (Z >= Top) return 0.0;
				return 1.0 - (Z - Full) / (Top - Full);
			}

			/** The sea counts as flat ground: the seabed's slopes lift nothing. */
			double Surface(const HeightQuery& H, double X, double Y)
			{
				const double V = H.HeightAt(X, Y);
				return V > 0.0 ? V : 0.0;
			}
		}

		double RidgeLift(const HeightQuery& H, const Vec3& PosM, double WindX, double WindY, const Params& P, Sample* OutSample)
		{
			const double U = std::sqrt(WindX * WindX + WindY * WindY);
			const double Here = Surface(H, PosM.X, PosM.Y);
			if (OutSample)
			{
				OutSample->RidgeMS = 0.0;
				OutSample->SlopeDot = 0.0;
				OutSample->AglM = PosM.Z - Here;
			}
			if (U < 1e-3) return 0.0;
			const double Dx = WindX / U, Dy = WindY / U;
			// Up the wind from him: the slope whose air is rising where he is.
			const double Sx = PosM.X - Dx * P.UpwindM, Sy = PosM.Y - Dy * P.UpwindM;
			const double B = P.BaselineM;
			const double Gx = (Surface(H, Sx + B, Sy) - Surface(H, Sx - B, Sy)) / (2.0 * B);
			const double Gy = (Surface(H, Sx, Sy + B) - Surface(H, Sx, Sy - B)) / (2.0 * B);
			const double Dot = Dx * Gx + Dy * Gy;
			const double Ground = Here > Surface(H, Sx, Sy) ? Here : Surface(H, Sx, Sy);
			const double Agl = PosM.Z - Ground;
			if (OutSample) { OutSample->SlopeDot = Dot; OutSample->AglM = Agl; }
			if (Dot <= 0.0 || Agl < -2.0) return 0.0;
			const double W = P.RidgeK * U * Clamp(Dot, 0.0, P.MaxSlope) * Fade(Agl < 0.0 ? 0.0 : Agl, P.AglFullM, P.AglTopM);
			const double R = Clamp(W, 0.0, P.MaxRidgeMS);
			if (OutSample) OutSample->RidgeMS = R;
			return R;
		}

		double VentLift(const std::vector<Vent>& Vents, const Vec3& PosM, double WindX, double WindY, const Params& P, Sample* OutSample)
		{
			const double U = std::sqrt(WindX * WindX + WindY * WindY);
			const double Dx = U > 1e-3 ? WindX / U : 0.0, Dy = U > 1e-3 ? WindY / U : 0.0;
			const double Lean = U / (P.PlumeRiseMS > 0.1 ? P.PlumeRiseMS : 0.1);   // metres downwind per metre up
			double Best = 0.0, BestHeat = 0.0;
			int BestI = -1;
			const double Reach2 = (P.VentRadiusM * 3.0) * (P.VentRadiusM * 3.0);
			for (size_t i = 0; i < Vents.size(); ++i)
			{
				const Vent& V = Vents[i];
				const double Up = PosM.Z - V.PosM.Z;
				if (Up < -5.0 || Up > P.VentTopM) continue;
				const double Rise = Up > 0.0 ? Up : 0.0;
				const double Cx = V.PosM.X + Dx * Lean * Rise, Cy = V.PosM.Y + Dy * Lean * Rise;
				const double Ex = PosM.X - Cx, Ey = PosM.Y - Cy;
				const double R2 = Ex * Ex + Ey * Ey;
				if (R2 > Reach2) continue;
				const double Core = std::exp(-R2 / (P.VentRadiusM * P.VentRadiusM));
				const double W = V.Strength * P.VentCoreMS * Core * Fade(Rise, 0.6 * P.VentTopM, P.VentTopM);
				const double Heat = Core * (1.0 - Clamp(Rise / P.VentHeatTopM, 0.0, 1.0)) * Clamp(V.Strength, 0.0, 1.0);
				if (W > Best || (W == Best && Heat > BestHeat)) { Best = W; BestI = static_cast<int>(i); }
				if (Heat > BestHeat) BestHeat = Heat;
			}
			if (OutSample)
			{
				OutSample->VentMS = Best;
				OutSample->VentIndex = BestI;
				OutSample->VentHeat01 = Clamp(BestHeat, 0.0, 1.0);
			}
			return Best;
		}

		Sample At(const HeightQuery& H, const std::vector<Vent>& Vents, const Vec3& PosM, double WindX, double WindY, const Params& P)
		{
			Sample S;
			RidgeLift(H, PosM, WindX, WindY, P, &S);
			VentLift(Vents, PosM, WindX, WindY, P, &S);
			S.TotalMS = Clamp(S.RidgeMS + S.VentMS, 0.0, P.MaxMS);
			return S;
		}
	}
}
