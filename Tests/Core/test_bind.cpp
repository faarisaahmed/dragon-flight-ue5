// DragonCore::Hunt::Bind: what holds him and what it costs him (IMPL_M2 §4; DragonBindModel.h is
// normative). Restraints, flight gates, shedding verbs, the C5 meters, the capture clock and the
// last struggle.

#include "dtest.h"
#include "Core/DragonBindModel.h"
#include "Core/DragonHuntCore.h"

#include <cmath>
#include <vector>

namespace H = DragonCore::Hunt;
namespace B = DragonCore::Hunt::Bind;
using H::Attach;
using H::RestraintKind;

namespace
{
	B::Frame AirFrame(double Dt = 0.1)
	{
		B::Frame F;
		F.Dt = Dt;
		F.bHuntersWithin60 = true;
		return F;
	}

	B::Frame GroundFrame(double Dt = 0.1)
	{
		B::Frame F = AirFrame(Dt);
		F.bGrounded = true;
		return F;
	}

	/** One frame with the turn stick at T. */
	int Wrench(B::Model& M, B::Frame F, double T)
	{
		B::Events Ev;
		F.Turn = T;
		M.Tick(F, Ev);
		return Ev.WrenchCrossings;
	}
}

TEST_CASE("bind: per-kind numbers")
{
	const B::KindDef& Hn = B::Def(RestraintKind::HandNet);
	CHECK_EQ(Hn.BindValue, 24.0);
	CHECK_EQ(Hn.SnareS, 2.5);
	CHECK_EQ(Hn.WearinessOnHit, 6.0);
	CHECK_EQ(Hn.WrenchPerCross, 0.12);
	CHECK(Hn.bRollSheds);
	CHECK_EQ(Hn.BiteS, 1.2);
	CHECK_EQ(Hn.BurnS, 1.5);
	const B::KindDef& Tn = B::Def(RestraintKind::ThrowNet);
	CHECK_EQ(Tn.BindValue, 30.0);
	CHECK_EQ(Tn.SnareS, 4.0);
	CHECK_EQ(Tn.WrenchPerCross, 0.06);
	CHECK(!Tn.bRollSheds);
	CHECK_EQ(Tn.BiteS, 3.0);
	CHECK_EQ(B::Def(RestraintKind::Hobble).BindValue, 60.0);
	CHECK_EQ(B::Def(RestraintKind::Hobble).BiteS, 3.0);
	CHECK_EQ(B::Def(RestraintKind::Jesses).BindValue, 20.0);
	CHECK_EQ(B::Def(RestraintKind::Jesses).BiteS, 2.0);
	CHECK_EQ(B::Def(RestraintKind::Hood).BindValue, 0.0);
	CHECK_EQ(B::Def(RestraintKind::Hood).BiteS, 0.0);
}

TEST_CASE("bind: wing and leg mapping, Lift and Asym")
{
	B::Model M;
	const int Id = M.Add(RestraintKind::HandNet, Attach::WingL);
	CHECK(Id > 0);
	CHECK_NEAR(M.GetBind(), 24.0, 1e-12);
	B::FlightGates G = M.Gates();
	CHECK_NEAR(G.WingL, 0.6, 1e-12);
	CHECK_NEAR(G.WingR, 0.0, 1e-12);
	CHECK_NEAR(G.LegBind, 0.0, 1e-12);
	CHECK_NEAR(G.Lift(), 0.76, 1e-12);
	CHECK_NEAR(G.Asym(), 0.48, 1e-12);

	M.Add(RestraintKind::HandNet, Attach::WingR);
	G = M.Gates();
	CHECK_NEAR(G.Lift(), 0.52, 1e-12);
	CHECK_NEAR(G.Asym(), 0.0, 1e-12);

	// A throw-net goes over the body whatever the caller says: half to each wing, full to the legs.
	B::Model N;
	N.Add(RestraintKind::ThrowNet, Attach::WingL);
	CHECK(N.GetAll()[0].Where == Attach::Body);
	G = N.Gates();
	CHECK_NEAR(G.WingL, 30.0 / 80.0, 1e-12);
	CHECK_NEAR(G.WingR, 30.0 / 80.0, 1e-12);
	CHECK_NEAR(G.LegBind, 1.0, 1e-12);
	CHECK(G.bNoTakeOff);
	CHECK_NEAR(G.WalkScale, 0.25, 1e-12);

	B::Model J;
	J.Add(RestraintKind::Jesses, Attach::WingL);
	CHECK(J.GetAll()[0].Where == Attach::Legs);
	G = J.Gates();
	CHECK_NEAR(G.LegBind, 20.0 / 30.0, 1e-12);
	CHECK(G.bNoTakeOff);   // LegBind >= 0.5
	CHECK_NEAR(G.WalkScale, 0.4, 1e-12);
	CHECK_NEAR(G.WingL, 0.0, 1e-12);

	// BindMul scales every term.
	B::Model Gentle;
	Gentle.Add(RestraintKind::HandNet, Attach::WingR, 0.7);
	CHECK_NEAR(Gentle.GetBind(), 24.0 * 0.7, 1e-12);
	CHECK_NEAR(Gentle.Gates().WingR, 24.0 * 0.7 / 40.0, 1e-12);

	// Bind is clamped at 100.
	B::Model Many;
	for (int i = 0; i < 5; ++i) Many.Add(RestraintKind::ThrowNet, Attach::Body);
	CHECK_NEAR(Many.GetBind(), 100.0, 1e-12);
	CHECK_NEAR(Many.Gates().WingL, 1.0, 1e-12);
}

