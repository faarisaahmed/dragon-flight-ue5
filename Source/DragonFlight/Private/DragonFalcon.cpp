#include "DragonFalcon.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntM6b.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntTypes.h"
#include "DragonPawn.h"
#include "DragonSky.h"
#include "DragonStorySfx.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonFalconCore.h"
#include "Core/DragonStickWallCore.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkinnedAsset.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "ReferenceSkeleton.h"

// M6b (IMPL_M6 §12): the gyrfalcons' bodies (ADragonFalcon) and their flights (UDragonHuntSubsystem: Fǫnn cast off in
// Ch IV, the spotters' patrols at Reach 2; their minds in DragonCore::Hunt::Falcon, Tests/Core/test_falcon.cpp).

namespace
{
	namespace Fa = DragonCore::Hunt::Falcon;

	const TCHAR* FalconMeshPath = TEXT("/Game/Hunt/Falcon/SK_Gyrfalcon.SK_Gyrfalcon");

	float Fal_Approach(float Cur, float Want, float Rate, float Dt) { return Want + (Cur - Want) * FMath::Exp(-Rate * FMath::Max(0.f, Dt)); }

	UStaticMesh* Fal_Perched()
	{
		static TWeakObjectPtr<UStaticMesh> Cached;
		if (UStaticMesh* M = Cached.Get()) return M;
		for (const TCHAR* P : { TEXT("/Game/World/Hunt/gyrfalcon_perched/gyrfalcon_perched.gyrfalcon_perched"),
			TEXT("/Game/World/Hunt/gyrfalcon_perched/StaticMeshes/gyrfalcon_perched.gyrfalcon_perched") })
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, P, nullptr, LOAD_NoWarn | LOAD_Quiet)) { Cached = M; return M; }
		return nullptr;
	}

	bool Fal_Camera(const UWorld* W, FVector& OutM)
	{
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return false;
		OutM = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
		return true;
	}
}

// =================================================================================================
// ADragonFalcon
// =================================================================================================

ADragonFalcon::ADragonFalcon()
{
	PrimaryActorTick.bCanEverTick = false;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;
	Mesh = CreateDefaultSubobject<UPoseableMeshComponent>(TEXT("Mesh"));
	Mesh->SetupAttachment(Root);
	Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Mesh->SetGenerateOverlapEvents(false);
	Mesh->SetCanEverAffectNavigation(false);
	Mesh->CastShadow = true;
	Perched = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Perched"));
	Perched->SetupAttachment(Root);
	Perched->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Perched->SetVisibility(false);
	for (int32 s = 0; s < 2; ++s) { for (int32 j = 0; j < 4; ++j) BWing[s][j] = INDEX_NONE; BLeg[s][0] = BLeg[s][1] = INDEX_NONE; }
}

