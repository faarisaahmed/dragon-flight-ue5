#include "DragonPersonSkeletal.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "Core/DragonHuntCore.h"
#include "AnimationRuntime.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/EngineTypes.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "HAL/PlatformTime.h"
#include "Misc/ScopeExit.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "DragonPersonAnim.h"

// The skeletal people's game-thread half (IMPL_People2 §5; DragonPersonSkeletal.h). The proxy in
// DragonPersonAnimInstance.cpp does the pose; this decides what the pose is made of.
//
// Clocks. Clip content runs on the HUNT clock (In.Time): frozen AutoShots hold every person exactly,
// and a staged knock-down shows the moment its record says. Blends, springs and dead-blend transitions
// run on REAL time (the world's delta), so a frozen shot still settles out of a transition.

namespace
{
	constexpr float M = 100.f;   // cm per m
	constexpr float GetUpS = (float)DragonCore::Hunt::GetUpS;
	constexpr float WindUpS = 0.8f;             // the fleyg wind-up (IMPL_M2 C4)
	constexpr float MoveMinMps = 0.12f;
	constexpr float TurnClipMinDeg = 55.f;      // standing turn debt that plays a turn clip
	constexpr float NearFullM = 40.f, NearIkM = 120.f;   // significance distances (tier A)

	const FName NIdle(TEXT("idle")), NWalk(TEXT("walk")), NAlert(TEXT("alert")), NLookScan(TEXT("look_scan")),
		NGuard(TEXT("guard")), NNetThrow(TEXT("net_throw")), NNetCast(TEXT("net_cast")), NHorn(TEXT("horn_blow")),
		NPoint(TEXT("point_shout")), NPointAim(TEXT("point_aim")), NRopeHaul(TEXT("rope_haul")), NCowerIn(TEXT("cower_in")),
		NCower(TEXT("cower")), NWork(TEXT("work_coil")), NTend(TEXT("kneel_tend")), NKneelDown(TEXT("kneel_down")),
		NSit(TEXT("sit")), NEat(TEXT("eat")), NHeave(TEXT("heave")), NSleep(TEXT("sleep")), NCarry(TEXT("carry")),
		NCreep(TEXT("creep")), NIdleWait(TEXT("idle_wait")), NIdleB(TEXT("idle_b")), NRelease(TEXT("Release")),
		NPointHold(TEXT("PointHold")), NTorchProp(TEXT("torch")), NTorchMesh(TEXT("prop_torch"));

	bool IsLoop(FName C) { const FPeopleClip* X = FDragonPeopleLibrary::Get().Clip(C); return X && X->bLoop; }
	float Len(FName C) { const FPeopleClip* X = FDragonPeopleLibrary::Get().Clip(C); return X ? X->Seconds : 1.f; }

	/** Bodies' joints for GetJointM (EPersonJoint order). */
	const TCHAR* const JointBones[(int32)EPersonJoint::Count] =
	{
		TEXT("Root"), TEXT("pelvis"), TEXT("spine_03"), TEXT("head"), TEXT("upperarm_l"), TEXT("upperarm_r"),
		TEXT("thigh_l"), TEXT("thigh_r"), TEXT("lowerarm_l"), TEXT("lowerarm_r"), TEXT("hand_l"), TEXT("hand_r"),
	};

	double GApplyMs = 0.0;
	int32 GApplyCalls = 0;

	/** M2's rigid joint table (DragonPerson.cpp JointDefs, parent-relative metres for the kit's 1.78 m man):
	 *  GetJointM answers the gameplay joints from it so the hunt plays exactly as M2 whatever is rendered. */
	struct FRigidJointDef { EPersonJoint Parent; FVector LocM; };
	const FRigidJointDef RigidJoints[(int32)EPersonJoint::Count] =
	{
		{ EPersonJoint::Root,      FVector(0.f, 0.f, 0.f) },
		{ EPersonJoint::Root,      FVector(0.f, 0.f, 0.95f) },
		{ EPersonJoint::Pelvis,    FVector(0.f, 0.f, 0.35f) },
		{ EPersonJoint::Chest,     FVector(0.f, 0.f, 0.32f) },
		{ EPersonJoint::Chest,     FVector(0.f, -0.22f, 0.15f) },
		{ EPersonJoint::Chest,     FVector(0.f, 0.22f, 0.15f) },
		{ EPersonJoint::Root,      FVector(0.f, -0.10f, 0.92f) },
		{ EPersonJoint::Root,      FVector(0.f, 0.10f, 0.92f) },
		{ EPersonJoint::ShoulderL, FVector(0.f, 0.f, -0.30f) },
		{ EPersonJoint::ShoulderR, FVector(0.f, 0.f, -0.30f) },
		{ EPersonJoint::ElbowL,    FVector(0.f, 0.f, -0.32f) },
		{ EPersonJoint::ElbowR,    FVector(0.f, 0.f, -0.32f) },
	};
	constexpr float RigidKitHeightM = 1.78f;
	FQuat QRx(float A) { return FQuat(FVector::XAxisVector, A); }
	FQuat QRy(float A) { return FQuat(FVector::YAxisVector, A); }
	FQuat QRz(float A) { return FQuat(FVector::ZAxisVector, A); }
	/** A rigid joint's local rotation from the pose (FDragonRigidBody::ApplyPose, the same signs). */
	FQuat RigidLocalRot(const FDragonPersonPose& P, EPersonJoint J)
	{
		switch (J)
		{
		case EPersonJoint::Root: return QRy(P.RootPitch) * QRx(-P.RootRoll);
		case EPersonJoint::Pelvis: return QRz(P.PelvisYaw) * QRy(P.ChestPitch);
		case EPersonJoint::Chest: return QRz(P.ChestYaw);
		case EPersonJoint::Head: return QRz(P.HeadYaw) * QRy(P.HeadPitch) * QRx(-P.HeadRoll);
		case EPersonJoint::ShoulderL: return QRy(-P.ArmPitch[0]) * QRx(-P.ArmRoll[0]);
		case EPersonJoint::ShoulderR: return QRy(-P.ArmPitch[1]) * QRx(P.ArmRoll[1]);
		case EPersonJoint::ElbowL: return QRy(-P.ElbowBend[0]);
		case EPersonJoint::ElbowR: return QRy(-P.ElbowBend[1]);
		case EPersonJoint::HipL: return QRy(-P.LegPitch[0]);
		case EPersonJoint::HipR: return QRy(-P.LegPitch[1]);
		default: return FQuat::Identity;
		}
	}

	/** At most one fidget within 6 m at a time (anims.json fidget_pool rule), across every person. */
	struct FFidgetLog { FVector PosCm; double Until; };
	TArray<FFidgetLog> GFidgets;
	bool FidgetFree(const FVector& At, double Now)
	{
		GFidgets.RemoveAll([Now](const FFidgetLog& F) { return F.Until < Now; });
		for (const FFidgetLog& F : GFidgets) if (FVector::DistSquared2D(F.PosCm, At) < 600.f * 600.f) return false;
		return true;
	}

	/** The ground (m) under a world point: the hunt's heightfield (cheap, thread-free), else a trace. */
	bool GroundAt(const UWorld* W, const UDragonHuntSubsystem* Hunt, double Xm, double Ym, double NearZm, double& OutZm)
	{
		if (Hunt) { OutZm = Hunt->GetTerrain().HeightAt(Xm, Ym); return true; }
		if (!W) return false;
		FHitResult Hit;
		FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonPersonFoot), false);
		const FVector A(Xm * M, Ym * M, (NearZm + 1.0) * M), Bv(Xm * M, Ym * M, (NearZm - 1.5) * M);
		if (W->LineTraceSingleByChannel(Hit, A, Bv, ECC_WorldStatic, Q)) { OutZm = Hit.ImpactPoint.Z / M; return true; }
		return false;
	}
}

// =================================================================================================

TUniquePtr<IDragonPersonBody> MakeDragonSkeletalBody(FName BodyId)
{
	return MakeUnique<FDragonSkeletalBody>(BodyId);
}

double FDragonSkeletalBody::ConsumeFrameMs(int32* OutCalls)
{
	const double Ms = GApplyMs;
	if (OutCalls) *OutCalls = GApplyCalls;
	GApplyMs = 0.0;
	GApplyCalls = 0;
	return Ms;
}

