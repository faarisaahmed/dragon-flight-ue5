// DragonCore::Hud: the flight HUD's context machine (SYS_UI §5.2), manoeuvre detector, readouts and
// marker geometry (IMPL_M1C §7.4, §9.5).

#include "dtest.h"
#include "Core/DragonHudCore.h"

#include <cmath>

using namespace DragonCore::Hud;

namespace
{
	constexpr double Frame = 1.0 / 60.0;

	double A(const Machine& M, Element E) { return M.Alpha(E); }
	double T(const Machine& M, Element E) { return M.Target(E); }

	/** Runs the machine for Seconds at 60 Hz with the same inputs. */
	void Run(Machine& M, const Inputs& In, double Seconds, Mode Md = Mode::Contextual, const Rule* Rules = nullptr)
	{
		const int N = static_cast<int>(std::lround(Seconds / Frame));
		for (int i = 0; i < N; ++i) M.Tick(Frame, In, Md, Rules);
	}

	/** A machine that has been in calm cruise long enough for the compass to be gone. */
	Machine CalmMachine(const Inputs& In, Mode Md = Mode::Contextual)
	{
		Machine M;
		M.Reset();
		Run(M, In, 40.0, Md);
		return M;
	}

	Inputs Cruise()
	{
		Inputs In;
		In.bHasObjective = true;
		return In;
	}
}

// --- contexts ------------------------------------------------------------------------------------

TEST_CASE("hud machine: start of play is settling, not empty")
{
	Machine M;
	M.Reset();
	Inputs In = Cruise();
	Run(M, In, 1.0);
	CHECK(M.Active() == Context::Calm);
	CHECK_NEAR(T(M, Element::Compass), 0.8, 1e-9);
	CHECK_NEAR(T(M, Element::Region), 0.8, 1e-9);
	CHECK_NEAR(T(M, Element::Clock), 0.8, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.7, 1e-9);
	CHECK(M.IsObjectiveCollapsed());
	CHECK_NEAR(A(M, Element::Compass), 0.8, 1e-9);
}

TEST_CASE("hud machine: calm cruise fades compass to 0.35 then 0, hides the objective after 30 s")
{
	Machine M;
	M.Reset();
	Inputs In = Cruise();
	Run(M, In, 7.0);
	CHECK(M.Active() == Context::Calm);
	CHECK_NEAR(T(M, Element::Compass), 0.35, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.7, 1e-9);
	Run(M, In, 14.0);   // 21 s calm
	CHECK_NEAR(T(M, Element::Compass), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.7, 1e-9);
	Run(M, In, 10.0);   // 31 s calm
	CHECK_NEAR(T(M, Element::Objective), 0.0, 1e-9);
	Run(M, In, 3.0);
	CHECK_NEAR(A(M, Element::Objective), 0.0, 1e-9);
	CHECK_NEAR(A(M, Element::Compass), 0.0, 1e-9);
	CHECK(M.CalmSeconds() > 33.0);
}

TEST_CASE("hud machine: cutscene shows only subtitles, immediately")
{
	Inputs In = Cruise();
	In.bAiming = true;
	Machine M;
	M.Reset();
	Run(M, In, 2.0);
	CHECK(A(M, Element::Reticle) > 0.99);
	In.bCutscene = true;
	Run(M, In, 0.5);
	CHECK(M.Active() == Context::Cutscene);
	for (int i = 0; i < NumElements; ++i)
	{
		const Element E = static_cast<Element>(i);
		if (E == Element::Subtitles) CHECK_NEAR(T(M, E), 1.0, 1e-9);
		else CHECK_NEAR(T(M, E), 0.0, 1e-9);
	}
	// no hold in a cutscene: 0.9 s fade from 1 starts at once (0.5 s in: about 0.44 left)
	CHECK(A(M, Element::Reticle) < 0.5);
	Run(M, In, 0.5);
	CHECK_NEAR(A(M, Element::Reticle), 0.0, 1e-9);
	CHECK_NEAR(A(M, Element::Subtitles), 1.0, 1e-9);
}

