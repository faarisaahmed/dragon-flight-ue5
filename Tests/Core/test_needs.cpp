// DragonCore::Needs (Fed, Wind, Wet wings, Weariness) and DragonCore::Forage (the herring shoals):
// ROADMAP M4, C5, C6; SYS_OpenWorld §3, §4.2; Docs/Design/IMPL_M4.md §2, §4.

#include "dtest.h"
#include "Core/DragonForageCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonNeedsCore.h"

#include <cmath>
#include <string>
#include <vector>

using namespace DragonCore;
namespace N = DragonCore::Needs;
namespace Fo = DragonCore::Forage;

namespace
{
	N::Frame Air(double Dt)
	{
		N::Frame F;
		F.Dt = Dt;
		F.bAirborne = true;
		return F;
	}

	N::Frame Ground(double Dt)
	{
		N::Frame F;
		F.Dt = Dt;
		F.bGrounded = true;
		return F;
	}

	/** Runs Seconds of the same frame in steps of Step. */
	void Run(N::Model& M, N::Frame F, double Seconds, double Step)
	{
		const int Steps = static_cast<int>(std::lround(Seconds / Step));
		F.Dt = Step;
		const double Hours = F.GameHours;
		for (int i = 0; i < Steps; ++i)
		{
			F.GameHours = Hours / Steps;
			M.Tick(F);
		}
	}

	bool InRange(const N::State& S)
	{
		return S.Fed >= 0.0 && S.Fed <= 100.0 && S.Wind >= 0.0 && S.Wind <= 100.0 && S.Wet >= 0.0 && S.Wet <= 1.0
			&& S.Chill >= 0.0 && S.Chill <= 100.0 && S.AwakeH >= 0.0 && !std::isnan(S.Fed) && !std::isnan(S.Wind);
	}

	struct ConeIsle final : public Lift::HeightQuery
	{
		// One island: a cone 100 m high, 1000 m in radius, at the origin; the sea floor -20 m around it.
		double HeightAt(double X, double Y) const override
		{
			const double R = std::sqrt(X * X + Y * Y);
			return R < 1000.0 ? 100.0 * (1.0 - R / 1000.0) : -20.0;
		}
	};
}

// --- neutral ---------------------------------------------------------------------------------

TEST_CASE("needs: a fresh dragon changes nothing in flight")
{
	N::Model M;
	const N::Mods Md = M.GetMods(0.0);
	CHECK(Md.IsFlightNeutral());
	CHECK_EQ(Md.UpdraftMS, 0.0);
	CHECK_EQ(Md.BurstCap01, 1.0);
	CHECK_EQ(Md.TurboCap01, 0.0 + 1.0);
	CHECK_EQ(Md.ClimbScale01, 1.0);
	CHECK_EQ(Md.BeatRate, 1.0);
	CHECK_EQ(Md.Vignette01, 0.0);
	CHECK(M.GetTuning() == N::Tuning::Gentle);
	CHECK_NEAR(M.Get().Fed, 80.0, 1e-9);
	CHECK_NEAR(M.Get().Wind, 100.0, 1e-9);
	// Cruising level with a full wind stays full and neutral.
	N::Frame F = Air(0.1);
	F.bCruising = true;
	Run(M, F, 30.0, 0.1);
	CHECK(M.GetMods(0.0).IsFlightNeutral());
}

// --- Wind ------------------------------------------------------------------------------------

