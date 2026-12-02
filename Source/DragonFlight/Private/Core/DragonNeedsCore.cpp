#include "Core/DragonNeedsCore.h"

// The needs model (DragonNeedsCore.h; Docs/Design/IMPL_M4.md §2). Numbers: SYS_OpenWorld §3.1-3.3 re-cut by
// ROADMAP C5/C6 (Weariness absorbs Rest; Wet wings is the story's meter). Gentle halves every drain.

namespace DragonCore
{
	namespace Needs
	{
		namespace
		{
			// Fed (per game second): 1.6 a minute, Natural.
			constexpr double FedPerS = 1.6 / 60.0;
			constexpr double FedBurstX = 1.5, FedTurboX = 2.0, FedRestX = 0.6;
			constexpr double FedOffPin = 80.0;

			// Wind (per second, Natural drains; regen is not halved).
			constexpr double WindBurst = 9.0, WindTurbo = 24.0, WindHover = 3.5, WindZoom = 6.0, WindRoll = 12.0;
			constexpr double WindCruise = 8.0, WindGlide = 14.0, WindSoar = 22.0, WindStand = 25.0, WindSwim = 10.0;
			constexpr double WindClimb = 4.0;               // M4b: the scramble (SYS_OpenWorld §7.1)
			constexpr double WindFadeAt = 8.0;              // below this the burst's reach shrinks with what is left

			// Wet (0..1).
			constexpr double RainWetPerS = 0.02;            // x Rain01
			constexpr double RainCapBase = 0.5, RainCapStorm = 0.3;
			constexpr double DryGentlePerS = 1.0 / 180.0;   // three minutes in still air from soaked
			constexpr double DryNaturalPerS = 1.0 / 300.0;
			constexpr double DryAirX = 1.4, DrySunX = 1.0, DrySprawlX = 2.5;
			constexpr double DrySandAdd = 3.0, DryCairnAdd = 5.0, DryVentAdd = 5.0;
			constexpr double WetSinkGentle = 0.5, WetSinkNatural = 0.9;     // m/s at Wet 1
			constexpr double WetClimbGentle = 0.2, WetClimbNatural = 0.35;  // climb lost at Wet 1

			// Weariness.
			constexpr double AwakeFreeGentleH = 20.0, AwakeRateGentle = 2.5;     // per game hour past the free hours
			constexpr double AwakeFreeNaturalH = 16.0, AwakeRateNatural = 4.0;
			constexpr double SleepPaysX = 3.0;              // an hour asleep pays off three awake
			constexpr double ChillPerS = 0.06;              // Natural, Cold01 = 1, dry: x (0.5 + 1.5 Wet)
			constexpr double ChillDecayPerS = 0.05;         // x (1 - Cold01) x (1 + 2 warmth)
			constexpr double ChillStarvingX = 1.5;

			double Clamp01(double V) { return Clamp(V, 0.0, 1.0); }
			double Smooth(double X, double A, double B)
			{
				const double T = Clamp01((X - A) / (B - A));
				return T * T * (3.0 - 2.0 * T);
			}

			bool ReadNumber(const Json& J, const char* Key, double& Out, std::string* OutError)
			{
				const Json* V = J.Find(Key);
				if (!V || V->IsNull()) return true;
				if (!V->IsNumber())
				{
					if (OutError) *OutError = std::string("Needs: \"") + Key + "\" is not a number";
					return false;
				}
				Out = V->AsNumber();
				return true;
			}
		}

		const char* TuningName(Tuning T)
		{
			switch (T)
			{
			case Tuning::Off: return "off";
			case Tuning::Natural: return "natural";
			default: return "gentle";
			}
		}

		bool TuningFromName(const std::string& Name, Tuning& Out)
		{
			std::string L;
			for (const char C : Name) L += (C >= 'A' && C <= 'Z') ? static_cast<char>(C - 'A' + 'a') : C;
			if (L == "off") { Out = Tuning::Off; return true; }
			if (L == "gentle") { Out = Tuning::Gentle; return true; }
			if (L == "natural") { Out = Tuning::Natural; return true; }
			return false;
		}

		// --- State (the blob) ------------------------------------------------------------------------

		Json State::ToJson(Tuning T) const
		{
			Json J = Json::MakeObject();
			J.Set("fed", Json(Fed));
			J.Set("wind", Json(Wind));
			J.Set("wet", Json(Wet));
			J.Set("awakeH", Json(AwakeH));
			J.Set("chill", Json(Chill));
			J.Set("spent", Json(bWindSpent));
			J.Set("tuning", Json(std::string(TuningName(T))));
			return J;
		}