void ADragonFalcon::Setup(FName Id)
{
	FalconId = Id;
	if (!bRigTried)
	{
		bRigTried = true;
		if (USkeletalMesh* SK = LoadObject<USkeletalMesh>(nullptr, FalconMeshPath, nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			Mesh->SetSkinnedAssetAndUpdate(SK);
			bRigOk = BindRig();
		}
		if (!bRigOk) UE_LOG(LogDragon, Warning, TEXT("[Falcon] %s: no gyrfalcon body (%s; Tools/mini.sh hound-assets, builder -HoundOnly): unseen in flight"),
			*Id.ToString(), FalconMeshPath);
		if (UStaticMesh* P = Fal_Perched()) Perched->SetStaticMesh(P);
	}
	Mesh->SetVisibility(bRigOk);
}

bool ADragonFalcon::BindRig()
{
	const USkinnedAsset* A = Mesh->GetSkinnedAsset();
	if (!A) return false;
	const FReferenceSkeleton& Ref = A->GetRefSkeleton();
	const int32 N = Ref.GetNum();
	if (N < 15) return false;
	Bones.SetNum(N);
	Parent.SetNum(N);
	RefLocal = Ref.GetRefBonePose();
	RefCS.SetNum(N);
	for (int32 i = 0; i < N; ++i)
	{
		Bones[i] = Ref.GetBoneName(i);
		Parent[i] = Ref.GetParentIndex(i);
		RefCS[i] = Parent[i] == INDEX_NONE ? RefLocal[i] : RefLocal[i] * RefCS[Parent[i]];
	}
	auto Find = [&](const TCHAR* Name) { return Ref.FindBoneIndex(FName(Name)); };
	BRoot = Find(TEXT("root")); BPelvis = Find(TEXT("pelvis")); BChest = Find(TEXT("chest")); BNeck = Find(TEXT("neck")); BHead = Find(TEXT("head"));
	BTail[0] = Find(TEXT("tail_01")); BTail[1] = Find(TEXT("tail_02"));
	const TCHAR* W[4] = { TEXT("humerus"), TEXT("forearm"), TEXT("hand"), TEXT("primaries") };
	for (int32 s = 0; s < 2; ++s)
	{
		const TCHAR* Sd = s == 0 ? TEXT("l") : TEXT("r");
		for (int32 j = 0; j < 4; ++j) BWing[s][j] = Find(*FString::Printf(TEXT("%s_%s"), W[j], Sd));
		BLeg[s][0] = Find(*FString::Printf(TEXT("thigh_%s"), Sd));
		BLeg[s][1] = Find(*FString::Printf(TEXT("foot_%s"), Sd));
	}
	bool bAll = BPelvis != INDEX_NONE && BChest != INDEX_NONE && BNeck != INDEX_NONE && BHead != INDEX_NONE && BTail[0] != INDEX_NONE && BTail[1] != INDEX_NONE;
	for (int32 s = 0; s < 2; ++s) for (int32 j = 0; j < 4; ++j) bAll &= BWing[s][j] != INDEX_NONE;
	if (!bAll) { UE_LOG(LogDragon, Warning, TEXT("[Falcon] the gyrfalcon's rig is missing bones (%d found)"), N); return false; }
	FVector F = RefCS[BHead].GetLocation() - RefCS[BPelvis].GetLocation();
	Fwd = F.GetSafeNormal();
	FVector L = RefCS[BWing[0][3]].GetLocation() - RefCS[BWing[1][3]].GetLocation();
	L -= Fwd * FVector::DotProduct(L, Fwd);
	Left = L.GetSafeNormal();
	Up = FVector::CrossProduct(Fwd, Left).GetSafeNormal();
	// The bird's up is away from its feet: the legs hang below the body
	if (BLeg[0][1] != INDEX_NONE && FVector::DotProduct(RefCS[BLeg[0][1]].GetLocation() - RefCS[BPelvis].GetLocation(), Up) > 0.f) Up = -Up;
	// units: humerus_l to primaries_l is 0.4253 m in the build
	const float Span = (float)FVector::Dist(RefCS[BWing[0][0]].GetLocation(), RefCS[BWing[0][3]].GetLocation());
	CmPerM = FMath::Max(0.01f, Span / 0.4253f);
	// orient the mesh so the bird's forward is the actor's +X and its up the actor's +Z
	const FMatrix Basis(Fwd, FVector::CrossProduct(Up, Fwd), Up, FVector::ZeroVector);
	Mesh->SetRelativeRotation(Basis.GetTransposed().Rotator());
	Mesh->SetRelativeScale3D(FVector(100.f / CmPerM));
	Local = RefLocal;
	CS = RefCS;
	UE_LOG(LogDragon, Display, TEXT("[Falcon] rig bound: %d bones, span bone %.1f units (x%.2f to cm), fwd %s left %s up %s"), N, Span, 100.f / CmPerM,
		*Fwd.ToString(), *Left.ToString(), *Up.ToString());
	return true;
}

void ADragonFalcon::ApplyPose(const FPose& P, float Dt)
{
	Dt = FMath::Clamp(FMath::IsFinite(Dt) ? Dt : 0.f, 0.f, 0.5f);
	if (P.PosM.ContainsNaN() || P.VelM.ContainsNaN()) return;
	Perched->SetVisibility(P.bPerched && Perched->GetStaticMesh() != nullptr);
	Mesh->SetVisibility(!P.bPerched && bRigOk);
	if (P.bPerched)
	{
		SetActorLocationAndRotation(P.PosM * DragonUnits::M, FRotator(0.f, P.PerchYawDeg, 0.f));
		bYawInit = false;
		return;
	}
	const FVector V = P.VelM;
	const float H = (float)V.Size2D();
	const float WantYaw = H > 0.5f ? FMath::RadiansToDegrees(FMath::Atan2((float)V.Y, (float)V.X)) : YawSm;
	if (!bYawInit) { YawSm = WantYaw; bYawInit = true; }
	YawSm += FMath::FindDeltaAngleDegrees(YawSm, WantYaw) * (1.f - FMath::Exp(-6.f * Dt));
	const float WantPitch = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2((float)V.Z, FMath::Max(1.f, H))), -55.f, 45.f);
	PitchSm = Fal_Approach(PitchSm, WantPitch, 4.f, Dt);
	BankSm = Fal_Approach(BankSm, FMath::RadiansToDegrees(FMath::Clamp(P.Bank, -1.2f, 1.2f)), 3.f, Dt);
	SetActorLocationAndRotation(P.PosM * DragonUnits::M, FRotator(PitchSm, YawSm, BankSm));
	if (bRigOk) Solve(P, Dt);
}