bool FDragonSkeletalBody::CanUse(FName BodyId)
{
	FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	return !BodyId.IsNone() && L.Load() && L.BodyMesh(BodyId) != nullptr;
}

float FDragonSkeletalBody::SeedF(uint32 Salt) const
{
	DragonPeopleLogic::FRng R(Kit.Seed * 747796405u + Salt * 2891336453u);
	return R.U();
}

FName FDragonSkeletalBody::RoleClip(const TCHAR* Key, const TCHAR* Fallback) const
{
	const FName* C = B ? B->RoleSet.Find(FName(Key)) : nullptr;
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	if (C && L.Sequence(L.ClipIdx(*C))) return *C;
	return FName(Fallback);
}

float FDragonSkeletalBody::LoopTime(FName InClip, double HuntTime) const
{
	// A random start per person and per entry (anims.json integration.idle_start): a camp never sways together.
	const float L = FMath::Max(0.05f, Len(InClip));
	const double Off = (SeedF(31 + Entries) + 0.37 * Entries) * L;
	return (float)FMath::Fmod(HuntTime + Off, (double)L);
}

void FDragonSkeletalBody::EnsureComponents(ADragonPerson& O)
{
	// A pooled actor keeps its skeletal components across body swaps (a new FDragonSkeletalBody adopts them:
	// BodyProps holds the left prop, the right prop and the cord, in that order).
	if (!Mesh.IsValid() && O.BodyMesh) Mesh = O.BodyMesh.Get();
	if (O.BodyProps.Num() >= 3)
	{
		if (!PropComp[0].IsValid()) PropComp[0] = O.BodyProps[0].Get();
		if (!PropComp[1].IsValid()) PropComp[1] = O.BodyProps[1].Get();
		if (!CordComp.IsValid()) CordComp = O.BodyProps[2].Get();
	}
	USkeletalMeshComponent* SK = Mesh.Get();
	if (!SK)
	{
		SK = NewObject<USkeletalMeshComponent>(&O, TEXT("P_Body"), RF_Transient);
		SK->SetMobility(EComponentMobility::Movable);
		// No collision, no physics, ever (C9; STORY_BIBLE §2.1: no ragdoll). No decals on a man.
		SK->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		SK->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
		SK->SetGenerateOverlapEvents(false);
		SK->SetCanEverAffectNavigation(false);
		SK->SetReceivesDecals(false);
		SK->KinematicBonesUpdateType = EKinematicBonesUpdateToPhysics::SkipAllBones;
		SK->bSkipKinematicUpdateWhenInterpolating = true;
		SK->bComponentUseFixedSkelBounds = true;
		// Off screen: no pose (gameplay never reads the skinned pose: GetJointM answers M2's rigid joints).
		SK->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		// URO: LOD1 evaluates every other frame, LOD2 every third, interpolated (tier B, far tier A).
		SK->bEnableUpdateRateOptimizations = true;
		SK->OnAnimUpdateRateParamsCreated.BindLambda([](FAnimUpdateRateParameters* P)
		{
			if (!P) return;
			P->bShouldUseLodMap = true;
			P->bInterpolateSkippedFrames = true;
			P->LODToFrameSkipMap.Add(1, 1);
			P->LODToFrameSkipMap.Add(2, 2);
			P->MaxEvalRateForInterpolation = 4;
		});
		SK->SetupAttachment(O.RootScene);
		SK->RegisterComponent();
		O.BodyMesh = SK;
		Mesh = SK;
	}
	for (int32 h = 0; h < 2; ++h)
		if (!PropComp[h].IsValid())
		{
			UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(&O, h ? TEXT("P_BodyPropR") : TEXT("P_BodyPropL"), RF_Transient);
			C->SetMobility(EComponentMobility::Movable);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
			C->SetGenerateOverlapEvents(false);
			C->SetCanEverAffectNavigation(false);
			C->SetReceivesDecals(false);
			C->SetupAttachment(SK);
			C->RegisterComponent();
			C->SetVisibility(false);
			O.BodyProps.Add(C);
			PropComp[h] = C;
		}
	if (!CordComp.IsValid())
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(&O, TEXT("P_BodyCord"), RF_Transient);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetCastShadow(false);
		C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder")));
		C->SetupAttachment(SK);
		C->RegisterComponent();
		C->SetVisibility(false);
		O.BodyProps.Add(C);
		CordComp = C;
	}
}

void FDragonSkeletalBody::Build(ADragonPerson& InOwner, const FDragonPersonKit& InKit)
{
	FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	Owner = &InOwner;
	Kit = InKit;
	B = L.Body(BodyId);
	USkeletalMesh* Asset = L.BodyMesh(BodyId);
	if (!B || !Asset) return;
	EnsureComponents(InOwner);
	USkeletalMeshComponent* SK = Mesh.Get();
	if (!SK) return;
	if (SK->GetSkeletalMeshAsset() != Asset)
	{
		// A pooled actor rebound to another body: the slot layouts differ (smokeman/watch: outfit at 4-5;
		// lagleader: beard at 4, outfit at 5-6), and SetSkeletalMeshAsset keeps the component's overrides,
		// so the old body's tinted outfit MIDs would land on the new body's beard card. Start clean.
		SK->EmptyOverrideMaterials();
		Tints.Reset();
		SK->SetSkeletalMeshAsset(Asset);
	}
	if (SK->GetAnimClass() != UDragonPersonAnimInstance::StaticClass()) SK->SetAnimInstanceClass(UDragonPersonAnimInstance::StaticClass());
	SK->SetVisibility(true);

	// The mesh's forward (the solved Blender -Y) onto the actor's +X; height: the kit's man against the
	// body's own, within +-4 % (each body is modelled to its character's height already).
	const FVector Fwd = L.FwdCS();
	MeshYawDeg = -FMath::RadiansToDegrees(FMath::Atan2(Fwd.Y, Fwd.X));
	Scale = FMath::Clamp(Kit.Height / FMath::Max(0.5f, B->HeightM), 0.96f, 1.04f);
	SK->SetRelativeTransform(FTransform(FRotator(0.f, MeshYawDeg, 0.f), FVector::ZeroVector, FVector(Scale)));
	// the Root bone (an FBX import can put an extra node above it: look it up, never assume index 0)
	RootBoneIndex = FMath::Max(0, Asset->GetRefSkeleton().FindBoneIndex(FName(TEXT("Root"))));
	RefRootCS = FAnimationRuntime::GetComponentSpaceTransformRefPose(Asset->GetRefSkeleton(), RootBoneIndex);
	ApplyTint();

	// a fresh person: no carry, no transition, his own random idle start
	Mode = EMode::None;
	Clip = NAME_None;
	bClipFidget = bClipStagger = false;
	bHavePose = false;
	BoundsScale = 1.f;
	SK->SetBoundsScale(1.f);
	Carry = FTransform::Identity;
	bFresh = true;
	LastHuntTime = -1.0;
	Entries = (int32)(SeedF(5) * 7.f);
	NextFidgetS = 8.f + 12.f * SeedF(9);
	S = SeedF(3) * 2.0;
	Gait = 0;
	PrevGait = -1;
	SpeedSm = PrevSpeed = 0.f;
	KnockSeg = -1;
	bTorch = false;
	PropShown[0] = PropShown[1] = NAME_None;
	for (TWeakObjectPtr<UStaticMeshComponent>& P : PropComp) if (P.IsValid()) P->SetVisibility(false);
	if (CordComp.IsValid()) CordComp->SetVisibility(false);
	SetTier(Tier);
	// the new mesh where the actor is (the actor's own move is written _Direct: no transform update)
	if (InOwner.RootScene) InOwner.RootScene->UpdateComponentToWorld();
}

void FDragonSkeletalBody::ApplyTint()
{
	// Dye lots and wear differ man to man (the bodies share one atlas recipe per character): the outfit
	// slots get a per-person Tint (the builder's M_PersonOutfit, IMPL_People2 §4.3), +-6 % value, a touch of hue.
	USkeletalMeshComponent* SK = Mesh.Get();
	if (!SK) return;
	const float V = 0.94f + 0.12f * SeedF(41);
	const float Warm = (SeedF(43) - 0.5f) * 0.04f;
	const FLinearColor T(V * (1.f + Warm), V, V * (1.f - Warm), 1.f);
	const TArray<FName> Slots = SK->GetMaterialSlotNames();
	Tints.SetNum(Slots.Num());
	for (int32 i = 0; i < Slots.Num(); ++i)
	{
		if (!Slots[i].ToString().Contains(TEXT("outfit"))) continue;
		UMaterialInstanceDynamic* MID = Tints[i].Get();
		if (!MID || MID->Parent != SK->GetSkeletalMeshAsset()->GetMaterials()[i].MaterialInterface)
		{
			SK->SetMaterial(i, nullptr);   // back to the asset's slot material before making the instance
			MID = SK->CreateDynamicMaterialInstance(i);
			Tints[i] = MID;
		}
		if (MID) MID->SetVectorParameterValue(TEXT("Tint"), T);
	}
}

