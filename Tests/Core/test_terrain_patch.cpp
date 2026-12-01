// DragonCore terrain patch: Tier 2's analytic terrain ops (IMPL_M3 §6.4.2), and their Python twin.

#include "dtest.h"
#include "Core/DragonTerrainPatch.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"

#include <cmath>
#include <cstdint>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

using namespace DragonCore;

namespace
{
	TerrainPatch::Patch MakePatch(const char* Text)
	{
		Json J;
		std::string Err;
		TerrainPatch::Patch P;
		const bool bParsed = Json::Parse(Text, J, &Err);
		CHECK_MSG(bParsed, Err);
		const bool bOk = TerrainPatch::FromJson(J, P, &Err);
		CHECK_MSG(bOk, Err);
		return P;
	}

	bool FromText(const char* Text, std::string& Err)
	{
		Json J;
		if (!Json::Parse(Text, J, &Err)) return false;
		TerrainPatch::Patch P;
		return TerrainPatch::FromJson(J, P, &Err);
	}

	bool ReadRepoFile(const std::string& Rel, std::string& Out)
	{
		std::ifstream F(std::string(DF_REPO_ROOT "/") + Rel, std::ios::binary);
		if (!F) return false;
		std::ostringstream S;
		S << F.rdbuf();
		Out = S.str();
		return true;
	}

	double Smooth(double T) { T = T < 0.0 ? 0.0 : (T > 1.0 ? 1.0 : T); return T * T * (3.0 - 2.0 * T); }

	/** The r16 grid terrain_patch.py's --cases builds: an integer formula both sides agree on exactly. */
	std::vector<unsigned short> CasesGrid(int N)
	{
		std::vector<unsigned short> V(static_cast<size_t>(N) * static_cast<size_t>(N));
		for (int64_t j = 0; j < N; ++j)
			for (int64_t i = 0; i < N; ++i)
				V[static_cast<size_t>(j * N + i)] = static_cast<unsigned short>(32768 + ((i * 523 + j * 311 + i * j * 7) % 9000) + i * 40 + j * 25);
		return V;
	}

	const char* const StandardPatch = R"({"version": 1, "ops": [
		{"op": "lower_disc", "x": -205, "z": -1480, "r": 40, "blend": 25, "to": 3.0},
		{"op": "lower_capsule", "ax": 330, "az": -2085, "bx": 430, "bz": -2110, "r": 45, "blend": 30, "to": 70.0},
		{"op": "flatten_rect", "x": -320, "z": -2790, "hx": 34, "hz": 24, "yaw": 0.0, "blend": 20, "to": 190.0}]})";
}

TEST_CASE("terrain patch: reads the three ops and their bounds")
{
	const TerrainPatch::Patch P = MakePatch(StandardPatch);
	REQUIRE(P.Ops.size() == 3);
	CHECK(!P.IsEmpty());
	CHECK(P.Ops[0].Kind == TerrainPatch::OpKind::LowerDisc);
	CHECK(P.Ops[1].Kind == TerrainPatch::OpKind::LowerCapsule);
	CHECK(P.Ops[2].Kind == TerrainPatch::OpKind::FlattenRect);
	CHECK_EQ(P.Ops[1].X, 330.0);
	CHECK_EQ(P.Ops[1].BZ, -2110.0);
	CHECK_EQ(P.Ops[2].HZ, 24.0);
	// disc: -205 +- 65; capsule: x 330-75..430+75, z -2110-75..-2085+75; rect: -320 +- 54, -2790 +- 44.
	CHECK_EQ(P.MinX, -374.0);
	CHECK_EQ(P.MaxX, 505.0);
	CHECK_EQ(P.MinZ, -2834.0);
	CHECK_EQ(P.MaxZ, -1415.0);
}

