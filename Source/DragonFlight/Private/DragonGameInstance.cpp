#include "DragonGameInstance.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonNeedsComponent.h"
#include "DragonAtlasSubsystem.h"
#include "DragonPawn.h"
#include "DragonSaveGame.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonJson.h"
#include "Core/DragonSaveBlob.h"
#include "UI/DragonBootVeil.h"
#include "UI/DragonUIFake.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include <string>
#include <vector>

namespace
{
	/**
	 * The game instance behind any context object. Game-instance subsystems and the instance itself
	 * are handled directly: during Shutdown the instance may already have lost its world, and a
	 * world-based lookup would then return nothing.
	 */
	UGameInstance* DragonGI_Find(const UObject* Ctx)
	{
		if (!Ctx) return nullptr;
		if (const UGameInstance* GI = Cast<UGameInstance>(Ctx)) return const_cast<UGameInstance*>(GI);
		if (const UGameInstanceSubsystem* S = Cast<UGameInstanceSubsystem>(Ctx)) return S->GetGameInstance();
		UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
		return W ? W->GetGameInstance() : nullptr;
	}

	/**
	 * A -LoadDump= path as typed. Relative paths are tried against the project, Saved/ and the
	 * directory the game was launched from, because UE's own relative base is the binary's folder,
	 * which nobody means when they type "Saved/SaveDump.json".
	 */
	FString DragonGI_ResolveDumpPath(const FString& Arg)
	{
		if (!FPaths::IsRelative(Arg)) return Arg;
		const FString Candidates[] = {
			FPaths::ProjectDir() / Arg,
			FPaths::ProjectSavedDir() / Arg,
			FPaths::LaunchDir() / Arg,
		};
		for (const FString& C : Candidates)
		{
			const FString Full = FPaths::ConvertRelativePathToFull(C);
			if (FPaths::FileExists(Full)) return Full;
		}
		return FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / Arg);
	}
}

// --- lifetime ------------------------------------------------------------------------------------

