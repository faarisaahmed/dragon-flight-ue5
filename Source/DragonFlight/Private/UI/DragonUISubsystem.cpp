#include "UI/DragonUISubsystem.h"
#include "DragonFlight.h"
#include "DragonGameMode.h"
#include "DragonIds.h"
#include "DragonSceneDirector.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUINavTest.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/SDragonUIRoot.h"
#include "UI/Hud/DragonHudMinimap.h"
#include "UI/Hud/DragonHudModel.h"
#include "UI/Hud/SDragonHudLayer.h"
#include "UI/Screens/SDragonNewSaga.h"
#include "UI/Screens/SDragonScreen.h"
#include "UI/Screens/SDragonVeil.h"
#include "UI/Screens/SDragonHub.h"
#include "UI/Screens/SDragonModal.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "Framework/Application/NavigationConfig.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformTime.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Stats/Stats.h"
#include "UObject/Class.h"
#include "Widgets/DeclarativeSyntaxSupport.h"

// The interface's owner (IMPL_M1C §3): the screen stack, pause and input-mode rules, the per-frame
// HUD view-model, the focus guard and the dev console. Everything that changes the stack goes
// through ApplyTopState, so pause, input mode, focus and the controller's legacy mirrors can never
// disagree with what is on screen.

namespace
{
	TAutoConsoleVariable<int32> CVarUiLegacy(
		TEXT("df.ui.Legacy"), 0,
		TEXT("1 = the old canvas HUD and menus instead of the Slate interface (read once at start-up, like -LegacyHud)."));

#if !UE_BUILD_SHIPPING
	TAutoConsoleVariable<int32> CVarCanvasOverlay(
		TEXT("df.ui.CanvasOverlay"), 0,
		TEXT("1 = draw the old canvas story line over the Slate HUD (the canvas flight display was deleted in M2; ADragonHUD reads it)."));
#endif

	bool IsTracing()
	{
		static const bool bTrace = FParse::Param(FCommandLine::Get(), TEXT("UiTrace"));
		return bTrace;
	}

	/** -UiTrace: one timestamped line in Saved/UiTrace.txt (the cursor and focus tests read it). */
	void TraceLine(const FString& Line)
	{
		if (!IsTracing()) return;
		const FString L = FString::Printf(TEXT("%.3f [UI] %s\n"), FPlatformTime::Seconds(), *Line);
		FFileHelper::SaveStringToFile(L, *(FPaths::ProjectSavedDir() / TEXT("UiTrace.txt")), FFileHelper::EEncodingOptions::AutoDetect, &IFileManager::Get(), FILEWRITE_Append);
	}

	const TCHAR* ScreenName(EDragonScreen S)
	{
		static const TCHAR* const Names[] = { TEXT("None"), TEXT("Boot"), TEXT("Title"), TEXT("MainMenu"), TEXT("NewSaga"), TEXT("Slots"), TEXT("Chapters"),
			TEXT("Credits"), TEXT("Settings"), TEXT("Hub"), TEXT("Photo"), TEXT("Taken"), TEXT("Veil"), TEXT("Modal") };
		const int32 I = (int32)S;
		return I >= 0 && I < UE_ARRAY_COUNT(Names) ? Names[I] : TEXT("?");
	}

	/** Is W inside Ancestor (and, with bRequireVisible, shown all the way up)? Walks parents: no allocation. */
	bool IsUnder(const SWidget* W, const SWidget* Ancestor, bool bRequireVisible)
	{
		if (!W || !Ancestor) return false;
		for (const SWidget* P = W; P; )
		{
			if (bRequireVisible && !P->GetVisibility().IsVisible()) return false;
			if (P == Ancestor) return true;
			const TSharedPtr<SWidget> Parent = P->GetParentWidget();
			P = Parent.Get();
		}
		return false;
	}

	FName PageControls() { static const FName N(TEXT("controls")); return N; }
	FName PageSkyTime() { static const FName N(TEXT("skytime")); return N; }

	/** The controller's old MenuPage mirror: 0 Settings, 1 Weather & time, 2 Controls. */
	int32 LegacyPageFor(EDragonHubTab Tab, FName Page)
	{
		if (Tab == EDragonHubTab::Settings && Page == PageControls()) return 2;
		if (Tab == EDragonHubTab::Journey && Page == PageSkyTime()) return 1;
		return 0;
	}

	bool IsGamePointer()
	{
		static const bool b = FParse::Param(FCommandLine::Get(), TEXT("GamePointer"));
		return b;
	}

	TSharedPtr<SDragonModal> AsModal(const TSharedPtr<SWidget>& W)
	{
		static const FName ModalType(TEXT("SDragonModal"));
		return (W.IsValid() && W->GetType() == ModalType) ? StaticCastSharedPtr<SDragonModal>(W) : nullptr;
	}

	FText HudModeText(EDragonHudMode M)
	{
		static const TCHAR* const Keys[] = { TEXT("ui.core.hudmode.contextual"), TEXT("ui.core.hudmode.full"), TEXT("ui.core.hudmode.minimal"), TEXT("ui.core.hudmode.off") };
		return FDragonStrings::Get(FName(Keys[FMath::Clamp((int32)M, 0, 3)]));
	}
}

// ------------------------------------------------------------------------------------------------
// access and life
// ------------------------------------------------------------------------------------------------

bool UDragonUISubsystem::IsSlateUI()
{
	// Read once: switching interfaces mid-run would leave half of each alive.
	static const bool bSlate = !FParse::Param(FCommandLine::Get(), TEXT("LegacyHud")) && CVarUiLegacy.GetValueOnGameThread() == 0;
	return bSlate;
}

UDragonUISubsystem* UDragonUISubsystem::Get(const UObject* WorldContext)
{
	if (!IsSlateUI() || !GEngine) return nullptr;
	UWorld* World = WorldContext ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	// Widgets ask without a context: the game viewport's world is the one the interface lives in.
	if (!World && GEngine->GameViewport) World = GEngine->GameViewport->GetWorld();
	UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	ULocalPlayer* LP = GI ? GI->GetFirstGamePlayer() : nullptr;
	UDragonUISubsystem* UI = LP ? LP->GetSubsystem<UDragonUISubsystem>() : nullptr;
	return (UI && UI->bActive) ? UI : nullptr;
}

UDragonUISubsystem::UDragonUISubsystem()
{
}

UDragonUISubsystem::~UDragonUISubsystem()
{
}

void UDragonUISubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	if (!IsSlateUI() || IsRunningCommandlet() || !FSlateApplication::IsInitialized())
	{
		UE_LOG(LogDragon, Log, TEXT("[UI] Slate interface off (%s): the canvas HUD and menus run"),
			!IsSlateUI() ? TEXT("-LegacyHud / df.ui.Legacy") : TEXT("no Slate application"));
		return;
	}
	bActive = true;
	LastTickTime = FPlatformTime::Seconds();

	FDragonUISettings::Load();
	FDragonUITune::Reload();
	FDragonActions::Get().Load();

	// Index 0: device detection and the rebind capture must see input before anything else.
	Preprocessor = FDragonInputPreprocessor::Create();
	const int32 PreprocessorIndex = 0;
	FSlateApplication::Get().RegisterInputPreProcessor(Preprocessor, PreprocessorIndex);
	NavConfig = MakeShared<FDragonNavConfig>();
	FSlateApplication::Get().SetNavigationConfig(NavConfig.ToSharedRef());

	Builder = MakeShared<FDragonHudModelBuilder>();
	FDragonSettingsApply::Apply(FDragonUISettings::Get(), EDragonSettingsGroup::All, GetGameWorld());
	UE_LOG(LogDragon, Log, TEXT("[UI] Slate interface on (pointer bridge, nav config and input preprocessor registered)%s"),
		IsTracing() ? TEXT(", -UiTrace -> Saved/UiTrace.txt") : TEXT(""));
}

