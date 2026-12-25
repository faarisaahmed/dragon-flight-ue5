#include "DragonPersonAnimInstance.h"
#include "DragonCompiler.h"
#include "DragonPeopleLibrary.h"
#include "Animation/AnimNodeBase.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "AnimationRuntime.h"
#include "BonePose.h"
#include "TwoBoneIK.h"

// The skeletal people's evaluation (IMPL_People2 §5). Runs on an animation worker thread: it reads only
// its own copy of the frame recipe (Frame, copied in PreUpdate on the game thread), the library's
// read-only data and the sequences the library keeps loaded. No UObject is touched here except the
// sequences' const sampling. Order:
//   1 sample and blend the recipe's clips (normalised pairwise blend), root held or carried
//   2 the pointing aim layer (point_aim's grid poses over the spine and right arm)
//   3 dead blending across a transition (the last output extrapolated with decaying velocity, blended
//     into the new pose over TransitionS: inertialization without an anim graph)
//   4 in component space: lean, stride warp + feet on the ground + foot locks + pelvis, hands, look

namespace
{
	constexpr float BlendHalfLife = 0.08f;          // s: how fast the extrapolated velocity dies (dead blending)
	constexpr float LockReleaseS = 0.15f;           // s: a released foot lock eases back to the animation
	constexpr float LockDriftCm = 20.f;             // a lock that drifts this far from the animated foot lets go
	constexpr float SettleDriftCm = 7.f;            // settling a small turn: a foot steps once it is this far off
	constexpr float SettleStepS = 0.32f;            // ... over this long (a real small step's swing)
	constexpr float SettleLiftCm = 5.f;             // ... with the foot lifted this high mid-step
	constexpr float TeleportCm = 100.f;             // the component jumped (staging, a camp reset): no lock carries over
	constexpr float PlantLiftCm = 4.0f;             // ball higher than its rest by this: the foot is leaving (toe-off)

	float Smooth01(float X) { X = FMath::Clamp(X, 0.f, 1.f); return X * X * (3.f - 2.f * X); }

	FCompactPoseBoneIndex BoneIx(const FBoneContainer& Bc, const TCHAR* Name)
	{
		const int32 Mesh = Bc.GetPoseBoneIndexForBoneName(FName(Name));
		return Mesh == INDEX_NONE ? FCompactPoseBoneIndex(INDEX_NONE) : Bc.MakeCompactPoseIndex(FMeshPoseBoneIndex(Mesh));
	}

	/** The angular velocity (rad/s, axis * angle) that takes A to B in Dt. */
	FVector AngVel(const FQuat& A, const FQuat& B, float Dt)
	{
		FQuat D = B * A.Inverse();
		D.EnforceShortestArcWith(FQuat::Identity);
		FVector Axis;
		float Angle;
		D.ToAxisAndAngle(Axis, Angle);
		return Dt > 1e-5f ? Axis * (Angle / Dt) : FVector::ZeroVector;
	}

	FQuat FromAngVel(const FVector& W, float S)
	{
		const float A = W.Size() * S;
		return A > 1e-6f ? FQuat(W.GetSafeNormal(), A) : FQuat::Identity;
	}

	/** Yaw and pitch of V in the frame (Fwd, Left = Up x Fwd, Up). */
	void YawPitch(const FVector& V, const FVector& Fwd, const FVector& Up, float& Yaw, float& Pitch)
	{
		const FVector Left = FVector::CrossProduct(Up, Fwd);
		const float F = FVector::DotProduct(V, Fwd), L = FVector::DotProduct(V, Left), U = FVector::DotProduct(V, Up);
		Yaw = FMath::Atan2(L, F);
		Pitch = FMath::Atan2(U, FMath::Sqrt(F * F + L * L));
	}
}

UDragonPersonAnimInstance::UDragonPersonAnimInstance()
{
	// All the work is the proxy's (worker thread). No root motion: the hunt record moves the actor.
	bUseMultiThreadedAnimationUpdate = true;
	RootMotionMode = ERootMotionMode::IgnoreRootMotion;
}

void FDragonPersonAnimProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	if (UDragonPersonAnimInstance* I = Cast<UDragonPersonAnimInstance>(InAnimInstance))
	{
		// (game thread) the recipe, with the real time since the last evaluation and any pending reset
		Frame = I->Pending;
		Frame.DeltaS = I->PendingDtAcc;
		Frame.bReset = I->bPendingReset;
		I->PendingDtAcc = 0.f;
		I->bPendingReset = false;
	}
}