void UDragonGameInstance::Init()
{
	// Subsystems (world state, save, story) are created inside Super::Init; everything below needs them.
	Super::Init();
	// The boot veil (MoviePlayer loading screen) covers the map load; the in-game Boot screen takes over.
	FDragonBootVeil::Install(this);

	const TCHAR* Cmd = FCommandLine::Get();
	bNoSave = FParse::Param(Cmd, TEXT("NoSave"));
	bAutoplay = FParse::Param(Cmd, TEXT("StoryAutoplay"));

	int32 SagaArg = 0;
	const bool bSagaArg = FParse::Value(Cmd, TEXT("Saga="), SagaArg);
	FString StoryArg, SlotArg, DumpArg;
	FParse::Value(Cmd, TEXT("Story="), StoryArg);
	FParse::Value(Cmd, TEXT("LoadSave="), SlotArg);
	FParse::Value(Cmd, TEXT("LoadDump="), DumpArg);

	// Nothing asked for: free flight, exactly as before this game instance existed.
	if (!bSagaArg && StoryArg.IsEmpty() && SlotArg.IsEmpty() && DumpArg.IsEmpty())
	{
		if (bAutoplay) UE_LOG(LogDragon, Warning, TEXT("[Saga] -StoryAutoplay without -Story=: nothing to autoplay until a chapter starts"));
		return;
	}

	UE_LOG(LogDragon, Log, TEXT("[Saga] boot saga=%s story=%s loadSave=%s loadDump=%s autoplay=%d nosave=%d"),
		bSagaArg ? *FString::FromInt(SagaArg) : TEXT("-"), StoryArg.IsEmpty() ? TEXT("-") : *StoryArg,
		SlotArg.IsEmpty() ? TEXT("-") : *SlotArg, DumpArg.IsEmpty() ? TEXT("-") : *DumpArg, bAutoplay ? 1 : 0, bNoSave ? 1 : 0);

	// Which saga: -Saga= wins; else the -LoadSave slot's own saga; else saga 1 when a chapter is
	// asked for. A -LoadDump alone takes its saga from the dump's header in ApplySave (saga 0, a
	// free-flight F8 dump, stays in free flight).
	int32 Saga = 0;
	if (bSagaArg)
	{
		if (DragonCore::Save::IsValidSaga(SagaArg)) Saga = SagaArg;
		else UE_LOG(LogDragon, Warning, TEXT("[Saga] -Saga=%d ignored: sagas are 1..%d (or %d for tests)"), SagaArg, DragonCore::Save::MaxSaga, DragonCore::Save::TestSaga);
	}
	if (Saga == 0 && !SlotArg.IsEmpty())
	{
		int SlotSaga = 0, SlotIndex = 0;
		DragonCore::Save::SlotKind ParsedKind = DragonCore::Save::SlotKind::Auto;
		if (DragonCore::Save::ParseSlotName(DragonBridge::ToStd(SlotArg), SlotSaga, ParsedKind, SlotIndex) && DragonCore::Save::IsValidSaga(SlotSaga)) Saga = SlotSaga;
	}
	if (Saga == 0 && !StoryArg.IsEmpty()) Saga = 1;
	// A load continues its saga (ApplySave restores the state); only a bare -Saga=/-Story= starts fresh.
	if (Saga != 0) BeginSaga(Saga, SlotArg.IsEmpty() && DumpArg.IsEmpty());

	if (!StoryArg.IsEmpty()) SetPendingChapter(FName(*StoryArg));

	// The save to apply when the world starts. ADragonGameMode spawns him at its pose; ApplyPending
	// then sets the rest. Reading the file here (before any world) keeps the spawn exact.
	UDragonSaveSubsystem* SaveSys = GetSubsystem<UDragonSaveSubsystem>();
	if (!SlotArg.IsEmpty())
	{
		if (!DumpArg.IsEmpty()) UE_LOG(LogDragon, Warning, TEXT("[Save] both -LoadSave= and -LoadDump= given: using the slot %s"), *SlotArg);
		UDragonSaveGame* S = SaveSys ? SaveSys->LoadSlot(SlotArg) : nullptr;
		if (S)
		{
			SetPendingSave(S);
			UE_LOG(LogDragon, Log, TEXT("[Save] pending slot=%s"), *SlotArg);
		}
		else UE_LOG(LogDragon, Warning, TEXT("[Save] -LoadSave=%s: no such save (or not ours); starting without it"), *SlotArg);
	}
	else if (!DumpArg.IsEmpty())
	{
		const FString Path = DragonGI_ResolveDumpPath(DumpArg);
		FString Text, Error;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogDragon, Warning, TEXT("[Save] -LoadDump=%s: cannot read %s; starting without it"), *DumpArg, *Path);
		}
		else if (UDragonSaveGame* S = UDragonSaveGame::FromDumpJson(Text, this, &Error))
		{
			SetPendingSave(S);
			UE_LOG(LogDragon, Log, TEXT("[Save] pending dump=%s"), *Path);
		}
		else UE_LOG(LogDragon, Warning, TEXT("[Save] -LoadDump=%s: %s; starting without it"), *Path, *Error);
	}
}

void UDragonGameInstance::Shutdown()
{
	FDragonBootVeil::Uninstall();
	// The quit save runs before Super::Shutdown, which deinitialises the subsystems it needs.
	FString Why;
	UWorld* World = GetWorld();
	UDragonSaveSubsystem* SaveSys = GetSubsystem<UDragonSaveSubsystem>();
	if (Mode != EDragonPlayMode::Saga || ActiveSaga == 0) Why = TEXT("no saga");
	else if (bNoSave) Why = TEXT("-NoSave");
	else if (bReplayingDump) Why = TEXT("replaying a dump");
	else if (bReplayingChapter) Why = TEXT("replaying a chapter");
	else if (FDragonUIFake::IsOn()) Why = TEXT("-UiFake");
	else if (IsUnattendedRun()) Why = TEXT("unattended run");
	else if (!World || !World->IsGameWorld()) Why = TEXT("world already gone");
	else if (!Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(World, 0))) Why = TEXT("no dragon");
	else if (!SaveSys) Why = TEXT("no save subsystem");
	else
	{
		// A scene, a beat change: the same rules as every other save.
		FString Blocked;
		if (SaveSys->IsSaveBlocked(&Blocked)) Why = Blocked.IsEmpty() ? FString(TEXT("blocked")) : Blocked;
	}

	if (!Why.IsEmpty())
	{
		// Free flight is the common case and not worth a line; anything else says why it did not save.
		if (Mode == EDragonPlayMode::Saga) UE_LOG(LogDragon, Log, TEXT("[Save] quit save skipped (%s)"), *Why);
	}
	else
	{
		// The auto ring's next slot, chosen the same way RequestSave chooses: first empty, else oldest.
		const int32 RingN = DragonCore::Save::RingSize(DragonCore::Save::SlotKind::Auto);
		std::vector<int64_t> Stamps(static_cast<size_t>(RingN), 0);
		for (const FDragonSaveHeader& H : SaveSys->ListSaga(ActiveSaga))
			if (H.Kind == EDragonSaveKind::Auto && H.Index >= 0 && H.Index < RingN)
				Stamps[static_cast<size_t>(H.Index)] = FMath::Max<int64>(1, H.RealDate.ToUnixTimestamp());
		const int32 Index = DragonCore::Save::NextRingIndex(Stamps);
		const FString Slot = DragonBridge::ToF(DragonCore::Save::SlotName(ActiveSaga, DragonCore::Save::SlotKind::Auto, Index));

		const double T0 = FPlatformTime::Seconds();
		int32 Bytes = 0;
		UDragonSaveGame* S = SaveSys->BuildSave(World, ActiveSaga, EDragonSaveKind::Auto, Index, EDragonSaveReason::Quit);
		const bool bOk = S && SaveSys->WriteSync(S, Slot, &Bytes);
		const double Ms = (FPlatformTime::Seconds() - T0) * 1000.0;
		if (bOk) { UE_LOG(LogDragon, Log, TEXT("[Save] quit save slot=%s bytes=%d ms=%.1f"), *Slot, Bytes, Ms); }
		else UE_LOG(LogDragon, Warning, TEXT("[Save] quit save FAILED slot=%s"), *Slot);
	}

	PendingSave = nullptr;
	Super::Shutdown();
}

