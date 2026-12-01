// DragonCore::Atlas: the model behind Mór's Chart (IMPL_M3 §3.1, §7.4; DragonAtlasCore.h is normative).
// Fog grids and their stamps, the veil, the save codec, the "Atlas" blob ({} = a blank charcoal chart),
// discovery, the trail, pins and the track, and the hunter-activity heat.

#include "dtest.h"
#include "Core/DragonAtlasCore.h"
#include "Core/DragonJson.h"

#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

namespace A = DragonCore::Atlas;
using DragonCore::Json;

namespace
{
	/** World metres of texel (I, J)'s centre on a grid of Res. */
	double TexelM(int I, int Res)
	{
		return A::FromGrid(I + 0.5, Res);
	}

	/** A small deterministic generator (no <random>: the sequence must not depend on the library). */
	struct Lcg
	{
		uint32_t S = 12345u;
		uint32_t Next() { S = S * 1664525u + 1013904223u; return S >> 8; }
	};

	bool RectEq(const A::Rect& R, int X0, int Y0, int X1, int Y1)
	{
		return R.X0 == X0 && R.Y0 == Y0 && R.X1 == X1 && R.Y1 == Y1;
	}

	/** The veil of a whole state, as the subsystem composes it on a full rebuild. */
	std::vector<uint8_t> FullVeil(const A::AtlasStateData& S, bool bCharcoal)
	{
		std::vector<uint8_t> Out(static_cast<size_t>(A::ExploredRes) * A::ExploredRes, 0);
		A::Rect All;
		All.X1 = A::ExploredRes;
		All.Y1 = A::ExploredRes;
		A::ComposeVeil(S.Explored, S.Sighted, All, bCharcoal, Out.data(), A::ExploredRes);
		return Out;
	}

	/** A flight across Varðey and out to sea, the way the subsystem stamps it (every 0.25 s at 60 m/s). */
	A::Rect FlyLeg(A::AtlasStateData& S, double X0, double Y0, double X1, double Y1, double Agl, std::vector<uint8_t>* Veil = nullptr)
	{
		A::Rect All;
		const int Steps = 40;
		for (int K = 0; K <= Steps; ++K)
		{
			const double T = static_cast<double>(K) / Steps;
			const A::Rect R = A::StampView(S, X0 + (X1 - X0) * T, Y0 + (Y1 - Y0) * T, Agl, 1.0);
			if (Veil) A::ComposeVeil(S.Explored, S.Sighted, R, !S.bInked, Veil->data(), A::ExploredRes);
			All.Add(R);
		}
		return All;
	}
}

// --- radii and visibility -----------------------------------------------------------------------------

TEST_CASE("atlas: the radius laws at AGL 0, 100, 2000")
{
	CHECK_NEAR(A::ExploredRadiusM(0.0), 350.0, 1e-9);
	CHECK_NEAR(A::ExploredRadiusM(100.0), 530.0, 1e-9);
	CHECK_NEAR(A::ExploredRadiusM(2000.0), 3000.0, 1e-9);     // 350 + 3600 clamps
	CHECK_NEAR(A::ExploredRadiusM(-50.0), 350.0, 1e-9);       // below the ground counts as 0
	CHECK_NEAR(A::SightedRadiusM(0.0), 2500.0, 1e-9);
	CHECK_NEAR(A::SightedRadiusM(100.0), 3300.0, 1e-9);
	CHECK_NEAR(A::SightedRadiusM(2000.0), 14000.0, 1e-9);     // 2500 + 16000 clamps
	CHECK_NEAR(A::SightedRadiusM(-1.0), 2500.0, 1e-9);
}

TEST_CASE("atlas: visibility factors compound")
{
	CHECK_NEAR(A::VisibilityFactor(0, 0, 0), 1.0, 1e-12);
	CHECK_NEAR(A::VisibilityFactor(1, 0, 0), 0.4, 1e-12);
	CHECK_NEAR(A::VisibilityFactor(0, 1, 0), 0.75, 1e-12);
	CHECK_NEAR(A::VisibilityFactor(0, 0, 1), 0.6, 1e-12);
	CHECK_NEAR(A::VisibilityFactor(1, 1, 1), 0.4 * 0.75 * 0.6, 1e-12);
	CHECK_NEAR(A::VisibilityFactor(0, 0.5, 0.5), (1 - 0.125) * (1 - 0.2), 1e-12);
	CHECK_NEAR(A::VisibilityFactor(3, -2, 9), 0.4 * 1.0 * 0.6, 1e-12);   // inputs clamp to [0, 1]
}

// --- grids --------------------------------------------------------------------------------------------

TEST_CASE("atlas: grid <-> metres")
{
	// Texel 0's centre is half a texel in from the west edge; the middle of the world is a texel corner.
	CHECK_NEAR(TexelM(0, 1024), -22500.0 + 45000.0 / 1024 / 2, 1e-9);
	CHECK_NEAR(A::ToGrid(0.0, 1024), 512.0, 1e-9);
	CHECK_NEAR(A::FromGrid(A::ToGrid(1234.5, 512), 512), 1234.5, 1e-9);
	CHECK_NEAR(A::ToGrid(-22500.0, 64), 0.0, 1e-12);
	CHECK_NEAR(A::ToGrid(22500.0, 64), 64.0, 1e-12);
}

