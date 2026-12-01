#include "UI/DragonUIFlow.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISound.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonBootVeil.h"
#include "UI/DragonTitleCamera.h"
#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonFlightModel.h"
#include "DragonGameInstance.h"
#include "DragonGameMode.h"
#include "DragonSaveGame.h"
#include "DragonStoryDirector.h"
#include "DragonWorldSubsystem.h"
#include "DragonSky.h"
#include "DragonPawn.h"
#include "DragonScatter.h"
#include "DragonIds.h"
#include "DragonCoreBridge.h"
#include "EngineUtils.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "CoreGlobals.h"
#include "HAL/PlatformTime.h"
#include "UObject/StrongObjectPtr.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#endif

// Every front-end and hub button that changes the game goes through here, under a veil, in the one
// map: there is no level travel, so a load is UDragonSaveSubsystem::ApplySave in place and the title
// screen is just the same world with the sky held, the dragon on a scripted orbit and a camera on him.

namespace
{
	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	/** What the title staging changed on the sky, so free flight gets today's sky back. */
	struct FTitleWorldState
	{
		bool bStaged = false;
		bool bSkySaved = false;
		float Hours = 15.5f;
		float DayLength = 48.f;
		float WindSpeed = 600.f;
		bool bAutoWeather = true;
		EDragonWeather Weather = EDragonWeather::Fair;
	};
	FTitleWorldState& TitleState()
	{
		static FTitleWorldState State;
		return State;
	}

	UWorld* FlowWorld(const UDragonUISubsystem& UI)
	{
		if (UWorld* W = UI.GetWorld()) return W;
		return (GEngine && GEngine->GameViewport) ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	ADragonPawn* FlowPawn(UWorld* World)
	{
		return World ? Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(World, 0)) : nullptr;
	}

	UDragonWorldSubsystem* WorldData(UWorld* World)
	{
		UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
		UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		return (WS && WS->IsLoaded()) ? WS : nullptr;
	}

	/** Why the title is skipped this run (nullptr: show it). The reason goes to the log. */
	const TCHAR* WhyNoTitle()
	{
		if (!UDragonUISubsystem::IsSlateUI()) return TEXT("-LegacyHud");
		if (IsRunningCommandlet()) return TEXT("commandlet");
		const TCHAR* Cmd = FCommandLine::Get();
		static const TCHAR* Flags[] = { TEXT("AutoShot"), TEXT("Bench"), TEXT("SkipTitle"), TEXT("UiNavTest") };
		for (const TCHAR* Flag : Flags)
		{
			if (FParse::Param(Cmd, Flag)) return Flag;
		}
		// Anything that asks for a particular game state wants it at once, not a menu in front of it.
		static const TCHAR* Values[] = { TEXT("Story="), TEXT("Saga="), TEXT("LoadSave="), TEXT("LoadDump=") };
		FString Ignored;
		for (const TCHAR* Key : Values)
		{
			if (FParse::Value(Cmd, Key, Ignored)) return Key;
		}
		if (UDragonGameInstance::IsUnattendedRun()) return TEXT("unattended run");
		return nullptr;
	}

	/** "saga1_auto0": the save system's slot naming (DragonCore::Save::SlotName). */
	FString SlotOf(const FDragonSaveHeader& H)
	{
		const TCHAR* Kind = H.Kind == EDragonSaveKind::Rest ? TEXT("rest") : H.Kind == EDragonSaveKind::Manual ? TEXT("manual") : TEXT("auto");
		return FString::Printf(TEXT("saga%d_%s%d"), H.Saga, Kind, H.Index);
	}

	/** The pose a fresh start gets (ADragonGameMode::SpawnDefaultPawnFor): high over the spawn point, facing home. */
	void PlaceAtSpawn(UWorld* World)
	{
		ADragonPawn* Pawn = FlowPawn(World);
		UDragonWorldSubsystem* WS = WorldData(World);
		if (!Pawn || !WS) return;
		float HeightM = 300.f;
		if (const ADragonGameMode* GM = Cast<ADragonGameMode>(World->GetAuthGameMode())) HeightM = GM->SpawnHeightM;
		FVector AtCm = WS->GetSpawn();
		AtCm.Z = HeightM * DragonUnits::M;
		const float Yaw = (WS->GetHome() - AtCm).Rotation().Yaw;
		Pawn->SetScript(ADragonPawn::FDragonScript());
		Pawn->PhotoPose(AtCm / DragonUnits::M, Yaw);
		Pawn->PhotoSpeed(FDragonFlightModel::SPEED_CRUISE);
	}