TEST_CASE("wind: a burst drains 4.5/s on Gentle and the latch refuses it until a quarter is back")
{
	N::Model M;
	M.Edit().Fed = 50.0;   // (80, a fresh dragon's, is Sated: regen x1.15)
	N::Frame F = Air(0.1);
	F.bBurst = true;
	Run(M, F, 10.0, 0.1);
	CHECK_NEAR(M.Get().Wind, 55.0, 0.01);
	Run(M, F, 13.0, 0.1);
	CHECK_EQ(M.Get().Wind, 0.0);
	CHECK(M.Get().bWindSpent);
	CHECK_EQ(M.GetMods(0.0).BurstCap01, 0.0);
	CHECK_EQ(M.GetMods(0.0).TurboCap01, 0.0);
	// Cruising back: +8/s; still refused at 20, burst again at 25.
	N::Frame C = Air(0.1);
	C.bCruising = true;
	Run(M, C, 2.5, 0.1);
	CHECK_NEAR(M.Get().Wind, 20.0, 0.01);
	CHECK_EQ(M.GetMods(0.0).BurstCap01, 0.0);
	Run(M, C, 0.7, 0.1);
	CHECK(!M.Get().bWindSpent);
	CHECK_EQ(M.GetMods(0.0).BurstCap01, 1.0);
}

TEST_CASE("wind: the burst's reach shrinks over the last 8")
{
	N::Model M;
	M.Edit().Wind = 4.0;
	CHECK_NEAR(M.GetMods(0.0).BurstCap01, 0.5, 1e-9);
	M.Edit().Wind = 8.0;
	CHECK_NEAR(M.GetMods(0.0).BurstCap01, 1.0, 1e-9);
}

TEST_CASE("wind: Natural drains twice as fast as Gentle")
{
	N::Model G(N::Tuning::Gentle), Nat(N::Tuning::Natural);
	N::Frame F = Air(0.05);
	F.bBurst = true;
	Run(G, F, 4.0, 0.05);
	Run(Nat, F, 4.0, 0.05);
	CHECK_NEAR(100.0 - Nat.Get().Wind, 2.0 * (100.0 - G.Get().Wind), 1e-6);
	CHECK_NEAR(100.0 - Nat.Get().Wind, 36.0, 1e-6);
}

TEST_CASE("wind: turbo is not started below 30, but one already running carries on")
{
	N::Model M;
	M.Edit().Wind = 29.0;
	CHECK_EQ(M.GetMods(0.0).TurboCap01, 0.0);
	CHECK(M.GetMods(0.0).BurstCap01 > 0.0);
	M.Edit().Wind = 40.0;
	N::Frame F = Air(0.1);
	F.bBurst = true;
	F.bTurbo = true;
	Run(M, F, 1.0, 0.1);                       // 12/s on Gentle
	CHECK_NEAR(M.Get().Wind, 28.0, 0.01);
	CHECK(M.GetMods(0.0).TurboCap01 > 0.0);   // held: still turbo below 30
}

TEST_CASE("wind: regen by what he is doing (cruise 8, glide 14, soaring 22, standing 25)")
{
	struct Case { const char* What; N::Frame F; double Want; };
	std::vector<Case> Cases;
	{ N::Frame F = Air(0.1); F.bCruising = true; Cases.push_back({ "cruise", F, 8.0 }); }
	{ N::Frame F = Air(0.1); F.bDescending = true; Cases.push_back({ "glide", F, 14.0 }); }
	{ N::Frame F = Air(0.1); F.LiftMS = 2.0; Cases.push_back({ "soar", F, 22.0 }); }
	{ N::Frame F = Ground(0.1); Cases.push_back({ "stand", F, 25.0 }); }
	{ N::Frame F = Air(0.1); Cases.push_back({ "fast pedal", F, 0.0 }); }
	for (const Case& C : Cases)
	{
		N::Model M;
		M.Edit().Wind = 50.0;
		M.Edit().Fed = 50.0;
		Run(M, C.F, 1.0, 0.1);
		CHECK_MSG(std::fabs(M.Get().Wind - 50.0 - C.Want) < 0.01, C.What);
	}
	// Hover drains 1.75/s on Gentle; a roll -6 once.
	N::Model M;
	N::Frame H = Air(0.1);
	H.bHover = true;
	Run(M, H, 2.0, 0.1);
	CHECK_NEAR(M.Get().Wind, 96.5, 0.01);
	M.OnRollStarted();
	CHECK_NEAR(M.Get().Wind, 90.5, 0.01);
}

