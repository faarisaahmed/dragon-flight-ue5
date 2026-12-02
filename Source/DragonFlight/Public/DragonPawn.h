#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "InputCoreTypes.h"
#include "DragonFlightModel.h"
#include "DragonRestraintComponent.h"
#include "Core/DragonApproachCore.h"
#include "Core/DragonGroundCore.h"
#include "DragonPawn.generated.h"

class UCameraComponent;
class UPoseableMeshComponent;
class UDragonStandInComponent;
class UDragonRigComponent;
class UDragonWebRigComponent;
class ADragonPlasma;
class UDragonWindAudio;
class USkeletalMesh;
class ADragonCageCart;
class UStaticMeshComponent;
class UDragonNeedsComponent;
class UDragonPlacesComponent;
class UDragonGrabComponent;

/**
 * What his body is doing (ROADMAP M4 "locomotion enum"; Docs/Design/IMPL_M4.md §6). ADragonPawn::Tick dispatches on
 * it: Resting -> TickCollapse, Captured -> TickCaptive, Approach/Ground/Swim/Climb/Perch -> TickGround (the body on
 * its legs), Fly/Plunge/Carry -> TickFlight. M4b (IMPL_M4 §11): Climb -> TickClimb (the scramble), Perch rides
 * TickGround (set by the perch assist's arc), Carry rides TickFlight with the load's limits in the needs' flight input,
 * and Resting also covers sleeping at a lair (TickSleep).
 */
UENUM(BlueprintType)
enum class EDragonLocomotion : uint8
{
	Fly,        // the flight model (controls.js)
	Approach,   // flying in to land: wings working, legs reaching (bGrounded && bApproach)
	Ground,     // on his feet
	Swim,       // floating in the sea or a lake
	Plunge,     // the moment under the surface after a dive (PlungeT), still the flight model
	Climb,      // M4b: scrambling up a steep face (TickClimb)
	Perch,      // M4b: on a perch point (a ground stance: TickGround)
	Resting,    // lying down spent (Collapse), or asleep at a lair (M4b: TickSleep)
	Carry,      // M4b: flying with something in his feet (the creel; the flight model with the load's limits)
	Captured    // in the cage (Captive)
};

/**
 * The player dragon.
 *
 *  - Flight: FDragonFlightModel (controls.js, line for line).
 *  - The terrain "flight floor": a quarter-second look-ahead that lifts him over
 *    ridges, and real impacts only into cliff faces (main.js).
 *  - Landing, flare and camera-relative walking with the reverse cone.
 *  - The camera rig: the player owns yaw/pitch, position is smoothed relative to
 *    the focus, auto-trail after 0.7 s idle, occlusion, FOV with speed, lean.
 *  - Plasma fire on key-down with the 6-shot magazine.
 *
 * Everything is code — there are no input or animation assets to set up.
 * Keys are polled from the PlayerController with the web game's default
 * "wasd" scheme (Docs/Controls.md).
 */
UCLASS()
class DRAGONFLIGHT_API ADragonPawn : public APawn
{
	GENERATED_BODY()

public:
	ADragonPawn();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void CalcCamera(float DeltaTime, struct FMinimalViewInfo& OutResult) override;