TEST_CASE("bind: gates at 35, 40, wing 0.3 and Lift 0.7")
{
	B::Model M;
	M.Add(RestraintKind::Jesses, Attach::Legs, 1.7);   // Bind 34: below every gate but the legs
	B::FlightGates G = M.Gates();
	CHECK(!G.bNoRoll);
	CHECK(!G.bNoBurst);
	M.Clear();
	M.Add(RestraintKind::Jesses, Attach::Legs, 1.75);  // 35: no roll
	G = M.Gates();
	CHECK(G.bNoRoll);
	CHECK(!G.bNoBurst);
	M.Clear();
	M.Add(RestraintKind::Jesses, Attach::Legs, 2.0);   // 40: no burst
	CHECK(M.Gates().bNoBurst);

	// No knife once either wing is past 0.3 (12 Bind on one wing).
	B::Model K;
	K.Add(RestraintKind::HandNet, Attach::WingL, 0.5);   // 0.3 exactly: still allowed
	CHECK(!K.Gates().bNoKnife);
	K.Clear();
	K.Add(RestraintKind::HandNet, Attach::WingL, 0.51);
	CHECK(K.Gates().bNoKnife);

	// Lift < 0.7 refuses zoom and dive: one hand net leaves 0.76, two on the same wing 0.6.
	B::Model L;
	L.Add(RestraintKind::HandNet, Attach::WingL);
	CHECK(!L.Gates().bNoManoeuvre);
	L.Add(RestraintKind::HandNet, Attach::WingL);
	CHECK(L.Gates().bNoManoeuvre);
	CHECK(!L.Gates().bNoTakeOff);
	CHECK(L.Gates().WalkScale == 1.0);

	B::Model Hob;
	Hob.Add(RestraintKind::Hobble, Attach::WingL);
	CHECK(Hob.GetAll()[0].Where == Attach::Body);
	CHECK(Hob.Gates().bNoTakeOff);
	CHECK(Hob.Has(RestraintKind::Hobble));
	CHECK(!Hob.Has(RestraintKind::HandNet));
}

TEST_CASE("bind: wrench crossings, the first only arms")
{
	B::Model M;
	const int Id = M.Add(RestraintKind::HandNet, Attach::WingL);
	const B::Frame F = AirFrame();
	CHECK_EQ(Wrench(M, F, 0.9), 0);    // arms
	CHECK_EQ(M.Find(Id)->Integrity, 1.0);
	CHECK_EQ(Wrench(M, F, 0.9), 0);    // held the same way: nothing
	CHECK_EQ(Wrench(M, F, 0.2), 0);    // back to centre: nothing
	CHECK_EQ(Wrench(M, F, -0.9), 1);   // the reversal counts
	CHECK_NEAR(M.Find(Id)->Integrity, 0.88, 1e-12);
	CHECK_EQ(Wrench(M, F, 0.9), 1);
	CHECK_NEAR(M.Find(Id)->Integrity, 0.76, 1e-12);
	CHECK_EQ(Wrench(M, F, 0.5), 0);    // not past 0.55
	CHECK_EQ(Wrench(M, F, -0.5), 0);
	CHECK_NEAR(M.Find(Id)->Integrity, 0.76, 1e-12);

	// Eight crossings shed it entirely (1 / 0.12 = 8.3, so the ninth).
	int Shed = 0;
	double T = -0.9;
	for (int i = 0; i < 10 && M.Count() > 0; ++i)
	{
		B::Events Ev;
		B::Frame G = F;
		G.Turn = T;
		M.Tick(G, Ev);
		Shed += static_cast<int>(Ev.Shed.size());
		T = -T;
	}
	CHECK_EQ(Shed, 1);
	CHECK_EQ(M.Count(), 0);

	// After he is free, the next net starts unarmed again.
	const int Id2 = M.Add(RestraintKind::HandNet, Attach::WingR);
	CHECK_EQ(Wrench(M, F, 0.9), 0);
	CHECK_EQ(M.Find(Id2)->Integrity, 1.0);
}

