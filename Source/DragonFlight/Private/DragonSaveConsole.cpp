#include "DragonSaveGame.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "Core/DragonSaveBlob.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Misc/Paths.h"
#include <string>

// Developer console commands for the save system (IMPL_M1AB §4). Not in Shipping: a player saves
// from the menu (M1C), and a dump loader must not ship (it applies any file it is given).

#if !UE_BUILD_SHIPPING

namespace
{
	/** The save subsystem of a game world, or nullptr with a line in the log saying why. */
	UDragonSaveSubsystem* SaveFor(UWorld* World, const TCHAR* Cmd)
	{
		if (!World || !World->IsGameWorld())
		{
			UE_LOG(LogDragon, Warning, TEXT("[Save] %s: only in a running game"), Cmd);
			return nullptr;
		}
		UDragonSaveSubsystem* SS = UDragonSaveSubsystem::Get(World);
		if (!SS) UE_LOG(LogDragon, Warning, TEXT("[Save] %s: no save subsystem (is GameInstanceClass set?)"), Cmd);
		return SS;
	}

	/** Relative paths are taken from the project folder, as "Saved/SaveDump.json" reads. */
	FString ResolvePath(const FString& In)
	{
		FString P = In.TrimQuotes();
		if (FPaths::IsRelative(P)) P = FPaths::ProjectDir() / P;
		return FPaths::ConvertRelativePathToFull(P);
	}

