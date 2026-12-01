#pragma once

#include "CoreMinimal.h"
#include "GameFramework/SaveGame.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "Async/Future.h"
#include "Core/DragonJson.h"
#include "Core/DragonSaveBlob.h"
#include "DragonSaveGame.generated.h"

class AHUD;

/** The three rings of a saga (SYS_UI §3.5). "Latest" is not a slot: it is the newest of them. */
UENUM(BlueprintType)
enum class EDragonSaveKind : uint8
{
	Auto,      // 3: checkpoints at beat entry, calm autosave every 5 min, quit
	Rest,      // 5: resting at a lair (M3+)
	Manual     // 5: the player's own
};

UENUM(BlueprintType)
enum class EDragonSaveReason : uint8
{
	Checkpoint,
	Calm,
	Rest,
	Manual,
	Quit,
	Test,
	Dump
};

/**
 * What the Load screen lists without opening the game (SYS_UI §3.5). Mirrors
 * DragonCore::Save::HeaderData plus the thumbnail.
 */
USTRUCT(BlueprintType)
struct DRAGONFLIGHT_API FDragonSaveHeader
{
	GENERATED_BODY()

	UPROPERTY(SaveGame) int32 Saga = 0;
	UPROPERTY(SaveGame) EDragonSaveKind Kind = EDragonSaveKind::Auto;
	UPROPERTY(SaveGame) int32 Index = 0;
	UPROPERTY(SaveGame) EDragonSaveReason Reason = EDragonSaveReason::Checkpoint;
	UPROPERTY(SaveGame) FString Label;
	UPROPERTY(SaveGame) FName ChapterId;
	UPROPERTY(SaveGame) FName BeatId;
	UPROPERTY(SaveGame) FString ChapterTitle;
	UPROPERTY(SaveGame) FName RegionId;
	UPROPERTY(SaveGame) int64 Day = 0;
	UPROPERTY(SaveGame) float Hours = 0.f;
	UPROPERTY(SaveGame) float PlaytimeSeconds = 0.f;
	/** Real date, UTC. */
	UPROPERTY(SaveGame) FDateTime RealDate;
	UPROPERTY(SaveGame) FString Difficulty = TEXT("normal");
	UPROPERTY(SaveGame) float CompletionPct = 0.f;
	UPROPERTY(SaveGame) FString BuildId;
	/** 480x270 JPEG of the view with the HUD hidden; empty when none could be taken (tests, -nullrhi). */
	UPROPERTY(SaveGame) TArray<uint8> ThumbnailJpeg;

	DragonCore::Save::HeaderData ToCore() const;
	void FromCore(const DragonCore::Save::HeaderData& In);   // leaves ThumbnailJpeg alone
};

/** One system's state: JSON text at a version (DragonSaveBlob.h has the schemas and migrations). */
USTRUCT()
struct DRAGONFLIGHT_API FDragonSaveBlob
{
	GENERATED_BODY()

	UPROPERTY(SaveGame) int32 Version = 0;
	/** Compact UTF-8 JSON, stored as FString. */
	UPROPERTY(SaveGame) FString Json;
};

/**
 * The single save file (ROADMAP C28): a header plus a versioned blob per system (World, Story,
 * Hunt, Atlas, Needs). UE serialises the UPROPERTYs (tagged, so added fields load as defaults);
 * the meaning of the blobs is versioned by DragonCore::Save, never by UE.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonSaveGame : public USaveGame
{
	GENERATED_BODY()

public:
	// Every serialised property here and in the two structs is flagged SaveGame: an archive with
	// ArIsSaveGame set skips unflagged properties, and a save that silently lost its blobs would
	// still "load".
	UPROPERTY(SaveGame) int32 FileVersion = DragonCore::Save::FileVersion;
	UPROPERTY(SaveGame) FDragonSaveHeader Header;
	UPROPERTY(SaveGame) TMap<FName, FDragonSaveBlob> Blobs;

	/** Stores J at the key's current version. */
	void SetBlob(FName Key, const DragonCore::Json& J);
	/**
	 * Parses a blob and upgrades it to the current version (DragonCore::Save::Upgrade).
	 * False (OutError says why) when missing, unparsable, or not upgradable.
	 */
	bool GetBlob(FName Key, DragonCore::Json& Out, FString* OutError = nullptr) const;

	/** The whole save as a readable JSON document (DragonCore::Save::WriteDump). The thumbnail is left out. */
	FString ToDumpJson(bool bPretty = true) const;
	/** Builds a save from a dump (as written by ToDumpJson / DF.SaveDump / F8 save.json). Blobs are NOT migrated here. */
	static UDragonSaveGame* FromDumpJson(const FString& Text, UObject* Outer, FString* OutError = nullptr);
};

