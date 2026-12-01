#include "UI/DragonUINavTest.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISubsystem.h"
#include "UI/SDragonUIRoot.h"
#include "UI/Screens/SDragonScreen.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GenericPlatform/GenericPlatformMisc.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "Input/Events.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "UObject/Class.h"
#include "Widgets/SWidget.h"

// -UiNavTest (IMPL_M1C §9.4): a scripted pad walks every screen the way a player would, through
// Slate's own focus and navigation (synthetic key events into FSlateApplication, so the input
// preprocessor and FDragonNavConfig see exactly what a real pad sends). It never presses A on
// anything that would start a game, load or quit: only on the title, a key-bind row (whose capture
// is then cancelled through the API, so no binding changes) and nothing else.

namespace
{
	namespace ENavPhase
	{
		enum Type : int32
		{
			Open = 0,       // open the screen
			Arrive,         // wait for it to be on top and settled
			Walk,           // feed the pad keys, watching focus
			Leave,          // B until the screen under it is back
			Done
		};
	}

	constexpr double KEY_GAP_S = 0.14;          // between presses: slower than the nav repeat, so every press is a fresh one
	constexpr double STEP_LIMIT_S = 5.0;        // "no step took longer than 5 s"

	double Now() { return FPlatformTime::Seconds(); }

	FString ScreenName(EDragonScreen S)
	{
		const UEnum* E = StaticEnum<EDragonScreen>();
		return E ? E->GetNameStringByValue((int64)S) : FString::FromInt((int32)S);
	}

	FString KeyName(const FKey& K)
	{
		FString N = K.GetFName().ToString();
		N.RemoveFromStart(TEXT("Gamepad_"));
		return N;
	}

	void Repeat(TArray<FKey>& Keys, const FKey& K, int32 N)
	{
		for (int32 I = 0; I < N; ++I) Keys.Add(K);
	}

	/** Down and up through a list, then right and left through a strip: reaches every target of a 1D layout. */
	void Sweep(TArray<FKey>& Keys, int32 N)
	{
		Repeat(Keys, EKeys::Gamepad_DPad_Down, N);
		Repeat(Keys, EKeys::Gamepad_DPad_Up, N);
		Repeat(Keys, EKeys::Gamepad_DPad_Right, FMath::Min(N, 14));
		Repeat(Keys, EKeys::Gamepad_DPad_Left, FMath::Min(N, 14));
	}

	bool IsShownInTree(const TSharedPtr<SWidget>& W)
	{
		for (TSharedPtr<SWidget> P = W; P.IsValid(); P = P->GetParentWidget())
		{
			if (!P->GetVisibility().IsVisible()) return false;
		}
		return true;
	}

	bool IsUnder(const TSharedPtr<SWidget>& W, const TSharedPtr<SWidget>& Root)
	{
		for (TSharedPtr<SWidget> P = W; P.IsValid(); P = P->GetParentWidget())
		{
			if (P == Root) return true;
		}
		return false;
	}
}

/** One screen test of the plan. */
struct FDragonUINavTest::FStep
{
	FString Name;                               // "Hub/Settings", "NewSaga 3"
	TFunction<void(UDragonUISubsystem&)> OpenFn;
	EDragonScreen Expect = EDragonScreen::None; // on top once opened
	EDragonScreen Under = EDragonScreen::None;  // on top once left
	TArray<FKey> Keys;                          // the walk
	bool bModal = false;                        // the modal layer, not the stack
	bool bTitle = false;                        // A leaves (Title -> MainMenu)
	bool bRebind = false;                       // A on a key-bind row, the capture cancelled
	bool bLeaveByApi = false;                   // a screen with no Back (Taken): closed by Pop
	int32 NavSweep = 8;
};

bool FDragonUINavTest::IsRequested()
{
	return FParse::Param(FCommandLine::Get(), TEXT("UiNavTest"));
}

void FDragonUINavTest::Note(const FString& Line)
{
	Lines.Add(Line);
	UE_LOG(LogDragon, Display, TEXT("[UI] nav %s"), *Line);
}

