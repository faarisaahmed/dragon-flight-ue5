#include "UI/DragonBootVeil.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Screens/SDragonLoadingScreen.h"
#include "DragonFlight.h"
#include "MoviePlayer.h"
#include "HAL/PlatformTime.h"
#include "CoreGlobals.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "GameFramework/GameUserSettings.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UObject/UObjectGlobals.h"
#include "Widgets/DeclarativeSyntaxSupport.h"

// The MoviePlayer shows SDragonLoadingScreen on its own Slate thread while the Archipelago map
// loads (the one place the game thread is blocked for seconds). Once the map is in, the in-game
// Boot screen (the same widget on the UI root) carries the look on until the world has settled.
//
// Why the loading screen does NOT wait for a manual stop: FDefaultGameMoviePlayer::WaitForMovieToFinish
// runs on the game thread after the load and spins without ticking the engine. With
// bWaitForManualStop the game thread would wait for a StopMovie that only a ticking game could
// send: a hang. So the movie ends by itself after its minimum time, and StopIfPlaying is only a
// safety net for platforms that keep it up.

namespace
{
	FDelegateHandle GPreLoadHandle;
	bool GShownOnce = false;

	/** Why the veil is off this run (nullptr: on). */
	const TCHAR* WhyOff()
	{
		if (IsRunningCommandlet() || IsRunningDedicatedServer()) return TEXT("commandlet/server");
		if (!UDragonUISubsystem::IsSlateUI()) return TEXT("-LegacyHud");
		const TCHAR* Cmd = FCommandLine::Get();
		// Unattended runs measure frames and pixels; a loading screen would only add noise. The
		// ui_boot gallery shot photographs the in-game twin instead.
		if (FParse::Param(Cmd, TEXT("Bench"))) return TEXT("-Bench");
		if (FParse::Param(Cmd, TEXT("AutoShot"))) return TEXT("-AutoShot");
		if (FParse::Param(Cmd, TEXT("nullrhi"))) return TEXT("-nullrhi");
		if (!IsMoviePlayerEnabled() || !GetMoviePlayer()) return TEXT("no MoviePlayer");
		return nullptr;
	}

	void OnPreLoadMap(const FString& MapName)
	{
		// The game loads one map, once; a second load (an editor PIE restart) gets no veil.
		if (GShownOnce) return;
		IGameMoviePlayer* Movie = GetMoviePlayer();
		if (!Movie || !Movie->IsInitialized()) return;
		GShownOnce = true;

		// The first-run hardware benchmark runs inside StartPlay, under this screen: say so.
		bool bTuning = false;
		if (UGameUserSettings* S = GEngine ? GEngine->GetGameUserSettings() : nullptr)
		{
			bTuning = S->GetOverallScalabilityLevel() < 0 || S->GetLastCPUBenchmarkResult() < 0.f;
		}

		FLoadingScreenAttributes A;
		A.bAutoCompleteWhenLoadingCompletes = false;
		A.MinimumLoadingScreenDisplayTime = 1.5f;
		A.bMoviesAreSkippable = false;
		A.bWaitForManualStop = false;
		A.bAllowEngineTick = false;
		// Built here, on the game thread: the widget copies its fonts, brushes and texts now and
		// touches nothing else once the loading thread owns it.
		A.WidgetLoadingScreen = SNew(SDragonLoadingScreen).bTuning(bTuning).Seed((int32)(FPlatformTime::Cycles() & 0x7fffffff));
		Movie->SetupLoadingScreen(A);
		UE_LOG(LogDragon, Log, TEXT("[UI] boot veil up for %s%s"), *MapName, bTuning ? TEXT(" (tuning)") : TEXT(""));
	}
}

void FDragonBootVeil::Install(UGameInstance* GameInstance)
{
	if (const TCHAR* Why = WhyOff())
	{
		UE_LOG(LogDragon, Log, TEXT("[UI] boot veil off (%s)"), Why);
		return;
	}
	if (GPreLoadHandle.IsValid()) return;
	GPreLoadHandle = FCoreUObjectDelegates::PreLoadMap.AddStatic(&OnPreLoadMap);
}

void FDragonBootVeil::Uninstall()
{
	if (GPreLoadHandle.IsValid())
	{
		FCoreUObjectDelegates::PreLoadMap.Remove(GPreLoadHandle);
		GPreLoadHandle.Reset();
	}
}

void FDragonBootVeil::StopIfPlaying()
{
	if (!IsMoviePlayerEnabled()) return;
	if (IGameMoviePlayer* Movie = GetMoviePlayer())
	{
		if (Movie->IsMovieCurrentlyPlaying())
		{
			Movie->StopMovie();
			UE_LOG(LogDragon, Log, TEXT("[UI] boot veil stopped"));
		}
	}
}

bool FDragonBootVeil::IsMoviePlaying()
{
	if (!IsMoviePlayerEnabled()) return false;
	const IGameMoviePlayer* Movie = GetMoviePlayer();
	return Movie && Movie->IsMovieCurrentlyPlaying();
}
