#pragma once

#include "CoreMinimal.h"

/**
 * View-models the story systems write and the HUD reads (SYS_UI §14.4). Plain structs: the UI
 * never calls into story code, it reads these. Text is resolved (FText), positions are METRES
 * on UE axes (multiply by DragonUnits::M for the world).
 */

/** The three-layer objective (SYS_UI §5.4 FUiObjective). */
struct DRAGONFLIGHT_API FDragonObjective
{
	FText Chapter;              // "Chapter 0 · A Test of the Runner" (the eyebrow)
	FText Line;                 // why
	FText Sub;                  // what (or a warmth word, or a hint)
	FText Directions;           // told guidance (no distances)
	bool bHasTarget = false;
	FVector TargetM = FVector::ZeroVector;
	float AreaRadiusM = 0.f;    // > 0: a search circle
	bool bDone = false;
	int32 HintLevel = 0;
	/** Changes whenever anything above does (the tracker animates on change). */
	uint32 Serial = 0;
	bool IsVisible() const { return !Line.IsEmpty(); }
};

/** A toast (SYS_UI §5.10). Duplicates merge with a count. */
struct DRAGONFLIGHT_API FDragonToast
{
	FName Kind;                 // "discovery", "saga", "hint", "freed", ...
	FText Line1;
	FText Line2;
	float Age = 0.f;
	float Duration = 4.f;
	int32 Count = 1;
};

/** What the director is doing (for the HUD and reports). */
enum class EDragonStoryState : uint8
{
	Inactive,     // free flight
	Running,
	Scene,        // a cutscene has the camera
	Complete
};

/** -StoryTrace (and StoryTrace lines from the core runner). */
namespace DragonStoryTrace
{
	/** -StoryTrace on the command line, or the df.StoryTrace console variable set to 1. */
	DRAGONFLIGHT_API bool IsOn();
	/** "[Story] <Line>" at Display level when on; always for bAlways (errors, chapter start/end, autoplay result). */
	DRAGONFLIGHT_API void Log(const FString& Line, bool bAlways = false);
}