	/** "Prologue · The Coffer" for a chapter's veil card; empty when the chapter is unknown. */
	FText ChapterHeading(int32 Saga, FName ChapterId)
	{
		TArray<FUiChapterCard> Cards;
		FDragonUIData::ChapterCards(Saga, Cards);
		for (const FUiChapterCard& C : Cards)
		{
			if (ChapterId.IsNone() || C.Id == ChapterId) return FText::Format(Str(TEXT("ui.veil.chapter")), C.Numeral, C.Title);
		}
		return FText::GetEmpty();
	}

	FDragonModalSpec OkModal(FName Id, const TCHAR* TitleKey, const TCHAR* BodyKey)
	{
		FDragonModalSpec M;
		M.Id = Id;
		M.Title = Str(TitleKey);
		M.Body = Str(BodyKey);
		FDragonModalOption Ok;
		Ok.Label = Str(TEXT("ui.fe.ok"));
		Ok.bDefault = true;
		M.Options.Add(Ok);
		return M;
	}

	void StopStoryIfRunning(UWorld* World)
	{
		if (UDragonStoryDirector* SD = UDragonStoryDirector::Get(World))
		{
			if (SD->IsRunning()) SD->StopStory();
		}
	}

	/** Where a load that fails hands the player back. */
	struct FLoadReturn
	{
		bool bFromTitle = true;
		EDragonScreen Screen = EDragonScreen::MainMenu;
		FDragonScreenArgs Args;
	};

	/**
	 * A load the save system refused: what the player came from, under the veil, with an apology.
	 * The veil keeps a screen opened by its Work instead of flying (SDragonVeil).
	 */
	void GiveBack(UWorld* World, const FLoadReturn& Back)
	{
		UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
		if (Back.bFromTitle)
		{
			// The front end is never a saga: nothing must autosave the title orbit into one.
			if (UDragonGameInstance* GI = UDragonGameInstance::Get(World))
			{
				if (GI->GetPlayMode() == EDragonPlayMode::Saga) GI->EndSaga();
			}
			FDragonUIFlow::StageTitleWorld(World);
			if (UI) UI->ResetTo(EDragonScreen::MainMenu);
		}
		else if (UI)
		{
			UI->ResetTo(Back.Screen, Back.Args);
		}
		if (UI) UI->ShowModal(OkModal(TEXT("load_failed"), TEXT("ui.fe.load_failed.title"), TEXT("ui.fe.load_failed.body")));
	}

	/**
	 * Applies a save under the dark. A refused save (ApplySave touches nothing when it refuses) gives
	 * back what the player came from: the front end with the menu, or, from inside a game (Hub ▸
	 * Load, Restart from checkpoint, the Taken card), that same untouched game with its screen. The
	 * title is never staged over a live saga: autosave and the quit save would write the orbit.
	 */
	void ApplyHeldSave(UWorld* World, const TStrongObjectPtr<UDragonSaveGame>& Held, const FString& Slot, const FLoadReturn& Back)
	{
		FDragonUIFlow::LeaveTitleWorld(World);
		UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(World);
		FString Error;
		if (Saves && Held.IsValid() && Saves->ApplySave(Held.Get(), World, &Error))
		{
			UE_LOG(LogDragon, Log, TEXT("[UI] flow: loaded %s"), *Slot);
			return;
		}
		UE_LOG(LogDragon, Warning, TEXT("[UI] flow: load %s failed (%s); back to %s"), *Slot, Error.IsEmpty() ? TEXT("no save system") : *Error,
			Back.bFromTitle ? TEXT("the title") : TEXT("the game"));
		GiveBack(World, Back);
	}

