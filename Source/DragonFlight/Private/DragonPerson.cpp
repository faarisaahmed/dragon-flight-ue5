#include "DragonPerson.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntSfx.h"
#include "DragonPersonSkeletal.h"
#include "DragonPeopleLibrary.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/EngineTypes.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "UObject/UObjectGlobals.h"

// The pooled silhouette people (ROADMAP C24, IMPL_M2 §5): the record is authoritative, this actor mirrors
// it. The rigid body hangs one static mesh per kit slot on ten joint scene components and poses them from
// DragonPersonAnim. Nothing here collides or simulates (C9: the spark's trace passes people; STORY_BIBLE
// §2.1: no ragdoll, ever).
//
// Per frame (tier A; tier B poses at 15 Hz): one Step + Evaluate, relative transforms written straight to
// the joints that changed (the *_Direct setters), then ONE transform pass from the root, so a moving,
// posing man costs one walk of his ~25 components instead of one per joint touched.

// The stand-in table lives with the kits (DragonPersonKits.cpp); it is an implementation detail of this
// body, so it is declared here rather than in DragonPerson.h.
namespace DragonPersonKitsPrivate
{
	int32 NumMats();
	int32 RoleMat();
	int32 TabMat();
	FLinearColor MatColour(int32 Mat);
	UMaterialInterface* BaseMaterial();
	UStaticMesh* Fallback(FName Mesh, EPersonSlot Slot, bool bAtBelt, FVector& OutLocM, FRotator& OutRot, FVector& OutSizeM, int32& OutMat);
	FVector KitOffsetM(EPersonSlot Slot, bool bAtBelt);
	float Upright(FName Mesh);
}

namespace
{
	constexpr float M = (float)DragonUnits::M;
	constexpr int32 NumJoints = (int32)EPersonJoint::Count;
	constexpr int32 NumSlots = (int32)EPersonSlot::Count;
	constexpr float KitHeightM = 1.78f;   // the man the kit and the joint table are built for

	struct FJointDef
	{
		const TCHAR* Name;
		EPersonJoint Parent;    // Root's parent is the actor's RootScene
		FVector LocM;           // relative to the parent
	};

	// DragonPersonAnim.h's joint table, as parent-relative offsets. The hips hang off the Root rather
	// than the Pelvis so a forward lean (applied at the Pelvis: the spine bends from the hips) leaves the
	// legs standing; GetJointM still answers in the header's positions.
	const FJointDef JointDefs[NumJoints] =
	{
		{ TEXT("J_Root"),      EPersonJoint::Root,      FVector(0.f, 0.f, 0.f) },
		{ TEXT("J_Pelvis"),    EPersonJoint::Root,      FVector(0.f, 0.f, 0.95f) },
		{ TEXT("J_Chest"),     EPersonJoint::Pelvis,    FVector(0.f, 0.f, 0.35f) },     // 1.30
		{ TEXT("J_Head"),      EPersonJoint::Chest,     FVector(0.f, 0.f, 0.32f) },     // 1.62
		{ TEXT("J_ShoulderL"), EPersonJoint::Chest,     FVector(0.f, -0.22f, 0.15f) },  // 1.45
		{ TEXT("J_ShoulderR"), EPersonJoint::Chest,     FVector(0.f, 0.22f, 0.15f) },
		{ TEXT("J_HipL"),      EPersonJoint::Root,      FVector(0.f, -0.10f, 0.92f) },
		{ TEXT("J_HipR"),      EPersonJoint::Root,      FVector(0.f, 0.10f, 0.92f) },
		{ TEXT("J_ElbowL"),    EPersonJoint::ShoulderL, FVector(0.f, 0.f, -0.30f) },
		{ TEXT("J_ElbowR"),    EPersonJoint::ShoulderR, FVector(0.f, 0.f, -0.30f) },
		{ TEXT("J_HandL"),     EPersonJoint::ElbowL,    FVector(0.f, 0.f, -0.32f) },    // the end of the arm (0.62 m)
		{ TEXT("J_HandR"),     EPersonJoint::ElbowR,    FVector(0.f, 0.f, -0.32f) },
	};

	const TCHAR* const SlotNames[NumSlots] =
	{
		TEXT("P_Torso"), TEXT("P_Head"), TEXT("P_Headgear"), TEXT("P_Mask"), TEXT("P_ArmL"), TEXT("P_ArmR"),
		TEXT("P_LegL"), TEXT("P_LegR"), TEXT("P_Back"), TEXT("P_PropR"), TEXT("P_PropL"), TEXT("P_Tab"), TEXT("P_Role"),
		TEXT("P_ForearmL"), TEXT("P_ForearmR"),
	};