/**
 * Saving and loading (ROADMAP M1A, C28).
 *
 * When it saves: a checkpoint at every beat entry (the story director asks), calm autosave every
 * 5 minutes of play, on quit, and when asked (DF.Save, a rest in M3). Never while blocked:
 * no saga, -NoSave, an unattended run, a scene playing, a beat that says noSave, a beat change in
 * progress (and, from M2, while roused, bound or taken).
 *
 * How: gather on the game thread (every system's blob + header), SaveGameToMemory (timed: the
 * game-thread cost must stay under 5 ms), then the bytes go to disk on a thread-pool task
 * (UGameplayStatics::SaveDataToSlot). One write in flight; a newer request waiting replaces an
 * older waiting one. Each completed write logs
 *   [Save] wrote saga=1 kind=auto slot=saga1_auto0 reason=checkpoint bytes=12345 ms=1.8
 *
 * Loading applies IN PLACE (the dragon teleports, the sky jumps, the story re-enters its beat):
 * DF.Load / DF.LoadDump during play, or ApplyPending() when a world starts with a save pending
 * (-LoadSave=, -LoadDump=; travel-based loads from the title screen arrive in M1C).
 *
 * Blobs of systems that do not exist yet (Hunt, Atlas, Needs) are carried verbatim from the last
 * load so a re-save never loses them.
 *
 * Console (non-Shipping): DF.Save [auto|rest|manual] [index], DF.Load <slot>, DF.SaveDump [path],
 * DF.LoadDump <path>, DF.SaveList [saga]. Command line: -SaveSelfTest (writes, reads back and
 * compares a save in the test saga at world start, logs [Save] SELFTEST PASS/FAIL).
 */
UCLASS()
class DRAGONFLIGHT_API UDragonSaveSubsystem : public UGameInstanceSubsystem, public FTickableGameObject
{
	GENERATED_BODY()

public:
	static UDragonSaveSubsystem* Get(const UObject* WorldContext);

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	/** Seconds of calm play between autosaves (ROADMAP C28: 5 minutes). */
	static constexpr float CalmAutosaveSeconds = 300.f;

	// --- saving --------------------------------------------------------------------------------
	/**
	 * Queues a save of the current game into the active saga. ManualIndex >= 0 names the slot
	 * (manual 0..4; DF.Save may also name an auto/rest index); -1 takes the ring's choice
	 * (DragonCore::Save::NextRingIndex: first empty, else the oldest), which is what checkpoints and
	 * the calm autosave use. False when blocked (logged "[Save] skipped ... why=...").
	 */
	bool RequestSave(EDragonSaveKind Kind, EDragonSaveReason Reason, int32 ManualIndex = -1, const FString& Label = FString());
	/** Why a save would be refused now (OutWhy: "scene playing"), false when saving is allowed. */
	bool IsSaveBlocked(FString* OutWhy = nullptr) const;
	/** A write is in flight (or finished less than 1.2 s ago): the HUD's spinning knot. */
	bool ShouldShowSavingKnot() const;

	/** Gathers the whole game into a new save object (game thread). Saga/Kind/Index fill the header. */
	UDragonSaveGame* BuildSave(UWorld* World, int32 Saga, EDragonSaveKind Kind, int32 Index, EDragonSaveReason Reason, const FString& Label = FString());
	/** Writes Save to Slot now, on the game thread (tests, quit). OutBytes: file size. */
	bool WriteSync(UDragonSaveGame* Save, const FString& Slot, int32* OutBytes = nullptr);

	// --- loading -------------------------------------------------------------------------------
	/** Reads a slot ("saga1_auto0"); nullptr if missing or not ours. */
	UDragonSaveGame* LoadSlot(const FString& Slot) const;
	/** Headers of every existing slot of a saga, newest first. */
	TArray<FDragonSaveHeader> ListSaga(int32 Saga) const;
	/** The newest slot of a saga ("" when the saga is empty). */
	FString FindLatestSlot(int32 Saga) const;
	bool DeleteSlot(const FString& Slot);
	void DeleteSaga(int32 Saga);

	/**
	 * Applies a save to the running game in place: migrates every blob, then World (sky, calendar,
	 * regard, flags, the dragon's pose) and Story (re-enters the saved beat). Unknown blobs are
	 * carried. Makes Save's saga the active saga. False (nothing applied) when a blob cannot be
	 * read or upgraded.
	 */
	bool ApplySave(UDragonSaveGame* Save, UWorld* World, FString* OutError = nullptr);
	/** From UDragonGameInstance::OnWorldStarted: applies and clears the pending save, if any. */
	void ApplyPending(UWorld* World);

	// --- dumps ---------------------------------------------------------------------------------
	/** The current game as dump JSON (F8 attaches it as save.json). "" outside a game world. */
	FString DumpCurrent(UWorld* World);
	bool SaveDumpToFile(UWorld* World, const FString& Path);
	bool LoadDumpFile(const FString& Path, UWorld* World, FString* OutError = nullptr);