TEST_CASE("terrain patch: defaults, empty files and errors")
{
	{
		const TerrainPatch::Patch P = MakePatch(R"({"version": 1, "ops": [{"op": "flatten_rect", "x": 0, "z": 0, "hx": 5, "hz": 5, "to": 1}]})");
		REQUIRE(P.Ops.size() == 1);
		CHECK_EQ(P.Ops[0].Blend, 10.0);
		CHECK_EQ(P.Ops[0].YawRad, 0.0);
	}
	CHECK(MakePatch(R"({"version": 1})").IsEmpty());
	CHECK(MakePatch(R"({"version": 1, "ops": []})").IsEmpty());

	std::string Err;
	CHECK(!FromText(R"([])", Err));
	CHECK(!FromText(R"({"ops": {}})", Err));
	CHECK(!FromText(R"({"ops": [{"op": "raise_disc", "x": 0, "z": 0, "r": 1, "to": 0}]})", Err));
	CHECK(Err.find("ops[0]") != std::string::npos);
	CHECK(!FromText(R"({"ops": [{"x": 0, "z": 0, "r": 1, "to": 0}]})", Err));
	CHECK(!FromText(R"({"ops": [{"op": "lower_disc", "x": 0, "z": 0, "r": 1}]})", Err));
	CHECK(Err.find("'to'") != std::string::npos);
	CHECK(!FromText(R"({"ops": [{"op": "lower_disc", "x": 0, "z": "a", "r": 1, "to": 0}]})", Err));
	CHECK(!FromText(R"({"ops": [{"op": "lower_disc", "x": 0, "z": 0, "r": -1, "to": 0}]})", Err));
	CHECK(!FromText(R"({"ops": [{"op": "lower_disc", "x": 0, "z": 0, "r": 1, "blend": -2, "to": 0}]})", Err));
	CHECK(!FromText(R"({"ops": [{"op": "lower_capsule", "ax": 0, "az": 0, "bx": 1, "r": 1, "to": 0}]})", Err));
	CHECK(!FromText(R"({"ops": [{"op": "flatten_rect", "x": 0, "z": 0, "hx": 1, "hz": 1, "yaw": true, "to": 0}]})", Err));
	CHECK(!FromText(R"({"ops": [7]})", Err));
}

TEST_CASE("terrain patch: lower_disc follows the smoothstep and never raises")
{
	const TerrainPatch::Patch P = MakePatch(R"({"ops": [{"op": "lower_disc", "x": 10, "z": 20, "r": 40, "blend": 25, "to": 3.0}]})");
	CHECK_EQ(TerrainPatch::Apply(P, 10, 20, 18.0), 3.0);           // centre
	CHECK_EQ(TerrainPatch::Apply(P, 50, 20, 18.0), 3.0);           // the edge: s = 0
	const double S = Smooth(12.5 / 25.0);
	CHECK_NEAR(TerrainPatch::Apply(P, 62.5, 20, 18.0), 3.0 + 15.0 * S, 1e-12);
	CHECK_EQ(TerrainPatch::Apply(P, 75, 20, 18.0), 18.0);          // the reach: untouched exactly
	CHECK_EQ(TerrainPatch::Apply(P, 300, 20, 18.123456789), 18.123456789);
	CHECK_EQ(TerrainPatch::Apply(P, 10, 20, 1.5), 1.5);            // below 'to': never raised
	CHECK_EQ(TerrainPatch::Apply(P, 10, 20, -7.0), -7.0);
	// Monotone across the blend.
	double Prev = -1.0;
	for (int k = 0; k <= 30; ++k)
	{
		const double V = TerrainPatch::Apply(P, 50.0 + k, 20.0, 40.0);
		CHECK(V >= Prev);
		CHECK(V <= 40.0);
		Prev = V;
	}
}

TEST_CASE("terrain patch: lower_capsule measures to the segment")
{
	const TerrainPatch::Patch P = MakePatch(R"({"ops": [{"op": "lower_capsule", "ax": 0, "az": 0, "bx": 100, "bz": 0, "r": 10, "blend": 20, "to": 5}]})");
	CHECK_EQ(TerrainPatch::Apply(P, 50, 0, 30.0), 5.0);
	CHECK_EQ(TerrainPatch::Apply(P, 50, 10, 30.0), 5.0);
	CHECK_NEAR(TerrainPatch::Apply(P, 50, 20, 30.0), 5.0 + 25.0 * Smooth(0.5), 1e-12);
	CHECK_NEAR(TerrainPatch::Apply(P, -20, 0, 30.0), 5.0 + 25.0 * Smooth(0.5), 1e-12);   // past end A: to the end point
	CHECK_NEAR(TerrainPatch::Apply(P, 115, 0, 30.0), 5.0 + 25.0 * Smooth(0.25), 1e-12);
	CHECK_EQ(TerrainPatch::Apply(P, 50, 30, 30.0), 30.0);
	// A degenerate capsule is a disc.
	const TerrainPatch::Patch D = MakePatch(R"({"ops": [{"op": "lower_capsule", "ax": 7, "az": 7, "bx": 7, "bz": 7, "r": 10, "blend": 20, "to": 5}]})");
	CHECK_NEAR(TerrainPatch::Apply(D, 7, 27, 30.0), 5.0 + 25.0 * Smooth(0.5), 1e-12);
}