	EPersonJoint JointFor(EPersonSlot Slot, bool bAtBelt)
	{
		switch (Slot)
		{
		case EPersonSlot::Torso: case EPersonSlot::Back: case EPersonSlot::Role: return EPersonJoint::Chest;
		case EPersonSlot::Mask: return bAtBelt ? EPersonJoint::Pelvis : EPersonJoint::Head;
		case EPersonSlot::Head: case EPersonSlot::Headgear: case EPersonSlot::Tab: return EPersonJoint::Head;
		case EPersonSlot::ArmL: return EPersonJoint::ShoulderL;
		case EPersonSlot::ArmR: return EPersonJoint::ShoulderR;
		case EPersonSlot::ForearmL: return EPersonJoint::ElbowL;
		case EPersonSlot::ForearmR: return EPersonJoint::ElbowR;
		case EPersonSlot::LegL: return EPersonJoint::HipL;
		case EPersonSlot::LegR: return EPersonJoint::HipR;
		case EPersonSlot::PropR: return EPersonJoint::HandR;
		case EPersonSlot::PropL: return EPersonJoint::HandL;
		default: return EPersonJoint::Root;
		}
	}

	/** The lag-leader carries his smoke-mask at the belt in M2 (IMPL_M2 §2: smoke-men proper are H2). */
	bool MaskAtBelt(const FDragonPersonKit& Kit)
	{
		static const FName LagLeader(TEXT("lagleader"));
		return Kit.Id == LagLeader;
	}

	// Rotations about the body's axes, in plain right-hand terms on UE's numbers: Rx(a) takes +Y toward
	// +Z, Ry(a) takes +Z toward +X, Rz(a) takes +X toward +Y (UE yaw). With them: a hanging limb swings
	// forward under Ry(-pitch), an upright one leans forward under Ry(+pitch) (DragonPersonAnim.h signs).
	FQuat Rx(float A) { return FQuat(FVector::XAxisVector, A); }
	FQuat Ry(float A) { return FQuat(FVector::YAxisVector, A); }
	FQuat Rz(float A) { return FQuat(FVector::ZAxisVector, A); }

	/** Shoulder rotation for arm i (0 left, 1 right): roll outward in the arm's frame, then pitch forward. */
	FQuat ArmQuat(const FDragonPersonPose& P, int32 i)
	{
		const float Side = i == 0 ? -1.f : 1.f;   // left is -Y
		return Ry(-P.ArmPitch[i]) * Rx(Side * P.ArmRoll[i]);
	}

	void SetRot(USceneComponent* C, const FQuat& Q)
	{
		if (C) C->SetRelativeRotation_Direct(Q.Rotator());
	}

	void SetTint(UMaterialInstanceDynamic* MID, const FLinearColor& C)
	{
		if (!MID) return;
		// BasicShapeMaterial's "Color"; an imported glTF material's "BaseColorFactor"; the project's own
		// masters use "Tint". Setting a parameter a material lacks does nothing.
		MID->SetVectorParameterValue(TEXT("Color"), C);
		MID->SetVectorParameterValue(TEXT("BaseColorFactor"), C);
		MID->SetVectorParameterValue(TEXT("Tint"), C);
	}
}

// =================================================================================================
// FDragonRigidBody
// =================================================================================================

void FDragonRigidBody::Build(ADragonPerson& InOwner, const FDragonPersonKit& InKit)
{
	Owner = &InOwner;
	Kit = InKit;
	if (InOwner.Joints.Num() != NumJoints || !InOwner.RootScene) return;

	InOwner.Parts.SetNum(NumSlots);
	InOwner.Tints.SetNum(DragonPersonKitsPrivate::NumMats() + 2);   // + the imported sash and tab, tinted

	// His height scales the whole body from the feet (1.70-1.86 against the kit's 1.78).
	if (USceneComponent* Root = InOwner.Joints[(int32)EPersonJoint::Root]) Root->SetRelativeScale3D_Direct(FVector(Kit.Height / KitHeightM));
	// The kit's colours on the shared tints (stand-ins only; an imported sash/tab gets its own in PlaceSlot).
	SetTint(InOwner.Tints[DragonPersonKitsPrivate::RoleMat()], Kit.RoleColour);
	SetTint(InOwner.Tints[DragonPersonKitsPrivate::TabMat()], Kit.TabColour);

	for (int32 S = 0; S < NumSlots; ++S) PlaceSlot(S, Kit.Meshes[S]);
	bPropOut = true;
	bApplied = false;
	for (int32 S = 0; S < NumSlots; ++S) RefreshSlot(S);
	InOwner.RootScene->UpdateComponentToWorld();
}