TEST_CASE("hud machine: aiming")
{
	Inputs In = Cruise();
	In.bAiming = true;
	In.bConditionNominal = false;
	Machine M;
	M.Reset();
	Run(M, In, 1.0);
	CHECK(M.Active() == Context::Aiming);
	CHECK_NEAR(T(M, Element::Compass), 0.5, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Condition), 0.6, 1e-9);
	CHECK_NEAR(T(M, Element::Reticle), 1.0, 1e-9);
	// the spark below 6 keeps the instruments up even while aiming
	In.bSparkLow = true;
	Run(M, In, 0.2);
	CHECK_NEAR(T(M, Element::Instruments), 1.0, 1e-9);
}

TEST_CASE("hud machine: manoeuvring, grounded, objective contexts")
{
	Inputs In = Cruise();
	In.bManoeuvring = true;
	Machine M;
	M.Reset();
	Run(M, In, 1.0);
	CHECK(M.Active() == Context::Manoeuvring);
	CHECK_NEAR(T(M, Element::Compass), 0.8, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.7, 1e-9);
	CHECK(M.IsObjectiveCollapsed());

	In.bManoeuvring = false;
	In.bGrounded = true;
	Run(M, In, 1.0);
	CHECK(M.Active() == Context::Grounded);
	CHECK_NEAR(T(M, Element::Compass), 0.6, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.8, 1e-9);

	In.bGrounded = false;
	In.bObjectiveChanged = true;
	M.Tick(Frame, In, Mode::Contextual, nullptr);
	In.bObjectiveChanged = false;
	Run(M, In, 2.0);
	CHECK(M.Active() == Context::Objective);
	CHECK_NEAR(T(M, Element::Compass), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 1.0, 1e-9);
	CHECK(!M.IsObjectiveCollapsed());
	Run(M, In, 6.5);    // 8.5 s since the change
	CHECK(M.Active() == Context::Calm);
	CHECK(M.IsObjectiveCollapsed());
	CHECK(M.SinceObjectiveChange() > 8.0);

	// within 1 km keeps it full
	In.bNearObjective = true;
	Run(M, In, 0.1);
	CHECK(M.Active() == Context::Objective);
	CHECK(!M.IsObjectiveCollapsed());

	// no objective: nothing to show, whatever the context
	In.bHasObjective = false;
	Run(M, In, 0.1);
	CHECK(M.Active() == Context::Calm);
	CHECK_NEAR(T(M, Element::Objective), 0.0, 1e-9);
}

TEST_CASE("hud machine: a fresh objective shows in full even while manoeuvring, never while aiming")
{
	Inputs In = Cruise();
	In.bManoeuvring = true;
	Machine M;
	M.Reset();
	Run(M, In, 1.0);
	CHECK(M.IsObjectiveCollapsed());
	In.bObjectiveChanged = true;
	M.Tick(Frame, In, Mode::Contextual, nullptr);
	In.bObjectiveChanged = false;
	Run(M, In, 0.5);
	CHECK(M.Active() == Context::Manoeuvring);
	CHECK_NEAR(T(M, Element::Objective), 1.0, 1e-9);
	CHECK(!M.IsObjectiveCollapsed());
	In.bAiming = true;
	Run(M, In, 0.1);
	CHECK_NEAR(T(M, Element::Objective), 0.0, 1e-9);
	In.bAiming = false;
	Run(M, In, 8.0);
	CHECK(M.IsObjectiveCollapsed());
	CHECK_NEAR(T(M, Element::Objective), 0.7, 1e-9);
}

TEST_CASE("hud machine: M2 contexts rank above aiming")
{
	Inputs In = Cruise();
	In.bAiming = true;
	In.bNearPeople = true;
	In.bConditionNominal = false;
	Machine M;
	M.Reset();
	Run(M, In, 0.5);
	CHECK(M.Active() == Context::NearPeople);
	CHECK_NEAR(T(M, Element::Compass), 0.8, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.7, 1e-9);
	In.bHunted = true;
	Run(M, In, 0.5);
	CHECK(M.Active() == Context::Hunted);
	CHECK_NEAR(T(M, Element::Compass), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.7, 1e-9);
	In.bBound = true;
	Run(M, In, 0.5);
	CHECK(M.Active() == Context::Bound);
	CHECK_NEAR(T(M, Element::Compass), 0.4, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.6, 1e-9);
	CHECK_NEAR(T(M, Element::Condition), 1.0, 1e-9);
	In.bCutscene = true;
	Run(M, In, 0.1);
	CHECK(M.Active() == Context::Cutscene);
}