TEST_CASE("atlas: a stamp's centre, soft band and edge")
{
	A::Grid G(1024);
	// Centre the disc exactly on texel (600, 400)'s centre so distances are exact multiples of a texel.
	const double Cx = TexelM(600, 1024), Cy = TexelM(400, 1024);
	const double TexM = 45000.0 / 1024;
	const double R = 20 * TexM;
	G.StampDisc(Cx, Cy, R, 255);
	CHECK_EQ(G.At(600, 400), 255);
	// Inside (1 - 0.3) R the peak: 14 texels out.
	CHECK_EQ(G.At(614, 400), 255);
	// 0.85 R = 17 texels: halfway across the soft band, smoothstep(0.5) = 0.5 -> 127.5 rounds to 128.
	CHECK_EQ(G.At(617, 400), 128);
	CHECK_EQ(G.At(600, 383), 128);
	// At R exactly: 0 (and nothing beyond).
	CHECK_EQ(G.At(620, 400), 0);
	CHECK_EQ(G.At(621, 400), 0);
	// Monotonic falling through the band.
	CHECK(G.At(615, 400) > G.At(616, 400));
	CHECK(G.At(616, 400) > G.At(618, 400));
	CHECK(G.At(618, 400) > G.At(619, 400));
}

TEST_CASE("atlas: max-blend never lowers and a repeated stamp changes nothing")
{
	A::Grid G(1024);
	const double Cx = TexelM(300, 1024), Cy = TexelM(700, 1024);
	const A::Rect First = G.StampDisc(Cx, Cy, 1000.0, 255);
	CHECK(!First.IsEmpty());
	const std::vector<uint8_t> Before = G.Data();
	// The same stamp again: no texel changes, an empty rectangle (a hovering dragon uploads nothing).
	const A::Rect Second = G.StampDisc(Cx, Cy, 1000.0, 255);
	CHECK(Second.IsEmpty());
	CHECK(G.Data() == Before);
	// A weaker, wider stamp only raises the texels outside the first disc's full-strength core.
	const A::Rect Third = G.StampDisc(Cx, Cy, 1500.0, 100);
	CHECK(!Third.IsEmpty());
	bool bNeverLower = true;
	for (size_t I = 0; I < Before.size(); ++I) bNeverLower = bNeverLower && G.Data()[I] >= Before[I];
	CHECK(bNeverLower);
	CHECK_EQ(G.At(300, 700), 255);
	// A smaller strong stamp inside an already full disc: nothing.
	CHECK(G.StampDisc(Cx, Cy, 300.0, 255).IsEmpty());
}

TEST_CASE("atlas: the dirty rectangle bounds exactly the changed texels")
{
	A::Grid G(1024);
	const double Cx = TexelM(100, 1024), Cy = TexelM(50, 1024);
	const double TexM = 45000.0 / 1024;
	const A::Rect R = G.StampDisc(Cx, Cy, 10 * TexM, 255);
	// Texels 91..109 have centres strictly inside 10 texels (texel 90 sits exactly at R: 0, unchanged).
	CHECK(RectEq(R, 91, 41, 110, 60));
	CHECK_EQ(R.Width(), 19);
	CHECK_EQ(R.Height(), 19);
	// Every changed texel is inside the rectangle and the rectangle's edges hold a changed texel.
	int MinI = 9999, MinJ = 9999, MaxI = -1, MaxJ = -1;
	for (int J = 0; J < 1024; ++J)
		for (int I = 0; I < 1024; ++I)
			if (G.At(I, J) != 0)
			{
				MinI = I < MinI ? I : MinI;
				MinJ = J < MinJ ? J : MinJ;
				MaxI = I > MaxI ? I : MaxI;
				MaxJ = J > MaxJ ? J : MaxJ;
			}
	CHECK(RectEq(R, MinI, MinJ, MaxI + 1, MaxJ + 1));
	// Clipped at the world's corner.
	A::Grid C(1024);
	const A::Rect Corner = C.StampDisc(-22500.0, -22500.0, 2000.0, 255);
	CHECK_EQ(Corner.X0, 0);
	CHECK_EQ(Corner.Y0, 0);
	CHECK(Corner.X1 > 0 && Corner.X1 < 60);
	// Off the world entirely: nothing.
	CHECK(C.StampDisc(-90000.0, 0.0, 2000.0, 255).IsEmpty());
}

TEST_CASE("atlas: rect add, expand, rescale")
{
	A::Rect R;
	CHECK(R.IsEmpty());
	A::Rect B;
	B.X0 = 10; B.Y0 = 20; B.X1 = 15; B.Y1 = 30;
	R.Add(B);
	CHECK(R == B);
	A::Rect Empty;
	R.Add(Empty);
	CHECK(R == B);
	A::Rect C;
	C.X0 = 0; C.Y0 = 25; C.X1 = 12; C.Y1 = 40;
	R.Add(C);
	CHECK(RectEq(R, 0, 20, 15, 40));
	CHECK(RectEq(R.Expanded(1, 1024), 0, 19, 16, 41));
	CHECK(RectEq(R.Expanded(5, 38), 0, 15, 20, 38));
	CHECK(Empty.Expanded(3, 1024).IsEmpty());
	// Sighted (512) -> Explored (1024) doubles; an odd destination rounds outward.
	CHECK(RectEq(B.Rescaled(512, 1024), 20, 40, 30, 60));
	CHECK(RectEq(B.Rescaled(1024, 512), 5, 10, 8, 15));
	CHECK(RectEq(B.Rescaled(1024, 64), 0, 1, 1, 2));
}