void UDragonUISubsystem::Deinitialize()
{
	if (bActive)
	{
		if (bPausedByUI)
		{
			if (UWorld* W = GetGameWorld()) UGameplayStatics::SetGamePaused(W, false);
			bPausedByUI = false;
		}
		Stack.Empty();
		Exiting.Empty();
		ModalWidget.Reset();
		ModalChoice = nullptr;
		PendingModal.Reset();
		VeilWidget.Reset();
		VeilQueue.Empty();
		RemoveRoot();
		Retired.Empty();
		if (FSlateApplication::IsInitialized())
		{
			if (Preprocessor.IsValid()) FSlateApplication::Get().UnregisterInputPreProcessor(Preprocessor);
			// The engine's own navigation comes back (the editor, after PIE, must navigate as before).
			if (NavConfig.IsValid()) FSlateApplication::Get().SetNavigationConfig(MakeShared<FNavigationConfig>());
		}
		Preprocessor.Reset();
		NavConfig.Reset();
		NavTest.Reset();
		Builder.Reset();
		FDragonPointerBridge::Get().Reset();
		bActive = false;
	}
	Super::Deinitialize();
}

void UDragonUISubsystem::OnWorldStarted(UWorld* World)
{
	if (!bActive || !World) return;
	BoundWorld = World;
	WorldStartedAt = FPlatformTime::Seconds();
	if (Builder) Builder->Reset();
	EnsureRoot();
	UE_LOG(LogDragon, Log, TEXT("[UI] world started: root %s, title %s"), Root.IsValid() ? TEXT("attached") : TEXT("waiting for the viewport"),
		FDragonUIFlow::ShouldShowTitle() ? TEXT("yes") : TEXT("no (straight to flight)"));
	FDragonUIFlow::Begin(*this);
}

ADragonPlayerController* UDragonUISubsystem::GetPC() const
{
	ULocalPlayer* LP = GetLocalPlayer();
	UWorld* W = GetGameWorld();
	return (LP && W) ? Cast<ADragonPlayerController>(LP->GetPlayerController(W)) : nullptr;
}

UWorld* UDragonUISubsystem::GetGameWorld() const
{
	if (UWorld* W = BoundWorld.Get()) return W;
	const ULocalPlayer* LP = GetLocalPlayer();
	return LP ? LP->GetWorld() : nullptr;
}

void UDragonUISubsystem::EnsureRoot()
{
	if (!bActive) return;
	ULocalPlayer* LP = GetLocalPlayer();
	UGameViewportClient* VC = LP ? LP->ViewportClient.Get() : nullptr;
	if (!VC && GEngine) VC = GEngine->GameViewport;
	if (!VC) return;

	if (!Root.IsValid())
	{
		SAssignNew(Root, SDragonUIRoot).Owner(this);
		SAssignNew(HudLayer, SDragonHudLayer).Owner(this);
		Root->SetHud(HudLayer.ToSharedRef());
		// A re-created root takes back whatever was alive, in stack order.
		for (const FDragonScreenEntry& E : Stack)
		{
			if (E.Widget.IsValid()) Root->AddScreen(E.Widget.ToSharedRef());
		}
		for (const TSharedPtr<SDragonScreen>& W : Exiting)
		{
			if (W.IsValid()) Root->AddScreen(W.ToSharedRef());
		}
		Root->SetModal(ModalWidget);
		Root->SetVeil(VeilWidget);
		Root->SetTopScreen(GetTopWidget());
	}

	// Lost: a viewport re-created by a settings change drops its overlay (and our parent with it).
	// The parent check runs once a second; a changed viewport is noticed at once.
	bool bLost = AttachedViewport.Get() != VC;
	const double Now = FPlatformTime::Seconds();
	if (!bLost && Now - LastTuneCheck >= 1.0)
	{
		LastTuneCheck = Now;   // (reused as the attach-check clock: Tune.json keeps its own)
		bLost = !Root->GetParentWidget().IsValid();
	}
	if (!bLost) return;
	if (UGameViewportClient* Old = AttachedViewport.Get()) Old->RemoveViewportWidgetContent(Root.ToSharedRef());
	const bool bReattach = AttachedViewport.IsValid() || AttachedViewport.IsStale();
	VC->AddViewportWidgetContent(Root.ToSharedRef(), 10);
	AttachedViewport = VC;
	UE_LOG(LogDragon, Log, TEXT("[UI] root %s the game viewport (Z 10)"), bReattach ? TEXT("re-attached to") : TEXT("attached to"));
	if (bReattach && (Stack.Num() || ModalWidget.IsValid() || VeilWidget.IsValid())) ApplyTopState();
}

void UDragonUISubsystem::RemoveRoot()
{
	if (Root.IsValid())
	{
		if (UGameViewportClient* VC = AttachedViewport.Get()) VC->RemoveViewportWidgetContent(Root.ToSharedRef());
	}
	Root.Reset();
	HudLayer.Reset();
	AttachedViewport.Reset();
}

// ------------------------------------------------------------------------------------------------
// screen stack
// ------------------------------------------------------------------------------------------------

TSharedPtr<SDragonScreen> UDragonUISubsystem::MakeScreen(EDragonScreen Screen, const FDragonScreenArgs& Args)
{
	return FDragonScreenFactory::Make(Screen, Args);
}

void UDragonUISubsystem::Push(EDragonScreen Screen, const FDragonScreenArgs& Args)
{
	if (!bActive) return;
	if (Screen == EDragonScreen::None)
	{
		ResetTo(EDragonScreen::None);
		return;
	}
	if (Screen == EDragonScreen::Veil || Screen == EDragonScreen::Modal || Screen == EDragonScreen::Photo)
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] Push(%s): not a stack screen (veil and modal have their own layers; photo mode is later)"), ScreenName(Screen));
		return;
	}
	EnsureRoot();
	if (!Root.IsValid())
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] Push(%s): no game viewport yet"), ScreenName(Screen));
		return;
	}
	const EDragonScreen OldTop = GetTop();
	if (Stack.Num() && OldTop == Screen)
	{
		// The same screen again: new args, no second copy (the hub switching tab, Settings re-targeted).
		FDragonScreenEntry& Top = Stack.Last();
		Top.Args = Args;
		Top.Widget->OnActivated(Args, false);
		++ChangeSerial;
		ApplyTopState();
		return;
	}
	TSharedPtr<SDragonScreen> W = MakeScreen(Screen, Args);
	if (!W.IsValid()) return;

	if (Stack.Num())
	{
		FDragonScreenEntry& Covered = Stack.Last();
		if (FSlateApplication::IsInitialized())
		{
			const TSharedPtr<SWidget> F = FSlateApplication::Get().GetUserFocusedWidget(0);
			if (F.IsValid() && IsUnder(F.Get(), Covered.Widget.Get(), false)) Covered.LastFocus = F;
		}
		Covered.Widget->OnCovered();
	}
	FDragonScreenEntry E;
	E.Screen = Screen;
	E.Args = Args;
	E.Widget = W;
	Stack.Add(E);
	Root->AddScreen(W.ToSharedRef());
	W->OnActivated(Args, true);
	W->PlayEnter();
	++ChangeSerial;
	ApplyTopState();
	NotifyStackChanged(OldTop);
}

void UDragonUISubsystem::Pop()
{
	if (!bActive || Stack.Num() == 0) return;
	const EDragonScreen OldTop = GetTop();
	FDragonScreenEntry E = Stack.Pop();
	E.Widget->OnDeactivated();
	BeginExit(E.Widget);
	++ChangeSerial;
	if (Stack.Num()) Stack.Last().Widget->OnUncovered();
	ApplyTopState();
	NotifyStackChanged(OldTop);
}