TEST_CASE("bind: wrench in the air touches hand nets only; on the ground any net, weakest first")
{
	B::Model M;
	const int Net = M.Add(RestraintKind::ThrowNet, Attach::Body);
	const int Hand = M.Add(RestraintKind::HandNet, Attach::WingL);
	const B::Frame Air = AirFrame();
	Wrench(M, Air, 0.9);
	Wrench(M, Air, -0.9);
	CHECK_EQ(M.Find(Net)->Integrity, 1.0);
	CHECK_NEAR(M.Find(Hand)->Integrity, 0.88, 1e-12);

	// Ground: the weakest (lowest integrity) first: the hand net again; a throw-net alone loses 0.06.
	const B::Frame Gr = GroundFrame();
	Wrench(M, Gr, 0.9);
	CHECK_NEAR(M.Find(Hand)->Integrity, 0.76, 1e-12);
	M.Remove(Hand);
	Wrench(M, Gr, -0.9);
	CHECK_NEAR(M.Find(Net)->Integrity, 0.94, 1e-12);

	// Captivity straps never wrench off.
	B::Model C;
	const int Hob = C.Add(RestraintKind::Hobble, Attach::Body);
	Wrench(C, Gr, 0.9);
	Wrench(C, Gr, -0.9);
	Wrench(C, Gr, 0.9);
	CHECK_EQ(C.Find(Hob)->Integrity, 1.0);
}

TEST_CASE("bind: a roll sheds every hand net, but only below 35")
{
	B::Model M;
	M.Add(RestraintKind::HandNet, Attach::WingL);
	B::Frame F = AirFrame();
	F.bRollStarted = true;
	B::Events Ev;
	M.Tick(F, Ev);
	CHECK_EQ(Ev.Shed.size(), 1u);
	CHECK_EQ(M.Count(), 0);

	// Two nets (Bind 48): the roll is refused by the gates and, if it happened anyway, sheds nothing.
	M.Add(RestraintKind::HandNet, Attach::WingL);
	M.Add(RestraintKind::HandNet, Attach::WingR);
	CHECK(M.Gates().bNoRoll);
	M.Tick(F, Ev);
	CHECK_EQ(Ev.Shed.size(), 0u);
	CHECK_EQ(M.Count(), 2);

	// A hand net with a light throw-net (BindMul 0.3: 9 + 24 = 33 < 35): the hand net goes, the throw-net stays.
	B::Model N;
	N.Add(RestraintKind::HandNet, Attach::WingL);
	const int Tn = N.Add(RestraintKind::ThrowNet, Attach::Body, 0.3);
	N.Tick(F, Ev);
	CHECK_EQ(Ev.Shed.size(), 1u);
	CHECK(N.Find(Tn) != nullptr);
}

TEST_CASE("bind: bite order and timing")
{
	B::Model M;
	const int Tn = M.Add(RestraintKind::ThrowNet, Attach::Body);
	const int Hob = M.Add(RestraintKind::Hobble, Attach::Body);
	const int Jes = M.Add(RestraintKind::Jesses, Attach::Legs);
	const int Hn = M.Add(RestraintKind::HandNet, Attach::WingL);
	const int Hood = M.Add(RestraintKind::Hood, Attach::Head);

	B::Frame F = GroundFrame(0.1);
	F.bInteractHeld = true;
	std::vector<int> Order;
	B::Events Ev;
	double T = 0.0;
	double HandOffAt = -1.0;
	for (int i = 0; i < 200 && M.Count() > 1; ++i)
	{
		M.Tick(F, Ev);
		T += F.Dt;
		CHECK(Ev.bBitingNow);
		for (int Id : Ev.Shed)
		{
			Order.push_back(Id);
			if (Id == Hn) HandOffAt = T;
		}
	}
	// HandNet first (1.2 s), then Jesses (2 s), then Hobble before ThrowNet (both 3 s).
	REQUIRE(Order.size() == 4u);
	CHECK_EQ(Order[0], Hn);
	CHECK_EQ(Order[1], Jes);
	CHECK_EQ(Order[2], Hob);
	CHECK_EQ(Order[3], Tn);
	CHECK_NEAR(HandOffAt, 1.2, 0.1 + 1e-9);
	CHECK_NEAR(T, 1.2 + 2.0 + 3.0 + 3.0, 0.4 + 1e-9);
	// The hood cannot be bitten.
	REQUIRE(M.Count() == 1);
	CHECK(M.Find(Hood) != nullptr);
	M.Tick(F, Ev);
	CHECK(!Ev.bBitingNow);

	// No biting in the air.
	B::Model A;
	const int Id = A.Add(RestraintKind::HandNet, Attach::WingL);
	B::Frame Air = AirFrame(0.5);
	Air.bInteractHeld = true;
	A.Tick(Air, Ev);
	CHECK(!Ev.bBitingNow);
	CHECK_EQ(A.Find(Id)->Integrity, 1.0);
	// Swimming counts as on the ground for biting.
	Air.bSwimming = true;
	A.Tick(Air, Ev);
	CHECK(Ev.bBitingNow);
	CHECK_EQ(Ev.BitingId, Id);
	CHECK_NEAR(A.Find(Id)->Integrity, 1.0 - 0.5 / 1.2, 1e-12);
	CHECK_NEAR(A.Find(Id)->BiteProgress, 0.5, 1e-12);
}

