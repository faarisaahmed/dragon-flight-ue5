#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonFalcon.generated.h"

class UPoseableMeshComponent;
class UStaticMeshComponent;

/**
 * A gyrfalcon (ROADMAP M6 "Gyrfalcon spotters (rigged bird, also the sea-eagle base)"; IMPL_M6 §12): the white
 * gyrfalcon built from scratch (Tools/Falcon/build_falcon.py -> /Game/Hunt/Falcon/SK_Gyrfalcon, its own 21-bone
 * skeleton, modelled wings spread), animated in code on a UPoseableMeshComponent (the hound's approach):
 *
 *   Flap      a falcon's quick, shallow, stiff-winged beat (4.5 beats a second at full effort, 2.8 cruising): the
 *             humerus drives, the forearm, hand and primaries follow a little later (the wave out along the wing),
 *             the downstroke longer than the upstroke, the hand swept back a touch on the upstroke
 *   Glide     the wings held in a slight dihedral, the hand flexing with the air; the tail fanned in a turn
 *   Stoop     the wings drawn back toward the body (the arm swept, the hand folded back), the tail closed
 *   Body      pitched by the climb, banked into the circle; the head held level and turned toward what she watches
 *
 * Perched (on a block, on the austringer's fist) she is the static gyrfalcon_perched mesh (the same plumage). The
 * record (DragonCore::Hunt::Falcon::Mind) is the hunt subsystem's; this is only her body. No collision.
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonFalcon : public AActor
{
	GENERATED_BODY()

public:
	ADragonFalcon();

	struct FPose
	{
		FVector PosM = FVector::ZeroVector;
		FVector VelM = FVector::ZeroVector;
		float Bank = 0.f;          // radians, + = right wing down
		bool bFlap = true;
		bool bPerched = false;     // on the fist / block: the perched mesh
		float PerchYawDeg = 0.f;
		FVector LookAtM = FVector::ZeroVector;
		bool bLook = false;
	};

	void Setup(FName Id);
	void ApplyPose(const FPose& P, float Dt);
	bool HasBody() const { return bRigOk; }
	int32 GetBoneCount() const { return Bones.Num(); }

	UPROPERTY(VisibleAnywhere, Category = "Falcon") TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere, Category = "Falcon") TObjectPtr<UPoseableMeshComponent> Mesh;
	UPROPERTY(VisibleAnywhere, Category = "Falcon") TObjectPtr<UStaticMeshComponent> Perched;

private:
	bool BindRig();
	void Solve(const FPose& P, float Dt);

	FName FalconId;
	bool bRigTried = false, bRigOk = false;
	TArray<FName> Bones;
	TArray<int32> Parent;
	TArray<FTransform> RefLocal, RefCS, Local, CS;
	FVector Fwd = FVector::ForwardVector, Left = FVector::RightVector, Up = FVector::UpVector;
	float CmPerM = 100.f;
	int32 BRoot = INDEX_NONE, BPelvis = INDEX_NONE, BChest = INDEX_NONE, BNeck = INDEX_NONE, BHead = INDEX_NONE;
	int32 BTail[2] = { INDEX_NONE, INDEX_NONE };
	int32 BWing[2][4];      // [side l, r][humerus, forearm, hand, primaries]
	int32 BLeg[2][2];       // [side][thigh, foot]
	float Phase = 0.f;
	float FlapW = 0.f, StoopW = 0.f, Effort = 0.f;
	float PitchSm = 0.f, BankSm = 0.f, YawSm = 0.f;
	bool bYawInit = false;
	double Time = 0.0;
};
