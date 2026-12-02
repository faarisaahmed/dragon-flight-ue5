#include "DragonSaveGame.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonDialogue.h"
#include "DragonGameInstance.h"
#include "DragonHuntSubsystem.h"
#include "DragonAtlasSubsystem.h"
#include "DragonNeedsComponent.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "DragonReport.h"
#include "DragonSceneDirector.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "Async/Async.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Stats/Stats.h"
#include "UObject/Package.h"
#include "UnrealClient.h"
#include <string>
#include <vector>

// The save file and the save pipeline (IMPL_M1AB §4). The blob schemas and their migrations are
// UE-free (Core/DragonSaveBlob.h, unit-tested on the dev Mac); this file is the UE side: the
// container, the slots, the thread-pool write, the thumbnail and applying a save in place.

namespace DFSave = DragonCore::Save;

namespace
{
	constexpr int32 ThumbW = 480;
	constexpr int32 ThumbH = 270;
	constexpr int32 ThumbQuality = 80;
	/** A thumbnail that has not arrived after this long is skipped: a save never waits on the renderer. */
	constexpr double ThumbTimeoutS = 1.0;
	/** SYS_UI §5.9: the knot shows for at least this long, so a fast write still reads as "saved". */
	constexpr double KnotHoldS = 1.2;
	/**
	 * Farther than this from the nearest island the header names no region ("over open sea"). The
	 * Load list says "Vardey" for a save made just off its coast, which is what the player means.
	 */
	constexpr double RegionMaxCm = 3000.0 * DragonUnits::M;
	/** SlotStamps row length: the largest ring (rest and manual have 5). */
	constexpr int32 StampStride = 5;

	const EDragonSaveKind AllKinds[3] = { EDragonSaveKind::Auto, EDragonSaveKind::Rest, EDragonSaveKind::Manual };

	DFSave::SlotKind ToCoreKind(EDragonSaveKind Kind)
	{
		switch (Kind)
		{
		case EDragonSaveKind::Rest: return DFSave::SlotKind::Rest;
		case EDragonSaveKind::Manual: return DFSave::SlotKind::Manual;
		default: return DFSave::SlotKind::Auto;
		}
	}

	EDragonSaveKind FromCoreKind(DFSave::SlotKind Kind)
	{
		switch (Kind)
		{
		case DFSave::SlotKind::Rest: return EDragonSaveKind::Rest;
		case DFSave::SlotKind::Manual: return EDragonSaveKind::Manual;
		default: return EDragonSaveKind::Auto;
		}
	}

	FString KindStr(EDragonSaveKind Kind)
	{
		return DragonBridge::ToF(std::string(DFSave::KindName(ToCoreKind(Kind))));
	}

	int32 RingOf(EDragonSaveKind Kind) { return DFSave::RingSize(ToCoreKind(Kind)); }

	/** The header's reason as text: the same words as HeaderData::Reason and the log lines. */
	const char* ReasonNameA(EDragonSaveReason Reason)
	{
		switch (Reason)
		{
		case EDragonSaveReason::Checkpoint: return "checkpoint";
		case EDragonSaveReason::Calm: return "calm";
		case EDragonSaveReason::Rest: return "rest";
		case EDragonSaveReason::Manual: return "manual";
		case EDragonSaveReason::Quit: return "quit";
		case EDragonSaveReason::Test: return "test";
		case EDragonSaveReason::Dump: return "dump";
		}
		return "checkpoint";
	}

	FString ReasonStr(EDragonSaveReason Reason) { return DragonBridge::ToF(std::string(ReasonNameA(Reason))); }

	bool ReasonFromName(const std::string& Name, EDragonSaveReason& Out)
	{
		for (uint8 i = 0; i <= static_cast<uint8>(EDragonSaveReason::Dump); ++i)
		{
			if (Name == ReasonNameA(static_cast<EDragonSaveReason>(i)))
			{
				Out = static_cast<EDragonSaveReason>(i);
				return true;
			}
		}
		return false;
	}

	FString SlotStr(int32 Saga, EDragonSaveKind Kind, int32 Index)
	{
		return DragonBridge::ToF(DFSave::SlotName(Saga, ToCoreKind(Kind), Index));
	}

	FName BlobKey(const char* Key) { return FName(Key); }

	bool IsTelemetry()
	{
		static const bool bOn = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));
		return bOn;
	}

	/** The build id never changes during a run; DragonReport::BuildId reads a file, so read it once. */
	const FString& CachedBuildId()
	{
		static const FString Id = DragonReport::BuildId();
		return Id;
	}

	ADragonPawn* FindDragon(UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	/**
	 * Screenshot -> 480x270 JPEG, on a thread-pool thread. A centred 16:9 crop (the window may be
	 * any shape), box-filtered down: each thumbnail pixel averages the source pixels under it, so
	 * thin lines (masts, the horizon) do not shimmer the way a nearest-pixel pick would.
	 */
	TArray<uint8> EncodeThumbnail(IImageWrapperModule* IW, const TArray<FColor>& Src, int32 W, int32 H)
	{
		if (!IW || W <= 0 || H <= 0 || Src.Num() < W * H) return TArray<uint8>();
		int32 CW = W, CH = H;
		if (static_cast<int64>(W) * 9 > static_cast<int64>(H) * 16) CW = FMath::Max(1, H * 16 / 9);
		else CH = FMath::Max(1, W * 9 / 16);
		const int32 X0 = (W - CW) / 2, Y0 = (H - CH) / 2;

		TArray<FColor> Dst;
		Dst.SetNumUninitialized(ThumbW * ThumbH);
		for (int32 y = 0; y < ThumbH; ++y)
		{
			const int32 SY0 = Y0 + static_cast<int32>(static_cast<int64>(y) * CH / ThumbH);
			const int32 SY1 = FMath::Max(SY0 + 1, Y0 + static_cast<int32>(static_cast<int64>(y + 1) * CH / ThumbH));
			for (int32 x = 0; x < ThumbW; ++x)
			{
				const int32 SX0 = X0 + static_cast<int32>(static_cast<int64>(x) * CW / ThumbW);
				const int32 SX1 = FMath::Max(SX0 + 1, X0 + static_cast<int32>(static_cast<int64>(x + 1) * CW / ThumbW));
				uint32 R = 0, G = 0, B = 0, N = 0;
				for (int32 sy = SY0; sy < SY1 && sy < H; ++sy)
				{
					const FColor* Row = Src.GetData() + static_cast<int64>(sy) * W;
					for (int32 sx = SX0; sx < SX1 && sx < W; ++sx)
					{
						R += Row[sx].R; G += Row[sx].G; B += Row[sx].B; ++N;
					}
				}
				N = FMath::Max<uint32>(N, 1);
				Dst[y * ThumbW + x] = FColor(static_cast<uint8>(R / N), static_cast<uint8>(G / N), static_cast<uint8>(B / N), 255);
			}
		}

		TSharedPtr<IImageWrapper> Jpg = IW->CreateImageWrapper(EImageFormat::JPEG);
		if (!Jpg.IsValid() || !Jpg->SetRaw(Dst.GetData(), Dst.Num() * sizeof(FColor), ThumbW, ThumbH, ERGBFormat::BGRA, 8)) return TArray<uint8>();
		const TArray64<uint8> Data64 = Jpg->GetCompressed(ThumbQuality);
		return TArray<uint8>(Data64.GetData(), static_cast<int32>(Data64.Num()));
	}

	/** Byte-for-byte equality of two saves (header, thumbnail, every blob's version and text). */
	bool SameSave(const UDragonSaveGame& A, const UDragonSaveGame& B, FString& OutWhy)
	{
		if (A.FileVersion != B.FileVersion) { OutWhy = FString::Printf(TEXT("fileVersion %d vs %d"), A.FileVersion, B.FileVersion); return false; }
		if (!(A.Header.ToCore() == B.Header.ToCore())) { OutWhy = TEXT("header differs"); return false; }
		if (A.Header.RealDate != B.Header.RealDate) { OutWhy = TEXT("real date differs"); return false; }
		if (A.Header.ThumbnailJpeg != B.Header.ThumbnailJpeg) { OutWhy = TEXT("thumbnail differs"); return false; }
		if (A.Blobs.Num() != B.Blobs.Num()) { OutWhy = FString::Printf(TEXT("%d blobs vs %d"), A.Blobs.Num(), B.Blobs.Num()); return false; }
		for (const TPair<FName, FDragonSaveBlob>& P : A.Blobs)
		{
			const FDragonSaveBlob* O = B.Blobs.Find(P.Key);
			if (!O || O->Version != P.Value.Version || !O->Json.Equals(P.Value.Json, ESearchCase::CaseSensitive))
			{
				OutWhy = FString::Printf(TEXT("blob %s differs"), *P.Key.ToString());
				return false;
			}
		}
		return true;
	}

	struct FFoundSlot
	{
		FString Slot;
		FDragonSaveHeader Header;
	};

	/** Every readable slot of a saga, newest first. Loads each file: menus and the console, never per frame. */
	TArray<FFoundSlot> FindSlots(const UDragonSaveSubsystem& SS, int32 Saga)
	{
		TArray<FFoundSlot> Out;
		if (!DFSave::IsValidSaga(Saga)) return Out;
		for (EDragonSaveKind Kind : AllKinds)
		{
			for (int32 i = 0; i < RingOf(Kind); ++i)
			{
				const FString Slot = SlotStr(Saga, Kind, i);
				if (const UDragonSaveGame* S = SS.LoadSlot(Slot)) Out.Add(FFoundSlot{ Slot, S->Header });
			}
		}
		Out.StableSort([](const FFoundSlot& A, const FFoundSlot& B) { return A.Header.RealDate > B.Header.RealDate; });
		return Out;
	}
}