void FDragonSkeletalBody::SetTier(int32 InTier)
{
	Tier = InTier;
	if (USkeletalMeshComponent* SK = Mesh.Get())
	{
		// Tier A casts shadows (a man reads by his shadow from the air); tier B (200-800 m) does not.
		SK->SetCastShadow(Tier == 0);
		for (TWeakObjectPtr<UStaticMeshComponent>& P : PropComp) if (P.IsValid()) P->SetCastShadow(Tier == 0);
	}
}

void FDragonSkeletalBody::SetVisible(bool bVisible)
{
	if (ADragonPerson* O = Owner.Get()) O->SetActorHiddenInGame(!bVisible);
}

bool FDragonSkeletalBody::RigidJointM(EPersonJoint Joint, FVector& OutM) const
{
	const ADragonPerson* O = Owner.Get();
	if (!O || !O->RootScene || !bHavePose) return false;
	// The actor's transform from its relative (always current: the actor writes it _Direct), then M2's
	// rigid chain: Root (offset, pitch/roll, the kit height's scale) -> ... -> the joint.
	FTransform W(O->RootScene->GetRelativeRotation(), O->RootScene->GetRelativeLocation());
	int32 Chain[8];
	int32 N = 0;
	for (int32 J = (int32)Joint; N < 8; J = (int32)RigidJoints[J].Parent)
	{
		Chain[N++] = J;
		if (J == (int32)EPersonJoint::Root) break;
	}
	for (int32 k = N - 1; k >= 0; --k)
	{
		const EPersonJoint J = (EPersonJoint)Chain[k];
		const FVector Loc = J == EPersonJoint::Root ? LastPose.RootOffsetM * M : RigidJoints[(int32)J].LocM * M;
		FTransform Local(RigidLocalRot(LastPose, J), Loc, J == EPersonJoint::Root ? FVector(Kit.Height / RigidKitHeightM) : FVector::OneVector);
		W = Local * W;
	}
	OutM = W.GetLocation() / M;
	return true;
}

bool FDragonSkeletalBody::GetJointM(EPersonJoint Joint, FVector& OutM) const
{
	const USkeletalMeshComponent* SK = Mesh.Get();
	const int32 J = (int32)Joint;
	if (!SK || J < 0 || J >= (int32)EPersonJoint::Count) return false;
	// Gameplay reads the hands (where a net leaves: DragonHuntEncounter, the wind-up threat; the torch
	// light) and they must not depend on rendering: a skinned bone is stale or the ref pose off screen
	// (OnlyTickPoseWhenRendered) and under -nullrhi, which would move the release and change the hunt
	// autoplay. So the hands, and every joint when the pose is not fresh, are M2's rigid joints computed
	// from the procedural pose (identical numbers to the rigid body). Only the head and the trunk answer
	// from the skinned pose, and only while it is being drawn (the mark over the head is UI).
	const bool bHand = Joint == EPersonJoint::HandL || Joint == EPersonJoint::HandR;
	if (bHand || !SK->WasRecentlyRendered(0.2f) || bFresh) return RigidJointM(Joint, OutM);
	const int32 Bi = SK->GetBoneIndex(FName(JointBones[J]));
	if (Bi == INDEX_NONE) return false;
	OutM = SK->GetBoneLocation(FName(JointBones[J])) / M;
	return true;
}

void FDragonSkeletalBody::SetProp(EPersonSlot Slot, FName MeshName)
{
	// The bodies wear their kit (caps, hoods, horns at the hip, drogues); of the rigid kit's hand props only
	// the night torch matters here: the actor swaps it into the left hand while the record carries one.
	if (Slot == EPersonSlot::PropL) bTorch = MeshName == NTorchMesh;
}

// =================================================================================================
// the director
// =================================================================================================

void FDragonSkeletalBody::EnterMode(EMode Mdl, FName InClip, float BlendS)
{
	const bool bSame = Mdl == Mode && InClip == Clip;
	if (bSame) return;
	// a finished one-shot or turn hands its root's end delta on (cower_in's step back, kneel_down)
	if ((Mode == EMode::OneShot || Mode == EMode::Turn) && !Clip.IsNone() && ClipT >= Len(Clip) - 0.05f)
		if (const FPeopleClip* C = FDragonPeopleLibrary::Get().Clip(Clip)) if (C->Root == EPeopleRoot::Baked) Carry = C->EndRootDeltaCS * Carry;
	// An act faces its target (a thrower turns to the dragon at once, a pointer points where the record
	// looks): entering one from standing, walking or a turn drops the held-back turn debt (its rotation;
	// the dead blend below hides the snap). A chained act (cower_in -> cower, kneel_down -> kneel_tend)
	// keeps it: its own end delta is part of the carry.
	const bool bWasAct = IsActMode(Mode) && !bClipFidget;
	const FString ClipStr = InClip.ToString();
	const bool bFidget = Mdl == EMode::OneShot && ClipStr.StartsWith(TEXT("fidget"));
	const bool bStagger = Mdl == EMode::OneShot && ClipStr.StartsWith(TEXT("stagger"));
	if (IsActMode(Mdl) && !bFidget && (!bWasAct || bStagger)) Carry.SetRotation(FQuat::Identity);
	Mode = Mdl;
	Clip = InClip;
	bClipFidget = bFidget;
	bClipStagger = bStagger;
	ClipT = 0.f;
	ModeT = 0.f;
	++Entries;
	if (!bFresh)
	{
		++TransitionId;
		TransitionS = BlendS;
	}
}

void FDragonSkeletalBody::AddSample(FName InClip, float T, float W, bool bKeepRoot, const FTransform& InCarry)
{
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const int32 I = L.ClipIdx(InClip);
	if (I == INDEX_NONE || !L.Sequence(I) || W <= 1e-4f || F.NumSamples >= FDragonPersonAnimFrame::MaxSamples) return;
	const FPeopleClip& C = L.ClipAt(I);
	FDragonPoseSample& Sm = F.Samples[F.NumSamples++];
	Sm.Clip = I;
	Sm.bLoop = C.bLoop;
	Sm.Time = C.bLoop ? FMath::Fmod(FMath::Max(0.f, T), FMath::Max(0.01f, C.Seconds)) : FMath::Clamp(T, 0.f, C.Seconds);
	Sm.Weight = W;
	Sm.Root = (bKeepRoot && C.Root == EPeopleRoot::Baked) ? EDragonRootMode::Keep : EDragonRootMode::Strip;
	Sm.Carry = InCarry;
	for (int32 s = 0; s < 2; ++s) F.Contact[s] += W * DragonPeopleLogic::Contact(C, s, Sm.Time);
}