void FDragonPersonAnimProxy::CacheOurBones(const FBoneContainer& Bc)
{
	if (B.Serial == Bc.GetSerialNumber() && B.NumBones == Bc.GetCompactPoseNumBones()) return;
	B.Serial = Bc.GetSerialNumber();
	B.NumBones = Bc.GetCompactPoseNumBones();
	// the Root bone by name (an FBX import can add a node above it); the compact root otherwise
	B.Root = BoneIx(Bc, TEXT("Root"));
	if (B.Root.GetInt() == INDEX_NONE) B.Root = FCompactPoseBoneIndex(0);
	B.Pelvis = BoneIx(Bc, TEXT("pelvis"));
	B.Spine1 = BoneIx(Bc, TEXT("spine_01"));
	B.Spine2 = BoneIx(Bc, TEXT("spine_02"));
	B.Spine3 = BoneIx(Bc, TEXT("spine_03"));
	B.Neck = BoneIx(Bc, TEXT("neck_01"));
	B.Head = BoneIx(Bc, TEXT("head"));
	const TCHAR* const S[2] = { TEXT("_l"), TEXT("_r") };
	for (int32 i = 0; i < 2; ++i)
	{
		B.Thigh[i] = BoneIx(Bc, *(FString(TEXT("thigh")) + S[i]));
		B.Calf[i] = BoneIx(Bc, *(FString(TEXT("calf")) + S[i]));
		B.Foot[i] = BoneIx(Bc, *(FString(TEXT("foot")) + S[i]));
		B.Ball[i] = BoneIx(Bc, *(FString(TEXT("ball")) + S[i]));
		B.Upper[i] = BoneIx(Bc, *(FString(TEXT("upperarm")) + S[i]));
		B.Lower[i] = BoneIx(Bc, *(FString(TEXT("lowerarm")) + S[i]));
		B.Hand[i] = BoneIx(Bc, *(FString(TEXT("hand")) + S[i]));
	}
	// The aim layer: spine_02 up (spine_01 half), the neck and head, and the whole right arm.
	const FReferenceSkeleton& Ref = Bc.GetReferenceSkeleton();
	B.AimMask.SetNumZeroed(B.NumBones);
	for (int32 c = 0; c < B.NumBones; ++c)
	{
		const FMeshPoseBoneIndex Mi = Bc.MakeMeshPoseIndex(FCompactPoseBoneIndex(c));
		const FString N = Ref.IsValidIndex(Mi.GetInt()) ? Ref.GetBoneName(Mi.GetInt()).ToString() : FString();
		float W = 0.f;
		if (N == TEXT("spine_01")) W = 0.5f;
		else if (N == TEXT("spine_02") || N == TEXT("spine_03") || N == TEXT("neck_01") || N == TEXT("head")) W = 1.f;
		else if (N.EndsWith(TEXT("_r")) && !N.StartsWith(TEXT("thigh")) && !N.StartsWith(TEXT("calf")) && !N.StartsWith(TEXT("foot")) && !N.StartsWith(TEXT("ball"))) W = 1.f;
		B.AimMask[c] = W;
	}
	// The reference pose in component space: the root, the head's forward axis, the ankles' height.
	FCompactPose RefPose;
	RefPose.SetBoneContainer(&Bc);
	RefPose.ResetToRefPose();
	B.RefRoot = RefPose[B.Root];
	FCSPose<FCompactPose> CS;
	CS.InitPose(RefPose);
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	if (B.Head.GetInt() != INDEX_NONE) B.HeadFwdLocal = CS.GetComponentSpaceTransform(B.Head).InverseTransformVectorNoScale(L.FwdCS()).GetSafeNormal();
	for (int32 i = 0; i < 2; ++i)
		if (B.Foot[i].GetInt() != INDEX_NONE) B.FootHeightCm[i] = FVector::DotProduct(CS.GetComponentSpaceTransform(B.Foot[i]).GetLocation(), L.UpCS());
	// a new bone layout: nothing to blend from
	bHavePrev = false;
	BlendT = 1e9f;
	bLocked[0] = bLocked[1] = false;
}

