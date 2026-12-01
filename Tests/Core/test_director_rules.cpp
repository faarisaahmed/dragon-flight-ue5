// DragonCore::Hunt::{Brain, Director}: the rules that make the hunt fair and readable (IMPL_M2 §5;
// SYS_Hunters §5.1, §5.2, §12). Every fair-play rule the player relies on is proven here: the stage
// table and its hysteresis, the throw cap, stagger, no chain-lock, the mercy window, the struggle
// and captivity refusals, and that a knock-down is always 45-75 s.

#include "dtest.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntDirector.h"

#include <cmath>
#include <vector>

namespace H = DragonCore::Hunt;
namespace Br = DragonCore::Hunt::Brain;
namespace D = DragonCore::Hunt::Director;
using DragonCore::Vec3;
using H::Stage;

namespace
{
	D::DragonView Low(double Agl, double Speed)
	{
		D::DragonView V;
		V.AglM = Agl;
		V.SpeedMS = Speed;
		return V;
	}

	D::SquadView Squad(int Members = 8)
	{
		D::SquadView S;
		S.Members = Members;
		S.Standing = Members;
		S.NearestThrowerM = 50.0;
		return S;
	}

	/** One evaluation from a fresh stage (no pending hold). */
	Stage Rule(const D::DragonView& V, const D::SquadView& S, Stage From = Stage::None)
	{
		double Pending = 0.0;
		return D::Evaluate(From, 0.0, Pending, V, S, 0.5);
	}
}

// --- stages ---------------------------------------------------------------------------------------

TEST_CASE("director: every stage rule, first match wins")
{
	const D::SquadView S = Squad();
	CHECK(Rule(Low(200.0, 50.0), S) == Stage::Shadow);    // high
	CHECK(Rule(Low(20.0, 95.0), S) == Stage::Shadow);     // fast
	CHECK(Rule(Low(30.0, 40.0), S) == Stage::Pin);
	CHECK(Rule(Low(60.0, 40.0), S) == Stage::Shadow);     // between the bands: watched, not pinned
	D::SquadView FarThrowers = S;
	FarThrowers.NearestThrowerM = 120.0;
	CHECK(Rule(Low(30.0, 40.0), FarThrowers) == Stage::Shadow);

	D::DragonView G = Low(0.0, 0.0);
	G.bGrounded = true;
	CHECK(Rule(G, S) == Stage::Close);
	D::DragonView Sw = Low(0.0, 3.0);
	Sw.bSwimming = true;
	CHECK(Rule(Sw, S) == Stage::Close);
	D::DragonView B40 = Low(200.0, 100.0);   // high and fast but bound
	B40.Bind = 40.0;
	CHECK(Rule(B40, S) == Stage::Close);
	B40.Bind = 39.9;
	CHECK(Rule(B40, S) == Stage::Shadow);
	D::DragonView B70 = G;
	B70.Bind = 70.0;
	CHECK(Rule(B70, S) == Stage::Bind);

	D::SquadView Cap = S;
	Cap.bCaptureConditions = true;
	CHECK(Rule(B70, Cap) == Stage::Secure);
	Cap.bCaptureAllowed = false;   // before Ch V: a chase, not a capture
	CHECK(Rule(B70, Cap) == Stage::Bind);

	// Fallback beats everything: Fled + half the Down >= 60 % of the lag...
	D::SquadView Broken = Cap;
	Broken.bCaptureAllowed = true;
	Broken.Down = 4;
	Broken.Fled = 3;
	CHECK(Rule(B70, Broken) == Stage::Fallback);   // 3 + 2 = 5 of 8
	Broken.Fled = 2;
	CHECK(Rule(B70, Broken) == Stage::Secure);     // 2 + 2 = 4 of 8 is not 60 %
	Broken.Fled = 0;
	Broken.Down = 8;
	CHECK(Rule(B70, Broken) == Stage::Secure);     // everyone flat: they get up (a spark-heavy dragon does not win by it)
	Broken.Fled = 5;
	Broken.Down = 0;
	CHECK(Rule(B70, Broken) == Stage::Fallback);   // 5 of 8 ran
	// ...or he is far from the camp and unseen for 14 s.
	D::DragonView Gone = Low(30.0, 40.0);
	Gone.DistToCampM = 1600.0;
	Gone.SinceSeenS = 14.5;
	CHECK(Rule(Gone, S) == Stage::Fallback);
	Gone.SinceSeenS = 13.0;
	CHECK(Rule(Gone, S) == Stage::Pin);
	Gone.DistToCampM = 1400.0;
	Gone.SinceSeenS = 60.0;
	CHECK(Rule(Gone, S) == Stage::Pin);
}