void ADragonFalcon::Solve(const FPose& P, float Dt)
{
	Time += Dt;
	const int32 N = Bones.Num();
	if (Mesh->BoneSpaceTransforms.Num() != N) return;
	const float Speed = (float)P.VelM.Size();
	const bool bStoop = P.VelM.Z < -14.f && Speed > 30.f;
	FlapW = Fal_Approach(FlapW, P.bFlap && !bStoop ? 1.f : 0.f, 5.f, Dt);
	StoopW = Fal_Approach(StoopW, bStoop ? 1.f : 0.f, 3.f, Dt);
	Effort = Fal_Approach(Effort, FMath::Clamp((Speed - 18.f) / 16.f + (P.VelM.Z > 2.f ? 0.4f : 0.f), 0.f, 1.f), 2.f, Dt);
	const float Freq = 2.8f + 1.7f * Effort;                     // beats a second
	Phase = FMath::Frac(Phase + Freq * Dt * (0.15f + 0.85f * FlapW));
	const float Two = 2.f * UE_PI;
	// the stroke: the downstroke takes 58 % of the beat
	auto Stroke = [](float Ph) { const float U = FMath::Frac(Ph); const float Wp = U < 0.58f ? 0.5f * U / 0.58f : 0.5f + 0.5f * (U - 0.58f) / 0.42f; return FMath::Cos(2.f * UE_PI * Wp); };
	const float Amp = FMath::DegreesToRadians(30.f + 10.f * Effort) * FlapW;
	const float Dihedral = FMath::DegreesToRadians(6.f) * (1.f - FlapW) * (1.f - StoopW);
	const float Flex = FMath::DegreesToRadians(3.f) * FMath::Sin((float)Time * 1.3f) * (1.f - FlapW);

	TArray<FQuat, TInlineAllocator<32>> Acc;
	Acc.Init(FQuat::Identity, N);
	TArray<FQuat, TInlineAllocator<32>> Own;
	Own.Init(FQuat::Identity, N);
	auto Raise = [this](int32 Side, float Rad, const FQuat& Par)
	{
		const FVector Out = Side == 0 ? Left : -Left;
		const FVector A = Par.RotateVector(Out), B = Par.RotateVector(Out * FMath::Cos(Rad) + Up * FMath::Sin(Rad));
		return FQuat::FindBetweenNormals(A.GetSafeNormal(), B.GetSafeNormal());
	};
	auto Sweep = [this](int32 Side, float Rad, const FQuat& Par)
	{
		const FVector Out = Side == 0 ? Left : -Left;
		const FVector A = Par.RotateVector(Out), B = Par.RotateVector(Out * FMath::Cos(Rad) - Fwd * FMath::Sin(Rad));
		return FQuat::FindBetweenNormals(A.GetSafeNormal(), B.GetSafeNormal());
	};
	auto PitchDown = [this](float Rad, const FQuat& Par)
	{
		const FVector A = Par.RotateVector(Fwd), B = Par.RotateVector(Fwd * FMath::Cos(Rad) - Up * FMath::Sin(Rad));
		return FQuat::FindBetweenNormals(A.GetSafeNormal(), B.GetSafeNormal());
	};
	auto YawLeft = [this](float Rad, const FQuat& Par)
	{
		const FVector A = Par.RotateVector(Fwd), B = Par.RotateVector(Fwd * FMath::Cos(Rad) + Left * FMath::Sin(Rad));
		return FQuat::FindBetweenNormals(A.GetSafeNormal(), B.GetSafeNormal());
	};
	// the head held level against the body's pitch and turned toward what she watches
	const float BodyPitch = FMath::DegreesToRadians(PitchSm);
	Own[BNeck] = PitchDown(BodyPitch * 0.45f, FQuat::Identity);
	float LookYaw = 0.f;
	if (P.bLook)
	{
		const FVector To = (P.LookAtM - P.PosM).GetSafeNormal();
		const FVector Loc = GetActorRotation().UnrotateVector(To);
		LookYaw = FMath::Clamp(FMath::Atan2((float)-Loc.Y, (float)Loc.X), -1.2f, 1.2f);
	}
	// the tail: down a little in a climb, fanned... (a pitch only: the tail is one fan)
	const float TailPitch = FMath::DegreesToRadians(-6.f * FMath::Clamp(P.VelM.Z / 8.f, -1.f, 1.f) + 4.f * StoopW);
	// forward kinematics: each bone's own rotation about its parent's rotated axes
	for (int32 i = 0; i < N; ++i)
	{
		const int32 Pa = Parent[i];
		const FQuat ParAcc = Pa == INDEX_NONE ? FQuat::Identity : Acc[Pa];
		FQuat D = FQuat::Identity;
		if (i == BNeck) D = Own[BNeck];
		else if (i == BHead) D = YawLeft(LookYaw, ParAcc) * PitchDown(BodyPitch * 0.4f, ParAcc);
		else if (i == BTail[0]) D = PitchDown(TailPitch, ParAcc);
		else if (i == BTail[1]) D = PitchDown(TailPitch * 0.6f, ParAcc);
		else
			for (int32 s = 0; s < 2; ++s)
			{
				if (i == BWing[s][0])
				{
					const float Th = Amp * Stroke(Phase) + Dihedral - FMath::DegreesToRadians(14.f) * StoopW;
					D = Sweep(s, FMath::DegreesToRadians(38.f) * StoopW + FMath::DegreesToRadians(4.f) * FlapW * FMath::Sin(Two * Phase), ParAcc) * Raise(s, Th, ParAcc);
				}
				else if (i == BWing[s][1])
				{
					const float Th = -0.3f * Amp * Stroke(Phase - 0.08f);
					D = Sweep(s, -FMath::DegreesToRadians(40.f) * StoopW, ParAcc) * Raise(s, Th, ParAcc);
				}
				else if (i == BWing[s][2])
				{
					const float Th = 0.28f * Amp * Stroke(Phase - 0.16f) + Flex;
					// the hand sweeps back on the upstroke (the falcon's flick) and folds in the stoop
					// (FIX_Pass2) gliding, a falcon holds its hand swept back a little: the long pointed "anchor" outline, never
					// the straight-out or crooked wing of a gull
					const float Sw = FMath::DegreesToRadians(10.f) * FlapW * FMath::Max(0.f, -Stroke(Phase - 0.25f)) + FMath::DegreesToRadians(55.f) * StoopW
						+ FMath::DegreesToRadians(16.f) * (1.f - FlapW) * (1.f - StoopW);
					D = Sweep(s, Sw, ParAcc) * Raise(s, Th, ParAcc);
				}
				else if (i == BWing[s][3])
				{
					const float Th = 0.3f * Amp * Stroke(Phase - 0.24f) + Flex * 1.5f;
					D = Raise(s, Th, ParAcc);
				}
			}
		Acc[i] = D * ParAcc;
		FTransform T = RefLocal[i];
		const FQuat ParQ = Pa == INDEX_NONE ? FQuat::Identity : CS[Pa].GetRotation();
		T.SetRotation((ParQ.Inverse() * D * ParQ * RefLocal[i].GetRotation()).GetNormalized());
		// (with the parent's own delta already in CS[Pa], D here is this bone's extra turn about its parent's rotated axes)
		Local[i] = T;
		CS[i] = Pa == INDEX_NONE ? T : T * CS[Pa];
	}
	for (int32 i = 0; i < N; ++i) Mesh->BoneSpaceTransforms[i] = Local[i];
	Mesh->MarkRefreshTransformDirty();
}