TEST_CASE("bind: the ground burn takes every net in 1.5 s and leaves straps")
{
	B::Model M;
	M.Add(RestraintKind::HandNet, Attach::WingL);
	M.Add(RestraintKind::ThrowNet, Attach::Body);
	const int Jes = M.Add(RestraintKind::Jesses, Attach::Legs);
	B::Events Ev;
	for (int i = 0; i < 14; ++i) M.BurnNets(0.1);
	M.Tick(GroundFrame(0.0), Ev);
	CHECK_EQ(Ev.Shed.size(), 0u);   // 1.4 s: not yet
	M.BurnNets(0.1);
	M.Tick(GroundFrame(0.0), Ev);
	CHECK_EQ(Ev.Shed.size(), 2u);
	CHECK_EQ(M.Count(), 1);
	CHECK(M.Find(Jes) != nullptr);
	CHECK_EQ(M.Find(Jes)->Integrity, 1.0);
}

TEST_CASE("bind: decay when nobody is within 60 m")
{
	B::Model M;
	M.Add(RestraintKind::ThrowNet, Attach::Body);
	M.Add(RestraintKind::HandNet, Attach::WingL);
	B::Frame F = GroundFrame(1.0);
	F.bHuntersWithin60 = false;
	B::Events Ev;
	M.Tick(F, Ev);
	CHECK_NEAR(M.GetBind(), 54.0 * 0.98, 1e-9);   // about 1 Bind/s per net; ~2/s for this pair
	F.bHuntersWithin60 = true;
	M.Tick(F, Ev);
	CHECK_NEAR(M.GetBind(), 54.0 * 0.98, 1e-9);
	F.bHuntersWithin60 = false;
	F.Dt = 49.0;
	M.Tick(F, Ev);
	CHECK_EQ(M.Count(), 0);
	CHECK_EQ(Ev.Shed.size(), 2u);
}

TEST_CASE("bind: Relieve takes Bind off the nets, weakest first, never the straps")
{
	B::Model M;
	const int Hn = M.Add(RestraintKind::HandNet, Attach::WingL);
	const int Tn = M.Add(RestraintKind::ThrowNet, Attach::Body);
	const int Hob = M.Add(RestraintKind::Hobble, Attach::Body);
	// Make the throw-net the weakest.
	M.BurnNets(0.75);   // both nets at integrity 0.5
	B::Events Ev;
	M.Tick(GroundFrame(0.0), Ev);
	CHECK_NEAR(M.GetBind(), 12.0 + 15.0 + 60.0, 1e-9);
	// Integrity ties: the lesser Bind goes first (the hand net, 12), then the throw-net.
	M.Relieve(20.0);
	CHECK_NEAR(M.Find(Hn)->Integrity, 0.0, 1e-12);
	CHECK_NEAR(M.Find(Tn)->Integrity, 0.5 - 8.0 / 30.0, 1e-12);
	CHECK_EQ(M.Find(Hob)->Integrity, 1.0);
	M.Relieve(100.0);
	CHECK_EQ(M.Find(Tn)->Integrity, 0.0);
	CHECK_EQ(M.Find(Hob)->Integrity, 1.0);
	M.Tick(GroundFrame(0.0), Ev);
	CHECK_EQ(Ev.Shed.size(), 2u);
	CHECK_EQ(M.Count(), 1);
}