TEST_CASE("director: escalation is immediate, easing off waits 0.5 s")
{
	const D::SquadView S = Squad();
	double Pending = 0.0;
	Stage St = Stage::None;
	St = D::Evaluate(St, 0.0, Pending, Low(30.0, 40.0), S, 0.5);
	CHECK(St == Stage::Pin);
	D::DragonView G = Low(0.0, 0.0);
	G.bGrounded = true;
	St = D::Evaluate(St, 0.5, Pending, G, S, 0.5);
	CHECK(St == Stage::Close);

	// He takes off again (Pin's rule): the first evaluation only starts the hold...
	St = D::Evaluate(St, 0.5, Pending, Low(30.0, 40.0), S, 0.5);
	CHECK(St == Stage::Close);
	// ...the next one, 0.5 s later with the rule still holding, steps down.
	St = D::Evaluate(St, 1.0, Pending, Low(30.0, 40.0), S, 0.5);
	CHECK(St == Stage::Pin);
	CHECK_EQ(Pending, 0.0);

	// At 60 Hz the hold is 0.5 s of frames, not one frame.
	St = Stage::Close;
	Pending = 0.0;
	int Frames = 0;
	while (St == Stage::Close && Frames < 100)
	{
		St = D::Evaluate(St, 1.0, Pending, Low(30.0, 40.0), S, 1.0 / 60.0);
		++Frames;
	}
	CHECK(St == Stage::Pin);
	CHECK(Frames >= 30 && Frames <= 32);

	// A flicker back resets the hold.
	St = Stage::Close;
	Pending = 0.0;
	St = D::Evaluate(St, 1.0, Pending, Low(30.0, 40.0), S, 0.5);   // starts
	St = D::Evaluate(St, 1.0, Pending, G, S, 0.5);                 // Close again: reset
	CHECK_EQ(Pending, 0.0);
	St = D::Evaluate(St, 1.0, Pending, Low(30.0, 40.0), S, 0.5);   // starts again
	CHECK(St == Stage::Close);
	St = D::Evaluate(St, 1.0, Pending, Low(30.0, 40.0), S, 0.5);
	CHECK(St == Stage::Pin);

	// Secure is immediate from anywhere (it is the highest but Fallback anyway), and so is Fallback.
	D::SquadView Cap = S;
	Cap.bCaptureConditions = true;
	Pending = 0.0;
	CHECK(D::Evaluate(Stage::Shadow, 0.0, Pending, G, Cap, 0.1) == Stage::Secure);
	D::SquadView Broken = S;
	Broken.Fled = 5;
	CHECK(D::Evaluate(Stage::Bind, 0.0, Pending, G, Broken, 0.1) == Stage::Fallback);
}

TEST_CASE("director: the Bind stage gives up after 25 s without a throw")
{
	const D::SquadView S = Squad();
	double Pending = 0.0;
	D::DragonView G = Low(0.0, 0.0);
	G.bGrounded = true;
	G.Bind = 76.0;
	G.SinceThrowS = 24.9;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, G, S, 0.5) == Stage::Bind);
	G.SinceThrowS = 25.1;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, G, S, 0.5) == Stage::Fallback);
	// Not while the capture clock runs, and not once he is held (100): then it is the men's to close in.
	G.bCaptureClock = true;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, G, S, 0.5) == Stage::Bind);
	G.bCaptureClock = false;
	G.Bind = 100.0;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, G, S, 0.5) == Stage::Bind);
	// Only from the Bind stage: entering it is not giving up.
	G.Bind = 76.0;
	CHECK(D::Evaluate(Stage::Close, 30.0, Pending, G, S, 0.5) == Stage::Bind);
}

TEST_CASE("director: at Bind 100 the lag gives up when the capture clock cannot run")
{
	// C10 (capture not yet allowed in the saga) or a dragon in the water: nothing more can be thrown (Full)
	// and nothing can take him, so after 25 s they let him be (the nets then decay).
	D::SquadView NotYet = Squad();
	NotYet.bCaptureAllowed = false;
	double Pending = 0.0;
	D::DragonView G = Low(0.0, 0.0);
	G.bGrounded = true;
	G.Bind = 100.0;
	G.SinceThrowS = 24.9;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, G, NotYet, 0.5) == Stage::Bind);
	G.SinceThrowS = 25.1;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, G, NotYet, 0.5) == Stage::Fallback);

	const D::SquadView S = Squad();
	D::DragonView Swim = Low(0.0, 0.0);
	Swim.bSwimming = true;
	Swim.Bind = 100.0;
	Swim.SinceThrowS = 25.1;
	Pending = 0.0;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, Swim, S, 0.5) == Stage::Fallback);
	// Grounded with capture allowed: still the men's to close in.
	G.bGrounded = true;
	CHECK(D::Evaluate(Stage::Bind, 30.0, Pending, G, S, 0.5) == Stage::Bind);
}

TEST_CASE("director: Fallback is final")
{
	const D::SquadView S = Squad();
	double Pending = 0.0;
	D::DragonView G = Low(0.0, 0.0);
	G.bGrounded = true;
	G.Bind = 100.0;
	D::SquadView Cap = S;
	Cap.bCaptureConditions = true;
	for (int i = 0; i < 10; ++i) CHECK(D::Evaluate(Stage::Fallback, i * 0.5, Pending, G, Cap, 0.5) == Stage::Fallback);
}

TEST_CASE("director: horns on entering a stage")
{
	bool bSound = false;
	CHECK(D::HornOnEnter(Stage::None, Stage::Shadow, bSound) == H::HornCall::Sighted);
	CHECK(bSound);
	D::HornOnEnter(Stage::Pin, Stage::Shadow, bSound);
	CHECK(!bSound);
	CHECK(D::HornOnEnter(Stage::Shadow, Stage::Pin, bSound) == H::HornCall::Converge);
	CHECK(bSound);
	CHECK(D::HornOnEnter(Stage::Pin, Stage::Close, bSound) == H::HornCall::Down);
	CHECK(bSound);
	CHECK(D::HornOnEnter(Stage::None, Stage::Bind, bSound) == H::HornCall::Down);
	CHECK(bSound);
	CHECK(D::HornOnEnter(Stage::Close, Stage::Bind, bSound) == H::HornCall::Count);
	CHECK(!bSound);
	CHECK(D::HornOnEnter(Stage::Bind, Stage::Fallback, bSound) == H::HornCall::Away);
	CHECK(bSound);
	CHECK(D::HornOnEnter(Stage::Bind, Stage::Secure, bSound) == H::HornCall::Count);
	CHECK(!bSound);
}