TEST_CASE("hud machine: condition is not drawn at all when nominal")
{
	Inputs In = Cruise();
	In.bManoeuvring = true;
	Machine M;
	M.Reset();
	Run(M, In, 1.0);
	CHECK_NEAR(T(M, Element::Condition), 0.0, 1e-9);
	In.bConditionNominal = false;
	Run(M, In, 1.0);
	CHECK_NEAR(T(M, Element::Condition), 1.0, 1e-9);
	// hurt in calm cruise still shows quietly (the canvas health line's parity)
	In.bManoeuvring = false;
	Run(M, In, 8.0);
	CHECK(M.Active() == Context::Calm);
	CHECK_NEAR(T(M, Element::Condition), 0.6, 1e-9);
}

TEST_CASE("hud machine: stamina and reticle follow their inputs")
{
	Inputs In = Cruise();
	Machine M;
	M.Reset();
	Run(M, In, 1.0);
	CHECK_NEAR(T(M, Element::Stamina), 0.0, 1e-9);
	In.bStaminaUsed = true;
	Run(M, In, 0.3);
	CHECK_NEAR(A(M, Element::Stamina), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Reticle), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Prompts), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Toasts), 1.0, 1e-9);
}

// --- modes and rules -----------------------------------------------------------------------------

TEST_CASE("hud machine: Full raises every target to 0.85")
{
	Inputs In = Cruise();
	Machine M = CalmMachine(In, Mode::Full);
	CHECK(M.Active() == Context::Calm);
	CHECK_NEAR(T(M, Element::Compass), 0.85, 1e-9);
	CHECK_NEAR(T(M, Element::Region), 0.85, 1e-9);
	CHECK_NEAR(T(M, Element::Clock), 0.85, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.85, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.85, 1e-9);
	CHECK(!M.IsObjectiveCollapsed());
	CHECK_NEAR(T(M, Element::Condition), 0.0, 1e-9);   // nominal: still not drawn
	CHECK_NEAR(T(M, Element::Reticle), 0.0, 1e-9);     // only when aiming
	In.bConditionNominal = false;
	Run(M, In, 0.1, Mode::Full);
	CHECK_NEAR(T(M, Element::Condition), 0.85, 1e-9);
	// a cutscene still owns the screen
	In.bCutscene = true;
	Run(M, In, 0.1, Mode::Full);
	CHECK_NEAR(T(M, Element::Compass), 0.0, 1e-9);
}

TEST_CASE("hud machine: Minimal is empty in calm, context values otherwise")
{
	Inputs In = Cruise();
	Machine M;
	M.Reset();
	Run(M, In, 1.0, Mode::Minimal);
	CHECK_NEAR(T(M, Element::Compass), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.0, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.0, 1e-9);
	In.bManoeuvring = true;
	Run(M, In, 0.5, Mode::Minimal);
	CHECK_NEAR(T(M, Element::Compass), 0.8, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Objective), 0.7, 1e-9);
	In.bManoeuvring = false;
	In.bObjectiveChanged = true;
	Run(M, In, 0.1, Mode::Minimal);
	CHECK(M.Active() == Context::Objective);
	CHECK_NEAR(T(M, Element::Objective), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.0, 1e-9);  // "—" over a Minimal calm
}

TEST_CASE("hud machine: Off keeps prompts and subtitles only")
{
	Inputs In = Cruise();
	In.bManoeuvring = true;
	In.bAiming = true;
	In.bConditionNominal = false;
	In.bSparkLow = true;
	In.bStaminaUsed = true;
	Machine M;
	M.Reset();
	Run(M, In, 1.0, Mode::Off);
	for (int i = 0; i < NumElements; ++i)
	{
		const Element E = static_cast<Element>(i);
		const bool bKept = E == Element::Prompts || E == Element::Subtitles;
		CHECK_NEAR(T(M, E), bKept ? 1.0 : 0.0, 1e-9);
	}
}

