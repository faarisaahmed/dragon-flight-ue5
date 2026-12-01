#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"

class SHorizontalBox;

/**
 * Chapters (replay), SYS_UI §3.6: a horizontal strip of picture-stone cards (300x420), clipped to
 * the Keyhole.png silhouette, LB/RB or the D-pad along the strip (the strip scrolls to keep the
 * focused card centred, Panel 280 ms). Each card: the Roman numeral (Marcellus), the title, a
 * one-line blurb hidden until reached, a status: Locked = the "lock.chain" icon, art desaturated
 * and darkened to 35 %; Played; Done = a Moss knot. Counts ("Lore 4/7 · Wildlife 2/5") under it.
 * Card art: Content/UI/Chapters/ChNN.jpg when present (rendered later from planned vistas), else a
 * procedural face: the keyhole filled with Night, the Beast ribbon and the numeral large.
 * The Beast.png ribbon runs along the strip's top edge. Focused card: lifts 8 px, Bronze outline,
 * Ember diamond under it. Replay (Accept on a reached card) asks with a modal ("Replay keeps your
 * Saga's discoveries; story choices in replays do not change your Saga.") then
 * FDragonUIFlow::ReplayChapter. Locked: Deny + the reason in the description line.
 */
class DRAGONFLIGHT_API SDragonChapters : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonChapters) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Chapters; }
	virtual EDragonScreenPause GetPausePolicy() const override { return EDragonScreenPause::NoPause; }
	virtual bool WantsBlur() const override { return false; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleMenuAction(EDragonAction Action) override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	void Rebuild();
	void FocusCard(int32 Index);
	void Replay(int32 Index);

	TArray<FUiChapterCard> Cards;
	TArray<TSharedPtr<SWidget>> CardWidgets;
	TSharedPtr<SHorizontalBox> Strip;
	int32 FocusedIndex = 0;
	float ScrollX = 0.f;
	float ScrollTarget = 0.f;

	// Implementation (P5).
	void OnCardFocused(int32 Index);
	TOptional<FSlateRenderTransform> GetStripTransform() const;
	int32 Saga = 0;
	bool bScrollInit = false;
};
