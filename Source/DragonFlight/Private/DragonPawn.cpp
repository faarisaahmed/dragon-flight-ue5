#include "DragonPawn.h"
#include "DragonFlight.h"
#include "DragonWorldSubsystem.h"
#include "DragonStandInComponent.h"
#include "DragonRigComponent.h"
#include "DragonWebRigComponent.h"
#include "DragonPlasma.h"
#include "DragonGameMode.h"
#include "DragonPrompts.h"
#include "Camera/CameraComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "DragonLook.h"
#include "Engine/SkeletalMesh.h"
#include "DragonWindAudio.h"
#include "DragonSfx.h"
#include "GameFramework/PlayerController.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/GameInstance.h"
#include "WaterBodyActor.h"
#include "DragonFX.h"
#include "DragonWake.h"
#include "DragonSea.h"
#include "LandscapeProxy.h"
#include "EngineUtils.h"
#include "Misc/CommandLine.h"
#include "InputCoreTypes.h"
#include "UI/DragonInput.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntStructure.h"
#include "DragonCaptivity.h"
#include "DragonHuntSfx.h"
#include "DragonPerson.h"
#include "DragonRestraintComponent.h"
#include "Core/DragonHuntSafety.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "DragonNeedsComponent.h"
#include "DragonForageSubsystem.h"
#include "Core/DragonNeedsCore.h"
#include "DragonPlaces.h"
#include "DragonGrabComponent.h"
#include "DragonFlock.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonSky.h"
#include "Core/DragonPerchCore.h"
#include "DragonCoreBridge.h"

using F = FDragonFlightModel;

namespace
{
	constexpr float M = 100.f;              // cm per m
	constexpr float BODY_CENTRE = 1.45f;
	constexpr float SEA_LEVEL = 0.f;

	// Landing / ground (main.js, groundbody.js)
	constexpr float LAND_SPEED_T = 0.18f, LAND_AGL = 22.f, LAND_SLOPE_MAX = 0.95f, LAND_HOLD = 0.4f;
	constexpr float FOOT_R = 3.2f;
	constexpr float WALK_SPEED = 5.5f, RUN_SPEED = 15.f, WALK_TURN = 7.f, RUN_TURN = 3.6f, WALK_ACCEL = 7.f, RUN_ACCEL = 3.6f;
	constexpr float REVERSE_CONE = 120.f * PI / 180.f, REVERSE_FRAC = 0.5f;
	constexpr float FLARE_BRAKE = 2.2f, FLARE_SINK = 9.f, FLARE_TOUCH = 1.8f;
	constexpr float STEP_MAX = 1.1f, ATT_HZ = 3.f, ATT_ZETA = 0.8f, ATT_MAX = 0.7f;
	constexpr float G = 9.81f, GROUND_MU = 0.95f;
	// The body on its legs (metres at DragonScale 1): hips 1.25 m up, legs that reach 1.33 m
	// so his weight squats them 8 cm; a full crouch is 85 cm of give. Damping ratio ~0.55: a
	// landing settles in one dip and a half, as a big animal's does.
	constexpr float HIP_H = 1.25f, REST_COMP = 0.08f, LEG_L0 = HIP_H + REST_COMP, COMP_MAX = 0.85f, LEG_ZETA = 0.55f;
	constexpr float BUOYANCY = 2.5f;      // floats high: back, neck and head out of the water
	constexpr float HALF_SPAN = 7.4f;     // wingtip from the body's centre line

	// Health (health.js)
	constexpr float SAFE_CLOSING = 26.f, LETHAL_CLOSING = 130.f;

	// Camera (main.js)
	constexpr float PITCH_LIMIT = 1.5f, LOOK_SPIKE = 160.f, TRAIL_DELAY = 0.7f;
	constexpr float LEAD_MAX = 10.f, LEAD_CURVE = 1.5f, LOOK_HEIGHT = 1.5f;
	constexpr float DIST_SPEED = 10.f, OCCLUDE_CLEAR = 5.f, BOOM_HARD_MIN = 9.f, BOOM_MAX_LAG = 12.f;
	constexpr float AIM_BOOM = 0.55f, AIM_SHOULDER = 4.2f, AIM_RISE = 1.6f, AIM_FOV = 12.f;
	constexpr float FOV_BASE = 70.f, FOV_SPEED_GAIN = 24.f, FOV_TURBO = 14.f, FOV_LAMBDA = 3.f;
	constexpr int32 OCCLUDE_STEPS = 12;
	constexpr float PAD_LOOK_YAW = 2.9f, PAD_LOOK_PITCH = 2.0f;

	// Fire (plasma.js)
	constexpr float FIRE_COOLDOWN = 0.22f, RECHARGE_TIME = 2.6f, MUZZLE_SPEED = 600.f;
	constexpr int32 MAX_SHOTS = 6;

	float Smooth(float X, float A, float B)
	{
		const float T = FMath::Clamp((X - A) / (B - A), 0.f, 1.f);
		return T * T * (3.f - 2.f * T);
	}

	/** Boom direction from (camYaw, camPitch), web convention -> UE axes. */
	FVector BoomDir(float Yaw, float Pitch)
	{
		return FVector(FMath::Cos(Pitch) * FMath::Sin(Yaw), FMath::Cos(Pitch) * FMath::Cos(Yaw), FMath::Sin(Pitch));
	}
}

ADragonPawn::ADragonPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	AutoPossessPlayer = EAutoReceiveInput::Player0;

	Feet = CreateDefaultSubobject<USceneComponent>(TEXT("Feet"));
	RootComponent = Feet;

	Attitude = CreateDefaultSubobject<USceneComponent>(TEXT("Attitude"));
	Attitude->SetupAttachment(Feet);
	Attitude->SetRelativeLocation(FVector(0, 0, BODY_CENTRE * M));

	MeshPivot = CreateDefaultSubobject<USceneComponent>(TEXT("MeshPivot"));
	MeshPivot->SetupAttachment(Attitude);
	MeshPivot->SetRelativeLocation(FVector(0, 0, -BODY_CENTRE * M));

	DragonMesh = CreateDefaultSubobject<UPoseableMeshComponent>(TEXT("DragonMesh"));
	DragonMesh->SetupAttachment(MeshPivot);
	DragonMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	DragonMesh->bCastDynamicShadow = true;
	DragonMesh->SetGenerateOverlapEvents(false);

	StandIn = CreateDefaultSubobject<UDragonStandInComponent>(TEXT("StandIn"));
	StandIn->SetupAttachment(MeshPivot);

	Rig = CreateDefaultSubobject<UDragonRigComponent>(TEXT("Rig"));
	WebRig = CreateDefaultSubobject<UDragonWebRigComponent>(TEXT("WebRig"));
	// M2: what holds him, and the captivity hood (hidden until he is hooded).
	Restraint = CreateDefaultSubobject<UDragonRestraintComponent>(TEXT("Restraint"));
	// M4: Fed, Wind, Wet wings, Weariness and the lift he soars on (-NoNeeds: none of it).
	Needs = CreateDefaultSubobject<UDragonNeedsComponent>(TEXT("Needs"));
	// M4b: places near him (perch, listen) and what he carries.
	Places = CreateDefaultSubobject<UDragonPlacesComponent>(TEXT("Places"));
	Grab = CreateDefaultSubobject<UDragonGrabComponent>(TEXT("Grab"));
	HoodMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Hood"));
	HoodMesh->SetupAttachment(Feet);
	HoodMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	HoodMesh->SetGenerateOverlapEvents(false);
	HoodMesh->SetUsingAbsoluteLocation(true);
	HoodMesh->SetUsingAbsoluteRotation(true);
	HoodMesh->SetUsingAbsoluteScale(true);
	HoodMesh->SetVisibility(false);
	HoodMesh->SetCastShadow(true);

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Feet);
	Camera->SetUsingAbsoluteLocation(true);
	Camera->SetUsingAbsoluteRotation(true);
	Camera->bConstrainAspectRatio = false;
	Camera->PostProcessBlendWeight = 0.f;

	WindAudio = CreateDefaultSubobject<UDragonWindAudio>(TEXT("WindAudio"));
	WindAudio->SetupAttachment(Feet);
	Ambience = CreateDefaultSubobject<UDragonAmbience>(TEXT("Ambience"));
	Ambience->SetupAttachment(Feet);

	PlasmaClass = ADragonPlasma::StaticClass();
}

void ADragonPawn::BeginPlay()
{
	Super::BeginPlay();
	PosM = GetActorLocation() / M;
	PrevPosM = PosM;
	SetActorScale3D(FVector(DragonScale));
	// A skeletal mesh with no skeleton asserts in UPoseableMeshComponent::AllocateTransformData,
	// so anything without one is refused and the stand-in is used instead.
	auto Usable = [](const USkeletalMesh* A) { return A && A->GetSkeleton() != nullptr; };
	if (DragonMesh->GetSkinnedAsset() && !DragonMesh->GetSkinnedAsset()->GetSkeleton())
	{
		UE_LOG(LogDragon, Warning, TEXT("Dragon mesh %s has no skeleton; ignoring it."), *DragonMesh->GetSkinnedAsset()->GetName());
		DragonMesh->SetSkinnedAssetAndUpdate(nullptr);
	}
	if (!DragonMesh->GetSkinnedAsset())
	{
		USkeletalMesh* Asset = nullptr;
		auto Try = [&](USkeletalMesh* A, const TCHAR* What)
		{
			if (Asset || !A) return;
			if (Usable(A)) Asset = A;
			else UE_LOG(LogDragon, Warning, TEXT("Dragon mesh %s (%s) has no skeleton; skipping it."), *A->GetPathName(), What);
		};
		Try(DragonAsset.IsNull() ? nullptr : DragonAsset.LoadSynchronous(), TEXT("DragonAsset"));
		// The Night Fury by Fulonimation Studios (https://ko-fi.com/fulonimationstudios) first; -OldDragon for the web model.
		if (!FParse::Param(FCommandLine::Get(), TEXT("OldDragon")))
			Try(LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/DragonFulo/SK_DragonFulo/SkeletalMeshes/SK_DragonFulo.SK_DragonFulo")), TEXT("Fulonimation Studios Night Fury"));
		Try(LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Dragon/SK_Dragon/SkeletalMeshes/SK_Dragon.SK_Dragon")), TEXT("Interchange import"));
		Try(LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Dragon/SK_Dragon.SK_Dragon")), TEXT("legacy path"));
		if (Asset) DragonMesh->SetSkinnedAssetAndUpdate(Asset);
		else UE_LOG(LogDragon, Log, TEXT("No usable dragon skeletal mesh; using the stand-in."));
	}
	DragonMesh->SetRelativeRotation(FRotator(0.f, DragonMeshYaw, 0.f));
	// The captivity hood: the kit's (Data/Hunt/dragon_hood.glb), else a plain sphere until the kit is imported.
	if (UStaticMesh* Hood = FDragonPersonKits::LoadKitMesh(TEXT("dragon_hood"))) HoodMesh->SetStaticMesh(Hood);
	else HoodMesh->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere")));
	const bool bHasMesh = DragonMesh->GetSkinnedAsset() != nullptr;
	DragonMesh->SetVisibility(bHasMesh);
	// The hero is always on screen: keep full detail (and LOD0's materials) at chase distance.
	DragonMesh->SetForcedLOD(1);
	StandIn->SetStandInVisible(!bHasMesh);
	if (bHasMesh)
	{
		// The web game's own dragon gets the web game's own animation; anything
		// else gets the generic, data-driven rig.
		if (UDragonWebRigComponent::IsWebSkeleton(DragonMesh->GetSkinnedAsset()) && WebRig->Bind(DragonMesh))
		{
			DragonMesh->SetRelativeTransform(WebRig->GetMeshRelativeTransform() * FTransform(FRotator(0.f, DragonMeshYaw, 0.f)));
			// Wing tips beat well outside the bind-pose bounds.
			DragonMesh->SetBoundsScale(2.f);
			// The model's own fin styles (the -NewLook brimdreki fins are applied by the rig's bind instead).
			if (WebRig->IsFulo() && FDragonLook::IsOldLook()) WebRig->SetFinStyle(UDragonWebRigComponent::SavedFinStyle());
		}
		else
		{
			Rig->Bind(DragonMesh);
		}
	}

	// The four legs: hips 1.6 m fore and aft of the centre of mass, 0.75 m either side.
	Legs[0].Hx = 1.6f; Legs[0].Hy = -0.75f;
	Legs[1].Hx = 1.6f; Legs[1].Hy = 0.75f;
	Legs[2].Hx = -1.6f; Legs[2].Hy = -0.75f;
	Legs[3].Hx = -1.6f; Legs[3].Hy = 0.75f;
	{ TActorIterator<ALandscapeProxy> It(GetWorld()); if (It) Landscape = *It; }
	bTelemetry = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));

	// Face away from the camera, as the web game does on its first frame.
	CamYaw = F::YawToHeading(GetActorRotation().Yaw) + PI;
	Flight.SetHeading(CamYaw + PI);
}

void ADragonPawn::CalcCamera(float DeltaTime, FMinimalViewInfo& OutResult)
{
	Camera->GetCameraView(DeltaTime, OutResult);
}

// ===========================================================================
// Input
// ===========================================================================
bool ADragonPawn::AnyDown(std::initializer_list<FKey> Keys) const
{
	const APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC) return false;
	for (const FKey& K : Keys) if (PC->IsInputKeyDown(K)) return true;
	return false;
}

bool ADragonPawn::AnyPressed(std::initializer_list<FKey> Keys) const
{
	const APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC) return false;
	for (const FKey& K : Keys) if (PC->WasInputKeyJustPressed(K)) return true;
	return false;
}

FVector2D ADragonPawn::ShapeStick(FVector2D V)
{
	// gamepad.js: radial deadzone 0.10, curve 0.78 t^2 + 0.22 t up to 0.98.
	const float Mag = V.Size();
	if (Mag < 0.10f) return FVector2D::ZeroVector;
	const float T = FMath::Min(1.f, (Mag - 0.10f) / (0.98f - 0.10f));
	const float Shaped = 0.78f * T * T + 0.22f * T;
	return V * (Shaped / Mag);
}

float ADragonPawn::ShapeTrigger(float V)
{
	return V < 0.045f ? 0.f : (V - 0.045f) / (1.f - 0.045f);
}