// --- the throw scheduler -----------------------------------------------------------------------------

TEST_CASE("throws: cap of 2 in flight, wind-ups counted by the caller")
{
	D::ThrowScheduler Ts;
	Ts.SetTuning(H::TuningFor(H::Difficulty::Watchful));
	CHECK(Ts.Check(10.0, 0, 99.0, false, false) == D::Refusal::None);
	CHECK(Ts.Check(10.0, 1, 99.0, false, false) == D::Refusal::None);
	// One net in the air and one man winding up: the caller counts both.
	CHECK(Ts.Check(10.0, 2, 99.0, false, false) == D::Refusal::Cap);
	CHECK(Ts.Check(10.0, 3, 99.0, false, false) == D::Refusal::Cap);
}

TEST_CASE("throws: Full at Bind 100 or with the capture clock; one at a time from Bind 70")
{
	D::ThrowScheduler Ts;
	Ts.SetTuning(H::TuningFor(H::Difficulty::Relentless));
	CHECK(Ts.Check(10.0, 0, 99.0, false, false, 100.0) == D::Refusal::Full);
	CHECK(Ts.Check(10.0, 0, 99.0, false, false, 99.0, true) == D::Refusal::Full);
	CHECK(Ts.Check(10.0, 0, 99.0, false, false, 99.0, false) == D::Refusal::None);
	CHECK(Ts.Check(10.0, 1, 99.0, false, false, 69.0) == D::Refusal::None);
	CHECK(Ts.Check(10.0, 1, 99.0, false, false, 72.0) == D::Refusal::Cap);
	// The struggle and captivity still say why first.
	CHECK(Ts.Check(10.0, 0, 99.0, true, false, 100.0) == D::Refusal::Struggle);
}

TEST_CASE("throws: the chain-lock is longer on the ground, by difficulty")
{
	D::ThrowScheduler Ts;
	Ts.SetTuning(H::TuningFor(H::Difficulty::Watchful));
	CHECK(Ts.Check(10.0, 0, 1.2, false, false, 24.0, false, false) == D::Refusal::None);
	CHECK(Ts.Check(10.0, 0, 4.9, false, false, 24.0, false, true) == D::Refusal::FreshSnare);
	CHECK(Ts.Check(10.0, 0, 5.0, false, false, 24.0, false, true) == D::Refusal::None);
	Ts.SetTuning(H::TuningFor(H::Difficulty::Gentle));
	CHECK(Ts.Check(10.0, 0, 9.9, false, false, 24.0, false, true) == D::Refusal::FreshSnare);
	CHECK(Ts.Check(10.0, 0, 10.0, false, false, 24.0, false, true) == D::Refusal::None);
	Ts.SetTuning(H::TuningFor(H::Difficulty::Relentless));
	CHECK(Ts.Check(10.0, 0, 1.5, false, false, 24.0, false, true) == D::Refusal::None);
	CHECK(Ts.Check(10.0, 0, 1.4, false, false, 24.0, false, true) == D::Refusal::FreshSnare);
}

TEST_CASE("throws: 0.55 s stagger, no chain-lock, 2 s mercy")
{
	D::ThrowScheduler Ts;
	Ts.SetTuning(H::TuningFor(H::Difficulty::Watchful));
	Ts.NoteThrow(10.0);
	CHECK(Ts.Check(10.5, 1, 99.0, false, false) == D::Refusal::Stagger);
	CHECK(Ts.Check(10.56, 1, 99.0, false, false) == D::Refusal::None);
	// The newest restraint under 1 s old: no throw (he gets a second to react to each net).
	CHECK(Ts.Check(20.0, 0, 0.99, false, false) == D::Refusal::FreshSnare);
	CHECK(Ts.Check(20.0, 0, 1.0, false, false) == D::Refusal::None);
	// After any shed, 2 s of grace.
	Ts.NoteShed(30.0);
	CHECK(Ts.Check(31.9, 0, 99.0, false, false) == D::Refusal::Mercy);
	CHECK(Ts.Check(32.0, 0, 99.0, false, false) == D::Refusal::None);
	CHECK_EQ(Ts.GetLastShed(), 30.0);
	CHECK_EQ(Ts.GetLastThrow(), 10.0);
	Ts.Reset();
	CHECK(Ts.Check(0.0, 0, 99.0, false, false) == D::Refusal::None);
}

TEST_CASE("throws: none during the struggle or captivity")
{
	D::ThrowScheduler Ts;
	Ts.SetTuning(H::TuningFor(H::Difficulty::Relentless));
	CHECK(Ts.Check(50.0, 0, 99.0, true, false) == D::Refusal::Struggle);
	CHECK(Ts.Check(50.0, 0, 99.0, false, true) == D::Refusal::Captive);
	CHECK(Ts.Check(50.0, 0, 99.0, true, true) == D::Refusal::Captive);
}

