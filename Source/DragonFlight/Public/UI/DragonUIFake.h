#pragma once

#include "CoreMinimal.h"
#include "UI/DragonUITypes.h"

/**
 * -UiFake (SYS_UI §14.4-14.5): believable view-models with no story, hunters or saves, so every
 * screen and HUD state can be built, photographed and navigated before the systems behind it exist.
 *
 *   -UiFake                 front-end data (3 sagas of slots, 12 chapter cards, a Journey) is fake
 *   -UiFake=<scene>         and the HUD shows that EUiFakeScene (calm, objective, prompt, toasts,
 *                           subtitles, cutscene, aim, ground, hurt, arrival, everything)
 *   DF.UiFake <scene>|off   the same at run time (non-Shipping)
 *
 * The HUD fill happens AFTER the real build each frame (FDragonHudModelBuilder runs first), so the
 * real flight numbers stay unless the scene overrides them; scenes animate on Time (real seconds)
 * where the real thing would (the hold prompt fills, the skip ring loops) but every AutoShot frame
 * is taken at a fixed scene time (FDragonUIShots), so shots are repeatable.
 *
 * Names come from STORY_BIBLE (Varðey, Mór, "Herring Year"...) and the sample texts are the
 * "ui.fake.*" rows of Content/UI/Strings/UI/data.csv, each noted "sample, not shipped": Shipping
 * compiles IsOn() to false.
 */
struct DRAGONFLIGHT_API FDragonUIFake
{
	static bool IsOn();
	/** The faked objective's distance (the compass, the world marker, the minimap's rim and the chart's readout all use it). */
	static constexpr float ObjectiveDistanceM = 2400.f;
	static void SetOn(bool bOn);
	static EUiFakeScene GetScene();
	static void SetScene(EUiFakeScene Scene);
	/** "calm" -> Calm ... ; false when unknown. */
	static bool ParseScene(const FString& Name, EUiFakeScene& Out);
	static const TCHAR* SceneName(EUiFakeScene Scene);
	/** Freezes the scene clock at T seconds (AutoShot); < 0 = run on real time. */
	static void SetFrozenTime(double T);
	/** Fake play mode (default Saga): FDragonUIData::IsSagaMode answers this while IsOn(), so the
	 *  Open Skies hub and Journey (ui_journey_skies) can be shown without leaving the saga. */
	static void SetSagaMode(bool bSaga);
	static bool IsSagaMode();

	static void FillHud(FUiHudFrame& Frame, double RealTime);
	static void FillSlots(int32 Saga, EDragonSlotsMode Mode, TArray<FUiSaveRow>& Out);
	static FUiSagaSummary FillSaga(int32 Saga);
	static void FillChapters(TArray<FUiChapterCard>& Out);
	static FUiJourneyView FillJourney();
};