ADragonPawn::FFrameInput ADragonPawn::GatherInput(float Dt)
{
	FFrameInput In;
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC) return In;

	// Keyboard: everything under the left hand around WASD, so the right hand stays on the mouse
	// (look, LMB fire, RMB aim, wheel zoom, middle button recentre). The web game's right-hand
	// keys (J K L ; O P I U) still work as alternates. Since M1C the keys come from the action table
	// (Data/Input/bindings.json, rebindable): the defaults are exactly the old lists, read with the
	// same IsInputKeyDown / WasInputKeyJustPressed calls (DragonFlight.UI.InputParity checks it).
	const FDragonActions& Act = FDragonActions::Get();
	using EA = EDragonAction;
	using ED = EDragonDevices;
	const bool W = Act.Down(PC, EA::Faster), S = Act.Down(PC, EA::Slower), A = Act.Down(PC, EA::TurnLeft), D = Act.Down(PC, EA::TurnRight);
	In.Move = (W ? 1.f : 0.f) - (S ? 1.f : 0.f);
	In.Turn = (A ? 1.f : 0.f) - (D ? 1.f : 0.f); // + left
	In.WalkFwd = In.Move;
	In.WalkSide = (D ? 1.f : 0.f) - (A ? 1.f : 0.f);
	In.Vertical = (Act.Down(PC, EA::Climb) ? 1.f : 0.f) - (Act.Down(PC, EA::Sink) ? 1.f : 0.f);
	In.bUpPressed = Act.Pressed(PC, EA::Climb);
	In.bSprint = Act.Down(PC, EA::Sprint);
	In.bBurst = Act.Down(PC, EA::Burst);
	In.Strafe = (Act.Down(PC, EA::StrafeRight) ? 1.f : 0.f) - (Act.Down(PC, EA::StrafeLeft) ? 1.f : 0.f);
	const bool KL = Act.Down(PC, EA::KnifeLeft);
	const bool KR = Act.Down(PC, EA::KnifeRight);
	In.Knife = KR ? -1 : KL ? 1 : 0;
	In.bLand = Act.Down(PC, EA::Land);
	In.bFire = Act.Down(PC, EA::Fire);
	In.bFirePressed = Act.Pressed(PC, EA::Fire, ED::KeyboardMouse);
	In.bAim = Act.Down(PC, EA::Aim);
	In.bAlignDragon = Act.Pressed(PC, EA::FaceCamera);
	In.bRecenter = Act.Pressed(PC, EA::Recentre);
	// M2 verbs (ROADMAP C32/C33). Reading them changes nothing in flight.
	In.bInteract = Act.Down(PC, EA::Interact);
	In.bCrouch = Act.Down(PC, EA::Crouch);
	In.bHuff = Act.Pressed(PC, EA::Huff);
	In.bTail = Act.Pressed(PC, EA::TailSweep);

	// Gamepad sticks and triggers.
	// (the same analog keys; the table only trades the sticks over when "Swap sticks" is on)
	const FVector2D LS = ShapeStick(FVector2D(Act.Axis(PC, EDragonAxis::TurnX), Act.Axis(PC, EDragonAxis::MoveY)));
	const FVector2D RS = ShapeStick(FVector2D(Act.Axis(PC, EDragonAxis::LookX), Act.Axis(PC, EDragonAxis::LookY)));
	const float R2 = ShapeTrigger(Act.Axis(PC, EDragonAxis::TriggerR));
	const float L2 = ShapeTrigger(Act.Axis(PC, EDragonAxis::TriggerL));
	if (FMath::Abs(LS.Y) > 0.02f) In.Move = FMath::Clamp(In.Move + (float)(FMath::Sign(LS.Y) * LS.Y * LS.Y), -1.f, 1.f);
	In.Turn = FMath::Clamp(In.Turn - (float)LS.X, -1.f, 1.f);
	const float PadV = bPadClimbInvert ? (R2 - L2) : (L2 - R2);
	In.Vertical = FMath::Clamp(In.Vertical + PadV, -1.f, 1.f);
	In.bPadUpTakeoff = (bPadClimbInvert ? R2 : L2) > 0.6f;
	// The fire trigger is R2 on pad only when climb is not on R2; by default fire = mouse/U.
	if (bPadClimbInvert) In.bFire = Act.Down(PC, EA::Fire, ED::KeyboardMouse);
	{
		// On foot the pad gets an extra 0.12 per-axis deadzone and runs past 0.92.
		auto DZ = [](float V) { return FMath::Abs(V) < 0.12f ? 0.f : V; };
		In.WalkFwd += DZ(LS.Y);
		In.WalkSide += DZ(LS.X);
		In.bPadRun = LS.Size() > 0.92f;
	}

	// Look: mouse (buffered, drained at lambda 34) and right stick.
	float MX = 0.f, MY = 0.f;
	PC->GetInputMouseDelta(MX, MY);
	if (FMath::Abs(MX) > LOOK_SPIKE || FMath::Abs(MY) > LOOK_SPIKE) { MX = 0.f; MY = 0.f; }
	// The weather/time panel has the mouse: no looking, no firing with the buttons.
	const ADragonPlayerController* DPC = Cast<ADragonPlayerController>(PC);
	if (DPC && DPC->bPanelOpen)
	{
		MX = MY = 0.f;
		In.bFire = Act.Down(PC, EA::Fire, ED::Keyboard | ED::Pad);
		In.bFirePressed = Act.Pressed(PC, EA::Fire, ED::Keyboard);
		In.bAim = Act.Down(PC, EA::Aim, ED::Keyboard);
	}
	PendingYaw -= MX * MouseSensitivity * (bInvertX ? -1.f : 1.f);
	// UE mouse Y is up-positive. Web: mouse up raises the camera over him (camPitch increases).
	PendingPitch += MY * MouseSensitivity * (bInvertY ? -1.f : 1.f);
	const float K = F::Damp(34.f, Dt);
	In.LookYaw = PendingYaw * K;
	In.LookPitch = PendingPitch * K;
	PendingYaw -= In.LookYaw;
	PendingPitch -= In.LookPitch;
	In.LookYaw -= RS.X * PAD_LOOK_YAW * PadLookSpeed * Dt;
	In.LookPitch += RS.Y * PAD_LOOK_PITCH * PadLookSpeed * Dt;
	In.bLooked = FMath::Abs(MX) + FMath::Abs(MY) > 0.f || RS.SizeSquared() > 0.f;

	In.BoomDelta = (Act.Down(PC, EA::BoomOut, ED::Pad) ? 1.f : 0.f) - (Act.Down(PC, EA::BoomIn, ED::Pad) ? 1.f : 0.f);
	if (Act.Pressed(PC, EA::BoomOut, ED::KeyboardMouse)) In.BoomDelta += 6.f / FMath::Max(Dt, 1e-3f) / 22.f;
	if (Act.Pressed(PC, EA::BoomIn, ED::KeyboardMouse)) In.BoomDelta -= 6.f / FMath::Max(Dt, 1e-3f) / 22.f;
	if (Act.Pressed(PC, EA::CruiseReset)) Flight.CurrentForwardSpeed = F::SPEED_CRUISE;
	if (Script.bOn)
	{
		// Scripted tests (the photo director): these stand in for the keys.
		In.Move = Script.Move; In.Vertical = Script.Vertical; In.Turn = Script.Turn;
		In.WalkFwd = Script.WalkFwd; In.WalkSide = Script.WalkSide; In.Knife = Script.Knife;
		In.bLand = Script.bLand; In.bSprint = Script.bSprint; In.bUpPressed = Script.bUpPressed;
		Script.bUpPressed = false;
		In.bAim = Script.bAim;
		if (Script.AimPitch > -90.f) { CamPitch = Script.AimPitch; In.LookPitch = 0.f; }
		if (Script.AimYaw > -90.f) { CamYaw = (bGrounded ? WalkYaw : Flight.Heading) + PI + Script.AimYaw; In.LookYaw = 0.f; }
		In.bFirePressed = In.bFire = Script.FireAt >= 0.f && ScriptTime >= Script.FireAt && ScriptTime - Dt < Script.FireAt;
		if (Script.bFireHeld) In.bFire = true;
		In.bInteract = Script.bInteract; In.bCrouch = Script.bCrouch; In.bHuff = false; In.bTail = false;
	}
	return In;
}

// ===========================================================================
// Tick
// ===========================================================================
void ADragonPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Dt = FMath::Min(DeltaSeconds, 0.1f);
	// A held pawn (Dt 0) still offers last frame's prompt, so the HUD never loses it for a frame.
	if (Dt <= 0.f) { PushPrompt(); return; }

	// Pick up anything that moved us (teleport, editor).
	PrevPosM = PosM;
	if (Script.bOn) ScriptTime += Dt;
	FFrameInput In = GatherInput(Dt);
	if (IsBeingTaken())
	{
		// Taken (the 2.5 s fade and the card): he lies where they brought him down until the cage takes
		// him; nothing he presses moves him, only the camera looks about.
		FFrameInput Held;
		Held.LookYaw = In.LookYaw; Held.LookPitch = In.LookPitch; Held.bLooked = In.bLooked;
		Held.BoomDelta = In.BoomDelta; Held.bRecenter = In.bRecenter;
		In = Held;
	}

	Prompt.Reset();
	PromptPriority = (uint8)EDragonPromptPriority::Movement;
	SinceShot += Dt;
	bInteractHeldNow = In.bInteract;
	// M2: what holds him decides what the wings and legs may do this frame. With nothing on him the
	// flight input stays default and flight is bit-identical (DragonRestraintInput.h).
	if (Restraint) Restraint->TickRestraint(Dt, MakeRestraintFrame(In));
	PrevRollDir = Flight.RollDir;
	FrameSoak = 0.f;
	// M4: one dispatch on what his body is doing (the same order as the old if-chain: spent, caged, on his
	// feet or in the water, flying). Climb, Perch and Carry are M4b's and ride the ground and flight ticks.
	Locomotion = ResolveLocomotion();
	if (PerchArcT >= 0.f) TickPerchArc(Dt);   // M4b: the perch assist's guided flare (not the flight model)
	else switch (Locomotion)
	{
	case EDragonLocomotion::Resting: if (bSleeping) TickSleep(Dt, In); else TickCollapse(Dt); break;
	case EDragonLocomotion::Captured: TickCaptive(Dt, In); break;
	case EDragonLocomotion::Climb: TickClimb(Dt, In); break;
	case EDragonLocomotion::Approach:
	case EDragonLocomotion::Ground:
	case EDragonLocomotion::Swim:
	case EDragonLocomotion::Perch: TickGround(Dt, In); break;
	case EDragonLocomotion::Fly:
	case EDragonLocomotion::Plunge:
	case EDragonLocomotion::Carry: TickFlight(Dt, In); break;
	}
	Locomotion = ResolveLocomotion();
	if (!bGrounded && bPerched)
	{
		UE_LOG(LogDragon, Display, TEXT("[Places] perch %s lost: off his feet at (%.1f, %.1f, %.1f), walk %.2f m/s, agl %.1f"), *PerchIdNow.ToString(), PosM.X, PosM.Y, PosM.Z, WalkSpeed, Agl);
		bPerched = false;
	}
	SinceLandS += Dt;
	TickShake(Dt);

	TickCondition(Dt);
	UpdateDownwash(Dt);
	TickVerbs(Dt, In);
	TickFire(Dt, In);
	TickNeedsFrame(Dt, In);
	// M4b: places near him (4 Hz), the perch-and-listen beat, and what he carries.
	if (Places) Places->TickPlaces(Dt);
	if (Grab) Grab->TickGrab(Dt, In.bInteract);
	PushPrompt();
	ApplyTransform();

	// Rig / stand-in animation read the flight state.
	const FDragonFlightState FS = Flight.GetFlightState();
	Heave = 0.f;
	if (StandIn && StandIn->IsStandInVisible()) Heave = StandIn->Animate(Dt, FS, bGrounded, WalkSpeed, bFlaring);
	if (WebRig && WebRig->IsBound())
	{
		FDragonWebRigInput WI;
		WI.FS = FS;
		WI.bBoost = Flight.bBursting;
		WI.bGrounded = bGrounded && !bApproach;   // flying in, the wings are still working
		WI.bFlaring = bFlaring;
		WI.WingBindL = Restraint ? Restraint->GetWingBind(0) : 0.f;
		WI.WingBindR = Restraint ? Restraint->GetWingBind(1) : 0.f;
		WI.bHooded = Restraint && Restraint->IsHooded();
		WI.GroundSpeed = FMath::Abs(WalkSpeed) / FMath::Max(DragonScale, 0.01f);
		WI.MaxGroundSpeed = RUN_SPEED / FMath::Max(DragonScale, 0.01f);
		// aim.js setTarget: the head turns toward the crosshair's point, off his heading and flight path.
		// Aiming (in the air or on his feet) his head turns to look down the line the bolt will take.
		WI.bAimActive = AimBlend > 0.3f && !bApproach;
		// M4 (C6): weariness slows the beat; wet and still on his feet he spreads his wings to dry.
		WI.BeatRate = Needs ? Needs->GetBeatRate() : 1.f;
		WI.WingSpread01 = SprawlBlend;
		if (WI.bAimActive)
		{
			const float Hd = bGrounded ? WalkYaw : Flight.Heading;
			const float Ref = bGrounded ? GroundPitch : Flight.PathAngle;
			const FVector D = (AimPointM() - (PosM + FVector(0, 0, 1.6f * DragonScale))).GetSafeNormal();
			WI.AimYaw = FMath::Clamp(F::AngleDelta(Hd, FMath::Atan2(D.X, D.Y)), -1.20f, 1.20f);
			WI.AimPitch = FMath::Clamp(FMath::Asin(FMath::Clamp(D.Z, -1.0, 1.0)) - Ref, -0.78f, 0.78f);
		}
		WI.GroundAtM = [this](float X, float Y) { return SolidAtM(X, Y); };
		Heave = WebRig->Animate(Dt, WI);
	}
	else if (Rig && Rig->IsBound()) Heave = Rig->Animate(Dt, FS, bGrounded, WalkSpeed, bFlaring);
	{
		// The captivity hood sits over his eyes (the rig's mouth socket, pushed back along the head).
		const bool bHood = Restraint && Restraint->IsHooded();
		HoodMesh->SetVisibility(bHood);
		if (bHood)
		{
			const float Hd = bGrounded ? WalkYaw : Flight.Heading;
			FVector MouthCm = (PosM + FVector(0, 0, 1.6f * DragonScale) + F::Forward(Hd) * (5.2f * DragonScale)) * M;
			if (WebRig && WebRig->IsBound()) WebRig->GetMouthWorld(MouthCm);
			HoodMesh->SetWorldLocationAndRotation(MouthCm - F::Forward(Hd) * (60.f * DragonScale), FRotator(0.f, F::HeadingToYaw(Hd), 0.f));
			HoodMesh->SetWorldScale3D(FVector(DragonScale));
		}
	}
	{
		// M4b: the stalk's crouch and sleep bring the body down (the legs' gait keeps the feet on the ground).
		const float Want = bSleeping ? 0.55f : (bCrouching && bGrounded && !bSwimming) ? 0.35f : 0.f;
		BodyLowerM += (Want - BodyLowerM) * F::Damp(3.f, Dt);
	}
	MeshPivot->SetRelativeLocation(FVector(0, 0, (-BODY_CENTRE + Heave - BodyLowerM * DragonScale) * M));

	TickCamera(Dt, In);
	{
		// M4 (C6): weariness darkens the edges a little (the camera's own post-process, only while it shows).
		const float Vig = Needs ? Needs->GetVignette01() : 0.f;
		if (Vig > 0.002f)
		{
			Camera->PostProcessSettings.bOverride_VignetteIntensity = true;
			Camera->PostProcessSettings.VignetteIntensity = 0.25f + 0.7f * Vig;
			Camera->PostProcessBlendWeight = 1.f;
		}
		else if (Camera->PostProcessBlendWeight != 0.f)
		{
			Camera->PostProcessSettings.bOverride_VignetteIntensity = false;
			Camera->PostProcessBlendWeight = 0.f;
		}
	}
	ReleaseShot(Dt);
	WindAudio->SetFlight(bGrounded ? 0.f : Flight.GetSpeedRatio(), bGrounded ? 0.f : Flight.GetTurboT(), bGrounded);
	if (bGrounded && Ambience && !bSwimming) Ambience->SetSkim(0.f);
	// Wingbeats: a push of air at the start of each downstroke, loud in a hover or a hard
	// climb, gone in a glide.
	if (WebRig && (!bGrounded || bApproach))
	{
		const float Ph = WebRig->GetWingPhase01();
		if (Ph < LastWingPhase - 0.5f)
		{
			const float Strength = FMath::Clamp((WebRig->GetWingAmp() - 0.12f) / 0.5f, 0.f, 1.f) * (1.f - WebRig->GetGlide());
			const float Beat = FMath::Max(0.2f, WebRig->GetDownstroke() * 0.9f);
			DragonSfx::Wingbeat(this, GetActorLocation(), Strength, Beat);
		}
		LastWingPhase = Ph;
	}
}

void ADragonPawn::TickFlight(float Dt, const FFrameInput& In)
{
	FDragonFlightInput FI;
	FI.Move = In.Move;
	FI.bSprint = In.bSprint;
	FI.bBurst = In.bBurst;
	FI.Turn = In.Turn;
	FI.Vertical = In.Vertical;
	FI.Strafe = In.Strafe;
	FI.KnifeWant = In.Knife;
	FI.bAlignRequest = In.bAlignDragon;
	FI.CamYaw = CamYaw;
	FI.Restraint = Restraint ? Restraint->GetFlightInput() : FDragonRestraintInput();
	// M4: lift, wet wings, the Wind (default whenever they change nothing, and with -NoNeeds: DragonNeedsInput.h).
	FI.Needs = Needs ? Needs->GetFlightInput() : FDragonNeedsInput();
	Flight.Update(Dt, FI, PosM);
	if (Restraint) Restraint->SetSnareState(Flight.Snared, SnareStart);

	if (bCollide) FlightFloor(Dt);
	else bFloorContact = false;
	TickWaterFlight(Dt);
	// M3: the hide glosses when wet (look only; skipped unless Wet01 moved by 0.02).
	if (WebRig && WebRig->IsFulo()) FDragonLook::ApplyWetness(DragonMesh.Get(), Wet01);
	if (Script.bOn || bTelemetry)
	{
		TelemetryT += Dt;
		if (TelemetryT >= 0.1f)
		{
			TelemetryT = 0.f;
			UE_LOG(LogDragon, Display, TEXT("[Fly] z=%.2f climb=%.2f speed=%.1f roll=%.1f knife=%.2f charge=%.2f rolldir=%d floor=%d mode=%d"),
				PosM.Z, Flight.ClimbVel, Flight.ActiveSpeed, FMath::RadiansToDegrees(Flight.CurrentRoll), Flight.KnifeAmount, Flight.KnifeCharge, Flight.RollDir, bFloorContact ? 1 : 0, (int32)Flight.Mode);
		}
	}

	const float Ground = FMath::Max(SolidAtM(PosM.X, PosM.Y), WaterLevelAtM(PosM.X, PosM.Y));
	Agl = PosM.Z - Ground;
	CheckLanding(Dt, In);
}