	/** The front end, or the bottom of the stack the load was asked from (the hub, the Taken card). */
	FLoadReturn LoadReturnFor(const UDragonUISubsystem& UI)
	{
		FLoadReturn Back;
		Back.bFromTitle = FDragonUIFlow::IsTitleWorldStaged() || UI.GetStack().Num() == 0;
		if (!Back.bFromTitle)
		{
			const FDragonScreenEntry& Bottom = UI.GetStack()[0];
			Back.Screen = Bottom.Screen;
			Back.Args = Bottom.Args;
		}
		return Back;
	}
}

// ------------------------------------------------------------------------------------------------
// Start-up
// ------------------------------------------------------------------------------------------------

bool FDragonUIFlow::ShouldShowTitle()
{
	return WhyNoTitle() == nullptr;
}

void FDragonUIFlow::Begin(UDragonUISubsystem& UI)
{
	if (const TCHAR* Why = WhyNoTitle())
	{
		// Unattended and scripted runs fly at once: the stack stays None, nothing pauses and the
		// controller keeps its own pointer capture, so -Bench and AutoShot 40-44 cannot move (IMPL_M1C §2.9).
		UE_LOG(LogDragon, Log, TEXT("[UI] flow: straight to flight (%s)"), Why);
		FDragonBootVeil::StopIfPlaying();
		return;
	}
	UE_LOG(LogDragon, Log, TEXT("[UI] flow: boot -> title"));
	UI.Push(EDragonScreen::Boot);
}

// ------------------------------------------------------------------------------------------------
// Front end
// ------------------------------------------------------------------------------------------------

void FDragonUIFlow::Continue(UDragonUISubsystem& UI, int32 Saga)
{
	if (RefuseSampleData(UI)) return;
	const int32 Use = Saga > 0 ? Saga : FDragonUIData::MostRecentSaga();
	UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(FlowWorld(UI));
	const FString Slot = (Saves && Use > 0) ? Saves->FindLatestSlot(Use) : FString();
	if (Slot.IsEmpty())
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] flow: continue found no save (saga %d)"), Use);
		DragonUISfx::Play(&UI, EUiSfx::Deny);
		return;
	}
	LoadSlot(UI, Slot);
}

void FDragonUIFlow::LoadSlot(UDragonUISubsystem& UI, const FString& Slot)
{
	if (RefuseSampleData(UI)) return;
	UWorld* World = FlowWorld(UI);
	UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(World);
	// Read before the veil falls: a missing or foreign file is answered at once, on the menu, with
	// nothing moved. Only the in-place apply happens in the dark.
	UDragonSaveGame* Save = Saves ? Saves->LoadSlot(Slot) : nullptr;
	if (!Save)
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] flow: slot %s could not be read"), *Slot);
		DragonUISfx::Play(&UI, EUiSfx::Deny);
		UI.ShowModal(OkModal(TEXT("load_failed"), TEXT("ui.fe.load_failed.title"), TEXT("ui.fe.load_failed.body")));
		return;
	}
	const TStrongObjectPtr<UDragonSaveGame> Held(Save);
	const FLoadReturn Back = LoadReturnFor(UI);

	FDragonVeilJob Job;
	Job.Work = [Held, Slot, Back](UWorld* W) { ApplyHeldSave(W, Held, Slot, Back); };
	Job.After = EDragonScreen::None;
	UI.RunVeil(MoveTemp(Job));
}

