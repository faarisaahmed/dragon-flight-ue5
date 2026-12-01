#pragma once

// UE-free (see DragonCoreTypes.h). Regard: how each of the 12 settlements sees him
// (ROADMAP C15, SYS_OpenWorld "Memory" rule).

#include <cstdint>
#include <string>

namespace DragonCore
{
	enum class RegardTier : uint8_t
	{
		Fear,       // value < -20
		Wary,       // -20 <= value < +20
		Tolerant,   // +20 <= value < +50
		Kin         // +50 <= value
	};

	constexpr int NumSettlements = 12;

	/**
	 * The settlements in canonical order (save layout, Regard arrays, endings). Ids are the stable
	 * ids of Content/UI/Strings/Places.csv (STORY_BIBLE §11.4):
	 *   place_vardvik, place_skarfasker, place_hagey, place_saetrey, place_kaupangr,
	 *   place_inis_chaorainn, place_inis_ghiuthais, place_hrimey, place_hjallnes,
	 *   place_grasey, place_lyngey, place_ketilshofn
	 * Never reorder: append only (a reorder is a save migration).
	 */
	extern const char* const SettlementIds[NumSettlements];

	/** Index of a settlement id in SettlementIds, -1 when unknown. */
	int SettlementIndex(const std::string& Id);

	/** Tier of a value (thresholds above). */
	RegardTier TierOf(double Value);
	const char* TierName(RegardTier Tier);   // "fear", "wary", "tolerant", "kin"

	/** One settlement's regard. */
	struct RegardEntry
	{
		double Value = 0.0;          // -100 .. +100
		double PositiveSum = 0.0;    // sum of every positive delta ever applied (raises the floor)

		/** The floor Value drifts back up to: -45 + 0.4 * PositiveSum, capped at +20. */
		double Floor() const;
		bool operator==(const RegardEntry& O) const { return Value == O.Value && PositiveSum == O.PositiveSum; }
	};

	/** Regard for all settlements. */
	class RegardBook
	{
	public:
		/** Adds Delta (clamped to [-100, 100] afterwards). Positive deltas also raise the floor. Bad index: ignored. */
		void Add(int Index, double Delta);
		/** Once per game day: any value below its floor rises 0.5 toward it. Values never drift down. */
		void DailyDrift();

		double Value(int Index) const;
		RegardTier Tier(int Index) const { return TierOf(Value(Index)); }
		/** How many settlements are at MinTier or above (endings: "High >= 9 Kin"). */
		int CountAtLeast(RegardTier MinTier) const;

		const RegardEntry& Entry(int Index) const;
		/** For loading saves: sets both fields, clamped. Bad index: ignored. */
		void SetEntry(int Index, const RegardEntry& E);
		void Reset();

		bool operator==(const RegardBook& O) const;
		bool operator!=(const RegardBook& O) const { return !(*this == O); }

	private:
		RegardEntry Entries[NumSettlements];
	};
}