TEST_CASE("wind: sated regens faster, hungry slower")
{
	N::Model Sated, Hungry;
	Sated.Edit().Fed = 90.0;
	Hungry.Edit().Fed = 20.0;
	Sated.Edit().Wind = Hungry.Edit().Wind = 50.0;
	const N::Frame F = Ground(0.1);
	Run(Sated, F, 1.0, 0.1);
	Run(Hungry, F, 1.0, 0.1);
	CHECK_NEAR(Sated.Get().Wind, 50.0 + 25.0 * 1.15, 0.05);
	CHECK_NEAR(Hungry.Get().Wind, 50.0 + 25.0 * 0.8, 0.05);
}

// --- Fed -------------------------------------------------------------------------------------

TEST_CASE("fed: drains 0.8 a minute on Gentle, x1.5 flat out, x2 turbo; Off pins it at 80")
{
	N::Model M;
	M.Edit().Fed = 50.0;
	Run(M, Air(1.0), 600.0, 1.0);
	CHECK_NEAR(M.Get().Fed, 42.0, 1e-6);
	N::Model B;
	B.Edit().Fed = 50.0;
	N::Frame F = Air(1.0);
	F.bBurst = true;
	Run(B, F, 60.0, 1.0);
	CHECK_NEAR(B.Get().Fed, 48.8, 1e-6);
	N::Model T;
	T.Edit().Fed = 50.0;
	F.bTurbo = true;
	Run(T, F, 60.0, 1.0);
	CHECK_NEAR(T.Get().Fed, 48.4, 1e-6);
	N::Model O(N::Tuning::Off);
	O.Edit().Fed = 10.0;
	Run(O, Air(1.0), 600.0, 1.0);
	CHECK_EQ(O.Get().Fed, 80.0);
	CHECK_EQ(O.GetWeariness(), 0.0);
}

TEST_CASE("fed: a herring is +6, capped at 100; bands")
{
	N::Model M;
	M.Edit().Fed = 30.0;
	CHECK(M.IsHungry());
	CHECK_NEAR(M.Eat(N::HerringFed), 6.0, 1e-12);
	CHECK(!M.IsHungry());
	M.Edit().Fed = 97.0;
	CHECK_NEAR(M.Eat(N::HerringFed), 3.0, 1e-12);
	CHECK_EQ(M.Get().Fed, 100.0);
	CHECK(M.IsSated());
	M.Edit().Fed = 10.0;
	CHECK(M.IsStarving());
	const N::Mods Md = M.GetMods(0.0);
	CHECK_NEAR(Md.BurstCap01, 0.7, 1e-12);
	CHECK_EQ(Md.TurboCap01, 0.0);
}

// --- Wet -------------------------------------------------------------------------------------

TEST_CASE("wet: the sea soaks him; he dries in about 3 minutes standing, faster sprawled on warm sand or by a fire")
{
	N::Model M;
	N::Frame Sea = Ground(0.1);
	Sea.Soak01 = 1.0;
	M.Tick(Sea);
	CHECK_EQ(M.Get().Wet, 1.0);
	N::Model Plain = M, Sprawl = M, Cairn = M, Vent = M, Air1 = M;
	Run(Plain, Ground(0.5), 90.0, 0.5);
	CHECK_NEAR(Plain.Get().Wet, 0.5, 1e-6);
	N::Frame Sp = Ground(0.5);
	Sp.bSprawled = true;
	Sp.SandWarm01 = 1.0;
	Sp.Sun01 = 1.0;
	Run(Sprawl, Sp, 20.0, 0.5);
	CHECK(Sprawl.Get().Wet < 0.2);           // (1 x 2 x 2.5 + 3) / 180 = 0.044/s
	N::Frame Ca = Ground(0.5);
	Ca.CairnHeat01 = 1.0;
	Run(Cairn, Ca, 20.0, 0.5);
	CHECK(Cairn.Get().Wet < Plain.Get().Wet);
	CHECK(Cairn.Get().Wet < 0.45);
	N::Frame Ve = Air(0.5);
	Ve.VentHeat01 = 1.0;
	Run(Vent, Ve, 20.0, 0.5);
	CHECK(Vent.Get().Wet < 0.45);
	Run(Air1, Air(0.5), 90.0, 0.5);
	CHECK(Air1.Get().Wet < Plain.Get().Wet);  // the wind of flight dries him
}

