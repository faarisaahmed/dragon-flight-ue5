#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"

/**
 * Credits (SYS_UI §3.8): a vertical scroll at 40 px/s over the flyover (front end) or Night (after
 * the final chapter), sections separated by the knotted rule; headings in H3 Bronze, lines in Body
 * Frost / Small Mist. Hold Accept for 4x speed, Back exits, the wheel or D-pad scrubs. Starts with
 * the wordmark, ends with the knot and "Thank you for flying." then stops.
 *
 * Content: FDragonUIData::Credits (Content/UI/Credits.json), which must list Fulonimation Studios
 * (dragon model and rig: moved here from Settings), Poly Haven (CC0), the fonts (Marcellus SC,
 * Barlow, EB Garamond, Noto Sans Runic, all SIL OFL 1.1, with their authors) and Unreal Engine.
 * Painted (one leaf) for a steady scroll: no layout per frame.
 */
class DRAGONFLIGHT_API SDragonCredits : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonCredits) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Credits; }
	virtual EDragonRegister GetRegister() const override { return EDragonRegister::Sky; }
	// Inherit: over the title the flyover keeps flying; opened from the hub (Settings > Data) the world stays paused.
	virtual EDragonScreenPause GetPausePolicy() const override { return EDragonScreenPause::Inherit; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

	/** AutoShot: a fixed scroll position. */
	void SetScroll(float Y) { Scroll = Y; bFrozen = true; }

private:
	TArray<FUiCreditSection> Sections;
	float Scroll = 0.f;
	float ContentH = 0.f;
	bool bFast = false;
	bool bFrozen = false;

	// Implementation (P5): the roll laid out once (again when the text scale changes), painted by offset.
	enum class ELine : uint8 { Title, Tag, Rule, Heading, Name, End, Thanks };
	struct FLine
	{
		float Y = 0.f;
		ELine Kind = ELine::Name;
		FString Text;
		FString Sub;
	};
	void Layout(float InViewH);
	float MaxScroll() const;
	TArray<FLine> Lines;
	uint32 LayoutSerial = 0;
	float ViewH = 0.f;
	float ThanksY = 0.f;
};