void FDragonRigidBody::PlaceSlot(int32 Slot, FName Mesh)
{
	ADragonPerson* O = Owner.Get();
	if (!O || !O->Parts.IsValidIndex(Slot)) return;
	const EPersonSlot S = (EPersonSlot)Slot;
	UStaticMeshComponent* C = O->Parts[Slot];
	bFilled[Slot] = !Mesh.IsNone();
	PropUpright[Slot] = 0.f;
	if (!bFilled[Slot]) return;   // the part stays, hidden by RefreshSlot (pooled: the next kit may fill it)

	const bool bBelt = S == EPersonSlot::Mask && MaskAtBelt(Kit);
	USceneComponent* Joint = O->Joints[(int32)JointFor(S, bBelt)];
	if (!Joint) return;
	if (!C)
	{
		C = NewObject<UStaticMeshComponent>(O, MakeUniqueObjectName(O, UStaticMeshComponent::StaticClass(), FName(SlotNames[Slot])), RF_Transient);
		C->SetMobility(EComponentMobility::Movable);
		// No collision at all (C9: the spark and the nets never meet people's meshes; LOS is the heightfield)
		// and no physics, ever (no ragdoll: STORY_BIBLE §2.1): nothing here turns simulation on.
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetReceivesDecals(false);   // scorch decals belong on the ground, not on a man
		C->SetupAttachment(Joint);
		C->RegisterComponent();
		O->Parts[Slot] = C;
	}
	else if (C->GetAttachParent() != Joint)
	{
		C->AttachToComponent(Joint, FAttachmentTransformRules::KeepRelativeTransform);
	}

	FVector LocM = FVector::ZeroVector, SizeM = FVector::OneVector;
	FRotator Rot = FRotator::ZeroRotator;
	int32 Mat = INDEX_NONE;
	UStaticMesh* Real = FDragonPersonKits::LoadKitMesh(Mesh);
	UStaticMesh* Use = Real;
	if (Real) LocM = DragonPersonKitsPrivate::KitOffsetM(S, bBelt);
	else Use = DragonPersonKitsPrivate::Fallback(Mesh, S, bBelt, LocM, Rot, SizeM, Mat);
	if (!Use) { bFilled[Slot] = false; return; }

	// Bulk: a broader or slighter man (the torso and the sash over it; the drogues follow his width).
	if (S == EPersonSlot::Torso || S == EPersonSlot::Role) { SizeM.X *= Kit.Bulk; SizeM.Y *= Kit.Bulk; }
	if (S == EPersonSlot::Back) SizeM.Y *= Kit.Bulk;

	Base[Slot] = FTransform(Rot.Quaternion(), LocM * M, SizeM);
	C->SetStaticMesh(Use);
	C->SetRelativeTransform_Direct(Base[Slot]);
	C->SetCastShadow(Tier == 0);

	UMaterialInstanceDynamic* MID = nullptr;
	if (!Real)
	{
		// Stand-ins: one tint per material on this actor, shared by every part made of it.
		MID = O->Tints.IsValidIndex(Mat) ? O->Tints[Mat].Get() : nullptr;
		if (!MID && O->Tints.IsValidIndex(Mat))
		{
			MID = UMaterialInstanceDynamic::Create(DragonPersonKitsPrivate::BaseMaterial(), O);
			const FLinearColor Col = Mat == DragonPersonKitsPrivate::RoleMat() ? Kit.RoleColour
				: Mat == DragonPersonKitsPrivate::TabMat() ? Kit.TabColour : DragonPersonKitsPrivate::MatColour(Mat);
			SetTint(MID, Col);
			O->Tints[Mat] = MID;
		}
	}
	else if (S == EPersonSlot::Role || S == EPersonSlot::Tab)
	{
		// The kit models the sash and the tab white so the game dyes them (IMPL_M2 §9).
		const int32 Ix = DragonPersonKitsPrivate::NumMats() + (S == EPersonSlot::Role ? 0 : 1);
		UMaterialInterface* Src = Real->GetMaterial(0);
		MID = O->Tints[Ix];
		if (Src && (!MID || MID->Parent != Src))
		{
			MID = UMaterialInstanceDynamic::Create(Src, O);
			O->Tints[Ix] = MID;
		}
		SetTint(MID, S == EPersonSlot::Role ? Kit.RoleColour : Kit.TabColour);
	}
	if (MID) C->SetMaterial(0, MID);
	else C->EmptyOverrideMaterials();   // an imported part uses its own (a pooled part may carry a stand-in's tint)

	if (S == EPersonSlot::PropR || S == EPersonSlot::PropL) PropUpright[Slot] = DragonPersonKitsPrivate::Upright(Mesh);
}