void FDragonUIFlow::NewSaga(UDragonUISubsystem& UI, const FDragonNewSagaChoices& Choices)
{
	// Under -UiFake the free saga was chosen from sample rows: the real one may hold a journey.
	if (RefuseSampleData(UI)) return;
	int32 Saga = Choices.Saga > 0 ? Choices.Saga : FDragonUIData::FirstFreeSaga();
	if (Saga <= 0)
	{
		// New Saga asks which saga to overwrite before it gets here; this only guards a direct call.
		UE_LOG(LogDragon, Warning, TEXT("[UI] flow: new saga with every saga in use and none chosen; using saga 1"));
		Saga = 1;
	}

	// The choices are ordinary settings (they can be changed later in Settings, with no lockout).
	FDragonUISettings::Edit(EDragonSettingsGroup::Gameplay | EDragonSettingsGroup::Hud, [&Choices](FDragonUISettings& S)
	{
		S.Difficulty = Choices.Difficulty;
		S.HuntSight = Choices.Custom[0];
		S.HuntAim = Choices.Custom[1];
		S.HuntGrip = Choices.Custom[2];
		S.HuntPursuit = Choices.Custom[3];
		S.Guidance = Choices.Guidance;
		S.HudMode = Choices.HudMode;
	});
	UE_LOG(LogDragon, Log, TEXT("[UI] flow: new saga %d (hunt %d, guidance %d, hud %d)"), Saga, (int32)Choices.Difficulty, (int32)Choices.Guidance, (int32)Choices.HudMode);

	FDragonVeilJob Job;
	Job.Heading = ChapterHeading(Saga, NAME_None);
	Job.Work = [Saga](UWorld* W)
	{
		LeaveTitleWorld(W);
		// Slots already asked (hold to confirm) when this saga had a journey in it: the old slots
		// go first, so Continue can never find the overwritten saga's last save.
		if (UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(W)) Saves->DeleteSaga(Saga);
		if (UDragonGameInstance* GI = UDragonGameInstance::Get(W)) GI->BeginSaga(Saga, true);
		PlaceAtSpawn(W);
		UDragonStoryDirector* SD = UDragonStoryDirector::Get(W);
		if (!SD) return;
		if (!SD->IsLoaded()) SD->LoadAll();
		const FName Start = DragonBridge::ToName(SD->GetData().StartChapter);
		if (Start.IsNone() || !SD->StartChapter(Start))
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] flow: the story has no start chapter (%s); flying free in saga %d"), *Start.ToString(), Saga);
		}
	};
	Job.After = EDragonScreen::None;
	UI.RunVeil(MoveTemp(Job));
}

void FDragonUIFlow::ReplayChapter(UDragonUISubsystem& UI, FName ChapterId)
{
	if (RefuseSampleData(UI)) return;
	UWorld* World = FlowWorld(UI);
	const UDragonGameInstance* GI = UDragonGameInstance::Get(World);
	const int32 Saga = (GI && GI->GetActiveSaga() > 0) ? GI->GetActiveSaga() : FDragonUIData::MostRecentSaga();
	UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(World);

	// From the front end nothing of the saga is loaded yet: the latest save brings its discoveries,
	// regard and flags, then the chapter starts over them. M1C has no separate replay state, so the
	// replay simply saves nothing (UDragonGameInstance::SetReplayingChapter).
	TStrongObjectPtr<UDragonSaveGame> Held;
	FString Slot;
	const bool bInSaga = GI && GI->GetPlayMode() == EDragonPlayMode::Saga;
	if (!bInSaga && Saves && Saga > 0)
	{
		Slot = Saves->FindLatestSlot(Saga);
		if (!Slot.IsEmpty()) Held.Reset(Saves->LoadSlot(Slot));
	}

	const FLoadReturn Back = LoadReturnFor(UI);
	FDragonVeilJob Job;
	Job.Heading = ChapterHeading(Saga, ChapterId);
	Job.Work = [Held, Slot, Saga, ChapterId, bInSaga, Back](UWorld* W)
	{
		LeaveTitleWorld(W);
		UDragonGameInstance* G = UDragonGameInstance::Get(W);
		UDragonSaveSubsystem* S = UDragonSaveSubsystem::Get(W);
		// The replay starts over a saga, never over a guess: a save that will not apply (a newer
		// build, a bad blob) or a saga with nothing to load stops here with the apology. Falling
		// through would start the chapter in whatever saga the story director picks (a fresh
		// saga 1) or over another saga's leftovers in memory.
		FString Error;
		bool bReady = bInSaga && G && G->GetPlayMode() == EDragonPlayMode::Saga;
		if (!bReady)
		{
			if (Held.IsValid() && S) bReady = S->ApplySave(Held.Get(), W, &Error);
			else Error = Slot.IsEmpty() ? FString::Printf(TEXT("saga %d has no save"), Saga) : FString::Printf(TEXT("%s could not be read"), *Slot);
		}
		if (!bReady)
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] flow: replay of %s refused (%s)"), *ChapterId.ToString(), Error.IsEmpty() ? TEXT("no save system") : *Error);
			GiveBack(W, Back);
			return;
		}
		// SYS_UI §3.6: story choices in a replay do not change the saga. Starting the chapter wipes
		// the story history in memory, so nothing may be saved over the saga's real progress
		// (checkpoints, calm autosave, the quit save) until a save is loaded or the saga ends.
		if (G) G->SetReplayingChapter(true);
		UDragonStoryDirector* SD = UDragonStoryDirector::Get(W);
		if (!SD || !SD->StartChapter(ChapterId))
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] flow: replay of %s did not start"), *ChapterId.ToString());
		}
		else
		{
			UE_LOG(LogDragon, Log, TEXT("[UI] flow: replaying %s in saga %d (from %s)"), *ChapterId.ToString(), Saga, Slot.IsEmpty() ? TEXT("the running saga") : *Slot);
		}
	};
	Job.After = EDragonScreen::None;
	UI.RunVeil(MoveTemp(Job));
}