TEST_CASE("bind: Relieve comes off the clamped 100, not the raw sum")
{
	// Relentless: three hand nets and two throw-nets at x1.25 sum to 165; the HUD shows 100.
	B::Model M;
	for (int i = 0; i < 3; ++i) M.Add(RestraintKind::HandNet, i == 1 ? Attach::WingR : Attach::WingL, 1.25);
	M.Add(RestraintKind::ThrowNet, Attach::Body, 1.25);
	M.Add(RestraintKind::ThrowNet, Attach::Body, 1.25);
	const int Hob = M.Add(RestraintKind::Hobble, Attach::Body);   // a strap is never relieved or rescaled
	CHECK_EQ(M.GetBind(), 100.0);
	// A perfect struggle: 3 x 15 + 25 = 70 off what he feels (100) -> 30.
	M.Relieve(70.0);
	double Raw = 0.0;
	for (const B::Restraint& R : M.GetAll()) Raw += B::Def(R.Kind).BindValue * R.BindMul * R.Integrity;
	// The hobble alone is 60, so the nets can only come down to 0 under it: the sum is the hobble.
	CHECK_NEAR(Raw, 60.0, 1e-9);
	CHECK_EQ(M.Find(Hob)->Integrity, 1.0);

	B::Model N;
	for (int i = 0; i < 3; ++i) N.Add(RestraintKind::HandNet, i == 1 ? Attach::WingR : Attach::WingL, 1.25);
	N.Add(RestraintKind::ThrowNet, Attach::Body, 1.25);
	N.Add(RestraintKind::ThrowNet, Attach::Body, 1.25);
	N.Relieve(70.0);
	CHECK_NEAR(N.GetBind(), 30.0, 1e-9);
	// Under 100 nothing is rescaled: 24 + 30 relieved by 20 is 34.
	B::Model U;
	U.Add(RestraintKind::HandNet, Attach::WingL);
	U.Add(RestraintKind::ThrowNet, Attach::Body);
	U.Relieve(20.0);
	CHECK_NEAR(U.GetBind(), 34.0, 1e-9);
}

TEST_CASE("bind: ages and the youngest restraint")
{
	B::Model M;
	CHECK_EQ(M.YoungestAge(), 99.0);
	M.Add(RestraintKind::HandNet, Attach::WingL);
	B::Events Ev;
	M.Tick(AirFrame(0.7), Ev);
	M.Add(RestraintKind::HandNet, Attach::WingR);
	M.Tick(AirFrame(0.2), Ev);
	CHECK_NEAR(M.YoungestAge(), 0.2, 1e-12);
	CHECK(M.Remove(M.GetAll()[1].Id));
	CHECK_NEAR(M.YoungestAge(), 0.9, 1e-12);
	CHECK(!M.Remove(12345));
}

// --- Condition ------------------------------------------------------------------------------------

TEST_CASE("condition: weariness gains")
{
	B::Condition C;
	C.AddWeariness(6.0);
	CHECK_EQ(C.Weariness, 6.0);
	CHECK_EQ(C.SinceWearyGain, 0.0);
	C.OnSparkShot();
	CHECK_NEAR(C.Weariness, 7.5, 1e-12);

	B::Condition::Frame F;
	F.Dt = 1.0;
	F.Bind = 24.0;
	F.bStraining = true;
	C.Tick(F);
	CHECK_NEAR(C.Weariness, 11.5, 1e-12);
	F.bStraining = false;
	F.bBurst = true;
	C.Tick(F);
	CHECK_NEAR(C.Weariness, 14.5, 1e-12);
	// Straining without a bind costs nothing (thrashing about free is just flying).
	F.Bind = 0.0;
	F.bBurst = false;
	F.bStraining = true;
	C.Tick(F);
	CHECK_NEAR(C.Weariness, 14.5, 1e-12);

	// Flat out for more than 8 s: +0.6/s, bound or not.
	B::Condition D;
	B::Condition::Frame G;
	G.Dt = 1.0;
	G.bBurst = true;
	for (int i = 0; i < 8; ++i) D.Tick(G);
	CHECK_EQ(D.Weariness, 0.0);
	D.Tick(G);
	CHECK_NEAR(D.Weariness, 0.6, 1e-12);

	B::Condition Cap;
	Cap.AddWeariness(150.0);
	CHECK_EQ(Cap.Weariness, 100.0);
}

TEST_CASE("condition: weariness recovery waits 6 s, x0 while bound, x2 resting")
{
	B::Condition C;
	C.AddWeariness(50.0);
	B::Condition::Frame F;
	F.Dt = 1.0;
	for (int i = 0; i < 5; ++i) C.Tick(F);
	CHECK_EQ(C.Weariness, 50.0);   // 5 s since the gain
	C.Tick(F);
	CHECK_NEAR(C.Weariness, 43.0, 1e-12);   // 6 s: 7/s
	F.Bind = 10.0;
	C.Tick(F);
	CHECK_NEAR(C.Weariness, 43.0, 1e-12);   // bound: x0
	F.Bind = 0.0;
	F.bGroundedStill = true;
	for (int i = 0; i < 4; ++i) C.Tick(F);
	CHECK_NEAR(C.Weariness, 43.0 - 28.0, 1e-12);   // still for 1..4 s: x1
	C.Tick(F);
	CHECK_NEAR(C.Weariness, 15.0 - 14.0, 1e-12);   // still > 4 s: x2
	C.Tick(F);
	CHECK_EQ(C.Weariness, 0.0);
}

