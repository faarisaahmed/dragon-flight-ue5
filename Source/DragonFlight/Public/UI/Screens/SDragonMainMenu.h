#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"

class SDragonMenuItem;
class SDragonWordmark;
class SVerticalBox;

/**
 * Title stage B, the main menu (SYS_UI §3.3):
 *
 *   {TITLE}                                   (wordmark left, scale 0.6, x 96)
 *   ════════◆════════
 *
 *   ◆ CONTINUE                                 items: MenuItem type, row 52, x 96, first at y 380
 *     Chapter III · Straight Lines · Varðey    Continue's meta only while focused
 *     Day 6 · 7 h 12 m played · saved 2 h ago
 *     NEW SAGA / LOAD / CHAPTERS / OPEN SKIES / SETTINGS / CREDITS / QUIT
 *
 *   build 64aabd5                              [A] Select   [B] Back  (action bar)
 *
 * The left 46 % has a horizontal scrim (black 0.78 -> 0 at 46 %) so the flyover stays clear on the
 * right. Items stagger in at 40 ms. Continue and Load are absent with no saves (New Saga is then
 * focused first); Chapters is absent until a chapter is reached. Back returns to stage A.
 * Attract mode: after 90 s idle the menu fades out (900 ms) and only the flyover plays; any input
 * brings it back (not in shot mode).
 *
 * Actions: Continue -> FDragonUIFlow::Continue; New Saga -> push NewSaga; Load -> push Slots;
 * Chapters -> push Chapters; Open Skies -> FDragonUIFlow::OpenSkies; Settings -> push Settings;
 * Credits -> push Credits; Quit -> a modal (Quit / Stay), then FDragonUIFlow::QuitToDesktop.
 */
class DRAGONFLIGHT_API SDragonMainMenu : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonMainMenu) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::MainMenu; }
	virtual EDragonRegister GetRegister() const override { return EDragonRegister::Hall; }
	virtual EDragonScreenPause GetPausePolicy() const override { return EDragonScreenPause::NoPause; }
	virtual bool WantsBlur() const override { return false; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void OnUncovered() override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual FReply OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnPreviewMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	void Rebuild();
	void NoteInput();

	TSharedPtr<SVerticalBox> List;
	TArray<TSharedPtr<SDragonMenuItem>> Items;
	FUiSagaSummary Latest;
	double LastInputAt = 0.0;
	FDragonFade Attract;                // 1 = menu visible, 0 = attract (flyover only)

	// Implementation (P5).
	void AskQuit();
	void ActivateFocused();
	bool IsAttracting() const { return Attract.Value < 0.999f; }
	TOptional<FSlateRenderTransform> GetWordmarkTransform() const;
	FLinearColor GetMenuTint() const { return FLinearColor(1.f, 1.f, 1.f, Attract.Value); }
	TSharedPtr<SDragonWordmark> Wordmark;
	double SlideStart = -1.0;
	FString Signature;                  // which items exist: rebuild only when it changes
	FVector2D LastCursor = FVector2D::ZeroVector;
	bool bAttractTarget = true;
};