	// DF.Save [auto|rest|manual] [index]
	void SaveCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonSaveSubsystem* SS = SaveFor(World, TEXT("DF.Save"));
		if (!SS) return;
		EDragonSaveKind Kind = EDragonSaveKind::Manual;
		if (Args.Num() > 0)
		{
			DragonCore::Save::SlotKind CK = DragonCore::Save::SlotKind::Manual;
			if (!DragonCore::Save::KindFromName(DragonBridge::ToStd(Args[0].ToLower()), CK))
			{
				UE_LOG(LogDragon, Warning, TEXT("[Save] DF.Save: kind is auto, rest or manual (got '%s')"), *Args[0]);
				return;
			}
			Kind = CK == DragonCore::Save::SlotKind::Auto ? EDragonSaveKind::Auto : (CK == DragonCore::Save::SlotKind::Rest ? EDragonSaveKind::Rest : EDragonSaveKind::Manual);
		}
		// No index: the ring's choice (first empty, else the oldest), for every kind.
		const int32 Index = (Args.Num() > 1 && Args[1].IsNumeric()) ? FCString::Atoi(*Args[1]) : -1;
		const EDragonSaveReason Reason = Kind == EDragonSaveKind::Auto ? EDragonSaveReason::Checkpoint : (Kind == EDragonSaveKind::Rest ? EDragonSaveReason::Rest : EDragonSaveReason::Manual);
		if (SS->RequestSave(Kind, Reason, Index, TEXT("console")))
			UE_LOG(LogDragon, Log, TEXT("[Save] DF.Save: queued (the [Save] wrote line follows when it is on disk)"));
	}

	// DF.Load <slot | saga number>
	void LoadCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonSaveSubsystem* SS = SaveFor(World, TEXT("DF.Load"));
		if (!SS) return;
		if (Args.Num() < 1)
		{
			UE_LOG(LogDragon, Warning, TEXT("[Save] DF.Load <slot>   e.g. DF.Load saga1_auto0, or DF.Load 1 for saga 1's newest"));
			return;
		}
		FString Slot = Args[0];
		if (Slot.IsNumeric())
		{
			const int32 Saga = FCString::Atoi(*Slot);
			Slot = SS->FindLatestSlot(Saga);
			if (Slot.IsEmpty())
			{
				UE_LOG(LogDragon, Warning, TEXT("[Save] DF.Load: saga %d has no saves"), Saga);
				return;
			}
		}
		UDragonSaveGame* Save = SS->LoadSlot(Slot);
		if (!Save)
		{
			UE_LOG(LogDragon, Warning, TEXT("[Save] DF.Load: no save in %s"), *Slot);
			return;
		}
		FString Err;
		SS->ApplySave(Save, World, &Err);   // logs "[Save] loaded ..." or why not
	}

	// DF.SaveDump [path]
	void SaveDumpCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonSaveSubsystem* SS = SaveFor(World, TEXT("DF.SaveDump"));
		if (!SS) return;
		const FString Path = Args.Num() > 0 ? ResolvePath(Args[0]) : FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("SaveDump.json"));
		SS->SaveDumpToFile(World, Path);   // logs the path and size
	}

	// DF.LoadDump <path>
	void LoadDumpCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonSaveSubsystem* SS = SaveFor(World, TEXT("DF.LoadDump"));
		if (!SS) return;
		if (Args.Num() < 1)
		{
			UE_LOG(LogDragon, Warning, TEXT("[Save] DF.LoadDump <path>   (a DF.SaveDump file or an F8 report's save.json)"));
			return;
		}
		// A bare name is looked for in the project, then in Saved/ (where DF.SaveDump writes).
		FString Path = ResolvePath(Args[0]);
		if (!FPaths::FileExists(Path) && FPaths::IsRelative(Args[0].TrimQuotes()))
		{
			const FString InSaved = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / Args[0].TrimQuotes());
			if (FPaths::FileExists(InSaved)) Path = InSaved;
		}
		FString Err;
		SS->LoadDumpFile(Path, World, &Err);   // logs "[Save] loaded ..." or why not
	}

	// DF.SaveList [saga]
	void SaveListCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonSaveSubsystem* SS = SaveFor(World, TEXT("DF.SaveList"));
		if (!SS) return;
		int32 Saga = 0;
		if (Args.Num() > 0 && Args[0].IsNumeric()) Saga = FCString::Atoi(*Args[0]);
		else if (const UDragonGameInstance* GI = UDragonGameInstance::Get(World)) Saga = GI->GetActiveSaga();
		if (Saga == 0) Saga = 1;
		const TArray<FDragonSaveHeader> List = SS->ListSaga(Saga);
		UE_LOG(LogDragon, Log, TEXT("[Save] saga %d: %d saves, newest first"), Saga, List.Num());
		for (const FDragonSaveHeader& H : List)
		{
			const FString Slot = DragonBridge::ToF(DragonCore::Save::SlotName(H.Saga, H.Kind == EDragonSaveKind::Auto ? DragonCore::Save::SlotKind::Auto
				: (H.Kind == EDragonSaveKind::Rest ? DragonCore::Save::SlotKind::Rest : DragonCore::Save::SlotKind::Manual), H.Index));
			UE_LOG(LogDragon, Log, TEXT("[Save]   %s  %s UTC  %s/%s  day %lld %.2f h  play %.0f s  region %s  %s%s  thumb %d B"),
				*Slot, *H.RealDate.ToString(TEXT("%Y-%m-%d %H:%M:%S")), *H.ChapterId.ToString(), *H.BeatId.ToString(),
				static_cast<long long>(H.Day), H.Hours, H.PlaytimeSeconds, *H.RegionId.ToString(),
				H.Label.IsEmpty() ? TEXT("") : TEXT("\""), H.Label.IsEmpty() ? TEXT("") : *(H.Label + TEXT("\"")), H.ThumbnailJpeg.Num());
		}
	}

	// DF.SaveSelfTest: the -SaveSelfTest check in a running game (writes and deletes saga 9).
	void SelfTestCmd(const TArray<FString>& /*Args*/, UWorld* World)
	{
		if (UDragonSaveSubsystem* SS = SaveFor(World, TEXT("DF.SaveSelfTest"))) SS->RunSelfTest(World);
	}

	FAutoConsoleCommandWithWorldAndArgs GSaveCmd(TEXT("DF.Save"),
		TEXT("Save now into the active saga: DF.Save [auto|rest|manual] [index]. Default manual, ring choice."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&SaveCmd));
	FAutoConsoleCommandWithWorldAndArgs GLoadCmd(TEXT("DF.Load"),
		TEXT("Load a slot in place: DF.Load saga1_auto0 (or DF.Load 1 for saga 1's newest save)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&LoadCmd));
	FAutoConsoleCommandWithWorldAndArgs GSaveDumpCmd(TEXT("DF.SaveDump"),
		TEXT("Write the game state as readable JSON: DF.SaveDump [path] (default Saved/SaveDump.json)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&SaveDumpCmd));
	FAutoConsoleCommandWithWorldAndArgs GLoadDumpCmd(TEXT("DF.LoadDump"),
		TEXT("Apply a DF.SaveDump file or an F8 save.json in place: DF.LoadDump <path>."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&LoadDumpCmd));
	FAutoConsoleCommandWithWorldAndArgs GSaveListCmd(TEXT("DF.SaveList"),
		TEXT("List a saga's saves, newest first: DF.SaveList [saga] (default the active saga, else 1)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&SaveListCmd));
	FAutoConsoleCommandWithWorldAndArgs GSelfTestCmd(TEXT("DF.SaveSelfTest"),
		TEXT("Write, read back, compare and delete a save in the test saga (9); logs [Save] SELFTEST PASS/FAIL."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&SelfTestCmd));
}

#endif // !UE_BUILD_SHIPPING