void FDragonUINavTest::Start(UDragonUISubsystem& UI)
{
	FDragonUIFake::SetOn(true);
	FDragonUIFake::SetSagaMode(true);
	FDragonUIFake::SetScene(EUiFakeScene::None);
	UI.SetShotMode(true);       // nothing pauses under the test: the flyover and the timers keep running
	SavedSettings = MakeShared<FDragonUISettings>(FDragonUISettings::Get());
	TestStartedAt = Now();
	Plan.Reset();
	auto Add = [this](const FString& Name, EDragonScreen Expect, EDragonScreen Under, TFunction<void(UDragonUISubsystem&)> OpenWith) -> FStep&
	{
		TSharedPtr<FStep> S = MakeShared<FStep>();
		S->Name = Name;
		S->Expect = Expect;
		S->Under = Under;
		S->OpenFn = MoveTemp(OpenWith);
		Plan.Add(S);
		return *S;
	};
	auto FrontEnd = [](EDragonScreen Screen, FDragonScreenArgs Args)
	{
		Args.bFromFrontEnd = true;
		return [Screen, Args](UDragonUISubsystem& U)
		{
			U.ResetTo(EDragonScreen::MainMenu);
			U.Push(Screen, Args);
		};
	};

	{
		FStep& S = Add(TEXT("Title"), EDragonScreen::Title, EDragonScreen::MainMenu, [](UDragonUISubsystem& U) { U.ResetTo(EDragonScreen::Title); });
		S.bTitle = true;
		S.Keys.Add(EKeys::Gamepad_FaceButton_Bottom);
	}
	Sweep(Add(TEXT("MainMenu"), EDragonScreen::MainMenu, EDragonScreen::Title, [](UDragonUISubsystem& U) { U.ResetTo(EDragonScreen::MainMenu); }).Keys, 10);
	for (int32 Step = 1; Step <= 4; ++Step)
	{
		FDragonScreenArgs A;
		A.Step = Step;
		Sweep(Add(FString::Printf(TEXT("NewSaga %d"), Step), EDragonScreen::NewSaga, EDragonScreen::MainMenu, FrontEnd(EDragonScreen::NewSaga, A)).Keys, 6);
	}
	{
		FDragonScreenArgs A;
		A.Saga = 1;
		FStep& S = Add(TEXT("Slots"), EDragonScreen::Slots, EDragonScreen::MainMenu, FrontEnd(EDragonScreen::Slots, A));
		Sweep(S.Keys, 7);
		// the saga tabs
		Repeat(S.Keys, EKeys::Gamepad_RightShoulder, 3);
		Repeat(S.Keys, EKeys::Gamepad_LeftShoulder, 3);
	}
	{
		FDragonScreenArgs A;
		A.Saga = 1;
		FStep& S = Add(TEXT("Chapters"), EDragonScreen::Chapters, EDragonScreen::MainMenu, FrontEnd(EDragonScreen::Chapters, A));
		Repeat(S.Keys, EKeys::Gamepad_DPad_Right, 13);
		Repeat(S.Keys, EKeys::Gamepad_DPad_Left, 13);
		Repeat(S.Keys, EKeys::Gamepad_RightShoulder, 3);
	}
	Sweep(Add(TEXT("Credits"), EDragonScreen::Credits, EDragonScreen::MainMenu, FrontEnd(EDragonScreen::Credits, FDragonScreenArgs())).Keys, 3);
	{
		// Settings standalone, every category: the category tabs are LB/RB (and LT/RT on the sub-row)
		FStep& S = Add(TEXT("Settings"), EDragonScreen::Settings, EDragonScreen::MainMenu, FrontEnd(EDragonScreen::Settings, FDragonScreenArgs()));
		Sweep(S.Keys, 16);
		for (int32 C = 0; C < (int32)EDragonSettingsCategory::Count; ++C)
		{
			S.Keys.Add(EKeys::Gamepad_RightShoulder);
			Repeat(S.Keys, EKeys::Gamepad_DPad_Down, 4);
		}
		Repeat(S.Keys, EKeys::Gamepad_RightTrigger, 2);
		Repeat(S.Keys, EKeys::Gamepad_LeftTrigger, 2);
	}
	{
		// the hub: its first page swept, then every tab in turn and back
		FStep& S = Add(TEXT("Hub"), EDragonScreen::Hub, EDragonScreen::None, [](UDragonUISubsystem& U) { U.ResetTo(EDragonScreen::None); U.OpenHub(EDragonHubTab::Journey); });
		Sweep(S.Keys, 10);
		Repeat(S.Keys, EKeys::Gamepad_RightShoulder, (int32)EDragonHubTab::Count);
		Repeat(S.Keys, EKeys::Gamepad_LeftShoulder, (int32)EDragonHubTab::Count);
	}
	for (int32 T = 1; T < (int32)EDragonHubTab::Count; ++T)
	{
		const EDragonHubTab Tab = (EDragonHubTab)T;
		const UEnum* E = StaticEnum<EDragonHubTab>();
		const FString TabName = E ? E->GetNameStringByValue(T) : FString::FromInt(T);
		Sweep(Add(TEXT("Hub/") + TabName, EDragonScreen::Hub, EDragonScreen::None, [Tab](UDragonUISubsystem& U) { U.ResetTo(EDragonScreen::None); U.OpenHub(Tab); }).Keys, Tab == EDragonHubTab::Settings ? 16 : 8);
	}
	Sweep(Add(TEXT("Hub/Journey/SkyTime"), EDragonScreen::Hub, EDragonScreen::None, [](UDragonUISubsystem& U)
	{
		FDragonUIFake::SetSagaMode(false);      // Sky & Time lives in Open Skies
		U.ResetTo(EDragonScreen::None);
		U.OpenHub(EDragonHubTab::Journey, FName(TEXT("skytime")));
	}).Keys, 10);
	Sweep(Add(TEXT("Hub/Journey/Dragon"), EDragonScreen::Hub, EDragonScreen::None, [](UDragonUISubsystem& U)
	{
		FDragonUIFake::SetSagaMode(true);
		U.ResetTo(EDragonScreen::None);
		U.OpenHub(EDragonHubTab::Journey, FName(TEXT("dragon")));
	}).Keys, 8);
	{
		FStep& S = Add(TEXT("Hub/Settings/Controls/Rebind"), EDragonScreen::Hub, EDragonScreen::None, [](UDragonUISubsystem& U)
		{
			U.ResetTo(EDragonScreen::None);
			U.OpenHub(EDragonHubTab::Settings, FName(TEXT("controls")));
		});
		S.bRebind = true;
		// the whole Controls page (the table is long; Left/Right would step row values, not move),
		// then B steps out to the categories (SDragonSettingsPage: Back leaves the rows first) and
		// the walk goes along them
		Repeat(S.Keys, EKeys::Gamepad_DPad_Down, 60);
		Repeat(S.Keys, EKeys::Gamepad_DPad_Up, 60);
		S.Keys.Add(EKeys::Gamepad_FaceButton_Right);
		Repeat(S.Keys, EKeys::Gamepad_DPad_Down, 7);
		Repeat(S.Keys, EKeys::Gamepad_DPad_Up, 7);
	}
	{
		FStep& S = Add(TEXT("Modal"), EDragonScreen::Hub, EDragonScreen::Hub, [](UDragonUISubsystem& U)
		{
			U.ResetTo(EDragonScreen::None);
			U.OpenHub(EDragonHubTab::Journey);
			FDragonModalSpec M;
			M.Id = FName(TEXT("navtest"));
			M.Title = FDragonStrings::Get(FName(TEXT("ui.modal.quit_title.title")));
			FDragonModalOption Stay, Go;
			Stay.Label = FDragonStrings::Get(FName(TEXT("ui.modal.stay")));
			Stay.bDefault = true;
			Go.Label = FDragonStrings::Get(FName(TEXT("ui.modal.quit_title.confirm")));
			Go.bHoldToConfirm = true;
			M.Options.Add(Stay);
			M.Options.Add(Go);
			M.OnChoice = [](int32 Choice, bool) { UE_LOG(LogDragon, Display, TEXT("[UI] nav modal closed with %d (nothing happens)"), Choice); };
			U.ShowModal(M);
		});
		S.bModal = true;
		Repeat(S.Keys, EKeys::Gamepad_DPad_Right, 2);
		Repeat(S.Keys, EKeys::Gamepad_DPad_Left, 2);
		Repeat(S.Keys, EKeys::Gamepad_DPad_Down, 2);
	}
	{
		FStep& S = Add(TEXT("Taken"), EDragonScreen::Taken, EDragonScreen::None, [](UDragonUISubsystem& U) { U.ResetTo(EDragonScreen::None); U.Push(EDragonScreen::Taken); });
		S.bLeaveByApi = true;       // capture has no Back (SDragonTakenCard::HandleBack)
		Sweep(S.Keys, 4);
	}

	if (!FDragonUIFlow::IsTitleWorldStaged() && UI.GetWorld())
	{
		FDragonUIFlow::StageTitleWorld(UI.GetWorld());
		bStagedTitle = true;
	}
	Note(FString::Printf(TEXT("start: %d screens"), Plan.Num()));
	ScreenIndex = -1;
	BeginScreen(UI);
}