void UDragonUISubsystem::PopTo(EDragonScreen Screen)
{
	if (!bActive) return;
	const int32 Index = Stack.IndexOfByPredicate([Screen](const FDragonScreenEntry& E) { return E.Screen == Screen; });
	if (Index == INDEX_NONE)
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] PopTo(%s): not on the stack"), ScreenName(Screen));
		return;
	}
	if (Index == Stack.Num() - 1) return;
	const EDragonScreen OldTop = GetTop();
	while (Stack.Num() > Index + 1)
	{
		FDragonScreenEntry E = Stack.Pop();
		E.Widget->OnDeactivated();
		BeginExit(E.Widget);
	}
	++ChangeSerial;
	Stack.Last().Widget->OnUncovered();
	ApplyTopState();
	NotifyStackChanged(OldTop);
}

void UDragonUISubsystem::Replace(EDragonScreen Screen, const FDragonScreenArgs& Args)
{
	if (!bActive) return;
	if (Stack.Num() == 0)
	{
		Push(Screen, Args);
		return;
	}
	if (Screen == EDragonScreen::None)
	{
		Pop();
		return;
	}
	EnsureRoot();
	if (!Root.IsValid()) return;
	TSharedPtr<SDragonScreen> W = MakeScreen(Screen, Args);
	if (!W.IsValid()) return;
	const EDragonScreen OldTop = GetTop();
	// Exit and entrance run together: the title's wordmark appears to slide into the main menu.
	FDragonScreenEntry Old = Stack.Pop();
	Old.Widget->OnDeactivated();
	BeginExit(Old.Widget);
	FDragonScreenEntry E;
	E.Screen = Screen;
	E.Args = Args;
	E.Widget = W;
	Stack.Add(E);
	Root->AddScreen(W.ToSharedRef());
	W->OnActivated(Args, true);
	W->PlayEnter();
	++ChangeSerial;
	ApplyTopState();
	NotifyStackChanged(OldTop);
}

void UDragonUISubsystem::ResetTo(EDragonScreen Screen, const FDragonScreenArgs& Args)
{
	if (!bActive) return;
	const EDragonScreen OldTop = GetTop();
	++ChangeSerial;
	if (ModalWidget.IsValid())
	{
		// A reset is a scene change (a veil, quit to title): the question no longer applies. Its
		// callback does not run, or a stale "Quit?" could act after the world moved on.
		UE_LOG(LogDragon, Log, TEXT("[UI] modal %s dropped by a stack reset"), *ModalId.ToString());
		Retired.Add(ModalWidget);
		ModalWidget.Reset();
		ModalChoice = nullptr;
		PendingModal.Reset();
		if (Root.IsValid()) Root->SetModal(nullptr);
	}
	while (Stack.Num())
	{
		FDragonScreenEntry E = Stack.Pop();
		E.Widget->OnDeactivated();
		BeginExit(E.Widget);
	}
	if (Screen != EDragonScreen::None && Screen != EDragonScreen::Veil && Screen != EDragonScreen::Modal && Screen != EDragonScreen::Photo)
	{
		EnsureRoot();
		TSharedPtr<SDragonScreen> W = Root.IsValid() ? MakeScreen(Screen, Args) : nullptr;
		if (W.IsValid())
		{
			FDragonScreenEntry E;
			E.Screen = Screen;
			E.Args = Args;
			E.Widget = W;
			Stack.Add(E);
			Root->AddScreen(W.ToSharedRef());
			W->OnActivated(Args, true);
			W->PlayEnter();
		}
	}
	ApplyTopState();
	NotifyStackChanged(OldTop);
}

void UDragonUISubsystem::OpenHub(EDragonHubTab Tab, FName Page)
{
	if (!bActive) return;
	LegacyPage = LegacyPageFor(Tab, Page);
	if (IsOpen(EDragonScreen::Hub) && GetTop() != EDragonScreen::Hub) PopTo(EDragonScreen::Hub);
	if (GetTop() == EDragonScreen::Hub)
	{
		StaticCastSharedPtr<SDragonHub>(GetTopWidget())->ShowTab(Tab, Page);
		Stack.Last().Args.Tab = Tab;
		Stack.Last().Args.Page = Page;
		ApplyTopState();
		return;
	}
	FDragonScreenArgs Args;
	Args.Tab = Tab;
	Args.Page = Page;
	if (Tab == EDragonHubTab::Settings && Page == PageControls()) Args.Category = EDragonSettingsCategory::Controls;
	Push(EDragonScreen::Hub, Args);
}

EDragonScreen UDragonUISubsystem::GetTop() const
{
	return Stack.Num() ? Stack.Last().Screen : EDragonScreen::None;
}

bool UDragonUISubsystem::IsOpen(EDragonScreen Screen) const
{
	return Stack.ContainsByPredicate([Screen](const FDragonScreenEntry& E) { return E.Screen == Screen; });
}

TSharedPtr<SDragonScreen> UDragonUISubsystem::GetTopWidget() const
{
	return Stack.Num() ? Stack.Last().Widget : nullptr;
}

void UDragonUISubsystem::BeginExit(const TSharedPtr<SDragonScreen>& Widget)
{
	if (!Widget.IsValid()) return;
	Widget->PlayExit();
	Exiting.AddUnique(Widget);
}

void UDragonUISubsystem::TickExits()
{
	for (int32 i = Exiting.Num() - 1; i >= 0; --i)
	{
		const TSharedPtr<SDragonScreen> W = Exiting[i];
		if (W.IsValid() && !W->IsExitDone()) continue;
		if (W.IsValid() && Root.IsValid()) Root->RemoveScreen(W.ToSharedRef());
		Exiting.RemoveAt(i);
	}
}

void UDragonUISubsystem::NotifyStackChanged(EDragonScreen OldTop)
{
	const EDragonScreen NewTop = GetTop();
	if (Stack.Num() == 0) bLegacyNoPause = false;   // the shim's no-pause lasts as long as its screen
	if (OldTop == NewTop) return;
	FString Path;
	for (const FDragonScreenEntry& E : Stack) Path += (Path.IsEmpty() ? TEXT("") : TEXT(" > ")) + FString(ScreenName(E.Screen));
	UE_LOG(LogDragon, Log, TEXT("[UI] stack: %s"), Path.IsEmpty() ? TEXT("(flying)") : *Path);
	TraceLine(FString::Printf(TEXT("stack %s -> %s"), ScreenName(OldTop), ScreenName(NewTop)));
	OnStackChanged.Broadcast(OldTop, NewTop);
}

// ------------------------------------------------------------------------------------------------
// state after a change: pause, input mode, focus, mirrors
// ------------------------------------------------------------------------------------------------

void UDragonUISubsystem::ApplyTopState()
{
	if (!bActive) return;
	if (Root.IsValid()) Root->SetTopScreen(GetTopWidget());
	SyncLegacy(true);
	ApplyPause();
	ApplyInputMode();
}

void UDragonUISubsystem::ApplyPause()
{
	UWorld* W = GetGameWorld();
	if (!W) return;
	bool bWant = false;
	if (!bShotMode && !bLegacyNoPause)
	{
		// The first screen from the top with an opinion decides (Settings, Slots and the modal inherit).
		for (int32 i = Stack.Num() - 1; i >= 0; --i)
		{
			const EDragonScreenPause P = Stack[i].Widget->GetPausePolicy();
			if (P == EDragonScreenPause::Inherit) continue;
			bWant = P == EDragonScreenPause::Pause;
			break;
		}
	}
	const bool bPausedNow = UGameplayStatics::IsGamePaused(W);
	if (bWant && !bPausedNow)
	{
		UGameplayStatics::SetGamePaused(W, true);
		bPausedByUI = true;
	}
	else if (!bWant && bPausedNow && bPausedByUI)
	{
		// Only what we paused: a pause someone else holds (a scene, the photo director) stays.
		UGameplayStatics::SetGamePaused(W, false);
		bPausedByUI = false;
	}
	else if (!bWant)
	{
		bPausedByUI = false;
	}
}