TEST_CASE("throws: Gentle and Relentless tuning")
{
	const H::Tuning G = H::TuningFor(H::Difficulty::Gentle);
	CHECK_EQ(G.ReachMul, 0.75);
	CHECK_EQ(G.Rate, 1.0);
	CHECK_EQ(G.Stagger, 1.2);
	CHECK_EQ(G.MaxInFlight, 1);
	CHECK_EQ(G.BindMul, 1.0);   // a net holds the same; Gentle is gentler by cadence
	CHECK_EQ(G.MercyS, 3.0);
	CHECK_EQ(G.AimMul, 0.7);
	CHECK_EQ(G.PursuitMul, 0.9);
	CHECK_EQ(G.OwnCooldownS, 5.0);
	CHECK_EQ(G.GroundChainLockS, 10.0);
	CHECK_EQ(G.CastWindUpS, 1.4);
	CHECK_EQ(G.FirstNetDelayS, 2.0);
	CHECK_EQ(G.StruggleAutoChance, 0.8);
	const H::Tuning R = H::TuningFor(H::Difficulty::Relentless);
	CHECK_EQ(R.ReachMul, 1.2);
	CHECK_EQ(R.Rate, 1.7);
	CHECK_EQ(R.Stagger, 0.4);
	CHECK_EQ(R.MaxInFlight, 3);
	CHECK_EQ(R.BindMul, 1.25);
	CHECK_EQ(R.MercyS, 1.2);
	CHECK_EQ(R.AimMul, 1.15);
	CHECK_EQ(R.PursuitMul, 1.1);
	CHECK_EQ(R.OwnCooldownS, 2.2);
	CHECK_EQ(R.GroundChainLockS, 1.5);
	CHECK_EQ(R.CastWindUpS, 1.0);
	CHECK_EQ(R.FirstNetDelayS, 0.0);
	CHECK_EQ(R.StruggleAutoChance, 0.45);
	const H::Tuning Wd = H::TuningFor(H::Difficulty::Watchful);
	CHECK_EQ(Wd.OwnCooldownS, 3.0);
	CHECK_EQ(Wd.GroundChainLockS, 5.0);
	CHECK_EQ(Wd.CastWindUpS, 1.0);
	CHECK_EQ(Wd.FirstNetDelayS, 1.0);
	CHECK_EQ(Wd.StruggleAutoChance, 0.6);
	const H::Tuning W = H::TuningFor(H::Difficulty::Watchful, 1.5, 1.5, 1.5, 1.5);   // sliders ignored
	CHECK_EQ(W.ReachMul, 1.0);
	CHECK_EQ(W.MaxInFlight, 2);
	const H::Tuning C = H::TuningFor(H::Difficulty::Custom, 1.2, 0.5, 3.0, 0.8);
	CHECK_NEAR(C.ReachMul, 1.2, 1e-12);
	CHECK_NEAR(C.AimMul, 0.5, 1e-12);
	CHECK_NEAR(C.BindMul, 1.5, 1e-12);   // clamped to the slider's 1.5
	CHECK_NEAR(C.PursuitMul, 0.8, 1e-12);
	CHECK_NEAR(C.Rate, 1.35 * 0.8, 1e-12);

	// Gentle: one in flight, 1.2 s apart, 3 s mercy.
	D::ThrowScheduler Ts;
	Ts.SetTuning(G);
	CHECK(Ts.Check(10.0, 1, 99.0, false, false) == D::Refusal::Cap);
	Ts.NoteThrow(10.0);
	CHECK(Ts.Check(11.15, 0, 99.0, false, false) == D::Refusal::Stagger);
	CHECK(Ts.Check(11.25, 0, 99.0, false, false) == D::Refusal::None);
	Ts.NoteShed(20.0);
	CHECK(Ts.Check(22.5, 0, 99.0, false, false) == D::Refusal::Mercy);
	// Relentless: three, 0.4 s, 1.2 s.
	Ts.SetTuning(R);
	Ts.Reset();
	CHECK(Ts.Check(10.0, 2, 99.0, false, false) == D::Refusal::None);
	Ts.NoteThrow(10.0);
	CHECK(Ts.Check(10.45, 0, 99.0, false, false) == D::Refusal::None);
	Ts.NoteShed(20.0);
	CHECK(Ts.Check(21.25, 0, 99.0, false, false) == D::Refusal::None);
}

TEST_CASE("throws: gear windows")
{
	CHECK(D::HandNetWindow(55.0, 59.0));
	CHECK(!D::HandNetWindow(55.1, 20.0));
	CHECK(!D::HandNetWindow(20.0, 60.0));
	CHECK(D::ThrowNetWindow(14.0, true, false, 0.0));
	CHECK(D::ThrowNetWindow(10.0, false, true, 0.0));
	CHECK(D::ThrowNetWindow(10.0, false, false, 5.9));
	CHECK(!D::ThrowNetWindow(10.0, false, false, 6.0));
	CHECK(!D::ThrowNetWindow(14.1, true, false, 0.0));
}

// --- slots, accuracy, the lead -----------------------------------------------------------------------