// --- The flight floor (main.js 2476-2612) -----------------------------------
void ADragonPawn::FlightFloor(float Dt)
{
	const float S = DragonScale;
	const FVector Fwd = F::Forward(Flight.Heading);
	float Rock = SolidAtM(PosM.X, PosM.Y);
	const float Reach = FMath::Abs(Flight.ActiveSpeed) * 0.25f;
	for (int32 i = 1; i <= 3; ++i)
	{
		const FVector P = PosM + Fwd * (Reach * i / 3.f);
		Rock = FMath::Max(Rock, SolidAtM(P.X, P.Y));
	}
	// Over land the wings keep clear of the ground: more room the faster he goes.
	const float Clear = FMath::Lerp(2.2f, 6.f, Smooth(FMath::Abs(Flight.ActiveSpeed), 12.f, 40.f)) * S;
	// Over the sea he may come right down: feet a hand above the water, or in a knife edge low
	// enough for the lower wingtip to cut the surface about half a metre deep (never so deep it
	// would catch and cartwheel him).
	const float TipDrop = FMath::Sin(FMath::Min(FMath::Abs(Flight.CurrentRoll), HALF_PI)) * HALF_SPAN * S - BODY_CENTRE * S;
	// (the surface where he is, waves and all)
	// A plunge carries him under for a moment: the floor dips and comes back up.
	float Dip = 0.f;
	if (PlungeT > 0.f)
	{
		PlungeT += Dt;
		const float U = PlungeT / 0.75f;
		Dip = U < 1.f ? PlungeDepth * FMath::Sin(U * PI) : 0.f;
		if (U >= 1.f) PlungeT = 0.f;
	}
	const float WaterFloor = SeaAtM(PosM.X, PosM.Y) + FMath::Max(-0.1f * S, TipDrop - 0.55f * S) - Dip;
	const float Floor = FMath::Max(Rock + Clear, WaterFloor);
	if (PosM.Z >= Floor) { bFloorContact = false; return; }
	if (WaterFloor >= Rock + Clear)
	{
		// The sea is a surface, not a wall: struck hard it hurts and throws up a wall of water;
		// brushed, it holds him up and drags.
		const FVector V = Flight.GetVelocity();
		if (!bFloorContact && V.Z < -7.f && PlungeT <= 0.f)
		{
			// A dive into the sea is a plunge, like a gannet's: a burst of water, a moment
			// under, and out again still flying. Water slows him a little; it never stops him.
			const float Str = FMath::Clamp(-V.Z / 25.f, 0.3f, 1.f);
			DragonSfx::Splash(this, PosM * M, Str);
			if (ADragonWake* Wk = ADragonWake::Get(this)) Wk->Disturb(PosM * M, 700.f * S, -1.1f * Str, 8.f * Str);
			WaterSpray(PosM, FVector(V.X, V.Y, 0.f) * 0.25f, 40, 1.4f + 2.0f * Str);
			Shake = FMath::Max(Shake, 0.35f * Str);
			PlungeT = 1e-3f;
			if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::Splash, PosM);
			PlungeDepth = FMath::Lerp(0.8f, 3.2f, Str) * S;
			Flight.Plunge(FMath::Lerp(0.9f, 0.75f, Str));
			// M4: under the surface he is soaked; over a herring shoal it is a catch.
			FrameSoak = 1.f;
			PlungeCatch(V);
		}
		bFloorContact = true;
		PosM.Z = FMath::Max(PosM.Z + (Floor - PosM.Z) * F::Damp(14.f, Dt), (double)(Floor - 0.3f * S));
		Flight.ClimbVel = FMath::Max(Flight.ClimbVel, 0.f);
		return;
	}
	// Slow and just under the floor (lifting off, hovering low): ease up to it, no jolt.
	if (FMath::Abs(Flight.ActiveSpeed) < 15.f && Floor - PosM.Z < 2.5f * S)
	{
		bFloorContact = true;
		PosM.Z += (Floor - PosM.Z) * F::Damp(6.f, Dt);
		Flight.ClimbVel = FMath::Max(Flight.ClimbVel, 0.f);
		return;
	}

	const bool bFirst = !bFloorContact;
	bFloorContact = true;
	const float Under = SolidAtM(PosM.X, PosM.Y);
	const float B = 25.f; // IMPACT_BASELINE
	const FVector2D Af(Fwd.X, Fwd.Y);
	const float GF = (SolidAtM(PosM.X + Af.X * B, PosM.Y + Af.Y * B) - Under) / B;
	const float GS = (SolidAtM(PosM.X - Af.Y * B, PosM.Y + Af.X * B) - Under) / B;
	const float Gx = Af.X * GF - Af.Y * GS;
	const float Gy = Af.Y * GF + Af.X * GS;
	const float Inv = 1.f / FMath::Sqrt(Gx * Gx + Gy * Gy + 1.f);
	const FVector N(-Gx * Inv, -Gy * Inv, Inv);
	const float Sp = Flight.ActiveSpeed;
	const FVector V(Af.X * Sp, Af.Y * Sp, Flight.ClimbVel);

	const float Hit = Impact(V, N, Under <= WaterLevelAtM(PosM.X, PosM.Y));
	if (Hit > 0.f)
	{
		Flight.BleedSpeed(1.f);
	}
	else
	{
		const float Len = FMath::Max((float)V.Size(), 1e-3f);
		const float Into = FMath::Max(0.f, (float)(-FVector::DotProduct(V, N) / Len));
		if (bFirst && Into > 0.3f) Flight.BleedSpeed(1.f);
		else
		{
			const float Lose = bFirst ? FMath::Min(0.85f, 1.4f * Into) : 1.f - FMath::Exp(-Dt * (0.9f + 4.f * Into));
			Flight.ScrapeSpeed(Lose);
			if (!bFirst && bDamage && Sp > 45.f)
			{
				ScrapeTimer += Dt;
				if (ScrapeTimer >= 0.3f) { ScrapeTimer = 0.f; if (Restraint) Restraint->AddScrapeDamage((Sp - 45.f) * 0.02f); SinceHit = 0.f; }
			}
		}
	}
	PosM.Z = Floor;
}

float ADragonPawn::Impact(const FVector& V, const FVector& N, bool bWater)
{
	if (!bDamage || HitGrace > 0.f) return 0.f;
	const float Closing = -FVector::DotProduct(V, N);
	if (Closing <= SAFE_CLOSING) return 0.f;
	const float T = FMath::Min(1.f, (Closing - SAFE_CLOSING) / (LETHAL_CLOSING - SAFE_CLOSING));
	float Dmg = 100.f * FMath::Pow(T, 1.5f);
	if (bWater) Dmg *= 0.5f;
	if (N.Z > 0.75f && V.Z < 0.f) Dmg *= 1.25f;
	if (Restraint) Restraint->AddImpactDamage(Dmg);   // C5: Strain, never Health
	HitGrace = 0.9f;
	SinceHit = 0.f;
	return Dmg;
}

float ADragonPawn::GetHealth() const { return Restraint ? 100.f - Restraint->GetWeariness() : 100.f; }

void ADragonPawn::TickCondition(float Dt)
{
	HitGrace = FMath::Max(0.f, HitGrace - Dt);
	SinceHit += Dt;
	// He dries over two minutes out of the water (a wet dragon's wash damps the hunt's fires).
	Wet01 = FMath::Max(0.f, Wet01 - Dt / 120.f);
	// C5: nothing wounds him. Strain and Weariness live in the restraint component; spent past bearing
	// (and nobody near to take him) he lies down where he is. No teleport, no traces.
	if (CollapseLeft <= 0.f && !Captive.IsValid() && Restraint && Restraint->WantsCollapse() && !IsBeingTaken()) Collapse();
}

bool ADragonPawn::IsBeingTaken() const
{
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	const UDragonCaptivity* C = Hunt ? Hunt->GetCaptivity() : nullptr;
	return C && C->IsBeingTaken();
}

void ADragonPawn::ResetHuntState()
{
	Captive = nullptr;
	CollapseLeft = 0.f;
	CollapseRing = -1;
	bCollapseFound = false;
	Flight.Snared = 0.f;
	SnareStart = 0.f;
	SparkHeldT = 0.f;
}

void ADragonPawn::Collapse()
{
	CollapseLeft = 3.f;
	CollapseRing = (bGrounded && !bSwimming) ? -1 : 0;   // on land he lies where he is; else find the shore
	bCollapseFound = false;
	CollapseBest = PosM;
	Flight.BleedSpeed(1.f);
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::Collapsed, PosM);
}

void ADragonPawn::TickCollapse(float Dt)
{
	Prompt = TEXT("He lies down, spent.");
	// The old Respawn spiral, six rings a frame on the CPU heightfield (never SolidAtM's multi-trace,
	// never GroundAttitude, which uses it): dry, above the sea, not in a lake, gentle.
	if (CollapseRing >= 0 && CollapseRing < 24 && !bCollapseFound)
	{
		const UDragonWorldSubsystem* WS = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		auto H = [WS](float X, float Y) { return (float)(WS->HeightAt(X * M, Y * M) / M); };
		for (int32 Ring = CollapseRing; WS && Ring < FMath::Min(CollapseRing + 6, 24) && !bCollapseFound; ++Ring)
			for (int32 k = 0; k < 12 && !bCollapseFound; ++k)
			{
				const float A = k * PI / 6.f, R = Ring * 40.f;
				const float X = PosM.X + FMath::Cos(A) * R, Y = PosM.Y + FMath::Sin(A) * R;
				const float Gz = H(X, Y);
				const float Steep = FMath::Sqrt(FMath::Square(H(X + FOOT_R, Y) - H(X - FOOT_R, Y)) + FMath::Square(H(X, Y + FOOT_R) - H(X, Y - FOOT_R))) / (2.f * FOOT_R);
				if (Gz > SEA_LEVEL + 1.f && Steep < 0.5f && !WS->IsInLake(X * M, Y * M, Gz * M)) { CollapseBest = FVector(X, Y, Gz); bCollapseFound = true; }
			}
		CollapseRing += 6;
	}
	// Spent in the air he does not hang there: he sinks toward whatever is under him (ground or water,
	// the heightfield's, not a trace) over the 3 s, then is set down on the shore found above.
	if (!bGrounded)
		if (const UDragonWorldSubsystem* WS = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr)
		{
			const float Below = FMath::Max((float)(WS->HeightAt(PosM.X * M, PosM.Y * M) / M), WaterLevelAtM(PosM.X, PosM.Y));
			if (PosM.Z > Below) PosM.Z += (Below - PosM.Z) * (1.f - FMath::Exp(-1.6f * Dt));
		}
	CollapseLeft -= Dt;
	if (CollapseLeft > 0.f) return;
	CollapseLeft = 0.f;
	if (CollapseRing >= 0)
	{
		const float Yaw = F::HeadingToYaw(bGrounded ? WalkYaw : Flight.Heading);
		if (bCollapseFound) PhotoGround(CollapseBest, Yaw);
		else
		{
			// No dry ground within reach (open sea, a lake's middle): he is set down swimming at the surface.
			// PhotoGround alone stands him on the solid ground, which under water is the bed.
			const float Water = WaterLevelAtM(PosM.X, PosM.Y);
			PhotoGround(PosM, Yaw);
			if (PosM.Z < Water)
			{
				TeleportToM(FVector(PosM.X, PosM.Y, Water - 1.4f * DragonScale), false);
				bSwimming = true;
				Wet01 = 1.f;
			}
		}
	}
	CollapseRing = -1;
	UDragonHuntSubsystem::AdvanceClock(this, 2.f);
	if (Restraint) Restraint->AfterCollapse();
	if (Needs) Needs->OnSlept(2.f);   // M4: the two hours he lay there were sleep
}

FRestraintFrame ADragonPawn::MakeRestraintFrame(const FFrameInput& In) const
{
	FRestraintFrame R;
	R.bGrounded = bGrounded && !bSwimming; R.bSwimming = bSwimming; R.bCaptive = Captive.IsValid();
	R.Turn = In.Turn; R.Vertical = In.Vertical; R.bRollStarted = Flight.RollDir != 0 && PrevRollDir == 0;
	R.bBurst = !bGrounded && Flight.bBursting; R.bInteractHeld = In.bInteract; R.bFireHeld = In.bFire;
	R.bAimingDown = bGrounded && In.bFire && GetAimPitch() < -0.35f;
	R.bStillOnGround = bGrounded && FMath::Abs(WalkSpeed) < 0.3f;
	R.PosM = PosM; R.SpeedMS = GetSpeedMS(); R.Shots = Shots;
	return R;
}

bool ADragonPawn::ConsumeShots(int32 N)
{
	if (Shots < N) return false;
	Shots -= N;
	return true;
}

void ADragonPawn::ApplyHuntHit(const FHuntHit& Hit, float SnareSeconds)
{
	if (!bGrounded && SnareSeconds > 0.f) { Flight.Snare(SnareSeconds); SnareStart = SnareSeconds; }
	Shake = FMath::Max(Shake, 0.35f);
	DragonHuntSfx::NetThump(this, Hit.AtM * M);
}

void ADragonPawn::UpdateDownwash(float Dt)
{
	// The same wash TickWaterFlight blows on the sea, over any ground: hovering or slow and low.
	Wash01 = 0.f;
	if ((bGrounded && !bApproach) || Captive.IsValid() || CollapseLeft > 0.f) return;
	const float S = DragonScale;
	const float Speed = (float)Flight.GetVelocity().Size();
	const float Under = (float)PosM.Z - Agl;   // TickFlight's ground-or-water this frame (no new trace)
	const float Alt = (float)(PosM.Z + BODY_CENTRE * S - Under);
	Wash01 = FMath::Square(FMath::Clamp(1.f - Alt / (18.f * S), 0.f, 1.f)) * (1.f - Smooth(Speed, 8.f, 30.f));
	WashCentreM = FVector(PosM.X, PosM.Y, Under);
	if (Wash01 > 0.02f)
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->Downwash(WashCentreM, Wash01, Dt, Wet01 > 0.5f);
}

void ADragonPawn::TickVerbs(float Dt, const FFrameInput& In)
{
	TailCooldown = FMath::Max(0.f, TailCooldown - Dt);
	HuffCooldown = FMath::Max(0.f, HuffCooldown - Dt);
	if (Captive.IsValid() || CollapseLeft > 0.f) return;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	if (In.bTail && bGrounded && TailCooldown <= 0.f)
	{
		TailCooldown = 1.4f;
		DragonHuntSfx::TailSweep(this, PosM * M);
		if (Hunt) Hunt->DragonVerb(EHuntVerb::TailSweep, PosM, F::HeadingToYaw(WalkYaw) * PI / 180.f);
	}
	if (In.bHuff && HuffCooldown <= 0.f)
	{
		HuffCooldown = 20.f;
		DragonHuntSfx::Huff(this, (PosM + FVector(0, 0, 1.6f * DragonScale)) * M);
		if (Hunt) Hunt->DragonVerb(EHuntVerb::Huff, PosM, F::HeadingToYaw(bGrounded ? WalkYaw : Flight.Heading) * PI / 180.f);
	}
}

void ADragonPawn::SetCaptive(ADragonCageCart* Cart)
{
	Captive = Cart;
	bGrounded = true; bApproach = false; bFlaring = false; bSwimming = false;
	WalkSpeed = 0.f; GroundVel = FVector::ZeroVector;
	Flight.ClearRoll(); Flight.Snared = 0.f;
	if (WebRig && WebRig->IsBound()) WebRig->SnapFold(1.f);
}

void ADragonPawn::ReleaseCaptive(const FVector& NewPosM, float YawDeg, bool bInWater)
{
	Captive = nullptr;
	PhotoGround(NewPosM, YawDeg);
	bSwimming = bInWater;
	if (bInWater) Wet01 = 1.f;
}

void ADragonPawn::TickCaptive(float Dt, const FFrameInput& In)
{
	ADragonCageCart* Cart = Captive.Get();
	if (!Cart) { Captive = nullptr; return; }
	// He rides in the cage: his feet on its floor, facing along it; the cart sways him. No leg traces
	// here (they would find the cage's roof): the pose is the cart's.
	const FTransform T = Cart->GetCaptiveTransformM();
	PosM = T.GetLocation();
	WalkYaw = F::YawToHeading(T.Rotator().Yaw);
	GroundPitch = FMath::DegreesToRadians(T.Rotator().Pitch);
	GroundRoll = FMath::DegreesToRadians(T.Rotator().Roll);
	WalkSpeed = 0.f; GroundVel = FVector::ZeroVector; Agl = 0.f;
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this))
		if (UDragonCaptivity* C = Hunt->GetCaptivity())
		{
			FCaptiveInput CI; CI.Turn = In.Turn; CI.bInteractHeld = In.bInteract; CI.bClimbPressed = In.bUpPressed; CI.Dt = Dt;
			C->CaptiveInput(CI);
		}
}

bool ADragonPawn::GetWingFrameM(int32 Side, FVector& OutRootM, FVector& OutTipM, FVector& OutUpM) const
{
	// From the body's roll and the fold (as TickWaterFlight finds the tips): root 1 m off the spine,
	// tip at HALF_SPAN, both a little behind the shoulders; folded, the tip comes back along the flank.
	const float S = DragonScale;
	const float Hd = bGrounded ? WalkYaw : Flight.Heading;
	const FVector Fw = F::Forward(Hd), Ri = -F::Left(Hd);
	const float Rl = bGrounded ? GroundRoll : -Flight.CurrentRoll;
	const float Fold = (WebRig && WebRig->IsBound()) ? WebRig->GetFold() : (bGrounded ? 1.f : 0.f);
	const float Sg = Side == 0 ? -1.f : 1.f;
	const FVector Centre = PosM + FVector(0, 0, BODY_CENTRE * S) - Fw * (1.2f * S);
	const FVector Out = Ri * (Sg * FMath::Cos(Rl)) + FVector(0, 0, -Sg * FMath::Sin(Rl));
	OutRootM = Centre + Out * (1.0f * S);
	const FVector Open = Centre + Out * (HALF_SPAN * S);
	const FVector Folded = Centre + Out * (1.6f * S) - Fw * (3.0f * S) + FVector(0, 0, 0.4f * S);
	OutTipM = FMath::Lerp(Open, Folded, FMath::Clamp(Fold, 0.f, 1.f));
	// (Out x Fw: +Z for both wings when level; IMPL_M2 §10 F had Fw x Out, which pointed both wings' up into the ground.)
	OutUpM = FVector::CrossProduct(Out, Fw).GetSafeNormal() * -Sg;
	return true;
}

void ADragonPawn::TeleportToM(const FVector& NewPosM, bool bAirborne)
{
	PosM = NewPosM;
	PrevPosM = NewPosM;
	if (bAirborne && bGrounded) { bGrounded = false; bFlaring = false; bApproach = false; bSwimming = false; Flight.SetHeading(WalkYaw); }
	CamVel = FVector::ZeroVector;
	FocusLag = FVector::ZeroVector;
	bCamInit = false;
	ApplyTransform();
}

void ADragonPawn::PhotoPose(const FVector& NewPosM, float YawDeg)
{
	TeleportToM(NewPosM, true);
	bGrounded = false;
	bFlaring = false;
	bApproach = false;
	bSwimming = false;
	Flight.SetHeading(F::YawToHeading(YawDeg));
	CamYaw = Flight.Heading + PI;
	bCamInit = false;
	ApplyTransform();
}

void ADragonPawn::PhotoFire(const FVector& TargetM)
{
	// As a player's shot: the jaw snaps open, the bolt leaves the mouth a moment later.
	bShotPending = true;
	ShotDelay = WebRig && WebRig->IsFulo() ? 0.045f : 0.f;
	bShotAtTarget = true;
	ShotTargetM = TargetM;
	if (WebRig) WebRig->NotifyFire();
}

void ADragonPawn::PhotoGround(const FVector& NewPosM, float YawDeg)
{
	TeleportToM(NewPosM, false);
	bGrounded = true; bApproach = false; bFlaring = false; bSwimming = false;
	WalkYaw = F::YawToHeading(YawDeg);
	CamYaw = WalkYaw + PI;
	GroundVel = FVector::ZeroVector;
	GroundPitch = GroundRoll = GroundPitchVel = GroundRollVel = 0.f;
	PosM.Z = SolidAtM(PosM.X, PosM.Y);
	if (WebRig && WebRig->IsBound()) WebRig->SnapFold(1.f);
	bCamInit = false;
	ApplyTransform();
}

void ADragonPawn::PhotoSpeed(float MS)
{
	// a fresh start for the manoeuvre meters too
	Flight.KnifeCharge = F::KNIFE_HOLD; Flight.KnifeAmount = 0.f; Flight.ClimbVel = 0.f; Flight.SetMode(EDragonFlightMode::Level);
	Flight.Airspeed = Flight.ActiveSpeed = MS;
	Flight.CurrentForwardSpeed = FMath::Max(MS, 1.f);
}