void FDragonSkeletalBody::ApplyPose(const FDragonPersonPose& Pose, const FPersonAnimInput& In)
{
	ADragonPerson* O = Owner.Get();
	USkeletalMeshComponent* SK = Mesh.Get();
	if (!O || !SK || !B) return;
	const double TStart = FPlatformTime::Seconds();
	ON_SCOPE_EXIT { GApplyMs += (FPlatformTime::Seconds() - TStart) * 1000.0; ++GApplyCalls; };
	// One transform pass first (as FDragonRigidBody::ApplyPose): the actor writes RootScene's relative
	// _Direct (UpdateFromRecord), which refreshes no ComponentToWorld, and MoveComponent on the mesh would
	// return early on a zero delta. Without this the mesh and props stay at the bind spot and every world
	// read below (GetActorLocation, GetActorQuat, the bones) is stale.
	if (USceneComponent* Root = O->RootScene)
		if (!Root->GetComponentLocation().Equals(Root->GetRelativeLocation(), 0.01)
			|| !Root->GetComponentRotation().Equals(Root->GetRelativeRotation(), 0.01f))
			Root->UpdateComponentToWorld();
	LastPose = Pose;
	bHavePose = true;
	UDragonPersonAnimInstance* AI = Cast<UDragonPersonAnimInstance>(SK->GetAnimInstance());
	if (!AI) return;
	const UWorld* W = O->GetWorld();
	const float RealDt = bFresh ? 0.f : FMath::Clamp(W ? W->GetDeltaSeconds() : 0.f, 0.f, 0.1f);
	const float HuntDt = (bFresh || LastHuntTime < 0.0) ? 0.f : FMath::Clamp((float)(In.Time - LastHuntTime), 0.f, 0.1f);
	LastHuntTime = In.Time;

	// significance: how much of the control stack this man is worth (§7)
	{
		float DistM = 1e6f;
		if (const APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(O, 0))
			DistM = (float)FVector::Dist(Cam->GetCameraLocation(), O->GetActorLocation()) / M;
		const bool bSeen = SK->WasRecentlyRendered(0.25f) || bFresh;
		Significance = (Tier > 0 || !bSeen || DistM > NearIkM) ? 2 : DistM > NearFullM ? 1 : 0;
	}

	F = FDragonPersonAnimFrame();
	F.DeltaS = RealDt;
	F.bReset = bFresh;
	AbsorbActorTurn(HuntDt > 0.f);
	Decide(Pose, In, HuntDt, RealDt);
	// Never the reference pose: a state whose clips were not imported (a gait point, a knock segment, a
	// turn: AddSample drops a missing clip) stands in the idle instead of an A-pose.
	if (F.NumSamples == 0)
	{
		AddSample(NIdle, LoopTime(NIdle, In.Time), 1.f, false, Carry);
		F.bFootIK = Significance < 2 && Mode != EMode::Down;
		F.bFootLock = false;
	}
	BuildAim(In, RealDt);
	// normalise the contacts by the total weight
	float WSum = 0.f;
	for (int32 i = 0; i < F.NumSamples; ++i) WSum += F.Samples[i].Weight;
	if (WSum > 1e-4f) { F.Contact[0] /= WSum; F.Contact[1] /= WSum; }
	F.TransitionId = TransitionId;
	F.TransitionS = TransitionS;
	F.LeanFwdRad = Significance == 0 ? LeanFwd : 0.f;
	F.LeanSideRad = Significance == 0 ? LeanSide : 0.f;
	if (Significance < 2 && Mode != EMode::Down) Ground();
	Look(In, RealDt);
	Props(Pose, In);
	AI->SetFrame(F);
	// The first frame after a bind: the mesh ticked before this recipe existed (the hunt updates the
	// actors after the components' own tick), so evaluate it now instead of showing one ref-pose frame.
	if (bFresh)
	{
		SK->TickAnimation(0.f, false);
		SK->RefreshBoneTransforms();
	}
	// Down, the body reaches ~1.7 m from the root plus the fall's travel: no physics asset, so the bounds
	// are the standing mesh's offset by the root; scaled up so a lying man is not frustum- or
	// shadow-culled at the screen edge (which would also stop his pose ticking and freeze his breath).
	{
		const float WantBounds = Mode == EMode::Down ? 2.f : 1.f;
		if (WantBounds != BoundsScale) { BoundsScale = WantBounds; SK->SetBoundsScale(WantBounds); }
	}

	// lying on a slope: the whole body turns onto the ground (the clips lie on a flat floor)
	{
		FRotator Rel(0.f, MeshYawDeg, 0.f);
		FQuat Tilt = FQuat::Identity;
		if (Mode == EMode::Down)
		{
			const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(O);
			const FVector P = O->GetActorLocation() / M;
			double H0 = 0, Hx = 0, Hy = 0;
			if (GroundAt(W, Hunt, P.X, P.Y, P.Z, H0) && GroundAt(W, Hunt, P.X + 0.5, P.Y, P.Z, Hx) && GroundAt(W, Hunt, P.X, P.Y + 0.5, P.Z, Hy))
			{
				const FVector N = FVector(-(Hx - H0) / 0.5, -(Hy - H0) / 0.5, 1.0).GetSafeNormal();
				Tilt = FQuat::FindBetweenNormals(FVector::UpVector, O->GetActorQuat().Inverse().RotateVector(N));
			}
		}
		SK->SetRelativeRotation(Tilt * Rel.Quaternion());
	}
	bFresh = false;
}

void FDragonSkeletalBody::AbsorbActorTurn(bool bLive)
{
	// Standing still, the actor's own fast turn toward the record's yaw is held back (Carry): the debt is
	// paid by a turn clip or a slow shuffle (Decide), not by a man pivoting on his heels.
	// Yaw only (the actor's turn times the mesh yaw): the down tilt onto a slope is not a turn, else the
	// frame he is up its removal would be absorbed and the standing man would lean by the slope.
	const FQuat Now = UprightMeshQuat();
	// Only a man standing about (an act faces its target: a thrower turns to the dragon at once), only
	// while the hunt runs (a frozen AutoShot stages people where they must face), never a snap (staging).
	const bool bFidget = Mode == EMode::OneShot && bClipFidget;
	// (Down too: the frame he is up, the actor swings from the fall's facing to the record's; BuildDown
	// ignores the carry until then, so the knock's own snap toward the blast is never held back.)
	if (!bFresh && bLive && (Mode == EMode::Idle || Mode == EMode::Turn || Mode == EMode::Down || Mode == EMode::None || bFidget)
		&& FMath::RadiansToDegrees((Now.Inverse() * LastMeshWorldRot).GetAngle()) < 100.f)
	{
		// keep the root's world rotation: Carry' = Carry * (Now^-1 * Last) about the mesh origin
		const FQuat H = Now.Inverse() * LastMeshWorldRot;
		Carry = Carry * FTransform(H);
	}
	LastMeshWorldRot = Now;
}

FQuat FDragonSkeletalBody::UprightMeshQuat() const
{
	const ADragonPerson* O = Owner.Get();
	const FQuat Actor = O && O->RootScene ? O->RootScene->GetRelativeRotation().Quaternion() : FQuat::Identity;
	return Actor * FRotator(0.f, MeshYawDeg, 0.f).Quaternion();
}

void FDragonSkeletalBody::DecayCarry(float Dt, float MetresPerS, float DegPerS)
{
	if (Dt <= 0.f) return;
	FVector T = Carry.GetLocation();
	const float Step = MetresPerS * M * Dt;
	T = T.Size() <= Step ? FVector::ZeroVector : T - T.GetSafeNormal() * Step;
	FQuat Q = Carry.GetRotation();
	const float Ang = Q.GetAngle();
	const float RStep = FMath::DegreesToRadians(DegPerS) * Dt;
	Q = Ang <= RStep ? FQuat::Identity : FQuat::Slerp(Q, FQuat::Identity, RStep / Ang);
	Carry = FTransform(Q, T);
}