	// --- Components ------------------------------------------------------------
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<USceneComponent> Feet;
	/** MPC_Weather: its Focus tells tree materials where the dragon is, so they clear the view. */
	UPROPERTY(Transient) TObjectPtr<class UMaterialParameterCollection> ViewMPC;
	/** Pitch and roll pivot, 1.45 m above the feet (BODY_CENTRE). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<USceneComponent> Attitude;
	/** Hangs the mesh back down to the feet; carries the wingbeat heave. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<USceneComponent> MeshPivot;
	/** The real dragon, once one is imported (see Docs/Dragon.md). Hidden while empty. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UPoseableMeshComponent> DragonMesh;
	/** Procedural stand-in made of primitives, used until a real dragon mesh exists. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonStandInComponent> StandIn;
	/** Drives the real mesh's bones procedurally from the flight state (wings, tail, neck, legs). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonRigComponent> Rig;
	/** The web game's own animation for its 152-bone dragon (wings.js / flightrig.js / dragonrig.js / gait.js). Used instead of Rig when the mesh has that skeleton. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonWebRigComponent> WebRig;
	/** M2: what holds him (nets, captivity straps), Weariness and Strain (C5: Health is gone). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonRestraintComponent> Restraint;
	/** M4: Fed, Wind, Wet wings and Weariness (C5, C6), and the lift he soars on. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonNeedsComponent> Needs;
	/** M4b: perch points, viewpoints, stones and cairns near him at 4 Hz; the perch assist; perch-and-listen. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonPlacesComponent> Places;
	/** M4b: grab and carry (the creel prototype, passenger comfort). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonGrabComponent> Grab;
	/** M2: the captivity hood, shown while hooded, set on his head each frame. */
	UPROPERTY(VisibleAnywhere, Category = "Dragon") TObjectPtr<UStaticMeshComponent> HoodMesh;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UCameraComponent> Camera;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonWindAudio> WindAudio;
	/** Rain, surf, the sea, the storm's roar. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<class UDragonAmbience> Ambience;
	float LastWingPhase = 0.f;

	// --- Tuning ----------------------------------------------------------------
	/** Mouse look sensitivity, radians per mouse count (web: 0.003 rad/px). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Controls") float MouseSensitivity = 0.0035f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Controls") bool bInvertX = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Controls") bool bInvertY = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Controls") float PadLookSpeed = 1.f;
	/** R2 = up (the web game's default). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Controls") bool bPadClimbInvert = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Gameplay") bool bDamage = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Gameplay") bool bCollide = true;
	/** Uniform scale on the dragon. 1 = life size (8.6 m nose to tail, 15.1 m span). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon") float DragonScale = 1.f;
	/** Skeletal dragon to use; if empty, /Game/Dragon/SK_Dragon/SkeletalMeshes/SK_Dragon then /Game/Dragon/SK_Dragon are tried, then the primitive stand-in. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon") TSoftObjectPtr<USkeletalMesh> DragonAsset;
	/** Yaw (degrees) that turns the imported mesh to face +X. With the web dragon the facing is measured off its skeleton and this is added on top. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon") float DragonMeshYaw = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Dragon|Fire") TSubclassOf<ADragonPlasma> PlasmaClass;

	// --- State for HUD / rig ---------------------------------------------------
	UFUNCTION(BlueprintPure, Category = "Dragon") bool IsGrounded() const { return bGrounded; }
	UFUNCTION(BlueprintPure, Category = "Dragon") float GetSpeedMS() const { return bGrounded ? WalkSpeed : Flight.ActiveSpeed; }
	UFUNCTION(BlueprintPure, Category = "Dragon") float GetAltitudeM() const { return PosM.Z; }
	UFUNCTION(BlueprintPure, Category = "Dragon") float GetAGL() const { return Agl; }
	/** C5 shim for M1C callers: 100 - Weariness. There is no Health any more. */
	UFUNCTION(BlueprintPure, Category = "Dragon") float GetHealth() const;
	UFUNCTION(BlueprintPure, Category = "Dragon") int32 GetShots() const { return Shots; }
	UFUNCTION(BlueprintPure, Category = "Dragon") bool IsAiming() const { return AimBlend > 0.5f; }
	UFUNCTION(BlueprintPure, Category = "Dragon") FString GetPrompt() const { return Prompt; }
	UFUNCTION(BlueprintPure, Category = "Dragon") float GetCompassDegrees() const;

	const FDragonFlightModel& GetFlight() const { return Flight; }
	float GetWalkSpeed() const { return WalkSpeed; }
	float GetWalkYaw() const { return WalkYaw; }
	bool IsFlaring() const { return bFlaring; }
	float GetKnifeCharge01() const { return Flight.KnifeCharge / FDragonFlightModel::KNIFE_HOLD; }
	FString GetModeName() const;
	/** The next spark shot's refill, 0..1 (0 when all are ready): the Slate HUD's pips. */
	float GetShotRecharge01() const;