// --- Landing (main.js 1183-1236, 2769-2825) --------------------------------
void ADragonPawn::GroundAttitude(float X, float Y, float H, float& OutPitch, float& OutRoll, float& OutSteep) const
{
	const FVector Fw = F::Forward(bGrounded ? WalkYaw : Flight.Heading);
	const FVector Ri = -F::Left(bGrounded ? WalkYaw : Flight.Heading);
	const float HF = SolidAtM(X + Fw.X * FOOT_R, Y + Fw.Y * FOOT_R);
	const float HB = SolidAtM(X - Fw.X * FOOT_R, Y - Fw.Y * FOOT_R);
	const float HR = SolidAtM(X + Ri.X * FOOT_R, Y + Ri.Y * FOOT_R);
	const float HL = SolidAtM(X - Ri.X * FOOT_R, Y - Ri.Y * FOOT_R);
	OutPitch = FMath::Atan2(HF - HB, 2.f * FOOT_R);
	OutRoll = FMath::Atan2(HR - HL, 2.f * FOOT_R);
	OutSteep = FMath::Sqrt(OutPitch * OutPitch + OutRoll * OutRoll);
}

void ADragonPawn::CheckLanding(float Dt, const FFrameInput& In)
{
	const float GroundY = SolidAtM(PosM.X, PosM.Y);
	const float WaterY = WaterLevelAtM(PosM.X, PosM.Y);   // the sea, or a lake's surface
	const bool bOverLand = GroundY > WaterY + 0.5f;
	const float AglLand = PosM.Z - GroundY;
	const float AglSea = PosM.Z - WaterY;
	const bool bSlow = Flight.GetSpeedRatio() < LAND_SPEED_T;
	bool bTooSteep = false;
	if (bOverLand && AglLand < LAND_AGL)
	{
		float P, R, Steep;
		GroundAttitude(PosM.X, PosM.Y, GroundY, P, R, Steep);
		bTooSteep = Steep > LAND_SLOPE_MAX;
	}
	// Over water he can come down to swim, as long as he is slow and low.
	const bool bCanLand = bSlow && ((bOverLand && AglLand < LAND_AGL && !bTooSteep) || (!bOverLand && AglSea < 14.f));
	const bool bSinking = Flight.ClimbVel < -3.f && bOverLand;

	// M4b: the perch assist: within 25 m of a perch top and slower than 30 m/s, holding Land flies him onto it.
	if (const DragonCore::Places::Place* Perch = Places ? Places->GetAssistPerch() : nullptr)
	{
		Prompt = TEXT("Hold R to perch");
		if (In.bLand)
		{
			LandHold += Dt;
			if (LandHold > LAND_HOLD)
			{
				LandHold = 0.f;
				BeginPerch(FVector(Perch->PosM.X, Perch->PosM.Y, Perch->PosM.Z), F::HeadingToYaw(Flight.Heading), FName(*FString(Perch->Id.c_str())));
			}
			return;
		}
	}

	if (bCanLand && (In.bLand || bSinking))
	{
		LandHold += In.bLand ? Dt : 0.6f * Dt;
		if (LandHold > LAND_HOLD) { BeginApproach(); return; }
	}
	else if (!In.bLand)
	{
		LandHold = FMath::Max(0.f, LandHold - 2.f * Dt);
	}

	// Prompts name the failing condition and the key that fixes it.
	if (bCanLand) Prompt = bOverLand ? TEXT("Hold R or Ctrl to land") : TEXT("Hold R to come down on the water");
	else if (In.bLand || In.Vertical < -0.5f)
	{
		if (bOverLand && !bSlow && AglLand < LAND_AGL) Prompt = TEXT("Too fast to land — let go of W");
		else if (bTooSteep) Prompt = TEXT("Too steep to stand");
		else if (bOverLand && AglLand < 260.f) Prompt = TEXT("Too high to land — hold Ctrl to drop");
		else if (!bOverLand && AglSea < 140.f && !bSlow) Prompt = TEXT("Too fast to come down — let go of W");
	}
	if (Flight.EdgeT > 0.45f) { Prompt = TEXT("He will not go further. The chart ends here."); PromptPriority = (uint8)EDragonPromptPriority::WorldEdge; }
	else if (Flight.EdgeT > 0.02f) { Prompt = TEXT("The last of the chart. He is drifting back."); PromptPriority = (uint8)EDragonPromptPriority::WorldEdge; }
}

// The flight model hands over to the body: wings still working, legs reaching for the ground.
// From here on the dragon is a mass on four spring-damper legs; the wings hold him up and
// brake him until his feet take the weight.
void ADragonPawn::BeginApproach()
{
	bGrounded = true;
	bApproach = true;
	bFlaring = false;
	bSwimming = false;
	WalkYaw = Flight.Heading;
	Flight.ClearRoll();
	Flight.Snared = 0.f;
	LandHold = 0.f;
	GroundVel = Flight.GetVelocity();          // momentum carries over: speed, sink, slip
	GroundPitch = Flight.CurrentPitch;
	GroundRoll = -Flight.CurrentRoll;
	GroundPitchVel = GroundRollVel = 0.f;
	YawRateG = 0.f;
	AirTime = 0.f;
	for (FLeg& L : Legs) { L.bContact = false; L.Comp = 0.f; }
}

void ADragonPawn::TouchDown(float Vz)
{
	bApproach = false;
	SinceLandS = 0.f;
	LandSinkMS = FMath::Max(0.f, -Vz);
	// M4b: landing on a perch's top (a roof ridge, a stack's crown) is perching there, however he came down.
	if (const DragonCore::Places::Place* Top = Places ? Places->GetProbe().Perch : nullptr)
		if (FVector::Dist2D(PosM, FVector(Top->PosM.X, Top->PosM.Y, 0.0)) <= Top->RadiusM + 1.5 && FMath::Abs(PosM.Z - Top->PosM.Z) < 2.5)
		{
			bPerched = true;
			PerchIdNow = FName(*FString(Top->Id.c_str()));
			PerchTo = FVector(Top->PosM.X, Top->PosM.Y, Top->PosM.Z);   // M5: the top he holds while idle
			UE_LOG(LogDragon, Display, TEXT("[Places] landed on the perch %s (sink %.1f m/s)"), *PerchIdNow.ToString(), LandSinkMS);
		}
	const float Hard = FMath::Clamp((-Vz - 1.f) / 9.f, 0.f, 1.f);
	if (WebRig && WebRig->IsBound()) WebRig->BeginFold();
	DragonSfx::Thud(this, PosM * M, 0.25f + 0.85f * Hard);
	Shake = FMath::Max(Shake, 0.25f + Hard * 1.2f);
	// A crash still hurts (closing speed past the safe limit), however it is made.
	Impact(FVector(GroundVel.X, GroundVel.Y, Vz), FVector::UpVector, false);
	if (ADragonFX* FX = ADragonFX::Get(this))
	{
		// Dust (or powder snow) kicked out from under the feet.
		const bool bSnow = PosM.Z > 350.f;
		const int32 N = 6 + FMath::RoundToInt(10.f * Hard);
		for (int32 i = 0; i < N; ++i)
		{
			FDragonPuff P;
			P.Kind = EDragonPuff::Smoke;
			const float A = FMath::FRand() * 2.f * PI;
			const FVector D(FMath::Cos(A), FMath::Sin(A), 0.f);
			P.Pos = PosM * M + D * (150.f + 200.f * FMath::FRand()) * DragonScale + FVector(0, 0, 40.f);
			P.Vel = D * (300.f + 700.f * Hard) * (0.5f + FMath::FRand()) + FVector(0, 0, 60.f + 120.f * FMath::FRand());
			P.Drag = 2.2f; P.Buoyancy = 25.f;
			P.Life = 1.6f + 1.4f * FMath::FRand();
			P.Size0 = 120.f; P.Size1 = (350.f + 500.f * Hard) * (0.7f + 0.6f * FMath::FRand());
			P.Colour0 = bSnow ? FLinearColor(0.9f, 0.92f, 0.95f) : FLinearColor(0.42f, 0.38f, 0.30f);
			P.Colour1 = bSnow ? FLinearColor(0.86f, 0.88f, 0.92f) : FLinearColor(0.48f, 0.45f, 0.38f);
			P.Intensity = (0.10f + 0.25f * Hard) * (bSnow ? 1.6f : 1.f); P.FadeIn = 0.05f; P.Spin = FMath::FRand() - 0.5f;
			FX->Spawn(P);
		}
	}
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::Landed, PosM);
}

void ADragonPawn::TakeOff(bool bLeap)
{
	const FVector Fw = F::Forward(WalkYaw);
	const float Ahead = FMath::Max(0.f, (float)FVector::DotProduct(FVector(GroundVel.X, GroundVel.Y, 0.f), Fw));
	const bool bFromWater = bSwimming;
	if (!bFromWater) LayDragMarks();   // M4b: wet wings dragged on the sand as he lifts off
	bGrounded = false;
	bPerched = false;
	bClimbing = false;
	bSleeping = false;
	SprawlPeak = 0.f;
	bApproach = false;
	bFlaring = false;
	bSwimming = false;
	Flight.SetHeading(WalkYaw);
	Flight.Airspeed = Flight.ActiveSpeed = Ahead;
	// A leap: legs drive him up (or wings haul him out of the water); falling off an edge he
	// just opens his wings with the speed he has.
	Flight.ClimbVel = bLeap ? FMath::Max((float)GroundVel.Z, 0.f) + (bFromWater ? 5.f : 7.5f) : (float)GroundVel.Z;
	PosM.Z += 0.05f;
	if (WebRig && WebRig->IsBound()) WebRig->BeginUnfold();
	if (bLeap)
	{
		if (bFromWater)
		{
			DragonSfx::Splash(this, PosM * M, 0.8f);
			if (ADragonWake* Wk = ADragonWake::Get(this)) Wk->Disturb(PosM * M, 450.f * DragonScale, -0.3f, 3.f);
			WaterSpray(PosM + FVector(0, 0, 0.5f), Fw * 2.f, 22, 1.2f);
		}
		else DragonSfx::Thud(this, PosM * M, 0.35f);
	}
}

void ADragonPawn::ProbeLegs()
{
	// One short trace per foot, from above the hip down past the reach of the leg: the ground
	// (landscape, rocks, roofs, the sea bed) and which way it faces.
	UWorld* World = GetWorld();
	const FVector Fw = F::Forward(WalkYaw), Ri = -F::Left(WalkYaw);
	const float S = DragonScale;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonLeg), true, this);
	FCollisionObjectQueryParams O;
	O.AddObjectTypesToQuery(ECC_WorldStatic);
	O.AddObjectTypesToQuery(ECC_WorldDynamic);
	const UDragonWorldSubsystem* WS = World && World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	for (FLeg& L : Legs)
	{
		const FVector Foot = PosM + Fw * (L.Hx * S) + Ri * (L.Hy * S);
		bool bHit = false;
		if (World)
		{
			TArray<FHitResult> Hits;
			const FVector From = FVector(Foot.X, Foot.Y, PosM.Z + 3.5f * S) * M, To = FVector(Foot.X, Foot.Y, PosM.Z - 9.f * S) * M;
			if (World->LineTraceMultiByObjectType(Hits, From, To, O, Q))
				for (const FHitResult& H : Hits)
				{
					const AActor* A = H.GetActor();
					if (A && (A->IsA<AWaterBody>() || A == this)) continue;
					L.GroundZ = H.ImpactPoint.Z / M;
					L.Normal = H.ImpactNormal;
					bHit = true;
					break;
				}
		}
		if (!bHit)
		{
			const double H0 = WS ? WS->HeightAt(Foot.X * M, Foot.Y * M) / M : -200.0;
			const double Hx = WS ? WS->HeightAt((Foot.X + 1.0) * M, Foot.Y * M) / M : H0;
			const double Hy = WS ? WS->HeightAt(Foot.X * M, (Foot.Y + 1.0) * M) / M : H0;
			L.GroundZ = (float)H0;
			L.Normal = FVector(H0 - Hx, H0 - Hy, 1.0).GetSafeNormal();
		}
		// A foot can't find ground far above the hip: anything that high is a wall, handled
		// by the body's collision, not something to stand on.
		L.GroundZ = FMath::Min(L.GroundZ, (float)PosM.Z + 1.6f * S);
		if (L.Normal.Z < 0.2f) L.Normal = FVector::UpVector;
	}
	// He levels himself as an animal does: on a slope the downhill legs reach further and the
	// uphill ones bend, so his back is tilted only half as much as the ground.
	const float Zf = 0.5f * (Legs[0].GroundZ + Legs[1].GroundZ), Zr = 0.5f * (Legs[2].GroundZ + Legs[3].GroundZ);
	const float Zl = 0.5f * (Legs[0].GroundZ + Legs[2].GroundZ), Zrt = 0.5f * (Legs[1].GroundZ + Legs[3].GroundZ);
	const float Pg = FMath::Atan2(Zf - Zr, 3.2f * S), Rg = -FMath::Atan2(Zrt - Zl, 1.5f * S);
	const float Pd = 0.5f * Pg, Rd = 0.5f * Rg;
	for (FLeg& L : Legs)
	{
		const float Want = -L.Hx * S * (FMath::Sin(Pg) - FMath::Sin(Pd)) + L.Hy * S * (FMath::Sin(Rg) - FMath::Sin(Rd));
		L.Reach = FMath::Clamp(Want, -0.45f * S, 0.45f * S);
	}
}

void ADragonPawn::StepBody(float h, const FVector& WantV, float Kacc, float AccMax)
{
	const float S = FMath::Max(DragonScale, 0.05f);
	const float K = G / (4.f * REST_COMP * S);           // leg spring, per unit mass: 4 legs hold him up at REST_COMP
	const float C = LEG_ZETA * 2.f * FMath::Sqrt(4.f * K) / 4.f;
	const float Ip = 2.6f * S * S, Ir = 0.5f * S * S;   // pitch and roll inertia per unit mass (m^2)
	const float SinP = FMath::Sin(GroundPitch), SinR = FMath::Sin(GroundRoll);

	FVector Fn = FVector::ZeroVector;   // sum of leg forces (along each foot's ground normal)
	float Ntot = 0.f, TauP = 0.f, TauR = 0.f;
	int32 Contacts = 0;
	for (FLeg& L : Legs)
	{
		const float HipZ = PosM.Z + HIP_H * S + L.Hx * S * SinP - L.Hy * S * SinR;
		const float Comp = (LEG_L0 * S + L.Reach) - (HipZ - L.GroundZ);
		L.Comp = Comp;
		L.bContact = Comp > 0.f;
		if (!L.bContact) continue;
		// how fast the hip is closing on the ground (rigid body, ground at rest)
		const float CompRate = -(float)(GroundVel.Z + L.Hx * S * GroundPitchVel * FMath::Cos(GroundPitch) - L.Hy * S * GroundRollVel * FMath::Cos(GroundRoll));
		float Fl = K * Comp + C * CompRate;
		if (Comp > COMP_MAX * S) Fl += K * 12.f * (Comp - COMP_MAX * S) + C * 3.f * FMath::Max(0.f, CompRate);   // fully crouched: bone on bone
		Fl = FMath::Max(0.f, Fl);
		Fn += L.Normal * Fl;
		Ntot += Fl * L.Normal.Z;
		TauP += Fl * L.Hx * S;
		TauR -= Fl * L.Hy * S;
		++Contacts;
	}

	FVector A(0.f, 0.f, -G);
	A += Fn;
	const FVector Vh(GroundVel.X, GroundVel.Y, 0.f);

	// Traction: the feet push him toward the speed he wants, and hold him on a slope, as far as
	// friction (mu x the weight on them) allows. Past that he slides.
	if (Ntot > 0.f)
	{
		FVector Des = (WantV - Vh) * Kacc;
		if (Des.Size() > AccMax) Des = Des.GetSafeNormal() * AccMax;
		const FVector FnH(Fn.X, Fn.Y, 0.f);
		FVector Fric = Des - FnH;
		const float Cap = GROUND_MU * Ntot;
		if (Fric.Size() > Cap) Fric = Fric.GetSafeNormal() * Cap;
		A += Fric;
	}

	// The sea: buoyancy on the part of him that is under, drag, and paddling.
	const float Belly = PosM.Z + 0.9f * S, Back = PosM.Z + 2.0f * S;
	Submerged = FMath::Clamp((SeaZ - Belly) / (Back - Belly), 0.f, 1.f);
	if (Submerged > 0.f)
	{
		// he rides the swell: buoyancy against the surface where it is, damping relative to its motion
		A.Z += G * BUOYANCY * Submerged;
		A -= FVector(GroundVel.X * 0.45f, GroundVel.Y * 0.45f, (GroundVel.Z - SeaVz) * 2.6f) * Submerged;
		A -= GroundVel * (0.06f * (float)GroundVel.Size() * Submerged);
		if (Ntot <= 0.f || Submerged > 0.4f)
		{
			FVector Paddle = (WantV - Vh) * 3.f;
			if (Paddle.Size() > 3.f) Paddle = Paddle.GetSafeNormal() * 3.f;
			A += Paddle * Submerged;
		}
	}

	// Flying in: the wings carry most of him and brake hard (backwinging), easing him down at a
	// sink rate that slows as the ground comes up. K or C comes down faster; W keeps a little way on.
	if (bApproach)
	{
		const float Hag = (float)PosM.Z - FMath::Max(Legs[0].GroundZ, FMath::Max(Legs[2].GroundZ, SeaZ));
		// drop in briskly, flare hard in the last few metres
		float SinkT = -FMath::Lerp(1.6f, 7.f, FMath::Clamp((Hag - 1.5f) / 9.f, 0.f, 1.f));
		if (ApproachDrop) SinkT = -8.f;
		const float Lift = FMath::Clamp(G + (SinkT - (float)GroundVel.Z) * 4.5f, 0.f, 1.9f * G);
		A.Z += Lift;
		A += (WantV * 0.25f - Vh) * 1.4f;
		// the body pitches up into the flare
		GroundPitchVel += ((0.32f - GroundPitch) * 26.f - GroundPitchVel * 7.f) * h;
		GroundRollVel += ((0.f - GroundRoll) * 26.f - GroundRollVel * 7.f) * h;
	}

	GroundVel += A * h;
	PosM += GroundVel * h;

	// Rigid-body attitude: the legs' torques, a little damping, and with no feet down he rights himself.
	GroundPitchVel += (TauP / Ip - GroundPitchVel * 1.5f) * h;
	GroundRollVel += (TauR / Ir - GroundRollVel * 1.5f) * h;
	if (Contacts == 0 && !bApproach)
	{
		GroundPitchVel += (-GroundPitch * 8.f - GroundPitchVel * 3.f) * h;
		GroundRollVel += (-GroundRoll * 8.f - GroundRollVel * 3.f) * h;
	}
	if (Submerged > 0.f)
	{
		GroundPitchVel += (-GroundPitch * 10.f - GroundPitchVel * 4.f) * Submerged * h;
		GroundRollVel += (-GroundRoll * 14.f - GroundRollVel * 5.f) * Submerged * h;
	}
	// An animal on a steep roof or bank keeps its body far flatter than the surface and takes the
	// rest up in its legs: at 51 degrees he stood on a longhouse roof like a lizard on a wall.
	GroundPitch = FMath::Clamp(GroundPitch + GroundPitchVel * h, -0.6f, 0.6f);
	GroundRoll = FMath::Clamp(GroundRoll + GroundRollVel * h, -0.6f, 0.6f);
	if (FMath::Abs(GroundPitch) >= 0.6f) GroundPitchVel = 0.f;
	if (FMath::Abs(GroundRoll) >= 0.6f) GroundRollVel = 0.f;
	LegContacts = Contacts;
	LegLoad = Ntot / G;
}