TEST_CASE("condition: strain, bands, impacts and collapse")
{
	CHECK_EQ(B::Condition::ImpactDamage(26.0, false, false), 0.0);
	CHECK_NEAR(B::Condition::ImpactDamage(130.0, false, false), 100.0, 1e-12);
	CHECK_NEAR(B::Condition::ImpactDamage(200.0, false, false), 100.0, 1e-12);
	const double Mid = 100.0 * std::pow(0.5, 1.5);
	CHECK_NEAR(B::Condition::ImpactDamage(78.0, false, false), Mid, 1e-9);
	CHECK_NEAR(B::Condition::ImpactDamage(78.0, true, false), Mid * 0.5, 1e-9);
	CHECK_NEAR(B::Condition::ImpactDamage(78.0, false, true), Mid * 1.25, 1e-9);

	B::Condition C;
	CHECK_EQ(C.StrainBand(), 0);
	C.AddStrain(24.9);
	CHECK_EQ(C.StrainBand(), 0);
	C.AddStrain(0.1);
	CHECK_EQ(C.StrainBand(), 1);
	C.AddStrain(25.0);
	CHECK_EQ(C.StrainBand(), 2);
	C.AddStrain(25.0);
	CHECK_EQ(C.StrainBand(), 3);
	C.AddStrain(500.0);
	CHECK_EQ(C.Strain, 100.0);
	CHECK_EQ(C.StrainBand(), 3);
	CHECK(C.WantsCollapse(true));

	B::Condition W;
	W.AddWeariness(100.0);
	CHECK(!W.WantsCollapse(true));   // hunters near: he is taken, not collapsed
	CHECK(W.WantsCollapse(false));

	// Strain heals 0.05/s when calm and free.
	B::Condition S;
	S.AddStrain(10.0);
	B::Condition::Frame F;
	F.Dt = 10.0;
	F.bCalm = true;
	S.Tick(F);
	CHECK_NEAR(S.Strain, 9.5, 1e-12);
	F.bCalm = false;
	S.Tick(F);
	CHECK_NEAR(S.Strain, 9.5, 1e-12);
	F.bCalm = true;
	F.Bind = 5.0;
	S.Tick(F);
	CHECK_NEAR(S.Strain, 9.5, 1e-12);
}

// --- CaptureClock ---------------------------------------------------------------------------------

TEST_CASE("capture clock: 1.5 s held, any drop resets")
{
	B::CaptureClock K;
	int Fired = 0;
	for (int i = 0; i < 14; ++i) Fired += K.Tick(0.1, 100.0, 0.0, true, false, 3, true) ? 1 : 0;
	CHECK_EQ(Fired, 0);
	Fired += K.Tick(0.1, 100.0, 0.0, true, false, 3, true) ? 1 : 0;
	CHECK_EQ(Fired, 1);
	Fired += K.Tick(0.1, 100.0, 0.0, true, false, 3, true) ? 1 : 0;
	CHECK_EQ(Fired, 1);   // once only

	// Each condition dropping resets the clock.
	auto Drop = [](bool bWhich[5])
	{
		B::CaptureClock C;
		for (int i = 0; i < 10; ++i) C.Tick(0.1, 100.0, 0.0, true, false, 3, true);
		C.Tick(0.1, bWhich[0] ? 99.0 : 100.0, 0.0, !bWhich[1], false, bWhich[2] ? 2 : 3, !bWhich[3]);
		return C.HeldS;
	};
	for (int w = 0; w < 4; ++w)
	{
		bool Which[5] = { false, false, false, false, false };
		Which[w] = true;
		CHECK_EQ(Drop(Which), 0.0);
	}

	// Bind 60 is enough at Weariness 100, not at 99.
	B::CaptureClock Weary;
	bool bDone = false;
	for (int i = 0; i < 16; ++i) bDone = Weary.Tick(0.1, 60.0, 100.0, true, false, 3, true) || bDone;
	CHECK(bDone);
	B::CaptureClock Fresh;
	bDone = false;
	for (int i = 0; i < 16; ++i) bDone = Fresh.Tick(0.1, 60.0, 99.0, true, false, 3, true) || bDone;
	CHECK(!bDone);
	CHECK_EQ(Fresh.HeldS, 0.0);

	// In the water by a hunt ship counts as grounded.
	B::CaptureClock Ship;
	for (int i = 0; i < 16; ++i) bDone = Ship.Tick(0.1, 100.0, 0.0, false, true, 3, true) || bDone;
	CHECK(bDone);
	Ship.Reset();
	CHECK_EQ(Ship.HeldS, 0.0);
}