	// --- M4: the animal (IMPL_M4 §6) ----------------------------------------------
	UDragonNeedsComponent* GetNeeds() const { return Needs; }
	EDragonLocomotion GetLocomotion() const { return Locomotion; }
	static const TCHAR* LocomotionName(EDragonLocomotion L);
	/** Perched on a perch point (only while grounded; cleared on take-off or walking off the top). */
	void SetPerched(bool bOn) { bPerched = bOn && bGrounded && !bSwimming; }
	bool IsPerched() const { return bPerched; }
	/** Carrying in his feet (UDragonGrabComponent sets it). */
	void SetCarrying(bool bOn) { bCarrying = bOn; }
	bool IsCarrying() const { return bCarrying; }

	// --- M4b: the ground verbs, perch, sleep (IMPL_M4 §11) ---------------------------------
	UDragonPlacesComponent* GetPlaces() const { return Places; }
	UDragonGrabComponent* GetGrab() const { return Grab; }
	/** How loud his approach is to a watcher at FromM (metres): the skittish rule's input (DragonApproachCore.h). */
	DragonCore::Approach::Stimulus MakeStimulus(const FVector& FromM) const;
	/** The perch assist: a guided 1.2 s flare onto TopM (metres), facing YawDeg, then perched. */
	void BeginPerch(const FVector& TopM, float YawDeg, FName PerchId);
	bool IsPerchArc() const { return PerchArcT >= 0.f; }
	FName GetPerchId() const { return bPerched ? PerchIdNow : NAME_None; }
	bool IsClimbing() const { return bClimbing; }
	/** A seal's shake from head to tail: sheds a third of the wet (the needs), throws spray. False on cooldown or dry. */
	bool ShakeSpray(bool bForce = false);
	bool IsShaking() const { return ShakeLeft > 0.f; }
	/** Asleep (a lair rest): he settles on his feet, wings out, body low; any move wakes him. HoldS < 0: until woken. */
	void BeginSleep(float HoldS);
	void EndSleep();
	bool IsSleeping() const { return bSleeping; }
	float GetSinceLandS() const { return SinceLandS; }
	/** Interact (R) held this frame (or by the script): the lair's rest, the creel. */
	bool IsInteractHeld() const { return bInteractHeldNow; }
	/** The wet wing-drag marks he has left (the Tíund's evidence; M6 reads it). */
	const DragonCore::Evidence::Log& GetDragMarks() const { return DragMarks; }
	/** Wings spread out to dry (wet, still on his feet): 0..1 as they open. */
	float GetSprawl01() const { return SprawlBlend; }
	bool IsSprawled() const { return bSprawled; }

	// --- M2: the hunt (IMPL_M2 §10 F) --------------------------------------------
	UDragonRestraintComponent* GetRestraint() const { return Restraint; }
	/** The restraint component took a net: the established first moment (Flight.Snare) and the snare ring. */
	void ApplyHuntHit(const FHuntHit& Hit, float SnareSeconds);
	/** C5: lies down where he is (3 s, then 2 game-hours); at sea or in the air, set down on the nearest dry ground. */
	void Collapse();
	bool IsCollapsed() const { return CollapseLeft > 0.f; }
	void SetCaptive(ADragonCageCart* Cart);
	void ReleaseCaptive(const FVector& NewPosM, float YawDeg, bool bInWater);
	bool IsCaptive() const { return Captive.IsValid(); }
	/** Taken (UDragonCaptivity Taking/Card): not yet in the cage, held where he went down. */
	bool IsBeingTaken() const;
	/** A load or a new saga (UDragonHuntSubsystem::ResetLive): out of any cage, no collapse, no snare. */
	void ResetHuntState();
	bool IsCrouching() const { return bCrouching; }
	float GetWet01() const { return Wet01; }
	/** Downwash under him this frame (0 = none); OutCentreM on the ground or water under him. */
	float GetDownwash(FVector& OutCentreM) const { OutCentreM = WashCentreM; return Wash01; }
	/** Side 0 left, 1 right: wing root, tip and the wing's up (m), from his attitude and fold (C25 hit volume, draped nets). */
	bool GetWingFrameM(int32 Side, FVector& OutRootM, FVector& OutTipM, FVector& OutUpM) const;
	FVector GetVelocityM() const { return bGrounded ? GroundVel : Flight.GetVelocity(); }
	/** Camera pitch relative to level (rad): the grounded burn wants it below -0.35. */
	float GetAimPitch() const { return -CamPitch; }
	bool ConsumeShots(int32 N);
	float GetSinceSparkShot() const { return SinceShot; }
	bool IsShotPending() const { return bShotPending; }

