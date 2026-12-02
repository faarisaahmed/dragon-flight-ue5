#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "BonePose.h"
#include "DragonPersonAnimInstance.generated.h"

class UAnimSequence;

/**
 * THE SKELETAL PEOPLE'S ANIMATION (IMPL_People2 §5): a native UAnimInstance with no Blueprint and no anim
 * graph. FDragonSkeletalBody (game thread) decides WHAT plays (the recipe below: up to six weighted clip
 * samples with their times, an aim layer, the IK targets) from the hunt record; the proxy (a worker thread,
 * parallel animation evaluation) does HOW: samples and blends the sequences, removes or carries root
 * motion, dead-blends across transitions (inertialization), then in component space stride-warps, plants
 * and locks the feet on the ground, pulls the off hand onto a two-handed prop, turns head and chest to
 * the look target and layers the pointing aim.
 *
 * Root motion is never extracted: the record moves the actor (C24, no CMC). Locomotion loops play with
 * their root held (strip); baked one-shots keep their root track (a fall travels, a turn turns) and their
 * end delta is carried into what follows (Carry) so chained clips meet.
 */

enum class EDragonRootMode : uint8 { Strip, Keep };

/** One weighted clip sample. */
struct FDragonPoseSample
{
	int32 Clip = INDEX_NONE;        // FDragonPeopleLibrary clip index
	float Time = 0.f;               // seconds into the clip
	float Weight = 0.f;
	EDragonRootMode Root = EDragonRootMode::Strip;
	FTransform Carry = FTransform::Identity;   // component space, applied after the clip's root delta
	bool bLoop = true;
};

/** A hand pulled to a target by two-bone IK. */
struct FDragonHandIK
{
	float Weight = 0.f;
	FVector TargetCS = FVector::ZeroVector;    // used when !bFromProp
	bool bFromProp = false;                    // the grip on the other hand's prop (computed in the proxy)
};

/** A two-handed prop's frame, for the off hand's grip (computed in the proxy from the evaluated pose). */
struct FDragonPropFrame
{
	bool bActive = false;
	int32 Hand = 1;                 // the hand that holds it
	bool bTrack = false;            // root-space track (TrackRoot) or the hand socket (Rel)
	FTransform Rel;                 // prop relative to the hand bone (socket * rel_to_socket)
	FTransform TrackRoot;           // prop in root space at this sample time
	float GripOtherCm = 0.f;        // the other hand's grip along the prop's +X axis (cm)
	FVector GripAxisCS = FVector::XAxisVector;  // the prop frame's +X in its local UE coordinates
};

/** Everything the proxy needs for one evaluation (copied on the game thread in PreUpdate). */
struct FDragonPersonAnimFrame
{
	static constexpr int32 MaxSamples = 6;
	FDragonPoseSample Samples[MaxSamples];
	int32 NumSamples = 0;

	// the pointing aim layer (point_aim's grid poses over the upper body)
	int32 AimClip = INDEX_NONE;
	float AimTimes[4] = {};
	float AimWeights[4] = {};
	float AimLayer = 0.f;

	// a transition this frame: dead-blend from the last output over this many seconds
	uint32 TransitionId = 0;
	float TransitionS = 0.3f;

	// locomotion
	float StrideWarp = 1.f;
	float LeanFwdRad = 0.f;         // acceleration lean (+ forward)
	float LeanSideRad = 0.f;        // turning bank (+ toward the character's left)

	// feet
	bool bFootIK = false;
	bool bFootLock = false;
	bool bSettleSteps = false;      // a small turn debt settling: locks let go early, one foot at a time, as little steps
	float Contact[2] = { 0.f, 0.f };          // blended planted weight per foot (0 left, 1 right)
	FVector GroundCS[2] = { FVector::ZeroVector, FVector::ZeroVector };   // ground under each foot (component space)
	FVector NormalCS[2] = { FVector::UpVector, FVector::UpVector };
	float PelvisMaxDropCm = 35.f;

	// hands and props
	FDragonHandIK Hands[2];
	FDragonPropFrame Prop;

	// look
	float LookWeight = 0.f;
	FVector LookTargetCS = FVector::ZeroVector;
	float LookYawLimitDeg = 70.f;
	float LookPitchUpDeg = 40.f, LookPitchDownDeg = 20.f;