TEST_CASE("atlas: sample and count")
{
	A::Grid G(4);
	G.SetAt(1, 1, 200);
	G.SetAt(2, 1, 100);
	// At texel (1, 1)'s centre: exactly its value; halfway to (2, 1): the mean.
	CHECK_NEAR(G.Sample(TexelM(1, 4), TexelM(1, 4)), 200.0, 1e-9);
	CHECK_NEAR(G.Sample((TexelM(1, 4) + TexelM(2, 4)) / 2, TexelM(1, 4)), 150.0, 1e-9);
	CHECK_NEAR(G.Sample(-99999.0, -99999.0), 0.0, 1e-9);            // clamped at the edges
	CHECK_EQ(G.CountAtLeast(100), 2u);
	CHECK_EQ(G.CountAtLeast(101), 1u);
	std::vector<uint8_t> Mask(16, 0);
	Mask[1 * 4 + 2] = 1;
	CHECK_EQ(G.CountAtLeast(100, &Mask), 1u);
	CHECK_EQ(G.CountAtLeast(150, &Mask), 0u);
	std::vector<uint8_t> Wrong(9, 1);
	CHECK_EQ(G.CountAtLeast(0, &Wrong), 0u);
}

// --- the save codec ----------------------------------------------------------------------------------------

TEST_CASE("atlas: pack/unpack at q4: level-grid values exactly, a random grid within half a step")
{
	// A fresh grid packs to a few bytes.
	A::Grid Fresh(1024);
	const std::string FreshPacked = Fresh.Pack(4);
	CHECK(FreshPacked.size() <= 12);
	A::Grid FreshBack;
	REQUIRE(A::Grid::Unpack(FreshPacked, 1024, 4, FreshBack));
	CHECK(FreshBack == Fresh);

	// Values on the 4-bit level grid (multiples of 17) survive exactly.
	A::Grid G(256);
	Lcg R;
	for (int J = 0; J < 256; ++J)
		for (int I = 0; I < 256; ++I)
			G.SetAt(I, J, static_cast<uint8_t>(17 * ((I / 9 + J / 13 + static_cast<int>(R.Next() % 3)) % 16)));
	A::Grid Back;
	std::string Err;
	REQUIRE_MSG(A::Grid::Unpack(G.Pack(4), 256, 4, Back, &Err), Err);
	CHECK(Back == G);

	// A random grid: within 255 / 15 / 2 of the original, and 0 and 255 exact.
	A::Grid Rnd(128);
	for (int J = 0; J < 128; ++J)
		for (int I = 0; I < 128; ++I)
			Rnd.SetAt(I, J, static_cast<uint8_t>(R.Next() & 0xFF));
	Rnd.SetAt(0, 0, 0);
	Rnd.SetAt(1, 0, 255);
	A::Grid RndBack;
	REQUIRE(A::Grid::Unpack(Rnd.Pack(4), 128, 4, RndBack, &Err));
	int Worst = 0;
	for (size_t I = 0; I < Rnd.Data().size(); ++I)
	{
		const int D = std::abs(static_cast<int>(Rnd.Data()[I]) - static_cast<int>(RndBack.Data()[I]));
		Worst = D > Worst ? D : Worst;
	}
	CHECK(Worst <= 8);            // 255/15/2 = 8.5
	CHECK_EQ(RndBack.At(0, 0), 0);
	CHECK_EQ(RndBack.At(1, 0), 255);

	// q8 is lossless; q1 keeps only 0 and 255.
	A::Grid Back8;
	REQUIRE(A::Grid::Unpack(Rnd.Pack(8), 128, 8, Back8));
	CHECK(Back8 == Rnd);
	A::Grid Back1;
	REQUIRE(A::Grid::Unpack(Rnd.Pack(1), 128, 1, Back1));
	bool bBinary = true;
	for (uint8_t V : Back1.Data()) bBinary = bBinary && (V == 0 || V == 255);
	CHECK(bBinary);
	// Packing twice gives the same text (it is a pure function of the grid).
	CHECK_EQ_STR(Rnd.Pack(4), RndBack.Pack(4));
}

TEST_CASE("atlas: a long saga's explored grid packs small")
{
	A::AtlasStateData S;
	// A few hundred kilometres of flying over the archipelago, high and low.
	FlyLeg(S, -15000, -15000, 15000, -12000, 120);
	FlyLeg(S, 15000, -12000, 12000, 15000, 400);
	FlyLeg(S, 12000, 15000, -14000, 10000, 60);
	FlyLeg(S, -14000, 10000, 0, 0, 900);
	const std::string P = S.Explored.Pack(4);
	CHECK(P.size() < 80 * 1024);
	CHECK(P.size() > 100);
}

TEST_CASE("atlas: corrupt packed text fails cleanly and leaves the grid alone")
{
	A::Grid G(16);
	G.Fill(34);
	const A::Grid Before = G;
	std::string Err;
	CHECK(!A::Grid::Unpack("not base64!", 16, 4, G, &Err));
	CHECK(!Err.empty());
	CHECK(G == Before);
	CHECK(!A::Grid::Unpack("QUJD=", 16, 4, G));        // length not a multiple of 4
	CHECK(!A::Grid::Unpack("Q===", 16, 4, G));         // too much padding
	CHECK(!A::Grid::Unpack("QQ==QUJD", 16, 4, G));     // data after padding
	CHECK(G == Before);
	// Valid Base64, invalid content: a run past the end of a 4x4 grid, a short grid, a level above 15.
	A::Grid Big(8);
	const std::string BigPacked = Big.Pack(4);
	CHECK(!A::Grid::Unpack(BigPacked, 4, 4, G, &Err));
	CHECK(Err.find("past the end") != std::string::npos);
	A::Grid Small(2);
	CHECK(!A::Grid::Unpack(Small.Pack(4), 4, 4, G, &Err));
	CHECK(Err.find("short") != std::string::npos);
	A::Grid Full(4);
	Full.Fill(255);
	CHECK(!A::Grid::Unpack(Full.Pack(8), 4, 4, G, &Err));       // level 255 > 15
	CHECK(!A::Grid::Unpack("", 4, 4, G));
	CHECK(!A::Grid::Unpack(Full.Pack(4), 4, 9, G));             // q out of range
	CHECK(G == Before);
}

