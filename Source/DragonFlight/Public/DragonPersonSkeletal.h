#pragma once

#include "CoreMinimal.h"
#include "DragonPerson.h"
#include "DragonPersonAnimInstance.h"
#include "DragonPeopleLibrary.h"

class USkeletalMeshComponent;
class UStaticMeshComponent;
class UMaterialInstanceDynamic;

/**
 * THE SKELETAL BODY (IMPL_People2 §5): a real human mesh (Data/People, MakeHuman/MPFB bodies dressed to
 * STORY_BIBLE §6.3) playing recorded human motion (CMU, ACCAD, 100STYLE) behind the same IDragonPersonBody
 * seam as M2's rigid silhouette. M7 swaps the mesh for a MetaHuman on the same clip library (§9).
 *
 * The body is the game-thread half: every frame it turns the record (FPersonAnimInput) into a recipe for
 * UDragonPersonAnimInstance's worker-thread proxy (which clips, at what times and weights, the IK targets)
 * and places the hand props on the evaluated pose. It never moves the actor (the record does) and never
 * simulates physics (STORY_BIBLE §2.1: no ragdoll); its meshes never collide (C9).
 *
 * Per frame on the game thread: a handful of table lookups, 0-6 HeightAt for the feet (tier A near), 0-3
 * prop transforms. Significance (§7): near tier A gets every control; far tier A drops the foot locks, the
 * lean and the cord; tier B no IK at all and URO frame skipping; off screen no pose update (visibility
 * based tick) and no ground queries.
 */
class DRAGONFLIGHT_API FDragonSkeletalBody final : public IDragonPersonBody
{
public:
	/** True when the people data and this body's mesh are loaded (else the actor keeps the rigid body). */
	static bool CanUse(FName BodyId);

	explicit FDragonSkeletalBody(FName InBodyId) : BodyId(InBodyId) {}

	/** Game-thread milliseconds spent in every skeletal body's ApplyPose since the last call, and how many
	 *  calls (the bench's peopleGT line: IMPL_People2 §7). */
	static double ConsumeFrameMs(int32* OutCalls = nullptr);
	FName GetBodyId() const { return BodyId; }

	virtual void Build(ADragonPerson& Owner, const FDragonPersonKit& Kit) override;
	virtual void ApplyPose(const FDragonPersonPose& Pose, const FPersonAnimInput& In) override;
	virtual void SetTier(int32 Tier) override;
	virtual void SetVisible(bool bVisible) override;
	virtual bool GetJointM(EPersonJoint Joint, FVector& OutM) const override;
	virtual void SetProp(EPersonSlot Slot, FName Mesh) override;

private:
	enum class EMode : uint8 { None, Idle, Loco, Loop, OneShot, Down, Turn };

	// --- components (owned by the actor: ADragonPerson::BodyMesh / BodyProps) ---
	TWeakObjectPtr<ADragonPerson> Owner;
	TWeakObjectPtr<USkeletalMeshComponent> Mesh;
	TWeakObjectPtr<UStaticMeshComponent> PropComp[2];
	TWeakObjectPtr<UStaticMeshComponent> CordComp;
	TArray<TWeakObjectPtr<UMaterialInstanceDynamic>> Tints;
	FName BodyId;
	const FPeopleBody* B = nullptr;
	FDragonPersonKit Kit;
	float Scale = 1.f;
	float MeshYawDeg = -90.f;
	int32 Tier = 0;
	int32 Significance = 0;         // 0 full, 1 lean, 2 none (see the header comment)
	int32 RootBoneIndex = 0;
	FTransform RefRootCS;
	FName PropShown[2];             // the prop mesh id on each hand (None = hidden)
	bool bTorch = false;
	float BoundsScale = 1.f;        // 2 while down: a lying man reaches well outside the standing bounds
	/** The last procedural pose (ADragonPerson still evaluates it): the gameplay joints are M2's rigid
	 *  joints computed from it, so where a net leaves the hand never depends on rendering (GetJointM). */
	FDragonPersonPose LastPose;
	bool bHavePose = false;