bool FDragonPersonAnimProxy::Evaluate(FPoseContext& Output)
{
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	if (!L.IsReady() || Frame.NumSamples == 0) { Output.ResetToRefPose(); return true; }
	const FBoneContainer& Bc = Output.Pose.GetBoneContainer();
	CacheOurBones(Bc);
	const float Dt = FMath::Clamp(Frame.DeltaS, 0.f, 0.1f);
	if (Frame.bReset)
	{
		bHavePrev = false; BlendT = 1e9f; bLocked[0] = bLocked[1] = false; PelvisOff = PelvisVel = 0.f;
		bHaveCompLoc = false;
		for (int32 i = 0; i < 2; ++i) { ReleaseT[i] = ReleaseDur[i] = LockReleaseS; ReleaseOffset[i] = FVector::ZeroVector; ReleaseLift[i] = 0.f; }
	}

	SampleBase(Output);
	if (Frame.AimLayer > 0.f && Frame.AimClip != INDEX_NONE) LayerAim(Output);
	DeadBlend(Output, Dt);

	FCSPose<FCompactPose> CS;
	CS.InitPose(Output.Pose);
	SolveLean(CS);
	SolveLegs(CS, Dt);
	SolveHands(CS);
	SolveLook(CS);
	FCSPose<FCompactPose>::ConvertComponentPosesToLocalPoses(MoveTemp(CS), Output.Pose);
	return true;
}

void FDragonPersonAnimProxy::SampleBase(FPoseContext& Output)
{
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	float Acc = 0.f;
	bool bFirst = true;
	for (int32 s = 0; s < Frame.NumSamples; ++s)
	{
		const FDragonPoseSample& Sm = Frame.Samples[s];
		UAnimSequence* Seq = L.Sequence(Sm.Clip);
		if (!Seq || Sm.Weight <= 1e-4f) continue;
		FPoseContext P(this);
		FAnimationPoseData D(P);
		Seq->GetAnimationPose(D, FAnimExtractContext((double)Sm.Time, false, FDeltaTimeRecord(), Sm.bLoop));
		// Root: held at the reference (locomotion, idles) or the clip's own (baked one-shots), then carried.
		FTransform& Root = P.Pose[B.Root];
		Root = (Sm.Root == EDragonRootMode::Keep ? Root : B.RefRoot) * Sm.Carry;
		if (bFirst)
		{
			Output.Pose.CopyBonesFrom(P.Pose);
			Output.Curve.CopyFrom(P.Curve);
			Acc = Sm.Weight;
			bFirst = false;
			continue;
		}
		// normalised pairwise blend: the running result keeps Acc / (Acc + w)
		FAnimationPoseData OutD(Output);
		const FAnimationPoseData In(P);
		FAnimationRuntime::BlendTwoPosesTogetherInPlace(OutD, In, Acc / (Acc + Sm.Weight));
		Acc += Sm.Weight;
	}
	if (bFirst) Output.ResetToRefPose();
	else Output.Pose.NormalizeRotations();
}

void FDragonPersonAnimProxy::LayerAim(FPoseContext& Output)
{
	// The aim pose: point_aim's four nearest grid poses (bilinear weights from the body), blended.
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	UAnimSequence* Seq = L.Sequence(Frame.AimClip);
	if (!Seq) return;
	FPoseContext Aim(this);
	float Acc = 0.f;
	bool bFirst = true;
	for (int32 k = 0; k < 4; ++k)
	{
		if (Frame.AimWeights[k] <= 1e-4f) continue;
		FPoseContext P(this);
		FAnimationPoseData D(P);
		Seq->GetAnimationPose(D, FAnimExtractContext((double)Frame.AimTimes[k], false, FDeltaTimeRecord(), false));
		if (bFirst) { Aim.Pose.CopyBonesFrom(P.Pose); Acc = Frame.AimWeights[k]; bFirst = false; continue; }
		FAnimationPoseData AD(Aim);
		const FAnimationPoseData In(P);
		FAnimationRuntime::BlendTwoPosesTogetherInPlace(AD, In, Acc / (Acc + Frame.AimWeights[k]));
		Acc += Frame.AimWeights[k];
	}
	if (bFirst) return;
	// Layered per bone (local space) by the mask: the legs and the root stay the base pose's.
	for (const FCompactPoseBoneIndex I : Output.Pose.ForEachBoneIndex())
	{
		const float W = B.AimMask.IsValidIndex(I.GetInt()) ? B.AimMask[I.GetInt()] * Frame.AimLayer : 0.f;
		if (W > 1e-3f) Output.Pose[I].BlendWith(Aim.Pose[I], W);
	}
	Output.Pose.NormalizeRotations();
}