// --- FDragonSaveHeader --------------------------------------------------------------------------

DragonCore::Save::HeaderData FDragonSaveHeader::ToCore() const
{
	DFSave::HeaderData H;
	H.Saga = Saga;
	H.Kind = DFSave::KindName(ToCoreKind(Kind));
	H.Index = Index;
	H.Reason = ReasonNameA(Reason);
	H.Label = DragonBridge::ToStd(Label);
	H.ChapterId = DragonBridge::ToStd(ChapterId);
	H.BeatId = DragonBridge::ToStd(BeatId);
	H.ChapterTitle = DragonBridge::ToStd(ChapterTitle);
	H.RegionId = DragonBridge::ToStd(RegionId);
	H.Day = Day;
	H.Hours = Hours;
	H.PlaytimeS = PlaytimeSeconds;
	H.UnixTime = RealDate.ToUnixTimestamp();
	H.Difficulty = DragonBridge::ToStd(Difficulty);
	H.CompletionPct = CompletionPct;
	H.BuildId = DragonBridge::ToStd(BuildId);
	H.SavedFileVersion = DFSave::FileVersion;
	return H;
}

void FDragonSaveHeader::FromCore(const DragonCore::Save::HeaderData& In)
{
	Saga = In.Saga;
	DFSave::SlotKind CK = DFSave::SlotKind::Auto;
	if (!DFSave::KindFromName(In.Kind, CK))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] header: unknown kind '%s', read as auto"), *DragonBridge::ToF(In.Kind));
	}
	Kind = FromCoreKind(CK);
	Index = In.Index;
	if (!ReasonFromName(In.Reason, Reason))
	{
		// An empty or future reason only affects the Load list's wording: not worth refusing a save.
		Reason = EDragonSaveReason::Checkpoint;
	}
	Label = DragonBridge::ToF(In.Label);
	ChapterId = DragonBridge::ToName(In.ChapterId);
	BeatId = DragonBridge::ToName(In.BeatId);
	ChapterTitle = DragonBridge::ToF(In.ChapterTitle);
	RegionId = DragonBridge::ToName(In.RegionId);
	Day = In.Day;
	Hours = static_cast<float>(In.Hours);
	PlaytimeSeconds = static_cast<float>(In.PlaytimeS);
	RealDate = FDateTime::FromUnixTimestamp(In.UnixTime);
	Difficulty = DragonBridge::ToF(In.Difficulty);
	CompletionPct = static_cast<float>(In.CompletionPct);
	BuildId = DragonBridge::ToF(In.BuildId);
}

// --- UDragonSaveGame ----------------------------------------------------------------------------

void UDragonSaveGame::SetBlob(FName Key, const DragonCore::Json& J)
{
	FDragonSaveBlob& B = Blobs.FindOrAdd(Key);
	B.Version = DFSave::CurrentVersion(DragonBridge::ToStd(Key));
	B.Json = DragonBridge::ToF(J.Dump());
}

bool UDragonSaveGame::GetBlob(FName Key, DragonCore::Json& Out, FString* OutError) const
{
	Out = DragonCore::Json();
	auto Fail = [&](const FString& Why)
	{
		if (OutError) *OutError = Key.ToString() + TEXT(": ") + Why;
		return false;
	};
	const FDragonSaveBlob* B = Blobs.Find(Key);
	if (!B) return Fail(TEXT("missing"));

	std::string Err;
	DragonCore::Json J;
	if (!DragonCore::Json::Parse(DragonBridge::ToStd(B->Json), J, &Err))
		return Fail(TEXT("unreadable JSON: ") + DragonBridge::ToF(Err));
	// Upgrade works on a copy of the version: the stored blob stays as it was read (GetBlob is const,
	// and a second read must give the same answer).
	int Version = B->Version;
	if (!DFSave::Upgrade(DragonBridge::ToStd(Key), Version, J, &Err))
		return Fail(FString::Printf(TEXT("version %d cannot be read by this build (%s)"), B->Version, *DragonBridge::ToF(Err)));
	Out = MoveTemp(J);
	return true;
}

FString UDragonSaveGame::ToDumpJson(bool bPretty) const
{
	DFSave::DumpData D;
	D.Header = Header.ToCore();
	D.Header.SavedFileVersion = FileVersion;
	for (const TPair<FName, FDragonSaveBlob>& P : Blobs)
	{
		DFSave::BlobText T;
		T.Version = P.Value.Version;
		T.JsonText = DragonBridge::ToStd(P.Value.Json);
		D.Blobs[DragonBridge::ToStd(P.Key)] = T;
	}
	return DragonBridge::ToF(DFSave::WriteDump(D, bPretty));
}

UDragonSaveGame* UDragonSaveGame::FromDumpJson(const FString& Text, UObject* Outer, FString* OutError)
{
	DFSave::DumpData D;
	std::string Err;
	if (!DFSave::ReadDump(DragonBridge::ToStd(Text), D, &Err))
	{
		if (OutError) *OutError = TEXT("not a save dump: ") + DragonBridge::ToF(Err);
		return nullptr;
	}
	UDragonSaveGame* S = NewObject<UDragonSaveGame>(Outer ? Outer : GetTransientPackage());
	// The dump's fileVersion names the build that wrote it; the object is this build's container.
	S->FileVersion = DFSave::FileVersion;
	S->Header.FromCore(D.Header);
	for (const auto& KV : D.Blobs)
	{
		FDragonSaveBlob B;
		B.Version = KV.second.Version;
		B.Json = DragonBridge::ToF(KV.second.JsonText);
		S->Blobs.Add(DragonBridge::ToName(KV.first), B);
	}
	return S;
}

// --- UDragonSaveSubsystem: lifetime -------------------------------------------------------------

UDragonSaveSubsystem* UDragonSaveSubsystem::Get(const UObject* WorldContext)
{
	if (!WorldContext) return nullptr;
	const UGameInstance* GI = Cast<UGameInstance>(WorldContext);
	if (!GI)
	{
		if (const UGameInstanceSubsystem* Sub = Cast<UGameInstanceSubsystem>(WorldContext)) GI = Sub->GetGameInstance();
	}
	if (!GI && GEngine)
	{
		const UWorld* World = GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull);
		GI = World ? World->GetGameInstance() : nullptr;
	}
	return GI ? GI->GetSubsystem<UDragonSaveSubsystem>() : nullptr;
}

void UDragonSaveSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	CalmTimer = 0.f;
	StampSaga = 0;
	SlotStamps.Init(0, 3 * StampStride);
	bSelfTestPending = FParse::Param(FCommandLine::Get(), TEXT("SaveSelfTest"));
	// The game instance may already know its saga (-Saga= read before its subsystems): scan now,
	// so the first checkpoint does not pay for it. Otherwise Tick scans when a saga begins.
	if (const UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance()))
	{
		if (DFSave::IsValidSaga(GI->GetActiveSaga())) ScanStamps(GI->GetActiveSaga());
	}
}

void UDragonSaveSubsystem::Deinitialize()
{
	EndThumbnailHook();
	bCapturing = false;
	ThumbDone = nullptr;
	// A write still on its way to disk finishes first (the process may be about to exit). Its
	// completion message to the game thread then finds no InFlight and does nothing.
	if (WriteFuture.IsValid())
	{
		WriteFuture.Wait();
		UE_LOG(LogDragon, Log, TEXT("[Save] write to %s finished during shutdown"), *InFlightSlot);
	}
	else if (UDragonSaveGame* Pending = InFlight)
	{
		// Still at its thumbnail (up to ThumbTimeoutS). RequestSave told the player it was saved, so
		// it goes to disk without the picture, unless the quit save just made it pointless.
		const FString Slot = InFlightSlot;
		InFlight = nullptr;
		InFlightSlot.Reset();
		if (bHasLastSync && IsSupersededBy(Pending, Slot, LastSyncSaga, LastSyncDate, LastSyncSlot))
		{
			UE_LOG(LogDragon, Log, TEXT("[Save] the save to %s (still at its thumbnail) is superseded by %s"), *Slot, *LastSyncSlot);
		}
		else
		{
			UE_LOG(LogDragon, Log, TEXT("[Save] the save to %s was still at its thumbnail: written without one during shutdown"), *Slot);
			Pending->Header.ThumbnailJpeg.Reset();
			WriteSync(Pending, Slot);
		}
	}
	WriteFuture = TFuture<void>();
	InFlight = nullptr;
	InFlightSlot.Reset();
	bWriting = false;
	// The waiting save is newer progress than anything on disk: keep it.
	if (UDragonSaveGame* W = Waiting)
	{
		Waiting = nullptr;
		WriteSync(W, WaitingSlot);
		WaitingSlot.Reset();
	}
	CarriedBlobs.Reset();
	Super::Deinitialize();
}

UWorld* UDragonSaveSubsystem::GetGameWorld() const
{
	const UGameInstance* GI = GetGameInstance();
	return GI ? GI->GetWorld() : nullptr;
}

TStatId UDragonSaveSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonSaveSubsystem, STATGROUP_Tickables);
}

UWorld* UDragonSaveSubsystem::GetTickableGameObjectWorld() const
{
	return GetGameWorld();
}

bool UDragonSaveSubsystem::IsTickable() const
{
	// Idle in free flight and unattended runs: nothing to time, nothing in flight.
	if (HasAnyFlags(RF_ClassDefaultObject)) return false;
	if (bWriting || bCapturing || bSelfTestPending) return true;
	const UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	return GI && GI->GetPlayMode() == EDragonPlayMode::Saga && GI->IsSavingAllowed();
}

void UDragonSaveSubsystem::Tick(float DeltaTime)
{
	// A thumbnail that never came (window hidden, no frame drawn): the save goes on without it.
	if (bCapturing && FPlatformTime::Seconds() - ThumbStartedAt > ThumbTimeoutS)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] no thumbnail after %.1f s: saving without one"), ThumbTimeoutS);
		EndThumbnailHook();
		++ThumbSerial;   // an encode still running is ignored when it lands
		bCapturing = false;
		ThumbMs = ThumbTimeoutS * 1000.0;
		ThumbBytes = 0;
		TFunction<void(TArray<uint8>)> Done = MoveTemp(ThumbDone);
		ThumbDone = nullptr;
		if (Done) Done(TArray<uint8>());
	}

	UWorld* World = GetGameWorld();
	if (bSelfTestPending) TickSelfTest(World);

	UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	if (!GI || GI->GetPlayMode() != EDragonPlayMode::Saga || !GI->IsSavingAllowed()) return;
	// A new saga (or a load into another): read its slots' times once, here, rather than in the
	// first checkpoint's frame.
	if (GI->GetActiveSaga() != StampSaga) ScanStamps(GI->GetActiveSaga());

	// Calm autosave: minutes of unpaused play since the last save. While blocked (a scene, a beat
	// change) it simply tries again next tick.
	if (!World || World->IsPaused()) return;
	CalmTimer += DeltaTime;
	if (CalmTimer >= CalmAutosaveSeconds && !bWriting && !IsSaveBlocked()) RequestSave(EDragonSaveKind::Auto, EDragonSaveReason::Calm);
}

// --- saving -------------------------------------------------------------------------------------

bool UDragonSaveSubsystem::IsSaveBlocked(FString* OutWhy) const
{
	auto Block = [OutWhy](const FString& Why)
	{
		if (OutWhy) *OutWhy = Why;
		return true;
	};
	const UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	if (!GI || GI->GetPlayMode() != EDragonPlayMode::Saga || !DFSave::IsValidSaga(GI->GetActiveSaga())) return Block(TEXT("no saga"));
	if (UDragonGameInstance::IsUnattendedRun()) return Block(TEXT("unattended"));
	if (!GI->IsSavingAllowed()) return Block(GI->IsReplayingDump() ? TEXT("replaying a dump") : GI->IsReplayingChapter() ? TEXT("replaying a chapter") : GI->IsNoSave() ? TEXT("-NoSave") : TEXT("-UiFake"));
	UWorld* World = GI->GetWorld();
	if (!World || !World->IsGameWorld() || !FindDragon(World)) return Block(TEXT("no pawn"));
	if (ADragonSceneDirector::IsScenePlaying(World)) return Block(TEXT("scene playing"));
	if (const UDragonStoryDirector* SD = GI->GetSubsystem<UDragonStoryDirector>())
	{
		FString StoryWhy;
		if (SD->IsSaveBlocked(&StoryWhy)) return Block(StoryWhy.IsEmpty() ? FString(TEXT("story")) : TEXT("story: ") + StoryWhy);
	}
	// M2: roused, bound, struggling or taken (C28).
	if (const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World))
	{
		FString HuntWhy;
		if (Hunt->IsSaveBlocked(&HuntWhy)) return Block(HuntWhy.IsEmpty() ? FString(TEXT("hunt")) : TEXT("hunt: ") + HuntWhy);
	}
	if (OutWhy) OutWhy->Reset();
	return false;
}

bool UDragonSaveSubsystem::ShouldShowSavingKnot() const
{
	return bWriting || FPlatformTime::Seconds() < KnotUntil;
}