// --- veil and charted ----------------------------------------------------------------------------------------

TEST_CASE("atlas: the veil in ink and in charcoal, and its 3x3 mean at an edge")
{
	A::Grid E(1024), S(512);
	S.SetAt(100, 100, 160);           // sighted at full strength: 0.45 * 160 = 72
	E.SetAt(500, 500, 255);
	std::vector<uint8_t> Ink(1024 * 1024, 7), Charcoal(1024 * 1024, 7);
	A::Rect All;
	All.X1 = 1024;
	All.Y1 = 1024;
	const A::Rect RI = A::ComposeVeil(E, S, All, false, Ink.data(), 1024);
	const A::Rect RC = A::ComposeVeil(E, S, All, true, Charcoal.data(), 1024);
	CHECK(RectEq(RI, 0, 0, 1024, 1024));
	CHECK(RectEq(RC, 0, 0, 1024, 1024));
	// Unknown: full veil.
	CHECK_EQ(Ink[10 * 1024 + 10], 255);
	// Sighted texels (200..201, 200..201 in Explored): raw 255 - 72 = 183; at (201, 201) the 3x3 holds 4 of them.
	CHECK_EQ(Ink[201 * 1024 + 201], (4 * 183 + 5 * 255 + 4) / 9);
	CHECK_EQ(Ink[200 * 1024 + 200], (4 * 183 + 5 * 255 + 4) / 9);
	// Charcoal ignores Sighted entirely.
	CHECK_EQ(Charcoal[201 * 1024 + 201], 255);
	// One explored texel: its own 3x3 mean is (8 * 255 + 0) / 9, rounded.
	CHECK_EQ(Ink[500 * 1024 + 500], (8 * 255 + 4) / 9);
	CHECK_EQ(Charcoal[500 * 1024 + 500], (8 * 255 + 4) / 9);

	// The edge: an explored corner texel (0, 0) with the clamp duplicating row/column 0.
	A::Grid E2(1024), S2(512);
	E2.SetAt(0, 0, 255);
	std::vector<uint8_t> V(1024 * 1024, 0);
	A::Rect One;
	One.X1 = 1;
	One.Y1 = 1;
	const A::Rect R = A::ComposeVeil(E2, S2, One, true, V.data(), 1024);
	CHECK(RectEq(R, 0, 0, 2, 2));     // grown by one texel, clipped at the corner
	// (0, 0): neighbours clamp to (0..1, 0..1) with row/column 0 counted twice: (0,0) appears 4 times -> raw 0 four times.
	CHECK_EQ(V[0], (5 * 255 + 4 * 0 + 4) / 9);
	// (1, 1): (0, 0) once.
	CHECK_EQ(V[1 * 1024 + 1], (8 * 255 + 4) / 9);
	// (1, 0): (0, 0) appears twice (row 0 clamped).
	CHECK_EQ(V[0 * 1024 + 1], (7 * 255 + 4) / 9);
	// Outside the returned rectangle nothing was written.
	CHECK_EQ(V[2], 0);
	CHECK_EQ(V[2 * 1024], 0);
	// Nothing changed: nothing written, empty rectangle.
	CHECK(A::ComposeVeil(E2, S2, A::Rect(), true, V.data(), 1024).IsEmpty());
}

TEST_CASE("atlas: incremental veil composition equals a full rebuild")
{
	// What the subsystem does every 0.25 s (compose only what changed) must equal composing it all:
	// a restored save's veil is a full rebuild, and the two must not differ by a texel.
	A::AtlasStateData S;
	S.bInked = true;
	std::vector<uint8_t> Live(1024 * 1024, 255);
	FlyLeg(S, -3000, -2000, 4000, 1500, 150, &Live);
	FlyLeg(S, 4000, 1500, 9000, -6000, 40, &Live);
	const A::Rect V = A::RevealViewpoint(S, 2000, 2000);
	A::ComposeVeil(S.Explored, S.Sighted, V, false, Live.data(), 1024);
	CHECK(Live == FullVeil(S, false));
	// Charcoal too.
	A::AtlasStateData C;
	std::vector<uint8_t> LiveC(1024 * 1024, 255);
	FlyLeg(C, 0, 0, 6000, 6000, 300, &LiveC);
	CHECK(LiveC == FullVeil(C, true));
}

TEST_CASE("atlas: charted fraction counts explored land only")
{
	A::Grid E(1024);
	std::vector<uint8_t> Land(1024 * 1024, 0);
	for (int J = 0; J < 10; ++J)
		for (int I = 0; I < 10; ++I) Land[J * 1024 + I] = 1;      // 100 land texels
	for (int I = 0; I < 25; ++I) E.SetAt(I, 0, 200);             // 10 of them on land (row 0, I < 10), 15 at sea
	E.SetAt(0, 1, 127);                                           // below the threshold
	E.SetAt(1, 1, 128);                                           // at it
	CHECK_NEAR(A::ChartedFraction(E, Land), 11.0 / 100.0, 1e-12);
	std::vector<uint8_t> NoLand(1024 * 1024, 0);
	CHECK_NEAR(A::ChartedFraction(E, NoLand), 0.0, 1e-12);
	std::vector<uint8_t> WrongSize(10, 1);
	CHECK_NEAR(A::ChartedFraction(E, WrongSize), 0.0, 1e-12);
}

// --- places --------------------------------------------------------------------------------------------------