void FDragonPersonAnimProxy::DeadBlend(FPoseContext& Output, float Dt)
{
	const int32 N = Output.Pose.GetNumBones();
	if (Prev.Num() != N || PrevPrev.Num() != N) { bHavePrev = false; Prev.SetNum(N); PrevPrev.SetNum(N); }
	// A new transition: extrapolate from the last output with its velocity (Holden's dead blending).
	if (Frame.TransitionId != LastTransition)
	{
		LastTransition = Frame.TransitionId;
		if (bHavePrev && Frame.TransitionS > 0.f)
		{
			Src = Prev;
			SrcLinVel.SetNum(N);
			SrcAngVel.SetNum(N);
			for (int32 i = 0; i < N; ++i)
			{
				SrcLinVel[i] = (Prev[i].GetLocation() - PrevPrev[i].GetLocation()) / FMath::Max(PrevDt, 1e-3f);
				SrcAngVel[i] = AngVel(PrevPrev[i].GetRotation(), Prev[i].GetRotation(), PrevDt);
			}
			BlendT = 0.f;
			BlendDur = Frame.TransitionS;
		}
	}
	if (BlendT < BlendDur && Src.Num() == N)
	{
		const float K = FMath::Loge(2.f) / BlendHalfLife;
		const float Disp = (1.f - FMath::Exp(-K * BlendT)) / K;   // integral of the decaying velocity
		const float A = Smooth01(BlendT / BlendDur);
		for (int32 i = 0; i < N; ++i)
		{
			const FCompactPoseBoneIndex I(i);
			FTransform E(FromAngVel(SrcAngVel[i], Disp) * Src[i].GetRotation(), Src[i].GetLocation() + SrcLinVel[i] * Disp, Src[i].GetScale3D());
			E.BlendWith(Output.Pose[I], A);
			Output.Pose[I] = E;
		}
		Output.Pose.NormalizeRotations();
		BlendT += Dt;
	}
	// history (pre-IK: the controls are recomputed every frame and must not be extrapolated)
	if (Dt > 0.f || !bHavePrev)
	{
		for (int32 i = 0; i < N; ++i)
		{
			PrevPrev[i] = bHavePrev ? Prev[i] : Output.Pose[FCompactPoseBoneIndex(i)];
			Prev[i] = Output.Pose[FCompactPoseBoneIndex(i)];
		}
		PrevDt = Dt > 0.f ? Dt : PrevDt;
		bHavePrev = true;
	}
}

void FDragonPersonAnimProxy::SolveLean(FCSPose<FCompactPose>& CS)
{
	if (B.Spine1.GetInt() == INDEX_NONE || (FMath::Abs(Frame.LeanFwdRad) < 1e-3f && FMath::Abs(Frame.LeanSideRad) < 1e-3f)) return;
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const FVector Fwd = L.FwdCS(), Up = L.UpCS();
	// About Fwd x Up a positive angle tips Up toward -Fwd (back), about Fwd toward the right: both negated.
	const FVector Lat = FVector::CrossProduct(Fwd, Up);
	FTransform T = CS.GetComponentSpaceTransform(B.Spine1);
	T.SetRotation(FQuat(Lat, -Frame.LeanFwdRad) * FQuat(Fwd, -Frame.LeanSideRad) * T.GetRotation());
	const FBoneTransform Bt(B.Spine1, T);
	CS.LocalBlendCSBoneTransforms(TConstArrayView<FBoneTransform>(&Bt, 1), 1.f);
}