bool UDragonSaveSubsystem::RequestSave(EDragonSaveKind Kind, EDragonSaveReason Reason, int32 ManualIndex, const FString& Label)
{
	FString Why;
	if (IsSaveBlocked(&Why))
	{
		UE_LOG(LogDragon, Log, TEXT("[Save] skipped kind=%s reason=%s why=%s"), *KindStr(Kind), *ReasonStr(Reason), *Why);
		return false;
	}
	UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	UWorld* World = GetGameWorld();
	if (!GI || !World) return false;   // IsSaveBlocked already says so; kept for the null-check
	const int32 Saga = GI->GetActiveSaga();
	const int32 Ring = RingOf(Kind);
	// ManualIndex picks the slot (Manual always; Auto/Rest only when given, e.g. DF.Save auto 2).
	// -1 means the ring's choice: first empty, else the oldest.
	if (ManualIndex >= Ring)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] skipped kind=%s reason=%s why=index %d out of 0..%d"), *KindStr(Kind), *ReasonStr(Reason), ManualIndex, Ring - 1);
		return false;
	}

	// One write in flight, one waiting: a newer request replaces the waiting one. Exception: the
	// player's own save (manual, rest) is never pushed out by an automatic one, or the game would
	// say "saved" and then lose it. The checkpoint after it will come round again.
	if (Waiting)
	{
		if (Waiting->Header.Kind != EDragonSaveKind::Auto && Kind == EDragonSaveKind::Auto)
		{
			UE_LOG(LogDragon, Log, TEXT("[Save] skipped kind=%s reason=%s why=a %s save is waiting"), *KindStr(Kind), *ReasonStr(Reason), *KindStr(Waiting->Header.Kind));
			return false;
		}
		UE_LOG(LogDragon, Log, TEXT("[Save] replaced the waiting save to %s"), *WaitingSlot);
		ReleaseSlot(Waiting, WaitingPrevStamp);
		Waiting = nullptr;
		WaitingSlot.Reset();
	}

	EnsureStamps(Saga);
	int32 Index = ManualIndex;
	if (Index < 0)
	{
		std::vector<int64_t> Stamps(static_cast<size_t>(Ring), 0);
		for (int32 i = 0; i < Ring; ++i)
		{
			if (const int64* S = FindStamp(Saga, Kind, i)) Stamps[static_cast<size_t>(i)] = *S;
		}
		Index = DFSave::NextRingIndex(Stamps);
	}

	// The game-thread cost that matters (acceptance: under 5 ms) is this gather plus the
	// serialisation in BeginWrite; the thumbnail and the disk are off the timed path.
	const double T0 = FPlatformTime::Seconds();
	UDragonSaveGame* Save = BuildSave(World, Saga, Kind, Index, Reason, Label);
	const double GatherMs = (FPlatformTime::Seconds() - T0) * 1000.0;
	if (!Save) return false;

	const FString Slot = SlotStr(Saga, Kind, Index);
	const int64 PrevStamp = ReserveSlot(Save);
	CalmTimer = 0.f;
	if (bWriting)
	{
		Waiting = Save;
		WaitingSlot = Slot;
		WaitingGatherMs = GatherMs;
		WaitingPrevStamp = PrevStamp;
		return true;
	}
	StartPipeline(Save, Slot, GatherMs, PrevStamp);
	return true;
}

UDragonSaveGame* UDragonSaveSubsystem::BuildSave(UWorld* World, int32 Saga, EDragonSaveKind Kind, int32 Index, EDragonSaveReason Reason, const FString& Label)
{
	UGameInstance* GI = GetGameInstance();
	const UDragonWorldStateSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldStateSubsystem>() : nullptr;
	const UDragonStoryDirector* SD = GI ? GI->GetSubsystem<UDragonStoryDirector>() : nullptr;
	// An island found a moment ago may still wait for the atlas's next (unpaused) tick to reach the world
	// state: take it now, or the World blob would miss what the Atlas blob calls discovered (fix round 2).
	if (UDragonAtlasSubsystem* AtlasNow = GI ? GI->GetSubsystem<UDragonAtlasSubsystem>() : nullptr) AtlasNow->FlushPendingMirror();

	UDragonSaveGame* Save = NewObject<UDragonSaveGame>(this);
	const DFSave::WorldStateData W = WS ? WS->CaptureData(World) : DFSave::WorldStateData();
	const DFSave::StoryStateData S = SD ? SD->CaptureData() : DFSave::StoryStateData();

	FDragonSaveHeader& H = Save->Header;
	H.Saga = Saga;
	H.Kind = Kind;
	H.Index = Index;
	H.Reason = Reason;
	H.Label = Label;
	H.ChapterId = SD ? SD->GetChapterId() : NAME_None;
	if (H.ChapterId.IsNone()) H.ChapterId = DragonBridge::ToName(S.bActive ? S.ChapterId : W.ChapterId);
	H.BeatId = SD ? SD->GetBeatId() : NAME_None;
	if (H.BeatId.IsNone() && S.bActive) H.BeatId = DragonBridge::ToName(S.BeatId);
	// The title as the player read it at save time: the Load list shows it without loading story data.
	if (SD && SD->IsLoaded() && !H.ChapterId.IsNone())
	{
		if (const DragonCore::Chapter* C = SD->GetData().FindChapter(DragonBridge::ToStd(H.ChapterId)))
		{
			if (!C->Title.empty()) H.ChapterTitle = SD->ResolveText(C->Title).ToString();
		}
	}
	// Region: the island he is over or just off; none over open sea.
	{
		bool bHavePos = false;
		FVector AtCm = FVector::ZeroVector;
		if (const ADragonPawn* Pawn = FindDragon(World))
		{
			AtCm = Pawn->GetActorLocation();
			bHavePos = true;
		}
		else if (W.bHasPose)
		{
			AtCm = DragonBridge::ToFVector(W.Pose.PosM) * DragonUnits::M;
			bHavePos = true;
		}
		if (bHavePos && World)
		{
			double DistCm = 0.0;
			const FName Island = FDragonIds::IslandAt(World, AtCm, &DistCm);
			if (DistCm <= RegionMaxCm) H.RegionId = Island;
		}
	}
	H.Day = W.Day;
	H.Hours = static_cast<float>(W.Hours);
	H.PlaytimeSeconds = static_cast<float>(W.PlaytimeS);
	H.RealDate = FDateTime::UtcNow();
	H.BuildId = CachedBuildId();

	Save->SetBlob(BlobKey(DFSave::KeyWorld), W.ToJson());
	Save->SetBlob(BlobKey(DFSave::KeyStory), S.ToJson());
	// Systems that do not exist yet: whatever the last load held, verbatim, else {} at version 1.
	for (const char* Key : { DFSave::KeyHunt, DFSave::KeyAtlas, DFSave::KeyNeeds })
	{
		const FName K = BlobKey(Key);
		// M2: the hunt owns its blob now (camps, stock, escapes); without a hunt (-NoHunt) it rides along.
		UDragonHuntSubsystem* Hunt = K == BlobKey(DFSave::KeyHunt) ? UDragonHuntSubsystem::Get(World) : nullptr;
		UDragonAtlasSubsystem* Atlas = K == BlobKey(DFSave::KeyAtlas) ? UDragonAtlasSubsystem::Get(World) : nullptr;
		// M4: the needs (Fed, Wind, Wet wings, hours awake, chill) live on the pawn's needs component.
		UDragonNeedsComponent* Needs = K == BlobKey(DFSave::KeyNeeds) ? UDragonNeedsComponent::Get(World) : nullptr;
		if (Hunt) Save->SetBlob(K, Hunt->CaptureData());
		else if (Atlas) Save->SetBlob(K, Atlas->CaptureData());
		else if (Needs) Save->SetBlob(K, Needs->CaptureData());
		else if (const FDragonSaveBlob* Carried = CarriedBlobs.Find(K)) Save->Blobs.Add(K, *Carried);
		else Save->SetBlob(K, DragonCore::Json::MakeObject());
	}
	// Blobs a later build wrote that this one has no name for: carried too, never dropped.
	for (const TPair<FName, FDragonSaveBlob>& P : CarriedBlobs)
	{
		if (!Save->Blobs.Contains(P.Key)) Save->Blobs.Add(P.Key, P.Value);
	}
	return Save;
}

void UDragonSaveSubsystem::StartPipeline(UDragonSaveGame* Save, const FString& Slot, double GatherMs, int64 PrevStamp)
{
	InFlight = Save;
	InFlightSlot = Slot;
	InFlightGatherMs = GatherMs;
	InFlightPrevStamp = PrevStamp;
	bWriting = true;
	ThumbMs = 0.0;
	ThumbBytes = 0;
	if (!CanCaptureThumbnail())
	{
		BeginWrite(Save, Slot, GatherMs);
		return;
	}
	// ThumbDone lives in this object and runs only from this object on the game thread (the
	// encode's completion or the timeout), so capturing this is safe; nothing else starts while
	// bWriting, so InFlight is still this save.
	CaptureThumbnail([this](TArray<uint8> Jpeg)
	{
		if (!InFlight) return;
		InFlight->Header.ThumbnailJpeg = MoveTemp(Jpeg);
		BeginWrite(InFlight, InFlightSlot, InFlightGatherMs);
	});
}