TEST_CASE("wet: rain wets him to a ceiling and stops the drying")
{
	N::Model M;
	N::Frame R = Air(0.5);
	R.Rain01 = 1.0;
	Run(M, R, 120.0, 0.5);
	CHECK(M.Get().Wet > 0.7);
	CHECK(M.Get().Wet <= 0.8 + 1e-9);
	N::Model L;
	R.Rain01 = 0.3;
	Run(L, R, 300.0, 0.5);
	CHECK(L.Get().Wet <= 0.59 + 1e-9);
	CHECK(L.Get().Wet > 0.2);
}

TEST_CASE("wet: wet wings sink a little and climb less (Gentle), more on Natural")
{
	N::Model M;
	M.Edit().Wet = 1.0;
	N::Mods Md = M.GetMods(0.0);
	CHECK_NEAR(Md.UpdraftMS, -0.5, 1e-12);
	CHECK_NEAR(Md.ClimbScale01, 0.8, 1e-12);
	CHECK(!Md.IsFlightNeutral());
	Md = M.GetMods(3.0);
	CHECK_NEAR(Md.UpdraftMS, 2.5, 1e-12);
	N::Model Nat(N::Tuning::Natural);
	Nat.Edit().Wet = 1.0;
	CHECK_NEAR(Nat.GetMods(0.0).UpdraftMS, -0.9, 1e-12);
	CHECK_NEAR(Nat.GetMods(0.0).ClimbScale01, 0.65, 1e-12);
}

// --- Weariness -------------------------------------------------------------------------------

TEST_CASE("weariness: hours awake past 20 (Gentle), paid off by sleep")
{
	N::Model M;
	M.Edit().AwakeH = 0.0;
	N::Frame F = Air(1.0);
	F.GameHours = 20.0;
	Run(M, F, 600.0, 1.0);
	CHECK_NEAR(M.Get().AwakeH, 20.0, 1e-6);
	CHECK_NEAR(M.GetWeariness(), 0.0, 1e-6);
	F.GameHours = 10.0;
	Run(M, F, 300.0, 1.0);
	CHECK_NEAR(M.GetSleepWeariness(), 25.0, 1e-6);
	M.OnSlept(8.0);
	CHECK_NEAR(M.Get().AwakeH, 6.0, 1e-6);
	CHECK_EQ(M.GetWeariness(), 0.0);
	N::Model Nat(N::Tuning::Natural);
	Nat.Edit().AwakeH = 26.0;
	CHECK_NEAR(Nat.GetSleepWeariness(), 40.0, 1e-9);
}

TEST_CASE("weariness: cold gathers chill, worse wet; warmth takes it away")
{
	N::Model Dry, Wet;
	Wet.Edit().Wet = 1.0;
	N::Frame Cold = Air(0.5);
	Cold.Cold01 = 1.0;
	Run(Dry, Cold, 60.0, 0.5);
	Cold.Soak01 = 1.0;   // (kept soaked)
	Run(Wet, Cold, 60.0, 0.5);
	// Gentle halves the 0.06/s; dry x0.5, soaked x2.
	CHECK_NEAR(Dry.Get().Chill, 60.0 * 0.06 * 0.5 * 0.5, 1e-6);
	CHECK_NEAR(Wet.Get().Chill, 60.0 * 0.06 * 0.5 * 2.0, 1e-6);
	N::Model Nat(N::Tuning::Natural);
	Cold.Soak01 = 0.0;
	Run(Nat, Cold, 60.0, 0.5);
	CHECK_NEAR(Nat.Get().Chill, 60.0 * 0.06 * 0.5, 1e-6);
	Cold.Soak01 = 1.0;
	N::Frame Warm = Ground(0.5);
	Warm.CairnHeat01 = 1.0;
	const double Before = Wet.Get().Chill;
	Run(Wet, Warm, 10.0, 0.5);
	CHECK(Wet.Get().Chill < Before - 1.5);
}