// --- On foot (and in the water): a mass on four spring-damper legs ------------
void ADragonPawn::TickGround(float Dt, const FFrameInput& In)
{
	const float S = FMath::Max(DragonScale, 0.05f);
	if (In.bUpPressed || In.bPadUpTakeoff)
	{
		UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
		if (Hunt && In.bUpPressed && !bApproach) Hunt->NotifyDragonEvent(EHuntDragonEvent::TakeOffAttempt, PosM);
		FText Why;
		if (bApproach || !Restraint || Restraint->CanTakeOff(&Why))
		{
			// Mid-approach: go round. On the ground or in the water: leap (or haul) into the air.
			TakeOff(!bApproach);
			if (Hunt) Hunt->NotifyDragonEvent(EHuntDragonEvent::TookOff, PosM);
			return;
		}
		Restraint->NoteTakeOffRefused();   // netted or strapped: the blocked prompt says what fixes it
	}
	ApproachDrop = bApproach && In.Vertical < -0.5f;

	const bool bRunning = In.bSprint || In.bPadRun;
	const float FwdIn = FMath::Clamp(In.WalkFwd, -1.f, 1.f);
	const float SideIn = FMath::Clamp(In.WalkSide, -1.f, 1.f);
	const float Mag = FMath::Min(1.f, FMath::Sqrt(FwdIn * FwdIn + SideIn * SideIn));
	const float CamFwd = CamYaw + PI;
	const FVector Wish = F::Forward(CamFwd) * FwdIn + F::Forward(CamFwd - HALF_PI) * SideIn;
	const float GearT = FMath::Clamp((FMath::Abs(WalkSpeed) - WALK_SPEED) / (RUN_SPEED - WALK_SPEED), 0.f, 1.f);
	const bool bInWater = Submerged > 0.35f && LegLoad < 0.5f;
	bCrouching = In.bCrouch && !bApproach && !bInWater;
	// He can only turn with feet on the ground, paddling, or with the wings in the air.
	const float Grip = bApproach ? 0.35f : bInWater ? 0.6f : FMath::Clamp(LegLoad, 0.f, 1.f);
	float Align = 1.f;
	bool bReversing = false;
	float WantYawRate = 0.f;
	if (Mag > 0.01f)
	{
		const float WishYaw = FMath::Atan2(Wish.X, Wish.Y);
		const float Off = F::AngleDelta(WalkYaw, WishYaw);
		if (FMath::Abs(Off) > REVERSE_CONE && WalkSpeed < 1.5f && !bInWater && !bApproach)
		{
			bReversing = true;
			const float Back = F::AngleDelta(WalkYaw, FMath::Atan2(-Wish.X, -Wish.Y));
			WantYawRate = FMath::Clamp(Back * 4.f, -WALK_TURN * 0.35f, WALK_TURN * 0.35f);
			Align = -FMath::Max(0.f, FMath::Cos(Back));
		}
		else
		{
			const float MaxRate = bInWater ? 1.2f : FMath::Lerp(WALK_TURN, RUN_TURN, GearT);
			WantYawRate = FMath::Clamp(Off * 5.f, -MaxRate, MaxRate);
			Align = FMath::Max(0.f, FMath::Cos(F::AngleDelta(WalkYaw, WishYaw)));
		}
	}
	else if (AimBlend > 0.5f && !bApproach)
	{
		// Standing and aiming: when the aim swings well off his nose his body follows it round
		// (the head covers the first ~35 degrees by itself).
		const float Off = F::AngleDelta(WalkYaw, CamYaw + PI);
		const float Slack = 0.6f;
		if (FMath::Abs(Off) > Slack) WantYawRate = FMath::Clamp((Off - FMath::Sign(Off) * Slack * 0.6f) * 4.f, -WALK_TURN * 0.6f, WALK_TURN * 0.6f);
	}
	// yaw has inertia too: it spins up and down
	YawRateG += (WantYawRate * Grip - YawRateG) * F::Damp(9.f, Dt);
	WalkYaw += YawRateG * Dt;

	const float Gear = bInWater ? (bRunning ? 4.2f : 2.4f) : bReversing ? WALK_SPEED * REVERSE_FRAC : (bRunning ? RUN_SPEED : WALK_SPEED);
	const FVector Fw = F::Forward(WalkYaw);
	// M2: the crouch (2 m/s, quiet, SYS_Hunters §8.5) and bound legs (x0.4, body net x0.25).
	const float GearM = (bCrouching ? FMath::Min(Gear, 2.f) : Gear) * (Restraint ? Restraint->GetWalkScale() : 1.f);
	const FVector WantV = Fw * (Mag * Align * GearM * S);
	// Walking pace picks up quickly; a gallop takes a few strides to build and to stop.
	const float Kacc = bRunning ? 2.2f : 3.6f;
	const float AccMax = (bRunning ? 6.5f : 4.5f) * S;

	// Walls and big rocks: the body (a sphere at the chest) can't pass through them. Low
	// things are the legs' business: they step up onto anything under ~1 m.
	const FVector Start = PosM;
	ProbeLegs();
	{
		const float NewSea = SeaAtM(PosM.X, PosM.Y);
		SeaVz = FMath::Lerp(SeaVz, (NewSea - SeaZ) / FMath::Max(Dt, 1e-3f), 0.5f);
		SeaZ = NewSea;
	}
	const float VzBefore = GroundVel.Z;
	const bool bWasApproach = bApproach;
	const bool bWasSwimming = bSwimming;
	const int32 NSub = FMath::Clamp(FMath::CeilToInt(Dt / (1.f / 240.f)), 1, 32);
	const float H = Dt / NSub;
	for (int32 i = 0; i < NSub; ++i)
	{
		StepBody(H, WantV, Kacc, AccMax);
		if (bApproach && LegContacts > 0) { TouchDown(VzBefore); }
	}

	// The body's collision, against everything but the ground itself.
	if (UWorld* World = GetWorld())
	{
		const FVector Move(PosM.X - Start.X, PosM.Y - Start.Y, 0.f);
		if (Move.SizeSquared() > 1e-6)
		{
			const float Rad = 0.95f * S;
			const FVector Chest = FVector(0, 0, 1.75f * S) + Fw * (1.2f * S);
			FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonBody), false, this);
			if (Landscape.IsValid()) Q.AddIgnoredActor(Landscape.Get());
			FCollisionObjectQueryParams O;
			O.AddObjectTypesToQuery(ECC_WorldStatic);
			O.AddObjectTypesToQuery(ECC_WorldDynamic);
			FHitResult Hit;
			const FVector A0 = (Start + Chest) * M, A1 = (FVector(PosM.X, PosM.Y, Start.Z) + Chest) * M;
			if (World->SweepSingleByObjectType(Hit, A0, A1, FQuat::Identity, O, FCollisionShape::MakeSphere(Rad * M), Q)
				&& !(Hit.GetActor() && Hit.GetActor()->IsA<AWaterBody>()) && Hit.ImpactNormal.Z < 0.75f)
			{
				// Stop at the contact and slide along it; what was going into it is lost.
				const FVector Nh = FVector(Hit.ImpactNormal.X, Hit.ImpactNormal.Y, 0.f).GetSafeNormal();
				const FVector Allowed = Move * Hit.Time + (Move * (1.f - Hit.Time) - Nh * FVector::DotProduct(Move * (1.f - Hit.Time), Nh));
				PosM.X = Start.X + Allowed.X; PosM.Y = Start.Y + Allowed.Y;
				const float Into = FVector::DotProduct(FVector(GroundVel.X, GroundVel.Y, 0.f), Nh);
				if (Into < 0.f) { GroundVel.X -= Nh.X * Into; GroundVel.Y -= Nh.Y * Into; }
				if (Into < -6.f) { DragonSfx::Thud(this, Hit.ImpactPoint, FMath::Clamp(-Into / 15.f, 0.f, 1.f)); Shake = FMath::Max(Shake, 0.4f); }
			}
		}
		// The ground itself as a wall: a rise ahead too tall to step (a crag, a cut bank).
		const FVector Hv(GroundVel.X, GroundVel.Y, 0.f);
		const FVector Dir = Hv.GetSafeNormal();
		bool bWalled = false;
		if (!Dir.IsNearlyZero() && LegContacts > 0)
		{
			const float Here = FMath::Max(Legs[0].GroundZ, Legs[1].GroundZ);
			const float Ahead = SolidAtM(PosM.X + Dir.X * 2.9f * S, PosM.Y + Dir.Y * 2.9f * S);
			if (Ahead - Here > STEP_MAX * S && Ahead > PosM.Z + STEP_MAX * S)
			{
				const float Into = FVector::DotProduct(Hv, Dir);
				GroundVel.X -= Dir.X * Into; GroundVel.Y -= Dir.Y * Into;
				PosM.X = Start.X; PosM.Y = Start.Y;
			}
		}
		// M4b: rock between 37 and 58 degrees he can scramble up (SYS_OpenWorld §7.1), if he keeps walking into it. Probed
		// along what he is asked to do (the wall test above stops his velocity, so it cannot be the guide).
		const FVector WishDir = FVector(Wish.X, Wish.Y, 0.f).GetSafeNormal();
		if (!WishDir.IsNearlyZero() && LegContacts > 0 && Mag * GearM >= (float)DragonCore::Climb::EnterMinWishMS
			&& !bCrouching && !bApproach && !bInWater && !(Needs && Needs->IsWindSpent()) && !(Restraint && Restraint->IsBound()))
		{
			// The rise ahead of his forefeet: the ground 2.9 m and 5 m out along the wish (the legs' own heights would read a
			// step, not the slope, and the wall test stops him at ~0.85 measured from them).
			const float Near = SolidAtM(PosM.X + WishDir.X * 2.9f * S, PosM.Y + WishDir.Y * 2.9f * S);
			const float Far = SolidAtM(PosM.X + WishDir.X * 5.f * S, PosM.Y + WishDir.Y * 5.f * S);
			const float Slope = (Far - Near) / (2.1f * S);
			if (DragonCore::Climb::IsClimbable(Slope) && Near > PosM.Z + 0.6f * S && FVector(GroundVel.X, GroundVel.Y, 0.f).Size() < 2.5f)
			{
				bWalled = true;
				ClimbHoldT += Dt;
				if (ClimbHoldT >= (float)DragonCore::Climb::EnterHoldS) BeginClimb(WishDir);
			}
		}
		if (!bWalled) ClimbHoldT = 0.f;
	}

	// In and out of the water.
	bSwimming = Submerged > 0.25f && LegLoad < 0.6f;
	// M4b: out of the water onto his feet, wet: he shakes the spray off like a seal (STORY_BIBLE §3.3).
	if (bPrevSwimming && !bSwimming && LegLoad > 0.5f && Needs && Needs->GetWet01() > (float)DragonCore::Shake::AutoAboveWet) ShakeSpray();
	bPrevSwimming = bSwimming;
	// M5 (IMPL_M5 §5.6): perched and not asked to walk, he holds the top: a roof ridge is narrow and its pitch
	// (and his wings spread to dry, wet from the drizzle) would otherwise slide him off it mid-listen.
	if (bPerched && FMath::Abs(In.WalkFwd) < 0.05f && FMath::Abs(In.WalkSide) < 0.05f && FVector::Dist2D(PosM, PerchTo) < 3.0)
	{
		// Only the slide is held (horizontally): his height stays the legs' own, so contact is never lost.
		PosM.X = PerchTo.X;
		PosM.Y = PerchTo.Y;
		GroundVel.X = GroundVel.Y = 0.f;
	}
	// M4b: walking off the perch's top ends the perch.
	if (bPerched && Places && !Places->IsOnPerchTop(PosM))
	{
		UE_LOG(LogDragon, Display, TEXT("[Places] off the perch %s"), *PerchIdNow.ToString());
		bPerched = false;
	}
	if (bSwimming) Wet01 = 1.f;
	// M4: swimming soaks the wings; wading wets them as deep as he stands in it.
	if (bSwimming) FrameSoak = 1.f;
	else if (Submerged > 0.05f) FrameSoak = FMath::Max(FrameSoak, FMath::Min(1.f, Submerged * 1.5f));
	if (bApproach && Submerged > 0.1f)
	{
		// Settled onto the water: wings fold, he swims.
		bApproach = false;
		if (WebRig && WebRig->IsBound()) WebRig->BeginFold();
		DragonSfx::Splash(this, PosM * M, 0.3f);
	}
	if (Submerged > 0.08f && !bWasSwimming && VzBefore < -1.5f && SinceSplash > 0.6f)
	{
		const float Str = FMath::Clamp(-VzBefore / 8.f, 0.15f, 1.f);
		DragonSfx::Splash(this, PosM * M, Str);
		if (ADragonWake* Wk = ADragonWake::Get(this)) Wk->Disturb((PosM + FVector(0, 0, 0.5f)) * M, 400.f * S, -0.35f * Str, 4.f * Str);
		WaterSpray(PosM + FVector(0, 0, 0.6f), FVector(GroundVel.X, GroundVel.Y, 0.f) * 0.3f, 10 + FMath::RoundToInt(20 * Str), 0.6f + Str);
		SinceSplash = 0.f;
		if (bWasApproach && WebRig && WebRig->IsBound()) WebRig->BeginFold();
		bApproach = false;
	}
	SinceSplash += Dt;
	if (bSwimming || (Submerged > 0.05f && FVector(GroundVel.X, GroundVel.Y, 0.f).Size() > 0.6f))
	{
		// He pushes a bow wave and leaves a wake; each stroke of the legs a ripple.
		WakeTimer -= Dt;
		const float Sp = FVector(GroundVel.X, GroundVel.Y, 0.f).Size();
		if (ADragonWake* Wk = ADragonWake::Get(this))
			Wk->Disturb((PosM + Fw * 2.2f * S) * M, 140.f * S, -(0.03f + 0.04f * Sp), 0.08f * Sp);
		if (WakeTimer <= 0.f && Sp > 0.5f)
		{
			WakeTimer = 0.55f;
			if (ADragonWake* Wk = ADragonWake::Get(this)) Wk->Disturb(PosM * M, 260.f * S, -0.12f, 0.3f);
		}
	}

	// Off an edge with nothing under the feet: he falls a moment, then opens his wings.
	if (LegContacts == 0 && !bApproach && Submerged < 0.05f)
	{
		AirTime += Dt;
		if (AirTime > 0.3f && GroundVel.Z < -2.5f) { TakeOff(false); return; }
	}
	else AirTime = 0.f;

	WalkSpeed = FVector::DotProduct(FVector(GroundVel.X, GroundVel.Y, 0.f), Fw);
	// While still flying in, the rig keeps flying: feed it the approach as a slow, sinking flight.
	if (bApproach)
	{
		Flight.Airspeed = Flight.ActiveSpeed = FVector(GroundVel.X, GroundVel.Y, 0.f).Size();
		Flight.ClimbVel = GroundVel.Z;
	}
	Agl = 0.f;
	Prompt = bApproach ? TEXT("Landing — Space to go round") : bSwimming ? TEXT("Swimming — Space to take off") : TEXT("");
	PromptPriority = (uint8)EDragonPromptPriority::Movement;

	// Telemetry for the scripted tests.
	if (Script.bOn || bTelemetry)
	{
		TelemetryT += Dt;
		if (TelemetryT >= 0.1f)
		{
			TelemetryT = 0.f;
			UE_LOG(LogDragon, Display, TEXT("[Body] %s z=%.2f vz=%.2f vh=%.2f pitch=%.1f roll=%.1f legs=%d load=%.2f comp=%.2f/%.2f/%.2f/%.2f sub=%.2f"),
				bApproach ? TEXT("approach") : bSwimming ? TEXT("swim") : TEXT("ground"), PosM.Z, GroundVel.Z, FVector(GroundVel.X, GroundVel.Y, 0.f).Size(),
				FMath::RadiansToDegrees(GroundPitch), FMath::RadiansToDegrees(GroundRoll), LegContacts, LegLoad,
				Legs[0].Comp, Legs[1].Comp, Legs[2].Comp, Legs[3].Comp, Submerged);
		}
	}
}