void FDragonSkeletalBody::Decide(const FDragonPersonPose& Pose, const FPersonAnimInput& In, float HuntDt, float RealDt)
{
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const bool bDown = In.KnockLeft > 0.f || In.GetUpLeft > 0.f;
	const float V = In.bMoving ? FMath::Max(In.Speed, 0.f) : 0.f;
	ModeT += HuntDt;

	// --- knocked down / sprawled / getting up: the sequence on the knock clock ----------------------------
	if (bDown)
	{
		BuildDown(In);
		return;
	}
	if (Mode == EMode::Down)
	{
		// up: the get-up's end delta is the carry now; it bleeds off while he stands and walks
		Mode = EMode::None;
		KnockSeg = -1;
	}

	// --- stagger: a one-shot reel, then whatever follows ---------------------------------------------------
	if (In.StaggerLeft > 0.f)
	{
		if (!(Mode == EMode::OneShot && bClipStagger))
		{
			const TArray<FName>* Opts = L.StateClips(FName(TEXT("stagger")));
			const FName C = Opts && Opts->Num() ? (*Opts)[FMath::Min(Opts->Num() - 1, (int32)(SeedF(70 + Entries) * Opts->Num() * 0.999f))] : NAME_None;
			EnterMode(EMode::OneShot, C, 0.15f);
		}
		ClipT += HuntDt;
		AddSample(Clip, FMath::Min(ClipT, Len(Clip)), 1.f, true, Carry);
		F.bFootIK = Significance < 2;
		F.bFootLock = Significance == 0;
		return;
	}

	// --- acts with their own clips ----------------------------------------------------------------------
	FName Act = NAME_None;
	float ActT = -1.f;          // >= 0: the clip time the act dictates
	bool bActLoop = false;
	const FPeopleClip* NT = L.Clip(NNetThrow);
	const FPeopleClip* NC = L.Clip(NNetCast);
	switch (In.Act)
	{
	case EHuntAct::WindUp:
		// the whirl times out so the clip's Release lands on the gameplay's release (WindUpS after the start)
		if (NT) { Act = NNetThrow; ActT = FMath::Max(0.f, NT->EventT(NRelease, 1.1f) - WindUpS + In.WindUp); }
		break;
	case EHuntAct::Throw:
		if (NT) { Act = NNetThrow; ActT = NT->EventT(NRelease, 1.1f) + FMath::Max(0.f, In.ThrowT); }
		break;
	case EHuntAct::Cast:
		if (NC) { Act = NNetCast; ActT = NC->EventT(NRelease, 1.9f) + FMath::Max(0.f, In.ThrowT); CastPreRollS = 0.f; }
		break;
	case EHuntAct::HornBlow:
		Act = NHorn;
		break;
	case EHuntAct::Point:
		Act = NPoint;
		break;
	case EHuntAct::Brace:
		Act = NRopeHaul; bActLoop = true;
		break;
	case EHuntAct::CartHaul:
		if (!In.bMoving) { Act = NRopeHaul; bActLoop = true; }
		break;
	case EHuntAct::Cower:
		Act = (Mode == EMode::OneShot && Clip == NCowerIn && ClipT >= Len(NCowerIn)) || (Mode == EMode::Loop && Clip == NCower) ? NCower : NCowerIn;
		bActLoop = Act == NCower;
		break;
	case EHuntAct::Work: if (!In.bMoving) { Act = NWork; bActLoop = true; } break;
	case EHuntAct::Tend:
		if (!In.bMoving)
		{
			Act = (Mode == EMode::OneShot && Clip == NKneelDown && ClipT >= Len(NKneelDown)) || (Mode == EMode::Loop && Clip == NTend) ? NTend : NKneelDown;
			bActLoop = Act == NTend;
		}
		break;
	case EHuntAct::Sit: if (In.bSitting) { Act = NSit; bActLoop = true; } break;
	case EHuntAct::Eat: if (In.bSitting) { Act = NEat; bActLoop = true; } break;
	case EHuntAct::Stoop: if (!In.bMoving) { Act = NHeave; bActLoop = true; } break;
	case EHuntAct::Sleep: Act = NSleep; bActLoop = true; break;
	default: break;
	}
	// a throw-netter closing in under cover with the dragon near: the cast's lead-in, held at the swing
	if (Act.IsNone() && NC && In.Role == EHuntRole::ThrowNetter && In.Duty == (uint8)EHuntDuty::Approach && In.DragonDistM < 18.f && !In.bMoving)
	{
		CastPreRollS += HuntDt;
		Act = NNetCast;
		ActT = FMath::Min(CastPreRollS, NC->EventT(NRelease, 1.9f) - 0.35f);
	}
	else if (In.Act != EHuntAct::Cast) CastPreRollS = 0.f;

	if (!Act.IsNone() && L.Sequence(L.ClipIdx(Act)))
	{
		const EMode Want = bActLoop ? EMode::Loop : EMode::OneShot;
		if (Mode != Want || Clip != Act) EnterMode(Want, Act, Act == NNetThrow || Act == NNetCast ? 0.18f : 0.3f);
		if (bActLoop) ClipT = LoopTime(Clip, In.Time);
		else if (ActT >= 0.f) ClipT = ActT;
		else if (Act == NHorn)
		{
			// blowing while HornT runs (held before the lowering); then the lowering plays out
			ClipT += HuntDt;
			if (In.HornT > 0.f) ClipT = FMath::Min(ClipT, Len(NHorn) - 1.6f);
		}
		else if (Act == NPoint)
		{
			const FPeopleClip* PC = L.Clip(NPoint);
			ClipT = FMath::Min(ClipT + HuntDt, PC ? PC->EventT(NPointHold, 0.8f) : 0.8f);
		}
		else ClipT += HuntDt;
		AddSample(Clip, ClipT, 1.f, !bActLoop, Carry);
		F.bFootIK = Significance < 2;
		F.bFootLock = Significance == 0 && Act != NSleep;
		return;
	}

	// --- a one-shot plays out when the record simply goes back to standing ------------------------------
	if (Mode == EMode::OneShot && !In.bMoving && ClipT < Len(Clip) - 0.05f)
	{
		ClipT += HuntDt;
		AddSample(Clip, ClipT, 1.f, true, Carry);
		F.bFootIK = Significance < 2;
		F.bFootLock = Significance == 0;
		return;
	}
	// a one-shot or turn that has ended: its root's end delta joins the carry (chained clips meet)
	if ((Mode == EMode::OneShot || Mode == EMode::Turn) && ClipT >= Len(Clip) - 0.05f)
	{
		if (const FPeopleClip* C = L.Clip(Clip)) if (C->Root == EPeopleRoot::Baked) Carry = C->EndRootDeltaCS * Carry;
		Mode = EMode::None;
	}

	// --- locomotion -----------------------------------------------------------------------------------
	if (V > MoveMinMps || (Mode == EMode::Loco && StoppingS >= 0.f && StoppingS < 0.35f))
	{
		BuildLoco(In, HuntDt, RealDt);
		return;
	}
	StoppingS = -1.f;

	// --- standing: idle, alert, scanning; turns and fidgets -----------------------------------------------
	FName Stand;
	if (In.State == EHuntState::Alert || In.Act == EHuntAct::Guard) Stand = RoleClip(TEXT("alert"), TEXT("guard"));
	else if (In.State == EHuntState::Suspicious || In.State == EHuntState::Search || In.State == EHuntState::Investigate) Stand = NLookScan;
	else if (In.Act == EHuntAct::Chat) Stand = SeedF(60) < 0.5f ? NIdleWait : NIdleB;
	else Stand = RoleClip(TEXT("idle"), TEXT("idle"));
	if (!L.Sequence(L.ClipIdx(Stand))) Stand = NIdle;

	// the turn debt (AbsorbActorTurn): a turn clip when it is big, a slow settle when small
	const float DebtDeg = FMath::RadiansToDegrees(Carry.GetRotation().GetTwistAngle(L.UpCS()));
	if (Mode == EMode::Turn)
	{
		ClipT += HuntDt;
		AddSample(Clip, ClipT, 1.f, true, Carry);
		F.bFootIK = Significance < 2;
		F.bFootLock = Significance == 0;
		return;
	}
	if (FMath::Abs(DebtDeg) > TurnClipMinDeg && Significance < 2)
	{
		// The carry holds the visual DebtDeg away from the actor; the turn clip whose root turn (measured in
		// component space, so no sign convention is assumed) best pays it back plays, then the rest settles.
		FName T = NAME_None;
		float Best = 1e9f;
		for (const TCHAR* Cand : { TEXT("turn_90_l"), TEXT("turn_90_r"), TEXT("turn_180_l"), TEXT("turn_180_r") })
		{
			const FPeopleClip* TC = L.Clip(FName(Cand));
			if (!TC || !L.Sequence(L.ClipIdx(FName(Cand)))) continue;
			const float Tw = FMath::RadiansToDegrees(TC->EndRootDeltaCS.GetRotation().GetTwistAngle(L.UpCS()));
			const float Err = FMath::Abs(FMath::FindDeltaAngleDegrees(-DebtDeg, Tw));
			if (Err < Best && Err < FMath::Abs(DebtDeg) * 0.6f) { Best = Err; T = FName(Cand); }
		}
		if (!T.IsNone())
		{
			EnterMode(EMode::Turn, T, 0.25f);
			AddSample(Clip, 0.f, 1.f, true, Carry);
			F.bFootIK = true;
			F.bFootLock = Significance == 0;
			return;
		}
	}
	// fidgets from a calm idle (every 8-20 s, never two people within 6 m at once)
	IdleS = (Mode == EMode::Idle) ? IdleS + HuntDt : 0.f;
	const bool bCalm = In.State == EHuntState::Calm && In.Act != EHuntAct::Chat && In.Act != EHuntAct::Guard;
	if (bCalm && Mode == EMode::Idle && IdleS > NextFidgetS && Significance < 2)
	{
		const TArrayView<const FName> Pool = L.Fidgets(B->bFemale);
		ADragonPerson* O = Owner.Get();
		if (Pool.Num() && O && FidgetFree(O->GetActorLocation(), In.Time))
		{
			const FName Fg = Pool[FMath::Min(Pool.Num() - 1, (int32)(SeedF(80 + Entries) * Pool.Num()))];
			const FPeopleClip* FC = L.Clip(Fg);
			// fidgets that wander off their spot (fidget_belt walks 0.6 m) are skipped: the record stands still
			if (FC && L.Sequence(L.ClipIdx(Fg)) && FC->TravelM.Size() < 0.15f && FMath::Abs(FC->YawDeg) < 30.f)
			{
				GFidgets.Add({ O->GetActorLocation(), In.Time + FC->Seconds });
				EnterMode(EMode::OneShot, Fg, 0.4f);
				NextFidgetS = 8.f + 12.f * SeedF(90 + Entries);
				AddSample(Clip, 0.f, 1.f, true, Carry);
				F.bFootIK = true;
				F.bFootLock = Significance == 0;
				return;
			}
		}
		NextFidgetS = IdleS + 3.f;
	}
	const bool bWasLoco = Mode == EMode::Loco;
	EnterMode(EMode::Idle, Stand, bWasLoco ? 0.35f : 0.45f);
	DecayCarry(HuntDt, 0.12f, 25.f);   // a slow settle onto the record's spot and facing (the locks step it)
	AddSample(Clip, LoopTime(Clip, In.Time), 1.f, false, Carry);
	F.bFootIK = Significance < 2;
	F.bFootLock = Significance == 0;
	// while the carry still turns or slides him, the locked feet take little alternating steps (the proxy)
	// instead of holding to the 20 cm limit and popping back
	F.bSettleSteps = Significance == 0 && (Carry.GetRotation().GetAngle() > FMath::DegreesToRadians(2.f) || Carry.GetLocation().Size() > 3.f);
}

