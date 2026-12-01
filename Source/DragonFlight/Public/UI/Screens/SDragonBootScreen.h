#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"

class SDragonLoadingScreen;

/**
 * The in-game Boot screen (EDragonScreen::Boot): SDragonLoadingScreen on the stack while the world
 * settles after StartPlay (FDragonUIFlow::IsWorldSettled: scatter idle, shaders < 50, >= 1.5 s;
 * 30 s timeout logged). When ready it stops the MoviePlayer if one is still up, stages the title
 * world under it, fades out over 700 ms and Replace()s itself with Title. Sky register, no pointer,
 * no pause (the world must keep streaming), ignores input.
 */
class DRAGONFLIGHT_API SDragonBootScreen : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonBootScreen) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Boot; }
	virtual EDragonRegister GetRegister() const override { return EDragonRegister::Sky; }
	virtual EDragonScreenPause GetPausePolicy() const override { return EDragonScreenPause::NoPause; }
	virtual bool WantsPointer() const override { return false; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override { return true; }
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

	/** AutoShot ui_boot: never leave. */
	void Hold(bool bHold) { bHeld = bHold; }

private:
	TSharedPtr<SDragonLoadingScreen> Visual;
	double StartedAt = 0.0;
	double ReadyAt = -1.0;
	bool bHeld = false;
	double StagedAt = -1.0;     // the title world went up under the boot screen
	bool bReplaced = false;
};