void UDragonUISubsystem::ApplyInputMode()
{
	ADragonPlayerController* PC = GetPC();
	if (!PC) return;
	const bool bUp = Stack.Num() > 0 || ModalWidget.IsValid() || VeilWidget.IsValid();
	if (!bUp)
	{
		// Flying: the controller's own capture (game-only input, the Mac cursor parked mid-screen).
		PC->CapturePointer();
		return;
	}
	// A screen is up: ReleasePointer keeps every Retina fix (no capture, no lock, the Mac cursor
	// re-associated) and, with the integrator's edit C4, sets UIOnly focused on GetFocusTarget().
	PC->ReleasePointer();
	const TSharedPtr<SDragonScreen> Top = GetTopWidget();
	const bool bPointer = !VeilWidget.IsValid() && (ModalWidget.IsValid() || (Top.IsValid() && Top->WantsPointer()));
	// Boot, the title's stage A and the veil still take keys (UIOnly) but show no cursor; their mirror
	// is Screen 0, so the controller's park rule keeps the hidden cursor out of the way. -GamePointer
	// draws the software arrow instead of the system cursor.
	if (!bPointer || IsGamePointer()) PC->bShowMouseCursor = false;
	if (FSlateApplication::IsInitialized())
	{
		if (const TSharedPtr<SWidget> Target = GetFocusTarget())
		{
			FSlateApplication::Get().SetUserFocus(0, Target, EFocusCause::SetDirectly);
			TraceFocus(Target, TEXT("stack"));
		}
	}
}

void UDragonUISubsystem::SyncLegacy(bool bForce)
{
	ADragonPlayerController* PC = GetPC();
	if (!PC) return;
	const int32 S = GetLegacyScreen();
	const int32 P = LegacyPage;
	if (!bForce && S == LastSyncedScreen && P == LastSyncedPage) return;
	LastSyncedScreen = S;
	LastSyncedPage = P;
	PC->SyncFromUI(S, P);
}

int32 UDragonUISubsystem::GetLegacyScreen() const
{
	if (VeilWidget.IsValid()) return 0;
	const TSharedPtr<SDragonScreen> Top = GetTopWidget();
	const bool bHubChart = Top.IsValid() && Top->GetScreenId() == EDragonScreen::Hub
		&& StaticCastSharedPtr<SDragonHub>(Top)->GetActiveTab() == EDragonHubTab::Chart;
	if (ModalWidget.IsValid()) return bHubChart ? 2 : 1;
	if (!Top.IsValid() || !Top->WantsPointer()) return 0;
	return bHubChart ? 2 : 1;
}

void UDragonUISubsystem::SetLegacyScreen(int32 Screen, int32 MenuPage, bool bPause)
{
	if (!bActive) return;
	// bPause false is the photo director's 23_* shots: the screen must not pause the world it photographs.
	bLegacyNoPause = !bPause;
	switch (Screen)
	{
	case 0:
		ResetTo(EDragonScreen::None);
		break;
	case 2:
		OpenHub(EDragonHubTab::Chart);
		break;
	default:
		if (MenuPage == 1) OpenHub(EDragonHubTab::Journey, PageSkyTime());
		else if (MenuPage == 2) OpenHub(EDragonHubTab::Settings, PageControls());
		else OpenHub(EDragonHubTab::Settings);
		LegacyPage = FMath::Clamp(MenuPage, 0, 2);
		break;
	}
	// OpenHub on an already-open hub does not re-run the pause rule with the new bPause.
	ApplyPause();
	SyncLegacy(true);
}

// ------------------------------------------------------------------------------------------------
// focus
// ------------------------------------------------------------------------------------------------

TSharedPtr<SWidget> UDragonUISubsystem::GetFocusTarget() const
{
	if (VeilWidget.IsValid()) return VeilWidget;
	if (ModalWidget.IsValid())
	{
		if (const TSharedPtr<SDragonModal> M = AsModal(ModalWidget))
		{
			if (TSharedPtr<SWidget> F = M->GetInitialFocus()) return F;
		}
		return ModalWidget;
	}
	if (Stack.Num() == 0) return nullptr;
	const FDragonScreenEntry& E = Stack.Last();
	// The widget that had focus last, if it is still shown inside this screen (a hub page that was
	// switched away is collapsed: then the screen's initial focus).
	if (const TSharedPtr<SWidget> Last = E.LastFocus.Pin())
	{
		if (IsUnder(Last.Get(), E.Widget.Get(), true)) return Last;
	}
	if (TSharedPtr<SWidget> Initial = E.Widget->GetInitialFocus()) return Initial;
	return E.Widget;
}

void UDragonUISubsystem::TickFocusGuard()
{
	if (!FSlateApplication::IsInitialized() || !Root.IsValid()) return;
	const bool bUp = Stack.Num() > 0 || ModalWidget.IsValid() || VeilWidget.IsValid();
	if (!bUp) return;
	// In the background focus is the OS's business; it is restored when the window comes back.
	if (!FSlateApplication::Get().IsActive()) return;

	const TSharedPtr<SWidget> Focused = FSlateApplication::Get().GetUserFocusedWidget(0);
	const SWidget* Owner = VeilWidget.IsValid() ? VeilWidget.Get() : ModalWidget.IsValid() ? ModalWidget.Get() : Stack.Last().Widget.Get();
	if (Focused.IsValid() && IsUnder(Focused.Get(), Owner, true))
	{
		// Remember the last good focus of the top screen: restored after a cover, a modal, or a loss.
		if (!VeilWidget.IsValid() && !ModalWidget.IsValid()) Stack.Last().LastFocus = Focused;
		if (IsTracing() && LastTracedFocus.Pin() != Focused) TraceFocus(Focused, TEXT("moved"));
		return;
	}
	TSharedPtr<SWidget> Target = GetFocusTarget();
	if (!Target.IsValid()) return;
	FSlateApplication::Get().SetUserFocus(0, Target, EFocusCause::SetDirectly);
	if (FSlateApplication::Get().GetUserFocusedWidget(0) != Target && !VeilWidget.IsValid() && !ModalWidget.IsValid())
	{
		// The remembered widget would not take focus (a control on a page a switcher has put away
		// still reports itself visible): forget it and use the screen's own initial focus, or the
		// guard would retry the same dead target every tick and the screen would take no keys.
		Stack.Last().LastFocus.Reset();
		const TSharedPtr<SWidget> Initial = Stack.Last().Widget->GetInitialFocus();
		Target = Initial.IsValid() ? Initial : TSharedPtr<SWidget>(Stack.Last().Widget);
		FSlateApplication::Get().SetUserFocus(0, Target, EFocusCause::SetDirectly);
	}
	TraceFocus(Target, Focused.IsValid() ? TEXT("guard: focus was outside the screen") : TEXT("guard: focus was lost"));
}

void UDragonUISubsystem::TraceFocus(const TSharedPtr<SWidget>& Focused, const TCHAR* Why)
{
	if (!IsTracing()) return;
	LastTracedFocus = Focused;
	TraceLine(FString::Printf(TEXT("focus %s (%s) on %s"), Focused.IsValid() ? *Focused->GetTypeAsString() : TEXT("none"), Why, ScreenName(GetTop())));
}

// ------------------------------------------------------------------------------------------------
// modal and veil
// ------------------------------------------------------------------------------------------------