TEST_CASE("slots: the ring, and scoring prefers the rear and cover")
{
	std::vector<D::SlotCandidate> Ring;
	D::MakeRing(Vec3(100, 100, 5), 60.0, 12, Ring);
	REQUIRE(Ring.size() == 12u);
	for (const D::SlotCandidate& C : Ring) CHECK_NEAR(DragonCore::Dist(C.PosM, Vec3(100, 100, 5)), 60.0, 1e-9);
	CHECK_NEAR(Ring[0].PosM.X, 160.0, 1e-9);
	CHECK_NEAR(Ring[6].PosM.X, 40.0, 1e-9);

	// He faces +X: the slot straight behind (index 6, -X) wins with no cover anywhere.
	std::vector<D::SlotCandidate> A = Ring;
	D::ScoreSlots(Vec3(100, 100, 5), 0.0, Vec3(100, 100, 5), 60.0, A);
	CHECK_NEAR(A[0].PosM.X, 40.0, 1e-9);
	CHECK_NEAR(A[0].PosM.Y, 100.0, 1e-9);
	CHECK_NEAR(A[0].Score, 0.6, 1e-9);   // rear 1, cover 0, the thrower 60 m off: distance term 0
	for (size_t i = 1; i < A.size(); ++i) CHECK(A[i - 1].Score >= A[i].Score);
	CHECK_NEAR(A.back().Score, 0.0, 1e-9);   // straight in front of his eyes

	// Cover on a rear-quarter slot (index 5, 150 deg off) beats the open slot dead behind.
	std::vector<D::SlotCandidate> B = Ring;
	B[5].Cover = 1.0;
	D::ScoreSlots(Vec3(100, 100, 5), 0.0, Vec3(100, 100, 5), 60.0, B);
	CHECK_NEAR(B[0].PosM.X, Ring[5].PosM.X, 1e-9);
	CHECK_NEAR(B[0].PosM.Y, Ring[5].PosM.Y, 1e-9);

	// Slots 5 and 7 tie on rear-ness; with the thrower standing on slot 5, it wins on distance.
	std::vector<D::SlotCandidate> E = Ring;
	D::ScoreSlots(Vec3(100, 100, 5), 0.0, Ring[5].PosM, 60.0, E);
	int Rank5 = -1, Rank7 = -1;
	for (size_t i = 0; i < E.size(); ++i)
	{
		if (DragonCore::Dist(E[i].PosM, Ring[5].PosM) < 1e-9) Rank5 = static_cast<int>(i);
		if (DragonCore::Dist(E[i].PosM, Ring[7].PosM) < 1e-9) Rank7 = static_cast<int>(i);
	}
	CHECK(Rank5 >= 0 && Rank7 >= 0);
	CHECK(Rank5 < Rank7);
	CHECK_EQ(Rank5, 0);
}

TEST_CASE("accuracy: the web archer formula with the thrower's own vis")
{
	CHECK_NEAR(D::Accuracy(1.0, 0.0, 100.0, 0.0, 1.0), 0.95, 1e-12);
	CHECK_NEAR(D::Accuracy(0.5, 50.0, 100.0, 0.0, 1.0), 0.25 + 0.15, 1e-12);
	CHECK_NEAR(D::Accuracy(0.5, 50.0, 100.0, 1.0, 1.0), 0.125 + 0.15, 1e-12);
	CHECK_NEAR(D::Accuracy(0.0, 50.0, 100.0, 0.0, 1.0), 0.15, 1e-12);
	CHECK_NEAR(D::Accuracy(0.5, 200.0, 100.0, 0.0, 1.0), 0.08, 1e-12);   // past his range: the floor
	CHECK_NEAR(D::Accuracy(0.5, 50.0, 100.0, 0.0, 0.8), 0.4 * 0.8, 1e-12);
	CHECK_NEAR(D::Accuracy(1.0, 0.0, 100.0, 0.0, 1.15), 0.95, 1e-12);
	CHECK_NEAR(D::Accuracy(0.0, 0.0, 100.0, 0.0, 0.1), 0.08, 1e-12);
}

namespace
{
	/** Flies a ballistic throw for Tti and returns where it is. */
	Vec3 Fly(const Vec3& From, const Vec3& V, double T)
	{
		return Vec3(From.X + V.X * T, From.Y + V.Y * T, From.Z + V.Z * T - 0.5 * 9.81 * T * T);
	}
}

TEST_CASE("lead: hits a stationary target within 0.5 m at accuracy 0.95")
{
	const Vec3 From(0, 0, 1.6);
	for (uint32_t Seed = 1; Seed <= 40; ++Seed)
	{
		H::Rng R(Seed);
		const Vec3 Target(10.0 + 0.5 * Seed, 5.0 - 0.3 * Seed, 2.0 + 0.2 * Seed);   // all within a 26 m/s throw's reach
		double Tti = 0.0;
		const Vec3 V = D::LeadThrow(From, 26.0, Target, Vec3(), 0.995, R, Tti);   // (0.95 now carries the spread floor)
		CHECK_NEAR(V.Length(), 26.0, 1e-9);
		CHECK(Tti > 0.0);
		CHECK_MSG(DragonCore::Dist(Fly(From, V, Tti), Target) < 0.5, "seed " + std::to_string(Seed));
	}
	// Perfect accuracy: on the nose.
	H::Rng R(3);
	double Tti = 0.0;
	const Vec3 T(30, -12, 9);
	const Vec3 V = D::LeadThrow(From, 26.0, T, Vec3(), 1.0, R, Tti);
	CHECK(DragonCore::Dist(Fly(From, V, Tti), T) < 1e-6);
}

