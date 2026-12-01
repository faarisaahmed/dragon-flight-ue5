#pragma once

#include "CoreMinimal.h"

class UGameInstance;

/**
 * The MoviePlayer boot veil (SYS_UI §3.1). UDragonGameInstance::Init calls Install() after
 * Super::Init (so UDragonUIAssets exists). It binds FCoreUObjectDelegates::PreLoadMap and calls
 * GetMoviePlayer()->SetupLoadingScreen with bAutoCompleteWhenLoadingCompletes = false,
 * MinimumLoadingScreenDisplayTime = 1.5 and an SDragonLoadingScreen (loading-thread safe: it
 * copied its brushes and fonts at construction and touches no UObject afterwards).
 *
 * The movie is stopped by UDragonUISubsystem once FDragonUIFlow says the world is settled; the
 * in-game Boot screen (the same widget, hosted by the root's veil layer) takes over without a
 * visible seam. If the MoviePlayer is not available or not playing (Mac, -RenderOffscreen,
 * -nullrhi, a packaged build without it), nothing breaks: the in-game Boot screen alone is shown.
 *
 * Off under -LegacyHud, -Bench, -AutoShot (unless a ui_boot shot asks), and in commandlets.
 */
struct DRAGONFLIGHT_API FDragonBootVeil
{
	static void Install(UGameInstance* GameInstance);
	static void Uninstall();
	/** Stops the movie when it is up (from the UI subsystem). */
	static void StopIfPlaying();
	static bool IsMoviePlaying();
};
