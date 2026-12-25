#include "Core/DragonHudCore.h"
#include "DragonCompiler.h"

#include <cmath>

namespace DragonCore
{
	namespace Hud
	{
		namespace
		{
			constexpr int ICompass = static_cast<int>(Element::Compass);
			constexpr int IRegion = static_cast<int>(Element::Region);
			constexpr int IClock = static_cast<int>(Element::Clock);
			constexpr int IObjective = static_cast<int>(Element::Objective);
			constexpr int IInstruments = static_cast<int>(Element::Instruments);
			constexpr int ICondition = static_cast<int>(Element::Condition);
			constexpr int IPrompts = static_cast<int>(Element::Prompts);
			constexpr int IToasts = static_cast<int>(Element::Toasts);
			constexpr int ISubtitles = static_cast<int>(Element::Subtitles);
			constexpr int IReticle = static_cast<int>(Element::Reticle);
			constexpr int IStamina = static_cast<int>(Element::Stamina);
			constexpr int IMarkers = static_cast<int>(Element::Markers);

			// The collapsed tracker (the line alone) sits at this presence (SYS_UI §5.4).
			constexpr double CollapsedAlpha = 0.7;

			double Max2(double A, double B) { return A > B ? A : B; }
			double Min2(double A, double B) { return A < B ? A : B; }
			double Clamp01(double V) { return V < 0.0 ? 0.0 : (V > 1.0 ? 1.0 : V); }

			/** One row of SYS_UI §5.2. A negative entry is the table's "—": the calm baseline shows through. */
			struct ContextRow
			{
				double Compass;
				double Objective;     // 1 = full tracker, CollapsedAlpha = the line alone
				double Instruments;
				double Condition;     // used only when the condition is not nominal
				double Markers;
			};
		}

		// ------------------------------------------------------------------------------------------
		// Machine
		// ------------------------------------------------------------------------------------------

		void Machine::Reset()
		{
			for (int i = 0; i < NumElements; ++i)
			{
				Alphas[i] = 0.0;
				Targets[i] = 0.0;
				HoldLeft[i] = 0.0;
			}
			ActiveContext = Context::Calm;
			CalmS = 0.0;
			SinceObjectiveS = 1e9;
			GlanceLeftS = 0.0;
			bObjectiveCollapsed = true;
		}

		void Machine::Tick(double Dt, const Inputs& In, Mode M, const Rule* Rules)
		{
			if (!(Dt > 0.0)) Dt = 0.0;

			SinceObjectiveS = In.bObjectiveChanged ? 0.0 : SinceObjectiveS + Dt;
			GlanceLeftS = In.bGlance ? Tune.GlanceS : Max2(0.0, GlanceLeftS - Dt);

			// Highest wins (SYS_UI §5.2). "Objective" is the objective having just changed or being
			// close: a reason to show the tracker in full, but quieter than anything the dragon is doing.
			const bool bObjectiveContext = In.bHasObjective && (SinceObjectiveS < Tune.ObjectiveFullS || In.bNearObjective);
			Context C = Context::Calm;
			if (In.bCutscene) C = Context::Cutscene;
			else if (In.bBound) C = Context::Bound;
			else if (In.bHunted) C = Context::Hunted;
			else if (In.bNearPeople) C = Context::NearPeople;
			else if (In.bAiming) C = Context::Aiming;
			else if (In.bManoeuvring) C = Context::Manoeuvring;
			else if (In.bGrounded) C = Context::Grounded;
			else if (bObjectiveContext) C = Context::Objective;
			ActiveContext = C;
			CalmS = C == Context::Calm ? CalmS + Dt : 0.0;

			ComputeTargets(In, M, Rules);

			// Fast in, slow out, and a dropping target waits HoldS first, so a moment's calm between two
			// manoeuvres does not blink the instruments. A cutscene takes the HUD away at once (as the
			// canvas HUD did): no hold.
			const double InRate = 1.0 / Max2(Tune.FadeInS, 1e-3);
			const double OutRate = 1.0 / Max2(Tune.FadeOutS, 1e-3);
			for (int i = 0; i < NumElements; ++i)
			{
				const double Tg = Targets[i];
				double& A = Alphas[i];
				if (Tg >= A)
				{
					HoldLeft[i] = Tune.HoldS;
					A = Min2(Tg, A + Dt * InRate);
					continue;
				}
				double FadeTime = Dt;
				if (In.bCutscene) HoldLeft[i] = 0.0;
				if (HoldLeft[i] > 0.0)
				{
					HoldLeft[i] -= Dt;
					if (HoldLeft[i] > 1e-9) continue;
					// The hold ran out part-way through this frame: only the rest of it fades.
					FadeTime = Clamp01(-HoldLeft[i] / Max2(Dt, 1e-9)) * Dt;
					HoldLeft[i] = 0.0;
				}
				A = Max2(Tg, A - FadeTime * OutRate);
			}
		}