void UDragonUISubsystem::ShowModal(const FDragonModalSpec& Spec)
{
	if (!bActive) return;
	if (ModalWidget.IsValid())
	{
		// One at a time: the newest waits for the current one (a queue of one).
		if (PendingModal.IsSet()) UE_LOG(LogDragon, Log, TEXT("[UI] modal %s replaces the queued %s"), *Spec.Id.ToString(), *PendingModal->Id.ToString());
		PendingModal = Spec;
		return;
	}
	EnsureRoot();
	if (!Root.IsValid())
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] modal %s: no viewport, cancelled"), *Spec.Id.ToString());
		if (Spec.OnChoice) Spec.OnChoice(-1, Spec.bCheckDefault);
		return;
	}
	// The screen underneath keeps its place for when the modal closes.
	if (Stack.Num() && FSlateApplication::IsInitialized())
	{
		const TSharedPtr<SWidget> F = FSlateApplication::Get().GetUserFocusedWidget(0);
		if (F.IsValid() && IsUnder(F.Get(), Stack.Last().Widget.Get(), true)) Stack.Last().LastFocus = F;
	}
	ModalWidget = FDragonScreenFactory::MakeModal(Spec);
	++ChangeSerial;
	ModalChoice = Spec.OnChoice;
	ModalId = Spec.Id;
	Root->SetModal(ModalWidget);
	UE_LOG(LogDragon, Log, TEXT("[UI] modal %s"), *Spec.Id.ToString());
	ApplyTopState();
}

void UDragonUISubsystem::CloseModal(int32 Choice, bool bChecked)
{
	if (!ModalWidget.IsValid()) return;
	TFunction<void(int32, bool)> Callback = MoveTemp(ModalChoice);
	ModalChoice = nullptr;
	// Kept alive until the next tick: the modal may be closing itself from inside its own event.
	Retired.Add(ModalWidget);
	ModalWidget.Reset();
	if (Root.IsValid()) Root->SetModal(nullptr);
	UE_LOG(LogDragon, Log, TEXT("[UI] modal %s -> %d%s"), *ModalId.ToString(), Choice, bChecked ? TEXT(" (checked)") : TEXT(""));
	ModalId = NAME_None;
	ApplyTopState();
	if (Callback) Callback(Choice, bChecked);
	if (!ModalWidget.IsValid() && PendingModal.IsSet())
	{
		const FDragonModalSpec Next = PendingModal.GetValue();
		PendingModal.Reset();
		ShowModal(Next);
	}
}

bool UDragonUISubsystem::IsModalOpen() const
{
	return ModalWidget.IsValid();
}

void UDragonUISubsystem::RunVeil(FDragonVeilJob Job)
{
	if (!bActive) return;
	if (VeilWidget.IsValid() || bVeilFinishPending)
	{
		VeilQueue.Add(MoveTemp(Job));
		return;
	}
	StartVeil(MoveTemp(Job));
}

void UDragonUISubsystem::StartVeil(FDragonVeilJob Job)
{
	EnsureRoot();
	if (!Root.IsValid())
	{
		// No viewport (a test, a headless run): do the work without the curtain, as the contract says.
		UE_LOG(LogDragon, Warning, TEXT("[UI] veil: no viewport, the job runs at once"));
		const uint32 Before = ChangeSerial;
		if (Job.Work) Job.Work(GetGameWorld());
		// A Work that put up a screen or modal itself (a failed load) keeps it, as SDragonVeil does.
		if (!(ChangeSerial != Before && Job.After == EDragonScreen::None)) ResetTo(Job.After, Job.AfterArgs);
		if (Job.OnDone) Job.OnDone();
		return;
	}
	VeilWidget = FDragonScreenFactory::MakeVeil(Job);
	Root->SetVeil(VeilWidget);
	UE_LOG(LogDragon, Log, TEXT("[UI] veil -> %s"), ScreenName(Job.After));
	ApplyTopState();
}

bool UDragonUISubsystem::IsVeiled() const
{
	return VeilWidget.IsValid();
}

void UDragonUISubsystem::OnVeilFinished()
{
	// Called from inside the veil's own Tick, i.e. while Slate paints it: detach next tick.
	bVeilFinishPending = true;
}

void UDragonUISubsystem::AbortVeil()
{
	VeilQueue.Reset();
	bFocusLostInVeil = false;
	if (VeilWidget.IsValid()) StaticCastSharedPtr<SDragonVeil>(VeilWidget)->Abort();
	FinishVeil();
}

void UDragonUISubsystem::FinishVeil()
{
	bVeilFinishPending = false;
	if (VeilWidget.IsValid())
	{
		Retired.Add(VeilWidget);
		VeilWidget.Reset();
		if (Root.IsValid()) Root->SetVeil(nullptr);
	}
	ApplyTopState();
	if (VeilQueue.Num())
	{
		FDragonVeilJob Next = MoveTemp(VeilQueue[0]);
		VeilQueue.RemoveAt(0);
		StartVeil(MoveTemp(Next));
		return;
	}
	if (bFocusLostInVeil)
	{
		bFocusLostInVeil = false;
		// Only a veil that handed over to flight: a menu it opened (the title, a failed load) already holds the game.
		if (IsFlying() && !bShotMode) OpenHub(EDragonHubTab::Journey);
	}
}

// ------------------------------------------------------------------------------------------------
// HUD
// ------------------------------------------------------------------------------------------------

void UDragonUISubsystem::Glance()
{
	bGlanceRequested = true;
}

void UDragonUISubsystem::CycleHudMode()
{
	const EDragonHudMode Next = (EDragonHudMode)(((int32)FDragonUISettings::Get().HudMode + 1) % 4);
	FDragonUISettings::Edit(EDragonSettingsGroup::Hud, [Next](FDragonUISettings& S) { S.HudMode = Next; });
	UE_LOG(LogDragon, Log, TEXT("[UI] HUD mode %d"), (int32)Next);
	ShowToast(FName(TEXT("hint")), FDragonStrings::Get(FName(TEXT("ui.core.hudmode.toast"))), HudModeText(Next), 2.5f);
}

void UDragonUISubsystem::ShowToast(FName Kind, const FText& Line1, const FText& Line2, float Seconds)
{
	for (FUiToastView& T : UiToasts)
	{
		if (T.Kind == Kind && T.Line1.EqualTo(Line1))
		{
			// Merged: "x2" on the same card, its clock extended (no second slide-in).
			++T.Count;
			T.Line2 = Line2;
			T.Duration = T.Age + FMath::Max(Seconds, 0.5f);
			return;
		}
	}
	static FDragonTuned MaxToasts(TEXT("Toast.Max"), 3.f);
	while (UiToasts.Num() >= FMath::Max(1, FMath::RoundToInt(MaxToasts.Get()))) UiToasts.RemoveAt(0);
	FUiToastView T;
	// High bit range: the story's toast ids come from the builder (from 1000 up) and must never collide.
	T.Id = 0x40000000u | (NextToastId++ & 0x3FFFFFFFu);
	T.Kind = Kind;
	T.Line1 = Line1;
	T.Line2 = Line2;
	T.Duration = FMath::Max(Seconds, 0.5f);
	UiToasts.Add(T);
}

TSharedPtr<SDragonHudLayer> UDragonUISubsystem::GetHudLayer() const
{
	return HudLayer;
}