	/** -SaveSelfTest: build, write, read back and compare a save in the test saga; logs PASS/FAIL. */
	bool RunSelfTest(UWorld* World, FString* OutReport = nullptr);

	// FTickableGameObject: the calm-autosave clock and finishing async writes
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual ETickableTickType GetTickableTickType() const override { return ETickableTickType::Conditional; }
	virtual bool IsTickable() const override;
	virtual bool IsTickableWhenPaused() const override { return true; }   // async writes may finish under the menu
	virtual UWorld* GetTickableGameObjectWorld() const override;

private:
	/** Starts writing Save to Slot on a thread-pool task. */
	void BeginWrite(UDragonSaveGame* Save, const FString& Slot, double GatherMs);
	void FinishWrite(bool bOk, int32 Bytes, double SerializeMs);
	/** Starts a thumbnail capture; Done runs on the game thread with the JPEG (empty on failure/timeout). */
	void CaptureThumbnail(TFunction<void(TArray<uint8>)> Done);

	UPROPERTY(Transient) TObjectPtr<UDragonSaveGame> InFlight;
	UPROPERTY(Transient) TObjectPtr<UDragonSaveGame> Waiting;
	FString InFlightSlot, WaitingSlot;
	/** Blobs from the last load whose systems do not exist yet (Hunt, Atlas, Needs). */
	TMap<FName, FDragonSaveBlob> CarriedBlobs;
	float CalmTimer = 0.f;
	double KnotUntil = 0.0;
	bool bWriting = false;

	// --- package P3: private helpers ------------------------------------------------------------
	/** InFlight's journey: thumbnail (when one can be taken), then BeginWrite. */
	void StartPipeline(UDragonSaveGame* Save, const FString& Slot, double GatherMs, int64 PrevStamp);
	/** UGameViewportClient::OnScreenshotCaptured (bound only while a thumbnail is wanted). */
	void OnThumbnailPixels(int32 Width, int32 Height, const TArray<FColor>& Pixels);
	/** Back on the game thread with the encoded JPEG (Serial guards against a capture that timed out). */
	void OnThumbnailEncoded(uint32 Serial, TArray<uint8> Jpeg);
	/** Unhooks the screenshot delegate and shows the HUD again. */
	void EndThumbnailHook();
	bool CanCaptureThumbnail() const;
	/** Blocks until the thread-pool write (if any) is done: before a sync write, and on shutdown. */
	void WaitForWrite();
	void TickSelfTest(UWorld* World);
	UWorld* GetGameWorld() const;

	/** Slot time stamps (FDateTime ticks, 0 = empty) of one saga, so a ring choice never loads files. */
	void EnsureStamps(int32 Saga);
	void ScanStamps(int32 Saga);
	int64* FindStamp(int32 Saga, EDragonSaveKind Kind, int32 Index);
	/** Marks Save's slot as written now; returns the stamp it had (to give back if the save is dropped). */
	int64 ReserveSlot(const UDragonSaveGame* Save);
	void ReleaseSlot(const UDragonSaveGame* Save, int64 PrevStamp);
	void NoteSlot(const FString& Slot, int64 Stamp);
	/**
	 * A save not yet on disk (Older, bound for OlderSlot) that a newer write makes pointless: the
	 * same saga, not newer, and either automatic or bound for the very same slot. The player's own
	 * saves (manual, rest) in other slots never are: the game told them "saved".
	 */
	static bool IsSupersededBy(const UDragonSaveGame* Older, const FString& OlderSlot, int32 NewerSaga, const FDateTime& NewerDate, const FString& NewerSlot);

	TFunction<void(TArray<uint8>)> ThumbDone;
	FDelegateHandle ThumbHandle;
	TWeakObjectPtr<AHUD> ThumbHud;
	bool bThumbHudWasShown = true;
	bool bCapturing = false;
	uint32 ThumbSerial = 0;
	double ThumbStartedAt = 0.0;
	double ThumbMs = 0.0;
	int32 ThumbBytes = 0;

	TFuture<void> WriteFuture;
	double InFlightGatherMs = 0.0;
	double WaitingGatherMs = 0.0;
	int64 InFlightPrevStamp = 0;
	int64 WaitingPrevStamp = 0;
	double LastWriteMs = 0.0;
	// The last WriteSync (the quit save): Deinitialize asks it whether a save still waiting for its
	// thumbnail was superseded or must go to disk.
	bool bHasLastSync = false;
	int32 LastSyncSaga = 0;
	FDateTime LastSyncDate;
	FString LastSyncSlot;

	int32 StampSaga = 0;              // the saga SlotStamps describes (0: none scanned)
	TArray<int64> SlotStamps;         // [kind * 5 + index]

	bool bSelfTestPending = false;    // -SaveSelfTest, until it has run
	double SelfTestAt = 0.0;
};
