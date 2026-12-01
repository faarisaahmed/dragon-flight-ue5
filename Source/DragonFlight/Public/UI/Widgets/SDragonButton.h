#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

enum class EDragonAction : uint8;

enum class EDragonButtonStyle : uint8
{
	/** Hall button in the menu-item language: Marcellus caps, no fill; focus = Ember diamond + bronze underline ink-draw; hold fills an Ember hairline (modal options, Begin). */
	Primary,
	/** Text-only (action bar items, links). */
	Ghost,
	/** Small rounded chip (the settings "Reset" chip, the slot "Rename"). */
	Chip,
	/** Destructive: Madder accent; with HoldSeconds > 0 an Ember ring fills while held. */
	Danger,
	/**
	 * (Round 2) A settings action row's control, as quiet as the values around it: BodyStrong label,
	 * an optional Mist numeral (ValueText) and a › chevron in the choices' arrow column, flush right
	 * ("Adjust  0.0 EV ›", "Open ›"). Marcellus caps there were the loudest words on the page.
	 */
	Value
};

/**
 * The kit's button (SYS_UI §11.1 modal options, action bar, chips). Painted (a leaf widget), so
 * every state is exact: idle (Mist text, faint frame), focused (Frost text, bronze frame, the ember
 * diamond on the left edge, 120 ms tint), pressed (200 ms darken), disabled (Faint, refuses with
 * Deny), hold-to-confirm (HoldSeconds > 0: Accept/click must be held; a ring fills; releasing early
 * cancels with no action; Reduce Motion keeps the ring, it is information).
 *
 * Optional Glyph: an action whose current-device glyph is drawn before the label ("[A] Load").
 */
class DRAGONFLIGHT_API SDragonButton : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonButton)
		: _Style(EDragonButtonStyle::Primary)
		, _HoldSeconds(0.f)
		, _MinWidth(0.f)
		, _Height(44.f)
		, _bHasGlyph(false)
	{}
		SLATE_ATTRIBUTE(FText, Text)
		SLATE_ARGUMENT(EDragonButtonStyle, Style)
		SLATE_ARGUMENT(float, HoldSeconds)
		SLATE_ARGUMENT(float, MinWidth)
		SLATE_ARGUMENT(float, Height)
		SLATE_ARGUMENT(bool, bHasGlyph)
		SLATE_ARGUMENT(EDragonAction, Glyph)
		SLATE_ATTRIBUTE(FText, DisabledReason)
		/** Value style only: the current value after the label, in a Mist numeral. */
		SLATE_ATTRIBUTE(FText, ValueText)
		SLATE_EVENT(FSimpleDelegate, OnClicked)
		SLATE_EVENT(FSimpleDelegate, OnFocused)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void SetText(const TAttribute<FText>& InText) { Text = InText; Invalidate(EInvalidateWidgetReason::Layout); }
	/** For -UiNavTest and modals: activate as if clicked (respects disabled; ignores hold). */
	void Activate();

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseLeave(const FPointerEvent& MouseEvent) override;
	virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override;
	virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

private:
	void BeginPress();
	void EndPress(bool bCommit);

	TAttribute<FText> Text;
	TAttribute<FText> DisabledReason;
	TAttribute<FText> ValueText;
	EDragonButtonStyle Style = EDragonButtonStyle::Primary;
	float HoldSeconds = 0.f;
	float MinWidth = 0.f;
	float Height = 44.f;
	bool bHasGlyph = false;
	EDragonAction Glyph;
	FSimpleDelegate OnClicked;
	FSimpleDelegate OnFocused;
	FDragonTween FocusT;
	bool bPressed = false;
	double PressStart = -1.0;
	bool bHovered = false;
};