void FDragonPersonAnimProxy::SolveLegs(FCSPose<FCompactPose>& CS, float Dt)
{
	if (!Frame.bFootIK || B.Pelvis.GetInt() == INDEX_NONE) { bLocked[0] = bLocked[1] = false; return; }
	for (int32 i = 0; i < 2; ++i)
		if (B.Thigh[i].GetInt() == INDEX_NONE || B.Calf[i].GetInt() == INDEX_NONE || B.Foot[i].GetInt() == INDEX_NONE) return;
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const FVector Up = L.UpCS(), Fwd = L.FwdCS();
	const FTransform& CompTM = GetComponentTransform();
	const FVector PelvisLoc = CS.GetComponentSpaceTransform(B.Pelvis).GetLocation();

	// 1 targets: stride warp (along the travel, about the pelvis), then lifted onto the ground under each
	// foot (the animation's ground is the component's z = 0 plane: the actor stands on the record's point)
	FVector Target[2];
	float GroundZ[2], Plant[2];
	for (int32 i = 0; i < 2; ++i)
	{
		FVector A = CS.GetComponentSpaceTransform(B.Foot[i]).GetLocation();
		if (!FMath::IsNearlyEqual(Frame.StrideWarp, 1.f))
		{
			const float Along = FVector::DotProduct(A - PelvisLoc, Fwd);
			A += Fwd * (Along * (Frame.StrideWarp - 1.f));
		}
		GroundZ[i] = FVector::DotProduct(Frame.GroundCS[i], Up);
		Target[i] = A + Up * GroundZ[i];
		// planted: the clip says so AND the foot is FLAT (ankle and ball both down). The lock pins the
		// ankle, which is only still while the foot is flat: from heel-off the ankle rolls forward about the
		// ball (5-10 cm), and from heel strike the ball swings down about the heel, so a lock held through
		// either would drag the foot back and pop at the 20 cm release (the jog's and run_f's contact spans
		// include such toe-off frames: Staging/People/sim/jog_side_feet.png). Released early, the lock
		// eases out from a small offset instead.
		float Lift = FVector::DotProduct(A, Up) - B.FootHeightCm[i];
		if (B.Ball[i].GetInt() != INDEX_NONE) Lift = FMath::Max(Lift, FVector::DotProduct(CS.GetComponentSpaceTransform(B.Ball[i]).GetLocation(), Up) - 2.f);
		Plant[i] = (Frame.Contact[i] > 0.5f && Lift < PlantLiftCm) ? 1.f : 0.f;
	}
	// 2 locks: a planted foot keeps its world position until the clip lifts it (or it drifts too far)
	// A jump of the component (StagePerson, ResetCamp, a shove's snap) is not a drift: drop every lock and
	// release, or the leg would reach metres back toward the old spot.
	{
		const FVector CompLoc = CompTM.GetLocation();
		if (bHaveCompLoc && FVector::DistSquared(CompLoc, LastCompLoc) > TeleportCm * TeleportCm)
			for (int32 i = 0; i < 2; ++i) { bLocked[i] = false; ReleaseT[i] = ReleaseDur[i] = LockReleaseS; ReleaseOffset[i] = FVector::ZeroVector; }
		LastCompLoc = CompLoc;
		bHaveCompLoc = true;
	}
	for (int32 i = 0; i < 2; ++i)
	{
		const bool bWant = Frame.bFootLock && Plant[i] > 0.5f;
		const bool bOtherStepping = !bLocked[1 - i] && ReleaseT[1 - i] < ReleaseDur[1 - i] && ReleaseLift[1 - i] > 0.f;
		if (bWant && !bLocked[i] && !(ReleaseT[i] < ReleaseDur[i] && ReleaseLift[i] > 0.f))
		{
			LockWorld[i] = CompTM.TransformPosition(Target[i]);
			bLocked[i] = true;
		}
		if (bLocked[i])
		{
			const FVector LockCS = CompTM.InverseTransformPosition(LockWorld[i]);
			FVector D = LockCS - Target[i];
			D -= Up * FVector::DotProduct(D, Up);   // horizontal only: the height follows the ground and the clip
			const float Dist = D.Size();
			// Settling a small turn, a foot that is SettleDriftCm off takes a little step to the animation
			// (lifted on an arc, ~0.3 s), one foot at a time: the other holds, up to the hard limit.
			const bool bStep = Frame.bSettleSteps && bWant && Dist > SettleDriftCm && !bOtherStepping;
			if (!bWant || Dist > LockDriftCm || bStep)
			{
				bLocked[i] = false;
				// never more than the drift limit (a lock can only be that far off; see the teleport above)
				ReleaseOffset[i] = Dist > LockDriftCm ? D * (LockDriftCm / Dist) : D;
				ReleaseT[i] = 0.f;
				ReleaseDur[i] = bStep ? SettleStepS : LockReleaseS;
				ReleaseLift[i] = bStep ? SettleLiftCm : 0.f;
			}
			else Target[i] += D;
		}
		if (!bLocked[i] && ReleaseT[i] < ReleaseDur[i])
		{
			const float A = ReleaseT[i] / ReleaseDur[i];
			Target[i] += ReleaseOffset[i] * (1.f - Smooth01(A));
			Target[i] += Up * (ReleaseLift[i] * FMath::Sin(PI * FMath::Clamp(A, 0.f, 1.f)));
			ReleaseT[i] += Dt;
		}
	}
	// 3 pelvis: down by the lower foot's ground (a man on a slope bends the downhill knee), sprung
	const float Want = FMath::Clamp(FMath::Min(GroundZ[0], GroundZ[1]), -Frame.PelvisMaxDropCm, 5.f);
	if (Frame.bReset || Dt <= 0.f) { PelvisOff = Want; PelvisVel = 0.f; }
	else
	{
		// critically damped spring (rad/s), stepped exactly: explicit Euler went unstable once W * Dt > 2 (a
		// 3 fps offscreen run, or the real time summed across skipped frames) and the pelvis flew off to inf
		const float W = 18.f;
		const float X0 = PelvisOff - Want, V0 = PelvisVel;
		const float E = FMath::Exp(-W * Dt), J = V0 + W * X0;
		PelvisOff = Want + (X0 + J * Dt) * E;
		PelvisVel = (V0 - W * J * Dt) * E;
	}
	if (!FMath::IsFinite(PelvisOff) || !FMath::IsFinite(PelvisVel)) { PelvisOff = Want; PelvisVel = 0.f; }
	{
		FTransform P = CS.GetComponentSpaceTransform(B.Pelvis);
		P.AddToTranslation(Up * PelvisOff);
		const FBoneTransform Bt(B.Pelvis, P);
		CS.LocalBlendCSBoneTransforms(TConstArrayView<FBoneTransform>(&Bt, 1), 1.f);
	}
	// 4 two-bone IK per leg, the knee kept in its animated plane; the planted foot turned onto the slope
	for (int32 i = 0; i < 2; ++i)
	{
		FTransform Hip = CS.GetComponentSpaceTransform(B.Thigh[i]);
		FTransform Knee = CS.GetComponentSpaceTransform(B.Calf[i]);
		FTransform Ank = CS.GetComponentSpaceTransform(B.Foot[i]);
		const FQuat AnkRot = Ank.GetRotation();
		const FVector Mid = (Hip.GetLocation() + Ank.GetLocation()) * 0.5f;
		FVector Pole = Knee.GetLocation() - Mid;
		if (Pole.SizeSquared() < 1.f) Pole = Fwd;
		const FVector JointTarget = Knee.GetLocation() + Pole.GetSafeNormal() * 40.f;
		AnimationCore::SolveTwoBoneIK(Hip, Knee, Ank, JointTarget, Target[i], false, 1.0, 1.0);
		const FVector N = Frame.NormalCS[i].GetSafeNormal();
		const FQuat Tilt = N.IsNearlyZero() ? FQuat::Identity : FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Up, N), Plant[i]);
		Ank.SetRotation(Tilt * AnkRot);
		FBoneTransform Bts[3] = { FBoneTransform(B.Thigh[i], Hip), FBoneTransform(B.Calf[i], Knee), FBoneTransform(B.Foot[i], Ank) };
		CS.LocalBlendCSBoneTransforms(TConstArrayView<FBoneTransform>(Bts, 3), 1.f);
	}
}