TEST_CASE("lead: leads a mover, spreads with poor accuracy, falls back to 35 deg out of range")
{
	const Vec3 From(0, 0, 1.6);
	H::Rng R(5);
	double Tti = 0.0;
	const Vec3 Target(40, 0, 10);
	const Vec3 Vel(0, 10, 0);
	const Vec3 V = D::LeadThrow(From, 26.0, Target, Vel, 1.0, R, Tti);
	// It throws ahead of him (0.92 of the lead), so it lands near where he will be.
	const Vec3 There = Fly(From, V, Tti);
	CHECK(There.Y > 0.0);
	CHECK_NEAR(There.Y, Vel.Y * Tti * 0.92, 0.3);

	// Accuracy 0.08: misses spread over (1 - 0.08) * AimSpreadK * d either way.
	double MaxMiss = 0.0;
	for (uint32_t Seed = 1; Seed <= 50; ++Seed)
	{
		H::Rng Rs(Seed);
		const Vec3 Vs = D::LeadThrow(From, 26.0, Target, Vec3(), 0.08, Rs, Tti);
		const double Miss = DragonCore::Dist(Fly(From, Vs, Tti), Target);
		if (Miss > MaxMiss) MaxMiss = Miss;
	}
	const double Lim = (0.92 * D::AimSpreadK + D::AimFloorK) * DragonCore::Dist(From, Target);
	CHECK(MaxMiss > 0.5);
	CHECK(MaxMiss <= Lim * std::sqrt(1.0 + 1.0 + 0.36) + 1e-6);

	// Out of reach for a 12 m/s cast: the 35 deg fallback.
	H::Rng Rf(1);
	const Vec3 Vf = D::LeadThrow(From, 12.0, Vec3(80, 0, 1.6), Vec3(), 1.0, Rf, Tti);
	CHECK_NEAR(std::atan2(Vf.Z, Vf.Length2D()), 35.0 * DragonCore::Pi / 180.0, 1e-9);
}

// --- the brain --------------------------------------------------------------------------------------

TEST_CASE("brain: calm -> suspicious at 0.3 -> alert at 1 with sight")
{
	Br::Mind M;
	H::Rng R(1);
	const Vec3 Self(0, 0, 0), Dragon(50, 0, 10);
	M.Aware = 0.29;
	CHECK(Br::Step(M, false, 0.1, true, Self, Dragon, R) == Br::Event::None);
	CHECK(M.St == H::State::Calm);
	M.Aware = 0.3;
	CHECK(Br::Step(M, false, 0.1, true, Self, Dragon, R) == Br::Event::BecameSuspicious);
	CHECK(M.St == H::State::Suspicious);
	CHECK(M.bHasPoi);
	CHECK(M.Poi == Dragon);
	CHECK_EQ(M.StateT, 0.0);
	// Aware >= 1 without sight is not enough; with sight it is.
	M.Aware = 1.2;
	CHECK(Br::Step(M, false, 0.1, true, Self, Dragon, R) != Br::Event::BecameAlert);
	CHECK(M.St != H::State::Alert);
	M.St = H::State::Suspicious;
	CHECK(Br::Step(M, true, 0.1, true, Self, Dragon, R) == Br::Event::BecameAlert);
	CHECK(M.St == H::State::Alert);
	CHECK_EQ(M.LostT, 0.0);
	// Alert stays alert while the meter is up, seen or not.
	CHECK(Br::Step(M, false, 0.1, true, Self, Vec3(60, 0, 10), R) == Br::Event::None);
	CHECK(M.St == H::State::Alert);
	CHECK(M.Poi == Dragon);   // where it WAS
	CHECK_NEAR(M.LostT, 0.1, 1e-12);
	// The meter drops below 1: a mobile man investigates, a fixed watch stays suspicious.
	M.Aware = 0.9;
	CHECK(Br::Step(M, false, 0.1, true, Self, Dragon, R) == Br::Event::LostHim);
	CHECK(M.St == H::State::Investigate);
	Br::Mind W;
	W.St = H::State::Alert;
	W.Aware = 0.9;
	CHECK(Br::Step(W, false, 0.1, false, Self, Dragon, R) == Br::Event::LostHim);
	CHECK(W.St == H::State::Suspicious);
}

TEST_CASE("brain: suspicious -> investigate after 1.8 s unseen, or calm")
{
	H::Rng R(1);
	const Vec3 Self(0, 0, 0), Dragon(50, 0, 10);
	Br::Mind M;
	M.Aware = 0.5;
	Br::Step(M, false, 0.1, true, Self, Dragon, R);
	REQUIRE(M.St == H::State::Suspicious);
	double T = 0.0;
	while (M.St == H::State::Suspicious && T < 5.0)
	{
		Br::Step(M, false, 0.1, true, Self, Dragon, R);
		T += 0.1;
	}
	CHECK(M.St == H::State::Investigate);
	CHECK_NEAR(T, 1.9, 0.11);

	// The POI is under his feet: no walk; after 4.5 s he settles, the meter capped at 0.15.
	Br::Mind N;
	N.Aware = 0.5;
	Br::Step(N, false, 0.1, true, Self, Vec3(2, 0, 0), R);
	REQUIRE(N.St == H::State::Suspicious);
	Br::Event Last = Br::Event::None;
	T = 0.0;
	while (N.St == H::State::Suspicious && T < 10.0)
	{
		Last = Br::Step(N, false, 0.1, true, Self, Vec3(2, 0, 0), R);
		T += 0.1;
	}
	CHECK(N.St == H::State::Calm);
	CHECK(Last == Br::Event::GaveUp);
	CHECK_NEAR(T, 4.6, 0.11);
	CHECK_NEAR(N.Aware, 0.15, 1e-12);

	// The meter fades below 0.1 after a second: calm.
	Br::Mind F;
	F.Aware = 0.35;
	Br::Step(F, false, 0.1, true, Self, Dragon, R);
	F.Aware = 0.05;
	Br::Step(F, true, 0.5, true, Self, Dragon, R);
	CHECK(F.St == H::State::Suspicious);
	CHECK(Br::Step(F, true, 0.6, true, Self, Dragon, R) == Br::Event::GaveUp);
	CHECK(F.St == H::State::Calm);
}