void FDragonSkeletalBody::BuildLoco(const FPersonAnimInput& In, float HuntDt, float RealDt)
{
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	float V = In.bMoving ? FMath::Max(In.Speed, 0.f) : 0.f;
	// The record stopped: finish the step in place (stride warped down) to the next plant, then stand.
	if (V <= MoveMinMps)
	{
		if (StoppingS < 0.f) StoppingS = 0.f;
		StoppingS += HuntDt;
		V = FMath::Max(SpeedSm * 0.5f, 0.35f);
	}
	else StoppingS = -1.f;
	SpeedSm = FMath::FInterpTo(SpeedSm, V, RealDt > 0.f ? HuntDt : 0.f, 6.f);
	if (bFresh || Mode != EMode::Loco) SpeedSm = V;

	// which clips: a fixed gait for carrying, creeping in, the cart's haul; else the body's gaits
	FName Fixed = NAME_None;
	if (In.Act == EHuntAct::Stoop || In.Act == EHuntAct::Haul) Fixed = NCarry;
	else if (In.Role == EHuntRole::ThrowNetter && In.Duty == (uint8)EHuntDuty::Approach && SpeedSm < 1.1f) Fixed = NCreep;
	if (!Fixed.IsNone() && !L.Sequence(L.ClipIdx(Fixed))) Fixed = NAME_None;

	if (Mode != EMode::Loco)
	{
		EnterMode(EMode::Loco, NWalk, 0.3f);
		Gait = DragonPeopleLogic::PickGait(*B, SpeedSm, 0);
		PrevGait = -1;
		GaitFade = 1.f;
		// start the cycle just after a plant: the first step is a swing, not a slide
		S = FMath::FloorToDouble(S) + 0.15;
	}
	const int32 NewGait = Fixed.IsNone() ? DragonPeopleLogic::PickGait(*B, SpeedSm, Gait) : 0;
	if (NewGait != Gait) { PrevGait = Gait; Gait = NewGait; GaitFade = 0.f; }
	GaitFade = FMath::Min(1.f, GaitFade + RealDt / 0.3f);
	if (Fixed != LocoFixed) { LocoFixed = Fixed; ++TransitionId; TransitionS = 0.3f; }

	TArray<FName, TInlineAllocator<4>> Pts;
	if (Fixed.IsNone()) DragonPeopleLogic::GaitPoints(*B, Gait, Pts); else Pts.Add(Fixed);
	DragonPeopleLogic::FLocoBlend Lb = DragonPeopleLogic::BlendForSpeed(*B, Pts, SpeedSm);
	if (StoppingS >= 0.f) { Lb.Rate = FMath::Min(Lb.Rate, 0.8f); Lb.Warp = FMath::Max(L.WarpMin, Lb.Warp * (1.f - StoppingS / 0.35f)); }
	const double S0 = S;
	S = DragonPeopleLogic::AdvancePhase(Lb, S, HuntDt);
	// stopping: hold at the plant that comes next, then stand (Decide sees StoppingS run out)
	if (StoppingS >= 0.f && FMath::FloorToDouble(S) > FMath::FloorToDouble(S0)) { S = FMath::FloorToDouble(S); StoppingS = 1.f; }

	const float NewW = PrevGait >= 0 ? GaitFade : 1.f;
	for (int32 k = 0; k < Lb.Num; ++k)
		if (const FPeopleClip* C = L.Clip(Lb.Clip[k]))
			AddSample(Lb.Clip[k], DragonPeopleLogic::PhaseToTime(*C, S), Lb.Weight[k] * NewW, false, Carry);
	if (PrevGait >= 0 && GaitFade < 1.f)
	{
		TArray<FName, TInlineAllocator<4>> PP;
		DragonPeopleLogic::GaitPoints(*B, PrevGait, PP);
		const DragonPeopleLogic::FLocoBlend Pb = DragonPeopleLogic::BlendForSpeed(*B, PP, SpeedSm);
		for (int32 k = 0; k < Pb.Num; ++k)
			if (const FPeopleClip* C = L.Clip(Pb.Clip[k]))
				AddSample(Pb.Clip[k], DragonPeopleLogic::PhaseToTime(*C, S), Pb.Weight[k] * (1.f - GaitFade), false, Carry);
	}
	else PrevGait = -1;
	F.StrideWarp = Lb.Warp;

	// lean: into acceleration and into the turn (the record's yaw rate times speed), small and sprung
	const float Acc = HuntDt > 0.f ? (SpeedSm - PrevSpeed) / HuntDt : 0.f;
	PrevSpeed = SpeedSm;
	const float WantFwd = FMath::Clamp(Acc * 0.035f, -0.10f, 0.12f) + (In.Act == EHuntAct::CartHaul ? 0.22f : 0.f);
	LeanFwd = FMath::FInterpTo(LeanFwd, WantFwd, RealDt, 5.f);
	LeanSide = FMath::FInterpTo(LeanSide, 0.f, RealDt, 5.f);
	DecayCarry(HuntDt, 0.45f, 70.f);   // walking hides the realignment of a get-up's or a turn's carry
	F.bFootIK = Significance < 2;
	F.bFootLock = Significance == 0;
	// the cart's drag-rope over the right shoulder, both hands on it
	if (In.Act == EHuntAct::CartHaul && Significance < 2)
	{
		const FVector Up = L.UpCS(), Fwd = L.FwdCS(), Left = L.LeftCS();
		const float H = 140.f;   // cm: the rope at the shoulder
		F.Hands[1] = { 0.85f, Up * H + Fwd * 18.f - Left * 12.f, false };
		F.Hands[0] = { 0.85f, Up * (H - 12.f) + Fwd * 32.f - Left * 4.f, false };
	}
}