UDragonGameInstance* UDragonGameInstance::Get(const UObject* WorldContext)
{
	return Cast<UDragonGameInstance>(DragonGI_Find(WorldContext));
}

// --- world start ---------------------------------------------------------------------------------

void UDragonGameInstance::OnWorldStarted(UWorld* World)
{
	if (!World || !World->IsGameWorld()) return;

	// -AutoShot / -Bench without a saga: the gallery must render exactly what it did before M1A,
	// so nothing here may touch the sky, the dragon or the story.
	if (IsUnattendedRun())
	{
		bBootReady = true;
		return;
	}

	// 1. The sky: the calendar (only when a chapter is set) and any held weather.
	if (UDragonWorldStateSubsystem* WS = GetSubsystem<UDragonWorldStateSubsystem>()) WS->OnWorldStarted(World);

	// 2. The pending save, in place: sky, regard, flags, the dragon's exact pose, the story's beat.
	if (UDragonSaveSubsystem* SaveSys = GetSubsystem<UDragonSaveSubsystem>()) SaveSys->ApplyPending(World);

	// 3. The story. The director is always told about the new world (it re-binds its adapters to it),
	// but it only STARTS something when a chapter is pending; a resumed story keeps running. When a
	// save resumed a story and -Story= also asked for a chapter, the explicit chapter wins (logged).
	if (UDragonStoryDirector* SD = GetSubsystem<UDragonStoryDirector>())
	{
		if (SD->IsRunning() && !PendingChapter.IsNone())
			UE_LOG(LogDragon, Log, TEXT("[Story] the loaded save resumed %s; starting the requested chapter %s instead"), *SD->GetChapterId().ToString(), *PendingChapter.ToString());
		SD->OnWorldStarted(World);
	}

	bBootReady = true;
}

// --- mode and saga -------------------------------------------------------------------------------

void UDragonGameInstance::BeginSaga(int32 Saga, bool bFresh)
{
	if (!DragonCore::Save::IsValidSaga(Saga))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Saga] BeginSaga(%d) ignored: not a saga number"), Saga);
		return;
	}
	const bool bChanged = Mode != EDragonPlayMode::Saga || ActiveSaga != Saga;
	Mode = EDragonPlayMode::Saga;
	ActiveSaga = Saga;
	if (bFresh)
	{
		SetReplayingDump(false);   // a new saga is this machine's own play
		SetReplayingChapter(false);
		if (UDragonWorldStateSubsystem* WS = GetSubsystem<UDragonWorldStateSubsystem>()) WS->ResetForNewSaga();
		// M3: a new saga starts a blank charcoal chart (Mór has not inked it yet).
		if (UDragonAtlasSubsystem* Atlas = GetSubsystem<UDragonAtlasSubsystem>()) Atlas->ResetForNewSaga();
		// The same world goes on (no level travel): the hunt's record (captures, escapes, camps scouted,
		// rack stock) and anything live of it belong to the game before this one.
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(GetWorld())) Hunt->ResetLive(true, true);
		// M4: a fresh dragon (fed, rested, dry).
		if (UDragonNeedsComponent* Needs = UDragonNeedsComponent::Get(GetWorld())) Needs->ResetForNewSaga();
	}
	if (bChanged || bFresh) UE_LOG(LogDragon, Log, TEXT("[Saga] begin saga=%d fresh=%d"), Saga, bFresh ? 1 : 0);
}