		void Machine::ComputeTargets(const Inputs& In, Mode M, const Rule* Rules)
		{
			const bool bNominal = In.bConditionNominal;
			const bool bCutscene = ActiveContext == Context::Cutscene;

			// The calm baseline. The first CalmAfterS seconds after anything louder (and the first
			// seconds of play) are "settling": still mostly there, so the HUD never vanishes the moment a
			// manoeuvre ends. After that, true calm cruise: compass at 0.35 fading to nothing, the
			// tracker collapsed and then hidden.
			ContextRow Base;
			const bool bSettling = CalmS < Tune.CalmAfterS;
			if (bSettling)
				Base = ContextRow{ 0.8, CollapsedAlpha, 0.6, 1.0, 0.8 };
			else
				Base = ContextRow{ CalmS < Tune.CompassCalmOffS ? Tune.CompassCalmAlpha : 0.0,
					CalmS < Tune.ObjectiveHideS ? CollapsedAlpha : 0.0,
					0.0,
					// SYS_UI says 0 here, but a hurt dragon in calm cruise must still see it: the canvas HUD
					// always drew the health line under 99.5 (parity), so a quiet 0.6 stays.
					0.6,
					CalmS < Tune.ObjectiveHideS ? 0.6 : 0.3 };
			if (M == Mode::Minimal)
			{
				// Minimal: calm is empty (the context values still apply when something happens).
				Base.Compass = 0.0;
				Base.Objective = 0.0;
				Base.Instruments = 0.0;
				Base.Markers = 0.0;
			}

			ContextRow Row = Base;
			bool bObjectiveFull = false;
			switch (ActiveContext)
			{
			case Context::Cutscene:    Row = ContextRow{ 0.0, 0.0, 0.0, 0.0, 0.0 }; break;
			case Context::Bound:       Row = ContextRow{ 0.4, 0.0, 0.6, 1.0, 0.3 }; break;
			case Context::Hunted:      Row = ContextRow{ 1.0, CollapsedAlpha, 1.0, 1.0, 0.8 }; break;
			case Context::NearPeople:  Row = ContextRow{ 0.8, CollapsedAlpha, 0.7, 1.0, 0.8 }; break;
			case Context::Aiming:      Row = ContextRow{ 0.5, 0.0, 0.0, 0.6, 0.4 }; break;
			case Context::Manoeuvring: Row = ContextRow{ 0.8, CollapsedAlpha, 1.0, 1.0, 0.8 }; break;
			case Context::Grounded:    Row = ContextRow{ 0.6, CollapsedAlpha, 0.8, 1.0, 0.8 }; break;
			case Context::Objective:
				// "—" for instruments and condition: whatever calm says.
				Row = ContextRow{ 1.0, 1.0, Base.Instruments, Base.Condition, 1.0 };
				bObjectiveFull = true;
				break;
			case Context::Calm:
			default:
				break;
			}

			double T[NumElements] = {};
			T[ICompass] = Row.Compass;
			T[IObjective] = In.bHasObjective ? Row.Objective : 0.0;
			T[IInstruments] = Row.Instruments;
			T[ICondition] = bNominal ? 0.0 : Row.Condition;
			T[IMarkers] = Row.Markers;
			T[IPrompts] = bCutscene ? 0.0 : 1.0;
			T[IToasts] = bCutscene ? 0.0 : 1.0;
			T[ISubtitles] = 1.0;
			T[IReticle] = (!bCutscene && In.bAiming) ? 1.0 : 0.0;
			T[IStamina] = (!bCutscene && In.bStaminaUsed) ? 1.0 : 0.0;

			// A new objective (or one within 1 km) shows in full under any context that shows the tracker
			// at all: a change made while he happens to be turning must not arrive as a collapsed line.
			const bool bObjectiveFresh = In.bHasObjective && (SinceObjectiveS < Tune.ObjectiveFullS || In.bNearObjective);
			if (bObjectiveFresh && T[IObjective] > 0.0)
			{
				T[IObjective] = 1.0;
				bObjectiveFull = true;
			}

			// "Instruments are always drawn while the spark is below 6 or recharging."
			if (!bCutscene && In.bSparkLow) T[IInstruments] = Max2(T[IInstruments], 1.0);

			if (!bCutscene)
			{
				if (M == Mode::Full)
				{
					const double F = Tune.FullModeFloor;
					T[ICompass] = Max2(T[ICompass], F);
					T[IInstruments] = Max2(T[IInstruments], F);
					T[IMarkers] = Max2(T[IMarkers], F);
					if (In.bHasObjective) { T[IObjective] = Max2(T[IObjective], F); bObjectiveFull = true; }
					if (!bNominal) T[ICondition] = Max2(T[ICondition], F);
				}
				else if (M == Mode::Off)
				{
					// Only the prompts and the subtitles (in M2 also the struggle widget and threat ring).
					for (int i = 0; i < NumElements; ++i)
						if (i != IPrompts && i != ISubtitles) T[i] = 0.0;
				}

				// Glance asks for everything, whatever the mode (it is a deliberate key press).
				if (GlanceLeftS > 0.0)
				{
					T[ICompass] = 1.0;
					T[IInstruments] = 1.0;
					T[IMarkers] = 1.0;
					if (In.bHasObjective) { T[IObjective] = 1.0; bObjectiveFull = true; }
					if (!bNominal) T[ICondition] = 1.0;
					if (M == Mode::Off) T[IToasts] = 1.0;
				}
			}

			// The top band moves together: the island name and the clock follow the compass.
			T[IRegion] = T[ICompass];
			T[IClock] = T[ICompass];

			// Per-element rules last. Never always wins; Always beats the mode (HUD Off with the compass
			// on Always is a real wish) but not a cutscene, which owns the screen.
			if (Rules)
			{
				for (int i = 0; i < NumElements; ++i)
				{
					if (Rules[i] == Rule::Never) T[i] = 0.0;
					else if (Rules[i] == Rule::Always && (!bCutscene || i == ISubtitles))
					{
						if (i == IObjective && !In.bHasObjective) continue;
						T[i] = 1.0;
						if (i == IObjective) bObjectiveFull = true;
					}
				}
			}

			for (int i = 0; i < NumElements; ++i) Targets[i] = Clamp01(T[i]);
			bObjectiveCollapsed = !bObjectiveFull;
		}