TEST_CASE("atlas: discovery never regresses")
{
	A::DiscoverySet D;
	CHECK(D.StateOf("isle_vardey") == A::Seen::None);
	CHECK(D.Sight("isle_vardey"));
	CHECK(!D.Sight("isle_vardey"));
	CHECK(D.StateOf("isle_vardey") == A::Seen::Sighted);
	CHECK(D.Discover("isle_vardey", 3));
	CHECK(!D.Discover("isle_vardey", 9));                         // the day stays the first one
	CHECK(D.All().at("isle_vardey").Day == 3);
	CHECK(!D.Sight("isle_vardey"));                               // never back to Sighted
	CHECK(D.IsDiscovered("isle_vardey"));
	CHECK(D.Discover("view_hrimey", -1));                         // straight to Discovered
	CHECK(D.Sight("isle_hagey"));
	CHECK_EQ(D.Count(A::Seen::Sighted), 3u);
	CHECK_EQ(D.Count(A::Seen::Discovered), 2u);
	CHECK(!D.Sight(""));
	CHECK(!D.Discover("", 1));
}

// --- the trail -------------------------------------------------------------------------------------------------

TEST_CASE("atlas: trail spacing, ring wrap at 600, alpha ends")
{
	A::Trail T;
	CHECK(T.Offer(0, 0, 10.0));                                  // the first always
	CHECK(!T.Offer(100, 0, 11.9));                               // too soon
	CHECK(T.Offer(100, 0, 12.0));                                // 2 s later
	CHECK(!T.Offer(103, 0, 20.0));                               // moved < 4 m (hovering)
	CHECK(T.Offer(104.5, 0, 20.0));
	CHECK(!T.Offer(500, 0, 19.0));                               // time going back (a load): refused
	CHECK_EQ(T.Size(), 3u);

	A::Trail R;
	for (int K = 0; K < 650; ++K) CHECK(R.Offer(K * 10.0, 0.0, K * 2.0));
	CHECK_EQ(R.Size(), 600u);
	const std::vector<A::TrailPoint> P = R.Points();
	REQUIRE(P.size() == 600u);
	CHECK_NEAR(P.front().X, 500.0, 1e-3);                        // the oldest kept is the 51st
	CHECK_NEAR(P.back().X, 6490.0, 1e-3);
	bool bOrdered = true;
	for (size_t I = 1; I < P.size(); ++I) bOrdered = bOrdered && P[I].T > P[I - 1].T;
	CHECK(bOrdered);
	// After the wrap the newest point is still what spacing compares against.
	CHECK(!R.Offer(6491.0, 0.0, 1298.5));
	CHECK(R.Offer(6500.0, 0.0, 1300.0));
	CHECK_NEAR(R.Points().back().X, 6500.0, 1e-3);

	// Assign keeps the newest 600 and behaves like the ring it replaced.
	std::vector<A::TrailPoint> Many;
	for (int K = 0; K < 700; ++K) Many.push_back(A::TrailPoint{ static_cast<float>(K), 0.f, K * 2.0 });
	A::Trail S;
	S.Assign(Many);
	CHECK_EQ(S.Size(), 600u);
	CHECK_NEAR(S.Points().front().X, 100.0, 1e-6);
	CHECK(S.Offer(1000.0, 0.0, 1400.0));
	CHECK_NEAR(S.Points().front().X, 101.0, 1e-6);
	CHECK_NEAR(S.Points().back().X, 1000.0, 1e-6);

	CHECK_NEAR(A::Trail::AlphaForAge(0.0), 1.0, 1e-12);
	CHECK_NEAR(A::Trail::AlphaForAge(-5.0), 1.0, 1e-12);
	CHECK_NEAR(A::Trail::AlphaForAge(600.0), 1.0 - 0.85 * 0.5, 1e-12);
	CHECK_NEAR(A::Trail::AlphaForAge(1200.0), 0.15, 1e-12);
	CHECK_NEAR(A::Trail::AlphaForAge(5000.0), 0.15, 1e-12);
}

// --- pins and the track ------------------------------------------------------------------------------------------

TEST_CASE("atlas: ClampLabel counts code points, never splits one, drops controls")
{
	const std::string S = "Varðvík ǫ";
	CHECK_EQ_STR(A::ClampLabel(S, 3), "Var");
	CHECK_EQ_STR(A::ClampLabel(S, 4), "Varð");
	CHECK_EQ_STR(A::ClampLabel(S, 6), "Varðví");
	CHECK_EQ_STR(A::ClampLabel(S, 9), S);
	CHECK_EQ_STR(A::ClampLabel(S, 24), S);
	CHECK_EQ_STR(A::ClampLabel("ǫǫǫǫ", 2), "ǫǫ");
	CHECK_EQ_STR(A::ClampLabel("nest\n?\t", 24), "nest?");
	CHECK_EQ_STR(A::ClampLabel(std::string("a\xC3") , 24), "a");               // truncated sequence dropped
	CHECK_EQ_STR(A::ClampLabel(std::string("a\xFF" "b"), 24), "ab");           // invalid byte dropped
	CHECK_EQ_STR(A::ClampLabel(std::string("\xC0\xAF" "x"), 24), "x");         // overlong form dropped
	CHECK_EQ_STR(A::ClampLabel("ᚠᚢᚦ🜂x", 4), "ᚠᚢᚦ🜂");                          // 3- and 4-byte sequences
	CHECK_EQ_STR(A::ClampLabel("abc", 0), "");
	// 24 by default.
	CHECK_EQ(A::ClampLabel(std::string(40, 'x')).size(), 24u);
}