TEST_CASE("terrain patch: flatten_rect raises and lowers in its yawed frame")
{
	const TerrainPatch::Patch P = MakePatch(R"({"ops": [{"op": "flatten_rect", "x": 0, "z": 0, "hx": 30, "hz": 10, "yaw": 0, "blend": 20, "to": 50}]})");
	CHECK_EQ(TerrainPatch::Apply(P, 29, 9, 10.0), 50.0);     // raised inside
	CHECK_EQ(TerrainPatch::Apply(P, -29, -9, 90.0), 50.0);   // lowered inside
	CHECK_NEAR(TerrainPatch::Apply(P, 40, 0, 10.0), 50.0 - 40.0 * Smooth(0.5), 1e-12);
	CHECK_NEAR(TerrainPatch::Apply(P, 36, 18, 10.0), 50.0 - 40.0 * Smooth(10.0 / 20.0), 1e-12);   // a corner: d = hypot(6, 8)
	CHECK_EQ(TerrainPatch::Apply(P, 0, 31, 10.0), 10.0);
	// Turned 90 degrees (web yaw): the long side lies along z.
	const double Q = DragonCore::Pi * 0.5;
	TerrainPatch::Patch R = P;
	R.Ops[0].YawRad = Q;
	CHECK_NEAR(TerrainPatch::Apply(R, 9, 29, 10.0), 50.0, 1e-9);
	CHECK_NEAR(TerrainPatch::Apply(R, 29, 0, 10.0), 50.0 - 40.0 * Smooth(19.0 / 20.0), 1e-9);
	// A yaw of 0.4: a point on the local +x axis maps to (c, -s) in web x, z.
	TerrainPatch::Patch Y = P;
	Y.Ops[0].YawRad = 0.4;
	const double LX = 25.0;
	CHECK_NEAR(TerrainPatch::Apply(Y, std::cos(0.4) * LX, -std::sin(0.4) * LX, 10.0), 50.0, 1e-9);
	CHECK_NEAR(TerrainPatch::Apply(Y, std::cos(0.4) * 45.0, -std::sin(0.4) * 45.0, 10.0), 50.0 - 40.0 * Smooth(15.0 / 20.0), 1e-9);
}

TEST_CASE("terrain patch: ops apply in order; a hard edge with zero blend")
{
	const TerrainPatch::Patch P = MakePatch(R"({"ops": [
		{"op": "flatten_rect", "x": 0, "z": 0, "hx": 10, "hz": 10, "blend": 0, "to": 40},
		{"op": "lower_disc", "x": 0, "z": 0, "r": 5, "blend": 0, "to": 12}]})");
	CHECK_EQ(TerrainPatch::Apply(P, 0, 0, 0.0), 12.0);      // raised to 40, then lowered to 12
	CHECK_EQ(TerrainPatch::Apply(P, 8, 0, 0.0), 40.0);
	CHECK_EQ(TerrainPatch::Apply(P, 10.5, 0, 0.0), 0.0);
	CHECK_EQ(TerrainPatch::Apply(TerrainPatch::Patch(), 3, 4, 5.0), 5.0);
}