		// ------------------------------------------------------------------------------------------
		// Manoeuvre
		// ------------------------------------------------------------------------------------------

		void Manoeuvre::Reset()
		{
			for (int i = 0; i < Ring; ++i)
			{
				Samples[i] = 0.0;
				SampleAge[i] = 0.0;
			}
			Head = 0;
			Count = 0;
			LeftS = 0.0;
		}

		void Manoeuvre::Tick(double Dt, double SpeedMS, double AglM, bool bGrounded, bool bKnifeOrRoll, bool bStaminaUse, bool bModeChanged)
		{
			if (!(Dt > 0.0)) Dt = 0.0;
			const double Speed = std::fabs(SpeedMS);

			for (int i = 0; i < Count; ++i) SampleAge[(Head - 1 - i + Ring) % Ring] += Dt;

			// Samples at most ~30 a second, so 32 slots always span a full second whatever the frame
			// rate: within 1/30 s the newest slot is overwritten with the newer speed.
			constexpr double MinSpacing = 1.0 / 30.0;
			const int Newest = (Head - 1 + Ring) % Ring;
			if (Count > 0 && SampleAge[Newest] < MinSpacing)
				Samples[Newest] = Speed;
			else
			{
				Samples[Head] = Speed;
				SampleAge[Head] = 0.0;
				Head = (Head + 1) % Ring;
				if (Count < Ring) ++Count;
			}

			// Speed change over the last second, relative to the older speed (floored so hovering
			// at walking pace does not count every small change as a manoeuvre).
			bool bSpeedChange = false;
			for (int i = 0; i < Count; ++i)
			{
				const int K = (Head - 1 - i + Ring) % Ring;
				if (SampleAge[K] > 1.0) break;
				const double Ref = Max2(Samples[K], 10.0);
				if (std::fabs(Speed - Samples[K]) > SpeedFrac * Ref)
				{
					bSpeedChange = true;
					break;
				}
			}

			const bool bLow = !bGrounded && AglM < LowAglM;
			if (bSpeedChange || bLow || bKnifeOrRoll || bStaminaUse || bModeChanged) LeftS = HoldS;
			else LeftS = Max2(0.0, LeftS - Dt);
		}