TEST_CASE("weariness: C6, no input lag: slower wingbeats and a light vignette only")
{
	N::Model M;
	M.Edit().Chill = 100.0;
	const N::Mods Md = M.GetMods(0.0);
	CHECK_NEAR(Md.BeatRate, 0.7, 1e-12);
	CHECK_NEAR(Md.Vignette01, 0.6, 1e-12);
	CHECK(Md.IsFlightNeutral());   // weariness alone never touches the flight model
	CHECK_NEAR(M.GetWindMax(), 80.0, 1e-12);
	M.Edit().Chill = 20.0;
	CHECK_EQ(M.GetMods(0.0).BeatRate, 1.0);
	CHECK_EQ(M.GetMods(0.0).Vignette01, 0.0);
}

// --- stability -------------------------------------------------------------------------------

TEST_CASE("stability: 3 fps steps agree with 100 fps steps, and nothing leaves its range at huge steps")
{
	N::Frame F = Air(0.0);
	F.bBurst = true;
	F.Rain01 = 0.5;
	F.Cold01 = 0.7;
	F.GameHours = 0.5;
	N::Model A, B;
	Run(A, F, 9.0, 0.01);
	Run(B, F, 9.0, 0.333333333333);
	CHECK_NEAR(A.Get().Wind, B.Get().Wind, 0.05);
	CHECK_NEAR(A.Get().Fed, B.Get().Fed, 1e-6);
	CHECK_NEAR(A.Get().Wet, B.Get().Wet, 0.01);
	CHECK_NEAR(A.Get().Chill, B.Get().Chill, 0.01);
	N::Model C;
	F.Soak01 = 1.0;
	F.Dt = 1000.0;
	F.GameHours = 500.0;
	C.Tick(F);
	CHECK(InRange(C.Get()));
	F.Soak01 = 0.0;
	F.bBurst = false;
	F.bGrounded = true;
	F.bAirborne = false;
	F.CairnHeat01 = 1.0;
	F.Rain01 = 0.0;
	C.Tick(F);
	CHECK(InRange(C.Get()));
	CHECK_EQ(C.Get().Wet, 0.0);
	N::Frame Z;
	Z.Dt = -1.0;
	N::Model D;
	D.Tick(Z);
	CHECK(D.Get() == N::State());
}

// --- the blob --------------------------------------------------------------------------------

TEST_CASE("blob: round trip, {} is a fresh dragon, old and odd blobs")
{
	N::State S;
	S.Fed = 42.5;
	S.Wind = 13.25;
	S.Wet = 0.75;
	S.AwakeH = 31.5;
	S.Chill = 7.0;
	S.bWindSpent = true;
	const Json J = S.ToJson(N::Tuning::Natural);
	std::string Text = J.Dump();
	Json Back;
	std::string Err;
	REQUIRE(Json::Parse(Text, Back, &Err));
	N::State R;
	N::Tuning T = N::Tuning::Gentle;
	REQUIRE(N::State::FromJson(Back, R, &T, &Err));
	CHECK(R == S);
	CHECK(T == N::Tuning::Natural);

	N::State Fresh;
	CHECK(N::State::FromJson(Json::MakeObject(), Fresh));
	CHECK(Fresh == N::State());
	// M1A's placeholder blob (test_save_schema): unknown members are ignored.
	Json Old;
	REQUIRE(Json::Parse("{\"hunger\":0.25,\"name\":\"Gestr\"}", Old));
	CHECK(N::State::FromJson(Old, Fresh));
	CHECK(Fresh == N::State());
	// Wrong types are errors; out-of-range numbers are clamped.
	Json Bad;
	REQUIRE(Json::Parse("{\"fed\":\"lots\"}", Bad));
	CHECK(!N::State::FromJson(Bad, Fresh, nullptr, &Err));
	CHECK(!Err.empty());
	REQUIRE(Json::Parse("{\"fed\":400,\"wet\":-3}", Bad));
	CHECK(N::State::FromJson(Bad, Fresh));
	CHECK_EQ(Fresh.Fed, 100.0);
	CHECK_EQ(Fresh.Wet, 0.0);
	CHECK(!N::State::FromJson(Json(3.0), Fresh));
	N::Tuning T2 = N::Tuning::Off;
	CHECK(N::TuningFromName("Natural", T2) && T2 == N::Tuning::Natural);
	CHECK(!N::TuningFromName("hard", T2));
	CHECK_EQ_STR(N::TuningName(N::Tuning::Gentle), "gentle");
}

