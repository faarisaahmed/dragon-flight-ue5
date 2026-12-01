#include "Core/DragonRegard.h"

#include "Core/DragonCoreTypes.h"

#include <cmath>

namespace DragonCore
{
	const char* const SettlementIds[NumSettlements] =
	{
		"place_vardvik",
		"place_skarfasker",
		"place_hagey",
		"place_saetrey",
		"place_kaupangr",
		"place_inis_chaorainn",
		"place_inis_ghiuthais",
		"place_hrimey",
		"place_hjallnes",
		"place_grasey",
		"place_lyngey",
		"place_ketilshofn"
	};

	namespace
	{
		constexpr double RegardMin = -100.0;
		constexpr double RegardMax = 100.0;
		constexpr double RegardFloorBase = -45.0;
		constexpr double RegardFloorPerPositive = 0.4;
		constexpr double RegardFloorCap = 20.0;
		constexpr double RegardDriftPerDay = 0.5;

		const RegardEntry RegardDefaultEntry;

		bool RegardValidIndex(int Index) { return Index >= 0 && Index < NumSettlements; }
	}

	int SettlementIndex(const std::string& Id)
	{
		for (int i = 0; i < NumSettlements; ++i)
			if (Id == SettlementIds[i]) return i;
		return -1;
	}

	RegardTier TierOf(double Value)
	{
		if (Value < -20.0) return RegardTier::Fear;
		if (Value < 20.0) return RegardTier::Wary;
		if (Value < 50.0) return RegardTier::Tolerant;
		return RegardTier::Kin;
	}

	const char* TierName(RegardTier Tier)
	{
		switch (Tier)
		{
		case RegardTier::Fear: return "fear";
		case RegardTier::Wary: return "wary";
		case RegardTier::Tolerant: return "tolerant";
		case RegardTier::Kin: return "kin";
		}
		return "wary";
	}

	double RegardEntry::Floor() const
	{
		// Every kindness ever done raises how far a settlement's fear can sink back to, but no
		// amount of past help makes a town think well of him on its own (the cap sits in Wary).
		const double F = RegardFloorBase + RegardFloorPerPositive * PositiveSum;
		return F < RegardFloorCap ? F : RegardFloorCap;
	}

	void RegardBook::Add(int Index, double Delta)
	{
		if (!RegardValidIndex(Index) || !std::isfinite(Delta)) return;
		RegardEntry& E = Entries[Index];
		if (Delta > 0.0) E.PositiveSum += Delta;
		E.Value = Clamp(E.Value + Delta, RegardMin, RegardMax);
	}

	void RegardBook::DailyDrift()
	{
		for (RegardEntry& E : Entries)
		{
			const double F = E.Floor();
			if (E.Value < F)
			{
				const double V = E.Value + RegardDriftPerDay;
				E.Value = V < F ? V : F;
			}
		}
	}

	double RegardBook::Value(int Index) const
	{
		return RegardValidIndex(Index) ? Entries[Index].Value : 0.0;
	}

	int RegardBook::CountAtLeast(RegardTier MinTier) const
	{
		int N = 0;
		for (const RegardEntry& E : Entries)
			if (static_cast<uint8_t>(TierOf(E.Value)) >= static_cast<uint8_t>(MinTier)) ++N;
		return N;
	}

	const RegardEntry& RegardBook::Entry(int Index) const
	{
		return RegardValidIndex(Index) ? Entries[Index] : RegardDefaultEntry;
	}

	void RegardBook::SetEntry(int Index, const RegardEntry& E)
	{
		if (!RegardValidIndex(Index)) return;
		// A hand-edited dump may hold anything; keep the book inside the ranges Add() maintains.
		RegardEntry& Dst = Entries[Index];
		Dst.Value = std::isfinite(E.Value) ? Clamp(E.Value, RegardMin, RegardMax) : 0.0;
		Dst.PositiveSum = (std::isfinite(E.PositiveSum) && E.PositiveSum > 0.0) ? E.PositiveSum : 0.0;
	}

	void RegardBook::Reset()
	{
		for (RegardEntry& E : Entries) E = RegardEntry();
	}

	bool RegardBook::operator==(const RegardBook& O) const
	{
		for (int i = 0; i < NumSettlements; ++i)
			if (!(Entries[i] == O.Entries[i])) return false;
		return true;
	}
}
