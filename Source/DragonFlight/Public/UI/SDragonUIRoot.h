#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/SOverlay.h"

class UDragonUISubsystem;
class SDragonScreen;

/**
 * The one widget UDragonUISubsystem adds to the game viewport (AddViewportWidgetContent, Z 10).
 * An overlay of layers, bottom to top (SYS_UI §14.3, adjusted: letterbox and subtitles are drawn by
 * the HUD layer itself):
 *
 *   0   HUD            SDragonHudLayer, hit-test invisible
 *   15  scrim + blur   SBackgroundBlur (strength 8; 0 on Low quality) + Scrim colour, faded with the
 *                      top screen's presence when its register is Hall/Codex
 *   20  screens        every live screen; only the top one is Visible, the others HitTestInvisible
 *   40  modal          SDragonModal over its own dim
 *   90  veil           SDragonVeil / the in-game boot screen
 *   95  notice         DragonReport::Notice() and dev text
 *   100 pointer        the software arrow (FDragonPointerBridge GamePointer mode)
 *
 * Global keys while a screen is up (OnPreviewKeyDown, through FDragonActions in the menu and
 * global contexts): MenuBack/Pause -> the top screen's HandleBack, else Pop; Chart in the hub ->
 * close when on Chart, else switch to Chart; ControlsRef -> Settings ▸ Controls; Report (F8) and
 * dev keys pass through to the controller. Everything else goes to the focused widget.
 *
 * OnPaint records GFrameCounter (UDragonUISubsystem::WasRootPaintedRecently: window capture check).
 */
class DRAGONFLIGHT_API SDragonUIRoot : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonUIRoot) {}
		SLATE_ARGUMENT(TWeakObjectPtr<UDragonUISubsystem>, Owner)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	void SetHud(const TSharedRef<SWidget>& Hud);
	void AddScreen(const TSharedRef<SDragonScreen>& Screen);
	void RemoveScreen(const TSharedRef<SDragonScreen>& Screen);
	/** Makes Top the only hit-testable screen (nullptr: none). */
	void SetTopScreen(const TSharedPtr<SDragonScreen>& Top);
	void SetModal(const TSharedPtr<SWidget>& Modal);
	void SetVeil(const TSharedPtr<SWidget>& Veil);
	/** 0..1 scrim/blur presence and whether to blur (Hall/Codex screens). */
	void SetScrim(float Presence, bool bBlur);

	uint64 GetLastPaintFrame() const { return LastPaintFrame; }

	virtual FReply OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return false; }
	/** Covered screens collapse once the top one has fully entered (nothing drawn twice under a Hall panel). */
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	/** Hides the system cursor while a pad drives the menus, under -GamePointer, and on pointer-less screens. */
	virtual FCursorReply OnCursorQuery(const FGeometry& MyGeometry, const FPointerEvent& CursorEvent) const override;

private:
	/** Back from the keyboard, the pad or the right button: the top screen's HandleBack, else Pop. */
	void Back();
	float GetBlurStrength() const;
	FSlateColor GetScrimColor() const;

	TWeakObjectPtr<UDragonUISubsystem> Owner;
	TWeakPtr<SDragonScreen> TopScreen;
	TSharedPtr<SOverlay> Layers;
	TSharedPtr<SOverlay> ScreenLayer;
	TSharedPtr<SWidget> ScrimWidget;
	SOverlay::FOverlaySlot* HudSlot = nullptr;
	SOverlay::FOverlaySlot* ModalSlot = nullptr;
	SOverlay::FOverlaySlot* VeilSlot = nullptr;
	TArray<TSharedRef<SDragonScreen>> Screens;
	float ScrimPresence = 0.f;
	bool bScrimBlur = false;
	mutable uint64 LastPaintFrame = 0;
};
