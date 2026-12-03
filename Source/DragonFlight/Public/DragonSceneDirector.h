#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonSceneCore.h"
#include "DragonSceneDirector.generated.h"

class ACameraActor;
class ADragonPawn;
class ADragonSky;
class APlayerController;

/**
 * Plays JSON shot-script cutscenes (Data/Story/scenes/<id>.json; SYS_Tech §8), built from
 * ADragonPhotoDirector's view-target pattern: its own ACameraActor becomes the view target, the
 * camera follows DragonCore::EvaluateCamera(scene, t), and the previous view target comes back at
 * the end.
 *
 *  - Runs on REAL time (FApp::GetDeltaTime) and ticks while paused, so it is unaffected by the
 *    dilation it applies.
 *  - "Scene pause", not SetGamePaused: the dragon is frozen with CustomTimeDilation = 0 for the
 *    scene (restored after), unless the scene poses him in the air or on the ground at its start.
 *    The story director's beat clock stands still while IsPlaying().
 *  - Hold to skip: Space, Esc, Enter or pad A held SkipHoldSeconds (0.55 s); the prompt appears
 *    SkipPromptDelay (0.9 s) in (SYS_UI §5.13). The player controller ignores Esc while a scene
 *    plays (integrator edit), so Esc skips instead of opening the menu.
 *  - Letterbox bars and fades are view-model values the HUD draws (GetLetterbox01, GetFade01).
 *  - Lines in a scene go through UDragonDialogueSubsystem like any other ("say" events).
 *  - Deterministic for AutoShot: SeekAndHold(T) poses everything at time T and freezes there
 *    (shots scene_test_a/b/c in DragonPhotoDirector).
 *
 * One per world, spawned on first use (GetOrSpawn), registered with UDragonRegistry.
 * Console (non-Shipping): DF.ScenePlay <id>, DF.SceneStop, DF.SceneSeek <id> <t>.
 */
UCLASS()
class DRAGONFLIGHT_API ADragonSceneDirector : public AActor
{
	GENERATED_BODY()

public:
	ADragonSceneDirector();

	/** The world's director, nullptr if none was spawned yet. */
	static ADragonSceneDirector* Get(const UObject* WorldContext);
	static ADragonSceneDirector* GetOrSpawn(UWorld* World);
	/** True while any scene plays in this world (the controller's Esc check, saves, the story clock). */
	static bool IsScenePlaying(const UObject* WorldContext);

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;

	/** Plays a scene by id (looked up via UDragonStoryDirector::FindScene, loading story data if needed). */
	bool Play(FName SceneId);
	/** Plays a scene given directly (tests, AutoShot). */
	bool PlayData(const DragonCore::SceneData& InScene);
	/** Ends now, restoring the view, the dragon's dilation and the HUD; notifies the story director. */
	void Stop();
	/**
	 * Ends now and puts everything back like Stop(), but tells nobody it finished: a load is
	 * replacing the story, and the loaded save never saw this scene (UDragonSaveSubsystem::ApplySave).
	 */
	void Cancel();
	/** Hold-to-skip's effect: fades still fire, other events up to SkipToS are dropped, then Stop(). */
	void Skip();
	/**
	 * AutoShot: starts Scene if it is not the one playing, jumps to TimeS (firing only fade and
	 * letterbox events on the way, so the frame is right) and freezes there until Stop().
	 */
	void SeekAndHold(const DragonCore::SceneData& InScene, float TimeS);

	bool IsPlaying() const { return bPlaying; }
	FName GetSceneId() const { return SceneId; }
	float GetTime() const { return T; }
	float GetDuration() const { return static_cast<float>(Scene.DurationS); }

	// --- HUD view-model ------------------------------------------------------------------------
	/** 0..1 letterbox bars (11% of the screen height each at 1). */
	float GetLetterbox01() const { return Letterbox; }
	/** 0..1 black over the frame. */
	float GetFade01() const { return Fade; }
	/** 0..1 how far the skip hold has filled (the ring). */
	float GetSkipHold01() const { return SkipHold; }
	/** The "Hold to skip" prompt shows (0.9 s in, not when held for a shot). */
	bool ShowSkipPrompt() const;

	UPROPERTY(EditAnywhere, Category = "Scene") float SkipHoldSeconds = 0.55f;
	UPROPERTY(EditAnywhere, Category = "Scene") float SkipPromptDelay = 0.9f;
	UPROPERTY(EditAnywhere, Category = "Scene") float LetterboxSeconds = 0.6f;

private:
	void Begin();
	void ApplyCamera();
	void FireEvents(double T0, double T1, bool bOnlyVisual);
	void PoseDragonForScene();
	void TickSkipInput(float RealDt);
	void TickFades(float RealDt);
	void ResolveAnchor();

	UPROPERTY(Transient) TObjectPtr<ACameraActor> Camera;
	TWeakObjectPtr<AActor> PrevViewTarget;
	DragonCore::SceneData Scene;
	FName SceneId;
	bool bPlaying = false;
	bool bHeld = false;               // SeekAndHold: frozen
	float T = 0.f;
	float Letterbox = 0.f, LetterboxTarget = 0.f;
	float Fade = 0.f, FadeFrom = 0.f, FadeTo = 0.f, FadeT = 0.f, FadeDur = 0.f;
	float SkipHold = 0.f;
	DragonCore::Vec3 AnchorM;
	double AnchorYawDeg = 0.0;
	float SavedPawnDilation = 1.f;
	bool bSavedHud = true;

	// Implementers (package P6) may add private members and helpers.

	/** Restores what Begin changed. bRestoreWorld false: the world is going away, only notify. */
	void EndScene(bool bNotify, bool bRestoreWorld);
	void EnsureCamera();
	void ApplySky();
	void FireEvent(const DragonCore::SceneEvent& E, bool bOnlyVisual);
	void StartFade(float To, float Dur);
	/** Steps the timeline from FromT to ToT exactly: fades advance between events, so the result does not depend on frame times. */
	void Simulate(double FromT, double ToT, bool bOnlyVisual);
	APlayerController* GetPC() const;
	ADragonPawn* GetDragon() const;

	float LetterboxRate = 1.f;        // per second, toward LetterboxTarget
	/** FIX_Pass2: the scene's "lamp" (a lantern held off camera, a fire's glow); gone when the scene ends. */
	UPROPERTY(Transient) TObjectPtr<class UPointLightComponent> Lamp;
	void SetLamp(bool bOn, const FVector& AtM, float Candela, float RadiusM, const FLinearColor& Color);
	bool bSkipArmed = false;          // a skip key held when the scene began must be let go first
	TWeakObjectPtr<ADragonPawn> PosedPawn;
	bool bPawnScripted = false;       // air/ground: SetScript({}) at the end
	DragonCore::Vec3 DragonStartM;    // where he was put: a held frame frames this, not his live drift
	TWeakObjectPtr<ADragonSky> WeatherSky;
	bool bRestoreAutoWeather = false;
	bool bSavedAutoWeather = true;
	bool bWarnedDragonEvents = false;
};