void FDragonUINavTest::BeginScreen(UDragonUISubsystem& UI)
{
	++ScreenIndex;
	if (!Plan.IsValidIndex(ScreenIndex))
	{
		Finish();
		if (bStagedTitle && UI.GetWorld()) FDragonUIFlow::LeaveTitleWorld(UI.GetWorld());
		// back out to the title, as a player would end up (and leave the game in a sane state when -UiNavTestStay)
		UI.ResetTo(EDragonScreen::Title);
		UI.SetShotMode(false);
		if (!FParse::Param(FCommandLine::Get(), TEXT("UiNavTestStay")))
		{
			UE_LOG(LogDragon, Display, TEXT("[UI] nav test done; quitting (-UiNavTestStay keeps the game open)"));
			FPlatformMisc::RequestExit(false, TEXT("UiNavTest"));
		}
		return;
	}
	Phase = ENavPhase::Open;
	KeyIndex = 0;
	BackPresses = 0;
	NextAt = Now();
	StepStarted = Now();
	ScreenStarted = Now();
	ScreenFail.Reset();
	Visited.Reset();
	Targets.Reset();
	SeenAtWalkEnd = 0;
	PendingUp = FKey();
	bCaptureSeen = false;
}

void FDragonUINavTest::SendPad(const FKey& Key)
{
	if (!FSlateApplication::IsInitialized()) return;
	// User 0, not a repeat: each press is a fresh one, as a thumb on a d-pad gives
	FSlateApplication::Get().ProcessKeyDownEvent(FKeyEvent(Key, FModifierKeysState(), (uint32)0, false, 0, 0));
	PendingUp = Key;
}