void FDragonUIFlow::OpenSkies(UDragonUISubsystem& UI)
{
	FDragonVeilJob Job;
	Job.Work = [](UWorld* W)
	{
		LeaveTitleWorld(W);
		StopStoryIfRunning(W);
		if (UDragonGameInstance* GI = UDragonGameInstance::Get(W))
		{
			if (GI->GetPlayMode() == EDragonPlayMode::Saga) GI->EndSaga();
		}
		// Whatever the hunt had going is the left game's (nets, cage, a chase).
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(W)) Hunt->ResetLive(true, false);
		PlaceAtSpawn(W);
		UE_LOG(LogDragon, Log, TEXT("[UI] flow: open skies"));
	};
	Job.After = EDragonScreen::None;
	UI.RunVeil(MoveTemp(Job));
}

// ------------------------------------------------------------------------------------------------
// Hub
// ------------------------------------------------------------------------------------------------

void FDragonUIFlow::QuitToTitle(UDragonUISubsystem& UI)
{
	UWorld* World = FlowWorld(UI);
	const UDragonGameInstance* GI = UDragonGameInstance::Get(World);
	if (GI && GI->IsSavingAllowed())
	{
		// The quit save is gathered now, while the saga is still live; the write and its thumbnail
		// finish on their own while the veil is up.
		if (UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(World))
		{
			if (!Saves->IsSaveBlocked()) Saves->RequestSave(EDragonSaveKind::Auto, EDragonSaveReason::Quit);
		}
	}

	FDragonVeilJob Job;
	Job.bShowRegion = false;
	Job.Work = [](UWorld* W)
	{
		StopStoryIfRunning(W);
		if (UDragonGameInstance* G = UDragonGameInstance::Get(W))
		{
			if (G->GetPlayMode() == EDragonPlayMode::Saga) G->EndSaga();
		}
		StageTitleWorld(W);
		UE_LOG(LogDragon, Log, TEXT("[UI] flow: quit to title"));
	};
	Job.After = EDragonScreen::Title;
	UI.RunVeil(MoveTemp(Job));
}

void FDragonUIFlow::QuitToDesktop(UDragonUISubsystem& UI)
{
	// A last fade to Night rather than a cut; UDragonGameInstance::Shutdown writes the quit save.
	FDragonVeilJob Job;
	Job.bShowRegion = false;
	Job.bWaitForWorld = false;
	Job.MinSeconds = 0.f;
	Job.Work = [](UWorld* W)
	{
		UE_LOG(LogDragon, Log, TEXT("[UI] flow: quit to desktop"));
		UKismetSystemLibrary::QuitGame(W, W ? W->GetFirstPlayerController() : nullptr, EQuitPreference::Quit, false);
	};
	UI.RunVeil(MoveTemp(Job));
}

void FDragonUIFlow::RestartFromCheckpoint(UDragonUISubsystem& UI)
{
	if (RefuseSampleData(UI)) return;
	UWorld* World = FlowWorld(UI);
	const UDragonGameInstance* GI = UDragonGameInstance::Get(World);
	UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(World);
	const int32 Saga = GI ? GI->GetActiveSaga() : 0;
	if (Saves && Saga > 0)
	{
		// ListSaga is newest first: the first Auto header is the latest checkpoint.
		for (const FDragonSaveHeader& H : Saves->ListSaga(Saga))
		{
			if (H.Kind == EDragonSaveKind::Auto)
			{
				LoadSlot(UI, SlotOf(H));
				return;
			}
		}
	}
	UE_LOG(LogDragon, Warning, TEXT("[UI] flow: no checkpoint to restart from (saga %d)"), Saga);
	DragonUISfx::Play(&UI, EUiSfx::Deny);
}