void FDragonPersonAnimProxy::SolveHands(FCSPose<FCompactPose>& CS)
{
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	for (int32 h = 0; h < 2; ++h)
	{
		const FDragonHandIK& IK = Frame.Hands[h];
		if (IK.Weight <= 1e-3f || B.Upper[h].GetInt() == INDEX_NONE || B.Lower[h].GetInt() == INDEX_NONE || B.Hand[h].GetInt() == INDEX_NONE) continue;
		FVector Target = IK.TargetCS;
		if (IK.bFromProp)
		{
			const FDragonPropFrame& P = Frame.Prop;
			if (!P.bActive || P.Hand == h || B.Hand[P.Hand].GetInt() == INDEX_NONE) continue;
			// the prop where the evaluated pose has it: on the holding hand, or on its root-space track
			const FTransform PropCS = P.bTrack
				? P.TrackRoot * B.RefRoot.Inverse() * CS.GetComponentSpaceTransform(B.Root)
				: P.Rel * CS.GetComponentSpaceTransform(B.Hand[P.Hand]);
			Target = PropCS.TransformPosition(P.GripAxisCS * P.GripOtherCm);
		}
		FTransform Sh = CS.GetComponentSpaceTransform(B.Upper[h]);
		FTransform El = CS.GetComponentSpaceTransform(B.Lower[h]);
		FTransform Ha = CS.GetComponentSpaceTransform(B.Hand[h]);
		const FQuat HandRot = Ha.GetRotation();
		const FVector Mid = (Sh.GetLocation() + Ha.GetLocation()) * 0.5f;
		FVector Pole = El.GetLocation() - Mid;
		if (Pole.SizeSquared() < 1.f) Pole = -L.UpCS() - L.FwdCS();
		AnimationCore::SolveTwoBoneIK(Sh, El, Ha, El.GetLocation() + Pole.GetSafeNormal() * 30.f, Target, false, 1.0, 1.0);
		Ha.SetRotation(HandRot);
		FBoneTransform Bts[3] = { FBoneTransform(B.Upper[h], Sh), FBoneTransform(B.Lower[h], El), FBoneTransform(B.Hand[h], Ha) };
		CS.LocalBlendCSBoneTransforms(TConstArrayView<FBoneTransform>(Bts, 3), FMath::Clamp(IK.Weight, 0.f, 1.f));
	}
}