	float DeltaS = 0.f;             // real seconds since the last EVALUATION (the anim instance accumulates the
	                                // body's per-frame deltas across URO-skipped / off-screen frames)
	bool bReset = false;            // a fresh bind: no blend, no springs, no locks carried over
};

/** The proxy's bone indices (compact pose) for the bones the controls touch, rebuilt when the container changes. */
struct FDragonPersonAnimBones
{
	uint16 Serial = 0xFFFF;
	int32 NumBones = -1;
	FCompactPoseBoneIndex Root{ INDEX_NONE }, Pelvis{ INDEX_NONE }, Spine1{ INDEX_NONE }, Spine2{ INDEX_NONE }, Spine3{ INDEX_NONE }, Neck{ INDEX_NONE }, Head{ INDEX_NONE };
	FCompactPoseBoneIndex Thigh[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
	FCompactPoseBoneIndex Calf[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
	FCompactPoseBoneIndex Foot[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
	FCompactPoseBoneIndex Ball[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
	FCompactPoseBoneIndex Upper[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
	FCompactPoseBoneIndex Lower[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
	FCompactPoseBoneIndex Hand[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
	TArray<float> AimMask;      // per compact bone: the aim layer's weight (spine up and the right arm)
	FTransform RefRoot;
	FVector HeadFwdLocal = FVector::ForwardVector;
	float FootHeightCm[2] = { 8.f, 8.f };   // the ankle's height above the sole in the reference pose
};

USTRUCT()
struct DRAGONFLIGHT_API FDragonPersonAnimProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()

	FDragonPersonAnimProxy() = default;
	explicit FDragonPersonAnimProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

	FDragonPersonAnimFrame Frame;

protected:
	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual bool Evaluate(FPoseContext& Output) override;

private:
	FDragonPersonAnimBones B;

	// dead blending (inertialization)
	TArray<FTransform> Prev, PrevPrev, Src;
	TArray<FVector> SrcLinVel, SrcAngVel;
	uint32 LastTransition = 0;
	float BlendT = 1e9f, BlendDur = 0.3f;
	float PrevDt = 1.f / 30.f;
	bool bHavePrev = false;

	// foot locks (world space) and the pelvis spring
	bool bLocked[2] = { false, false };
	FVector LockWorld[2];
	FVector ReleaseOffset[2] = { FVector::ZeroVector, FVector::ZeroVector };
	float ReleaseT[2] = { 1.f, 1.f };
	float ReleaseDur[2] = { 0.15f, 0.15f };
	float ReleaseLift[2] = { 0.f, 0.f };    // cm: a settle step lifts the foot on an arc while it moves
	FVector LastCompLoc = FVector::ZeroVector;
	bool bHaveCompLoc = false;
	float PelvisOff = 0.f, PelvisVel = 0.f;

	/** (Not CacheBones: that is the base proxy's virtual, and an overload would hide it.) */
	void CacheOurBones(const FBoneContainer& Bc);
	void SampleBase(FPoseContext& Output);
	void LayerAim(FPoseContext& Output);
	void DeadBlend(FPoseContext& Output, float Dt);
	void SolveLegs(FCSPose<FCompactPose>& CS, float Dt);
	void SolveHands(FCSPose<FCompactPose>& CS);
	void SolveLook(FCSPose<FCompactPose>& CS);
	void SolveLean(FCSPose<FCompactPose>& CS);
};

UCLASS(Transient, NotBlueprintable)
class DRAGONFLIGHT_API UDragonPersonAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	UDragonPersonAnimInstance();
	/** The body's recipe for the next evaluation (game thread; the proxy copies it in PreUpdate). Frames that
	 *  are never evaluated (URO frame skipping, off screen) still count: their real time accumulates into the
	 *  next evaluated frame's DeltaS, and a reset (a fresh bind) is kept until one consumes it. */
	void SetFrame(const FDragonPersonAnimFrame& InFrame)
	{
		const float Acc = PendingDtAcc + InFrame.DeltaS;
		const bool bAnyReset = bPendingReset || InFrame.bReset;
		Pending = InFrame;
		PendingDtAcc = InFrame.bReset ? 0.f : Acc;
		bPendingReset = bAnyReset;
	}

protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FDragonPersonAnimProxy(this); }
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override { delete static_cast<FDragonPersonAnimProxy*>(InProxy); }

private:
	friend struct FDragonPersonAnimProxy;
	FDragonPersonAnimFrame Pending;
	float PendingDtAcc = 0.f;
	bool bPendingReset = false;
};