void UDragonUISubsystem::BuildFrame(float RealDt)
{
	UWorld* W = GetGameWorld();
	FVector2D Size = HudLayer.IsValid() ? FVector2D(HudLayer->GetTickSpaceGeometry().GetLocalSize()) : FVector2D::ZeroVector;
	if (Size.X < 1.0 || Size.Y < 1.0)
	{
		// Not laid out yet: the viewport in 1080-reference units (the DPI curve's short side).
		FVector2D Px(1920.0, 1080.0);
		if (const UGameViewportClient* VC = AttachedViewport.Get()) VC->GetViewportSize(Px);
		const double Short = FMath::Max(1.0, FMath::Min(Px.X, Px.Y));
		Size = Px * (1080.0 / Short);
	}
	Frame.RealTime = FPlatformTime::Seconds();
	Frame.RealDt = RealDt;
	Frame.ViewSize = Size;
	// Arrays keep their allocation from frame to frame: no per-frame heap traffic.
	Frame.Toasts.Reset();
	Frame.Markers.Reset();
	if (Builder.IsValid() && W) Builder->Build(W, Size, Frame.RealTime, RealDt, Frame);
	if (FDragonUIFake::IsOn()) FDragonUIFake::FillHud(Frame, Frame.RealTime);
	// M3: the minimap's view (fog, marks, hunters) from the atlas; off unless the setting is on.
	BuildMinimapView(W, FDragonUISettings::Get().bMinimap, RealDt, Frame.Minimap);
	// (M3 round 1: the compass and the world marker said 2.4 km, the minimap's rim 14.8) one objective
	// for the frame: under -UiFake the faked objective (its distance and compass bearing) is the rim pin's too.
	if (FDragonUIFake::IsOn() && Frame.Minimap.bOn && Frame.Objective.Objective.bHasTarget && Frame.Objective.DistanceM > 0.f)
	{
		// (M3 round 2) taken relative to his heading and laid off the minimap's own heading, so the rim pin agrees
		// with the compass and the world marker even when the shot turns the disc (-UiMinimapHeading=)
		const float Rel = FMath::DegreesToRadians(Frame.Objective.BearingDeg - Frame.Flight.HeadingDeg);
		const float Yaw = Frame.Minimap.HeadingRad + Rel;                      // UE yaw: X east, Y south
		Frame.Minimap.bHasObjective = true;
		Frame.Minimap.ObjectiveM = Frame.Minimap.CentreM + FVector2D(FMath::Cos(Yaw), FMath::Sin(Yaw)) * Frame.Objective.DistanceM;
		Frame.Minimap.ObjectiveDistanceM = Frame.Objective.DistanceM;
	}
	Frame.Toasts.Append(UiToasts);
	Frame.bGlance = bGlanceRequested;
	bGlanceRequested = false;
}

void UDragonUISubsystem::TickCover()
{
	if (!Root.IsValid()) return;
	// Every screen hides the flight HUD (Hall panels and the title alike) as it arrives; the blur and
	// dim follow the screens that ask for them (the title's flyover stays sharp).
	float Cover = 0.f, Scrim = 0.f;
	auto Consider = [&Cover, &Scrim](const TSharedPtr<SDragonScreen>& W)
	{
		if (!W.IsValid()) return;
		const float P = W->GetPresence();
		// New Saga's step 3 previews the live HUD under itself: it must not hide what it shows.
		const bool bHudPreview = W->GetScreenId() == EDragonScreen::NewSaga && StaticCastSharedPtr<SDragonNewSaga>(W)->IsHudPreview();
		if (!bHudPreview) Cover = FMath::Max(Cover, P);
		if (W->WantsBlur()) Scrim = FMath::Max(Scrim, P);
	};
	for (const FDragonScreenEntry& E : Stack) Consider(E.Widget);
	for (const TSharedPtr<SDragonScreen>& W : Exiting) Consider(W);
	if (HudLayer.IsValid()) HudLayer->SetScreenCover(Cover);
	Root->SetScrim(Scrim, Scrim > 0.f);
}

void UDragonUISubsystem::TickToasts(float RealDt)
{
	// UI toasts wait while a screen covers the HUD: a "Saved" card must not expire unseen in the hub.
	const bool bCovered = Stack.Num() > 0 || VeilWidget.IsValid();
	for (int32 i = UiToasts.Num() - 1; i >= 0; --i)
	{
		FUiToastView& T = UiToasts[i];
		if (!bCovered) T.Age += RealDt;
		if (T.Age >= T.Duration) UiToasts.RemoveAt(i);
	}
}

void UDragonUISubsystem::ReportHudPaint(double Ms, int32 Elements)
{
	HudPaintMsSum += Ms;
	HudPaintMsMax = FMath::Max(HudPaintMsMax, Ms);
	HudElementsMax = FMath::Max(HudElementsMax, Elements);
	++HudPaintFrames;
}

void UDragonUISubsystem::TickPerf(float RealDt)
{
	PerfAcc += RealDt;
	if (PerfAcc < 10.0) return;
	const double Avg = HudPaintFrames > 0 ? HudPaintMsSum / HudPaintFrames : 0.0;
	UE_LOG(LogDragon, Display, TEXT("UI: hud paint avg %.2f ms max %.2f ms, elements max %d, screens %d (%s), device %s"),
		Avg, HudPaintMsMax, HudElementsMax, Stack.Num(), ScreenName(GetTop()), GetDevice() == EUiInputDevice::Gamepad ? TEXT("pad") : TEXT("kbm"));
	PerfAcc = 0.0;
	HudPaintMsSum = 0.0;
	HudPaintMsMax = 0.0;
	HudPaintFrames = 0;
	HudElementsMax = 0;
}

// ------------------------------------------------------------------------------------------------
// flight-time keys
// ------------------------------------------------------------------------------------------------

void UDragonUISubsystem::TickFlightKeys(ADragonPlayerController* PC)
{
	if (!bActive || !PC || !IsFlying()) return;
	const FDragonActions& Act = FDragonActions::Get();
	if (Act.Pressed(PC, EDragonAction::Pause))
	{
		// During a cutscene Esc belongs to the scene's skip.
		if (!ADragonSceneDirector::IsScenePlaying(PC)) OpenHub(EDragonHubTab::Journey);
		return;
	}
	if (Act.Pressed(PC, EDragonAction::Chart))
	{
		OpenHub(EDragonHubTab::Chart);
		return;
	}
	const bool bSaga = FDragonUIData::IsSagaMode(PC);
	if (Act.Pressed(PC, EDragonAction::Saga) && bSaga)
	{
		OpenHub(EDragonHubTab::Saga);
		return;
	}
	// Sky & Time is an Open Skies page (ROADMAP C34): the story owns the sky in a saga, and
	// Shipping compiles it out (AreDevKeysAllowed covers both, as the Journey list does).
	if (Act.Pressed(PC, EDragonAction::SkyTime) && !bSaga && FDragonUIFlow::AreDevKeysAllowed(PC))
	{
		OpenHub(EDragonHubTab::Journey, PageSkyTime());
		return;
	}
	if (Act.Pressed(PC, EDragonAction::ControlsRef))
	{
		OpenHub(EDragonHubTab::Settings, PageControls());
		return;
	}
	if (Act.Pressed(PC, EDragonAction::HudCycle)) CycleHudMode();
	if (Act.Pressed(PC, EDragonAction::Glance)) Glance();
	if (Act.Pressed(PC, EDragonAction::Photo) && !bPhotoLogged)
	{
		bPhotoLogged = true;
		UE_LOG(LogDragon, Log, TEXT("[UI] photo mode arrives in a later milestone (F7 does nothing yet)"));
	}
}

void UDragonUISubsystem::OnFocusLost()
{
	// SYS_UI §2.1: only from flight, never over the title or a menu (and never in shots).
	if (!bActive || bShotMode) return;
	if (IsVeiled())
	{
		// The controller sees the background edge once. A load or a new saga that ends in flight
		// would otherwise run on unattended behind the other app: remember it for the hand-over.
		bFocusLostInVeil = true;
		UE_LOG(LogDragon, Log, TEXT("[UI] focus lost under the veil: the hub opens when it lifts into flight"));
		return;
	}
	if (!IsFlying()) return;
	OpenHub(EDragonHubTab::Journey);
}

// ------------------------------------------------------------------------------------------------
// device, shots, tick
// ------------------------------------------------------------------------------------------------