bool UDragonSaveSubsystem::CanCaptureThumbnail() const
{
	// -nullrhi (servers, some test runs) draws nothing: no screenshot would ever arrive.
	static const bool bNullRhi = FParse::Param(FCommandLine::Get(), TEXT("nullrhi"));
	if (bNullRhi || !FApp::CanEverRender()) return false;
	return GEngine && GEngine->GameViewport;
}

void UDragonSaveSubsystem::CaptureThumbnail(TFunction<void(TArray<uint8>)> Done)
{
	if (bCapturing || !CanCaptureThumbnail())
	{
		if (Done) Done(TArray<uint8>());
		return;
	}
	ThumbDone = MoveTemp(Done);
	bCapturing = true;
	++ThumbSerial;
	ThumbStartedAt = FPlatformTime::Seconds();

	// The HUD is off for the one frame the screenshot reads: no prompt, subtitle or saving knot in
	// a thumbnail. EndThumbnailHook gives it back as soon as the pixels arrive (or on timeout).
	if (UWorld* World = GetGameWorld())
	{
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			if (AHUD* Hud = PC->GetHUD())
			{
				ThumbHud = Hud;
				bThumbHudWasShown = Hud->bShowHUD != 0;
				Hud->bShowHUD = false;
			}
		}
	}
	// The same next-frame capture DragonReport uses for F8. Bound to a member function, not a
	// lambda: removing it from inside its own broadcast then destroys no captures (DragonReport's
	// lambda had to copy its captures before removing itself).
	ThumbHandle = UGameViewportClient::OnScreenshotCaptured().AddUObject(this, &UDragonSaveSubsystem::OnThumbnailPixels);
	FScreenshotRequest::RequestScreenshot(false);
}

void UDragonSaveSubsystem::OnThumbnailPixels(int32 Width, int32 Height, const TArray<FColor>& Pixels)
{
	// Unhook first: the next screenshot (F8, AutoShot) belongs to someone else.
	EndThumbnailHook();
	if (!bCapturing) return;

	// The broadcast comes from the viewport draw on the game thread, so the module can be loaded
	// here; the pool task below may not load modules, it only uses this pointer.
	IImageWrapperModule* IW = &FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
	TArray<FColor> Copy = Pixels;   // the engine's array is gone once the broadcast returns
	const uint32 Serial = ThumbSerial;
	TWeakObjectPtr<UDragonSaveSubsystem> Weak(this);
	// Crop, filter and JPEG on a pool thread: a few ms of work the game thread need not pay.
	Async(EAsyncExecution::ThreadPool, [IW, Copy = MoveTemp(Copy), Width, Height, Serial, Weak]()
	{
		TArray<uint8> Jpeg = EncodeThumbnail(IW, Copy, Width, Height);
		AsyncTask(ENamedThreads::GameThread, [Weak, Serial, Jpeg = MoveTemp(Jpeg)]() mutable
		{
			if (UDragonSaveSubsystem* Self = Weak.Get()) Self->OnThumbnailEncoded(Serial, MoveTemp(Jpeg));
		});
	});
}

void UDragonSaveSubsystem::OnThumbnailEncoded(uint32 Serial, TArray<uint8> Jpeg)
{
	if (!bCapturing || Serial != ThumbSerial) return;   // timed out: the save already went on without it
	bCapturing = false;
	ThumbMs = (FPlatformTime::Seconds() - ThumbStartedAt) * 1000.0;
	ThumbBytes = Jpeg.Num();
	TFunction<void(TArray<uint8>)> Done = MoveTemp(ThumbDone);
	ThumbDone = nullptr;
	if (Done) Done(MoveTemp(Jpeg));
}

void UDragonSaveSubsystem::EndThumbnailHook()
{
	if (ThumbHandle.IsValid())
	{
		UGameViewportClient::OnScreenshotCaptured().Remove(ThumbHandle);
		ThumbHandle.Reset();
	}
	if (AHUD* Hud = ThumbHud.Get()) Hud->bShowHUD = bThumbHudWasShown;
	ThumbHud.Reset();
}

void UDragonSaveSubsystem::BeginWrite(UDragonSaveGame* Save, const FString& Slot, double GatherMs)
{
	// UObject serialisation must happen on the game thread; only the bytes travel.
	const double T0 = FPlatformTime::Seconds();
	TArray<uint8> Bytes;
	const bool bSerialized = Save && UGameplayStatics::SaveGameToMemory(Save, Bytes);
	const double SerializeMs = (FPlatformTime::Seconds() - T0) * 1000.0;
	if (!bSerialized)
	{
		LastWriteMs = 0.0;
		FinishWrite(false, 0, SerializeMs);
		return;
	}
	// The pool task holds a copy of the bytes and a weak pointer, never this: the subsystem may be
	// gone (quit, PIE end) by the time the disk is done.
	TWeakObjectPtr<UDragonSaveSubsystem> Weak(this);
	WriteFuture = Async(EAsyncExecution::ThreadPool, [Weak, Slot, Bytes = MoveTemp(Bytes), SerializeMs]()
	{
		const double W0 = FPlatformTime::Seconds();
		const bool bOk = UGameplayStatics::SaveDataToSlot(Bytes, Slot, 0);
		const double WriteMs = (FPlatformTime::Seconds() - W0) * 1000.0;
		const int32 Num = Bytes.Num();
		AsyncTask(ENamedThreads::GameThread, [Weak, bOk, Num, SerializeMs, WriteMs]()
		{
			if (UDragonSaveSubsystem* Self = Weak.Get())
			{
				Self->LastWriteMs = WriteMs;
				Self->FinishWrite(bOk, Num, SerializeMs);
			}
		});
	});
}

void UDragonSaveSubsystem::FinishWrite(bool bOk, int32 Bytes, double SerializeMs)
{
	UDragonSaveGame* Done = InFlight;
	if (!Done) return;   // shut down meanwhile (Deinitialize waited for the write itself)
	const FDragonSaveHeader& H = Done->Header;
	if (bOk)
	{
		UE_LOG(LogDragon, Log, TEXT("[Save] wrote saga=%d kind=%s slot=%s reason=%s bytes=%d ms=%.2f"),
			H.Saga, *KindStr(H.Kind), *InFlightSlot, *ReasonStr(H.Reason), Bytes, InFlightGatherMs + SerializeMs);
		if (IsTelemetry())
		{
			UE_LOG(LogDragon, Log, TEXT("[Save] telemetry slot=%s gatherMs=%.2f serializeMs=%.2f thumbMs=%.1f thumbBytes=%d writeMs=%.1f waiting=%d"),
				*InFlightSlot, InFlightGatherMs, SerializeMs, ThumbMs, ThumbBytes, LastWriteMs, Waiting ? 1 : 0);
		}
	}
	else
	{
		UE_LOG(LogDragon, Error, TEXT("[Save] write FAILED saga=%d kind=%s slot=%s reason=%s bytes=%d"),
			H.Saga, *KindStr(H.Kind), *InFlightSlot, *ReasonStr(H.Reason), Bytes);
		ReleaseSlot(Done, InFlightPrevStamp);
	}

	InFlight = nullptr;
	InFlightSlot.Reset();
	WriteFuture = TFuture<void>();
	bWriting = false;
	KnotUntil = FPlatformTime::Seconds() + KnotHoldS;

	if (UDragonSaveGame* Next = Waiting)
	{
		const FString NextSlot = WaitingSlot;
		const double NextGatherMs = WaitingGatherMs;
		const int64 NextPrev = WaitingPrevStamp;
		Waiting = nullptr;
		WaitingSlot.Reset();
		StartPipeline(Next, NextSlot, NextGatherMs, NextPrev);
	}
}