TEST_CASE("brain: investigate -> search 4-7 s -> gives up")
{
	H::Rng R(9);
	const Vec3 Self(0, 0, 0), Dragon(50, 0, 10);
	Br::Mind M;
	M.St = H::State::Investigate;
	M.Aware = 0.1;
	Br::Step(M, false, 0.1, true, Self, Dragon, R);
	CHECK_NEAR(M.Aware, 0.32, 1e-12);   // he will not forget on the way
	M.bArrived = true;
	Br::Step(M, false, 0.1, true, Self, Dragon, R);
	REQUIRE(M.St == H::State::Search);
	CHECK(M.SearchFor >= 4.0 && M.SearchFor <= 7.0);
	CHECK(!M.bArrived);
	const double For = M.SearchFor;
	double T = 0.0;
	Br::Event Last = Br::Event::None;
	M.Aware = 0.0;
	while (M.St == H::State::Search && T < 10.0)
	{
		Last = Br::Step(M, false, 0.1, true, Self, Dragon, R);
		T += 0.1;
		if (M.St == H::State::Search) CHECK(M.Aware >= 0.3 * (1.0 - M.StateT / For) - 1e-12);
	}
	CHECK(Last == Br::Event::GaveUp);
	CHECK(M.St == H::State::Calm);
	CHECK_EQ(M.Aware, 0.0);
	CHECK(!M.bHasPoi);
	CHECK_NEAR(T, For, 0.11);

	// Investigating more than 25 s ends in a search too.
	Br::Mind L;
	L.St = H::State::Investigate;
	for (int i = 0; i < 251; ++i) Br::Step(L, false, 0.1, true, Self, Dragon, R);
	CHECK(L.St == H::State::Search);

	// Search lengths cover 4..7 across seeds.
	double Lo = 99.0, Hi = 0.0;
	for (uint32_t Seed = 1; Seed < 200; ++Seed)
	{
		H::Rng Rs(Seed);
		Br::Mind S;
		S.St = H::State::Investigate;
		S.bArrived = true;
		Br::Step(S, false, 0.1, true, Self, Dragon, Rs);
		Lo = S.SearchFor < Lo ? S.SearchFor : Lo;
		Hi = S.SearchFor > Hi ? S.SearchFor : Hi;
	}
	CHECK(Lo >= 4.0);
	CHECK(Hi <= 7.0);
	CHECK(Hi - Lo > 2.5);
}