bool FDragonUIFlow::SaveManual(UDragonUISubsystem& UI, int32 Index, const FString& Label, FText* OutWhyNot)
{
	UWorld* World = FlowWorld(UI);
	const UDragonGameInstance* GI = UDragonGameInstance::Get(World);
	UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(World);
	FString Why;
	if (!GI || !Saves) Why = TEXT("no save system");
	else if (!GI->IsSavingAllowed()) Why = TEXT("saving not allowed (no saga, -NoSave or a replayed dump)");
	else if (Saves->IsSaveBlocked(&Why) && Why.IsEmpty()) Why = TEXT("blocked");
	if (Why.IsEmpty())
	{
		if (Saves->RequestSave(EDragonSaveKind::Manual, EDragonSaveReason::Manual, FMath::Clamp(Index, 0, 4), Label))
		{
			DragonUISfx::Play(&UI, EUiSfx::Saved);
			UI.ShowToast(TEXT("saga"), Str(TEXT("ui.fe.saved")), Label.IsEmpty() ? FText::GetEmpty() : FText::FromString(Label));
			return true;
		}
		Why = TEXT("refused by the save system");
	}
	// The save system's reasons are written for the log ("scene playing"); the player gets one plain line.
	UE_LOG(LogDragon, Log, TEXT("[UI] flow: manual save %d refused: %s"), Index, *Why);
	if (OutWhyNot) *OutWhyNot = Str(TEXT("ui.fe.save_blocked"));
	DragonUISfx::Play(&UI, EUiSfx::Deny);
	return false;
}

// ------------------------------------------------------------------------------------------------
// Title world
// ------------------------------------------------------------------------------------------------

void FDragonUIFlow::StageTitleWorld(UWorld* World)
{
	if (!World) return;
	FTitleWorldState& T = TitleState();
	StopStoryIfRunning(World);
	// The title flies over a calm world: no net on him, no cage, no chase left from the game quit.
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) Hunt->ResetLive(true, false);

	float Hour = 19.6f;
	UDragonWorldSubsystem* WS = WorldData(World);
	FVector CentreCm = WS ? WS->GetHome() : FVector::ZeroVector;
	float RadiusM = 1100.f;

	// With a save, the title shows the island he was left on, at the hour he was left.
	if (UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(World))
	{
		const int32 Saga = FDragonUIData::MostRecentSaga();
		const TArray<FDragonSaveHeader> Headers = Saga > 0 ? Saves->ListSaga(Saga) : TArray<FDragonSaveHeader>();
		if (Headers.Num() > 0)
		{
			Hour = FMath::Fmod(FMath::Max(Headers[0].Hours, 0.f), 24.f);
			const FString IslandName = FDragonIds::ToWorldIsland(Headers[0].RegionId);
			if (WS && !IslandName.IsEmpty())
			{
				for (const FDragonIsland& I : WS->GetIslands())
				{
					if (I.Name != IslandName) continue;
					// Circle the island's shore, not its middle: the orbit follows the island's size.
					CentreCm = I.Centre;
					RadiusM = FMath::Clamp((float)(I.Radius / DragonUnits::M), 700.f, 2200.f);
					break;
				}
			}
		}
	}

	if (ADragonSky* Sky = ADragonSky::Get(World))
	{
		if (!T.bSkySaved)
		{
			T.Hours = Sky->Hours;
			T.DayLength = Sky->DayLengthMinutes;
			T.WindSpeed = Sky->WindSpeed;
			T.bAutoWeather = Sky->bAutoWeather;
			T.Weather = Sky->Weather;
			T.bSkySaved = true;
		}
		// The light is held: a title that drifts into night behind the menu reads as a bug.
		Sky->Hours = Hour;
		Sky->DayLengthMinutes = 0.f;
		Sky->bAutoWeather = false;
		Sky->SetWeather(EDragonWeather::Fair, true);
		Sky->WindSpeed = 400.f;   // 4 m/s (the sky's wind is in cm/s)
	}

	ADragonTitleCamera::Begin(World, FVector(CentreCm.X, CentreCm.Y, 0.0) / DragonUnits::M, RadiusM, 140.f);
	T.bStaged = true;
	UE_LOG(LogDragon, Log, TEXT("[UI] title world staged: hour %.1f, orbit (%.0f, %.0f) m r %.0f m"), Hour, CentreCm.X / DragonUnits::M, CentreCm.Y / DragonUnits::M, RadiusM);
}