TEST_CASE("hud machine: rules Always and Never")
{
	Inputs In = Cruise();
	Rule Rules[NumElements];
	for (int i = 0; i < NumElements; ++i) Rules[i] = Rule::Auto;
	Rules[static_cast<int>(Element::Compass)] = Rule::Always;
	Rules[static_cast<int>(Element::Prompts)] = Rule::Never;
	Machine M;
	M.Reset();
	Run(M, In, 40.0, Mode::Off, Rules);
	CHECK_NEAR(T(M, Element::Compass), 1.0, 1e-9);     // Always beats Off
	CHECK_NEAR(T(M, Element::Prompts), 0.0, 1e-9);     // Never beats everything
	CHECK_NEAR(T(M, Element::Subtitles), 1.0, 1e-9);
	In.bCutscene = true;
	Run(M, In, 0.1, Mode::Off, Rules);
	CHECK_NEAR(T(M, Element::Compass), 0.0, 1e-9);     // but not a cutscene
}

TEST_CASE("hud machine: glance shows everything for 4 s")
{
	Inputs In = Cruise();
	Machine M = CalmMachine(In);
	CHECK_NEAR(A(M, Element::Compass), 0.0, 1e-9);
	In.bGlance = true;
	M.Tick(Frame, In, Mode::Contextual, nullptr);
	In.bGlance = false;
	Run(M, In, 0.25);
	CHECK_NEAR(A(M, Element::Compass), 1.0, 1e-9);
	CHECK_NEAR(A(M, Element::Instruments), 1.0, 1e-9);
	CHECK_NEAR(A(M, Element::Objective), 1.0, 1e-9);
	CHECK(!M.IsObjectiveCollapsed());
	Run(M, In, 3.5);
	CHECK_NEAR(T(M, Element::Compass), 1.0, 1e-9);
	Run(M, In, 0.4);    // 4.15 s
	CHECK_NEAR(T(M, Element::Compass), 0.0, 1e-9);
	// glance works under Off as well
	Machine O = CalmMachine(In, Mode::Off);
	In.bGlance = true;
	O.Tick(Frame, In, Mode::Off, nullptr);
	CHECK_NEAR(T(O, Element::Compass), 1.0, 1e-9);
}

// --- timing --------------------------------------------------------------------------------------

TEST_CASE("hud machine: fade in 180 ms, hold 0.6 s, fade out 900 ms")
{
	Inputs In = Cruise();
	Machine M = CalmMachine(In);
	REQUIRE(A(M, Element::Instruments) == 0.0);
	In.bManoeuvring = true;
	const double Dt = 0.01;
	for (int i = 0; i < 9; ++i) M.Tick(Dt, In, Mode::Contextual, nullptr);
	CHECK_NEAR(A(M, Element::Instruments), 0.5, 1e-6);     // linear: halfway at 90 ms
	for (int i = 0; i < 9; ++i) M.Tick(Dt, In, Mode::Contextual, nullptr);
	CHECK_NEAR(A(M, Element::Instruments), 1.0, 1e-6);

	// the target drops (calm: settling 0.6), the alpha holds 0.6 s first
	In.bManoeuvring = false;
	for (int i = 0; i < 59; ++i) M.Tick(Dt, In, Mode::Contextual, nullptr);
	CHECK_NEAR(A(M, Element::Instruments), 1.0, 1e-9);
	CHECK_NEAR(T(M, Element::Instruments), 0.6, 1e-9);
	for (int i = 0; i < 1 + 18; ++i) M.Tick(Dt, In, Mode::Contextual, nullptr);   // hold over + 180 ms
	CHECK_NEAR(A(M, Element::Instruments), 1.0 - 0.18 / 0.9, 2e-3);
	for (int i = 0; i < 40; ++i) M.Tick(Dt, In, Mode::Contextual, nullptr);
	CHECK_NEAR(A(M, Element::Instruments), 0.6, 1e-9);

	// tuned timings are used
	Tuning Tu;
	Tu.FadeInS = 0.5;
	M.SetTuning(Tu);
	CHECK_NEAR(M.GetTuning().FadeInS, 0.5, 1e-12);
	Machine N = CalmMachine(Cruise());
	N.SetTuning(Tu);
	In.bManoeuvring = true;
	for (int i = 0; i < 25; ++i) N.Tick(Dt, In, Mode::Contextual, nullptr);
	CHECK_NEAR(A(N, Element::Instruments), 0.5, 1e-6);
}