// =================================================================================================
// The flights (UDragonHuntSubsystem)
// =================================================================================================

int32 UDragonHuntSubsystem::LaunchFalcon(FName Id, const FVector& FromM, bool bStory)
{
	if (!M6b.IsValid()) return INDEX_NONE;
	FHuntM6b& S = M6();
	int32 Idx = S.Falcons.IndexOfByPredicate([Id](const FHuntFalconRec& F) { return F.Id == Id; });
	if (Idx == INDEX_NONE)
	{
		FHuntFalconRec F;
		F.Id = Id;
		F.Display = Id == FName(TEXT("fonn")) ? FString(TEXT("Fǫnn")) : FString::Printf(TEXT("a gyrfalcon (%s)"), *Id.ToString());
		F.Mind.Seed = GetTypeHash(Id);
		Idx = S.Falcons.Add(F);
	}
	FHuntFalconRec& F = S.Falcons[Idx];
	F.HomeM = FromM;
	F.bStory = bStory;
	F.bPatrol = !bStory;
	Fa::Hood(F.Mind, DragonBridge::ToVec3(FromM));
	F.Mind.RestLeft = 0.0;
	F.bLaunch = true;
	F.OutS = 0.0;
	if (!F.Actor.IsValid())
		if (UWorld* W = GetWorld())
		{
			FActorSpawnParameters SP;
			SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			SP.ObjectFlags |= RF_Transient;
			if (ADragonFalcon* A = W->SpawnActor<ADragonFalcon>(ADragonFalcon::StaticClass(), FromM * DragonUnits::M, FRotator::ZeroRotator, SP))
			{
				A->Setup(Id);
				F.Actor = A;
			}
		}
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(TEXT("falcon.up")), 1);
	UE_LOG(LogDragon, Display, TEXT("[Falcon] %s is cast off at (%.0f, %.0f, %.0f), belled%s"), *F.Display, FromM.X, FromM.Y, FromM.Z,
		bStory ? TEXT(" (the story)") : TEXT(" (a patrol)"));
	return Idx;
}