EUiInputDevice UDragonUISubsystem::GetDevice() const
{
	if (DeviceOverride.IsSet()) return DeviceOverride.GetValue();
	return Preprocessor.IsValid() ? Preprocessor->GetDevice() : EUiInputDevice::KeyboardMouse;
}

EUiInputDevice UDragonUISubsystem::GetGlyphDevice() const
{
	if (DeviceOverride.IsSet()) return DeviceOverride.GetValue();
	return Preprocessor.IsValid() ? Preprocessor->GetGlyphDevice() : EUiInputDevice::KeyboardMouse;
}

EUiPadFamily UDragonUISubsystem::GetPadFamily() const
{
	const EDragonPromptStyle P = FDragonUISettings::Get().PromptStyle;
	if (P == EDragonPromptStyle::PlayStation) return EUiPadFamily::PlayStation;
	if (P == EDragonPromptStyle::Xbox) return EUiPadFamily::Xbox;
	return Preprocessor.IsValid() ? Preprocessor->GetPadFamily() : EUiPadFamily::Xbox;
}

void UDragonUISubsystem::SetShotMode(bool bOn)
{
	if (bShotMode == bOn) return;
	bShotMode = bOn;
	UE_LOG(LogDragon, Log, TEXT("[UI] shot mode %s"), bOn ? TEXT("on (no pausing)") : TEXT("off"));
	ApplyPause();
}

bool UDragonUISubsystem::IsSettled() const
{
	if (Exiting.Num()) return false;
	if (const TSharedPtr<SDragonScreen> Top = GetTopWidget())
	{
		if (Top->IsAnimating()) return false;
	}
	if (const TSharedPtr<SDragonModal> M = AsModal(ModalWidget))
	{
		if (M->IsAnimating()) return false;
	}
	if (HudLayer.IsValid() && HudLayer->IsAnimating()) return false;
	return true;
}

bool UDragonUISubsystem::WasRootPaintedRecently() const
{
	return Root.IsValid() && Root->GetLastPaintFrame() > 0 && GFrameCounter - Root->GetLastPaintFrame() <= 2;
}

void UDragonUISubsystem::TickNavTest(float RealDt, double Now)
{
	if (!NavTest.IsValid() && FDragonUINavTest::IsRequested() && Root.IsValid() && WasRootPaintedRecently())
	{
		// Starts once the front end is reached, or (the flow skips the title under -UiNavTest) once
		// the world has had a few seconds with nothing on the stack.
		const EDragonScreen Top = GetTop();
		const bool bReady = Top == EDragonScreen::Title || Top == EDragonScreen::MainMenu
			|| (Top == EDragonScreen::None && !VeilWidget.IsValid() && WorldStartedAt > 0.0 && Now - WorldStartedAt > 3.0);
		if (bReady)
		{
			UE_LOG(LogDragon, Log, TEXT("[UI] nav test starting on %s"), ScreenName(Top));
			NavTest = MakeShared<FDragonUINavTest>();
			NavTest->Start(*this);
		}
	}
	if (NavTest.IsValid() && !NavTest->IsDone()) NavTest->Tick(*this, RealDt);
}

void UDragonUISubsystem::Tick(float DeltaTime)
{
	if (!bActive) return;
	// UI time is real time: the hub pauses the world but must keep animating.
	const double Now = FPlatformTime::Seconds();
	const float RealDt = (float)FMath::Clamp(Now - LastTickTime, 0.0, 0.25);
	LastTickTime = Now;
	Retired.Reset();

	// 1. Tune.json (1 Hz mtime check, non-Shipping)
	FDragonUITune::TickHotReload(Now);
	if (BoundWorld.IsValid()) EnsureRoot();
	if (!Root.IsValid()) return;
	if (bVeilFinishPending) FinishVeil();

	// 2. the Mac fullscreen pointer bridge (only while a screen with a pointer is up)
	FDragonPointerBridge::Get().Tick(RealDt, GetLegacyScreen() != 0);
	// 3. screens that finished their exit leave the root
	TickExits();
	// 4. focus guard
	TickFocusGuard();
	// 5. the HUD's view-model, once, before Slate paints
	BuildFrame(RealDt);
	// 6. HUD cover and the scrim
	TickCover();
	// 7. the UI's own toasts
	TickToasts(RealDt);
	// 8. -UiNavTest
	TickNavTest(RealDt, Now);
	// 9. the controller's mirrors follow tab changes made inside the hub
	SyncLegacy(false);
	// 10. the UI: perf line
	TickPerf(RealDt);
}

TStatId UDragonUISubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonUISubsystem, STATGROUP_Tickables);
}

bool UDragonUISubsystem::IsTickable() const
{
	return bActive && !HasAnyFlags(RF_ClassDefaultObject | RF_BeginDestroyed);
}

UWorld* UDragonUISubsystem::GetTickableGameObjectWorld() const
{
	return GetGameWorld();
}

// ------------------------------------------------------------------------------------------------
// debug console (non-Shipping; IMPL_M1C §3.4)
// ------------------------------------------------------------------------------------------------

#if !UE_BUILD_SHIPPING

struct FDragonUIConsole
{
	static UDragonUISubsystem* UIFor(UWorld* World, const TCHAR* Cmd)
	{
		UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
		if (!UI) UE_LOG(LogDragon, Warning, TEXT("[UI] %s: no Slate interface (in a running game, without -LegacyHud)"), Cmd);
		return UI;
	}

	template <typename TEnum>
	static bool ParseEnum(const FString& In, TEnum& Out)
	{
		const UEnum* E = StaticEnum<TEnum>();
		if (!E) return false;
		for (int32 i = 0; i < E->NumEnums(); ++i)
		{
			if (E->GetNameStringByIndex(i).Equals(In, ESearchCase::IgnoreCase))
			{
				Out = (TEnum)E->GetValueByIndex(i);
				return true;
			}
		}
		return false;
	}

	static bool ParseCategory(const FString& In, EDragonSettingsCategory& Out)
	{
		static const TCHAR* const Names[] = { TEXT("gameplay"), TEXT("hud"), TEXT("display"), TEXT("audio"), TEXT("controls"), TEXT("access"), TEXT("data") };
		for (int32 i = 0; i < UE_ARRAY_COUNT(Names); ++i)
		{
			if (In.Equals(Names[i], ESearchCase::IgnoreCase) || (i == 5 && In.Equals(TEXT("accessibility"), ESearchCase::IgnoreCase)))
			{
				Out = (EDragonSettingsCategory)i;
				return true;
			}
		}
		return false;
	}

