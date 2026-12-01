#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "UI/Screens/SDragonScreen.h"

class SDragonRule;
class SDragonWordmark;

/**
 * Title, stage A (SYS_UI §3.3): over the live flyover (ADragonTitleCamera), no panels:
 *
 *                         {TITLE}            Display 72 (FDragonUIStyle::GameTitle; the wordmark
 *                ══════════════◆══════════════            PNG Content/UI/Wordmark.png if present)
 *                    a saga of the Brimeyjar  Eyebrow, Mist (FDragonUIStyle::TagLine)
 *
 *                        Press any key        BodyStrong 18, alpha breathe 2.4 s ("Press any button" on pad)
 *
 * The Urnes ribbon beast (Beast.png, Bronze @ 0.35) underlines the wordmark at 70 % of its width.
 * Entrance: wordmark fades up through 3 converging copies (no real blur), the rule ink-draws, the
 * tag line rises, the prompt starts breathing at 1.6 s. Any key, click or pad button: Replace with
 * MainMenu (whose entrance moves the wordmark to the left column over 420 ms while this one's exit
 * slides it the same way, so it reads as one motion). Sky register, NoPause, no pointer.
 */
class DRAGONFLIGHT_API SDragonTitleScreen : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonTitleScreen) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Title; }
	virtual EDragonRegister GetRegister() const override { return EDragonRegister::Sky; }
	virtual EDragonScreenPause GetPausePolicy() const override { return EDragonScreenPause::NoPause; }
	virtual bool WantsPointer() const override { return false; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnAnalogValueChanged(const FGeometry& MyGeometry, const FAnalogInputEvent& InAnalogInputEvent) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	void Proceed();
	/** The exit half of the title -> menu move: the wordmark travels to the menu's corner as it fades. */
	TOptional<FSlateRenderTransform> GetWordmarkTransform() const;
	bool bLeaving = false;
	double LeaveAt = 0.0;
	TSharedPtr<SDragonWordmark> Wordmark;
};

/**
 * The wordmark block shared by the title and the main menu: {TITLE} + rule + tag line, centred or
 * left-aligned, with a 0..1 "Slide" between the two layouts (the title -> menu move).
 */
class DRAGONFLIGHT_API SDragonWordmark : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonWordmark) : _bLeft(false), _Scale(1.f) {}
		SLATE_ARGUMENT(bool, bLeft)
		SLATE_ARGUMENT(float, Scale)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void PlayEnter();
	bool IsEntering() const;

	/**
	 * The block's size at a scale (the title's centred block includes the ribbon beast under the
	 * tag line; the menu's does not). The title and the menu use it to line up the shared move.
	 */
	static FVector2D BlockSize(bool bWithBeast, float InScale);
	/** Where the title screen puts its block (top-left, screen-local) on a screen of ScreenSize. */
	static FVector2D TitleBlockTopLeft(const FVector2D& ScreenSize);
	/** Where the main menu puts its block (top-left, screen-local). */
	static FVector2D MenuBlockTopLeft() { return FVector2D(96.0, 196.0); }
	static constexpr float MenuScale = 0.5f;   // the 128 px title becomes a 64 px corner mark

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	bool bLeft = false;
	float Scale = 1.f;
	FDragonTween EnterT;
	double EnterAt = -1.0;
};