TEST_CASE("hud machine: a target that comes back during the hold never dips")
{
	Inputs In = Cruise();
	In.bManoeuvring = true;
	Machine M;
	M.Reset();
	Run(M, In, 1.0);
	In.bManoeuvring = false;
	Run(M, In, 0.4);
	In.bManoeuvring = true;
	Run(M, In, 0.1);
	In.bManoeuvring = false;
	Run(M, In, 0.4);
	CHECK_NEAR(A(M, Element::Instruments), 1.0, 1e-9);
}

TEST_CASE("hud machine: Reset and zero/negative dt")
{
	Machine M;
	M.Reset();
	Inputs In = Cruise();
	M.Tick(-1.0, In, Mode::Contextual, nullptr);
	M.Tick(0.0, In, Mode::Contextual, nullptr);
	CHECK_NEAR(A(M, Element::Compass), 0.0, 1e-12);
	CHECK(M.CalmSeconds() == 0.0);
	Run(M, In, 2.0);
	M.Reset();
	CHECK_NEAR(A(M, Element::Compass), 0.0, 1e-12);
	CHECK(M.SinceObjectiveChange() > 1e8);
}

// --- manoeuvre -----------------------------------------------------------------------------------

TEST_CASE("manoeuvre: steady flight is not a manoeuvre")
{
	Manoeuvre Mv;
	Mv.Reset();
	for (int i = 0; i < 600; ++i) Mv.Tick(Frame, 55.0, 300.0, false, false, false, false);
	CHECK(!Mv.IsActive());
	// small changes (5 %) neither
	for (int i = 0; i < 120; ++i) Mv.Tick(Frame, 55.0 + 2.5 * std::sin(i * 0.05), 300.0, false, false, false, false);
	CHECK(!Mv.IsActive());
}

TEST_CASE("manoeuvre: a speed change over 15 % in a second triggers, holds 6 s")
{
	Manoeuvre Mv;
	Mv.Reset();
	for (int i = 0; i < 120; ++i) Mv.Tick(Frame, 55.0, 300.0, false, false, false, false);
	// 55 -> 66 m/s (20 %) over 0.8 s
	for (int i = 0; i < 48; ++i) Mv.Tick(Frame, 55.0 + 11.0 * (i + 1) / 48.0, 300.0, false, false, false, false);
	CHECK(Mv.IsActive());
	for (int i = 0; i < 6 * 60 + 60; ++i) Mv.Tick(Frame, 66.0, 300.0, false, false, false, false);
	CHECK(!Mv.IsActive());

	// a slow drift (15 % over 3 s) never exceeds the per-second threshold
	Manoeuvre Slow;
	Slow.Reset();
	for (int i = 0; i < 120; ++i) Slow.Tick(Frame, 55.0, 300.0, false, false, false, false);
	for (int i = 0; i < 180; ++i) Slow.Tick(Frame, 55.0 + 8.0 * i / 180.0, 300.0, false, false, false, false);
	CHECK(!Slow.IsActive());
}

