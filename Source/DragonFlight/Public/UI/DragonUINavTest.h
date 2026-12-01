#pragma once

#include "CoreMinimal.h"
#include "InputCoreTypes.h"
#include "UI/DragonUITypes.h"

struct FDragonUISettings;

class UDragonUISubsystem;
class SWidget;

/**
 * -UiNavTest (ROADMAP M1C acceptance; SYS_UI §14.5): scripted pad input that visits every screen
 * and every focusable widget, then backs out to the title.
 *
 * For each screen of the plan (Title, MainMenu, NewSaga 1-4, Slots, Chapters, Credits, Settings
 * standalone with every category, Hub with every tab, Journey ▸ Sky & Time, Journey ▸ Dragon,
 * Settings ▸ Controls ▸ rebind capture (cancelled), a modal, Taken): open it, wait until settled,
 * then feed synthetic pad events through FSlateApplication (D-pad down/right repeatedly, LB/RB for
 * tabs, A on a harmless item where the plan says so, B to leave) and assert:
 *   - the screen became the top of the stack, and leaving it restored the screen under it;
 *   - focus is never null and never on a hidden or collapsed widget while a screen is up;
 *   - every widget in SDragonScreen::GetNavTargets was focused at least once;
 *   - no step took longer than 5 s (a stuck focus).
 * Writes Saved/UiNav.txt: one line per screen "PASS Hub/Settings visited=14/14" or
 * "FAIL Slots: focus null after DPadDown x3", a final "UiNav: PASS 23/23" line, and logs the same
 * lines as "[UI] nav ...". Runs under -UiFake data. Quits the game when done unless -UiNavTestStay.
 */
class DRAGONFLIGHT_API FDragonUINavTest
{
public:
	static bool IsRequested();

	void Start(UDragonUISubsystem& UI);
	void Tick(UDragonUISubsystem& UI, float RealDt);
	bool IsDone() const { return bDone; }
	bool Passed() const { return bDone && Failures == 0; }

private:
	struct FStep;
	void BeginScreen(UDragonUISubsystem& UI);
	void SendPad(const FKey& Key);
	bool CheckFocus(UDragonUISubsystem& UI, FString& OutWhy) const;
	void Finish();

	TArray<FString> Lines;
	int32 ScreenIndex = -1;
	int32 StepIndex = 0;
	double StepStarted = 0.0;
	double ScreenStarted = 0.0;
	int32 Failures = 0;
	int32 Passes = 0;
	bool bDone = false;
	TSet<const SWidget*> Visited;

	// --- implementation state (DragonUINavTest.cpp) ----------------------------------------------
	/** One entry per screen test; FStep is defined in the .cpp (TSharedPtr destroys it there). */
	TArray<TSharedPtr<FStep>> Plan;
	void EndScreen(UDragonUISubsystem& UI, bool bPass, const FString& Detail);
	void Note(const FString& Line);
	void TrackFocus(UDragonUISubsystem& UI);
	int32 Phase = 0;
	int32 KeyIndex = 0;
	int32 BackPresses = 0;
	double NextAt = 0.0;
	double TestStartedAt = 0.0;
	FKey PendingUp;
	FString ScreenFail;
	/** Held strongly for the screen's walk: a page rebuilt by the walk itself (a Settings category, a
	 *  New Saga step) must still count the targets that were reached before it was rebuilt. */
	TArray<TSharedPtr<SWidget>> Targets;
	int32 SeenAtWalkEnd = 0;            // targets visited, counted when the walk ends
	/** The player's settings before the walk: Left/Right on a row steps its value (and saves it), so
	 *  Finish puts every setting back as it was. */
	TSharedPtr<FDragonUISettings> SavedSettings;
	bool bStagedTitle = false;
	bool bCaptureSeen = false;
};
