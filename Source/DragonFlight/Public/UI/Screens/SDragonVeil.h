#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUITypes.h"

class AActor;
class UWorld;

/**
 * The in-game veil (SYS_UI §3.2), hosted on the root's veil layer (Z 90), never on the stack:
 *
 *   1. fade to Night over 450 ms (the pawn frozen: CustomTimeDilation 0, restored after);
 *   2. run Job.Work (teleport, apply a save, start a chapter, stage the title) once fully dark;
 *   3. wait: FDragonUIFlow::IsWorldSettled (scatter idle, shaders < 50) for at least MinSeconds and
 *      at most MaxSeconds (the timeout logs "[UI] veil timeout" and continues);
 *   4. show the heading (Banner 54, the region's display name unless Job.Heading is set), the
 *      gloss under it (ProseItalic 22) and a proverb low (ProseItalic 20, Faint), with the rule
 *      ink-drawing between them;
 *   5. open Job.After on the stack underneath, then fade out over 700 ms, call Job.OnDone and
 *      UDragonUISubsystem::OnVeilFinished.
 *
 * Hold(true) freezes it at step 4 (AutoShot ui_veil). Input is swallowed while it is up.
 */
class DRAGONFLIGHT_API SDragonVeil : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonVeil) {}
		SLATE_ARGUMENT(FDragonVeilJob, Job)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void Hold(bool bHold) { bHeld = bHold; }
	/** AutoShot: drop at once without opening Job.After (a held gallery veil must not cover the next shot); the dragon is let go. */
	void Abort() { bHeld = false; ReleasePawn(); Phase = EPhase::Done; }
	bool IsFinished() const { return Phase == EPhase::Done; }

	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override { return FReply::Handled(); }
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override { return FReply::Handled(); }
	virtual bool SupportsKeyboardFocus() const override { return true; }

private:
	enum class EPhase : uint8 { FadeIn, Work, Wait, Card, FadeOut, Done };
	void Enter(EPhase Next);

	FDragonVeilJob Job;
	EPhase Phase = EPhase::FadeIn;
	double PhaseAt = 0.0;
	double WaitFrom = 0.0;
	float Dark = 0.f;
	FText Heading, Gloss, Proverb;
	bool bHeld = false;
	float SavedDilation = 1.f;

	// Implementation state (P5).
	void Begin();
	void RunWork();
	void FindHeading(UWorld* World);
	void OpenAfter();
	void ReleasePawn();
	UWorld* GetGameWorld() const;
	bool bBegun = false;
	bool bWorkOpenedScreen = false;     // Work put a screen up itself (a failed load): keep it
	TWeakObjectPtr<AActor> FrozenPawn;
	TArray<FString> ProverbLines;
	int32 Seed = 0;
};