void FDragonUIFlow::LeaveTitleWorld(UWorld* World)
{
	FTitleWorldState& T = TitleState();
	if (!T.bStaged) return;
	T.bStaged = false;
	if (ADragonTitleCamera* Cam = ADragonTitleCamera::Get(World)) Cam->End(false);
	if (ADragonSky* Sky = World ? ADragonSky::Get(World) : nullptr)
	{
		if (T.bSkySaved)
		{
			// Free flight gets today's sky back; a load or a chapter then sets its own on top.
			Sky->Hours = T.Hours;
			Sky->DayLengthMinutes = T.DayLength;
			Sky->WindSpeed = T.WindSpeed;
			Sky->bAutoWeather = T.bAutoWeather;
			Sky->SetWeather(T.Weather, true);
		}
	}
	UE_LOG(LogDragon, Log, TEXT("[UI] title world left"));
}

bool FDragonUIFlow::IsTitleWorldStaged()
{
	return TitleState().bStaged;
}

// ------------------------------------------------------------------------------------------------
// Helpers
// ------------------------------------------------------------------------------------------------

bool FDragonUIFlow::IsWorldSettled(UWorld* World, double SinceSeconds, float MinSeconds)
{
	if (FPlatformTime::Seconds() - SinceSeconds < MinSeconds) return false;
	if (!World) return true;
	// The photo director's waits (ADragonPhotoDirector::Tick and Busy): vegetation generated
	// around the view, and (editor builds) the shader queue drained enough not to show checkers.
	for (TActorIterator<ADragonScatter> It(World); It; ++It)
	{
		if (It->IsBusy()) return false;
	}
#if WITH_EDITOR
	if (GShaderCompilingManager && GShaderCompilingManager->GetNumRemainingJobs() >= 50) return false;
#endif
	return true;
}

bool FDragonUIFlow::AreSlotsWritable(const UObject* WorldContext)
{
	if (FDragonUIFake::IsOn() || UDragonGameInstance::IsUnattendedRun()) return false;
	const UDragonGameInstance* GI = UDragonGameInstance::Get(WorldContext);
	return GI && !GI->IsNoSave() && !GI->IsReplayingDump();
}

bool FDragonUIFlow::RefuseSampleData(UDragonUISubsystem& UI)
{
	if (!FDragonUIFake::IsOn()) return false;
	UE_LOG(LogDragon, Log, TEXT("[UI] flow: -UiFake rows are samples; nothing is loaded, begun or overwritten"));
	DragonUISfx::Play(&UI, EUiSfx::Deny);
	UI.ShowToast(TEXT("hint"), Str(TEXT("ui.fe.sample_data")), FText::GetEmpty(), 3.f);
	return true;
}

bool FDragonUIFlow::AreDevKeysAllowed(const UObject* WorldContext)
{
#if UE_BUILD_SHIPPING
	return false;
#else
	// ROADMAP C34: the sky cheats stay in Open Skies (and photo mode), never in a saga.
	return !FDragonUIData::IsSagaMode(WorldContext);
#endif
}

FText FDragonUIFlow::LastSavedLine(const UObject* WorldContext)
{
	const UDragonGameInstance* GI = UDragonGameInstance::Get(WorldContext);
	if (!GI || GI->GetPlayMode() != EDragonPlayMode::Saga) return FText::GetEmpty();
	const UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(WorldContext);
	const TArray<FDragonSaveHeader> Headers = Saves ? Saves->ListSaga(GI->GetActiveSaga()) : TArray<FDragonSaveHeader>();
	if (Headers.Num() == 0) return Str(TEXT("ui.fe.never_saved"));
	FFormatNamedArguments Args;
	Args.Add(TEXT("ago"), FDragonUIFormat::Ago(Headers[0].RealDate));
	return FDragonStrings::Format(TEXT("ui.fe.last_saved"), Args);
}
