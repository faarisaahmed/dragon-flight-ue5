#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

/**
 * A settings row (SYS_UI §4.2): 52 px tall; the label (Body, Mist; Frost when the row or its
 * control has focus, with the Ember diamond at the left edge) and the control in the value column,
 * which starts at 60 % of the pane width. When the value differs from the default, a "Reset" chip
 * (MenuTertiary) appears at the far right. The description (Small, Faint) is not drawn in the row:
 * the page shows the focused row's description at the bottom of the pane (OnFocused passes it up).
 * Rows enter with the 40 ms stagger (PlayEnter).
 */
class DRAGONFLIGHT_API SDragonSettingRow : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonSettingRow) : _ValueColumn(0.6f) {}
		SLATE_DEFAULT_SLOT(FArguments, Control)
		SLATE_ATTRIBUTE(FText, Label)
		SLATE_ATTRIBUTE(FText, Description)
		SLATE_ATTRIBUTE(bool, IsChanged)
		SLATE_ARGUMENT(float, ValueColumn)
		SLATE_EVENT(FSimpleDelegate, OnReset)
		/** The row (or its control) received focus: the page shows Description. */
		SLATE_EVENT(FSimpleDelegate, OnFocused)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	/** (Round 1) The row's label as shown now (the page drops a section eyebrow that only repeats it). */
	FText GetLabel() const { return Label.Get(); }
	void PlayEnter(int32 Index);
	TSharedPtr<SWidget> GetControl() const { return Control; }
	FText GetDescription() const { return Description.Get(); }
	/** For the page: MenuTertiary on this row. */
	bool TryReset();

	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

private:
	TAttribute<FText> Label, Description;
	TAttribute<bool> IsChanged;
	FSimpleDelegate OnReset, OnFocused;
	TSharedPtr<SWidget> Control;
	FDragonTween FocusT;
	FDragonTween EnterT;
	float EnterDelay = 0.f;
	bool bHadFocus = false;
	float ValueColumn = 0.6f;
	// (P3, private) the label area forwards hover and clicks to the control (hover = focus).
	virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
};