// --- Over the water in flight: wingtips, feet and downwash ----------------------
void ADragonPawn::WaterSpray(const FVector& AtM, const FVector& VelM, int32 N, float Size)
{
	ADragonFX* FX = ADragonFX::Get(this);
	if (!FX) return;
	for (int32 i = 0; i < N; ++i)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Spray;
		const float A = FMath::FRand() * 2.f * PI;
		const FVector Out(FMath::Cos(A), FMath::Sin(A), 0.f);
		P.Pos = AtM * M + Out * 40.f * Size;
		P.Vel = (VelM + Out * (1.5f + 2.5f * FMath::FRand()) * Size + FVector(0, 0, (2.5f + 4.5f * FMath::FRand()) * FMath::Sqrt(Size))) * M;
		P.Drag = 0.9f; P.Gravity = 980.f;
		P.Life = 0.5f + 0.6f * FMath::FRand();
		P.Size0 = 12.f * Size; P.Size1 = (45.f + 50.f * FMath::FRand()) * Size; P.Stretch = 0.010f;
		P.Colour0 = FLinearColor(0.95f, 0.97f, 1.f); P.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
		P.Intensity = 0.42f; P.FadeIn = 0.02f;
		FX->Spawn(P);
		if ((i & 3) == 0)
		{
			// and a drift of fine mist that hangs where the spray was
			FDragonPuff Mi;
			Mi.Kind = EDragonPuff::Smoke;
			Mi.Pos = P.Pos + FVector(0, 0, 30.f);
			Mi.Vel = P.Vel * 0.25f;
			Mi.Drag = 2.f; Mi.Buoyancy = 10.f;
			Mi.Life = 1.2f + FMath::FRand();
			Mi.Size0 = 60.f * Size; Mi.Size1 = (220.f + 160.f * FMath::FRand()) * Size;
			Mi.Colour0 = FLinearColor(0.93f, 0.95f, 0.98f); Mi.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
			Mi.Intensity = 0.14f; Mi.FadeIn = 0.1f; Mi.Spin = FMath::FRand() - 0.5f;
			FX->Spawn(Mi);
		}
	}
}

void ADragonPawn::TickWaterFlight(float Dt)
{
	const float S = DragonScale;
	float Skim = 0.f;
	SprayTimer -= Dt;
	ADragonWake* Wk = nullptr;
	const FVector Fw = F::Forward(Flight.Heading), Ri = -F::Left(Flight.Heading);
	const FVector V = Flight.GetVelocity();
	const float Speed = (float)V.Size();
	const FVector Centre = PosM + FVector(0, 0, BODY_CENTRE * S);
	const float WaterZ = WaterLevelAtM(PosM.X, PosM.Y);
	if (Centre.Z - WaterZ > 40.f * S) { if (Ambience) Ambience->SetSkim(0.f); return; }
	if (SolidAtM(PosM.X, PosM.Y) > WaterZ - 0.3f) { if (Ambience) Ambience->SetSkim(0.f); return; }
	Wk = ADragonWake::Get(this);

	// The wingtips, from the body's roll (UE roll + = right wing down), a little behind the shoulders.
	const float R = -Flight.CurrentRoll;
	for (int32 Side = -1; Side <= 1; Side += 2)
	{
		const FVector Tip = Centre - Fw * (1.2f * S) + Ri * (Side * FMath::Cos(R) * HALF_SPAN * S) + FVector(0, 0, -Side * FMath::Sin(R) * HALF_SPAN * S);
		const float Depth = SeaAtM(Tip.X, Tip.Y) - (float)Tip.Z;
		if (Depth < -0.25f) continue;
		Wet01 = 1.f;   // M2: a wet dragon's wash damps fires (SYS_Hunters §9)
		FrameSoak = FMath::Max(FrameSoak, 0.7f);   // M4: a wingtip through the sea wets the wing
		// It cuts the surface: a moving point pushing water aside (the V of a wake falls out of
		// the wave equation), a sheet of spray thrown up and back, and a drag on that wing.
		const float D = FMath::Clamp(Depth + 0.25f, 0.f, 0.9f);
		const float SpT = FMath::Clamp(Speed / 40.f, 0.2f, 1.6f);
		if (Wk) Wk->Disturb(Tip * M, (50.f + 70.f * D) * S, -(0.08f + 0.25f * D) * FMath::Min(SpT, 1.f), 0.9f + 1.8f * D);
		Skim = FMath::Max(Skim, FMath::Clamp(0.35f + D * SpT, 0.f, 1.f));
		if (SprayTimer <= 0.f)
		{
			const FVector Throw = -V * 0.12f + Ri * (Side * 2.5f) + FVector(0, 0, 3.5f * SpT);
			WaterSpray(FVector(Tip.X, Tip.Y, SeaAtM(Tip.X, Tip.Y) + 0.1f), Throw, 2 + FMath::RoundToInt(3 * D * SpT), 0.5f + 0.8f * D * SpT);
		}
		if (!bTipWet[(Side + 1) / 2]) { DragonSfx::Splash(this, Tip * M, 0.25f + 0.4f * D * SpT); bTipWet[(Side + 1) / 2] = true; }
		// Water grabs the wing: speed bleeds and he is pulled round toward it, a little.
		Flight.ScrapeSpeed(FMath::Clamp(Dt * 0.12f * D, 0.f, 0.05f));
		Flight.Heading += Side * 0.10f * D * Dt;
	}
	{
		// feet and tail trailing in the water
		const float SeaHere = SeaAtM(PosM.X, PosM.Y);
		const float FeetDepth = SeaHere - (float)PosM.Z;
		if (FeetDepth > -0.3f)
		{
			Wet01 = 1.f;
			FrameSoak = FMath::Max(FrameSoak, 0.35f);   // M4: feet and tail trailing
			const float D = FMath::Clamp(FeetDepth + 0.3f, 0.f, 1.f);
			const float SpT = FMath::Clamp(Speed / 30.f, 0.2f, 1.6f);
			if (Wk) { Wk->Disturb((PosM - Fw * 0.8f * S + Ri * 0.6f * S) * M, 60.f * S, -(0.08f + 0.2f * D), 1.f); Wk->Disturb((PosM - Fw * 0.8f * S - Ri * 0.6f * S) * M, 60.f * S, -(0.08f + 0.2f * D), 1.f); }
			if (SprayTimer <= 0.f) WaterSpray(FVector(PosM.X, PosM.Y, SeaHere + 0.1f) - Fw * S, -V * 0.15f + FVector(0, 0, 2.5f), 3, 0.6f + 0.6f * D);
			Skim = FMath::Max(Skim, FMath::Clamp(0.3f + D, 0.f, 1.f));
			Flight.ScrapeSpeed(FMath::Clamp(Dt * 0.25f * D, 0.f, 0.06f));
			if (!bFeetWet) { DragonSfx::Splash(this, PosM * M, 0.3f + 0.4f * D); bFeetWet = true; }
		}
		else bFeetWet = false;
	}
	for (int32 i = 0; i < 2; ++i)
	{
		const FVector Tip = Centre - Fw * (1.2f * S) + Ri * ((i * 2 - 1) * FMath::Cos(R) * HALF_SPAN * S) + FVector(0, 0, -(i * 2 - 1) * FMath::Sin(R) * HALF_SPAN * S);
		if (SeaAtM(Tip.X, Tip.Y) - Tip.Z < -0.6f) bTipWet[i] = false;
	}

	// Downwash: hovering or slow and low, the wings blow a ring of ripples and a skirt of spray
	// off the sea, pulsing with each downstroke.
	const float Alt = (float)(Centre.Z - WaterZ);
	const float Wash = FMath::Square(FMath::Clamp(1.f - Alt / (18.f * S), 0.f, 1.f)) * (1.f - Smooth(Speed, 8.f, 30.f));
	if (Wash > 0.02f && Wk)
	{
		const float Amp = WebRig && WebRig->IsBound() ? FMath::Clamp(WebRig->GetWingAmp() / 0.6f, 0.3f, 1.3f) : 1.f;
		const FVector Under(PosM.X, PosM.Y, WaterZ);
		// The wings' downwash presses the water: rings of ripples running out, a dark rough
		// patch, and a fine mist of spray blown outward along the surface on each downstroke.
		// (Not foam: hovering never whips the sea white, and the old foam slab looked like it.)
		Wk->Disturb(Under * M, 550.f * S, -0.05f * Wash * Amp, 0.f);
		const float Ph = WebRig && WebRig->IsBound() ? WebRig->GetWingPhase01() : 0.f;
		if (Ph < LastWashPhase - 0.5f)
		{
			Wk->Disturb(Under * M, 650.f * S, -0.22f * Wash * Amp, 0.06f * Wash);
			if (ADragonFX* FX = ADragonFX::Get(this))
			{
				for (int32 k = 0; k < 14; ++k)
				{
					// droplets torn off the surface, skating outward
					FDragonPuff P;
					P.Kind = EDragonPuff::Spray;
					const float A = (k + FMath::FRand()) * 2.f * PI / 14.f;
					const FVector D(FMath::Cos(A), FMath::Sin(A), 0.f);
					P.Pos = Under * M + D * (350.f + 250.f * FMath::FRand()) * S + FVector(0, 0, 15.f);
					P.Vel = D * (900.f + 700.f * FMath::FRand()) * Wash + FVector(0, 0, 120.f + 200.f * FMath::FRand());
					P.Drag = 2.2f; P.Gravity = 500.f;
					P.Life = 0.6f + 0.5f * FMath::FRand();
					P.Size0 = 50.f; P.Size1 = 220.f; P.Stretch = 0.0025f;
					P.Colour0 = FLinearColor(0.95f, 0.97f, 1.f); P.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
					P.Intensity = 0.35f * Wash * Amp; P.FadeIn = 0.05f;
					FX->Spawn(P);
				}
				for (int32 k = 0; k < 6; ++k)
				{
					// and the thin mist it leaves, low and drifting outward
					FDragonPuff P;
					P.Kind = EDragonPuff::Smoke;
					const float A = (k + FMath::FRand()) * 2.f * PI / 6.f;
					const FVector D(FMath::Cos(A), FMath::Sin(A), 0.f);
					// (M3 round 2: round puffs read as white orbs) a flat strip lying across the outward drift, low on the water
					P.Pos = Under * M + D * 600.f * S + FVector(0, 0, 40.f);
					P.Vel = D * (500.f + 400.f * FMath::FRand()) * Wash + FVector(0, 0, 10.f);
					P.Drag = 1.2f; P.Buoyancy = 2.f;
					P.Life = 1.8f + FMath::FRand();
					P.Size0 = 90.f; P.Size1 = 260.f + 120.f * FMath::FRand();
					P.Axis = FVector(-D.Y, D.X, 0.f); P.LengthCm = 900.f + 400.f * (P.Life - 1.8f);   // (no extra FRand: the random stream stays as it was)
					P.Colour0 = FLinearColor(0.9f, 0.92f, 0.95f); P.Colour1 = FLinearColor(0.88f, 0.9f, 0.94f);
					P.Intensity = 0.07f * Wash * Amp; P.FadeIn = 0.2f; P.Spin = FMath::FRand() - 0.5f;
					FX->Spawn(P);
				}
			}
		}
		LastWashPhase = Ph;
		Skim = FMath::Max(Skim, Wash * 0.35f);
	}
	if (SprayTimer <= 0.f) SprayTimer = 0.035f;
	if (Ambience) Ambience->SetSkim(Skim);
}

float ADragonPawn::SeaAtM(float X, float Y) const
{
	// A lake's surface is flat; the sea's swell is M_Sea's.
	const float Lake = WaterLevelAtM(X, Y);
	if (Lake > SEA_LEVEL + 0.01f) return Lake;
	if (!SeaActor.IsValid()) SeaActor = ADragonSea::Get(this);
	return SEA_LEVEL + (SeaActor.IsValid() ? SeaActor->SurfaceM(X, Y) : 0.f);
}

float ADragonPawn::WaterLevelAtM(float X, float Y) const
{
	// The sea, or a lake where the ground lies under its surface (the lake mesh has no collision).
	if (const UWorld* World = GetWorld())
		if (const UGameInstance* GI = World->GetGameInstance())
			if (const UDragonWorldSubsystem* WS = GI->GetSubsystem<UDragonWorldSubsystem>())
			{
				const double L = WS->LakeLevelAt(X * M, Y * M);
				if (L > -1e8) return FMath::Max(SEA_LEVEL, (float)(L / M));
			}
	return SEA_LEVEL;
}

// ===========================================================================
// Terrain queries
// ===========================================================================
float ADragonPawn::SolidAtM(float X, float Y) const
{
	UWorld* World = GetWorld();
	if (!World) return 0.f;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonGround), false, this);
	FCollisionObjectQueryParams O;
	O.AddObjectTypesToQuery(ECC_WorldStatic);
	O.AddObjectTypesToQuery(ECC_WorldDynamic);
	const FVector From(X * M, Y * M, 4000.f * M);
	const FVector To(X * M, Y * M, -800.f * M);
	TArray<FHitResult> Hits;
	if (World->LineTraceMultiByObjectType(Hits, From, To, O, Q))
	{
		for (const FHitResult& H : Hits)
		{
			const AActor* A = H.GetActor();
			if (A && (A->IsA<AWaterBody>() || A == this)) continue;
			return H.ImpactPoint.Z / M;
		}
	}
	// No collision there (or no landscape yet): fall back to the baked heightmap.
	if (const UGameInstance* GI = World->GetGameInstance())
	{
		if (const UDragonWorldSubsystem* WS = GI->GetSubsystem<UDragonWorldSubsystem>())
		{
			return WS->HeightAt(X * M, Y * M) / M;
		}
	}
	return -200.f;
}

// ===========================================================================
// Camera (main.js 213-305, 2945-3226)
// ===========================================================================
float ADragonPawn::ViewAspect() const
{
	if (GEngine && GEngine->GameViewport)
	{
		FVector2D Size;
		GEngine->GameViewport->GetViewportSize(Size);
		if (Size.Y > 0) return Size.X / Size.Y;
	}
	return 16.f / 9.f;
}