TEST_CASE("brain: notice, timers and the knock-down window")
{
	H::Rng R(3);
	Br::Mind M;
	Br::Notice(M, Vec3(5, 5, 0), 0.75);
	CHECK(M.St == H::State::Suspicious);
	CHECK_EQ(M.Aware, 0.75);
	CHECK(M.Poi == Vec3(5, 5, 0));
	Br::Notice(M, Vec3(6, 6, 0), 0.2);
	CHECK_EQ(M.Aware, 0.75);   // never lowers

	// Knocked: always 45..75 s, then a 2.2 s get-up, then Search with awareness 0.5.
	double Lo = 99.0, Hi = 0.0;
	for (uint32_t Seed = 0; Seed < 500; ++Seed)
	{
		H::Rng Rs(Seed);
		Br::Mind K;
		Br::Knock(K, Rs);
		CHECK(K.KnockTotal >= H::KnockMinS && K.KnockTotal <= H::KnockMaxS);
		Lo = K.KnockTotal < Lo ? K.KnockTotal : Lo;
		Hi = K.KnockTotal > Hi ? K.KnockTotal : Hi;
	}
	CHECK(Hi - Lo > 25.0);

	Br::Mind K;
	K.Aware = 1.4;
	K.St = H::State::Alert;
	Br::Knock(K, R);
	CHECK(K.St == H::State::Knocked);
	CHECK(Br::IsDown(K));
	CHECK(!Br::IsStanding(K));
	CHECK_EQ(Br::TurnRate(K), 0.0);
	// Step leaves a man on his back alone.
	CHECK(Br::Step(K, true, 0.1, true, Vec3(), Vec3(), R) == Br::Event::None);
	CHECK(K.St == H::State::Knocked);
	const double Total = K.KnockTotal;
	double T = 0.0;
	while (K.St == H::State::Knocked && T < 100.0)
	{
		Br::StepTimers(K, 0.1);
		T += 0.1;
	}
	CHECK_NEAR(T, Total, 0.11);
	CHECK(K.St == H::State::GettingUp);
	Br::Event Ev = Br::Event::None;
	T = 0.0;
	while (K.St == H::State::GettingUp && T < 10.0)
	{
		Ev = Br::StepTimers(K, 0.1);
		T += 0.1;
	}
	CHECK(Ev == Br::Event::GotUp);
	CHECK_NEAR(T, H::GetUpS, 0.11);
	CHECK(K.St == H::State::Search);
	CHECK_EQ(K.Aware, 0.5);
	CHECK_EQ(K.SearchFor, 6.0);
	CHECK(Br::IsStanding(K));

	// Stagger: 1.5..3 s, then back to a keen state; a knocked man is not staggered.
	Br::Mind S;
	S.St = H::State::Alert;
	S.Aware = 1.2;
	Br::Stagger(S, R);
	CHECK(S.St == H::State::Staggered);
	CHECK(S.StaggerLeft >= H::StaggerMinS && S.StaggerLeft <= H::StaggerMaxS);
	CHECK(Br::IsStanding(S));
	for (int i = 0; i < 31; ++i) Br::StepTimers(S, 0.1);
	CHECK(S.St == H::State::Alert);
	Br::Mind Calm;
	Br::Stagger(Calm, R);
	for (int i = 0; i < 31; ++i) Br::StepTimers(Calm, 0.1);
	CHECK(Calm.St == H::State::Suspicious);
	Br::Mind Down;
	Br::Knock(Down, R);
	Br::Stagger(Down, R);
	CHECK(Down.St == H::State::Knocked);
	// A sprawl (the throw-off) does not shorten a knock-down...
	Br::Sprawl(Down, R);
	CHECK(Down.St == H::State::Knocked);
	// ...and by itself is 2.5-5.5 s flat, then the 2.2 s get-up: 4.7-7.7 s off his feet, never a minute.
	for (int k = 0; k < 50; ++k)
	{
		Br::Mind Sp;
		Sp.St = H::State::Alert;
		Sp.Aware = 1.2;
		Br::Sprawl(Sp, R);
		CHECK(Sp.St == H::State::Sprawled);
		CHECK(Br::IsDown(Sp));
		CHECK(!Br::IsStanding(Sp));
		CHECK_EQ(Br::TurnRate(Sp), 0.0);
		CHECK(Br::Step(Sp, true, 0.1, true, Vec3(), Vec3(), R) == Br::Event::None);
		double Off = 0.0;
		while (Br::IsDown(Sp) && Off < 20.0)
		{
			Br::StepTimers(Sp, 0.05);
			Off += 0.05;
		}
		CHECK(Off >= H::SprawlMinS + H::GetUpS - 0.06 && Off <= H::SprawlMaxS + H::GetUpS + 0.06);
		CHECK(Sp.St == H::State::Search);
	}
	CHECK_EQ_STR(H::StateName(H::State::Sprawled), "sprawled");

	Br::Mind F;
	F.St = H::State::Fleeing;
	CHECK(!Br::IsStanding(F));
	CHECK(!Br::IsDown(F));
	Br::Mind A;
	A.St = H::State::Alert;
	CHECK_EQ(Br::TurnRate(A), Br::TurnAlert);
	A.St = H::State::Suspicious;
	CHECK_EQ(Br::TurnRate(A), Br::TurnSuspicious);
	A.St = H::State::Calm;
	CHECK_EQ(Br::TurnRate(A), Br::TurnCalm);
}

TEST_CASE("hunt core: attention table and names")
{
	CHECK_EQ(H::AttentionFor(H::Act::Sleep), 0.0);
	CHECK_EQ(H::AttentionFor(H::Act::Eat), 0.32);
	CHECK_EQ(H::AttentionFor(H::Act::Sit), 0.4);
	CHECK_EQ(H::AttentionFor(H::Act::Chat), 0.38);
	CHECK_EQ(H::AttentionFor(H::Act::Work), 0.42);
	CHECK_EQ(H::AttentionFor(H::Act::Tend), 0.5);
	CHECK_EQ(H::AttentionFor(H::Act::Stoop), 0.3);
	CHECK_EQ(H::AttentionFor(H::Act::Haul), 0.55);
	CHECK_EQ(H::AttentionFor(H::Act::Walk), 0.65);
	CHECK_EQ(H::AttentionFor(H::Act::Patrol), 0.85);
	CHECK_EQ(H::AttentionFor(H::Act::Guard), 1.0);
	CHECK_EQ(H::AttentionFor(H::Act::Roused), 1.0);
	CHECK_EQ(H::AttentionFor(H::Act::Run), 0.9);
	CHECK_EQ(H::AttentionFor(H::Act::WindUp), 1.0);
	CHECK_EQ(H::AttentionFor(H::Act::Brace), 1.0);
	CHECK_EQ(H::AttentionFor(H::Act::CartHaul), 0.55);
	CHECK_EQ(H::AttentionFor(H::Act::Lying), 0.0);
	CHECK_EQ(H::AttentionFor(H::Act::Cower), 0.0);
	CHECK_EQ_STR(H::StageName(Stage::Fallback), "fallback");
	CHECK_EQ_STR(H::StateName(H::State::GettingUp), "gettingup");
	CHECK_EQ_STR(H::RoleName(H::Role::HornMan), "hornman");
	CHECK_EQ_STR(H::ActName(H::Act::CartHaul), "carthaul");
	CHECK_EQ_STR(H::HornName(H::HornCall::Away), "away");
	CHECK_EQ_STR(H::StageName(Stage::Count), "?");
}