void UDragonGameInstance::EndSaga()
{
	if (Mode == EDragonPlayMode::FreeFlight && ActiveSaga == 0) return;
	UE_LOG(LogDragon, Log, TEXT("[Saga] end saga=%d: free flight"), ActiveSaga);
	SetReplayingChapter(false);
	Mode = EDragonPlayMode::FreeFlight;
	ActiveSaga = 0;
	if (UDragonWorldStateSubsystem* WS = GetSubsystem<UDragonWorldStateSubsystem>())
	{
		// Free flight owns the sky again: its own declination, its own weather and clock.
		WS->SetChapter(NAME_None);
		if (WS->IsWeatherLocked()) WS->UnlockWeather();
		if (WS->IsClockHeld()) WS->HoldClock(false);
	}
}

bool UDragonGameInstance::IsSavingAllowed() const
{
	// -UiFake's sample rows carry real slot names: nothing may be saved while they are shown.
	return !bNoSave && !bReplayingDump && !bReplayingChapter && !IsUnattendedRun() && !FDragonUIFake::IsOn() && Mode == EDragonPlayMode::Saga && DragonCore::Save::IsValidSaga(ActiveSaga);
}

void UDragonGameInstance::SetReplayingDump(bool bOn)
{
	if (bReplayingDump == bOn) return;
	bReplayingDump = bOn;
	UE_LOG(LogDragon, Log, TEXT("[Save] %s"), bOn ? TEXT("replaying a dump: saving is off for this run (this machine's saga slots stay as they are)") : TEXT("dump replay over: saving follows the usual rules again"));
}

void UDragonGameInstance::SetReplayingChapter(bool bOn)
{
	if (bReplayingChapter == bOn) return;
	bReplayingChapter = bOn;
	UE_LOG(LogDragon, Log, TEXT("[Save] %s"), bOn ? TEXT("replaying a chapter: saving is off until a save is loaded or the saga ends (the saga's slots stay as they are)") : TEXT("chapter replay over: saving follows the usual rules again"));
}

// --- pending -------------------------------------------------------------------------------------

void UDragonGameInstance::SetPendingSave(UDragonSaveGame* Save)
{
	PendingSave = Save;
}

bool UDragonGameInstance::GetPendingPose(FVector& OutPosM, float& OutYawDeg, bool& bOutGrounded) const
{
	if (!PendingSave) return false;
	DragonCore::Json J;
	FString Error;
	if (!PendingSave->GetBlob(FName(DragonCore::Save::KeyWorld), J, &Error))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] pending save: no usable World blob (%s); spawning at the default start"), *Error);
		return false;
	}
	DragonCore::Save::WorldStateData Data;
	std::string Err;
	if (!DragonCore::Save::WorldStateData::FromJson(J, Data, &Err))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] pending save: World blob unreadable (%s); spawning at the default start"), *DragonBridge::ToF(Err));
		return false;
	}
	if (!Data.bHasPose) return false;
	OutPosM = DragonBridge::ToFVector(Data.Pose.PosM);
	OutYawDeg = static_cast<float>(Data.Pose.YawDeg);
	bOutGrounded = Data.Pose.bGrounded;
	return true;
}

bool UDragonGameInstance::IsUnattendedRun()
{
	// The command line never changes, so this is worked out once.
	static const bool bUnattended = []()
	{
		const TCHAR* Cmd = FCommandLine::Get();
		if (!FParse::Param(Cmd, TEXT("AutoShot")) && !FParse::Param(Cmd, TEXT("Bench"))) return false;
		FString V;
		const bool bAsked = FParse::Value(Cmd, TEXT("Saga="), V) || FParse::Value(Cmd, TEXT("Story="), V)
			|| FParse::Value(Cmd, TEXT("LoadSave="), V) || FParse::Value(Cmd, TEXT("LoadDump="), V);
		return !bAsked;
	}();
	return bUnattended;
}