	// --- the director ---
	EMode Mode = EMode::None;
	FName Clip;                     // the main clip (the mode's)
	bool bClipFidget = false;       // Clip is a fidget_* / stagger_* (set by EnterMode: no per-frame FString)
	bool bClipStagger = false;
	float ClipT = 0.f;              // seconds into it (one-shots, turns, local loops)
	float ModeT = 0.f;              // hunt seconds in this mode
	uint32 TransitionId = 0;
	float TransitionS = 0.3f;
	double LastHuntTime = -1.0;
	FTransform Carry = FTransform::Identity;     // component space (chained one-shots; turn debt)
	FQuat LastMeshWorldRot = FQuat::Identity;
	bool bFresh = true;
	int32 Entries = 0;              // mode entries (a new random idle start each time)
	float NextFidgetS = 12.f;
	float IdleS = 0.f;

	// locomotion
	double S = 0.0;                 // step phase
	int32 Gait = 0;
	int32 PrevGait = -1;
	float GaitFade = 1.f;
	float SpeedSm = 0.f;
	float PrevSpeed = 0.f;
	float LeanFwd = 0.f, LeanSide = 0.f;
	float StoppingS = -1.f;         // >= 0: finishing the step after the record stopped
	FName LocoFixed;                // a fixed-gait clip (carry, creep, the role's own walk)

	// knock-down
	TArray<DragonPeopleLogic::FKnockStep, TInlineAllocator<8>> Knock;
	FTransform KnockCarry0 = FTransform::Identity;
	float KnockTotal = 0.f;
	int32 KnockSeg = -1;
	uint32 KnockCount = 0;
	float CastPreRollS = 0.f;

	// look and aim (smoothed)
	FVector LookDirW = FVector::ForwardVector;
	float LookW = 0.f;
	float AimLayer = 0.f;

	FDragonPersonAnimFrame F;       // the recipe being built

	// --- steps ---
	void EnsureComponents(ADragonPerson& O);
	void ApplyTint();
	void Decide(const FDragonPersonPose& Pose, const FPersonAnimInput& In, float HuntDt, float RealDt);
	void EnterMode(EMode M, FName InClip, float BlendS);
	void BuildLoco(const FPersonAnimInput& In, float HuntDt, float RealDt);
	void BuildDown(const FPersonAnimInput& In);
	void AddSample(FName InClip, float T, float W, bool bKeepRoot, const FTransform& InCarry);
	void BuildAim(const FPersonAnimInput& In, float RealDt);
	void Ground();
	void Look(const FPersonAnimInput& In, float RealDt);
	void Props(const FDragonPersonPose& Pose, const FPersonAnimInput& In);
	void DecayCarry(float Dt, float MetresPerS, float DegPerS);
	void AbsorbActorTurn(bool bLive);
	/** The mesh's world rotation without the down tilt: the actor's yaw times the mesh yaw (the turn debt). */
	FQuat UprightMeshQuat() const;
	/** M2's rigid joint (DragonPerson.cpp JointDefs and FDragonRigidBody::ApplyPose) from LastPose, in metres. */
	bool RigidJointM(EPersonJoint Joint, FVector& OutM) const;
	/** Is this an act that faces its target (not a fidget, not a turn)? */
	static bool IsActMode(EMode M) { return M == EMode::OneShot || M == EMode::Loop; }
	FName RoleClip(const TCHAR* Key, const TCHAR* Fallback) const;
	float LoopTime(FName InClip, double HuntTime) const;
	float SeedF(uint32 Salt) const;
};

/** ADragonPerson creates its skeletal body through this (DragonPerson.h cannot include this header). */
DRAGONFLIGHT_API TUniquePtr<IDragonPersonBody> MakeDragonSkeletalBody(FName BodyId);
