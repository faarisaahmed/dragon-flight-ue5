#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonHound.generated.h"

class UPoseableMeshComponent;
class UMaterialInstanceDynamic;

/**
 * One of Gauti's elkhounds (ROADMAP M6; IMPL_M6 §3.4): the skinned elkhound built from scratch
 * (Tools/Hound/build_hound.py -> /Game/Hunt/Hound/SK_Elkhound, its own 33-bone skeleton), animated in code:
 * no clips, a procedural quadruped on a UPoseableMeshComponent (the dragon's own approach).
 *
 *   Gait      walk (4-beat lateral, duty 0.65), trot (diagonal pairs, 0.5), rotary gallop (0.3) blended by speed on
 *             one phase; each foot planted in stance and swung in an arc; two-bone IK (thigh-shin to the hock,
 *             upper arm-forearm to the wrist) in the sagittal plane, the stifle forward and the elbow back, paws
 *             flat on the ground under them (the terrain sampled per foot).
 *   Body      bob and pitch with the gait, the spine flexing in the gallop, the tail curl swaying.
 *   Head      sniff (nose to the ground, a quick working of the muzzle), bay (head up, the jaw opening on each
 *             bark), alert (head up, ears forward), looking toward a point across neck and head.
 *
 * The record (DragonCore::Hunt::Scent::Mind) is the hunt subsystem's; this is only its body. No collision, no
 * physics: a dog runs over the dragon's world, never into him (the bay holds 9-16 m off).
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonHound : public AActor
{
	GENERATED_BODY()

public:
	ADragonHound();

	struct FPose
	{
		FVector PosM = FVector::ZeroVector;     // the ground under its middle
		float YawRad = 0.f;
		float SpeedMS = 0.f;
		bool bSniff = false;
		bool bBay = false;
		bool bAlert = false;
		bool bLook = false;
		FVector LookAtM = FVector::ZeroVector;
	};

	/** Hríð (0, the leader, the biggest), Él (1, young, lighter coat), Þoka (2, the quiet one, darker). */
	void Setup(int32 Index, FName Name);
	/** Ground height in metres at (X, Y) metres, for the feet (the hunt's terrain). */
	void SetGround(TFunction<double(double, double)> InGround) { Ground = MoveTemp(InGround); }
	void ApplyPose(const FPose& Pose, float Dt);
	bool HasBody() const { return bRigOk; }
	FName GetHoundName() const { return HoundName; }
	/** Shots and the bench: how many bones the rig found (33 with the built mesh). */
	int32 GetBoneCount() const { return Bones.Num(); }

	UPROPERTY(VisibleAnywhere, Category = "Hound") TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere, Category = "Hound") TObjectPtr<UPoseableMeshComponent> Mesh;

private:
	bool BindRig();
	void Solve(const FPose& P, float Dt);

	FName HoundName;
	int32 Index = 0;
	float Scale = 1.f;
	bool bRigTried = false, bRigOk = false;
	TFunction<double(double, double)> Ground;
	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> Coat;

	// the rig (component space, from the reference pose)
	TArray<FName> Bones;
	TArray<int32> Parent;
	TArray<FTransform> RefLocal, RefCS;
	TArray<FTransform> Local, CS;
	FVector Fwd = FVector::ForwardVector, Up = FVector::UpVector, Left = FVector::RightVector;
	int32 BPelvis = INDEX_NONE, BSpine1 = INDEX_NONE, BSpine2 = INDEX_NONE, BChest = INDEX_NONE, BNeck1 = INDEX_NONE, BNeck2 = INDEX_NONE;
	int32 BHead = INDEX_NONE, BJaw = INDEX_NONE, BTail[4] = { INDEX_NONE, INDEX_NONE, INDEX_NONE, INDEX_NONE };
	int32 BEar[2] = { INDEX_NONE, INDEX_NONE };
	// legs: 0 LF, 1 RF, 2 LH, 3 RH: upper, lower, foot (hand/foot), toe
	int32 BLeg[4][4];
	float CmPerM = 100.f;

	// state
	float Phase = 0.f;
	float SpeedSm = 0.f;
	float SniffW = 0.f, BayW = 0.f, AlertW = 0.f;
	float BarkT = 0.f, BarkNext = 0.6f, JawOpen = 0.f;
	float NoseT = 0.f;
	float LookYaw = 0.f;
	double Time = 0.0;
};