TEST_CASE("atlas: pin book limit 64, ids never reused")
{
	A::PinBook B;
	int Last = 0;
	for (int K = 0; K < 64; ++K)
	{
		const int Id = B.Add(K * 100.0, 0.0, A::PinShape::Stone, A::PinInk::Ink, "p");
		CHECK(Id == Last + 1);
		Last = Id;
	}
	CHECK_EQ(B.Add(0, 0, A::PinShape::Eye, A::PinInk::Woad, "full"), 0);
	CHECK(B.Remove(10));
	CHECK(!B.Remove(10));
	const int Again = B.Add(1, 1, A::PinShape::Flame, A::PinInk::Madder, "nest? over the stack by the bay");
	CHECK_EQ(Again, 65);                                          // not 10
	CHECK(B.Find(10) == nullptr);
	REQUIRE(B.Find(65) != nullptr);
	CHECK_EQ(B.Find(65)->Label.size(), 24u);                       // clamped
	CHECK(B.SetLabel(65, "camp"));
	CHECK_EQ_STR(B.Find(65)->Label, "camp");
	CHECK(!B.SetLabel(999, "x"));
	const A::Pin* N = B.Nearest(260.0, 30.0, 100.0);
	REQUIRE(N != nullptr);
	CHECK_EQ(N->Id, 4);                                           // the pin at x = 300
	CHECK(B.Nearest(260.0, 3000.0, 100.0) == nullptr);

	// Load: ids kept, NextId past the largest, extras past 64 dropped, bad ids skipped.
	std::vector<A::Pin> In;
	for (int K = 0; K < 70; ++K)
	{
		A::Pin P;
		P.Id = K == 3 ? 0 : 100 + K;
		In.push_back(P);
	}
	A::PinBook L;
	L.Assign(In, 5);
	CHECK_EQ(L.All().size(), 64u);
	CHECK(L.Find(0) == nullptr);
	CHECK_EQ(L.GetNextId(), 100 + 64 + 1);                        // max kept id 164 (ids 100..164 minus the skipped one)
	A::PinBook L2;
	A::Pin Dup;
	Dup.Id = 7;
	L2.Assign({ Dup, Dup }, 50);
	CHECK_EQ(L2.All().size(), 1u);
	CHECK_EQ(L2.GetNextId(), 50);
}

TEST_CASE("atlas: shape, ink and track names round-trip")
{
	for (int K = 0; K < static_cast<int>(A::PinShape::Count); ++K)
	{
		A::PinShape S = A::PinShape::Stone;
		CHECK(A::PinShapeFromName(A::PinShapeName(static_cast<A::PinShape>(K)), S));
		CHECK(S == static_cast<A::PinShape>(K));
	}
	for (int K = 0; K < static_cast<int>(A::PinInk::Count); ++K)
	{
		A::PinInk I = A::PinInk::Ink;
		CHECK(A::PinInkFromName(A::PinInkName(static_cast<A::PinInk>(K)), I));
		CHECK(I == static_cast<A::PinInk>(K));
	}
	A::TrackKind T = A::TrackKind::None;
	CHECK(A::TrackKindFromName("story", T) && T == A::TrackKind::Story);
	CHECK(A::TrackKindFromName("none", T) && T == A::TrackKind::None);
	CHECK(!A::TrackKindFromName("cave", T));
	A::PinShape S = A::PinShape::Stone;
	CHECK(!A::PinShapeFromName("cave", S));
	CHECK_EQ_STR(A::PinShapeName(A::PinShape::Question), "question");
	CHECK_EQ_STR(A::PinInkName(A::PinInk::Ochre), "ochre");
}

TEST_CASE("atlas: the story retakes the track only after the player's 2 minutes")
{
	A::Track T;
	CHECK(A::StoryMayRetake(T, 0.0));                             // nothing tracked
	T.Kind = A::TrackKind::Pin;
	T.Id = "1";
	T.SetAtS = 1000.0;
	CHECK(!A::StoryMayRetake(T, 1119.0));
	CHECK(A::StoryMayRetake(T, 1121.0));
	CHECK(A::StoryMayRetake(T, 1120.0));                          // at exactly 120 s
	T.Kind = A::TrackKind::Story;
	T.SetAtS = -1.0;                                              // the story's own
	CHECK(A::StoryMayRetake(T, 5.0));
}

// --- heat ------------------------------------------------------------------------------------------------------------

TEST_CASE("atlas: heat half-life, held floor, levels")
{
	A::HeatGrid H;
	// At a cell centre the whole amount lands on that cell.
	const double Cx = A::FromGrid(20.5, A::HeatRes), Cy = A::FromGrid(30.5, A::HeatRes);
	H.Add(Cx, Cy, 0.8);
	CHECK_NEAR(H.Cell(20, 30), 0.8, 1e-6);
	CHECK_NEAR(H.At(Cx, Cy), 0.8, 1e-6);
	// Halfway between two centres: split evenly.
	A::HeatGrid Hs;
	Hs.Add(A::FromGrid(11.0, A::HeatRes), A::FromGrid(5.5, A::HeatRes), 1.0);
	CHECK_NEAR(Hs.Cell(10, 5), 0.5, 1e-6);
	CHECK_NEAR(Hs.Cell(11, 5), 0.5, 1e-6);
	// 48 game hours: half.
	H.Decay(48.0);
	CHECK_NEAR(H.Cell(20, 30), 0.4, 1e-6);
	H.Decay(24.0);
	CHECK_NEAR(H.Cell(20, 30), 0.4 * 0.70710678, 1e-6);
	H.Decay(0.0);
	CHECK_NEAR(H.Cell(20, 30), 0.4 * 0.70710678, 1e-6);
	// Cells cap at 3.
	A::HeatGrid Cap;
	for (int K = 0; K < 10; ++K) Cap.Add(Cx, Cy, 1.0);
	CHECK_NEAR(Cap.Cell(20, 30), 3.0, 1e-6);

	// A held source is a floor that does not decay, full within a cell, gone at 1.5 cells.
	A::HeatGrid Hd;
	const double CellM = 45000.0 / A::HeatRes;
	Hd.Hold("camp_lundr", 1000.0, -2000.0);
	CHECK_NEAR(Hd.At(1000.0, -2000.0), 1.0, 1e-9);
	CHECK_NEAR(Hd.At(1000.0 + 0.9 * CellM, -2000.0), 1.0, 1e-9);
	CHECK_NEAR(Hd.At(1000.0 + 1.25 * CellM, -2000.0), 0.5, 1e-9);
	CHECK_NEAR(Hd.At(1000.0 + 1.6 * CellM, -2000.0), 0.0, 1e-9);
	Hd.Decay(500.0);
	CHECK_NEAR(Hd.At(1000.0, -2000.0), 1.0, 1e-9);
	Hd.Add(1000.0, -2000.0, 3.0);
	CHECK(Hd.At(1000.0, -2000.0) > 1.0);                          // a floor, not a cap
	Hd.Release("camp_lundr");
	A::HeatGrid Empty;
	Hd.Clear();
	CHECK(Hd == Empty);

	CHECK_EQ(A::HeatGrid::LevelOf(0.0), 0);
	CHECK_EQ(A::HeatGrid::LevelOf(0.149), 0);
	CHECK_EQ(A::HeatGrid::LevelOf(0.15), 1);
	CHECK_EQ(A::HeatGrid::LevelOf(0.499), 1);
	CHECK_EQ(A::HeatGrid::LevelOf(0.5), 2);
	CHECK_EQ(A::HeatGrid::LevelOf(0.999), 2);
	CHECK_EQ(A::HeatGrid::LevelOf(1.0), 3);
	CHECK_EQ(A::HeatGrid::LevelOf(3.0), 3);
}