// --- the last struggle ----------------------------------------------------------------------------

namespace
{
	/** Runs a struggle at 100 Hz; crosses the stick on the heaves listed in Hit (Alternate). */
	B::StruggleResult RunAlternate(const bool Hit[3], B::Struggle& S)
	{
		S.Start(100.0, B::StruggleMode::Alternate);
		const double Dt = 0.01;
		B::StruggleResult R = B::StruggleResult::Ongoing;
		int Pulse = 0;
		for (int i = 0; i < 2000 && R == B::StruggleResult::Ongoing; ++i)
		{
			// Cross once, 0.05 s after the heave, on the wanted pulses.
			const double ToHeave = S.SecondsToNextHeave();
			bool bCross = false;
			if (Pulse < 3 && S.PulsesDone() == Pulse && ToHeave <= 0.0 && Hit[Pulse])
			{
				bCross = true;
				++Pulse;
			}
			else if (Pulse < 3 && S.PulsesDone() > Pulse)
			{
				Pulse = S.PulsesDone();
			}
			R = S.Tick(Dt, bCross, false);
		}
		return R;
	}
}

TEST_CASE("struggle: 2 of 3 heaves throw them off, 1 is captured")
{
	B::Struggle S;
	const bool Two[3] = { true, false, true };
	CHECK(RunAlternate(Two, S) == B::StruggleResult::ThrewOff);
	CHECK_EQ(S.Successes(), 2);
	CHECK_NEAR(S.BindRelief(), 30.0, 1e-12);
	CHECK_NEAR(S.GetBind(), 100.0 - 30.0 - 25.0, 1e-12);
	CHECK(!S.IsActive());

	const bool One[3] = { false, true, false };
	CHECK(RunAlternate(One, S) == B::StruggleResult::Captured);
	CHECK_EQ(S.Successes(), 1);
	CHECK_NEAR(S.GetBind(), 85.0, 1e-12);

	const bool All[3] = { true, true, true };
	CHECK(RunAlternate(All, S) == B::StruggleResult::ThrewOff);
	CHECK_EQ(S.Successes(), 3);
	const bool None[3] = { false, false, false };
	CHECK(RunAlternate(None, S) == B::StruggleResult::Captured);
	CHECK(S.Tick(0.1, true, false) == B::StruggleResult::None);   // finished: inert
}

TEST_CASE("struggle: the beat, the window and the timing")
{
	B::Struggle S;
	S.Start(100.0, B::StruggleMode::Alternate);
	CHECK(S.IsActive());
	// Heaves at 0.4 + 0.9 = 1.3, then 3.1, then 4.9.
	CHECK_NEAR(S.SecondsToNextHeave(), 1.3, 1e-12);
	CHECK_EQ(S.BeatPhase01(), 0.0);
	S.Tick(0.85, false, false);
	CHECK_NEAR(S.BeatPhase01(), 0.5, 1e-9);
	// A crossing 0.2 s early does not count.
	S.Tick(0.25, true, false);   // T = 1.10
	S.Tick(0.4, false, false);   // T = 1.50: the window closed
	CHECK_EQ(S.PulsesDone(), 1);
	CHECK_EQ(S.Successes(), 0);
	CHECK_NEAR(S.SecondsToNextHeave(), 3.1 - 1.5, 1e-9);
	// A crossing 0.1 s late counts.
	S.Tick(1.7, true, false);    // T = 3.2
	S.Tick(0.1, false, false);
	CHECK_EQ(S.PulsesDone(), 2);
	CHECK_EQ(S.Successes(), 1);
	// The struggle ends after the third window: 4.9 + 0.15.
	CHECK(S.Tick(1.7, false, false) == B::StruggleResult::Ongoing);   // T = 5.0
	CHECK(S.Tick(0.1, false, false) == B::StruggleResult::Captured);
	CHECK_NEAR(S.Elapsed(), 5.1, 1e-9);
}