void UDragonSaveSubsystem::WaitForWrite()
{
	if (WriteFuture.IsValid() && !WriteFuture.IsReady()) WriteFuture.Wait();
}

bool UDragonSaveSubsystem::WriteSync(UDragonSaveGame* Save, const FString& Slot, int32* OutBytes)
{
	if (OutBytes) *OutBytes = 0;
	if (!Save || Slot.IsEmpty()) return false;
	// Never two writers on one file: let a thread-pool write finish first.
	WaitForWrite();
	const double T0 = FPlatformTime::Seconds();
	TArray<uint8> Bytes;
	if (!UGameplayStatics::SaveGameToMemory(Save, Bytes))
	{
		UE_LOG(LogDragon, Error, TEXT("[Save] write FAILED slot=%s: could not serialise"), *Slot);
		return false;
	}
	const bool bOk = UGameplayStatics::SaveDataToSlot(Bytes, Slot, 0);
	const double Ms = (FPlatformTime::Seconds() - T0) * 1000.0;
	if (OutBytes) *OutBytes = Bytes.Num();
	const FDragonSaveHeader& H = Save->Header;
	if (!bOk)
	{
		UE_LOG(LogDragon, Error, TEXT("[Save] write FAILED saga=%d kind=%s slot=%s reason=%s bytes=%d"), H.Saga, *KindStr(H.Kind), *Slot, *ReasonStr(H.Reason), Bytes.Num());
		return false;
	}
	NoteSlot(Slot, FMath::Max<int64>(1, H.RealDate.GetTicks()));
	KnotUntil = FPlatformTime::Seconds() + KnotHoldS;
	UE_LOG(LogDragon, Log, TEXT("[Save] wrote saga=%d kind=%s slot=%s reason=%s bytes=%d ms=%.2f"), H.Saga, *KindStr(H.Kind), *Slot, *ReasonStr(H.Reason), Bytes.Num(), Ms);
	bHasLastSync = true;
	LastSyncSaga = H.Saga;
	LastSyncDate = H.RealDate;
	LastSyncSlot = Slot;
	// An automatic save of the same saga still waiting for the disk is older than this one. Written
	// later (by the queue, or by Deinitialize after the quit save) it could land on this very slot,
	// which its chooser did not know was reserved, and put older progress over newer. A waiting
	// manual or rest save is kept: it goes to its own slot, and the player was told it saved.
	if (IsSupersededBy(Waiting, WaitingSlot, H.Saga, H.RealDate, Slot))
	{
		UE_LOG(LogDragon, Log, TEXT("[Save] the waiting save to %s is superseded by %s"), *WaitingSlot, *Slot);
		ReleaseSlot(Waiting, WaitingPrevStamp);
		NoteSlot(Slot, FMath::Max<int64>(1, H.RealDate.GetTicks()));   // in case both named the same slot
		Waiting = nullptr;
		WaitingSlot.Reset();
	}
	return true;
}

bool UDragonSaveSubsystem::IsSupersededBy(const UDragonSaveGame* Older, const FString& OlderSlot, int32 NewerSaga, const FDateTime& NewerDate, const FString& NewerSlot)
{
	if (!Older || Older->Header.Saga != NewerSaga || Older->Header.RealDate > NewerDate) return false;
	return Older->Header.Kind == EDragonSaveKind::Auto || OlderSlot == NewerSlot;
}

// --- slot time stamps ---------------------------------------------------------------------------

void UDragonSaveSubsystem::EnsureStamps(int32 Saga)
{
	if (Saga != StampSaga) ScanStamps(Saga);
}

void UDragonSaveSubsystem::ScanStamps(int32 Saga)
{
	StampSaga = Saga;
	SlotStamps.Init(0, 3 * StampStride);
	if (!DFSave::IsValidSaga(Saga)) return;
	const double T0 = FPlatformTime::Seconds();
	int32 Found = 0;
	for (EDragonSaveKind Kind : AllKinds)
	{
		for (int32 i = 0; i < RingOf(Kind); ++i)
		{
			const FString Slot = SlotStr(Saga, Kind, i);
			if (!UGameplayStatics::DoesSaveGameExist(Slot, 0)) continue;
			const UDragonSaveGame* S = LoadSlot(Slot);
			// An unreadable file counts as the oldest, so the ring overwrites it first.
			SlotStamps[static_cast<int32>(Kind) * StampStride + i] = S ? FMath::Max<int64>(2, S->Header.RealDate.GetTicks()) : 1;
			++Found;
		}
	}
	UE_LOG(LogDragon, Log, TEXT("[Save] saga %d: %d slots on disk (scanned in %.1f ms)"), Saga, Found, (FPlatformTime::Seconds() - T0) * 1000.0);
}

int64* UDragonSaveSubsystem::FindStamp(int32 Saga, EDragonSaveKind Kind, int32 Index)
{
	if (Saga == 0 || Saga != StampSaga || Index < 0 || Index >= RingOf(Kind)) return nullptr;
	const int32 At = static_cast<int32>(Kind) * StampStride + Index;
	return SlotStamps.IsValidIndex(At) ? &SlotStamps[At] : nullptr;
}

int64 UDragonSaveSubsystem::ReserveSlot(const UDragonSaveGame* Save)
{
	if (!Save) return 0;
	const FDragonSaveHeader& H = Save->Header;
	int64* Stamp = FindStamp(H.Saga, H.Kind, H.Index);
	if (!Stamp) return 0;
	const int64 Prev = *Stamp;
	*Stamp = FMath::Max<int64>(2, H.RealDate.GetTicks());
	return Prev;
}

void UDragonSaveSubsystem::ReleaseSlot(const UDragonSaveGame* Save, int64 PrevStamp)
{
	if (!Save) return;
	if (int64* Stamp = FindStamp(Save->Header.Saga, Save->Header.Kind, Save->Header.Index)) *Stamp = PrevStamp;
}

void UDragonSaveSubsystem::NoteSlot(const FString& Slot, int64 Stamp)
{
	int Saga = 0, Index = 0;
	DFSave::SlotKind CK = DFSave::SlotKind::Auto;
	if (!DFSave::ParseSlotName(DragonBridge::ToStd(Slot), Saga, CK, Index)) return;
	if (int64* S = FindStamp(Saga, FromCoreKind(CK), Index)) *S = Stamp;
}

// --- loading ------------------------------------------------------------------------------------

UDragonSaveGame* UDragonSaveSubsystem::LoadSlot(const FString& Slot) const
{
	if (Slot.IsEmpty() || !UGameplayStatics::DoesSaveGameExist(Slot, 0)) return nullptr;
	UDragonSaveGame* S = Cast<UDragonSaveGame>(UGameplayStatics::LoadGameFromSlot(Slot, 0));
	if (!S) UE_LOG(LogDragon, Warning, TEXT("[Save] %s exists but is not a readable Dragon Flight save"), *Slot);
	return S;
}

TArray<FDragonSaveHeader> UDragonSaveSubsystem::ListSaga(int32 Saga) const
{
	TArray<FDragonSaveHeader> Out;
	for (FFoundSlot& F : FindSlots(*this, Saga)) Out.Add(MoveTemp(F.Header));
	return Out;
}

FString UDragonSaveSubsystem::FindLatestSlot(int32 Saga) const
{
	const TArray<FFoundSlot> Found = FindSlots(*this, Saga);
	return Found.Num() > 0 ? Found[0].Slot : FString();
}

bool UDragonSaveSubsystem::DeleteSlot(const FString& Slot)
{
	if (Slot.IsEmpty() || !UGameplayStatics::DoesSaveGameExist(Slot, 0)) return false;
	const bool bOk = UGameplayStatics::DeleteGameInSlot(Slot, 0);
	if (bOk) NoteSlot(Slot, 0);
	UE_LOG(LogDragon, Log, TEXT("[Save] %s %s"), bOk ? TEXT("deleted") : TEXT("could NOT delete"), *Slot);
	return bOk;
}