void FDragonSkeletalBody::BuildDown(const FPersonAnimInput& In)
{
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const bool bGettingUp = In.GetUpLeft > 0.f && In.KnockLeft <= 0.f;
	if (Mode != EMode::Down)
	{
		// the knock's whole length is known on its first frame (or a staged get-up's: its record's total)
		KnockTotal = In.KnockTotal > 0.f ? In.KnockTotal : (In.KnockT + In.KnockLeft);
		if (KnockTotal <= 0.f) KnockTotal = 45.f;
		DragonPeopleLogic::KnockSchedule(KnockTotal, GetUpS, Kit.Seed ^ (++KnockCount * 0x45D9F3Bu), In.bSprawl, Knock);
		// he falls from where the actor now faces (away from the blast: KnockedYawRad), not from a held turn
		KnockCarry0 = FTransform::Identity;
		KnockSeg = -1;
		EnterMode(EMode::Down, NAME_None, 0.2f);
	}
	const float Clock = bGettingUp ? KnockTotal + (GetUpS - In.GetUpLeft) : In.KnockT;
	int32 Seg = Knock.Num() - 1;
	for (int32 k = 0; k < Knock.Num(); ++k) if (Clock < Knock[k].End) { Seg = k; break; }
	if (Seg < 0) return;
	// the carry at this segment: every earlier baked segment's end delta (deterministic from the clock,
	// so a staged or frozen knock-down shows exactly its moment)
	FTransform C = KnockCarry0;
	for (int32 k = 0; k < Seg; ++k)
		if (const FPeopleClip* P = L.Clip(Knock[k].Clip)) if (P->Root == EPeopleRoot::Baked) C = P->EndRootDeltaCS * C;
	if (Seg != KnockSeg)
	{
		// chained clips meet (anims.json transitions: fall_back -> lie_breathe 0.2 cm); a short blend hides the rest
		if (KnockSeg >= 0) { ++TransitionId; TransitionS = 0.25f; }
		KnockSeg = Seg;
	}
	const DragonPeopleLogic::FKnockStep& St = Knock[Seg];
	const float T = St.ClipT0 + (Clock - St.Start) * St.Rate;
	Clip = St.Clip;
	AddSample(St.Clip, T, 1.f, true, C);
	// the get-up's last moments stand: the feet go back on the ground
	F.bFootIK = Significance < 2 && St.Clip == FName(TEXT("get_up")) && Clock > Knock[Seg].End - 1.2f;
	F.bFootLock = false;
	// once up, the carry is where he stands (BuildDown's caller resets the mode)
	if (Seg == Knock.Num() - 1)
		if (const FPeopleClip* P = L.Clip(St.Clip)) Carry = (T >= P->Seconds - 0.05f && P->Root == EPeopleRoot::Baked) ? P->EndRootDeltaCS * C : C;
}

void FDragonSkeletalBody::BuildAim(const FPersonAnimInput& In, float RealDt)
{
	// Pointing at the dragon: point_aim's grid (yaw -90..90, pitch -10..70) bilinear, over the upper body,
	// once point_shout reaches its PointHold.
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const FPeopleClip* PC = L.Clip(NPoint);
	const bool bWant = Mode == EMode::OneShot && Clip == NPoint && In.Act == EHuntAct::Point && PC && ClipT >= PC->EventT(NPointHold, 0.8f) - 0.05f;
	AimLayer = FMath::FInterpTo(AimLayer, bWant ? 1.f : 0.f, RealDt, 6.f);
	if (bFresh) AimLayer = bWant ? 1.f : 0.f;
	const FPeopleClip* A = L.Clip(NPointAim);
	if (AimLayer < 1e-3f || !A || A->AimGrid.Num() < 4 || Significance == 2) return;
	// the dragon in the figure's terms: yaw + to his left, pitch + up
	const FVector D = In.LookDirLocal.GetSafeNormal();
	const float Yaw = FMath::RadiansToDegrees(FMath::Atan2(-D.Y, D.X));
	const float Pitch = FMath::RadiansToDegrees(FMath::Atan2(D.Z, FMath::Sqrt(D.X * D.X + D.Y * D.Y)));
	TArray<float, TInlineAllocator<8>> Ys, Ps;
	for (const FPeopleClip::FAim& G : A->AimGrid) { Ys.AddUnique(G.YawDeg); Ps.AddUnique(G.PitchDeg); }
	Ys.Sort(); Ps.Sort();
	auto Bracket = [](const TArray<float, TInlineAllocator<8>>& Ax, float X, int32& I0, float& Fr)
	{
		X = FMath::Clamp(X, Ax[0], Ax.Last());
		I0 = 0;
		while (I0 + 2 < Ax.Num() && X > Ax[I0 + 1]) ++I0;
		Fr = Ax.Num() > 1 ? FMath::Clamp((X - Ax[I0]) / FMath::Max(1e-3f, Ax[I0 + 1] - Ax[I0]), 0.f, 1.f) : 0.f;
	};
	int32 Yi, Pi;
	float Yf, Pf;
	Bracket(Ys, Yaw, Yi, Yf);
	Bracket(Ps, Pitch, Pi, Pf);
	auto TimeOf = [&](float Y, float P)
	{
		for (const FPeopleClip::FAim& G : A->AimGrid) if (G.YawDeg == Y && G.PitchDeg == P) return G.T;
		return 0.f;
	};
	const int32 Yj = FMath::Min(Yi + 1, Ys.Num() - 1), Pj = FMath::Min(Pi + 1, Ps.Num() - 1);
	F.AimClip = L.ClipIdx(NPointAim);
	F.AimTimes[0] = TimeOf(Ys[Yi], Ps[Pi]); F.AimWeights[0] = (1.f - Yf) * (1.f - Pf);
	F.AimTimes[1] = TimeOf(Ys[Yj], Ps[Pi]); F.AimWeights[1] = Yf * (1.f - Pf);
	F.AimTimes[2] = TimeOf(Ys[Yi], Ps[Pj]); F.AimWeights[2] = (1.f - Yf) * Pf;
	F.AimTimes[3] = TimeOf(Ys[Yj], Ps[Pj]); F.AimWeights[3] = Yf * Pf;
	F.AimLayer = AimLayer;
}

void FDragonSkeletalBody::Ground()
{
	// The ground under each foot (last frame's foot positions), in the mesh's component space, with its
	// normal: the proxy plants the feet on it and drops the pelvis to the lower one.
	ADragonPerson* O = Owner.Get();
	USkeletalMeshComponent* SK = Mesh.Get();
	if (!O || !SK || !F.bFootIK) return;
	const UWorld* W = O->GetWorld();
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(O);
	const FTransform& CT = SK->GetComponentTransform();
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	for (int32 i = 0; i < 2; ++i)
	{
		const FName Bn(i == 0 ? TEXT("foot_l") : TEXT("foot_r"));
		const int32 Bi = SK->GetBoneIndex(Bn);
		FVector P = Bi != INDEX_NONE && !bFresh ? SK->GetBoneLocation(Bn) : O->GetActorLocation();
		const double Xm = P.X / M, Ym = P.Y / M, Zm = O->GetActorLocation().Z / M;
		double H0, Hx, Hy;
		if (!GroundAt(W, Hunt, Xm, Ym, Zm, H0)) { F.GroundCS[i] = FVector::ZeroVector; F.NormalCS[i] = L.UpCS(); continue; }
		const bool bN = Significance == 0 && GroundAt(W, Hunt, Xm + 0.2, Ym, Zm, Hx) && GroundAt(W, Hunt, Xm, Ym + 0.2, Zm, Hy);
		const FVector NW = bN ? FVector(-(Hx - H0) / 0.2, -(Hy - H0) / 0.2, 1.0).GetSafeNormal() : FVector::UpVector;
		F.GroundCS[i] = CT.InverseTransformPosition(FVector(P.X, P.Y, H0 * M));
		// only the height above the component's own floor matters (the proxy reads Up . GroundCS)
		F.NormalCS[i] = CT.InverseTransformVectorNoScale(NW).GetSafeNormal();
	}
}