		bool State::FromJson(const Json& J, State& Out, Tuning* OutTuning, std::string* OutError)
		{
			if (!J.IsObject())
			{
				if (OutError) *OutError = "Needs: not an object";
				return false;
			}
			State R;
			if (!ReadNumber(J, "fed", R.Fed, OutError)) return false;
			if (!ReadNumber(J, "wind", R.Wind, OutError)) return false;
			if (!ReadNumber(J, "wet", R.Wet, OutError)) return false;
			if (!ReadNumber(J, "awakeH", R.AwakeH, OutError)) return false;
			if (!ReadNumber(J, "chill", R.Chill, OutError)) return false;
			if (const Json* Sp = J.Find("spent"))
			{
				if (!Sp->IsBool() && !Sp->IsNull())
				{
					if (OutError) *OutError = "Needs: \"spent\" is not a bool";
					return false;
				}
				R.bWindSpent = Sp->AsBool(false);
			}
			if (const Json* Tn = J.Find("tuning"))
			{
				Tuning T = Tuning::Gentle;
				if (Tn->IsString() && TuningFromName(Tn->AsString(), T) && OutTuning) *OutTuning = T;
			}
			// A hand-edited or future blob never puts a meter out of range.
			R.Fed = Clamp(R.Fed, 0.0, 100.0);
			R.Wind = Clamp(R.Wind, 0.0, 100.0);
			R.Wet = Clamp01(R.Wet);
			R.AwakeH = Clamp(R.AwakeH, 0.0, 1000.0);
			R.Chill = Clamp(R.Chill, 0.0, 100.0);
			Out = R;
			return true;
		}

		bool State::operator==(const State& O) const
		{
			return Fed == O.Fed && Wind == O.Wind && Wet == O.Wet && AwakeH == O.AwakeH && Chill == O.Chill && bWindSpent == O.bWindSpent;
		}

		// --- Model -----------------------------------------------------------------------------------

		double Model::GetSleepWeariness() const
		{
			if (Tune == Tuning::Off) return 0.0;
			const bool bNat = Tune == Tuning::Natural;
			const double Free = bNat ? AwakeFreeNaturalH : AwakeFreeGentleH;
			const double Rate = bNat ? AwakeRateNatural : AwakeRateGentle;
			return Clamp((S.AwakeH - Free) * Rate, 0.0, 100.0);
		}

		double Model::GetWeariness() const
		{
			if (Tune == Tuning::Off) return 0.0;
			return Clamp(GetSleepWeariness() + S.Chill, 0.0, 100.0);
		}

		double Model::GetWindMax() const
		{
			// Worn out, the wind does not come all the way back (SYS_OpenWorld §3.2 "Exhausted: Wind max 60", gentler).
			const double W = GetWeariness();
			return 100.0 - 0.4 * (W > 50.0 ? W - 50.0 : 0.0);
		}

		double Model::Eat(double FedValue)
		{
			if (FedValue <= 0.0) return 0.0;
			const double Before = S.Fed;
			S.Fed = Clamp(S.Fed + FedValue, 0.0, 100.0);
			return S.Fed - Before;
		}

		void Model::Soak(double Wet01)
		{
			if (Wet01 > S.Wet) S.Wet = Clamp01(Wet01);
		}

		void Model::Shed(double ToWet01)
		{
			const double W = Clamp01(ToWet01);
			if (W < S.Wet) S.Wet = W;
		}

		void Model::OnRollStarted()
		{
			S.Wind = Clamp(S.Wind - WindRoll * DrainScale(), 0.0, 100.0);
			if (S.Wind <= 0.0) S.bWindSpent = true;
		}

		void Model::OnSlept(double Hours)
		{
			if (Hours <= 0.0) return;
			S.AwakeH = S.AwakeH - SleepPaysX * Hours;
			if (S.AwakeH < 0.0) S.AwakeH = 0.0;
			S.Chill = S.Chill * Clamp01(1.0 - Hours / 2.0);
			S.Wind = GetWindMax();
			S.bWindSpent = false;
		}