		// ------------------------------------------------------------------------------------------
		// Readout
		// ------------------------------------------------------------------------------------------

		void Readout::Tick(double Dt, double Value, double MaxHz, double Rate)
		{
			if (!bPrimed)
			{
				Snap(Value);
				return;
			}
			if (!(Dt > 0.0)) Dt = 0.0;
			SinceSample += Dt;
			const double Period = MaxHz > 0.0 ? 1.0 / MaxHz : 0.0;
			if (SinceSample + 1e-9 >= Period)
			{
				Target = Value;
				// Keep the cadence (a 60 Hz frame does not divide 0.1 s) without drifting after a stall.
				SinceSample = Period > 0.0 ? std::fmod(SinceSample, Period) : 0.0;
				if (SinceSample + 1e-9 >= Period) SinceSample = 0.0;
			}
			const double K = 1.0 - std::exp(-Max2(Rate, 0.0) * Dt);
			Shown += (Target - Shown) * K;
			if (std::fabs(Target - Shown) < 1e-3) Shown = Target;
		}

		void Readout::Snap(double Value)
		{
			Shown = Value;
			Target = Value;
			SinceSample = 0.0;
			bPrimed = true;
		}

		long long Readout::Rounded() const
		{
			return std::llround(Shown);
		}

		// ------------------------------------------------------------------------------------------
		// Geometry
		// ------------------------------------------------------------------------------------------

		double CompassOffset(double BearingDeg, double HeadingDeg)
		{
			double D = std::fmod(BearingDeg - HeadingDeg, 360.0);
			if (D < -180.0) D += 360.0;
			if (D >= 180.0) D -= 360.0;
			return D;
		}

		bool EdgePin(double Sx, double Sy, bool bBehind, double W, double H, double SideInset, double TopBottomInset,
			double& OutX, double& OutY, double& OutAngle)
		{
			const double Cx = W * 0.5, Cy = H * 0.5;
			// A box narrower than its insets (a tiny window) still has a centre to pin to.
			const double HalfW = Max2(0.0, Cx - SideInset);
			const double HalfH = Max2(0.0, Cy - TopBottomInset);

			double Dx = Sx - Cx, Dy = Sy - Cy;
			if (!bBehind && std::fabs(Dx) <= HalfW && std::fabs(Dy) <= HalfH)
			{
				OutX = Sx;
				OutY = Sy;
				OutAngle = (Dx == 0.0 && Dy == 0.0) ? 0.0 : std::atan2(Dy, Dx);
				return false;
			}

			// Behind the camera the perspective divide flips the point through the centre: mirror it
			// back so the chevron points the way he has to turn. Dead behind: point down.
			if (bBehind)
			{
				Dx = -Dx;
				Dy = -Dy;
			}
			if (std::fabs(Dx) < 1e-6 && std::fabs(Dy) < 1e-6)
			{
				Dx = 0.0;
				Dy = 1.0;
			}

			// Along the ray from the centre to the first edge of the box it crosses.
			const double Tx = std::fabs(Dx) > 1e-12 ? HalfW / std::fabs(Dx) : 1e300;
			const double Ty = std::fabs(Dy) > 1e-12 ? HalfH / std::fabs(Dy) : 1e300;
			const double T = Min2(Tx, Ty);
			OutX = Cx + Dx * T;
			OutY = Cy + Dy * T;
			OutAngle = std::atan2(Dy, Dx);
			return true;
		}
	}
}