bool FDragonUINavTest::CheckFocus(UDragonUISubsystem& UI, FString& OutWhy) const
{
	if (!FSlateApplication::IsInitialized()) return true;
	const TSharedPtr<SWidget> F = FSlateApplication::Get().GetUserFocusedWidget(0);
	if (!F.IsValid())
	{
		OutWhy = TEXT("focus null");
		return false;
	}
	if (!IsShownInTree(F))
	{
		OutWhy = FString::Printf(TEXT("focus on a hidden %s"), *F->GetTypeAsString());
		return false;
	}
	const TSharedPtr<SDragonUIRoot> Root = UI.GetRoot();
	if (Root.IsValid() && !IsUnder(F, Root))
	{
		OutWhy = FString::Printf(TEXT("focus outside the UI (%s)"), *F->GetTypeAsString());
		return false;
	}
	return true;
}

void FDragonUINavTest::TrackFocus(UDragonUISubsystem& UI)
{
	if (!FSlateApplication::IsInitialized()) return;
	if (const TSharedPtr<SWidget> F = FSlateApplication::Get().GetUserFocusedWidget(0))
	{
		// a target counts as visited when it, or anything inside it, has focus
		for (TSharedPtr<SWidget> P = F; P.IsValid(); P = P->GetParentWidget()) Visited.Add(P.Get());
	}
}

void FDragonUINavTest::EndScreen(UDragonUISubsystem& UI, bool bPass, const FString& Detail)
{
	const FStep& S = *Plan[ScreenIndex];
	if (bPass)
	{
		++Passes;
		Note(FString::Printf(TEXT("PASS %s%s%s"), *S.Name, Detail.IsEmpty() ? TEXT("") : TEXT(" "), *Detail));
	}
	else
	{
		++Failures;
		Note(FString::Printf(TEXT("FAIL %s: %s"), *S.Name, *Detail));
	}
	if (FDragonActions::Get().IsCapturing()) FDragonActions::Get().CancelCapture();
	if (UI.IsModalOpen()) UI.CloseModal(-1);
	BeginScreen(UI);
}

