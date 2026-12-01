#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUITypes.h"
#include "UI/DragonUIMotion.h"

class SDragonButton;

/**
 * A modal (SYS_UI §11.1), on the root's modal layer over a 0.5 Night dim:
 *
 *   ┌───────────────────────────── 640 x auto (Hall panel) ─────────────────────────────┐
 *   │  QUIT TO TITLE?                                                         (H2)       │
 *   │  ─────────────                                                                     │
 *   │  Your saga was last saved 4 min ago. Anything since then will be lost.  (Body)     │
 *   │  [ ] Always send                                        (optional checkbox row)    │
 *   │                                         [ Stay ]   [ Quit to title ]               │
 *   └────────────────────────────────────────────────────────────────────────────────────┘
 *
 * Options are SDragonButtons in a row, right-aligned (the default focused; destructive ones are
 * Danger with hold-to-confirm 0.8 s). Back = Choice -1 (unless no option is a cancel: then Back
 * does nothing). Enters with the Screen motion (scale 0.98 -> 1, fade), exits 200 ms. Calls
 * UDragonUISubsystem::CloseModal with the choice. Body supports glyph markup (SRichTextBlock +
 * FDragonGlyphDecorator) for the rebind conflict ("[Q] is used by Knife edge left. Swap?").
 */
class DRAGONFLIGHT_API SDragonModal : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonModal) {}
		SLATE_ARGUMENT(FDragonModalSpec, Spec)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	TSharedPtr<SWidget> GetInitialFocus() const;
	void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const;
	bool IsAnimating() const { return EnterT.IsRunning(); }

	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	void Choose(int32 Index);
	/** Back cancels only when some option is not hold-to-confirm (a lone destructive choice cannot be dismissed by accident). */
	bool HasCancel() const;
	int32 DefaultIndex() const;

	FDragonModalSpec Spec;
	TArray<TSharedPtr<SDragonButton>> Buttons;
	TSharedPtr<SWidget> CheckBox;
	bool bChecked = false;
	FDragonTween EnterT;
	bool bClosing = false;
};