void FDragonRigidBody::RefreshSlot(int32 Slot)
{
	ADragonPerson* O = Owner.Get();
	UStaticMeshComponent* C = O && O->Parts.IsValidIndex(Slot) ? O->Parts[Slot].Get() : nullptr;
	if (!C) return;
	const EPersonSlot S = (EPersonSlot)Slot;
	bool bShow = bFilled[Slot];
	if (S == EPersonSlot::PropR) bShow = bShow && bPropOut;
	// Tier B (200-800 m): the tab, the mask and the sash are a pixel or two; drop their draw calls.
	if (Tier >= 1 && (S == EPersonSlot::Tab || S == EPersonSlot::Mask || S == EPersonSlot::Role)) bShow = false;
	if (C->GetVisibleFlag() != bShow) C->SetVisibility(bShow);
}

void FDragonRigidBody::ApplyPose(const FDragonPersonPose& P, const FPersonAnimInput& In)
{
	(void)In;   // the rigid body poses from the pose alone; the M7 skeletal body reads velocity from In
	ADragonPerson* O = Owner.Get();
	if (!O || O->Joints.Num() != NumJoints || !O->RootScene) return;
	auto J = [O](EPersonJoint Ix) { return O->Joints[(int32)Ix].Get(); };
	auto Part = [O](EPersonSlot Ix) { return O->Parts.IsValidIndex((int32)Ix) ? O->Parts[(int32)Ix].Get() : nullptr; };
	const FDragonPersonPose& A = Applied;
	const bool bAll = !bApplied;
	bool bDirty = false;

	if (bAll || P.RootOffsetM != A.RootOffsetM || P.RootPitch != A.RootPitch || P.RootRoll != A.RootRoll)
	{
		if (USceneComponent* R = J(EPersonJoint::Root))
		{
			R->SetRelativeLocation_Direct(P.RootOffsetM * M);
			SetRot(R, Ry(P.RootPitch) * Rx(-P.RootRoll));
		}
		bDirty = true;
	}
	// The lean bends at the pelvis (the hips are on the root, so the legs stay planted).
	if (bAll || P.PelvisYaw != A.PelvisYaw || P.ChestPitch != A.ChestPitch)
	{
		SetRot(J(EPersonJoint::Pelvis), Rz(P.PelvisYaw) * Ry(P.ChestPitch));
		bDirty = true;
	}
	if (bAll || P.ChestYaw != A.ChestYaw)
	{
		SetRot(J(EPersonJoint::Chest), Rz(P.ChestYaw));
		bDirty = true;
	}
	if (bAll || P.ChestScale != A.ChestScale)
	{
		// Breathing swells the chest's depth and width only (the torso and the sash on it), not the head and
		// arms hanging off the chest joint.
		for (EPersonSlot S : { EPersonSlot::Torso, EPersonSlot::Role })
			if (UStaticMeshComponent* C = Part(S))
			{
				const FVector B = Base[(int32)S].GetScale3D();
				C->SetRelativeScale3D_Direct(FVector(B.X * P.ChestScale, B.Y * P.ChestScale, B.Z));
			}
		bDirty = true;
	}
	if (bAll || P.HeadYaw != A.HeadYaw || P.HeadPitch != A.HeadPitch || P.HeadRoll != A.HeadRoll)
	{
		SetRot(J(EPersonJoint::Head), Rz(P.HeadYaw) * Ry(P.HeadPitch) * Rx(-P.HeadRoll));
		bDirty = true;
	}
	for (int32 i = 0; i < 2; ++i)
	{
		const bool bArm = bAll || P.ArmPitch[i] != A.ArmPitch[i] || P.ArmRoll[i] != A.ArmRoll[i] || P.ElbowBend[i] != A.ElbowBend[i];
		const EPersonSlot PropSlot = i == 0 ? EPersonSlot::PropL : EPersonSlot::PropR;
		const bool bSpin = i == 1 && (P.PropSpin != A.PropSpin || P.PropLean != A.PropLean);
		if (!bArm && !bSpin) continue;
		const FQuat Upper = ArmQuat(P, i);
		const FQuat Elbow = Ry(-P.ElbowBend[i]);
		const FQuat Arm = Upper * Elbow;          // the hand's turn: shoulder, then elbow
		if (bArm)
		{
			SetRot(J(i == 0 ? EPersonJoint::ShoulderL : EPersonJoint::ShoulderR), Upper);
			SetRot(J(i == 0 ? EPersonJoint::ElbowL : EPersonJoint::ElbowR), Elbow);
		}
		// A prop that stays upright (the pole, a torch) takes back most of the arm's turn; the whirling
		// pole leans out and spins so its head circles above him (WindUp's PropSpin).
		const float U = PropUpright[(int32)PropSlot];
		if (UStaticMeshComponent* C = Part(PropSlot); C && (U > 0.f || P.PropSpin != 0.f || A.PropSpin != 0.f))
		{
			FQuat Q = U > 0.f ? FQuat::Slerp(FQuat::Identity, Arm.Inverse(), U) : FQuat::Identity;
			if (i == 1 && P.PropSpin != 0.f) Q = Q * Rz(P.PropSpin) * Ry(0.5f);
			// Carried, the pole leans back over his shoulder (the 200 m identifier: a slanted forked pole).
			if (i == 1 && P.PropLean != 0.f) Q = Q * Ry(-P.PropLean);
			const FTransform& B = Base[(int32)PropSlot];
			C->SetRelativeLocation_Direct(Q.RotateVector(B.GetLocation()));
			SetRot(C, Q * B.GetRotation());
		}
		bDirty = true;
	}
	for (int32 i = 0; i < 2; ++i)
	{
		// The rigid legs are one piece each: KneeBend is for the M7 skeletal body.
		if (!bAll && P.LegPitch[i] == A.LegPitch[i]) continue;
		SetRot(J(i == 0 ? EPersonJoint::HipL : EPersonJoint::HipR), Ry(-P.LegPitch[i]));
		bDirty = true;
	}
	if (bAll || P.bPropOut != bPropOut)
	{
		bPropOut = P.bPropOut;
		RefreshSlot((int32)EPersonSlot::PropR);
	}
	Applied = P;
	bApplied = true;

	// One transform pass for the whole man: it also carries the actor's own move (the owner writes the
	// RootScene's transform straight, so a root that is not where its relative says has moved).
	USceneComponent* Root = O->RootScene;
	const bool bMoved = !Root->GetComponentLocation().Equals(Root->GetRelativeLocation(), 0.01)
		|| !Root->GetComponentRotation().Equals(Root->GetRelativeRotation(), 0.01f);
	if (bDirty || bMoved) Root->UpdateComponentToWorld();
}

