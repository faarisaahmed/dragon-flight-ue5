#include "Core/DragonRescueCore.h"

#include <algorithm>
#include <cmath>

namespace DragonCore
{
	namespace Rescue
	{
		const char* PhaseName(Phase P)
		{
			switch (P)
			{
			case Phase::Hanging: return "hanging";
			case Phase::Falling: return "falling";
			case Phase::InSurf: return "in the surf";
			case Phase::Held: return "held";
			case Phase::Carried: return "carried";
			case Phase::Saved: return "saved";
			case Phase::Hauled: return "hauled out";
			default: return "?";
			}
		}

		const char* HowName(How H)
		{
			switch (H)
			{
			case How::Hover: return "hover";
			case How::Pluck: return "pluck";
			case How::Left: return "left";
			default: return "none";
			}
		}

		bool Swimmer::Tick(double Dt, const Dragon& D, const Vec3& Toward, const Params& Pr)
		{
			if (!std::isfinite(Dt) || Dt <= 0.0) return false;
			Dt = std::min(Dt, 5.0);
			const Phase Was = P;
			T += Dt;
			switch (P)
			{
			case Phase::Falling:
			{
				// exact for constant gravity (no integrator to go unstable at a third of a second a frame)
				const double V0 = Vz;
				Vz = V0 - Pr.Gravity * Dt;
				Pos.Z += V0 * Dt - 0.5 * Pr.Gravity * Dt * Dt;
				if (Pos.Z <= Sea) { Pos.Z = Sea; Vz = 0.0; P = Phase::InSurf; T = 0.0; }
				break;
			}
			case Phase::InSurf:
			case Phase::Held:
			{
				Vec3 To = Toward - Pos;
				To.Z = 0.0;
				const double L = To.Length2D();
				if (L > 3.0 && std::isfinite(L)) Pos = Pos + To * (Pr.DriftMS * Dt / L);
				Pos.Z = Sea;
				const double H = std::hypot(D.Pos.X - Pos.X, D.Pos.Y - Pos.Y);
				const bool bFinite = std::isfinite(H) && std::isfinite(D.AglM) && std::isfinite(D.SpeedMS);
				// pluck: low, close, not too fast, claws free
				if (bFinite && D.bCanGrab && H <= Pr.PluckR && D.AglM <= Pr.PluckAglMax && D.SpeedMS <= Pr.PluckSpeedMax)
				{
					P = Phase::Carried;
					T = 0.0;
					break;
				}
				const bool bHover = bFinite && H <= Pr.HoldR && D.AglM >= Pr.HoldAglMin && D.AglM <= Pr.HoldAglMax && D.SpeedMS <= Pr.HoldSpeedMax;
				HoldT = bHover ? HoldT + Dt : std::max(0.0, HoldT - Pr.HoldDecayPerS * Dt);
				P = HoldT > 0.0 ? Phase::Held : Phase::InSurf;
				if (HoldT >= Pr.HoldS) { P = Phase::Saved; Method = How::Hover; T = 0.0; break; }
				if (T >= Pr.SurfWindowS && P == Phase::InSurf) { P = Phase::Hauled; Method = How::Left; T = 0.0; }
				else if (T >= Pr.SurfWindowS + Pr.HoldS) { P = Phase::Hauled; Method = How::Left; T = 0.0; }   // a hold given up on
				break;
			}
			default: break;
			}
			// the InSurf <-> Held flicker is not news; only real changes are
			const bool bSurfHeld = (Was == Phase::InSurf && P == Phase::Held) || (Was == Phase::Held && P == Phase::InSurf);
			return Was != P && !bSurfHeld;
		}
	}
}