	/** Teleport (metres, UE axes) — debug and respawn. */
	void TeleportToM(const FVector& NewPosM, bool bAirborne = true);
	/** Photo mode: level flight at PosM (m) facing UE yaw YawDeg, chase camera snapped behind. */
	void PhotoPose(const FVector& PosM, float YawDeg);
	/** Photo mode: one bolt from the mouth at TargetM (m), as if the player fired. */
	void PhotoFire(const FVector& TargetM);
	FVector GetPosM() const { return PosM; }
	/** Photo mode: standing on the ground at PosM (m), facing UE yaw YawDeg. */
	void PhotoGround(const FVector& PosM, float YawDeg);
	/** Photo mode: set the flight speed (m/s) and the cruise speed W holds. */
	void PhotoSpeed(float MS);

	/** Scripted input for automated tests (the photo director): replaces the keys while bOn. */
	struct FDragonScript
	{
		bool bOn = false;
		float Move = 0.f, Vertical = 0.f, Turn = 0.f, WalkFwd = 0.f, WalkSide = 0.f;
		int32 Knife = 0;
		bool bLand = false, bSprint = false, bUpPressed = false;
		bool bAim = false;          // hold the aim button
		float AimPitch = -99.f;     // and hold the camera at this pitch (rad; -99: leave it)
		float AimYaw = -99.f;       // and this far right of his heading (rad; -99: leave it)
		float FireAt = -1.f;        // press fire at this script time (s)
		bool bInteract = false;     // M2: hold Interact (bite, the cart's pin)
		bool bFireHeld = false;     // M2: hold Fire (the ground burn: with AimPitch below -0.35)
		bool bCrouch = false;       // M4b: hold Crouch (the stalk)
	};
	void SetScript(const FDragonScript& In) { Script = In; ScriptTime = 0.f; }
	/** M4 shots: change the running script without restarting its clock. */
	FDragonScript& EditScript() { return Script; }
	/** Seconds the dragon itself has lived since SetScript (his own clock, for timing test shots). */
	float GetScriptTime() const { return ScriptTime; }
	bool IsSwimming() const { return bSwimming; }
	bool IsApproaching() const { return bApproach; }

	/** Ground height (m) under a UE-axis point in metres, excluding water and the dragon. */
	float SolidAtM(float X, float Y) const;
	/** The sea surface (m) at a point in metres: sea level plus the waves M_Sea is drawing there now. */
	float SeaAtM(float X, float Y) const;
	/** The water surface that counts here: a lake's where he is over one, else sea level (m). */
	float WaterLevelAtM(float X, float Y) const;

private:
	// --- Input ---------------------------------------------------------------
	struct FFrameInput
	{
		float Move = 0, Turn = 0, Vertical = 0, Strafe = 0;
		float WalkFwd = 0, WalkSide = 0;
		bool bSprint = false, bBurst = false, bLand = false, bFire = false, bFirePressed = false, bAim = false;
		bool bAlignDragon = false, bRecenter = false, bUpPressed = false, bPadUpTakeoff = false, bPadRun = false;
		int32 Knife = 0;
		float LookYaw = 0, LookPitch = 0; // radians this frame
		bool bLooked = false;
		float BoomDelta = 0;
		bool bInteract = false, bCrouch = false, bHuff = false, bTail = false;   // M2 verbs
	};
	FFrameInput GatherInput(float Dt);
	bool AnyDown(std::initializer_list<FKey> Keys) const;
	bool AnyPressed(std::initializer_list<FKey> Keys) const;
	static FVector2D ShapeStick(FVector2D V);
	static float ShapeTrigger(float V);

