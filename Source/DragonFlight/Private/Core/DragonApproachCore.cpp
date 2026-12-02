#include "Core/DragonApproachCore.h"

// The skittish rule (DragonApproachCore.h; Docs/Design/IMPL_M4.md §11.4).

namespace DragonCore
{
	namespace Approach
	{
		namespace
		{
			constexpr double MinLoud = 0.35, MaxLoud = 4.0;
			constexpr double SparkX = 2.5, SparkS = 8.0;
			constexpr double LandS = 4.0;
			constexpr double AlertHold = 4.0;
			constexpr double SilentGlideMS = 15.0;
		}

		const char* LevelName(Level L)
		{
			switch (L)
			{
			case Level::Alert: return "alert";
			case Level::Flee: return "flee";
			default: return "calm";
			}
		}

		double Loudness(const Stimulus& S)
		{
			double Base = 1.0;
			bool bSilent = false;
			if (S.bSwimming) Base = 0.6;
			else if (S.bAirborne)
			{
				if (S.bTurbo) Base = 3.0;
				else if (S.bBurst) Base = 1.8;
				else if (S.bHoverLow) Base = 1.3;
				else if (S.SpeedMS < SilentGlideMS) { Base = 0.45; bSilent = true; }   // STORY_BIBLE §3.4 "Silent glide"
				else if (S.SpeedMS < 25.0) Base = 0.8;
				else Base = 1.0;
			}
			else
			{
				if (S.SpeedMS < 0.3) Base = 0.4;                         // still
				else if (S.bCrouched && S.SpeedMS < 2.5) Base = 0.45;     // the stalk
				else if (S.SpeedMS < 5.0) Base = 0.7;
				else Base = 1.0;
			}
			// A straight run at them reads bigger; a silent glide is heard, not seen coming.
			double L = Base * (bSilent ? 1.0 : 1.0 + (S.ClosingMS > 0.0 ? S.ClosingMS : 0.0) / 12.0);
			if (S.SinceSparkS < SparkS) L *= SparkX;
			if (S.SinceLandS < LandS && S.LandSinkMS > 3.0) L *= 1.0 + (S.LandSinkMS - 3.0) / 4.0;
			return Clamp(L, MinLoud, MaxLoud);
		}

		Level Classify(const Observer& O, const Stimulus& S, double* OutThreat01)
		{
			const double L = Loudness(S);
			const double A = O.AlertM * L, F = O.FleeM * L;
			const double T = A > F ? Clamp((A - S.DistM) / (A - F), 0.0, 1.0) : (S.DistM <= F ? 1.0 : 0.0);
			if (OutThreat01) *OutThreat01 = T;
			if (S.DistM <= F) return Level::Flee;
			if (S.DistM <= A) return Level::Alert;
			return Level::Calm;
		}

		Level Watcher::Tick(const Observer& O, const Stimulus& S, double Dt)
		{
			const double D = Dt > 0.0 ? Dt : 0.0;
			bJustFled = false;
			const Level Now = Classify(O, S, &Threat);
			if (Lvl == Level::Flee)
			{
				FleeT += D;
				// Settles back only once the bolt has run its time AND he is no longer close enough to bolt it again.
				if (FleeT >= O.SettleS && Now != Level::Flee)
				{
					Lvl = Now == Level::Alert ? Level::Alert : Level::Calm;
					AlertHoldS = Lvl == Level::Alert ? AlertHold : 0.0;
					FleeT = 0.0;
				}
				return Lvl;
			}
			if (Now == Level::Flee)
			{
				Lvl = Level::Flee;
				FleeT = 0.0;
				bJustFled = true;
				return Lvl;
			}
			if (Now == Level::Alert) { Lvl = Level::Alert; AlertHoldS = AlertHold; return Lvl; }
			AlertHoldS -= D;
			if (AlertHoldS <= 0.0) { AlertHoldS = 0.0; Lvl = Level::Calm; }
			return Lvl;
		}

		void Watcher::ForceFlee()
		{
			if (Lvl == Level::Flee) return;
			Lvl = Level::Flee;
			FleeT = 0.0;
			bJustFled = true;
		}

		Observer Islander()
		{
			Observer O;
			O.AlertM = 90.0;
			O.FleeM = 30.0;
			O.SettleS = 60.0;
			return O;
		}
	}
}