void FDragonRigidBody::SetTier(int32 InTier)
{
	Tier = InTier;
	ADragonPerson* O = Owner.Get();
	if (!O) return;
	for (int32 S = 0; S < O->Parts.Num(); ++S)
	{
		UStaticMeshComponent* C = O->Parts[S];
		if (!C) continue;
		// Tier A casts shadows (a man reads by his shadow from the air); tier B, 200-800 m, does not.
		C->SetCastShadow(Tier == 0);
		RefreshSlot(S);
	}
}

void FDragonRigidBody::SetVisible(bool bVisible)
{
	if (ADragonPerson* O = Owner.Get()) O->SetActorHiddenInGame(!bVisible);
}

bool FDragonRigidBody::GetJointM(EPersonJoint Joint, FVector& OutM) const
{
	const ADragonPerson* O = Owner.Get();
	const int32 Ix = (int32)Joint;
	if (!O || !O->Joints.IsValidIndex(Ix) || !O->Joints[Ix]) return false;
	OutM = O->Joints[Ix]->GetComponentLocation() / M;
	return true;
}

void FDragonRigidBody::SetProp(EPersonSlot Slot, FName Mesh)
{
	ADragonPerson* O = Owner.Get();
	if (!O || !O->RootScene) return;
	PlaceSlot((int32)Slot, Mesh);
	RefreshSlot((int32)Slot);
	bApplied = false;   // the next ApplyPose re-orients the new prop on the arm
	O->RootScene->UpdateComponentToWorld();
}

// =================================================================================================
// ADragonPerson
// =================================================================================================

ADragonPerson::ADragonPerson()
{
	// The hunt subsystem mirrors the record onto the actor (UpdateFromRecord); the actor never ticks.
	PrimaryActorTick.bCanEverTick = false;
	SetCanBeDamaged(false);
	SetActorEnableCollision(false);
	SetHidden(true);   // pooled hidden; shown by the first UpdateFromRecord after a bind

	RootScene = CreateDefaultSubobject<USceneComponent>(TEXT("RootScene"));
	RootScene->SetMobility(EComponentMobility::Movable);
	RootComponent = RootScene;

	Joints.SetNum(NumJoints);
	for (int32 i = 0; i < NumJoints; ++i)
	{
		const FJointDef& D = JointDefs[i];
		USceneComponent* J = CreateDefaultSubobject<USceneComponent>(D.Name);
		J->SetMobility(EComponentMobility::Movable);
		J->SetupAttachment(i == 0 ? RootScene.Get() : Joints[(int32)D.Parent].Get());
		J->SetRelativeLocation(D.LocM * M);
		Joints[i] = J;
	}
	Parts.SetNum(NumSlots);
	Rigid = MakeUnique<FDragonRigidBody>();
	Body = Rigid.Get();
}

void ADragonPerson::UseBody(bool bSkeletal)
{
	Body = bSkeletal && Skeletal ? Skeletal.Get() : Rigid.Get();
	// the other body's components out of sight (pooled: they come back on a later bind)
	for (UStaticMeshComponent* P : Parts) if (P && bSkeletal) P->SetVisibility(false);
	if (BodyMesh && !bSkeletal) BodyMesh->SetVisibility(false);
	for (UStaticMeshComponent* P : BodyProps) if (P && !bSkeletal) P->SetVisibility(false);
}