TEST_CASE("terrain patch: ApplyToR16 touches only the patch's box and keeps the encoding")
{
	// 101 x 101 over 1000 m: 10 m per vertex, vertex 50 at the origin; zScale 400 (4 m per 128 counts).
	const int N = 101;
	std::vector<unsigned short> V(static_cast<size_t>(N * N), static_cast<unsigned short>(32768 + 128 * 25));   // 100 m everywhere
	const TerrainPatch::Patch P = MakePatch(R"({"ops": [{"op": "lower_disc", "x": 100, "z": -200, "r": 30, "blend": 20, "to": 10}]})");
	TerrainPatch::ApplyToR16(P, V.data(), N, 1000.0, 400.0);
	auto At = [&](int i, int j) { return V[static_cast<size_t>(j * N + i)]; };
	auto Metres = [](unsigned short S) { return (static_cast<double>(S) - 32768.0) / 128.0 * 4.0; };
	CHECK_NEAR(Metres(At(60, 30)), 10.0, 1e-9);           // the centre (x 100, z -200)
	CHECK_NEAR(Metres(At(60, 34)), 10.0 + 90.0 * Smooth(0.5), 4.0 / 128.0 * 0.5 + 1e-9);   // 40 m off: half way through the blend
	CHECK_EQ(At(0, 0), static_cast<unsigned short>(32768 + 128 * 25));
	CHECK_EQ(At(100, 100), static_cast<unsigned short>(32768 + 128 * 25));
	CHECK_EQ(At(66, 30), static_cast<unsigned short>(32768 + 128 * 25));  // 60 m off: untouched
	int Changed = 0;
	for (int j = 0; j < N; ++j)
		for (int i = 0; i < N; ++i)
			if (At(i, j) != 32768 + 128 * 25)
			{
				++Changed;
				const double X = -500.0 + i * 10.0, Z = -500.0 + j * 10.0;
				CHECK(std::hypot(X - 100.0, Z + 200.0) < 50.0);
				const double Want = TerrainPatch::Apply(P, X, Z, 100.0);
				CHECK(std::fabs(Metres(At(i, j)) - Want) <= 4.0 / 128.0 * 0.5 + 1e-9);
			}
	CHECK(Changed > 20);
	// An empty patch and bad arguments are no-ops.
	std::vector<unsigned short> W = V;
	TerrainPatch::ApplyToR16(TerrainPatch::Patch(), W.data(), N, 1000.0, 400.0);
	TerrainPatch::ApplyToR16(P, W.data(), 1, 1000.0, 400.0);
	TerrainPatch::ApplyToR16(P, nullptr, N, 1000.0, 400.0);
	CHECK(W == V);
}

TEST_CASE("terrain patch: matches terrain_patch.py on Data/World/terrain_patch_cases.json")
{
	std::string Text;
	REQUIRE_MSG(ReadRepoFile("Data/World/terrain_patch_cases.json", Text), "run: python3 Tools/WorldBake/terrain_patch.py --cases");
	Json J;
	std::string Err;
	REQUIRE_MSG(Json::Parse(Text, J, &Err), Err);
	TerrainPatch::Patch P;
	REQUIRE_MSG(TerrainPatch::FromJson(J["patch"], P, &Err), Err);
	REQUIRE(P.Ops.size() == 3);

	const Json& Cases = J["cases"];
	REQUIRE(Cases.Size() == 40);
	int Moved = 0;
	for (size_t i = 0; i < Cases.Size(); ++i)
	{
		const Json& C = Cases[i];
		const double Got = TerrainPatch::Apply(P, C.Num("x"), C.Num("z"), C.Num("h"));
		const double Want = C.Num("expected");
		CHECK_MSG(std::fabs(Got - Want) <= 1e-6, "case " + std::to_string(i) + ": got " + dtest::Num(Got) + ", python " + dtest::Num(Want));
		if (Want != C.Num("h")) ++Moved;
		// Where Python left the height alone, so does C++ (bit for bit).
		if (Want == C.Num("h")) CHECK_EQ(Got, Want);
	}
	CHECK(Moved >= 20);

	// The r16 grid, patched in place by both, agrees within one count (fused multiply-adds may move a rounding).
	const Json& R = J["r16"];
	const int N = static_cast<int>(R.Int("n"));
	REQUIRE(N > 2);
	TerrainPatch::Patch Q;
	REQUIRE_MSG(TerrainPatch::FromJson(R["patch"], Q, &Err), Err);
	std::vector<unsigned short> V = CasesGrid(N);
	const std::vector<unsigned short> Before = V;
	TerrainPatch::ApplyToR16(Q, V.data(), N, R.Num("size"), R.Num("zScalePercent"));
	const Json& After = R["after"];
	REQUIRE(After.Size() == V.size());
	int Changed = 0, Off = 0;
	for (size_t k = 0; k < V.size(); ++k)
	{
		const int64_t Want = After[k].AsInt();
		const int64_t Got = V[k];
		if (Got != Before[k]) ++Changed;
		if (Got != Want) ++Off;
		CHECK(Got - Want <= 1 && Want - Got <= 1);
	}
	CHECK_EQ(Changed, static_cast<int>(R.Int("changed")));
	CHECK(Off <= 2);
}
