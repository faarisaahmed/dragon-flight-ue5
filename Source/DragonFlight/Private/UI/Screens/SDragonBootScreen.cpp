#include "UI/Screens/SDragonBootScreen.h"
#include "UI/Screens/SDragonLoadingScreen.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISound.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonBootVeil.h"
#include "DragonFlight.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/GameViewportClient.h"
#include "Kismet/GameplayStatics.h"
#include "HAL/PlatformTime.h"

// The MoviePlayer veil's in-game twin. The map is loaded but the world is not ready to be looked
// at yet (scatter generating, shaders compiling): this screen holds the same picture until it is,
// so the hand-over from the loading thread to the game shows no seam.

namespace
{
	constexpr double TimeoutS = 30.0;
	constexpr float FadeOutS = 0.7f;

	UWorld* BootWorld(const UDragonUISubsystem* UI)
	{
		if (UI)
		{
			if (UWorld* W = UI->GetWorld()) return W;
		}
		return (GEngine && GEngine->GameViewport) ? GEngine->GameViewport->GetWorld() : nullptr;
	}
}

void SDragonBootScreen::Construct(const FArguments& InArgs)
{
	SetScreenContent(SAssignNew(Visual, SDragonLoadingScreen).bTuning(false).Seed((int32)(FPlatformTime::Cycles() & 0x7fff)));
}

TSharedPtr<SWidget> SDragonBootScreen::GetInitialFocus() const
{
	// Nothing to choose: the screen itself takes focus so stray keys land here and do nothing.
	return ConstCastSharedRef<SDragonBootScreen>(SharedThis(this));
}

void SDragonBootScreen::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	if (bFirst) StartedAt = DragonUINow();
}

void SDragonBootScreen::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SDragonScreen::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (bHeld || bReplaced) return;
	const double Now = DragonUINow();
	UDragonUISubsystem* UI = GetUI();
	UWorld* World = BootWorld(UI);

	if (StagedAt < 0.0)
	{
		// The title world goes up first, under this screen, so the scatter and shaders the
		// flyover needs are what we wait for; staging after the wait would pop them in on camera.
		const bool bPawn = World && UGameplayStatics::GetPlayerPawn(World, 0);
		if (bPawn || Now - StartedAt > TimeoutS)
		{
			if (bPawn) FDragonUIFlow::StageTitleWorld(World);
			else UE_LOG(LogDragon, Warning, TEXT("[UI] boot: no dragon after %.0f s; showing the title without a flyover"), TimeoutS);
			StagedAt = Now;
			// The first menu sound must not hitch: render every preset while nobody is listening.
			DragonUISfx::Warm();
		}
		return;
	}

	if (ReadyAt < 0.0)
	{
		const bool bSettled = FDragonUIFlow::IsWorldSettled(World, StagedAt, 1.5f);
		const bool bTimeout = Now - StartedAt > TimeoutS;
		if (!bSettled && !bTimeout) return;
		if (!bSettled) UE_LOG(LogDragon, Warning, TEXT("[UI] boot: world not settled after %.0f s; continuing"), TimeoutS);
		ReadyAt = Now;
		FDragonBootVeil::StopIfPlaying();
		UE_LOG(LogDragon, Log, TEXT("[UI] boot ready in %.1f s"), Now - StartedAt);
	}

	const float T = (float)((Now - ReadyAt) / FadeOutS);
	if (Visual.IsValid()) Visual->SetFade(1.f - DragonEase::InOutSine(T));
	if (T >= 1.f)
	{
		bReplaced = true;
		if (UI) UI->Replace(EDragonScreen::Title);
	}
}