	// DF.UiPush <screen> [tab|page|step|category|load|save] [page]
	static void Push(const TArray<FString>& Args, UWorld* World)
	{
		UDragonUISubsystem* UI = UIFor(World, TEXT("DF.UiPush"));
		if (!UI) return;
		EDragonScreen Screen = EDragonScreen::None;
		if (Args.Num() < 1 || !ParseEnum(Args[0], Screen))
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] DF.UiPush <Boot|Title|MainMenu|NewSaga|Slots|Chapters|Credits|Settings|Hub|Taken> [tab|page|step|category|save] [page]"));
			return;
		}
		if (Screen == EDragonScreen::Hub)
		{
			EDragonHubTab Tab = EDragonHubTab::Journey;
			if (Args.Num() > 1 && !ParseEnum(Args[1], Tab)) UE_LOG(LogDragon, Warning, TEXT("[UI] DF.UiPush Hub: unknown tab '%s' (Journey used)"), *Args[1]);
			UI->OpenHub(Tab, Args.Num() > 2 ? FName(*Args[2]) : NAME_None);
			return;
		}
		FDragonScreenArgs A;
		A.bFromFrontEnd = !UI->IsOpen(EDragonScreen::Hub);
		if (Args.Num() > 1)
		{
			const FString& X = Args[1];
			if (X.IsNumeric()) { A.Step = FCString::Atoi(*X); A.Saga = A.Step; }
			else if (X.Equals(TEXT("save"), ESearchCase::IgnoreCase)) A.SlotsMode = EDragonSlotsMode::Save;
			else if (X.Equals(TEXT("load"), ESearchCase::IgnoreCase)) A.SlotsMode = EDragonSlotsMode::Load;
			else if (!ParseCategory(X, A.Category)) A.Page = FName(*X);
			else if (A.Category == EDragonSettingsCategory::Controls) A.Page = PageControls();
		}
		if (Args.Num() > 2) A.Page = FName(*Args[2]);
		UI->Push(Screen, A);
	}

	static void Pop(const TArray<FString>& Args, UWorld* World)
	{
		if (UDragonUISubsystem* UI = UIFor(World, TEXT("DF.UiPop"))) UI->Pop();
	}

	static void Reset(const TArray<FString>& Args, UWorld* World)
	{
		if (UDragonUISubsystem* UI = UIFor(World, TEXT("DF.UiReset"))) UI->ResetTo(EDragonScreen::None);
	}

	static void Taken(const TArray<FString>& Args, UWorld* World)
	{
		if (UDragonUISubsystem* UI = UIFor(World, TEXT("DF.UiTaken"))) UI->Push(EDragonScreen::Taken);
	}

	// DF.UiModal <name>: a sample question to check the modal layer, focus and hold-to-confirm.
	static void Modal(const TArray<FString>& Args, UWorld* World)
	{
		UDragonUISubsystem* UI = UIFor(World, TEXT("DF.UiModal"));
		if (!UI) return;
		const FString Name = Args.Num() ? Args[0].ToLower() : FString(TEXT("quit"));
		FDragonModalSpec S;
		S.Id = FName(*(TEXT("sample_") + Name));
		auto Str = [](const TCHAR* K) { return FDragonStrings::Get(FName(K)); };
		auto Opt = [](const FText& Label, bool bHold, bool bDefault)
		{
			FDragonModalOption O;
			O.Label = Label;
			O.bHoldToConfirm = bHold;
			O.bDefault = bDefault;
			return O;
		};
		if (Name == TEXT("check"))
		{
			S.Title = Str(TEXT("ui.core.modal.check.title"));
			S.Body = Str(TEXT("ui.core.modal.check.body"));
			S.CheckLabel = Str(TEXT("ui.core.modal.check.label"));
			S.Options.Add(Opt(Str(TEXT("ui.core.modal.check.ok")), false, true));
		}
		else
		{
			S.Title = Str(TEXT("ui.core.modal.quit.title"));
			S.Body = Str(TEXT("ui.core.modal.quit.body"));
			S.Options.Add(Opt(Str(TEXT("ui.core.modal.quit.stay")), false, true));
			S.Options.Add(Opt(Str(TEXT("ui.core.modal.quit.go")), true, false));
		}
		const FName Id = S.Id;
		S.OnChoice = [Id](int32 Choice, bool bChecked)
		{
			UE_LOG(LogDragon, Display, TEXT("[UI] DF.UiModal %s: choice %d%s (sample: nothing happens)"), *Id.ToString(), Choice, bChecked ? TEXT(", checked") : TEXT(""));
		};
		UI->ShowModal(S);
	}

	static void TuneReload()
	{
		FDragonUITune::Reload();
	}

	static void TuneDump()
	{
		FDragonUITune::DumpUsed(FPaths::ProjectSavedDir() / TEXT("UiTuneUsed.json"));
	}

	// DF.UiDevice kbm|pad|ps|auto: glyphs (through the Button-prompts setting) and the cursor rule.
	static void Device(const TArray<FString>& Args, UWorld* World)
	{
		UDragonUISubsystem* UI = UIFor(World, TEXT("DF.UiDevice"));
		if (!UI) return;
		const FString D = Args.Num() ? Args[0].ToLower() : FString();
		EDragonPromptStyle Style = EDragonPromptStyle::Auto;
		if (D == TEXT("kbm")) { UI->DeviceOverride = EUiInputDevice::KeyboardMouse; Style = EDragonPromptStyle::Keyboard; }
		else if (D == TEXT("pad") || D == TEXT("xbox")) { UI->DeviceOverride = EUiInputDevice::Gamepad; Style = EDragonPromptStyle::Xbox; }
		else if (D == TEXT("ps")) { UI->DeviceOverride = EUiInputDevice::Gamepad; Style = EDragonPromptStyle::PlayStation; }
		else if (D == TEXT("auto")) UI->DeviceOverride.Reset();
		else
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] DF.UiDevice kbm|pad|ps|auto"));
			return;
		}
		FDragonUISettings::Edit(EDragonSettingsGroup::Controls, [Style](FDragonUISettings& S) { S.PromptStyle = Style; });
		UE_LOG(LogDragon, Display, TEXT("[UI] device %s (prompts %d)"), *D, (int32)Style);
	}

	static void TextScale(const TArray<FString>& Args, UWorld* World)
	{
		if (Args.Num() < 1 || !Args[0].IsNumeric())
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] DF.UiTextScale <0.8-1.5> (now %.2f)"), FDragonUISettings::Get().TextScale);
			return;
		}
		const float V = FCString::Atof(*Args[0]);
		FDragonUISettings::Edit(EDragonSettingsGroup::Style | EDragonSettingsGroup::Access, [V](FDragonUISettings& S) { S.TextScale = V; });
		UE_LOG(LogDragon, Display, TEXT("[UI] text scale %.2f"), FDragonUISettings::Get().TextScale);
	}
};

namespace
{
	FAutoConsoleCommandWithWorldAndArgs GCmdUiPush(TEXT("DF.UiPush"),
		TEXT("DF.UiPush <screen> [tab|page|step|category|save] [page]: open a screen (Hub takes a tab: DF.UiPush Hub Settings controls)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FDragonUIConsole::Push));
	FAutoConsoleCommandWithWorldAndArgs GCmdUiPop(TEXT("DF.UiPop"), TEXT("Close the top screen."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FDragonUIConsole::Pop));
	FAutoConsoleCommandWithWorldAndArgs GCmdUiReset(TEXT("DF.UiReset"), TEXT("Close every screen (back to flight)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FDragonUIConsole::Reset));
	FAutoConsoleCommandWithWorldAndArgs GCmdUiTaken(TEXT("DF.UiTaken"), TEXT("Show the Taken card."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FDragonUIConsole::Taken));
	FAutoConsoleCommandWithWorldAndArgs GCmdUiModal(TEXT("DF.UiModal"), TEXT("DF.UiModal quit|check: a sample modal."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FDragonUIConsole::Modal));
	FAutoConsoleCommand GCmdUiTuneReload(TEXT("DF.UiTuneReload"), TEXT("Re-read Content/UI/Tune.json now."),
		FConsoleCommandDelegate::CreateStatic(&FDragonUIConsole::TuneReload));
	FAutoConsoleCommand GCmdUiTuneDump(TEXT("DF.UiTuneDump"), TEXT("Write every Tune.json key the code asked for, with its value, to Saved/UiTuneUsed.json."),
		FConsoleCommandDelegate::CreateStatic(&FDragonUIConsole::TuneDump));
	FAutoConsoleCommandWithWorldAndArgs GCmdUiDevice(TEXT("DF.UiDevice"), TEXT("DF.UiDevice kbm|pad|ps|auto: glyphs and the cursor rule as if that device were in use."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FDragonUIConsole::Device));
	FAutoConsoleCommandWithWorldAndArgs GCmdUiTextScale(TEXT("DF.UiTextScale"), TEXT("DF.UiTextScale <0.8-1.5>: the text-scale setting (saved)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FDragonUIConsole::TextScale));
}

#endif // !UE_BUILD_SHIPPING
