#include "Core/DragonGroundCore.h"

#include <cmath>

// The ground verbs' rules (DragonGroundCore.h; Docs/Design/IMPL_M4.md §11.5).

namespace DragonCore
{
	namespace Climb
	{
		double SpeedFor(double Up, double Across)
		{
			const double U = Clamp(Up, -1.0, 1.0), A = Clamp(Across, -1.0, 1.0);
			const double Su = U * UpMS, Sa = A * AcrossMS;
			return std::sqrt(Su * Su + Sa * Sa);
		}
	}

	namespace Carry
	{
		Limits LimitsFor(double MassKg)
		{
			Limits L;
			if (MassKg <= 0.0) return L;
			if (MassKg <= 90.0) { L.bNoBurst = true; L.ClimbScale = 0.7; }
			else if (MassKg <= 155.0) { L.bNoBurst = true; L.ClimbScale = 0.35; L.WindPerS = 3.0; }
			else { L.bCanLift = false; L.bNoBurst = true; L.ClimbScale = 0.0; }
			return L;
		}

		void Comfort::Tick(const ComfortFrame& F)
		{
			const double Dt = F.Dt > 0.0 ? F.Dt : 0.0;
			struct Term { double Rate; const char* Name; };
			const Term Terms[] = {
				{ std::fabs(F.RollDeg) > 25.0 ? (std::fabs(F.RollDeg) - 25.0) * 0.8 : 0.0, "roll" },
				{ std::fabs(F.RollRateDps) > 45.0 ? (std::fabs(F.RollRateDps) - 45.0) * 0.12 : 0.0, "roll" },
				{ std::fabs(F.TurnRateDps) > 20.0 ? (std::fabs(F.TurnRateDps) - 20.0) * 0.25 : 0.0, "turn" },
				{ F.ClimbMS > 5.0 ? (F.ClimbMS - 5.0) * 2.5 : 0.0, "climb" },
				{ F.ClimbMS < -9.0 ? (-F.ClimbMS - 9.0) * 2.0 : 0.0, "sink" },
				{ F.VertAccelG > 1.4 ? (F.VertAccelG - 1.4) * 40.0 : 0.0, "g" },
				{ F.bBurst ? 5.0 : 0.0, "burst" },
			};
			double Drain = 0.0, Most = 0.0;
			Cause = "";
			for (const Term& T : Terms)
			{
				Drain += T.Rate;
				if (T.Rate > Most) { Most = T.Rate; Cause = T.Name; }
			}
			double V = Value - Drain * Dt;
			if (F.bHardLanding) { V -= 25.0; Cause = "landing"; }
			if (Drain <= 0.0 && !F.bHardLanding && !bPanic) V += 3.0 * Dt;
			Value = Clamp(V, 0.0, 100.0);
			if (Value < Worst) Worst = Value;
			if (Value <= 0.0) bPanic = true;
		}
	}

	namespace Shake
	{
		double After(double Wet01)
		{
			const double W = Clamp(Wet01, 0.0, 1.0);
			double Shed = W * ShedShare;
			if (Shed < MinShed) Shed = MinShed;
			return W - Shed > 0.0 ? W - Shed : 0.0;
		}
	}

	namespace Evidence
	{
		void Log::Add(const DragMark& M)
		{
			if (Marks.size() >= Capacity) Marks.erase(Marks.begin());
			Marks.push_back(M);
		}
	}
}
