#pragma once

#include "CoreMinimal.h"
#include "UI/DragonUITypes.h"

/**
 * Front-end and hub data, built from the save, story and world-state systems (never read while
 * painting: screens call these when they open or when OnActivated runs again). Under -UiFake every
 * function returns FDragonUIFake's data instead, so the gallery shows full slots and chapters on a
 * machine with no saves.
 *
 * Text comes from the string tables (Content/UI/Strings/UI/<area>.csv, "ui.data.*" keys) and FDragonIds
 * (place names); FDragonUIFormat formats times and distances.
 */
struct DRAGONFLIGHT_API FDragonUIData
{
	/** Any saga (1-3) has at least one slot. */
	static bool HasAnySave();
	/** The saga whose latest slot is newest; 0 when there are none. */
	static int32 MostRecentSaga();
	/** The first saga (1-3) with no slots; 0 when all three are used. */
	static int32 FirstFreeSaga();
	static FUiSagaSummary SagaSummary(int32 Saga);
	/**
	 * Rows of a saga, newest first, the newest flagged Latest (SYS_UI §3.5). Save mode lists the five
	 * manual slots instead, empty ones included (bEmpty). Headers only: no save is loaded.
	 */
	static void ListSlots(int32 Saga, EDragonSlotsMode Mode, TArray<FUiSaveRow>& Out);
	/** Chapter cards from story.json (and the saga's visited/complete state); locked cards have no blurb. */
	static void ChapterCards(int32 Saga, TArray<FUiChapterCard>& Out);
	/** Journey's right column (objective, condition, saga stats, can-save). */
	static FUiJourneyView Journey(const UObject* WorldContext);
	/** Content/UI/Credits.json (sections of lines). */
	static void Credits(TArray<FUiCreditSection>& Out);
	/** A loading proverb and a tip ("ui.boot.proverb.N", "ui.tip.N"), chosen by Seed. */
	static FText Proverb(int32 Seed);
	static FText Tip(int32 Seed);
	/** "build 64aabd5" (DragonReport::BuildId). */
	static FText BuildLabel();
	/** Open Skies (free flight) vs Saga mode. */
	static bool IsSagaMode(const UObject* WorldContext);
};