void ADragonPawn::TickCamera(float Dt, const FFrameInput& In)
{
	const float SpeedT = bGrounded ? 0.f : Flight.GetSpeedRatio();
	const float Speed = bGrounded ? 0.f : FMath::Abs(Flight.ActiveSpeed);
	const float Heading = bGrounded ? WalkYaw : Flight.Heading;

	// Look input belongs to the player.
	if (In.bLooked) { LookIdle = 0.f; bRecentering = false; }
	else LookIdle += Dt;
	// Aiming zooms in: the look slows with the narrower view so the crosshair stays steady.
	const float AimSlow = 1.f - 0.35f * AimBlend;
	CamYaw += In.LookYaw * AimSlow;
	// Aiming, the camera swings well below him (to shoot up) and over him (to shoot down).
	const float PitchLo = FMath::Lerp(-PITCH_LIMIT, -1.15f, AimBlend);
	CamPitch = FMath::Clamp(CamPitch + In.LookPitch * AimSlow, PitchLo, PITCH_LIMIT);
	DistBase = FMath::Clamp(DistBase + In.BoomDelta * 22.f * Dt, 6.f, 46.f);
	if (In.bRecenter) bRecentering = true;

	if (bRecentering)
	{
		const float D = F::AngleDelta(CamYaw, Heading + PI);
		CamYaw += D * F::Damp(7.f, Dt);
		if (FMath::Abs(D) < 0.01f) bRecentering = false;
	}
	else if (!bGrounded)
	{
		// (never while aiming: the crosshair stays where the player put it)
		const float Ramp = FMath::Clamp(LookIdle - TRAIL_DELAY, 0.f, 1.f) * (1.f - AimBlend);
		const float Lam = FMath::Lerp(0.8f, 3.6f, SpeedT);
		CamYaw += F::AngleDelta(CamYaw, Heading + PI) * F::Damp(Lam * Ramp, Dt);
		CamPitch += ((0.26f - CamPath * 0.55f) - CamPitch) * F::Damp(Lam * Ramp * 0.5f, Dt);
	}
	else
	{
		const float Ramp = FMath::Clamp(LookIdle - 1.5f, 0.f, 1.f) * (1.f - AimBlend);
		const float Away = FMath::Max(0.f, FMath::Cos(F::AngleDelta(CamYaw + PI, WalkYaw)));
		const float Moving = FMath::Clamp(FMath::Abs(WalkSpeed) / WALK_SPEED, 0.f, 1.f);
		CamYaw += F::AngleDelta(CamYaw, WalkYaw + PI) * F::Damp(0.9f * Ramp * Away * Away * Moving, Dt);
		CamPitch += (0.06f - CamPitch) * F::Damp(1.2f * Ramp, Dt);
	}

	// Aim blend (air only)
	const bool bAimWant = In.bAim && !bApproach;
	AimBlend += ((bAimWant ? 1.f : 0.f) - AimBlend) * F::Damp(9.f, Dt);

	// Focus point
	CamPath += ((bGrounded ? 0.f : Flight.PathAngle) - CamPath) * F::Damp(2.4f, Dt);
	const float Lead = LEAD_MAX * FMath::Pow(SpeedT, LEAD_CURVE);
	const FVector Fwd = F::Forward(Heading);
	const FVector LeadXY = Fwd * (FMath::Cos(CamPath) * Lead);
	CamLead.X += (LeadXY.X - CamLead.X) * F::Damp(5.f, Dt);
	CamLead.Y += (LeadXY.Y - CamLead.Y) * F::Damp(5.f, Dt);
	CamLead.Z += (FMath::Sin(CamPath) * Lead - CamLead.Z) * F::Damp(3.f, Dt);
	const FVector Target = PosM + CamLead + FVector(0, 0, LOOK_HEIGHT * DragonScale);

	const FVector Delta = PosM - PrevPosM;
	if (!bCamInit || Delta.Size() > FMath::Max(60.f, 0.6f * Speed + 20.f))
	{
		CamVel = FVector::ZeroVector;
		FocusLag = FVector::ZeroVector;
	}
	else
	{
		CamVel = FMath::Lerp(CamVel, Delta / Dt, F::Damp(8.f, Dt));
	}
	const float TrackXY = FMath::Max(18.f, Speed / 2.f), TrackZ = FMath::Max(7.f, Speed / 6.f);
	FocusLag.X += (-CamVel.X / TrackXY - FocusLag.X) * F::Damp(10.f, Dt);
	FocusLag.Y += (-CamVel.Y / TrackXY - FocusLag.Y) * F::Damp(10.f, Dt);
	FocusLag.Z += (-CamVel.Z / TrackZ - FocusLag.Z) * F::Damp(6.f, Dt);
	FocusLag = FocusLag.GetClampedToMaxSize(2.f);
	FocusM = Target + FocusLag;

	// Boom with occlusion
	const FVector Boom = BoomDir(CamYaw, CamPitch);
	const float Dist = (bGrounded ? 10.5f : DistBase + DIST_SPEED * SpeedT) * DragonScale;
	const float Lift = bGrounded ? 1.8f : 2.f;
	float Clear = 1.f;
	float PrevMargin = 1e9f;
	for (int32 i = 1; i <= OCCLUDE_STEPS; ++i)
	{
		const float T = (float)i / OCCLUDE_STEPS;
		const FVector P = FocusM + Boom * (Dist * T) + FVector(0, 0, Lift * T);
		const float Margin = P.Z - (FMath::Max(SolidAtM(P.X, P.Y), WaterLevelAtM(P.X, P.Y)) + OCCLUDE_CLEAR);
		if (Margin < 0.f)
		{
			const float Frac = PrevMargin < 1e8f ? PrevMargin / (PrevMargin - Margin) : 0.f;
			Clear = (i - 1 + Frac) / OCCLUDE_STEPS;
			break;
		}
		PrevMargin = Margin;
	}
	BoomScale += (Clear - BoomScale) * F::Damp(Clear < BoomScale ? 9.f : 2.2f, Dt);
	BoomScale = FMath::Clamp(BoomScale, 0.1f, 1.f);
	const float Armed = FMath::Max(Dist * BoomScale * (1.f - (1.f - AIM_BOOM) * AimBlend), BOOM_HARD_MIN * FMath::Min(1.f, DragonScale));
	const FVector Right(Boom.Y, -Boom.X, 0.f);
	const FVector RightN = Right.GetSafeNormal();
	// Hunted and low (playtest round 2: his own body hid the camp and the men about to throw): 3 m higher,
	// 8 deg more down. Calm, the blend is 0 and the camera is exactly the old one.
	{
		const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
		const bool bHuntLow = Hunt && !Captive.IsValid() && Hunt->IsRoused() && (bGrounded || GetAGL() < 40.f);
		HuntCamBlend += ((bHuntLow ? 1.f : 0.f) - HuntCamBlend) * F::Damp(1.5f, Dt);
		if (!bHuntLow && HuntCamBlend < 1e-3f) HuntCamBlend = 0.f;
	}
	const FVector Desired = FocusM + Boom * Armed + FVector(0, 0, Lift) + RightN * (AIM_SHOULDER * AimBlend) + FVector(0, 0, AIM_RISE * AimBlend)
		+ FVector(0, 0, 3.f * HuntCamBlend * (1.f - AimBlend));
	const FVector LagV = (-CamVel / FMath::Max(9.f, Speed / 12.f)).GetClampedToMaxSize(BOOM_MAX_LAG);
	if (!bCamInit) CamRel = Desired - FocusM;
	CamRel = FMath::Lerp(CamRel, Desired - FocusM + LagV, F::Damp(9.f, Dt));
	CamPosM = FocusM + CamRel;

	// Keep the camera out of the ground and the sea.
	const float MinZ = FMath::Max(SolidAtM(CamPosM.X, CamPosM.Y) + 3.f, WaterLevelAtM(CamPosM.X, CamPosM.Y) + 4.f);
	if (CamPosM.Z < MinZ)
	{
		CamPosM.Z += (MinZ - CamPosM.Z) * F::Damp(18.f, Dt);
		CamPosM.Z = FMath::Max(CamPosM.Z, (double)(MinZ - 2.5f));
	}
	bCamInit = true;

	// Look-at, with the aim shoulder offset
	const FVector FlatFwd = FVector(-Boom.X, -Boom.Y, 0.f).GetSafeNormal();
	// Aiming, the view looks straight along the camera's yaw and pitch (a little above the boom's
	// own slant, so the resting aim is about level): the crosshair goes wherever the mouse puts it,
	// from far below him to high overhead. (It used to look at a point 30 m ahead at his height,
	// so pitching the camera hardly moved the aim at all.)
	const float AimPitch = -(CamPitch - 0.2f);
	const FVector AimDir = FlatFwd * FMath::Cos(AimPitch) + FVector(0, 0, FMath::Sin(AimPitch));
	LookAtM = FMath::Lerp(FocusM, CamPosM + AimDir * 80.f, AimBlend);
	FRotator Rot = (LookAtM - CamPosM).Rotation();
	if (HuntCamBlend > 0.f) Rot.Pitch -= 8.f * HuntCamBlend * (1.f - AimBlend);

	// Horizon lean in a carve (subtle).
	const float TurnT = bGrounded ? 0.f : Flight.GetTurnT();
	// (on the ground the horizon levels quickly: a bank left over from the last turn tipped the view)
	CamLean += ((AimBlend > 0.5f ? 0.f : -TurnT * 0.20f) - CamLean) * F::Damp(bGrounded ? 9.f : 3.4f, Dt);
	// Web: positive lean rolls the camera counter-clockwise; in a left turn (TurnT>0) it rolls clockwise.
	Rot.Roll = -FMath::RadiansToDegrees(CamLean);

	// FOV: the web values are vertical; UE wants horizontal.
	const float VTarget = FOV_BASE + FOV_SPEED_GAIN * SpeedT * SpeedT + FOV_TURBO * Flight.GetTurboT() * (bGrounded ? 0.f : 1.f) - AIM_FOV * AimBlend;
	FovV += (VTarget - FovV) * F::Damp(FOV_LAMBDA, Dt);
	const float HFov = 2.f * FMath::RadiansToDegrees(FMath::Atan(FMath::Tan(FMath::DegreesToRadians(FovV) * 0.5f) * ViewAspect()));

	FVector CamOut = CamPosM;
	if (Shake > 0.f)
	{
		// A hard landing or a knock: a short, heavy jolt.
		ShakeT += Dt;
		CamOut += FVector(FMath::Sin(ShakeT * 37.f), FMath::Sin(ShakeT * 29.f + 1.f), FMath::Sin(ShakeT * 43.f + 2.f) * 1.6f) * (0.11f * Shake * DragonScale);
		Shake = FMath::Max(0.f, Shake - Dt * 2.4f);
	}
	Camera->SetWorldLocationAndRotation(CamOut * M, Rot);
	Camera->SetFieldOfView(FMath::Clamp(HFov, 40.f, 150.f));

	// Trees between the camera and the dragon fade out (M_Foliage / M_SurfaceFade read this).
	if (!ViewMPC) ViewMPC = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/World/Materials/MPC_Weather.MPC_Weather"));
	if (ViewMPC)
	{
		const FVector F = FocusM * M;
		UKismetMaterialLibrary::SetVectorParameterValue(this, ViewMPC, TEXT("Focus"), FLinearColor(F.X, F.Y, F.Z, 450.f * DragonScale));
	}
}

float ADragonPawn::GetCompassDegrees() const
{
	// Bearing of where the camera looks; north is UE -Y (web -z).
	const float H = CamYaw + PI;
	float Deg = FMath::RadiansToDegrees(FMath::Atan2(FMath::Sin(H), -FMath::Cos(H)));
	if (Deg < 0.f) Deg += 360.f;
	return Deg;
}

// ===========================================================================
// Fire (plasma.js)
// ===========================================================================
FVector ADragonPawn::AimPointM() const
{
	// March the screen-centre ray over terrain and sea, 20 m to 1500 m.
	const FVector Dir = (LookAtM - CamPosM).GetSafeNormal();
	float Far = 1500.f;
	if (UWorld* World = GetWorld())
	{
		// Rocks, houses, anything with collision in front of the ground (not the dragon himself).
		FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonAim), false, this);
		FHitResult Hit;
		const FVector From = CamPosM + Dir * 12.f;
		if (World->LineTraceSingleByChannel(Hit, From * M, (CamPosM + Dir * Far) * M, ECC_Visibility, Q))
			Far = FMath::Min(Far, 12.f + (float)Hit.Distance / M);
	}
	float T = 20.f;
	while (T < Far)
	{
		const FVector P = CamPosM + Dir * T;
		if (P.Z <= FMath::Max(SolidAtM(P.X, P.Y), WaterLevelAtM(P.X, P.Y))) return P;
		T += T < 200.f ? 4.f : 12.f;
	}
	return CamPosM + Dir * Far;
}

void ADragonPawn::TickFire(float Dt, const FFrameInput& In)
{
	// Hooded, caged or lying spent, there is no spark (C12).
	if ((Restraint && Restraint->IsHooded()) || Captive.IsValid() || CollapseLeft > 0.f) return;
	FireCooldown = FMath::Max(0.f, FireCooldown - Dt);
	SparkHeldT = FMath::Max(0.f, SparkHeldT - Dt);
	if (SparkHeldT > 0.f) Prompt = TEXT("Too close to loose a spark");
	if (Shots < MAX_SHOTS)
	{
		RechargeT += Dt;
		if (RechargeT >= RECHARGE_TIME) { RechargeT = 0.f; ++Shots; }
	}
	else RechargeT = 0.f;

	if (!(In.bFirePressed || (In.bFire && FireCooldown <= 0.f))) return;
	if (FireCooldown > 0.f || Shots <= 0) return;
	// Netted on the ground and aiming down, Fire is the burn (the restraint component spends the charges), not a bolt.
	if (bGrounded && Restraint && Restraint->IsBound() && GetAimPitch() < -0.35f) return;
	// S1: a man within reach of the mouth. Wherever it burst it would be within 3 m of him, so the spark
	// is not loosed at all (no charge spent).
	if (IsPersonAtMuzzle(MuzzleM())) { SparkHeldT = 1.2f; return; }

	// The jaw snaps open first; the bolt leaves between the lips 45 ms later (ReleaseShot).
	bShotPending = true;
	ShotDelay = WebRig && WebRig->IsFulo() ? 0.045f : 0.f;
	if (WebRig) WebRig->NotifyFire();
	--Shots;
	FireCooldown = FIRE_COOLDOWN;
	SinceShot = 0.f;
	if (Restraint) Restraint->OnSparkShot();
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::SparkFired, PosM);
}

FVector ADragonPawn::MuzzleM() const
{
	const FVector Fwd = F::Forward(bGrounded ? WalkYaw : Flight.Heading);
	FVector Muzzle = PosM + FVector(0, 0, 1.6f * DragonScale) + Fwd * (5.2f * DragonScale);
	FVector MouthCm;
	if (WebRig && WebRig->GetMouthWorld(MouthCm)) Muzzle = MouthCm / M;
	return Muzzle;
}

bool ADragonPawn::IsPersonAtMuzzle(const FVector& MuzzleAtM) const
{
	// The bolt's first sub-step starts here: the mercy fuse needs it 3 m clear (half a metre to spare for
	// a man walking in during the 45 ms jaw snap).
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	return Hunt && Hunt->NearestPersonM(MuzzleAtM) < (float)DragonCore::Hunt::Safety::MinBurstClearM + 0.5f;
}

void ADragonPawn::ReleaseShot(float Dt)
{
	if (!bShotPending) return;
	ShotDelay -= Dt;
	if (ShotDelay > 0.f) return;
	bShotPending = false;

	const float H = bGrounded ? WalkYaw : Flight.Heading;
	const float Path = bGrounded ? 0.f : Flight.PathAngle;
	const FVector Fwd = F::Forward(H);
	const FVector Muzzle = MuzzleM();
	// (45 ms after the press: someone may have stepped up to the mouth since. The charge comes back.)
	if (IsPersonAtMuzzle(Muzzle)) { ++Shots; SparkHeldT = 1.2f; bShotAtTarget = false; return; }
	FVector Dir;
	if (bShotAtTarget) Dir = (ShotTargetM - Muzzle).GetSafeNormal();
	else if (AimBlend > 0.5f) Dir = (AimPointM() - Muzzle).GetSafeNormal();
	else Dir = (Fwd * FMath::Cos(Path) + FVector(0, 0, FMath::Sin(Path))).GetSafeNormal();
	bShotAtTarget = false;
	const FVector Carry = bGrounded ? FVector::ZeroVector : Flight.GetVelocity();
	const float Speed = MUZZLE_SPEED + FMath::Max(0.f, (float)FVector::DotProduct(Carry, Dir));
	if (UWorld* World = GetWorld())
	{
		FActorSpawnParameters SP;
		SP.Owner = this;
		SP.Instigator = this;
		SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		UClass* Cls = PlasmaClass ? PlasmaClass.Get() : ADragonPlasma::StaticClass();
		if (ADragonPlasma* P = World->SpawnActor<ADragonPlasma>(Cls, Muzzle * M, Dir.Rotation(), SP)) P->Launch(Dir * Speed * M);
	}
}

// ===========================================================================
// Transform
// ===========================================================================
void ADragonPawn::ApplyTransform()
{
	const float H = bGrounded ? WalkYaw : Flight.Heading;
	SetActorLocationAndRotation(PosM * M, FRotator(0.f, F::HeadingToYaw(H), 0.f));
	float PitchDeg, RollDeg;
	if (bGrounded)
	{
		PitchDeg = FMath::RadiansToDegrees(GroundPitch);
		RollDeg = FMath::RadiansToDegrees(GroundRoll);
	}
	else
	{
		PitchDeg = FMath::RadiansToDegrees(Flight.CurrentPitch);
		// Web +roll = LEFT wing down; UE +roll = right wing down.
		RollDeg = -FMath::RadiansToDegrees(Flight.CurrentRoll);
	}
	Attitude->SetRelativeRotation(FRotator(PitchDeg, 0.f, RollDeg + ShakeRollDeg));
}

float ADragonPawn::GetShotRecharge01() const
{
	// The HUD's spark pips: how far the next shot has refilled (0 when all six are ready).
	return Shots >= MAX_SHOTS ? 0.f : FMath::Clamp(RechargeT / RECHARGE_TIME, 0.f, 1.f);
}

// ===========================================================================
// M4: the animal (Docs/Design/IMPL_M4.md §6)
// ===========================================================================
EDragonLocomotion ADragonPawn::ResolveLocomotion() const
{
	if (CollapseLeft > 0.f) return EDragonLocomotion::Resting;
	if (Captive.IsValid()) return EDragonLocomotion::Captured;
	if (bSleeping) return EDragonLocomotion::Resting;
	if (bGrounded)
	{
		if (bApproach) return EDragonLocomotion::Approach;
		if (bSwimming) return EDragonLocomotion::Swim;
		if (bClimbing) return EDragonLocomotion::Climb;
		if (bPerched) return EDragonLocomotion::Perch;
		return EDragonLocomotion::Ground;
	}
	if (bCarrying) return EDragonLocomotion::Carry;
	if (PlungeT > 0.f) return EDragonLocomotion::Plunge;
	return EDragonLocomotion::Fly;
}

const TCHAR* ADragonPawn::LocomotionName(EDragonLocomotion L)
{
	switch (L)
	{
	case EDragonLocomotion::Fly: return TEXT("fly");
	case EDragonLocomotion::Approach: return TEXT("approach");
	case EDragonLocomotion::Ground: return TEXT("ground");
	case EDragonLocomotion::Swim: return TEXT("swim");
	case EDragonLocomotion::Plunge: return TEXT("plunge");
	case EDragonLocomotion::Climb: return TEXT("climb");
	case EDragonLocomotion::Perch: return TEXT("perch");
	case EDragonLocomotion::Resting: return TEXT("resting");
	case EDragonLocomotion::Carry: return TEXT("carry");
	case EDragonLocomotion::Captured: return TEXT("captured");
	}
	return TEXT("?");
}

void ADragonPawn::PlungeCatch(const FVector& VelM)
{
	if (!Needs || !Needs->IsEnabled()) return;
	UDragonForageSubsystem* Forage = UDragonForageSubsystem::Get(this);
	if (!Forage) return;
	// A gannet's dive: steep enough to go in after them (15 deg: Gentle), within 8 m of the shoal's edge.
	const float SteepDeg = FMath::RadiansToDegrees(FMath::Atan2((float)-VelM.Z, (float)FVector2D(VelM.X, VelM.Y).Size()));
	const int32 Shoal = Forage->ShoalAt(PosM, 8.f);
	if (Shoal < 0)
	{
		if (Script.bOn || bTelemetry) UE_LOG(LogDragon, Display, TEXT("[Forage] plunge: no shoal here (%.0f, %.0f) steep=%.0f"), PosM.X, PosM.Y, SteepDeg);
		return;
	}
	if (SteepDeg < 15.f)
	{
		UE_LOG(LogDragon, Display, TEXT("[Forage] plunge too shallow over %s (steep=%.0f, needs 15)"), *Forage->GetShoalId(Shoal).ToString(), SteepDeg);
		return;
	}
	if (Forage->TakeCatch(Shoal) <= 0)
	{
		UE_LOG(LogDragon, Display, TEXT("[Forage] plunge: %s is fished out"), *Forage->GetShoalId(Shoal).ToString());
		return;
	}
	Needs->Eat((float)DragonCore::Needs::HerringFed);
	// M5: the story counts his catches (ch01 "the herring", ch02 "three ways to eat": IMPL_M5 §3.5).
	if (UDragonWorldStateSubsystem* WSF = UDragonWorldStateSubsystem::Get(this)) { WSF->AddFlag(TEXT("fish.caught"), 1); WSF->AddFlag(TEXT("fish.recent"), 1); }
	UE_LOG(LogDragon, Display, TEXT("[Forage] catch=herring fed=+%.0f now=%.1f shoal=%s steep=%.0f"), (float)DragonCore::Needs::HerringFed,
		Needs->GetFed01() * 100.f, *Forage->GetShoalId(Shoal).ToString(), SteepDeg);
}