TEST_CASE("struggle: hold-assist")
{
	B::Struggle S;
	S.Start(100.0, B::StruggleMode::HoldAssist);
	// Held from 0.1 s on: 1.2 s by 1.3 s, the first heave. Then released, then held 1.2 s into 3.1.
	B::StruggleResult R = B::StruggleResult::Ongoing;
	const double Dt = 0.05;
	for (int i = 1; i <= 200 && R == B::StruggleResult::Ongoing; ++i)
	{
		const double T = i * Dt;
		const bool bHold = (T > 0.1 && T < 1.4) || (T > 1.8 && T < 3.2);
		R = S.Tick(Dt, false, bHold);
	}
	CHECK(R == B::StruggleResult::ThrewOff);
	CHECK_EQ(S.Successes(), 2);

	// Holding too briefly does nothing; holding through the whole thing wins every heave.
	B::Struggle Short;
	Short.Start(100.0, B::StruggleMode::HoldAssist);
	R = B::StruggleResult::Ongoing;
	for (int i = 1; i <= 200 && R == B::StruggleResult::Ongoing; ++i)
	{
		const double T = i * Dt;
		R = Short.Tick(Dt, false, T > 0.8 && T < 1.4);
	}
	CHECK(R == B::StruggleResult::Captured);
	CHECK_EQ(Short.Successes(), 0);

	B::Struggle Long;
	Long.Start(100.0, B::StruggleMode::HoldAssist);
	R = B::StruggleResult::Ongoing;
	for (int i = 1; i <= 200 && R == B::StruggleResult::Ongoing; ++i) R = Long.Tick(Dt, false, true);
	CHECK_EQ(Long.Successes(), 3);
}

TEST_CASE("struggle: auto is deterministic per seed")
{
	auto RunAuto = [](uint32_t Seed, int& OutWins)
	{
		B::Struggle S;
		S.Start(100.0, B::StruggleMode::Auto, Seed, 0.4);
		B::StruggleResult R = B::StruggleResult::Ongoing;
		for (int i = 0; i < 1000 && R == B::StruggleResult::Ongoing; ++i) R = S.Tick(0.02, true, true);
		OutWins = S.Successes();
		return R;
	};
	int Seen[4] = { 0, 0, 0, 0 };
	for (uint32_t Seed = 1; Seed <= 64; ++Seed)
	{
		int A = 0, B2 = 0;
		const B::StruggleResult Ra = RunAuto(Seed, A);
		const B::StruggleResult Rb = RunAuto(Seed, B2);
		CHECK(Ra == Rb);
		CHECK_EQ(A, B2);
		CHECK((Ra == B::StruggleResult::ThrewOff) == (A >= 2));
		++Seen[A];
	}
	// 40 % a pulse: across 64 seeds there are struggles of every outcome.
	CHECK(Seen[0] > 0);
	CHECK(Seen[1] > 0);
	CHECK(Seen[2] + Seen[3] > 0);
}

TEST_CASE("struggle: auto chance by difficulty (Gentle 0.8 / Watchful 0.6 / Relentless 0.45)")
{
	// Playtest round 2: at a flat 0.4 the accessibility mode was captured about 65 % of the time on any
	// difficulty. Over 2,000 seeds the throw-off rate is near 3p^2(1-p) + p^3 (2 of 3 heaves).
	const double Want[3] = { 0.896, 0.648, 0.425 };
	const H::Difficulty Ds[3] = { H::Difficulty::Gentle, H::Difficulty::Watchful, H::Difficulty::Relentless };
	for (int k = 0; k < 3; ++k)
	{
		const double P = H::TuningFor(Ds[k]).StruggleAutoChance;
		int Off = 0;
		const int N = 2000;
		for (uint32_t Seed = 1; Seed <= (uint32_t)N; ++Seed)
		{
			B::Struggle S;
			S.Start(100.0, B::StruggleMode::Auto, Seed, P);
			B::StruggleResult R = B::StruggleResult::Ongoing;
			for (int i = 0; i < 1000 && R == B::StruggleResult::Ongoing; ++i) R = S.Tick(0.02, false, false);
			if (R == B::StruggleResult::ThrewOff) ++Off;
		}
		CHECK_NEAR((double)Off / N, Want[k], 0.05);
	}
}

TEST_CASE("bind: SetBindMul - a held restraint's hold follows a pull (the harpoon's drogue), never past what a roll can shed (Pass 2)")
{
	B::Model M;
	const int Id = M.Add(RestraintKind::HandNet, Attach::WingL, 0.6);
	CHECK_NEAR(M.GetBind(), 24.0 * 0.6, 1e-9);
	CHECK(M.SetBindMul(Id, 1.11));                                  // the drogue at its hardest pull (0.6 + 0.6 x 0.85)
	CHECK_NEAR(M.GetBind(), 24.0 * 1.11, 1e-9);
	CHECK(M.GetBind() < 35.0);                                      // still under the roll's 35
	CHECK(M.Gates().WingL > 24.0 * 0.6 / 40.0);                      // the wing held harder
	CHECK(!M.SetBindMul(Id + 7, 1.0));                              // gone: false
	CHECK(M.SetBindMul(Id, std::nan("")));                          // a NaN is ignored
	CHECK_NEAR(M.GetBind(), 24.0 * 1.11, 1e-9);
	CHECK(M.SetBindMul(Id, -3.0));
	CHECK_NEAR(M.GetBind(), 0.0, 1e-9);
}