	// --- Movement ------------------------------------------------------------
	void TickFlight(float Dt, const FFrameInput& In);
	void TickGround(float Dt, const FFrameInput& In);
	void FlightFloor(float Dt);
	void CheckLanding(float Dt, const FFrameInput& In);
	void BeginApproach();
	void TouchDown(float Vz);
	/** bLeap: a deliberate take-off (legs drive up, or wings haul out of the water); false: he has run or fallen off an edge. */
	void TakeOff(bool bLeap = true);
	void ProbeLegs();
	void StepBody(float h, const FVector& WantV, float Kacc, float AccMax);
	void TickWaterFlight(float Dt);
	void WaterSpray(const FVector& AtM, const FVector& VelM, int32 N, float Size);
	void GroundAttitude(float X, float Y, float H, float& OutPitch, float& OutRoll, float& OutSteep) const;
	float Impact(const FVector& V, const FVector& N, bool bWater);
	void TickCondition(float Dt);
	void TickVerbs(float Dt, const FFrameInput& In);
	void TickCaptive(float Dt, const FFrameInput& In);
	void TickCollapse(float Dt);
	/** M4: the locomotion the flags describe (the dispatch in Tick; IMPL_M4 §6). */
	EDragonLocomotion ResolveLocomotion() const;
	/** M4: after the move, the needs' frame (and the sprawl to dry). */
	void TickNeedsFrame(float Dt, const FFrameInput& In);
	/** M4: a plunge into the sea over a shoal is a catch ("[Forage] catch=herring fed=+6"). */
	void PlungeCatch(const FVector& VelM);
	// M4b
	void TickPerchArc(float Dt);
	void TickClimb(float Dt, const FFrameInput& In);
	void BeginClimb(const FVector& UpDir);
	void EndClimb(const TCHAR* Why);
	void TickSleep(float Dt, const FFrameInput& In);
	void TickShake(float Dt);
	void LayDragMarks();
	float PerchArcT = -1.f;
	FVector PerchFrom = FVector::ZeroVector, PerchTo = FVector::ZeroVector;
	float PerchYawDeg = 0.f, PerchFromHeading = 0.f;
	FName PerchIdNow;
	bool bClimbing = false;
	float ClimbHoldT = 0.f, ClimbLogT = 0.f;
	FVector ClimbStartM = FVector::ZeroVector;
	bool bClimbSliding = false;
	float ShakeLeft = 0.f, ShakeCooldown = 0.f, ShakeRollDeg = 0.f;
	bool bSleeping = false;
	float SleepLeft = 0.f;
	bool bInteractHeldNow = false;
	float SinceLandS = 99.f, LandSinkMS = 0.f;
	float BodyLowerM = 0.f;
	bool bPrevSwimming = false;
	float SprawlPeak = 0.f;     // the widest the wings were spread since he last stood up (the drag marks' span)
	DragonCore::Evidence::Log DragMarks;
	EDragonLocomotion Locomotion = EDragonLocomotion::Fly;
	bool bPerched = false;
	bool bCarrying = false;
	float FrameSoak = 0.f;      // the most water that touched him this frame (the needs' Wet)
	float StillT = 0.f;         // seconds standing still (the sprawl)
	float SprawlBlend = 0.f;
	bool bSprawled = false;
	/** Where a spark leaves him (the rig's mouth socket, else 5.2 m ahead and 1.6 m up), m. */
	FVector MuzzleM() const;
	/** S1: someone within 3.5 m of the muzzle (the spark is held: any burst would be within 3 m of him). */
	bool IsPersonAtMuzzle(const FVector& MuzzleAtM) const;
	void UpdateDownwash(float Dt);
	FRestraintFrame MakeRestraintFrame(const FFrameInput& In) const;
	TWeakObjectPtr<ADragonCageCart> Captive;
	bool bCrouching = false;
	float Wet01 = 0.f;
	FVector WashCentreM = FVector::ZeroVector;
	float Wash01 = 0.f;
	float TailCooldown = 0.f, HuffCooldown = 0.f, SinceShot = 99.f, SnareStart = 0.f;
	float CollapseLeft = 0.f;
	int32 CollapseRing = -1;
	bool bCollapseFound = false;
	FVector CollapseBest = FVector::ZeroVector;
	float SparkHeldT = 0.f;          // "too close to loose a spark" prompt time left (S1: a man at the mouth)
	int32 PrevRollDir = 0;

	// --- Camera --------------------------------------------------------------
	void TickCamera(float Dt, const FFrameInput& In);
	float ViewAspect() const;