// --- the blob --------------------------------------------------------------------------------------------------------

TEST_CASE("atlas blob: {} reads as a blank charcoal chart")
{
	A::AtlasStateData D;
	D.bInked = true;
	D.Places.Discover("isle_vardey", 1);
	std::string Err;
	REQUIRE_MSG(A::AtlasStateData::FromJson(Json::MakeObject(), D, &Err), Err);
	CHECK(D == A::AtlasStateData());
	CHECK(!D.bInked);
	CHECK_EQ(D.InkedDay, -1);
	CHECK(!D.bInkRevealPending);
	CHECK_EQ(D.Explored.Res(), A::ExploredRes);
	CHECK_EQ(D.Sighted.Res(), A::SightedRes);
	CHECK_EQ(D.Explored.CountAtLeast(1), 0u);
	CHECK_EQ(D.Places.Count(A::Seen::None), 0u);
	CHECK_EQ(D.Breadcrumbs.Size(), 0u);
	CHECK(D.Pins.All().empty());
	CHECK_EQ(D.Pins.GetNextId(), 1);
	CHECK(D.Tracked.Kind == A::TrackKind::None);
	CHECK_EQ(D.Heat.CellsData().size(), static_cast<size_t>(A::HeatRes * A::HeatRes));
	// Not an object: an error.
	CHECK(!A::AtlasStateData::FromJson(Json(3), D, &Err));
}

TEST_CASE("atlas blob: a full round trip is equal, and stable on a second pass")
{
	A::AtlasStateData S;
	std::vector<uint8_t> Dummy(1024 * 1024);
	FlyLeg(S, -4000, -6000, 5000, 2000, 220);
	FlyLeg(S, 5000, 2000, -1000, 9000, 35);
	A::RevealViewpoint(S, -2000, 4000);
	S.Places.Sight("isle_hagey");
	S.Places.Discover("isle_vardey", 2);
	S.Places.Discover("view_hrimey", -1);
	for (int K = 0; K < 700; ++K) S.Breadcrumbs.Offer(-4000.0 + K * 13.37, -6000.0 + K * 7.11, 812.5 + K * 2.0);
	S.Pins.Add(120.25, -5300.5, A::PinShape::Eye, A::PinInk::Woad, "nest?");
	const int Gone = S.Pins.Add(1, 2, A::PinShape::Cross, A::PinInk::Madder, "x");
	S.Pins.Add(-777.125, 3333.0, A::PinShape::Question, A::PinInk::Ochre, "Varðvík ǫ hǫfn");
	S.Pins.Remove(Gone);
	S.Tracked.Kind = A::TrackKind::Pin;
	S.Tracked.Id = "1";
	S.Tracked.X = 120.25;
	S.Tracked.Y = -5300.5;
	S.Tracked.SetAtS = 812.5;
	S.Heat.Add(1000, 1000, 0.37);
	S.Heat.Add(-8000, 5000, 1.9);
	S.Heat.Decay(7.5);
	S.Heat.Hold("camp_lundr", 6100.0, -2400.0);
	S.bInked = true;
	S.InkedDay = 3;
	S.bInkRevealPending = true;

	const Json J = S.ToJson();
	// Through text, as the save writes it.
	Json Parsed;
	std::string Err;
	REQUIRE_MSG(Json::Parse(J.Dump(), Parsed, &Err), Err);
	A::AtlasStateData B;
	REQUIRE_MSG(A::AtlasStateData::FromJson(Parsed, B, &Err), Err);
	CHECK(B == S);
	CHECK(!(B != S));
	CHECK(B.Pins.GetNextId() == 4);
	CHECK(B.Pins.Find(Gone) == nullptr);
	CHECK(B.Heat.HeldSources().size() == 1u);
	CHECK(B.Breadcrumbs.Size() == 600u);
	// A second pass is bit-identical (the codec is idempotent), the JSON text too.
	A::AtlasStateData C;
	REQUIRE(A::AtlasStateData::FromJson(B.ToJson(), C, &Err));
	CHECK(C == B);
	CHECK(C.Explored == B.Explored);
	CHECK(C.Sighted == B.Sighted);
	CHECK_EQ_STR(C.ToJson().Dump(), B.ToJson().Dump());
	// The veil of the restored grids equals the veil of a codec pass of the live ones.
	CHECK(FullVeil(B, false) == FullVeil(C, false));
	// Typical size: tens of KB at most for a session like this.
	CHECK(J.Dump().size() < 120 * 1024);
	// Something actually differs when it should.
	A::AtlasStateData D = B;
	D.Places.Sight("isle_new");
	CHECK(D != B);
	D = B;
	D.Explored.SetAt(5, 5, 255);
	CHECK(D != B);
	D = B;
	D.Heat.Add(0, 0, 0.5);
	CHECK(D != B);
	(void)Dummy;
}