void UDragonHuntSubsystem::RecallFalcons()
{
	if (!M6b.IsValid()) return;
	for (FHuntFalconRec& F : M6().Falcons)
		if (F.Mind.M != Fa::Mode::Block && F.Mind.M != Fa::Mode::Flushed) { F.Mind.M = Fa::Mode::Return; F.Mind.ModeT = 0.0; }
}

bool UDragonHuntSubsystem::IsFalconMarking(FString* OutWho) const
{
	if (!M6b.IsValid()) return false;
	for (const FHuntFalconRec& F : M6().Falcons)
		if (F.bWasMarking) { if (OutWho) *OutWho = F.Display; return true; }
	return false;
}

void UDragonHuntSubsystem::GetFalcons(TArray<FFalconView>& Out) const
{
	Out.Reset();
	if (!M6b.IsValid()) return;
	for (const FHuntFalconRec& F : M6().Falcons)
	{
		FFalconView V;
		V.PosM = DragonBridge::ToFVector(F.Mind.Pos);
		V.VelM = DragonBridge::ToFVector(F.Mind.Vel);
		V.Mode = (uint8)F.Mind.M;
		V.bMarking = F.bWasMarking;
		V.Id = F.Id;
		Out.Add(V);
	}
}

void UDragonHuntSubsystem::TickFalcons(float Dt)
{
	FHuntM6b& S = M6();
	ADragonPawn* Pawn = PawnRef.Get();
	if (!Pawn) return;
	UWorld* W = GetWorld();
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	const FVector D = Pawn->GetPosM();
	const FVector DV = Pawn->GetVelocityM();
	const ADragonSky* Sky = ADragonSky::Get(this);
	// the cloud deck: its base (the sky's layer, 1.2 km) and how thick the cover is (overcast and worse hide him in it)
	double CloudBase = 1200.0;
	if (Sky && Sky->Clouds) CloudBase = FMath::Max(300.0, (double)Sky->Clouds->LayerBottomAltitude * 1000.0);
	const float Cover = Sky ? Sky->GetWeatherState().Cover : 0.35f;
	const bool bInCloud = D.Z >= CloudBase && Cover >= 0.55f;
	const float Smoke = SmokeAt(D);
	float FogVis = FogVisAt(D);
	if (Sky && Sky->Weather == EDragonWeather::Fog) FogVis = FMath::Min(FogVis, 220.f);
	const bool bCanopy = Terrain.ForestAt(D.X, D.Y) > 0.5 && D.Z - Terrain.HeightAt(D.X, D.Y) < 12.0;
	FVector Cam;
	const bool bCam = Fal_Camera(W, Cam);
	bool bAnyMarking = false;
	for (FHuntFalconRec& F : S.Falcons)
	{
		Fa::Senses Se;
		Se.Dragon = DragonBridge::ToVec3(D);
		Se.DragonVel = DragonBridge::ToVec3(DV);
		Se.Home = DragonBridge::ToVec3(F.HomeM);
		Se.bLaunch = F.bLaunch;
		Se.bDragonInCloud = bInCloud;
		Se.CloudBaseM = Cover >= 0.55f ? CloudBase : 1e9;
		Se.SmokeAtDragon01 = Smoke;
		Se.FogVisM = FogVis;
		Se.bDragonUnderCanopy = bCanopy;
		Se.GroundZ = Terrain.HeightAt(F.Mind.Pos.X, F.Mind.Pos.Y);
		Se.SparkBurstDistM = S.bBlastThisFrame ? FVector::Dist(S.LastBlastM, DragonBridge::ToFVector(F.Mind.Pos)) : 1e9;
		F.bLaunch = false;
		Fa::StepOut O;
		Fa::Step(F.Mind, Se, Fa::Params(), Dt, O);
		if (F.Mind.M != Fa::Mode::Block) F.OutS += Dt;
		const FVector FP = DragonBridge::ToFVector(F.Mind.Pos);
		if (O.bLostHim)
		{
			const TCHAR* Why = bInCloud ? TEXT("in the cloud deck") : Smoke > 0.5f ? TEXT("in the tar-boilers' smoke") : FogVis < 1e8f ? TEXT("in the fog")
				: bCanopy ? TEXT("under the trees") : TEXT("out of sight");
			UE_LOG(LogDragon, Display, TEXT("[Falcon] %s has lost him %s (he is at %.0f m; she rings up at %.0f m)"), *F.Display, Why, D.Z, FP.Z);
			if (WS) WS->AddFlag(FName(TEXT("falcon.lost")), 1);
			AddIslandHeat(D, DragonCore::Hunt::Wall::HeatEvent::LostHim);
			S.FalconLastLostS = PlayS;
		}
		if (O.bGaveUp) UE_LOG(LogDragon, Display, TEXT("[Falcon] %s gives him up and turns for home"), *F.Display);
		if (O.bFlushed) UE_LOG(LogDragon, Display, TEXT("[Falcon] a spark burst near %s: she bolts for home (and will not go up again for a while)"), *F.Display);
		if (O.bHome)
		{
			UE_LOG(LogDragon, Display, TEXT("[Falcon] %s is home on the fist after %.0f s up"), *F.Display, F.OutS);
			if (WS) WS->SetFlag(FName(TEXT("falcon.home")), 1);
		}
		// marking: every crew within 2 km knows where he is (as if they heard the bell and saw her wait on); a stick
		F.bWasMarking = O.bMarking;
		if (O.bMarking)
		{
			bAnyMarking = true;
			if (PlayS - F.MarkNoiseS > 1.5)
			{
				F.MarkNoiseS = PlayS;
				Noise(D, 2000.f, EHuntNoise::Horn, 0.03f);
				RecordSign(DragonCore::Hunt::Wall::Sign::Sighting, D, true);
				AddIslandHeat(D, DragonCore::Hunt::Wall::HeatEvent::Glimpse);
			}
		}
		// the bells: a jingle on each hard beat or turn, heard near
		if (bCam && F.Mind.M != Fa::Mode::Block && FVector::Dist(Cam, FP) < 450.0 && PlayS >= F.BellNextS)
		{
			F.BellNextS = PlayS + (O.bFlap ? 0.45 : 1.1);
			DragonStorySfx::FalconBells(this, FP * DragonUnits::M);
		}
		if (ADragonFalcon* A = F.Actor.Get())
		{
			ADragonFalcon::FPose P;
			P.PosM = FP;
			P.VelM = DragonBridge::ToFVector(F.Mind.Vel);
			P.Bank = (float)O.Bank;
			P.bFlap = O.bFlap;
			P.bPerched = F.Mind.M == Fa::Mode::Block;
			P.PerchYawDeg = 180.f;
			P.bLook = O.bSees;
			P.LookAtM = D;
			A->ApplyPose(P, Dt);
		}
	}
	if (WS)
	{
		const int32 Want = bAnyMarking ? 1 : 0;
		if (WS->GetFlag(FName(TEXT("falcon.marking"))) != Want) WS->SetFlag(FName(TEXT("falcon.marking")), Want);
	}
	// Reach 2 (free roam): the spotters fly patrols from the Tíund's camps when he is near and their isle is warm
	if (!bM6bUnattended && Wall.GetStoryReach() >= 2)
	{
		double& NextPatrolS = S.NextPatrolS;
		if (NextPatrolS < 0.0) NextPatrolS = PlayS + 300.0;   // not in the first five minutes of a session
		if (PlayS >= NextPatrolS && !S.Falcons.ContainsByPredicate([](const FHuntFalconRec& F) { return F.bPatrol && F.Mind.M != Fa::Mode::Block; }))
		{
			NextPatrolS = PlayS + 30.0;
			for (const FHuntCampDef& C : Def.Camps)
			{
				if (FVector::Dist2D(C.CentreM, D) > 2500.0) continue;
				if (Wall.GetHeat(DragonBridge::ToStd(C.Island)) < 2.0) continue;
				LaunchFalcon(FName(*FString::Printf(TEXT("patrol_%s"), *C.Id.ToString())), FVector(C.CentreM.X, C.CentreM.Y, Terrain.HeightAt(C.CentreM.X, C.CentreM.Y) + 2.0), false);
				++S.PatrolsLaunched;
				UE_LOG(LogDragon, Display, TEXT("[Falcon] Reach 2 patrol from %s: he is %.0f m off, %s's Heat %.1f"), *C.Id.ToString(), FVector::Dist2D(C.CentreM, D), *C.Island.ToString(),
					Wall.GetHeat(DragonBridge::ToStd(C.Island)));
				NextPatrolS = PlayS + 900.0;
				break;
			}
		}
	}
}