void ADragonPawn::TickNeedsFrame(float Dt, const FFrameInput& In)
{
	if (!Needs) return;
	if (!bGrounded && Flight.RollDir != 0 && PrevRollDir == 0) Needs->OnRollStarted();

	// Wet and standing still on his feet, he spreads his wings to dry (STORY_BIBLE §3.3: like a cormorant).
	const bool bStill = Needs->IsEnabled() && (Locomotion == EDragonLocomotion::Ground || Locomotion == EDragonLocomotion::Perch)
		&& FMath::Abs(WalkSpeed) < 0.3f && FMath::Abs(In.WalkFwd) < 0.05f && FMath::Abs(In.WalkSide) < 0.05f && !bCrouching
		&& AimBlend < 0.3f && !(Restraint && Restraint->IsBound()) && !IsBeingTaken();
	StillT = bStill ? StillT + Dt : 0.f;
	if (!bSprawled && StillT > 1.5f && Needs->GetWet01() > 0.08f)
	{
		bSprawled = true;
		UE_LOG(LogDragon, Display, TEXT("[Needs] sprawl: wings out to dry (wet %.2f)"), Needs->GetWet01());
	}
	else if (bSprawled && (!bStill || Needs->GetWet01() <= 0.f))
	{
		bSprawled = false;
		UE_LOG(LogDragon, Display, TEXT("[Needs] sprawl ends (wet %.2f)"), Needs->GetWet01());
	}
	// Asleep at a lair he settles with his wings out on the bracken (STORY_BIBLE §3.6: "Settled: wings sprawled out").
	SprawlBlend += (((bSprawled || bSleeping) ? 1.f : 0.f) - SprawlBlend) * F::Damp(1.6f, Dt);
	if (bGrounded) SprawlPeak = FMath::Max(SprawlPeak, SprawlBlend);
	if (!bSprawled && SprawlBlend < 0.002f) SprawlBlend = 0.f;
	if (bSprawled && Prompt.IsEmpty()) Prompt = TEXT("Drying his wings");

	FNeedsPawnFrame NF;
	NF.PosM = PosM;
	const EDragonLocomotion L = Locomotion;
	NF.bAirborne = L == EDragonLocomotion::Fly || L == EDragonLocomotion::Plunge || L == EDragonLocomotion::Carry || L == EDragonLocomotion::Approach;
	NF.bGrounded = L == EDragonLocomotion::Ground || L == EDragonLocomotion::Perch || L == EDragonLocomotion::Climb;
	NF.bSwimming = L == EDragonLocomotion::Swim;
	NF.bResting = L == EDragonLocomotion::Resting;
	NF.bCaptive = L == EDragonLocomotion::Captured || IsBeingTaken();
	NF.bBurst = !bGrounded && Flight.bBursting;
	NF.bTurbo = !bGrounded && Flight.bTurbo;
	NF.bZoom = !bGrounded && Flight.Mode == EDragonFlightMode::Zoom;
	NF.SpeedMS = (bGrounded && !bApproach) ? FMath::Abs(WalkSpeed) : FMath::Abs(Flight.ActiveSpeed);
	NF.ClimbMS = Flight.ClimbVel;
	NF.Soak01 = FrameSoak;
	NF.bSprawled = bSprawled;
	NF.GroundZM = bGrounded ? (float)PosM.Z : (float)(PosM.Z - Agl);
	NF.bClimbing = L == EDragonLocomotion::Climb;
	Needs->TickNeeds(Dt, NF);
}

FString ADragonPawn::GetModeName() const
{
	if (bSleeping) return TEXT("Asleep");
	if (bClimbing) return TEXT("Climbing");
	if (bGrounded && bPerched) return TEXT("Perched");
	if (bGrounded) return bApproach ? TEXT("Landing") : bSwimming ? TEXT("Swimming") : FMath::Abs(WalkSpeed) > 9.f ? TEXT("Galloping") : FMath::Abs(WalkSpeed) > 0.4f ? TEXT("Walking") : TEXT("Standing");
	switch (Flight.Mode)
	{
	case EDragonFlightMode::Drop: return TEXT("Drop");
	case EDragonFlightMode::Zoom: return TEXT("Zoom climb");
	case EDragonFlightMode::Stall: return TEXT("Stall");
	case EDragonFlightMode::Dive: return TEXT("Dive");
	case EDragonFlightMode::Recover: return TEXT("Pull-up");
	default: break;
	}
	if (Flight.bTurbo) return TEXT("Turbo");
	if (Flight.bBursting) return TEXT("Flat out");
	if (Flight.ActiveSpeed < 3.f) return TEXT("Hover");
	return TEXT("Flying");
}

// The prompt bus (DragonPrompts.h) shows the most important prompt of any system. The pawn still
// writes its one FString (last writer wins inside the pawn, as before) and offers it every tick.
void ADragonPawn::PushPrompt()
{
	if (Prompt.IsEmpty()) return;
	if (UDragonPromptBus* Bus = UDragonPromptBus::Get(this))
		Bus->PushText(TEXT("pawn"), FText::FromString(Prompt), (EDragonPromptPriority)PromptPriority);
}

// ===========================================================================
// M4b: the animal on the ground, perched and asleep (Docs/Design/IMPL_M4.md §11)
// ===========================================================================

DragonCore::Approach::Stimulus ADragonPawn::MakeStimulus(const FVector& FromM) const
{
	DragonCore::Approach::Stimulus S;
	const FVector To = FromM - PosM;
	S.DistM = To.Size();
	const FVector V = GetVelocityM();
	S.ClosingMS = S.DistM > 1e-3 ? FVector::DotProduct(V, To / S.DistM) : 0.0;
	S.bAirborne = !bGrounded || bApproach || PerchArcT >= 0.f;
	S.bSwimming = bSwimming;
	S.SpeedMS = (bGrounded && !bApproach) ? FMath::Abs(WalkSpeed) : (PerchArcT >= 0.f ? 6.0 : Flight.ActiveSpeed);
	S.bCrouched = bCrouching || bSleeping;
	S.bBurst = !bGrounded && Flight.bBursting;
	S.bTurbo = !bGrounded && Flight.bTurbo;
	S.bHoverLow = !bGrounded && PerchArcT < 0.f && Flight.ActiveSpeed < 8.f && Agl < 25.f;
	S.SinceSparkS = SinceShot;
	S.SinceLandS = SinceLandS;
	S.LandSinkMS = LandSinkMS;
	return S;
}

void ADragonPawn::BeginPerch(const FVector& TopM, float YawDeg, FName PerchId)
{
	PerchFrom = PosM;
	PerchTo = TopM;
	PerchYawDeg = YawDeg;
	PerchFromHeading = bGrounded ? WalkYaw : Flight.Heading;
	PerchArcT = 0.f;
	PerchIdNow = PerchId;
	bPerched = false;
	UE_LOG(LogDragon, Display, TEXT("[Places] perch assist onto %s from %.0f m at %.0f m/s"), *PerchId.ToString(), FVector::Dist(PosM, TopM),
		bGrounded ? FMath::Abs(WalkSpeed) : Flight.ActiveSpeed);
}

void ADragonPawn::TickPerchArc(float Dt)
{
	PerchArcT += Dt;
	const double T = FMath::Clamp(PerchArcT / (float)DragonCore::Perch::ArcS, 0.f, 1.f);
	const DragonCore::Vec3 P = DragonCore::Perch::ArcPoint(DragonBridge::ToVec3(PerchFrom), DragonBridge::ToVec3(PerchTo), T);
	PosM = FVector(P.X, P.Y, P.Z);
	Flight.Airspeed = Flight.ActiveSpeed = FMath::Max(0.f, Flight.ActiveSpeed - 20.f * Dt);
	Flight.SetHeading(FMath::Lerp(PerchFromHeading, PerchFromHeading + F::AngleDelta(PerchFromHeading, F::YawToHeading(PerchYawDeg)), (float)T));
	Agl = FMath::Max(0.f, (float)(PosM.Z - PerchTo.Z));
	Prompt = TEXT("Perching");
	if (T < 1.0) return;
	// Set down on the top: his feet on whatever is there (a roof's ridge, a stack's crown), wings folding.
	PerchArcT = -1.f;
	const float Solid = SolidAtM(PerchTo.X, PerchTo.Y);
	PosM = FVector(PerchTo.X, PerchTo.Y, FMath::Abs(Solid - PerchTo.Z) < 3.f ? Solid : PerchTo.Z);
	PrevPosM = PosM;
	bGrounded = true; bApproach = false; bFlaring = false; bSwimming = false;
	WalkYaw = F::YawToHeading(PerchYawDeg);
	GroundVel = FVector::ZeroVector;
	WalkSpeed = 0.f;
	GroundPitch = GroundRoll = GroundPitchVel = GroundRollVel = 0.f;
	for (FLeg& L : Legs) { L.bContact = false; L.Comp = 0.f; }
	if (WebRig && WebRig->IsBound()) WebRig->BeginFold();
	SinceLandS = 0.f;
	LandSinkMS = 1.f;
	bPerched = true;
	DragonSfx::Thud(this, PosM * M, 0.2f);
	UE_LOG(LogDragon, Display, TEXT("[Places] perched on %s at (%.0f, %.0f, %.1f)"), *PerchIdNow.ToString(), PosM.X, PosM.Y, PosM.Z);
}

void ADragonPawn::BeginClimb(const FVector& UpDir)
{
	bClimbing = true;
	bClimbSliding = false;
	ClimbHoldT = 0.f;
	WalkYaw = FMath::Atan2(UpDir.X, UpDir.Y);
	ClimbLogT = 0.f;
	ClimbStartM = PosM;
	bPerched = false;
	bSprawled = false;
	UE_LOG(LogDragon, Display, TEXT("[Climb] scramble up from (%.0f, %.0f, %.1f) heading %.0f"), PosM.X, PosM.Y, PosM.Z, F::HeadingToYaw(FMath::Atan2(UpDir.X, UpDir.Y)));
}

void ADragonPawn::EndClimb(const TCHAR* Why)
{
	bClimbing = false;
	bClimbSliding = false;
	ClimbHoldT = 0.f;
	GroundVel = FVector::ZeroVector;
	UE_LOG(LogDragon, Display, TEXT("[Climb] %s at (%.0f, %.0f, %.1f), %.1f m above where he started"), Why, PosM.X, PosM.Y, PosM.Z, PosM.Z - ClimbStartM.Z);
}

void ADragonPawn::TickClimb(float Dt, const FFrameInput& In)
{
	// The scramble (SYS_OpenWorld §7.1): kinematic along the slope, feet on the rock; 2 m/s up, 3 across.
	if (In.bUpPressed || In.bPadUpTakeoff)
	{
		EndClimb(TEXT("leaps off"));
		TakeOff(true);
		return;
	}
	const UDragonWorldSubsystem* WS = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	auto H = [this, WS](float X, float Y) { return WS ? (float)(WS->HeightAt(X * M, Y * M) / M) : SolidAtM(X, Y); };
	// The fall line under his forefeet (2.5 m ahead of the root): the rock he is on, not the ledge his hind feet left.
	const FVector Q = PosM + F::Forward(WalkYaw) * (2.5f * DragonScale);
	const float Gx = (H(Q.X + 1.5f, Q.Y) - H(Q.X - 1.5f, Q.Y)) / 3.f;
	const float Gy = (H(Q.X, Q.Y + 1.5f) - H(Q.X, Q.Y - 1.5f)) / 3.f;
	const float Slope = FMath::Sqrt(Gx * Gx + Gy * Gy);
	if (Slope < (float)DragonCore::Climb::ExitBelow) { EndClimb(TEXT("over the top")); return; }
	const FVector Up = FVector(Gx, Gy, 0.f) / FMath::Max(Slope, 1e-3f);
	const FVector Across(-Up.Y, Up.X, 0.f);
	const float CamFwd = CamYaw + PI;
	const FVector Wish = F::Forward(CamFwd) * FMath::Clamp(In.WalkFwd, -1.f, 1.f) + F::Forward(CamFwd - HALF_PI) * FMath::Clamp(In.WalkSide, -1.f, 1.f);
	if (Needs && Needs->IsWindSpent() && !bClimbSliding)
	{
		bClimbSliding = true;
		UE_LOG(LogDragon, Display, TEXT("[Climb] the wind is spent: he slides back"));
	}
	FVector Move;
	if (bClimbSliding)
	{
		const FVector Back(ClimbStartM.X - PosM.X, ClimbStartM.Y - PosM.Y, 0.f);
		if (Back.Size() < 0.6f) { EndClimb(TEXT("slid back down")); return; }
		Move = Back.GetSafeNormal() * (float)DragonCore::Climb::SlideMS;
	}
	else Move = Up * (FVector::DotProduct(Wish, Up) * (float)DragonCore::Climb::UpMS) + Across * (FVector::DotProduct(Wish, Across) * (float)DragonCore::Climb::AcrossMS);
	const float Z0 = PosM.Z;
	PosM.X += Move.X * Dt;
	PosM.Y += Move.Y * Dt;
	PosM.Z = SolidAtM(PosM.X, PosM.Y);
	GroundVel = FVector(Move.X, Move.Y, (PosM.Z - Z0) / FMath::Max(Dt, 1e-3f));
	WalkYaw = FMath::Atan2(Up.X, Up.Y);   // he faces up the rock, whichever way he moves
	WalkSpeed = FVector(Move.X, Move.Y, 0.f).Size();
	GroundPitch = FMath::Min(FMath::Atan(Slope), FMath::DegreesToRadians(58.f));
	GroundRoll = 0.f;
	Agl = 0.f;
	Prompt = bClimbSliding ? TEXT("Sliding back — out of wind") : TEXT("Climbing — Space to leap off");
	ClimbLogT -= Dt;
	if (ClimbLogT <= 0.f && (Script.bOn || bTelemetry))
	{
		ClimbLogT = 1.f;
		UE_LOG(LogDragon, Display, TEXT("[Climb] z=%.1f slope=%.2f speed=%.1f wind=%.0f"), PosM.Z, Slope, WalkSpeed, Needs ? Needs->GetWind01() * 100.f : 100.f);
	}
}

bool ADragonPawn::ShakeSpray(bool bForce)
{
	if (ShakeCooldown > 0.f || bSwimming || (!bGrounded && !bForce)) return false;
	const float W = Needs && Needs->IsEnabled() ? Needs->GetWet01() : Wet01;
	if (W < 0.05f && !bForce) return false;
	const float After = (float)DragonCore::Shake::After(W);
	if (Needs) Needs->Shed(After);
	Wet01 = FMath::Min(Wet01, After);
	ShakeLeft = (float)DragonCore::Shake::ShakeS;
	ShakeCooldown = (float)DragonCore::Shake::CooldownS;
	bSprawled = false;
	DragonSfx::Splash(this, (PosM + FVector(0, 0, 1.5f * DragonScale)) * M, 0.12f);
	UE_LOG(LogDragon, Display, TEXT("[Verb] shake: spray from head to tail, wet %.2f -> %.2f"), W, After);
	return true;
}

void ADragonPawn::TickShake(float Dt)
{
	ShakeCooldown = FMath::Max(0.f, ShakeCooldown - Dt);
	if (ShakeLeft <= 0.f) { ShakeRollDeg = 0.f; return; }
	ShakeLeft = FMath::Max(0.f, ShakeLeft - Dt);
	const float Dur = (float)DragonCore::Shake::ShakeS;
	const float T = Dur - ShakeLeft;
	const float Env = FMath::Sin(PI * FMath::Clamp(T / Dur, 0.f, 1.f));
	ShakeRollDeg = 13.f * Env * FMath::Sin(2.f * PI * 6.5f * T);
	// The spray travels from the head to the tail (a seal's shake), flung out to both sides.
	const float S = DragonScale;
	const float H = bGrounded ? WalkYaw : Flight.Heading;
	const FVector Fw = F::Forward(H), Ri = -F::Left(H);
	const float Along = FMath::Lerp(3.5f, -4.f, T / Dur) * S;
	for (const float Side : { -1.f, 1.f })
	{
		const FVector At = PosM + Fw * Along + Ri * (Side * 1.2f * S) + FVector(0, 0, 1.8f * S);
		const FVector Vel = Ri * (Side * (3.f + 3.f * Env)) + FVector(0, 0, 1.5f);
		WaterSpray(At, Vel, 2, 0.5f + 0.4f * Env);
	}
}

void ADragonPawn::BeginSleep(float HoldS)
{
	if (!bGrounded || bSwimming || bApproach) return;
	bSleeping = true;
	SleepLeft = HoldS;
	GroundVel = FVector::ZeroVector;
	WalkSpeed = 0.f;
	bClimbing = false;
	UE_LOG(LogDragon, Display, TEXT("[Lair] he settles to sleep at (%.0f, %.0f, %.1f)"), PosM.X, PosM.Y, PosM.Z);
}

void ADragonPawn::EndSleep()
{
	if (!bSleeping) return;
	bSleeping = false;
	UE_LOG(LogDragon, Display, TEXT("[Lair] he wakes"));
}

void ADragonPawn::TickSleep(float Dt, const FFrameInput& In)
{
	Prompt = TEXT("Asleep");
	GroundVel = FVector::ZeroVector;
	WalkSpeed = 0.f;
	Agl = 0.f;
	const bool bMove = FMath::Abs(In.WalkFwd) > 0.1f || FMath::Abs(In.WalkSide) > 0.1f || In.bUpPressed || In.bPadUpTakeoff;
	if (SleepLeft >= 0.f)
	{
		SleepLeft -= Dt;
		if (SleepLeft <= 0.f) { EndSleep(); return; }
	}
	if (bMove && !Script.bOn) EndSleep();
}

void ADragonPawn::LayDragMarks()
{
	// STORY_BIBLE Ch I beat 3: lifting off wet from the sand after a sprawl, his wingtips drag two long marks.
	if (!Needs || !Needs->IsEnabled() || bSwimming) return;
	const float W = Needs->GetWet01();
	if (W < (float)DragonCore::Evidence::MinWet || SprawlPeak < 0.3f || Needs->GetSand01() <= 0.f) return;
	DragonCore::Evidence::DragMark Mk;
	Mk.PosM = DragonBridge::ToVec3(PosM);
	Mk.YawDeg = F::HeadingToYaw(WalkYaw);
	Mk.SpanM = DragonCore::Evidence::SpanFromSprawl(15.1 * DragonScale, SprawlPeak);
	Mk.Wet01 = W;
	if (const UDragonWorldStateSubsystem* WSt = UDragonWorldStateSubsystem::Get(this)) Mk.Day = WSt->GetDay();
	if (const ADragonSky* Sky = ADragonSky::Get(this)) Mk.Hours = Sky->Hours;
	DragMarks.Add(Mk);
	if (UDragonWorldStateSubsystem* WSF = UDragonWorldStateSubsystem::Get(this)) WSF->AddFlag(TEXT("evidence.dragmarks"), 1);   // M5 (the story's Ch I beat)
	UE_LOG(LogDragon, Display, TEXT("[Evidence] wing-drag marks on the sand at (%.0f, %.0f): span %.1f m tip to tip, wet %.2f, day %lld %.1fh (%d kept for the Tithe)"),
		PosM.X, PosM.Y, Mk.SpanM, W, (long long)Mk.Day, Mk.Hours, (int32)DragMarks.All().size());
}