TEST_CASE("atlas blob: wrong types and bad members are errors; another build's grid is dropped")
{
	std::string Err;
	A::AtlasStateData D;
	const char* Bad[] =
	{
		R"({"inked": 1})",
		R"({"inkedDay": "3"})",
		R"({"explored": []})",
		R"({"explored": {"res": 1024, "q": 4}})",
		R"({"explored": {"res": 1024, "q": 0, "rle": "AAAA"}})",
		R"({"explored": {"res": 1024, "q": 4, "rle": "@@@@"}})",
		R"({"places": {"isle_vardey": 2}})",
		R"({"places": {"isle_vardey": [5, 0]}})",
		R"({"trail": [[1, 2]]})",
		R"({"pins": {"list": [{"x": 1}]}})",
		R"({"pins": {"list": [{"id": 1, "shape": "cave"}]}})",
		R"({"pins": {"list": [{"id": 1, "ink": "blood"}]}})",
		R"({"pins": {"next": 0}})",
		R"({"track": {"kind": "everything"}})",
		R"({"heat": {"q": "AAAA"}})",
		R"({"heat": {"held": {"camp_lundr": [1, 2]}}})",
	};
	for (const char* T : Bad)
	{
		Json J;
		REQUIRE(Json::Parse(T, J));
		Err.clear();
		CHECK_MSG(!A::AtlasStateData::FromJson(J, D, &Err), std::string("accepted: ") + T);
		CHECK_MSG(!Err.empty(), std::string("no error text for: ") + T);
	}
	// A grid of another resolution is dropped (never rescaled); the rest loads.
	A::Grid Other(256);
	Other.Fill(255);
	Json J = Json::MakeObject();
	Json G = Json::MakeObject();
	G.Set("res", 256);
	G.Set("q", 4);
	G.Set("rle", Other.Pack(4));
	J.Set("explored", G);
	J.Set("inked", true);
	A::AtlasStateData Out;
	REQUIRE_MSG(A::AtlasStateData::FromJson(J, Out, &Err), Err);
	CHECK_EQ(Out.Explored.Res(), A::ExploredRes);
	CHECK_EQ(Out.Explored.CountAtLeast(1), 0u);
	CHECK(Out.bInked);
	// A place in state 0 is simply absent.
	Json P;
	REQUIRE(Json::Parse(R"({"places": {"isle_a": [0, -1], "isle_b": [1, -1], "isle_c": [2, 4]}})", P));
	REQUIRE(A::AtlasStateData::FromJson(P, Out, &Err));
	CHECK_EQ(Out.Places.Count(A::Seen::None), 2u);
	CHECK(Out.Places.StateOf("isle_b") == A::Seen::Sighted);
	CHECK(Out.Places.All().at("isle_c").Day == 4);
}

TEST_CASE("atlas: stamp view, viewpoint reveal, reveal all")
{
	A::AtlasStateData S;
	const A::Rect R = A::StampView(S, 0.0, 0.0, 100.0, 1.0);
	// Explored radius 530 m (~12 texels), Sighted 3300 m (~37.5 Sighted texels = ~75 Explored texels): the union is Sighted's.
	CHECK(!R.IsEmpty());
	CHECK(R.Width() >= 2 * 37 * 2 && R.Width() <= 2 * 39 * 2);
	CHECK_EQ(S.Explored.At(512, 512), 255);
	CHECK_EQ(S.Sighted.At(256, 256), A::SightedPeak);
	// Fog shrinks both radii.
	A::AtlasStateData F;
	const A::Rect RF = A::StampView(F, 0.0, 0.0, 100.0, A::VisibilityFactor(1, 0, 0));
	CHECK(RF.Width() < R.Width());
	// Hovering in place: nothing new.
	CHECK(A::StampView(S, 0.0, 0.0, 100.0, 1.0).IsEmpty());

	A::AtlasStateData V;
	const A::Rect RV = A::RevealViewpoint(V, 5000.0, -5000.0);
	CHECK(!RV.IsEmpty());
	const int Ci = static_cast<int>(A::ToGrid(5000.0, 1024)), Cj = static_cast<int>(A::ToGrid(-5000.0, 1024));
	CHECK_EQ(V.Explored.At(Ci, Cj), A::ViewpointExplored);
	CHECK_EQ(V.Sighted.At(Ci / 2, Cj / 2), 255);
	// 8 km: roughly 182 Explored texels each way.
	CHECK(RV.Width() > 2 * 175 && RV.Width() < 2 * 190);

	A::AtlasStateData All;
	const A::Rect RA = A::RevealAll(All);
	CHECK(RectEq(RA, 0, 0, A::ExploredRes, A::ExploredRes));
	CHECK_EQ(All.Explored.CountAtLeast(255), static_cast<size_t>(A::ExploredRes) * A::ExploredRes);
	CHECK_EQ(All.Sighted.CountAtLeast(255), static_cast<size_t>(A::SightedRes) * A::SightedRes);
	const std::vector<uint8_t> Veil = FullVeil(All, false);
	CHECK_EQ(Veil[12345], 0);
}
