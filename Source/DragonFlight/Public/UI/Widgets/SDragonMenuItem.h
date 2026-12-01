#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

/**
 * A main-menu / Journey list item (SYS_UI §3.3 stage B, §4.1):
 *
 *   ◆ CONTINUE                                   focused: Ember diamond, Frost text, a 1 px bronze
 *     Chapter III · Straight Lines · Varðey      underline ink-drawing to the text width (360 ms);
 *     Day 6 · 7 h 12 m played · saved 2 h ago    meta lines (Small, Mist) rise in only while focused
 *
 * MenuItem type (Marcellus 20, tracking 120, upper case), row 52 px (+ meta when focused, the list
 * re-flows smoothly over 200 ms). Unfocused: Mist, no diamond. Disabled: Faint with the reason as
 * the meta line when focused (Save: "You can't save while you're being hunted."). Entrance: the
 * owner calls PlayEnter(Index) for the 40 ms stagger.
 */
class DRAGONFLIGHT_API SDragonMenuItem : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonMenuItem) {}
		SLATE_ATTRIBUTE(FText, Text)
		/** Up to two meta lines shown while focused. */
		SLATE_ATTRIBUTE(FText, Meta1)
		SLATE_ATTRIBUTE(FText, Meta2)
		SLATE_ATTRIBUTE(FText, DisabledReason)
		/**
		 * (Round 2) A summary row: Label in Small Mist, then Text as the value in BodyStrong Frost on the
		 * same line (New Saga step 4). Still a focusable item (it leads back to its step), but it reads
		 * as a record of a choice, not as one more menu entry.
		 */
		SLATE_ATTRIBUTE(FText, Label)
		SLATE_EVENT(FSimpleDelegate, OnClicked)
		SLATE_EVENT(FSimpleDelegate, OnFocused)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void PlayEnter(int32 Index);
	void Activate();

	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override;
	virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	TAttribute<FText> Text, Meta1, Meta2, DisabledReason, Label;
	FSimpleDelegate OnClicked, OnFocused;
	FDragonTween FocusT;      // diamond, colour, underline draw
	FDragonTween MetaT;       // meta lines height and rise
	FDragonTween EnterT;
	float EnterDelay = 0.f;
};