	// --- Fire ----------------------------------------------------------------
	void TickFire(float Dt, const FFrameInput& In);
	/** A queued shot leaves the mouth once the jaw is open (after this frame's pose). */
	void ReleaseShot(float Dt);
	bool bShotPending = false;
	bool bShotAtTarget = false;   // a photo shot: at ShotTargetM, not the aim
	FVector ShotTargetM = FVector::ZeroVector;
	float ShotDelay = 0.f;
	FVector AimPointM() const;

	// --- Visuals -------------------------------------------------------------
	void ApplyTransform();

	FDragonFlightModel Flight;
	FVector PosM = FVector::ZeroVector; // feet, metres, UE axes
	FVector PrevPosM = FVector::ZeroVector;
	float Agl = 0.f;
	FString Prompt;
	uint8 PromptPriority = 2;   // EDragonPromptPriority of Prompt (Movement unless the chart edge speaks)
	/** Offers Prompt to the prompt bus (every tick, also when held). */
	void PushPrompt();

	// Ground
	bool bGrounded = false;
	bool bFlaring = false;
	float WalkYaw = 0.f;
	float WalkSpeed = 0.f;
	FVector GroundVel = FVector::ZeroVector;
	float GroundPitch = 0.f, GroundRoll = 0.f, GroundPitchVel = 0.f, GroundRollVel = 0.f;
	float LandHold = 0.f;

	// The body on its legs (TickGround / StepBody): a mass on four spring-damper legs, each
	// foot finding the ground with a trace; traction limited by friction; buoyancy in the sea.
	struct FLeg { float Hx = 0.f, Hy = 0.f; float GroundZ = -1e4f; FVector Normal = FVector::UpVector; float Comp = 0.f; float Reach = 0.f; bool bContact = false; };
	FLeg Legs[4];
	int32 LegContacts = 0;
	float LegLoad = 0.f;          // weight on the legs, in g
	bool bApproach = false;       // flying in to land: wings working, feet not yet down
	bool ApproachDrop = false;    // K held: come down faster
	bool bSwimming = false;
	float Submerged = 0.f;
	float AirTime = 0.f;
	float YawRateG = 0.f;
	float WakeTimer = 0.f, SprayTimer = 0.f, SinceSplash = 99.f, LastWashPhase = 0.f;
	bool bTipWet[2] = { false, false };
	bool bFeetWet = false;
	float Shake = 0.f, ShakeT = 0.f;
	TWeakObjectPtr<AActor> Landscape;
	mutable TWeakObjectPtr<class ADragonSea> SeaActor;
	float SeaZ = 0.f, SeaVz = 0.f;   // the surface under him and how fast it is rising
	FDragonScript Script;
	float ScriptTime = 0.f;
	bool bTelemetry = false;
	float TelemetryT = 0.f;
	bool bFloorContact = false;

	// Condition (C5: Weariness and Strain live in the restraint component; no Health)
	float HitGrace = 0.f;
	float SinceHit = 99.f;
	float ScrapeTimer = 0.f;
	/** Seconds into a plunge through the sea surface (0 = none). */
	float PlungeT = 0.f;
	float PlungeDepth = 0.f;

	// Camera (web conventions; metres)
	bool bCamInit = false;
	float CamYaw = 0.f;
	float CamPitch = 0.3f;
	float DistBase = 11.f;
	float CamPath = 0.f;
	FVector CamLead = FVector::ZeroVector;
	FVector CamVel = FVector::ZeroVector;
	FVector FocusLag = FVector::ZeroVector;
	FVector CamRel = FVector::ZeroVector;
	FVector CamPosM = FVector::ZeroVector;
	FVector FocusM = FVector::ZeroVector;
	float BoomScale = 1.f;
	float HuntCamBlend = 0.f;   // hunted and low (AGL < 40): the chase camera 3 m higher and 8 deg down, so the camp shows past his back
	float LookIdle = 99.f;
	bool bRecentering = false;
	float FovV = 70.f;
	float CamLean = 0.f;
	float PendingYaw = 0.f, PendingPitch = 0.f;
	float AimBlend = 0.f;
	FVector LookAtM = FVector::ZeroVector;

	// Fire
	int32 Shots = 6;
	float FireCooldown = 0.f;
	float RechargeT = 0.f;

	// Wing heave from the rig (m), kept off the collision/camera
	float Heave = 0.f;
};