void UDragonSaveSubsystem::DeleteSaga(int32 Saga)
{
	if (!DFSave::IsValidSaga(Saga)) return;
	WaitForWrite();   // a write landing after the delete would bring a slot back
	for (EDragonSaveKind Kind : AllKinds)
	{
		for (int32 i = 0; i < RingOf(Kind); ++i) DeleteSlot(SlotStr(Saga, Kind, i));
	}
}

bool UDragonSaveSubsystem::ApplySave(UDragonSaveGame* Save, UWorld* World, FString* OutError)
{
	auto Fail = [OutError](const FString& Why)
	{
		UE_LOG(LogDragon, Error, TEXT("[Save] load refused, nothing applied: %s"), *Why);
		if (OutError) *OutError = Why;
		return false;
	};
	if (!Save) return Fail(TEXT("no save"));
	if (!World || !World->IsGameWorld()) return Fail(TEXT("no game world"));
	if (Save->FileVersion > DFSave::FileVersion)
		return Fail(FString::Printf(TEXT("file version %d is newer than this build (%d)"), Save->FileVersion, DFSave::FileVersion));
	UGameInstance* GI = GetGameInstance();
	UDragonWorldStateSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldStateSubsystem>() : nullptr;
	UDragonStoryDirector* SD = GI ? GI->GetSubsystem<UDragonStoryDirector>() : nullptr;
	if (!WS || !SD) return Fail(TEXT("world state or story director missing"));

	// 1. Read and upgrade everything before touching the game: World or Story failing leaves the
	//    running game exactly as it was.
	DFSave::WorldStateData W;
	DFSave::StoryStateData S;
	{
		DragonCore::Json J;
		FString Err;
		std::string E;
		if (!Save->GetBlob(BlobKey(DFSave::KeyWorld), J, &Err)) return Fail(Err);
		if (!DFSave::WorldStateData::FromJson(J, W, &E)) return Fail(TEXT("World: ") + DragonBridge::ToF(E));
		if (!Save->GetBlob(BlobKey(DFSave::KeyStory), J, &Err)) return Fail(Err);
		if (!DFSave::StoryStateData::FromJson(J, S, &E)) return Fail(TEXT("Story: ") + DragonBridge::ToF(E));
	}
	TMap<FName, FDragonSaveBlob> NewCarried;
	for (const TPair<FName, FDragonSaveBlob>& P : Save->Blobs)
	{
		if (P.Key == BlobKey(DFSave::KeyWorld) || P.Key == BlobKey(DFSave::KeyStory)) continue;
		DragonCore::Json J;
		FString Err;
		if (Save->GetBlob(P.Key, J, &Err))
		{
			FDragonSaveBlob B;
			B.Version = DFSave::CurrentVersion(DragonBridge::ToStd(P.Key));
			B.Json = DragonBridge::ToF(J.Dump());
			NewCarried.Add(P.Key, B);
		}
		else
		{
			// No system reads it yet, so it cannot hurt: keep it as it came for a later build.
			UE_LOG(LogDragon, Warning, TEXT("[Save] %s: carried as it is"), *Err);
			NewCarried.Add(P.Key, P.Value);
		}
	}

	// 2. What is playing belongs to the game being replaced. Stopped without a "finished" (that
	//    would land in the loaded story's ScenesSeen / Said), and before the pose is set: ending a
	//    scene gives the dragon back the dilation and script it had before it.
	if (ADragonSceneDirector* Scene = ADragonSceneDirector::Get(World)) Scene->Cancel();
	if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(World)) Dlg->StopAll();
	//    The hunt likewise (a load from the hub while bound, struggling, collapsing or riding in the cage):
	//    the captivity, the encounter, the nets and everything on him go before the pose is set, or the
	//    cage would take him back the next frame. The camp follows the saved hour in 5b.
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) Hunt->ResetLive(false, false);

	// 3. The saga. A free-flight dump (saga 0) leaves the mode alone. A dump is someone else's game
	//    (a tester's F8): it is replayed in its saga with saving off, so this machine's slots of
	//    that saga are never overwritten by it.
	const int32 Saga = Save->Header.Saga;
	const bool bDump = Save->Header.Reason == EDragonSaveReason::Dump;
	UDragonGameInstance* DGI = Cast<UDragonGameInstance>(GI);
	if (DGI)
	{
		DGI->SetReplayingDump(bDump);
		DGI->SetReplayingChapter(false);   // a loaded save is the saga's own play again
	}
	if (DFSave::IsValidSaga(Saga))
	{
		if (DGI)
		{
			DGI->BeginSaga(Saga, false);
		}
		else
		{
			UE_LOG(LogDragon, Warning, TEXT("[Save] no UDragonGameInstance (GameInstanceClass in DefaultEngine.ini?): saga %d not entered"), Saga);
		}
	}
	else if (Saga != 0)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] saga %d is not a saga: the play mode is left as it is"), Saga);
	}

	// 4. The world: sky, calendar, regard, flags, hoard, discoveries and the dragon where he was.
	WS->RestoreData(W, World, true);

	// 5. The story: re-enter the saved beat, or adopt the saved history with no chapter running.
	if (!SD->RestoreFromSave(S))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] the story could not resume chapter=%s beat=%s (the world is restored)"), *DragonBridge::ToF(S.ChapterId), *DragonBridge::ToF(S.BeatId));
	}

	// 5b. The hunt (M2): the camp at the saved hour's routine (racks full), then the saved camps, stock and
	//     escapes over it; a save from before the hunt had its blob starts the hunt's record fresh.
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World))
	{
		Hunt->ResetCamp();
		DragonCore::Json J;
		if (Save->GetBlob(BlobKey(DFSave::KeyHunt), J))
		{
			Hunt->RestoreData(J);
			NewCarried.Remove(BlobKey(DFSave::KeyHunt));
		}
		else Hunt->ResetLive(false, true);
	}

	// 5c. The chart (M3): fog, trail, pins, the track, heat, the ink; a save from before M3 starts a blank charcoal chart.
	if (UDragonAtlasSubsystem* Atlas = UDragonAtlasSubsystem::Get(World))
	{
		DragonCore::Json J;
		if (Save->GetBlob(BlobKey(DFSave::KeyAtlas), J)) { Atlas->RestoreData(J); NewCarried.Remove(BlobKey(DFSave::KeyAtlas)); }
		else Atlas->ResetForNewSaga();
	}

	// 5d. The needs (M4): Fed, Wind, Wet wings, hours awake, chill; a save from before M4 (its {} blob) is a fresh dragon.
	if (UDragonNeedsComponent* Needs = UDragonNeedsComponent::Get(World))
	{
		DragonCore::Json J;
		if (Save->GetBlob(BlobKey(DFSave::KeyNeeds), J)) { Needs->RestoreData(J); NewCarried.Remove(BlobKey(DFSave::KeyNeeds)); }
		else Needs->ResetForNewSaga();
	}

	// 6. Everything no system owns yet rides along to the next save.
	CarriedBlobs = MoveTemp(NewCarried);
	CalmTimer = 0.f;

	const FDragonSaveHeader& H = Save->Header;
	const FString SlotName = (H.Reason == EDragonSaveReason::Dump || !DFSave::IsValidSaga(Saga)) ? FString(TEXT("dump")) : SlotStr(Saga, H.Kind, H.Index);
	const std::string& Chapter = S.bActive ? S.ChapterId : W.ChapterId;
	UE_LOG(LogDragon, Log, TEXT("[Save] loaded slot=%s saga=%d chapter=%s beat=%s day=%lld hours=%.2f"),
		*SlotName, Saga, Chapter.empty() ? TEXT("-") : *DragonBridge::ToF(Chapter), (S.BeatId.empty() || !S.bActive) ? TEXT("-") : *DragonBridge::ToF(S.BeatId),
		static_cast<long long>(W.Day), W.Hours);
	return true;
}