TEST_CASE("manoeuvre: the one-second window holds at high and low frame rates")
{
	for (double Hz : { 30.0, 60.0, 144.0, 240.0 })
	{
		const double Dt = 1.0 / Hz;
		Manoeuvre Mv;
		Mv.Reset();
		const int Steady = static_cast<int>(Hz * 2);
		for (int i = 0; i < Steady; ++i) Mv.Tick(Dt, 50.0, 300.0, false, false, false, false);
		// +20 % in one step, then compare 0.9 s later: the old speed must still be in the window
		Mv.Tick(Dt, 60.0, 300.0, false, false, false, false);
		CHECK_MSG(Mv.IsActive(), "Hz " + dtest::Num(Hz));
		Manoeuvre Late;
		Late.Reset();
		for (int i = 0; i < Steady; ++i) Late.Tick(Dt, 50.0, 300.0, false, false, false, false);
		// ramp +20 % across 0.9 s: the start is still inside the last second at the end
		const int Ramp = static_cast<int>(Hz * 0.9);
		for (int i = 1; i <= Ramp; ++i) Late.Tick(Dt, 50.0 + 10.0 * i / Ramp, 300.0, false, false, false, false);
		CHECK_MSG(Late.IsActive(), "ramp Hz " + dtest::Num(Hz));
	}
}

TEST_CASE("manoeuvre: low AGL (in the air only), knife/roll, stamina, mode change")
{
	Manoeuvre Mv;
	Mv.Reset();
	Mv.Tick(Frame, 55.0, 40.0, false, false, false, false);
	CHECK(Mv.IsActive());
	Mv.Reset();
	Mv.Tick(Frame, 0.0, 0.0, true, false, false, false);
	CHECK(!Mv.IsActive());
	Mv.Tick(Frame, 0.0, 0.0, true, true, false, false);
	CHECK(Mv.IsActive());
	Mv.Reset();
	Mv.Tick(Frame, 55.0, 300.0, false, false, true, false);
	CHECK(Mv.IsActive());
	Mv.Reset();
	Mv.Tick(Frame, 55.0, 300.0, false, false, false, true);
	CHECK(Mv.IsActive());
	// the hold restarts with every trigger
	for (int i = 0; i < 300; ++i) Mv.Tick(Frame, 55.0, 300.0, false, false, false, false);
	CHECK(Mv.IsActive());
	Mv.Tick(Frame, 55.0, 300.0, false, true, false, false);
	for (int i = 0; i < 300; ++i) Mv.Tick(Frame, 55.0, 300.0, false, false, false, false);
	CHECK(Mv.IsActive());
	for (int i = 0; i < 70; ++i) Mv.Tick(Frame, 55.0, 300.0, false, false, false, false);
	CHECK(!Mv.IsActive());
}

// --- readout -------------------------------------------------------------------------------------

TEST_CASE("readout: the target is sampled at most 10 times a second")
{
	Readout R;
	R.Tick(Frame, 100.0);
	CHECK(R.bPrimed);
	CHECK(R.Rounded() == 100);
	int Changes = 0;
	double Last = R.Target;
	for (int i = 1; i <= 60; ++i)
	{
		R.Tick(Frame, 100.0 + i);   // changes every frame
		if (R.Target != Last) { ++Changes; Last = R.Target; }
	}
	CHECK(Changes >= 9);
	CHECK(Changes <= 10);
}

TEST_CASE("readout: eases toward the target at 12/s, then rounds")
{
	Readout R;
	R.Snap(0.0);
	R.SinceSample = 1.0;    // the next tick samples
	R.Tick(0.05, 100.0);
	CHECK_NEAR(R.Target, 100.0, 1e-12);
	CHECK_NEAR(R.Shown, 100.0 * (1.0 - std::exp(-12.0 * 0.05)), 1e-9);
	for (int i = 0; i < 120; ++i) R.Tick(Frame, 100.0);
	CHECK(R.Rounded() == 100);
	CHECK_NEAR(R.Shown, 100.0, 1e-12);
	R.Snap(42.4);
	CHECK(R.Rounded() == 42);
	R.Snap(-3.6);
	CHECK(R.Rounded() == -4);
}

TEST_CASE("readout: a constant value never moves")
{
	Readout R;
	for (int i = 0; i < 600; ++i) R.Tick(Frame, 420.0);
	CHECK_NEAR(R.Shown, 420.0, 1e-12);
	CHECK(R.Rounded() == 420);
}

// --- geometry ------------------------------------------------------------------------------------