void ADragonPerson::BindRecord(int32 PersonIndex, const FDragonPersonKit& InKit)
{
	Person = PersonIndex;
	Kit = InKit;
	KitId = InKit.Id;
	// IMPL_People2: a real body when the people are imported (else M2's rigid one, unchanged)
	const FName Want = !Kit.Body.IsNone() ? Kit.Body : FDragonPeopleLibrary::Get().BodyForRole(Kit.Id, Kit.Seed);
	const bool bSkel = FDragonSkeletalBody::CanUse(Want);
	if (bSkel && (!Skeletal || SkeletalId != Want))
	{
		Skeletal = MakeDragonSkeletalBody(Want);
		SkeletalId = Want;
	}
	UseBody(bSkel);
	// Every bind rebuilds the dressing: the kit's height, bulk and dyes vary per man even within a role.
	// Components are reused across binds (pooled), so this is mesh/material swaps, not spawns.
	Body->Build(*this, Kit);
	CurrentTier = -1;
	Anim = FDragonPersonAnimState();
	Pose = FDragonPersonPose();
	LastInput = FPersonAnimInput();
	ActClockS = 0.f;
	PoseDtS = 0.f;
	LyingS = 0.f;
	BreathLo = BreathHi = 1.f;
	bBreathFailed = false;
	bTorchShown = false;
	bFresh = true;
	// Hidden until UpdateFromRecord has put him where the record is (no flash at the pool's last spot).
	bShown = false;
	Body->SetVisible(false);
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] person %d bound (%s, %.2f m)"), PersonIndex, *KitId.ToString(), Kit.Height);
}

void ADragonPerson::Unbind()
{
	SetCapOff(false, nullptr);
	if (Body) Body->SetVisible(false);
	Person = INDEX_NONE;
	bShown = false;
	bFresh = true;
}

void ADragonPerson::SetCapOff(bool bOff, const FHuntPerson* Rec)
{
	UStaticMeshComponent* Cap = Parts.IsValidIndex((int32)EPersonSlot::Headgear) ? Parts[(int32)EPersonSlot::Headgear].Get() : nullptr;
	if (!Cap || bOff == bCapOff) return;
	if (bOff)
	{
		if (!Rec || !Cap->GetStaticMesh() || !Cap->GetAttachParent()) return;
		CapParent = Cap->GetAttachParent();
		CapRel = Cap->GetRelativeTransform();
		Cap->DetachFromComponent(FDetachmentTransformRules::KeepWorldTransform);
		// Beyond his head (he lies head-first along KnockedYawRad) and off to one side by his seed, on its
		// side in the grass.
		const float Side = ((Rec->Seed * 2654435761u) >> 16 & 1) ? 1.f : -1.f;
		const float Yaw = Rec->KnockedYawRad + Side * 0.7f;
		FVector At = Rec->PosM + FVector(FMath::Cos(Rec->KnockedYawRad), FMath::Sin(Rec->KnockedYawRad), 0.0) * 1.7
			+ FVector(FMath::Cos(Yaw), FMath::Sin(Yaw), 0.0) * 1.3;
		if (const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) At.Z = Hunt->GetTerrain().HeightAt(At.X, At.Y);
		Cap->SetWorldLocationAndRotation(At * DragonUnits::M + FVector(0.0, 0.0, 12.0), FRotator(0.f, FMath::RadiansToDegrees(Yaw) + 40.f, 100.f));
	}
	else
	{
		if (USceneComponent* Parent = CapParent.Get())
		{
			Cap->AttachToComponent(Parent, FAttachmentTransformRules::KeepRelativeTransform);
			Cap->SetRelativeTransform(CapRel);
		}
	}
	bCapOff = bOff;
}

void ADragonPerson::SetTier(int32 Tier)
{
	if (Tier == CurrentTier) return;
	CurrentTier = Tier;
	if (Body) Body->SetTier(Tier);
}

bool ADragonPerson::GetJointM(EPersonJoint Joint, FVector& OutM) const
{
	return Body ? Body->GetJointM(Joint, OutM) : false;
}