void UDragonSaveSubsystem::ApplyPending(UWorld* World)
{
	UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	if (!GI) return;
	UDragonSaveGame* Pending = GI->GetPendingSave();
	if (!Pending) return;
	// Cleared first: a save that fails to apply must not be retried at every world start.
	GI->ClearPendingSave();
	FString Err;
	if (!ApplySave(Pending, World, &Err)) UE_LOG(LogDragon, Error, TEXT("[Save] the pending save was not applied: %s"), *Err);
	if (DFSave::IsValidSaga(GI->GetActiveSaga())) EnsureStamps(GI->GetActiveSaga());
}

// --- dumps --------------------------------------------------------------------------------------

FString UDragonSaveSubsystem::DumpCurrent(UWorld* World)
{
	if (!World || !World->IsGameWorld()) return FString();
	const UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	const int32 Saga = GI ? GI->GetActiveSaga() : 0;
	UDragonSaveGame* Save = BuildSave(World, Saga, EDragonSaveKind::Auto, 0, EDragonSaveReason::Dump);
	return Save ? Save->ToDumpJson(true) : FString();
}

bool UDragonSaveSubsystem::SaveDumpToFile(UWorld* World, const FString& Path)
{
	const FString Text = DumpCurrent(World);
	if (Text.IsEmpty())
	{
		UE_LOG(LogDragon, Warning, TEXT("[Save] no dump: not in a game world"));
		return false;
	}
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(Path), true);
	const std::string Utf8 = DragonBridge::ToStd(Text);
	const bool bOk = DragonBridge::WriteFileUtf8(Path, Utf8);
	// Braced: UE_LOG may expand to a block, and "block; else" does not compile.
	if (bOk)
	{
		UE_LOG(LogDragon, Log, TEXT("[Save] dump written path=%s bytes=%d"), *Path, static_cast<int32>(Utf8.size()));
	}
	else
	{
		UE_LOG(LogDragon, Error, TEXT("[Save] dump could NOT be written to %s"), *Path);
	}
	return bOk;
}

bool UDragonSaveSubsystem::LoadDumpFile(const FString& Path, UWorld* World, FString* OutError)
{
	std::string Utf8;
	if (!DragonBridge::ReadFileUtf8(Path, Utf8))
	{
		if (OutError) *OutError = TEXT("cannot read ") + Path;
		UE_LOG(LogDragon, Error, TEXT("[Save] cannot read dump %s"), *Path);
		return false;
	}
	FString Err;
	UDragonSaveGame* Save = UDragonSaveGame::FromDumpJson(DragonBridge::ToF(Utf8), this, &Err);
	if (!Save)
	{
		if (OutError) *OutError = Err;
		UE_LOG(LogDragon, Error, TEXT("[Save] %s: %s"), *Path, *Err);
		return false;
	}
	return ApplySave(Save, World, OutError);
}

// --- -SaveSelfTest ------------------------------------------------------------------------------

void UDragonSaveSubsystem::TickSelfTest(UWorld* World)
{
	if (!World || !World->IsGameWorld() || !World->HasBegunPlay()) return;
	const double Now = FPlatformTime::Seconds();
	// Two seconds after play begins: the pawn is spawned and the sky has ticked, so the World blob
	// carries a real pose and hour.
	if (SelfTestAt <= 0.0)
	{
		SelfTestAt = Now + 2.0;
		return;
	}
	if (Now < SelfTestAt) return;
	RunSelfTest(World);   // clears bSelfTestPending
	// The fallback for automation (Tools/mini.sh game selftest -SaveSelfTest) needs the run to end.
	if (!FParse::Param(FCommandLine::Get(), TEXT("SaveSelfTestStay"))) FPlatformMisc::RequestExit(false, TEXT("SaveSelfTest"));
}

bool UDragonSaveSubsystem::RunSelfTest(UWorld* World, FString* OutReport)
{
	bSelfTestPending = false;
	TArray<FString> Fails;
	const int32 Saga = DFSave::TestSaga;
	const FString Slot = SlotStr(Saga, EDragonSaveKind::Manual, 0);
	int32 Bytes = 0;
	double GatherMs = 0.0;
	int32 NumBlobs = 0;

	if (!World || !World->IsGameWorld())
	{
		Fails.Add(TEXT("no game world"));
	}
	else
	{
		const double T0 = FPlatformTime::Seconds();
		UDragonSaveGame* Save = BuildSave(World, Saga, EDragonSaveKind::Manual, 0, EDragonSaveReason::Test, TEXT("self test"));
		GatherMs = (FPlatformTime::Seconds() - T0) * 1000.0;
		// A recognisable thumbnail, so the round trip covers its bytes too (no frame capture here).
		for (int32 i = 0; i < 256; ++i) Save->Header.ThumbnailJpeg.Add(static_cast<uint8>((i * 37) & 0xFF));
		NumBlobs = Save->Blobs.Num();

		if (!WriteSync(Save, Slot, &Bytes)) Fails.Add(TEXT("write failed"));
		UDragonSaveGame* Back = LoadSlot(Slot);
		if (!Back)
		{
			Fails.Add(TEXT("read back failed"));
		}
		else
		{
			FString Why;
			if (!SameSave(*Save, *Back, Why)) Fails.Add(TEXT("read back differs: ") + Why);
			// Every blob must parse and upgrade, and World/Story must decode to what was captured.
			for (const TPair<FName, FDragonSaveBlob>& P : Back->Blobs)
			{
				DragonCore::Json J;
				FString Err;
				if (!Back->GetBlob(P.Key, J, &Err)) Fails.Add(Err);
			}
			DragonCore::Json A, B;
			DFSave::WorldStateData WA, WB;
			if (!Save->GetBlob(BlobKey(DFSave::KeyWorld), A) || !Back->GetBlob(BlobKey(DFSave::KeyWorld), B)
				|| !DFSave::WorldStateData::FromJson(A, WA) || !DFSave::WorldStateData::FromJson(B, WB) || WA != WB)
				Fails.Add(TEXT("World blob does not decode to the same state"));
			// The dump path (F8, DF.LoadDump) carries the same blobs.
			FString DumpErr;
			const UDragonSaveGame* FromDump = UDragonSaveGame::FromDumpJson(Back->ToDumpJson(false), this, &DumpErr);
			if (!FromDump)
			{
				Fails.Add(TEXT("dump unreadable: ") + DumpErr);
			}
			else
			{
				for (const TPair<FName, FDragonSaveBlob>& P : Back->Blobs)
				{
					const FDragonSaveBlob* D = FromDump->Blobs.Find(P.Key);
					DragonCore::Json JA, JB;
					if (!D || D->Version != P.Value.Version
						|| !DragonCore::Json::Parse(DragonBridge::ToStd(P.Value.Json), JA) || !DragonCore::Json::Parse(DragonBridge::ToStd(D->Json), JB) || JA != JB)
						Fails.Add(FString::Printf(TEXT("blob %s changed through the dump"), *P.Key.ToString()));
				}
			}
		}
		if (FindLatestSlot(Saga) != Slot) Fails.Add(TEXT("FindLatestSlot does not name the slot just written"));
	}

	DeleteSaga(Saga);
	if (UGameplayStatics::DoesSaveGameExist(Slot, 0)) Fails.Add(TEXT("the test saga could not be deleted"));

	const bool bPass = Fails.Num() == 0;
	const FString Report = bPass
		? FString::Printf(TEXT("slot=%s bytes=%d blobs=%d gatherMs=%.2f"), *Slot, Bytes, NumBlobs, GatherMs)
		: FString::Join(Fails, TEXT("; "));
	if (bPass)
	{
		UE_LOG(LogDragon, Log, TEXT("[Save] SELFTEST PASS %s"), *Report);
	}
	else
	{
		UE_LOG(LogDragon, Error, TEXT("[Save] SELFTEST FAIL %s"), *Report);
	}
	if (OutReport) *OutReport = Report;
	return bPass;
}
