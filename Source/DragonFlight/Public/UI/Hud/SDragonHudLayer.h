#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Core/DragonHudCore.h"
#include "UI/Hud/DragonHudModules.h"

class UDragonUISubsystem;

/**
 * The flight HUD (SYS_UI §5): one leaf widget at the bottom of SDragonUIRoot, hit-test invisible,
 * that ticks the context machine and the modules and paints them with FDragonPainter.
 *
 * Paint order (bottom to top): Bands, HuntMarks, Markers, Reticle, ThreatRing, Stamina, Compass, Region,
 * Clock, Objective, Instruments, Condition, BindCords, Exposure, Toasts, Banners, Struggle, Prompts,
 * Subtitles, Letterbox, SaveKnot, Notice (M2 added the hunt's five; IMPL_M2 §10 U3).
 *
 * Visibility: drawn while flying, under the veil (only Letterbox/Subtitles), and while front-end
 * or hub screens are up it fades out (Hall screens hide it; the title hides it). The HUD mode
 * "Off" and F6's hide keep only Prompts, Subtitles, Letterbox (SYS_UI §5.2; today's F6 also kept
 * the cinema layer). A cutscene hides everything but Letterbox/Subtitles, as DrawHUD does today.
 *
 * Perf: OnPaint is timed (FPlatformTime) and reported to the subsystem with the element count:
 *   UI: hud paint avg 0.11 ms max 0.24 ms, elements max 212 (budget 0.25 ms / 600)
 */
class DRAGONFLIGHT_API SDragonHudLayer : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonHudLayer) {}
		SLATE_ARGUMENT(TWeakObjectPtr<UDragonUISubsystem>, Owner)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	/** 0..1: hidden under Hall screens (the subsystem sets it from the stack). */
	void SetScreenCover(float Cover01) { ScreenCover = Cover01; }
	bool IsAnimating() const;
	const DragonCore::Hud::Machine& GetPresence() const { return Presence; }

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override { return FVector2D(1920.0, 1080.0); }
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	FHudCtx MakeCtx(const FVector2D& Size, double Now, float Dt) const;
	void FeedMachine(const FUiHudFrame& Frame, float Dt);

	TWeakObjectPtr<UDragonUISubsystem> Owner;
	TArray<TUniquePtr<FDragonHudModule>> Modules;
	DragonCore::Hud::Machine Presence;
	DragonCore::Hud::Manoeuvre Manoeuvre;
	uint32 LastObjectiveSerial = 0;
	float ScreenCover = 0.f;
	FVector2D LastSize = FVector2D(1920.0, 1080.0);

	// --- P4 private additions ---------------------------------------------------------------------
	/** Per Modules entry: stays when the HUD is hidden (F6, the photo director's switch, a cutscene). */
	TArray<bool> CinemaModule;
	/** M2: what still draws while he is taken (marks, exposure, struggle, prompts, subtitles, letterbox). */
	TArray<bool> CaptiveModule;
	/** M2: drawn whatever the HUD mode, outside a scene (the threat ring and the struggle). */
	TArray<bool> AlwaysModule;
	/** M2: the general flight modules that step back (x0.4) while he is pinned (not the hunt's, not prompts). */
	TArray<bool> PinDimModule;
	TArray<bool> TopBandModule;     // compass, region, clock: gone while he is pinned or in the last struggle
	float TopBandShown = 1.f;
	/** (Round 1) The banners module (owned by Modules): its arrival alpha becomes FHudCtx::ArrivalCover. */
	const class FHudBanners* BannersModule = nullptr;
	FDragonFade GeneralShown;           // the general modules' quick hide (a cutscene, bShowHud off)
	double NowS = 0.0;
	float DtS = 0.f;
	double StaminaFullAt = -1e9;
	float LastStamina01 = 1.f;
	bool bTicked = false;
};
