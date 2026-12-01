#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DragonDialogueCore.h"
#include "DragonDialogue.generated.h"

class UAudioComponent;
class USoundWaveProcedural;

/** A subtitle on screen (SYS_UI §5.12 / §14.4 FUiLine), ready to draw. */
struct DRAGONFLIGHT_API FDragonSubtitle
{
	FName LineId;
	FName SpeakerId;
	FText Speaker;                 // display name (FDragonIds), empty for the wordless dragon
	FText Text;                    // at most two lines, already split at 42 characters ("\n" between)
	FText Tag;                     // "*in the old tongue*"
	int32 ColourIdx = 0;           // 0..5
	FVector SourceM = FVector::ZeroVector;   // speaker position (metres) when known
	bool bHasSource = false;
	bool bAmbient = false;
	bool bDistant = false;         // beyond 35 m: tagged [distant]
	float Alpha = 1.f;
	float Age = 0.f;
	float Duration = 0.f;
};

/** The card shown the first time a named speaker talks in a scene (SYS_UI §5.12). */
struct DRAGONFLIGHT_API FDragonSpeakerCard
{
	FName SpeakerId;
	FText Name;
	FText Role;                    // FDragonIds::Gloss / the dialogue file's role key
	float Age = 0.f;
	float Duration = 3.5f;
};

/**
 * Lines, barks and the subtitle queue (ROADMAP M1B). Lines come from the dialogue table that
 * UDragonStoryDirector loaded (Data/Story/dialogue/<lang>/<name>.json).
 *
 *  - Say(id): the line is queued (at most two on screen; an interrupting line clears the rest);
 *    it shows for DragonCore::SubtitleSeconds (or the voice's length) and, when it has run its
 *    time, the story director is told (NotifyLineFinished), which is what "said" conditions and
 *    Listen beats wait on.
 *  - Voice: when the line has an "audio" path and Content/Audio/<path> exists, the WAV is decoded
 *    (DragonCore::ParseWav) and played 2D through a USoundWaveProcedural (the DragonSfx pattern,
 *    no audio assets). No file: subtitles only. (No TTS in M1B.)
 *  - Speaker cards: the first line of each named speaker per scene (ResetSceneCards at scene start).
 *
 * A tickable world subsystem: game time, paused with the game. Console (non-Shipping): DF.Say <id>.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonDialogueSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonDialogueSubsystem* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** Queues a line by id; SourceM (metres) for distance tags and the off-screen chevron. False if unknown. */
	bool Say(FName LineId, const FVector* SourceM = nullptr);
	/** A one-off subtitle not in the table (debug, barks without data). */
	void SayText(FName SpeakerId, const FText& Text, float Seconds);
	void StopAll();
	/** Any line showing or waiting (StoryContext::IsLinePlaying). */
	bool IsBusy() const { return Queue.IsBusy(); }
	bool IsLinePlaying(FName LineId) const;

	/** What the HUD draws, oldest first (at most two). Rebuilt each tick. */
	const TArray<FDragonSubtitle>& GetVisible() const { return Visible; }
	/** nullptr when no card shows. */
	const FDragonSpeakerCard* GetSpeakerCard() const { return Card.Duration > 0.f && Card.Age < Card.Duration ? &Card : nullptr; }
	/** A new scene: every speaker gets a card again. */
	void ResetSceneCards() { SpeakersCarded.Reset(); }

private:
	/** Plays the line's wav if it exists; returns its length in seconds (0: none). */
	float PlayVoice(const DragonCore::DialogueLine& Line);
	void RebuildVisible();
	/** The tick's work (ages lines, reports finished ones). The scene director also calls it to step a held scene. */
	void TickLines(float DeltaTime);
	/** Starts the decoded voice once its subtitle is actually on screen (a waiting line's voice waits with it). */
	void StartPendingVoice();
	void StopVoice();

	DragonCore::SubtitleQueue Queue;
	TMap<FName, FVector> Sources;            // line -> speaker position, for lines said with one
	TMap<FName, FText> AdHoc;                // SayText lines: id -> text
	TArray<FDragonSubtitle> Visible;
	FDragonSpeakerCard Card;
	TSet<FName> SpeakersCarded;
	UPROPERTY(Transient) TObjectPtr<UAudioComponent> Voice;
	UPROPERTY(Transient) TObjectPtr<USoundWaveProcedural> VoiceWave;
	uint32 AdHocCounter = 0;

	// Implementers (package P6) may add private members and helpers.

	/** SeekAndHold freezes the subtitles at the held moment and steps them itself (TickLines). */
	friend class ADragonSceneDirector;
	bool bHeldByScene = false;
	TMap<FName, FName> AdHocSpeakers;        // SayText lines: id -> speaker
	FName VoiceLine;                         // the line whose voice is playing
	FName PendingVoiceLine;                  // decoded, waiting for its subtitle to show
	TArray<int16> PendingPcm;
	int32 PendingRate = 0;
	int32 PendingChannels = 0;
	TSet<FName> WarnedLines;                 // unknown ids and bad wavs: one warning each
};
