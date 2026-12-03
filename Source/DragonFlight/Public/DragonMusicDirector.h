#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DragonMusicDirector.generated.h"

class UAudioComponent;
class USoundWaveProcedural;

/** The music director's states (MUSIC.md §5.1; M5 has the first two of the systemic set). */
UENUM()
enum class EDragonMusicState : uint8
{
	Silence,
	Explore,    // free roam: mus_x_sea_day (the composed Sea/Herring explore cue, Act I palette)
	Wonder,     // story wonder moments: mus_title (Gestr's wonder cue: the drop, the lit cairn, the naming)
	// M8a (IMPL_M8 §6): the story's hooks for Act II. Their cues (mus_tension, mus_hunt) come with the music rewrite; until a
	// render of them is found the state is held in silence (the previous cue fades out) and logged.
	Tension,    // a threat building (Ch VI: the turf-cutters' brands)
	Hunt        // the Tithe on him (Ch VI: the fowlers' ropes, the storm run)
};

/**
 * The adaptive score, M5's first cut (ROADMAP M5 "DragonMusicDirector.*: placeholder stems, Explore and Wonder
 * states"; MUSIC.md §5; IMPL_M5 §5.3). It plays the COMPOSED cues the music pipeline rendered (Tools/Music, renders
 * in Data/Downloads/MusicRenders/<cue>/deliver, or copied by `Tools/mini.sh music-assets` to Data/Audio/Music):
 * each state's cue as its full mix, intro (intro + the first loop pass, rendered together) then the loop file,
 * through ONE procedural stereo voice the director feeds itself (MUSIC.md §5.1) with per-sample gain ramps.
 *
 *   Silence rules (§5.6, simplified): free roam is silent by default; an Explore visit starts only on a reason (the
 *   first flight after a sleep, a new region, dawn or dusk), lasts one intro pass (about 2.8 min) and fades over
 *   4 s; then 90-300 s of silence before another may start. Fog and storm: no music. Story cues override (the
 *   "music" action and scene events: explore, wonder, silence), and a Wonder plays its pass, then hands back.
 *   Dialogue: ducks 6 dB under any story line.
 *   Off in unattended runs (-AutoShot / -Bench without -Saga or -Story, so the pixel and timing baselines hold),
 *   with -NoSound or -NoMusic, and when no render is found (logged once: the state machine still runs).
 * Logs: "[Music] state explore (reason) cue mus_x_sea_day ...", "[Music] fade ...".
 */
UCLASS()
class DRAGONFLIGHT_API UDragonMusicDirector : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonMusicDirector* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** A story cue: "explore", "wonder", "silence", "tension", "hunt" (or a cue id, mus_...). */
	void StoryCue(const FString& Cue);
	/** The systemic reasons (the needs' sleep, the HUD's arrival banner, the sky's dawn and dusk). */
	void NoteReason(const TCHAR* Reason);
	EDragonMusicState GetState() const { return State; }
	bool IsAudible() const { return bVoice && Gain > 0.01f; }
	/** Seconds of the current cue played. */
	double GetCueSeconds() const { return (double)Played / 48000.0; }

private:
	struct FCue
	{
		FString Id;
		TArray<int16> Intro, Loop;      // interleaved stereo, 48 kHz
		bool bTried = false;
		bool bOk = false;
	};
	FCue* CueFor(EDragonMusicState S);
	bool LoadCue(FCue& C);
	void Enter(EDragonMusicState S, const TCHAR* Why, bool bStory);
	void Feed(float Dt);
	bool CanPlay() const;

	FCue Explore, Wonder, Tension, Hunt;
	EDragonMusicState State = EDragonMusicState::Silence;
	UPROPERTY(Transient) TObjectPtr<UAudioComponent> Voice;
	UPROPERTY(Transient) TObjectPtr<USoundWaveProcedural> Wave;
	bool bVoice = false;
	bool bDisabled = false;
	bool bWarnedMissing = false;
	FCue* Playing = nullptr;
	bool bInLoop = false;
	int64 Cursor = 0;            // frame in the current file
	int64 Played = 0;            // frames of this cue played
	float Gain = 0.f, TargetGain = 0.f, GainRate = 0.25f;   // per second
	double SilenceUntil = 0.0;   // game seconds: no Explore visit before
	double Clock = 0.0;
	float PassS = 0.f;           // seconds left in this visit (then the fade)
	bool bStoryHeld = false;
	float LastHour = -1.f;
};