TEST_CASE("compass offset wraps into [-180, 180)")
{
	CHECK_NEAR(CompassOffset(10.0, 350.0), 20.0, 1e-9);
	CHECK_NEAR(CompassOffset(350.0, 10.0), -20.0, 1e-9);
	CHECK_NEAR(CompassOffset(90.0, 90.0), 0.0, 1e-9);
	CHECK_NEAR(CompassOffset(270.0, 90.0), -180.0, 1e-9);
	CHECK_NEAR(CompassOffset(-90.0, 0.0), -90.0, 1e-9);
	CHECK_NEAR(CompassOffset(725.0, 0.0), 5.0, 1e-9);
}

TEST_CASE("edge pin: inside the box stays put")
{
	double X = 0, Y = 0, Ang = 0;
	CHECK(!EdgePin(1000.0, 500.0, false, 1920.0, 1080.0, 64.0, 150.0, X, Y, Ang));
	CHECK_NEAR(X, 1000.0, 1e-9);
	CHECK_NEAR(Y, 500.0, 1e-9);
}

TEST_CASE("edge pin: the four sides, along the ray from the centre")
{
	const double W = 1920.0, H = 1080.0, S = 64.0, TB = 150.0;
	double X = 0, Y = 0, Ang = 0;
	// right
	CHECK(EdgePin(4000.0, 540.0, false, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(X, W - S, 1e-9);
	CHECK_NEAR(Y, 540.0, 1e-9);
	CHECK_NEAR(Ang, 0.0, 1e-9);
	// left
	CHECK(EdgePin(-500.0, 540.0, false, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(X, S, 1e-9);
	CHECK_NEAR(std::fabs(Ang), 3.14159265358979, 1e-9);
	// top
	CHECK(EdgePin(960.0, -300.0, false, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(Y, TB, 1e-9);
	CHECK_NEAR(X, 960.0, 1e-9);
	CHECK_NEAR(Ang, -3.14159265358979 / 2.0, 1e-9);
	// bottom
	CHECK(EdgePin(960.0, 5000.0, false, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(Y, H - TB, 1e-9);
	CHECK_NEAR(Ang, 3.14159265358979 / 2.0, 1e-9);
	// diagonal: stays on the ray (slope kept)
	CHECK(EdgePin(960.0 + 2000.0, 540.0 + 400.0, false, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(X, W - S, 1e-9);
	CHECK_NEAR((Y - 540.0) / (X - 960.0), 400.0 / 2000.0, 1e-9);
	CHECK(Y >= TB && Y <= H - TB);
	// steep diagonal hits the top/bottom instead
	CHECK(EdgePin(960.0 + 300.0, 540.0 + 3000.0, false, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(Y, H - TB, 1e-9);
	CHECK_NEAR((X - 960.0) / (Y - 540.0), 300.0 / 3000.0, 1e-9);
}

TEST_CASE("edge pin: behind the camera is mirrored and always pinned")
{
	const double W = 1920.0, H = 1080.0, S = 64.0, TB = 150.0;
	double X = 0, Y = 0, Ang = 0;
	// projected left of centre while behind = really to the right
	CHECK(EdgePin(800.0, 540.0, true, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(X, W - S, 1e-9);
	CHECK_NEAR(Y, 540.0, 1e-9);
	CHECK_NEAR(Ang, 0.0, 1e-9);
	// projected above while behind = below
	CHECK(EdgePin(960.0, 100.0, true, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(Y, H - TB, 1e-9);
	// dead behind: straight down
	CHECK(EdgePin(960.0, 540.0, true, W, H, S, TB, X, Y, Ang));
	CHECK_NEAR(X, 960.0, 1e-9);
	CHECK_NEAR(Y, H - TB, 1e-9);
	CHECK_NEAR(Ang, 3.14159265358979 / 2.0, 1e-9);
}

TEST_CASE("edge pin: a box smaller than its insets pins to the centre")
{
	double X = 0, Y = 0, Ang = 0;
	CHECK(EdgePin(500.0, 50.0, false, 100.0, 100.0, 64.0, 64.0, X, Y, Ang));
	CHECK_NEAR(X, 50.0, 1e-9);
	CHECK_NEAR(Y, 50.0, 1e-9);
}