void ADragonPerson::UpdateFromRecord(const FHuntPerson& Rec, float Dt, double Time, const FVector& DragonM)
{
	if (!IsBound() || !Body || !RootScene) return;
	Dt = FMath::Max(Dt, 0.f);

	// Asleep in the lean-to (not drawn: IMPL_M2 §5.3) or demoted past B: hidden, and the next time he
	// shows he is settled and snapped into place rather than replaying a fall or a sit.
	if (Rec.bInside || Rec.Act == EHuntAct::Sleep || Rec.Tier > 1)
	{
		if (bShown) { bShown = false; Body->SetVisible(false); }
		bFresh = true;
		return;
	}
	SetTier(Rec.Tier);

	const EHuntState St = Rec.Mind.St;
	const bool bDown = St == EHuntState::Knocked || St == EHuntState::Sprawled || St == EHuntState::GettingUp;
	ActClockS = (!bFresh && Rec.Act == LastInput.Act) ? ActClockS + Dt : 0.f;

	// --- facing ---------------------------------------------------------------------------------
	// Down, he lies along the way he was thrown (KnockedYawRad points away from the blast: his head that
	// way, so he faces back toward it). Otherwise the record's yaw, followed quickly so the hand-over at
	// the end of a get-up turns instead of popping. Frozen or fresh: snap (shots repeat).
	const float TargetYaw = bDown ? Rec.KnockedYawRad + UE_PI : Rec.YawRad;
	if (bFresh || Dt <= 0.f || bDown) DisplayYaw = TargetYaw;
	else DisplayYaw += FMath::FindDeltaAngleRadians(DisplayYaw, TargetYaw) * FMath::Min(1.f, Dt * 12.f);
	DisplayYaw = FMath::UnwindRadians(DisplayYaw);

	// --- the animation input --------------------------------------------------------------------
	FPersonAnimInput In;
	In.Act = Rec.Act;
	In.State = St;
	In.Role = Rec.Role;
	In.bMoving = Rec.bMoving;
	const float V = (float)Rec.VelM.Size2D();
	In.Speed = V > 0.05f ? V : Rec.Speed;
	In.bTorch = Rec.bTorch;
	In.bGroundSeat = Rec.bGroundSeat;
	In.bSitting = !Rec.bMoving && (Rec.Act == EHuntAct::Eat || Rec.Act == EHuntAct::Sit || Rec.Sit > 0.5f);
	In.WindUp = Rec.Act == EHuntAct::WindUp ? (Rec.WindUp > 0.f ? Rec.WindUp : ActClockS) : 0.f;
	// The follow-through runs from the act's first frame (the release), on the actor's own clock: the
	// record's ThrowT may still hold the last throw's age when a new one starts.
	In.ThrowT = (Rec.Act == EHuntAct::Throw || Rec.Act == EHuntAct::Cast) ? ActClockS : -1.f;
	In.HornT = Rec.HornT;
	const bool bFlat = St == EHuntState::Knocked || St == EHuntState::Sprawled;
	In.KnockLeft = bFlat ? FMath::Max((float)Rec.Mind.KnockLeft, 0.01f) : 0.f;
	In.KnockT = bFlat ? FMath::Max(0.f, (float)(Rec.Mind.KnockTotal - Rec.Mind.KnockLeft)) : 0.f;
	In.bSprawl = St == EHuntState::Sprawled;
	In.GetUpLeft = St == EHuntState::GettingUp ? FMath::Max((float)Rec.Mind.GetUpLeft, 0.f) : 0.f;
	In.StaggerLeft = St == EHuntState::Staggered ? FMath::Max((float)Rec.Mind.StaggerLeft, 0.f) : 0.f;
	In.Phase = Rec.Phase;
	In.Time = Time;
	In.VelM = Rec.VelM;
	In.Seed = Rec.Seed;
	In.Duty = (uint8)Rec.Duty;
	In.DragonDistM = DragonM.IsNearlyZero() ? 1e6f : (float)FVector::Dist(DragonM, Rec.PosM);
	In.KnockTotal = (float)Rec.Mind.KnockTotal;

	// Where he looks: at the dragon when he is on to him or acting on him, at the POI while he wonders,
	// else wherever perception says his head is turned (HeadYawRad).
	const bool bOnHim = St == EHuntState::Alert || Rec.Act == EHuntAct::WindUp || Rec.Act == EHuntAct::Throw
		|| Rec.Act == EHuntAct::Cast || Rec.Act == EHuntAct::Point || Rec.Act == EHuntAct::HornBlow;
	const bool bWondering = St == EHuntState::Suspicious || St == EHuntState::Investigate || St == EHuntState::Search;
	const FVector EyeM = Rec.PosM + FVector(0.0, 0.0, 1.62);
	FVector D = FVector::ZeroVector;
	if (bOnHim && !DragonM.IsNearlyZero()) D = DragonM - EyeM;
	else if (bWondering && Rec.Mind.bHasPoi) D = FVector(Rec.Mind.Poi.X, Rec.Mind.Poi.Y, Rec.Mind.Poi.Z) - EyeM;
	if (D.SizeSquared() > 0.01) In.LookDirLocal = FQuat(FVector::ZAxisVector, -DisplayYaw).RotateVector(D);
	else
	{
		const float H = FMath::FindDeltaAngleRadians(DisplayYaw, Rec.HeadYawRad);
		In.LookDirLocal = FVector(FMath::Cos(H), FMath::Sin(H), 0.f);
	}

	// --- the actor: feet on the record's ground point, turned to his facing ------------------------
	// Written straight to the root; the body's one transform pass (ApplyPose) carries it to every part.
	const FVector LocCm = Rec.PosM * DragonUnits::M;
	const FRotator Rot(0.f, FMath::RadiansToDegrees(DisplayYaw), 0.f);
	if (bFresh || !RootScene->GetRelativeLocation().Equals(LocCm, 0.05) || !RootScene->GetRelativeRotation().Equals(Rot, 0.01f))
	{
		RootScene->SetRelativeLocation_Direct(LocCm);
		RootScene->SetRelativeRotation_Direct(Rot);
	}

	// --- the cap knocked off: a spark knock-down (not a sprawl), back on once he is up ---------------
	// Only an iron cap rolls off; a sealskin hood is laced on and stays (playtest round 2: a bald head on a
	// man lying still read as a corpse).
	static const FName IronCap(TEXT("iron_cap"));
	const bool bCap = Kit.Meshes[(int32)EPersonSlot::Headgear] == IronCap;
	SetCapOff(bCap && (St == EHuntState::Knocked || (St == EHuntState::GettingUp && Rec.Mind.KnockTotal > 10.0)), &Rec);

	// --- props ------------------------------------------------------------------------------------
	// A lit hand torch goes in the left hand (web: the torch arm), displacing that hand's kit prop while lit.
	if (Rec.bTorch != bTorchShown)
	{
		static const FName Torch(TEXT("prop_torch"));
		bTorchShown = Rec.bTorch;
		Body->SetProp(EPersonSlot::PropL, bTorchShown ? Torch : Kit.Meshes[(int32)EPersonSlot::PropL]);
	}

	// --- pose (tier A every frame; tier B at 15 Hz, banking the time) ---------------------------------
	PoseDtS += Dt;
	const bool bPoseNow = bFresh || Dt <= 0.f || Rec.Tier == 0 || PoseDtS >= 1.f / 15.f;
	if (bPoseNow)
	{
		if (bFresh || Dt <= 0.f) DragonPersonAnim::Step(Anim, In, 0.f);   // settle: bound mid-knock, or frozen
		if (PoseDtS > 0.f) DragonPersonAnim::Step(Anim, In, FMath::Min(PoseDtS, 0.25f));
		PoseDtS = 0.f;
		DragonPersonAnim::Evaluate(Anim, In, Pose);
		// The knock-down's beats each come with a groan (he is winded and sore, never silent and still).
		const int32 Beat = DragonPersonAnim::LyingBeat(In);
		if (Beat >= 0 && Beat != LastBeat && Dt > 0.f && Rec.Tier == 0) DragonHuntSfx::Groan(this, (Rec.PosM + FVector(0.0, 0.0, 0.4)) * DragonUnits::M);
		LastBeat = Beat;
		// A throw-netter with no net in hand during the encounter shows empty hands until he re-arms at the rack.
		if (Rec.Role == EHuntRole::ThrowNetter && Rec.ThrowNets <= 0
			&& (Rec.Duty == EHuntDuty::Approach || Rec.Duty == EHuntDuty::Hold || Rec.Duty == EHuntDuty::Rearm))
			Pose.bPropOut = false;
	}
	Body->ApplyPose(Pose, In);   // unchanged joints are skipped; the root's move is carried even when the pose waits

	// --- S4: a knocked man visibly breathes (IMPL_M2 §7) -----------------------------------------------
	if (St == EHuntState::Knocked && Dt > 0.f)
	{
		LyingS += Dt;
		BreathLo = FMath::Min(BreathLo, Pose.ChestScale);
		BreathHi = FMath::Max(BreathHi, Pose.ChestScale);
		if (LyingS >= 4.f)   // more than one 3.6 s breath
		{
			if (BreathHi - BreathLo < 0.02f && !bBreathFailed)
			{
				bBreathFailed = true;
				if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this))
					Hunt->SafetyFailed(TEXT("S4 breathing"), FString::Printf(TEXT("%s lying still: chest %.3f..%.3f over %.1f s"), *Rec.Id.ToString(), BreathLo, BreathHi, LyingS));
			}
			LyingS = 0.f;
			BreathLo = BreathHi = Pose.ChestScale;
		}
	}
	else
	{
		LyingS = 0.f;
		BreathLo = BreathHi = Pose.ChestScale;
	}

	LastInput = In;
	if (!bShown) { bShown = true; Body->SetVisible(true); }
	bFresh = false;
}