// --- forage: the shoals ----------------------------------------------------------------------

TEST_CASE("forage: a shoal wanders round its spot; a plunge inside it takes a herring")
{
	Fo::ShoalField F;
	Fo::Shoal S;
	S.Id = "shoal_test";
	S.SpotM = Vec3(1000.0, 2000.0, 0.0);
	S.RadiusM = 50.0;
	S.WanderM = 100.0;
	S.PeriodS = 600.0;
	S.Fish = S.MaxFish = 2.0;
	S.RecoverPerS = 0.5;
	const int I = F.Add(S);
	CHECK_EQ(I, 0);
	const Vec3 P0 = F.PositionAt(0, 0.0);
	CHECK_NEAR(P0.X, 1000.0, 1e-9);
	CHECK_NEAR(P0.Y, 2000.0, 1e-9);
	const Vec3 Q = F.PositionAt(0, 150.0);   // a quarter loop: WanderM east
	CHECK_NEAR(Q.X, 1100.0, 1e-6);
	CHECK_NEAR(Dist2D(F.PositionAt(0, 600.0), P0), 0.0, 1e-6);
	CHECK(F.IsShoalAt(Vec3(1100.0 + 30.0, 2000.0, -1.0), 150.0));
	CHECK(!F.IsShoalAt(Vec3(1000.0, 2000.0, 0.0), 150.0));
	CHECK_EQ(F.IndexAt(Vec3(1000.0, 2000.0, 0.0), 150.0, 60.0), 0);
	// (CHECK_EQ evaluates its arguments twice: the catches are taken first)
	const int C1 = F.TakeCatch(0), C2 = F.TakeCatch(0), C3 = F.TakeCatch(0), C4 = F.TakeCatch(5);
	CHECK_EQ(C1, 1);
	CHECK_EQ(C2, 1);
	CHECK_EQ(C3, 0);    // fished out
	CHECK_EQ(C4, 0);
	F.Tick(2.0);
	const int C5 = F.TakeCatch(0);
	CHECK_EQ(C5, 1);
	F.Tick(100.0);
	CHECK_NEAR(F.Get(0).Fish, 2.0, 1e-12);
}

TEST_CASE("forage: the coastal seed is deterministic, deep and off the shore")
{
	const ConeIsle H;
	std::vector<Fo::Isle> Isles = { { "isle_hagey", 0.0, 0.0, 1000.0 } };
	std::vector<Fo::Shoal> A, B;
	Fo::SeedCoastal(Isles, { "isle_hagey", "isle_missing" }, H, 6.0, A);
	Fo::SeedCoastal(Isles, { "isle_hagey", "isle_missing" }, H, 6.0, B);
	REQUIRE(A.size() == 2u);
	CHECK_EQ_STR(A[0].Id, "shoal_sildargrunn");
	CHECK_NEAR(A[0].SpotM.X, 9360.0, 1e-9);
	CHECK_EQ_STR(A[1].Id, "shoal_isle_hagey");
	CHECK(A[1].SpotM == B[1].SpotM);
	CHECK(A[1].Phase == B[1].Phase);
	const double R = A[1].SpotM.Length2D();
	CHECK(R > 1000.0 && R < 1300.0);
	CHECK(H.HeightAt(A[1].SpotM.X, A[1].SpotM.Y) <= -6.0);
	CHECK(Fo::Hash("a") == 0xe40c292cu);
	CHECK(Fo::DefaultPick().size() >= 5u);
}