void FDragonUINavTest::Tick(UDragonUISubsystem& UI, float RealDt)
{
	if (bDone || !Plan.IsValidIndex(ScreenIndex)) return;
	const FStep& S = *Plan[ScreenIndex];
	const double T = Now();
	// a key's release goes out on the tick after its press, as a real pad's would
	if (PendingUp.IsValid() && FSlateApplication::IsInitialized())
	{
		FSlateApplication::Get().ProcessKeyUpEvent(FKeyEvent(PendingUp, FModifierKeysState(), (uint32)0, false, 0, 0));
		PendingUp = FKey();
	}
	if (T - StepStarted > STEP_LIMIT_S && Phase != ENavPhase::Walk)
	{
		EndScreen(UI, false, FString::Printf(TEXT("stuck for %.0f s in step %d (top %s)"), STEP_LIMIT_S, Phase, *ScreenName(UI.GetTop())));
		return;
	}

	switch (Phase)
	{
	case ENavPhase::Open:
		S.OpenFn(UI);
		Phase = ENavPhase::Arrive;
		StepStarted = T;
		return;

	case ENavPhase::Arrive:
	{
		const bool bThere = S.bModal ? UI.IsModalOpen() : UI.GetTop() == S.Expect;
		if (!bThere || !UI.IsSettled() || !UI.WasRootPaintedRecently()) return;
		if (T - StepStarted < 0.5) return;      // past the title's 0.4 s grace and the enter animation
		// a modal's own buttons are not the screen's targets: only the focus rules apply to it
		const TSharedPtr<SDragonScreen> TopForTargets = S.bModal ? nullptr : UI.GetTopWidget();
		if (const TSharedPtr<SDragonScreen> Top = TopForTargets)
		{
			TArray<TSharedRef<SWidget>> List;
			Top->GetNavTargets(List);
			for (const TSharedRef<SWidget>& W : List) Targets.Add(W);
		}
		if (S.bRebind && FSlateApplication::IsInitialized())
		{
			// focus the first key-bind row and press A: the row listens, then the capture is cancelled
			// through the API (a pad press now would rebind the action and save it)
			if (const TSharedPtr<SDragonScreen> Top = UI.GetTopWidget())
			{
				TArray<TSharedRef<SWidget>> Stack;
				Stack.Add(Top.ToSharedRef());
				TSharedPtr<SWidget> Row;
				while (Stack.Num() && !Row.IsValid())
				{
					const TSharedRef<SWidget> W = Stack.Pop();
					if (W->GetType() == FName(TEXT("SDragonKeyBindRow"))) { Row = W; break; }
					if (FChildren* Kids = W->GetChildren())
					{
						for (int32 I = Kids->Num() - 1; I >= 0; --I) Stack.Add(Kids->GetChildAt(I));
					}
				}
				// The row is a container: its key cells take focus. Press A on the first one.
				if (Row.IsValid() && !Row->SupportsKeyboardFocus())
				{
					TArray<TSharedRef<SWidget>> Cells;
					Cells.Add(Row.ToSharedRef());
					TSharedPtr<SWidget> Cell;
					while (Cells.Num() && !Cell.IsValid())
					{
						const TSharedRef<SWidget> W = Cells[0];
						Cells.RemoveAt(0);
						if (W != Row.ToSharedRef() && W->SupportsKeyboardFocus()) { Cell = W; break; }
						if (FChildren* Kids = W->GetChildren())
						{
							for (int32 I = 0; I < Kids->Num(); ++I) Cells.Add(Kids->GetChildAt(I));
						}
					}
					if (Cell.IsValid()) Row = Cell;
				}
				if (Row.IsValid())
				{
					FSlateApplication::Get().SetUserFocus(0, Row, EFocusCause::Navigation);
					SendPad(EKeys::Gamepad_FaceButton_Bottom);
				}
				else ScreenFail = TEXT("no key-bind row on Controls");
			}
		}
		TrackFocus(UI);
		Phase = ENavPhase::Walk;
		StepStarted = T;
		NextAt = T + KEY_GAP_S;
		return;
	}

	case ENavPhase::Walk:
	{
		if (S.bRebind && !bCaptureSeen)
		{
			// No other key may go out while a capture could start: it would become the new binding.
			if (FDragonActions::Get().IsCapturing())
			{
				bCaptureSeen = true;
				FDragonActions::Get().CancelCapture();
			}
			else if (T - StepStarted < 1.0)
			{
				return;
			}
			else
			{
				bCaptureSeen = true;
				if (ScreenFail.IsEmpty()) ScreenFail = TEXT("A on a key-bind row did not start a capture");
			}
		}
		FString Why;
		if (ScreenFail.IsEmpty() && !S.bTitle && !CheckFocus(UI, Why))
		{
			ScreenFail = KeyIndex > 0 ? FString::Printf(TEXT("%s after %s x%d"), *Why, *KeyName(S.Keys[KeyIndex - 1]), KeyIndex) : Why;
		}
		TrackFocus(UI);
		if (T < NextAt) return;
		if (KeyIndex < S.Keys.Num())
		{
			SendPad(S.Keys[KeyIndex++]);
			NextAt = T + KEY_GAP_S;
			StepStarted = T;
			return;
		}
		if (S.bTitle)
		{
			// A on stage A is "press any key": the main menu replaces the title
			if (UI.GetTop() == S.Under) { EndScreen(UI, ScreenFail.IsEmpty(), ScreenFail.IsEmpty() ? TEXT("-> MainMenu") : ScreenFail); return; }
			if (T - StepStarted > 3.0) EndScreen(UI, false, TEXT("A did not leave the title"));
			return;
		}
		// Count now: leaving can rebuild what was walked (New Saga's B steps back a step and makes
		// that step's options afresh), and a target that no longer exists cannot be counted later.
		SeenAtWalkEnd = 0;
		for (const TSharedPtr<SWidget>& W : Targets)
		{
			if (W.IsValid() && Visited.Contains(W.Get())) ++SeenAtWalkEnd;
		}
		Phase = ENavPhase::Leave;
		StepStarted = T;
		NextAt = T;
		return;
	}

	case ENavPhase::Leave:
	{
		const bool bLeft = S.bModal ? !UI.IsModalOpen() && UI.GetTop() == S.Under : UI.GetTop() == S.Under;
		if (bLeft)
		{
			const int32 Seen = SeenAtWalkEnd;
			const FString Count = FString::Printf(TEXT("visited=%d/%d"), Seen, Targets.Num());
			if (!ScreenFail.IsEmpty()) EndScreen(UI, false, ScreenFail + TEXT(" (") + Count + TEXT(")"));
			else if (Seen < Targets.Num()) EndScreen(UI, false, Count + TEXT(": a target was never reached by the pad"));
			else EndScreen(UI, true, Count);
			return;
		}
		if (T < NextAt) return;
		if (S.bLeaveByApi)
		{
			UI.Pop();
			NextAt = T + 0.6;
			return;
		}
		if (BackPresses >= 6)
		{
			EndScreen(UI, false, FString::Printf(TEXT("B x6 did not return to %s (top %s)"), *ScreenName(S.Under), *ScreenName(UI.GetTop())));
			return;
		}
		++BackPresses;
		SendPad(EKeys::Gamepad_FaceButton_Right);
		// a sub-page closes before the screen does; wait out the exit animation between presses
		NextAt = T + 0.6;
		return;
	}

	default:
		return;
	}
}

void FDragonUINavTest::Finish()
{
	if (bDone) return;
	bDone = true;
	const int32 Total = Passes + Failures;
	Note(FString::Printf(TEXT("UiNav: %s %d/%d (%.0f s)"), Failures == 0 ? TEXT("PASS") : TEXT("FAIL"), Passes, Total, Now() - TestStartedAt));
	const FString Path = FPaths::ProjectSavedDir() / TEXT("UiNav.txt");
	if (!FFileHelper::SaveStringToFile(FString::Join(Lines, TEXT("\n")) + TEXT("\n"), *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] nav: could not write %s"), *Path);
	}
	if (SavedSettings.IsValid())
	{
		const FDragonUISettings Before = *SavedSettings;
		FDragonUISettings::Edit(EDragonSettingsGroup::All, [&Before](FDragonUISettings& S) { S = Before; });
		SavedSettings.Reset();
	}
	FDragonUIFake::SetSagaMode(true);
}
