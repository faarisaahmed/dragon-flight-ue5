#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Input/SEditableText.h"
#include "Styling/SlateTypes.h"

/**
 * A text field styled as a hairline (SYS_UI §11.2): an SEditableText on a BronzeDim underline that
 * turns Bronze while editing, Body type, Faint hint text, max length (24 for save labels). WASD
 * navigation is off while it has focus (FDragonNavConfig checks for SEditableText); Enter commits,
 * Esc reverts and leaves. On a pad, the owner offers Presets instead of typing (no virtual keyboard
 * in v1): MenuSecondary cycles them into the field.
 */
class DRAGONFLIGHT_API SDragonTextField : public SCompoundWidget
{
public:
	DECLARE_DELEGATE_OneParam(FOnCommit, const FText&);

	SLATE_BEGIN_ARGS(SDragonTextField) : _MaxLength(24), _Width(360.f) {}
		SLATE_ATTRIBUTE(FText, Text)
		SLATE_ATTRIBUTE(FText, Hint)
		SLATE_ARGUMENT(int32, MaxLength)
		SLATE_ARGUMENT(float, Width)
		SLATE_ARGUMENT(TArray<FText>, Presets)
		SLATE_EVENT(FOnCommit, OnCommitted)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	FText GetText() const;
	void CyclePreset();

	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override;

private:
	TSharedPtr<SEditableText> Edit;
	FEditableTextStyle EditStyle;
	TArray<FText> Presets;
	int32 PresetIndex = -1;
	int32 MaxLength = 24;
	FOnCommit OnCommitted;
	// (P3, private) Accept enters editing; MenuSecondary cycles presets (pad: no virtual keyboard in v1).
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	void LeaveEditing();
};