		void Model::Tick(const Frame& F)
		{
			const double Dt = F.Dt > 0.0 ? F.Dt : 0.0;
			const double Drain = DrainScale();
			const bool bNat = Tune == Tuning::Natural;

			// Fed.
			if (Tune == Tuning::Off) S.Fed = FedOffPin;
			else if (!F.bCaptive && Dt > 0.0)
			{
				double X = F.bTurbo ? FedTurboX : F.bBurst ? FedBurstX : 1.0;
				if (F.bResting) X *= FedRestX;
				S.Fed = Clamp(S.Fed - FedPerS * Drain * X * Dt, 0.0, 100.0);
			}

			// Wet: the sea soaks him, rain wets him up to a ceiling, everything else dries him.
			if (F.Soak01 > 0.0) Soak(F.Soak01);
			const double Rain = Clamp01(F.Rain01);
			if (Rain > 0.0)
			{
				const double Cap = RainCapBase + RainCapStorm * Rain;
				if (S.Wet < Cap)
				{
					const double Next = S.Wet + RainWetPerS * Rain * Dt;
					S.Wet = Next > Cap ? Cap : Next;
				}
			}
			if (F.Soak01 <= 0.0 && S.Wet > 0.0)
			{
				double X = 1.0;
				if (F.bAirborne) X *= DryAirX;
				X *= 1.0 + DrySunX * Clamp01(F.Sun01);
				if (F.bSprawled) X *= DrySprawlX;
				X += DrySandAdd * Clamp01(F.SandWarm01) + DryCairnAdd * Clamp01(F.CairnHeat01) + DryVentAdd * Clamp01(F.VentHeat01);
				X *= Clamp01(1.0 - 2.0 * Rain);   // nothing dries in a downpour
				const double Rate = (bNat ? DryNaturalPerS : DryGentlePerS) * X;
				S.Wet = S.Wet - Rate * Dt < 0.0 ? 0.0 : S.Wet - Rate * Dt;
			}

			// Weariness: hours awake, and the chill.
			if (Tune == Tuning::Off) S.Chill = 0.0;
			else
			{
				if (F.bResting) { S.AwakeH -= SleepPaysX * F.GameHours; if (S.AwakeH < 0.0) S.AwakeH = 0.0; }
				else if (!F.bCaptive) S.AwakeH += F.GameHours > 0.0 ? F.GameHours : 0.0;
				const double Cold = Clamp01(F.Cold01);
				double Gain = ChillPerS * Drain * Cold * (0.5 + 1.5 * S.Wet);
				if (IsStarving()) Gain *= ChillStarvingX;
				const double Warmth = Clamp(0.3 * Clamp01(F.Sun01) + Clamp01(F.SandWarm01) + 1.5 * Clamp01(F.CairnHeat01) + 1.5 * Clamp01(F.VentHeat01), 0.0, 3.0);
				const double Decay = ChillDecayPerS * (1.0 - Cold) * (1.0 + 2.0 * Warmth) * (F.bResting ? 2.0 : 1.0);
				S.Chill = Clamp(S.Chill + (Gain - Decay) * Dt, 0.0, 100.0);
			}

			// Wind.
			const double Max = GetWindMax();
			if (F.bCaptive) S.Wind += WindStand * Dt;
			else
			{
				double Use = 0.0;
				if (F.bTurbo) Use += WindTurbo;
				else if (F.bBurst) Use += WindBurst;
				if (F.bHover) Use += WindHover;
				if (F.bZoom) Use += WindZoom;
				if (F.bClimbing) Use += WindClimb;
				if (F.LoadWindPerS > 0.0) Use += F.LoadWindPerS;
				Use *= Drain * (1.0 + 0.25 * S.Wet);
				double Gain = 0.0;
				if (Use <= 0.0)
				{
					if (F.bGrounded || F.bResting) Gain = WindStand;
					else if (F.bSwimming) Gain = WindSwim;
					else if (F.bAirborne)
						Gain = F.LiftMS >= LiftSoarMS ? WindSoar : F.bDescending ? WindGlide : F.bCruising ? WindCruise : 0.0;
					const double FedX = IsStarving() ? 0.7 : IsHungry() ? 0.8 : IsSated() ? 1.15 : 1.0;
					Gain *= FedX * (1.0 - 0.3 * GetWeariness() / 100.0);
				}
				S.Wind += (Gain - Use) * Dt;
			}
			S.Wind = Clamp(S.Wind, 0.0, Max);
			if (S.Wind <= 1e-6) { S.Wind = 0.0; S.bWindSpent = true; }
			else if (S.bWindSpent && S.Wind >= SpentUntilWind) S.bWindSpent = false;
			bTurboHeld = F.bTurbo;
		}

		Mods Model::GetMods(double LiftMS) const
		{
			Mods M;
			const bool bNat = Tune == Tuning::Natural;
			M.UpdraftMS = LiftMS - S.Wet * (bNat ? WetSinkNatural : WetSinkGentle);
			M.ClimbScale01 = 1.0 - S.Wet * (bNat ? WetClimbNatural : WetClimbGentle);
			const double Reach = Clamp01(S.Wind / WindFadeAt);
			if (S.bWindSpent) M.BurstCap01 = 0.0;
			else
			{
				M.BurstCap01 = Reach;
				if (IsStarving() && Tune != Tuning::Off && M.BurstCap01 > 0.7) M.BurstCap01 = 0.7;
			}
			if (S.bWindSpent || (IsStarving() && Tune != Tuning::Off) || (!bTurboHeld && S.Wind < TurboStartWind)) M.TurboCap01 = 0.0;
			else M.TurboCap01 = Reach;
			const double W = GetWeariness();
			M.BeatRate = 1.0 - 0.3 * Smooth(W, 30.0, 100.0);
			M.Vignette01 = 0.6 * Smooth(W, 40.0, 100.0);
			return M;
		}
	}
}
