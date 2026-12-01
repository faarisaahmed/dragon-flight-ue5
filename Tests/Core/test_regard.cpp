// DragonCore regard: how each settlement sees him.

#include "dtest.h"
#include "Core/DragonRegard.h"

using namespace DragonCore;

TEST_CASE("regard: settlement ids in canonical order")
{
	const char* const Expected[NumSettlements] =
	{
		"place_vardvik", "place_skarfasker", "place_hagey", "place_saetrey", "place_kaupangr",
		"place_inis_chaorainn", "place_inis_ghiuthais", "place_hrimey", "place_hjallnes",
		"place_grasey", "place_lyngey", "place_ketilshofn"
	};
	for (int i = 0; i < NumSettlements; ++i)
	{
		CHECK_EQ_STR(SettlementIds[i], Expected[i]);
		CHECK_EQ(SettlementIndex(Expected[i]), i);
	}
	CHECK_EQ(SettlementIndex("place_logberg"), -1);
	CHECK_EQ(SettlementIndex(""), -1);
}

TEST_CASE("regard: tiers and names")
{
	CHECK(TierOf(-100.0) == RegardTier::Fear);
	CHECK(TierOf(-20.01) == RegardTier::Fear);
	CHECK(TierOf(-20.0) == RegardTier::Wary);
	CHECK(TierOf(0.0) == RegardTier::Wary);
	CHECK(TierOf(19.99) == RegardTier::Wary);
	CHECK(TierOf(20.0) == RegardTier::Tolerant);
	CHECK(TierOf(49.99) == RegardTier::Tolerant);
	CHECK(TierOf(50.0) == RegardTier::Kin);
	CHECK(TierOf(100.0) == RegardTier::Kin);
	CHECK_EQ_STR(TierName(RegardTier::Fear), "fear");
	CHECK_EQ_STR(TierName(RegardTier::Wary), "wary");
	CHECK_EQ_STR(TierName(RegardTier::Tolerant), "tolerant");
	CHECK_EQ_STR(TierName(RegardTier::Kin), "kin");
}

TEST_CASE("regard: floor rises with kindness, capped at +20")
{
	RegardEntry E;
	CHECK_EQ(E.Floor(), -45.0);
	E.PositiveSum = 50.0;
	CHECK_NEAR(E.Floor(), -25.0, 1e-12);
	E.PositiveSum = 162.5;
	CHECK_NEAR(E.Floor(), 20.0, 1e-12);
	E.PositiveSum = 1000.0;
	CHECK_EQ(E.Floor(), 20.0);
}

TEST_CASE("regard: add clamps and only positive deltas raise the floor")
{
	RegardBook B;
	B.Add(0, 30.0);
	CHECK_EQ(B.Value(0), 30.0);
	CHECK_EQ(B.Entry(0).PositiveSum, 30.0);
	B.Add(0, -50.0);
	CHECK_EQ(B.Value(0), -20.0);
	CHECK_EQ(B.Entry(0).PositiveSum, 30.0);
	B.Add(0, 500.0);
	CHECK_EQ(B.Value(0), 100.0);
	CHECK_EQ(B.Entry(0).PositiveSum, 530.0);   // the whole delta counts, even past the clamp
	B.Add(0, -1000.0);
	CHECK_EQ(B.Value(0), -100.0);
	CHECK(B.Tier(0) == RegardTier::Fear);
	// bad indices are ignored and read as 0
	B.Add(-1, 10.0);
	B.Add(NumSettlements, 10.0);
	CHECK_EQ(B.Value(-1), 0.0);
	CHECK_EQ(B.Value(NumSettlements), 0.0);
	CHECK_EQ(B.Entry(99).Value, 0.0);
	CHECK_EQ(B.Entry(99).PositiveSum, 0.0);
}

TEST_CASE("regard: daily drift rises toward the floor, never down")
{
	RegardBook B;
	B.Add(1, -60.0);              // floor -45
	B.DailyDrift();
	CHECK_EQ(B.Value(1), -59.5);
	for (int i = 0; i < 100; ++i) B.DailyDrift();
	CHECK_EQ(B.Value(1), -45.0);  // stops exactly at the floor
	B.DailyDrift();
	CHECK_EQ(B.Value(1), -45.0);

	// above the floor: no drift either way
	B.Add(2, 10.0);
	B.DailyDrift();
	CHECK_EQ(B.Value(2), 10.0);

	// a raised floor: 0.4 * 100 - 45 = -5
	B.Add(3, 100.0);
	B.Add(3, -120.0);
	CHECK_EQ(B.Value(3), -20.0);
	CHECK_NEAR(B.Entry(3).Floor(), -5.0, 1e-12);
	B.DailyDrift();
	CHECK_EQ(B.Value(3), -19.5);

	// within half a point of the floor: lands on it, not past it
	B.Add(4, -45.2);
	B.DailyDrift();
	CHECK_EQ(B.Value(4), -45.0);

	// everyone at zero is untouched
	CHECK_EQ(B.Value(0), 0.0);
}

TEST_CASE("regard: count at least a tier")
{
	RegardBook B;
	CHECK_EQ(B.CountAtLeast(RegardTier::Fear), NumSettlements);
	CHECK_EQ(B.CountAtLeast(RegardTier::Wary), NumSettlements);
	CHECK_EQ(B.CountAtLeast(RegardTier::Tolerant), 0);
	for (int i = 0; i < 9; ++i) B.Add(i, 60.0);
	B.Add(9, 25.0);
	B.Add(10, -30.0);
	CHECK_EQ(B.CountAtLeast(RegardTier::Kin), 9);
	CHECK_EQ(B.CountAtLeast(RegardTier::Tolerant), 10);
	CHECK_EQ(B.CountAtLeast(RegardTier::Wary), 11);
	CHECK_EQ(B.CountAtLeast(RegardTier::Fear), 12);
}

TEST_CASE("regard: set entry clamps, reset, equality")
{
	RegardBook A, B;
	CHECK(A == B);
	RegardEntry E;
	E.Value = 250.0;
	E.PositiveSum = -3.0;
	A.SetEntry(5, E);
	CHECK_EQ(A.Value(5), 100.0);
	CHECK_EQ(A.Entry(5).PositiveSum, 0.0);
	CHECK(A != B);
	E.Value = -12.5;
	E.PositiveSum = 40.0;
	A.SetEntry(5, E);
	CHECK(A.Entry(5) == E);
	A.SetEntry(-2, E);   // ignored
	A.SetEntry(12, E);
	B.SetEntry(5, E);
	CHECK(A == B);
	A.Reset();
	CHECK_EQ(A.Value(5), 0.0);
	CHECK_EQ(A.Entry(5).PositiveSum, 0.0);
	CHECK(A == RegardBook());
}