void FDragonSkeletalBody::Look(const FPersonAnimInput& In, float RealDt)
{
	ADragonPerson* O = Owner.Get();
	USkeletalMeshComponent* SK = Mesh.Get();
	if (!O || !SK) return;
	// how much the head and chest follow the look: standing 1, walking 0.7, throwing a quarter, pointing
	// none (the aim layer does it), down or reeling none
	float Want = 1.f;
	switch (Mode)
	{
	case EMode::Loco: Want = 0.7f; break;
	case EMode::Down: Want = 0.f; break;
	case EMode::OneShot: Want = (Clip == NPoint) ? 0.f : (Clip == NNetThrow || Clip == NNetCast || Clip == NHorn) ? 0.3f : 0.5f; break;
	case EMode::Loop: Want = (Clip == NSleep || Clip == NWork || Clip == NTend) ? 0.3f : 0.8f; break;
	default: break;
	}
	if (Significance == 2) Want = 0.f;
	LookW = bFresh ? Want : FMath::FInterpTo(LookW, Want, RealDt, 4.f);
	if (LookW < 1e-3f) return;
	// the target: the record's look direction from the eye (actor frame -> world), smoothed in direction
	// the eye of this body (0.935 of its height: 1.51 m on the 1.62 m watch, 1.70 m on a 1.82 m man)
	const FVector Eye = O->GetActorLocation() + FVector(0.0, 0.0, 0.935f * B->HeightM * M * Scale);
	const FVector DirW = O->GetActorQuat().RotateVector(In.LookDirLocal).GetSafeNormal();
	if (!DirW.IsNearlyZero())
		LookDirW = bFresh ? DirW : FMath::VInterpNormalRotationTo(LookDirW, DirW, RealDt, 220.f);   // deg/s: a head turn, not a snap
	F.LookWeight = LookW;
	F.LookTargetCS = SK->GetComponentTransform().InverseTransformPosition(Eye + LookDirW * 1000.0);
}

void FDragonSkeletalBody::Props(const FDragonPersonPose& Pose, const FPersonAnimInput& In)
{
	USkeletalMeshComponent* SK = Mesh.Get();
	if (!SK || !B) return;
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const TArray<FTransform>& CS = SK->GetComponentSpaceTransforms();
	// the dominant sample's clip is the one whose props show
	int32 Dom = INDEX_NONE;
	float DomW = 0.f;
	for (int32 i = 0; i < F.NumSamples; ++i) if (F.Samples[i].Weight > DomW) { DomW = F.Samples[i].Weight; Dom = i; }
	const FPeopleClip* DC = Dom != INDEX_NONE ? &L.ClipAt(F.Samples[Dom].Clip) : nullptr;
	const float DT = Dom != INDEX_NONE ? F.Samples[Dom].Time : 0.f;
	const FTransform RootCS = CS.IsValidIndex(RootBoneIndex) ? CS[RootBoneIndex] : FTransform::Identity;

	for (int32 h = 0; h < 2; ++h)
	{
		UStaticMeshComponent* PC = PropComp[h].Get();
		if (!PC) continue;
		const int32 HandBi = SK->GetBoneIndex(L.HandBone(h));
		if (HandBi == INDEX_NONE || !CS.IsValidIndex(HandBi)) { PC->SetVisibility(false); continue; }
		const FTransform SocketCS = L.SocketRel(h) * CS[HandBi];
		FName PropId = NAME_None;
		FTransform PropCS = SocketCS;
		bool bUpright = false;
		const FPeopleClipProp* CP = DC ? DC->PropFor(h) : nullptr;
		if (h == 0 && bTorch) { PropId = NTorchProp; bUpright = true; }
		else if (CP && CP->AttachedAt(DT))
		{
			PropId = CP->Id;
			if (CP->Mode == EPeoplePropPlace::Track && CP->Track.Num() > 0)
			{
				const int32 Fi = FMath::Clamp(FMath::RoundToInt(DT * DC->Fps), 0, CP->Track.Num() - 1);
				PropCS = CP->Track[Fi] * RefRootCS.Inverse() * RootCS;
			}
			else if (CP->bHasRel) PropCS = CP->RelToSocket * SocketCS;
			// the net leaves the hand at the release (the projectile flies from here)
			if (CP->ReleaseS >= 0.f && DT > CP->ReleaseS) PropId = NAME_None;
			// the off hand on a two-handed prop: the proxy grips it where the evaluated pose has it
			if (CP->GripOtherM >= 0.f && Significance < 2)
			{
				F.Prop.bActive = true;
				F.Prop.Hand = h;
				F.Prop.bTrack = CP->Mode == EPeoplePropPlace::Track && CP->Track.Num() > 0;
				F.Prop.Rel = CP->bHasRel ? CP->RelToSocket * L.SocketRel(h) : L.SocketRel(h);
				if (F.Prop.bTrack) F.Prop.TrackRoot = CP->Track[FMath::Clamp(FMath::RoundToInt(DT * DC->Fps), 0, CP->Track.Num() - 1)];
				F.Prop.GripOtherCm = CP->GripOtherM * M;
				F.Prop.GripAxisCS = L.AxisDir(FVector(1, 0, 0));
				F.Hands[1 - h] = { CP->WeightAt(DT, DC->Fps) * FMath::Min(1.f, DomW), FVector::ZeroVector, true };
			}
		}
		else
		{
			// the body's own carry (the pole between clips, the old man's stick), at the default socket offset
			for (const FPeopleBody::FCarry& Cy : B->Props) if (Cy.Hand == h) PropId = Cy.Prop;
			if (!PropId.IsNone())
			{
				if (const FPeopleClipProp* Def = L.PropDefault(PropId)) PropCS = Def->RelToSocket * SocketCS;
				else bUpright = true;
			}
		}
		if (h == 1 && !Pose.bPropOut) PropId = NAME_None;   // a throw-netter out of nets: empty hands
		if (Mode == EMode::Down) PropId = NAME_None;         // dropped while he is down
		const FPeoplePropMesh* PM = PropId.IsNone() ? nullptr : L.PropMesh(PropId);
		UStaticMesh* SM = nullptr;
		FVector CylScale(1.f);
		if (PM && !PM->Mesh.IsNone()) SM = FDragonPersonKits::LoadKitMesh(PM->Mesh);
		else if (PM && PM->bCylinder)
		{
			SM = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
			CylScale = FVector(PM->RadiusM * 2.f, PM->RadiusM * 2.f, PM->LenM);   // the 1 m engine cylinder
		}
		if (!SM) { if (PC->GetVisibleFlag()) PC->SetVisibility(false); PropShown[h] = NAME_None; continue; }
		if (PC->GetStaticMesh() != SM) PC->SetStaticMesh(SM);
		FTransform Rel;
		if (bUpright)
		{
			// hanging or held upright in the world (a torch, a stick's default): the kit's +Z up, front forward
			const FQuat Q = FRotationMatrix::MakeFromXZ(L.FwdCS(), L.UpCS()).ToQuat();
			Rel = FTransform(Q, SocketCS.GetLocation());
			if (PM && PM->bCylinder) Rel = FTransform(FVector(0, 0, -PM->LenM * 0.5f * M)) * Rel;
		}
		else Rel = PM->MeshToProp * PropCS;
		Rel.SetScale3D(Rel.GetScale3D() * CylScale);
		PC->SetRelativeTransform(Rel);
		if (!PC->GetVisibleFlag()) PC->SetVisibility(true);
		PropShown[h] = PropId;
	}
	// the torch held up and forward in the left fist (no clip carries one: IK)
	if (bTorch && Significance < 2)
	{
		const FVector Up = L.UpCS(), Fwd = L.FwdCS(), Left = L.LeftCS();
		F.Hands[0] = { 0.9f, Up * 118.f + Fwd * 30.f + Left * 22.f, false };
	}
	// the whirl's cord, hand to bundle (net_throw's cord_from track)
	if (UStaticMeshComponent* Cord = CordComp.Get())
	{
		bool bShow = false;
		const FPeopleClipProp* CP = DC ? DC->PropFor(1) : nullptr;
		if (CP && CP->CordFrom.Num() && CP->Track.Num() && CP->AttachedAt(DT) && Significance == 0 && Mode != EMode::Down
			&& !(CP->ReleaseS >= 0.f && DT > CP->ReleaseS))
		{
			const int32 Fi = FMath::Clamp(FMath::RoundToInt(DT * DC->Fps), 0, FMath::Min(CP->CordFrom.Num(), CP->Track.Num()) - 1);
			const FTransform ToCS = RefRootCS.Inverse() * RootCS;
			const FVector A = ToCS.TransformPosition(CP->CordFrom[Fi]);
			const FVector Bp = (CP->Track[Fi] * ToCS).GetLocation();
			const FVector D = Bp - A;
			if (D.Size() > 1.f)
			{
				Cord->SetRelativeTransform(FTransform(FQuat::FindBetweenNormals(FVector::UpVector, D.GetSafeNormal()), (A + Bp) * 0.5f, FVector(0.012f, 0.012f, D.Size() / 100.f)));
				bShow = true;
			}
		}
		if (Cord->GetVisibleFlag() != bShow) Cord->SetVisibility(bShow);
	}
}