void FDragonPersonAnimProxy::SolveLook(FCSPose<FCompactPose>& CS)
{
	if (Frame.LookWeight <= 1e-3f || B.Head.GetInt() == INDEX_NONE || B.Neck.GetInt() == INDEX_NONE) return;
	const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	const FVector Up = L.UpCS();
	// the character's own forward (the root carries a turn clip's yaw)
	const FVector RootFwd = (B.RefRoot.Inverse() * CS.GetComponentSpaceTransform(B.Root)).TransformVectorNoScale(L.FwdCS()).GetSafeNormal();
	const FTransform Head = CS.GetComponentSpaceTransform(B.Head);
	const FVector HeadFwd = Head.TransformVectorNoScale(B.HeadFwdLocal).GetSafeNormal();
	const FVector ToTarget = (Frame.LookTargetCS - Head.GetLocation()).GetSafeNormal();
	if (ToTarget.IsNearlyZero()) return;
	float TY, TP, HY, HP;
	YawPitch(ToTarget, RootFwd, Up, TY, TP);
	YawPitch(HeadFwd, RootFwd, Up, HY, HP);
	TY = FMath::Clamp(TY, -FMath::DegreesToRadians(Frame.LookYawLimitDeg), FMath::DegreesToRadians(Frame.LookYawLimitDeg));
	TP = FMath::Clamp(TP, -FMath::DegreesToRadians(Frame.LookPitchDownDeg), FMath::DegreesToRadians(Frame.LookPitchUpDeg));
	const float DY = FMath::FindDeltaAngleRadians(HY, TY) * Frame.LookWeight;
	const float DP = (TP - HP) * Frame.LookWeight;
	// spread over the chest, neck and head (IMPL_People2 §5.6: head 55 %, neck 35 %, chest 10 %)
	const FCompactPoseBoneIndex Chain[3] = { B.Spine3, B.Neck, B.Head };
	const float Share[3] = { 0.10f, 0.35f, 0.55f };
	for (int32 k = 0; k < 3; ++k)
	{
		if (Chain[k].GetInt() == INDEX_NONE) continue;
		FTransform T = CS.GetComponentSpaceTransform(Chain[k]);
		// pitch about the head's lateral axis: rotating about Fwd x Up by +a tips Fwd toward Up
		const FVector Flat = (HeadFwd - Up * FVector::DotProduct(HeadFwd, Up)).GetSafeNormal();
		const FVector Lat = FVector::CrossProduct(Flat.IsNearlyZero() ? RootFwd : Flat, Up).GetSafeNormal();
		const FQuat R = FQuat(Up, DY * Share[k]) * FQuat(Lat, DP * Share[k]);
		T.SetRotation(R * T.GetRotation());
		const FBoneTransform Bt(Chain[k], T);
		CS.LocalBlendCSBoneTransforms(TConstArrayView<FBoneTransform>(&Bt, 1), 1.f);
	}
}
