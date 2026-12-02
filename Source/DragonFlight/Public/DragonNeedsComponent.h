#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "DragonNeedsInput.h"
#include "Core/DragonJson.h"
#include "Core/DragonLiftCore.h"
#include "Core/DragonNeedsCore.h"
#include <vector>
#include "DragonNeedsComponent.generated.h"

class ADragonPawn;

/** What the pawn hands the component each frame, AFTER it moved (ADragonPawn::Tick). Metres, game seconds. */
struct DRAGONFLIGHT_API FNeedsPawnFrame
{
	FVector PosM = FVector::ZeroVector;     // his feet
	bool bAirborne = false;                 // flying, or flying in to land
	bool bGrounded = false;                 // on his feet, not swimming
	bool bSwimming = false;
	bool bResting = false;                  // lying spent (Collapse); M4b: asleep at a lair
	bool bCaptive = false;                  // caged, or being taken
	bool bBurst = false;
	bool bTurbo = false;
	bool bZoom = false;
	float SpeedMS = 0.f;
	float ClimbMS = 0.f;                    // Flight.ClimbVel (or the dive's sink)
	float Soak01 = 0.f;                     // the most water touched him this frame (TickWaterFlight, swimming, a plunge)
	bool bSprawled = false;                 // wings out to dry (the pawn decides)
	float GroundZM = 0.f;                   // the ground under him (the shore test)
	// M4b
	bool bClimbing = false;                 // the scramble (Wind -4/s)
};

/**
 * Gestr as an animal: Fed, Wind, Wet wings and Weariness (ROADMAP M4, C5, C6; SYS_OpenWorld §3; IMPL_M4 §2, §5).
 * On ADragonPawn (created in its constructor). Wraps DragonCore::Needs::Model (the rules) and samples the world
 * for it: ridge and vent lift (DragonCore::Lift over UDragonWorldSubsystem::HeightAt, ADragonSky::GetWind and
 * ADragonVents), rain and sun (ADragonSky), cold (UDragonWorldSubsystem::ColdAt, the snow line, night), the warm
 * shore, a lit cairn's heat (ADragonHearths::WarmthAt) and a vent's.
 *
 * Every frame (TickNeeds, after the pawn moved): the model ticks; GetFlightInput() is next frame's
 * FDragonNeedsInput (default, i.e. the pre-M4 flight, whenever the needs change nothing: a full Wind, dry wings,
 * no lift); BeatRate and Vignette01 feed the rig and the camera (C6: weariness never lags the input).
 *
 * -NoNeeds: nothing ticks, every read is "fresh dragon", the flight input stays default (the parity golden).
 * -Needs=off|gentle|natural picks the tuning (Gentle by default; ROADMAP Q11).
 * Telemetry: "[Lift] w=... ridge=... vent=... slope=... agl=... wind=..." once a second while he is in lift
 * (>= 0.3 m/s); with -DragonTelemetry or a scripted shot also "[Needs] fed=... wind=... wet=... wear=..." every 2 s.
 * Save: the "Needs" blob (DragonCore::Needs::State, version 1), through UDragonSaveSubsystem.
 */
UCLASS(ClassGroup = (Dragon), meta = (BlueprintSpawnableComponent))
class DRAGONFLIGHT_API UDragonNeedsComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UDragonNeedsComponent();
	virtual void BeginPlay() override;

	static UDragonNeedsComponent* Get(const UObject* WorldContext);

	/** False with -NoNeeds: no effect anywhere. */
	bool IsEnabled() const { return bEnabled; }
	void TickNeeds(float Dt, const FNeedsPawnFrame& In);
	/** The flight model's view (default = nothing). */
	const FDragonNeedsInput& GetFlightInput() const { return FlightInput; }

	// --- events -----------------------------------------------------------------------------------
	/** A fish swallowed: Fed added (0 when disabled). */
	float Eat(float FedValue);
	/** In the water: wet to at least Wet01. */
	void Soak(float Wet01);
	/** M4b: a shake sheds spray: Wet down to at most ToWet01. */
	void Shed(float ToWet01);
	/**
	 * M4b: what he carries in his feet (UDragonGrabComponent): kg, 0 = nothing. The flight input then caps the burst and
	 * the climb (DragonGroundCore.h Carry::LimitsFor; ClimbScale01 and BurstCap01/TurboCap01, the existing terms behind
	 * the needs' parity flag) and heavy loads drain Wind. With nothing carried the input is exactly as before.
	 */
	void SetCarryLoad(float MassKg);
	float GetCarryLoad() const { return CarryKg; }
	/** The warm shore under him last frame (0 off it): the wing-drag marks' "sand" test. */
	float GetSand01() const { return LastSand01; }
	void OnRollStarted();
	/** He slept Hours (a collapse's 2 h; M4b's lair rest). */
	void OnSlept(float Hours);

	// --- reads (HUD, rig, camera, shots) ----------------------------------------------------------
	float GetFed01() const { return bEnabled ? (float)(Model.Get().Fed / 100.0) : 1.f; }
	float GetWind01() const { return bEnabled ? (float)(Model.Get().Wind / 100.0) : 1.f; }
	/** The HUD's arc: Wind as a share of what he can hold now (weariness lowers the ceiling), so a full ceiling hides it. */
	float GetWindArc01() const { return bEnabled ? (float)FMath::Clamp(Model.Get().Wind / FMath::Max(Model.GetWindMax(), 1.0), 0.0, 1.0) : 1.f; }
	float GetWet01() const { return bEnabled ? (float)Model.Get().Wet : 0.f; }
	float GetWeariness01() const { return bEnabled ? (float)(Model.GetWeariness() / 100.0) : 0.f; }
	bool IsWindSpent() const { return bEnabled && Model.Get().bWindSpent; }
	bool IsHungry() const { return bEnabled && Model.GetTuning() != DragonCore::Needs::Tuning::Off && Model.IsHungry(); }
	/** Wingbeat rate and the vignette, from the worse of his needs' Weariness and the hunt's (C6). */
	float GetBeatRate() const { return BeatRate; }
	float GetVignette01() const { return Vignette01; }
	const DragonCore::Lift::Sample& GetLift() const { return Lift; }
	const DragonCore::Needs::Model& GetModel() const { return Model; }
	/** Shots and console: set the meters directly. */
	void DebugSet(float Fed, float Wind, float Wet, float Weariness);

	// --- save (C28: the "Needs" blob) ---------------------------------------------------------------
	DragonCore::Json CaptureData() const;
	void RestoreData(const DragonCore::Json& J);
	void ResetForNewSaga();

private:
	ADragonPawn* GetPawn() const;
	void GatherVents();
	/** The world around him: fills Frame's Rain/Sun/Cold/Sand/Cairn/Vent and the lift. */
	void SampleWorld(const FNeedsPawnFrame& In, DragonCore::Needs::Frame& F);

	DragonCore::Needs::Model Model;
	DragonCore::Lift::Sample Lift;
	std::vector<DragonCore::Lift::Vent> Vents;
	FDragonNeedsInput FlightInput;
	bool bEnabled = true;
	bool bVentsGathered = false;
	float VentRetryS = 0.f;
	float LastHours = -1.f;
	float LiftLogT = 0.f;
	float NeedsLogT = 0.f;
	float BeatRate = 1.f;
	float Vignette01 = 0.f;
	float WindMS = 0.f;
	bool bTelemetry = false;
	float CarryKg = 0.f;
	float LastSand01 = 0.f;
};
