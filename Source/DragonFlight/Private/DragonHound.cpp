#include "DragonHound.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonPawn.h"
#include "DragonPeopleLibrary.h"
#include "DragonPerson.h"
#include "DragonSky.h"
#include "DragonStorySfx.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonScentCore.h"
#include "Core/DragonStickWallCore.h"
#include "Components/PoseableMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkinnedAsset.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ReferenceSkeleton.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// M6a (IMPL_M6 §3): the elkhounds' bodies (ADragonHound) and the pack (UDragonHuntSubsystem: Gauti and his
// three, their minds in DragonCore::Hunt::Scent, Tests/Core/test_scent.cpp).

namespace
{
	namespace Sc = DragonCore::Hunt::Scent;

	const TCHAR* HoundMeshPath = TEXT("/Game/Hunt/Hound/SK_Elkhound.SK_Elkhound");
	const FName HoundNames[3] = { FName(TEXT("hound_hrid")), FName(TEXT("hound_el")), FName(TEXT("hound_thoka")) };
	const TCHAR* HoundDisplay[3] = { TEXT("Hríð"), TEXT("Él"), TEXT("Þoka") };

	float Smooth01(float X, float A, float B) { const float T = FMath::Clamp((X - A) / (B - A), 0.f, 1.f); return T * T * (3.f - 2.f * T); }
	/** Exact first-order approach (stable at any Dt). */
	float Approach(float Cur, float Want, float Rate, float Dt) { return Want + (Cur - Want) * FMath::Exp(-Rate * FMath::Max(0.f, Dt)); }
	float Frac(float X) { return X - FMath::FloorToFloat(X); }
}

// =================================================================================================
// ADragonHound
// =================================================================================================

ADragonHound::ADragonHound()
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
	for (int32 k = 0; k < 4; ++k) for (int32 j = 0; j < 4; ++j) BLeg[k][j] = INDEX_NONE;
}

void ADragonHound::Setup(int32 InIndex, FName Name)
{
	Index = FMath::Clamp(InIndex, 0, 2);
	HoundName = Name;
	// Hríð the biggest, Él a touch lighter in the coat and leggier, Þoka small and dark (STORY_BIBLE §7.8).
	static const float Scales[3] = { 1.04f, 0.98f, 0.93f };
	static const FLinearColor Tints[3] = { FLinearColor(0.62f, 0.62f, 0.62f), FLinearColor(0.72f, 0.69f, 0.64f), FLinearColor(0.5f, 0.5f, 0.52f) };   // a mid grey coat in the sun
	Scale = Scales[Index];
	if (!bRigTried)
	{
		bRigTried = true;
		if (USkeletalMesh* SK = LoadObject<USkeletalMesh>(nullptr, HoundMeshPath))
		{
			Mesh->SetSkinnedAssetAndUpdate(SK);
			bRigOk = BindRig();
		}
		if (!bRigOk) UE_LOG(LogDragon, Warning, TEXT("[Hound] %s: no elkhound body (%s; Tools/mini.sh hound-assets, builder -HoundOnly): unseen"), *Name.ToString(), HoundMeshPath);
	}
	if (bRigOk && Mesh->GetNumMaterials() > 0)
	{
		Coat = Mesh->CreateDynamicMaterialInstance(0);
		if (Coat) Coat->SetVectorParameterValue(TEXT("Tint"), Tints[Index]);
	}
	Mesh->SetVisibility(bRigOk);
}

bool ADragonHound::BindRig()
{
	const USkinnedAsset* A = Mesh->GetSkinnedAsset();
	if (!A) return false;
	const FReferenceSkeleton& Ref = A->GetRefSkeleton();
	const int32 N = Ref.GetNum();
	if (N < 20) return false;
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
	BPelvis = Find(TEXT("pelvis")); BSpine1 = Find(TEXT("spine_01")); BSpine2 = Find(TEXT("spine_02")); BChest = Find(TEXT("chest"));
	BNeck1 = Find(TEXT("neck_01")); BNeck2 = Find(TEXT("neck_02")); BHead = Find(TEXT("head")); BJaw = Find(TEXT("jaw"));
	for (int32 t = 0; t < 4; ++t) BTail[t] = Find(*FString::Printf(TEXT("tail_%02d"), t + 1));
	BEar[0] = Find(TEXT("ear_l")); BEar[1] = Find(TEXT("ear_r"));
	const TCHAR* Fore[4] = { TEXT("upperarm"), TEXT("forearm"), TEXT("hand"), TEXT("toe_f") };
	const TCHAR* Hind[4] = { TEXT("thigh"), TEXT("shin"), TEXT("foot"), TEXT("toe_h") };
	for (int32 k = 0; k < 4; ++k)
		for (int32 j = 0; j < 4; ++j)
			BLeg[k][j] = Find(*FString::Printf(TEXT("%s_%s"), k < 2 ? Fore[j] : Hind[j], (k % 2) == 0 ? TEXT("l") : TEXT("r")));
	bool bAll = BPelvis != INDEX_NONE && BSpine1 != INDEX_NONE && BSpine2 != INDEX_NONE && BChest != INDEX_NONE && BNeck1 != INDEX_NONE
		&& BNeck2 != INDEX_NONE && BHead != INDEX_NONE && BJaw != INDEX_NONE;
	for (int32 k = 0; k < 4; ++k) for (int32 j = 0; j < 4; ++j) bAll &= BLeg[k][j] != INDEX_NONE;
	for (int32 t = 0; t < 4; ++t) bAll &= BTail[t] != INDEX_NONE;
	if (!bAll) { UE_LOG(LogDragon, Warning, TEXT("[Hound] the elkhound's rig is missing bones (%d found)"), N); return false; }
	// The body's own axes in component space, from the bones (whatever the import did to the file's axes).
	FVector F = RefCS[BHead].GetLocation() - RefCS[BPelvis].GetLocation();
	F.Z = 0.0;
	Fwd = F.GetSafeNormal();
	FVector L = RefCS[BLeg[2][0]].GetLocation() - RefCS[BLeg[3][0]].GetLocation();
	L.Z = 0.0;
	Left = L.GetSafeNormal();
	Up = FVector::UpVector;
	// Units: the pelvis stands 0.425 m up in the build.
	CmPerM = FMath::Max(0.01f, (float)RefCS[BPelvis].GetLocation().Z / 0.425f);
	Mesh->SetRelativeRotation(FRotator(0.0, -FMath::RadiansToDegrees(FMath::Atan2(Fwd.Y, Fwd.X)), 0.0));
	Mesh->SetRelativeScale3D(FVector(Scale * 100.f / CmPerM));
	Local = RefLocal;
	CS = RefCS;
	UE_LOG(LogDragon, Display, TEXT("[Hound] rig bound: %d bones, pelvis %.1f units (x%.2f to cm), fwd %s left %s"), N, RefCS[BPelvis].GetLocation().Z, 100.f / CmPerM, *Fwd.ToString(), *Left.ToString());
	return true;
}

void ADragonHound::ApplyPose(const FPose& P, float Dt)
{
	Dt = FMath::Clamp(FMath::IsFinite(Dt) ? Dt : 0.f, 0.f, 0.5f);
	if (!P.PosM.ContainsNaN())
	{
		const float CurYaw = FMath::DegreesToRadians(GetActorRotation().Yaw);
		const float DY = FMath::FindDeltaAngleRadians(CurYaw, P.YawRad);
		const float NewYaw = CurYaw + DY * (1.f - FMath::Exp(-9.f * Dt));
		SetActorLocationAndRotation(P.PosM * DragonUnits::M, FRotator(0.0, FMath::RadiansToDegrees(Dt > 0.f ? NewYaw : P.YawRad), 0.0));
	}
	static const bool bRest = FParse::Param(FCommandLine::Get(), TEXT("HoundRest"));
	if (bRigOk && !bRest) Solve(P, Dt);
}

void ADragonHound::Solve(const FPose& P, float Dt)
{
	Time += Dt;
	const int32 N = Bones.Num();
	if (Mesh->BoneSpaceTransforms.Num() != N) return;
	// speeds in the dog's own size (a smaller dog strides more often)
	SpeedSm = Approach(SpeedSm, FMath::Max(0.f, P.SpeedMS), 6.f, Dt);
	const float V = SpeedSm / Scale;
	SniffW = Approach(SniffW, P.bSniff && !P.bBay ? 1.f : 0.f, 5.f, Dt);
	BayW = Approach(BayW, P.bBay ? 1.f : 0.f, 6.f, Dt);
	AlertW = Approach(AlertW, P.bAlert ? 1.f : 0.f, 4.f, Dt);

	// --- the gait: weights, cadence, one phase -------------------------------------------------------
	const float WalkW = 1.f - Smooth01(V, 1.4f, 2.3f);
	const float GallopW = Smooth01(V, 5.6f, 7.6f);
	const float TrotW = FMath::Max(0.f, 1.f - WalkW - GallopW);
	const float MoveW = Smooth01(V, 0.05f, 0.45f);
	const float Freq = WalkW * 1.55f + TrotW * 2.6f + GallopW * 3.1f;
	Phase = Frac(Phase + Freq * Dt * MoveW);
	struct FGait { float W, Duty, Lift; float Off[4]; };   // LF, RF, LH, RH
	const FGait Gaits[3] = {
		{ WalkW, 0.62f, 0.05f, { 0.25f, 0.75f, 0.f, 0.5f } },
		{ TrotW, 0.5f, 0.075f, { 0.f, 0.5f, 0.5f, 0.f } },
		{ GallopW, 0.32f, 0.1f, { 0.55f, 0.45f, 0.1f, 0.f } } };
	float FootX[4] = {}, FootZ[4] = {};
	for (const FGait& G : Gaits)
	{
		if (G.W <= 0.f) continue;
		const float Sweep = FMath::Min(0.5f, V * G.Duty / FMath::Max(0.5f, Freq));
		for (int32 k = 0; k < 4; ++k)
		{
			const float U = Frac(Phase - G.Off[k]);
			float X, Z;
			if (U < G.Duty) { const float T = U / G.Duty; X = Sweep * (0.5f - T); Z = 0.f; }
			else
			{
				const float T = (U - G.Duty) / (1.f - G.Duty);
				X = -0.5f * Sweep + Sweep * (T * T * (3.f - 2.f * T));
				Z = G.Lift * FMath::Sin(UE_PI * T) * FMath::Min(1.f, V / 1.2f);
			}
			FootX[k] += G.W * X;
			FootZ[k] += G.W * Z;
		}
	}

	// --- the body, spine, neck, head, tail: rotations in component space at each bone --------------------
	auto PitchDown = [this](float Rad) { return FQuat::FindBetweenNormals(Fwd, (Fwd * FMath::Cos(Rad) - Up * FMath::Sin(Rad)).GetSafeNormal()); };
	auto YawLeft = [this](float Rad) { return FQuat::FindBetweenNormals(Fwd, (Fwd * FMath::Cos(Rad) + Left * FMath::Sin(Rad)).GetSafeNormal()); };
	TArray<FQuat, TInlineAllocator<40>> D;
	D.Init(FQuat::Identity, N);
	const float Two = 2.f * UE_PI;
	// bob and pitch: the trot's double bounce, the gallop's rocking; the bay leans forward onto the forelegs
	const float Bob = MoveW * (-0.011f * TrotW * FMath::Cos(2.f * Two * Phase) + 0.018f * GallopW * FMath::Sin(Two * Phase) - 0.006f * WalkW * FMath::Cos(2.f * Two * Phase)) - 0.02f * BayW;
	D[BPelvis] = PitchDown(FMath::DegreesToRadians(MoveW * GallopW * 5.f * FMath::Sin(Two * (Phase + 0.25f)) + 2.5f * BayW));
	const float Flex = FMath::DegreesToRadians(MoveW * GallopW * 9.f * FMath::Sin(Two * Phase));
	D[BSpine1] = PitchDown(Flex);
	D[BSpine2] = PitchDown(-Flex * 0.6f);
	// head: sniff (nose down, working), bay (head up, jaw opening on each bark), gallop (stretched out), alert
	NoseT += Dt;
	const float SniffBob = FMath::Sin(NoseT * 17.f) * 3.f * SniffW;
	BarkT += Dt;
	if (BayW > 0.3f && BarkT > BarkNext) { BarkT = 0.f; BarkNext = 0.9f + 0.25f * (Index + 1) + 0.2f * FMath::Sin((float)Time * 1.7f + Index); }
	const float BarkOpen = BayW * FMath::Clamp(1.f - BarkT / 0.32f, 0.f, 1.f) * Smooth01(BarkT, 0.f, 0.05f);
	JawOpen = Approach(JawOpen, BarkOpen, 30.f, Dt);
	const float NeckDown = 24.f * SniffW - 16.f * BayW + 10.f * GallopW * MoveW - 6.f * AlertW;
	const float HeadDown = 26.f * SniffW + SniffBob - 22.f * BayW - 10.f * JawOpen + 4.f * GallopW * MoveW - 6.f * AlertW;
	// look: toward the point, across neck and head (up to 60 degrees), body-relative
	float WantLook = 0.f;
	if (P.bLook)
	{
		const FVector To = P.LookAtM * DragonUnits::M - GetActorLocation();
		WantLook = FMath::Clamp(FMath::FindDeltaAngleRadians(FMath::DegreesToRadians(GetActorRotation().Yaw), FMath::Atan2(To.Y, To.X)), -1.05f, 1.05f);
	}
	LookYaw = Approach(LookYaw, WantLook, 5.f, Dt);
	// UE yaw +90 deg is +Y; the dog's "left" in component space came from the bones: map the sign once
	const float LookSign = (FVector::CrossProduct(Fwd, Left).Z < 0.0) ? 1.f : -1.f;
	D[BNeck1] = YawLeft(LookSign * LookYaw * 0.35f) * PitchDown(FMath::DegreesToRadians(NeckDown * 0.55f));
	D[BNeck2] = YawLeft(LookSign * LookYaw * 0.3f) * PitchDown(FMath::DegreesToRadians(NeckDown * 0.45f));
	D[BHead] = YawLeft(LookSign * LookYaw * 0.35f) * PitchDown(FMath::DegreesToRadians(HeadDown));
	D[BJaw] = PitchDown(FMath::DegreesToRadians(26.f * JawOpen + 3.f * SniffW * (0.5f + 0.5f * FMath::Sin(NoseT * 23.f))));
	// the tail's curl sways with the stride; it wags when the dog bays or is pleased with itself
	const float Wag = FMath::DegreesToRadians(MoveW * 5.f * FMath::Sin(Two * Phase) + BayW * 14.f * FMath::Sin((float)Time * 13.f) + AlertW * 4.f * FMath::Sin((float)Time * 6.f));
	D[BTail[0]] = YawLeft(Wag);
	D[BTail[1]] = YawLeft(Wag * 0.5f);

	// --- forward kinematics with the deltas ----------------------------------------------------------
	for (int32 i = 0; i < N; ++i)
	{
		const int32 Pa = Parent[i];
		FTransform T = RefLocal[i];
		if (i == BPelvis && Pa != INDEX_NONE)
			T.AddToTranslation(CS[Pa].InverseTransformVector(Up * (Bob * CmPerM)));   // (with scale: the FBX root carries the unit scale)
		const FQuat ParQ = Pa == INDEX_NONE ? FQuat::Identity : CS[Pa].GetRotation();
		T.SetRotation((ParQ.Inverse() * D[i] * ParQ * RefLocal[i].GetRotation()).GetNormalized());
		Local[i] = T;
		CS[i] = Pa == INDEX_NONE ? T : T * CS[Pa];
	}

	// --- the legs: plant, swing, two-bone IK to the hock / wrist ---------------------------------------
	const FTransform& CTW = Mesh->GetComponentTransform();
	const double GroundHere = P.PosM.Z;
	for (int32 k = 0; k < 4; ++k)
	{
		const int32 IU = BLeg[k][0], IL = BLeg[k][1], IF = BLeg[k][2], IT = BLeg[k][3];
		const bool bHind = k >= 2;
		// where the fetlock should be: its rest place moved along the stride, lifted in the swing, onto the ground under it
		FVector Fet = RefCS[IT].GetLocation() + Fwd * (FootX[k] * CmPerM) + Up * (FootZ[k] * CmPerM);
		if (Ground)
		{
			const FVector W = CTW.TransformPosition(Fet) / DragonUnits::M;
			const double G = Ground(W.X, W.Y);
			const double Dz = FMath::Clamp(G - GroundHere, -0.22, 0.22) / Scale;
			Fet += Up * (Dz * CmPerM);
		}
		const FVector Hock = Fet - (RefCS[IT].GetLocation() - RefCS[IF].GetLocation());
		const FVector A = CS[IU].GetLocation(), B = CS[IL].GetLocation(), C = CS[IF].GetLocation();
		const double La = FVector::Dist(A, B), Lb = FVector::Dist(B, C);
		FVector AT = Hock - A;
		double Dd = AT.Size();
		if (Dd < 1e-3 || La < 1e-3 || Lb < 1e-3) continue;
		const FVector UDir = AT / Dd;
		Dd = FMath::Clamp(Dd, FMath::Abs(La - Lb) + 0.01 * CmPerM, (La + Lb) * 0.999);
		const double X = (La * La - Lb * Lb + Dd * Dd) / (2.0 * Dd);
		const double H = FMath::Sqrt(FMath::Max(0.0, La * La - X * X));
		// the stifle bends forward, the elbow back
		FVector Pole = bHind ? Fwd : -Fwd;
		Pole = (Pole - UDir * FVector::DotProduct(Pole, UDir)).GetSafeNormal();
		if (Pole.IsNearlyZero()) Pole = bHind ? Fwd : -Fwd;
		const FVector Bn = A + UDir * X + Pole * H;
		const FVector HockT = A + UDir * Dd;
		const FQuat Q1 = FQuat::FindBetweenNormals((B - A).GetSafeNormal(), (Bn - A).GetSafeNormal());
		const FQuat RotU = Q1 * CS[IU].GetRotation();
		const FVector C1 = Bn + Q1.RotateVector(C - B);
		const FQuat Q2 = FQuat::FindBetweenNormals((C1 - Bn).GetSafeNormal(), (HockT - Bn).GetSafeNormal());
		const FQuat RotL = Q2 * Q1 * CS[IL].GetRotation();
		// the foot (metatarsus / pastern) stays as it stands at rest; in the swing the paw folds back a little
		const float Fold = FootZ[k] > 0.f ? FMath::Clamp(FootZ[k] / 0.1f, 0.f, 1.f) : 0.f;
		const FQuat RotF = PitchDown(FMath::DegreesToRadians((bHind ? -18.f : 25.f) * Fold)) * RefCS[IF].GetRotation();
		const int32 PU = Parent[IU];
		const FQuat ParU = PU == INDEX_NONE ? FQuat::Identity : CS[PU].GetRotation();
		Local[IU].SetRotation((ParU.Inverse() * RotU).GetNormalized());
		Local[IL].SetRotation((RotU.Inverse() * RotL).GetNormalized());
		Local[IF].SetRotation((RotL.Inverse() * RotF).GetNormalized());
	}
	for (int32 i = 0; i < N; ++i) Mesh->BoneSpaceTransforms[i] = Local[i];
	Mesh->MarkRefreshTransformDirty();
}

// =================================================================================================
// The pack (UDragonHuntSubsystem)
// =================================================================================================

void UDragonHuntSubsystem::EnsurePackActors()
{
	UWorld* W = GetWorld();
	if (!W) return;
	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	SP.ObjectFlags |= RF_Transient;
	while (HoundActors.Num() < 3)
	{
		ADragonHound* H = W->SpawnActor<ADragonHound>(ADragonHound::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
		if (!H) break;
		const int32 I = HoundActors.Num();
		H->Setup(I, HoundNames[I]);
		H->SetGround([this](double X, double Y) { return Terrain.HeightAt(X, Y); });
		HoundActors.Add(H);
	}
	if (!HandlerActor)
	{
		FDragonPeopleLibrary::Get().Load();
		HandlerActor = W->SpawnActor<ADragonPerson>(ADragonPerson::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
		if (HandlerActor)
		{
			// Gauti: the Hand of Hounds, a cow-horn on a thong (the horn-man's body until M7 gives him his own).
			FDragonPersonKit Kit = FDragonPersonKits::ForRole(EHuntRole::HornMan, FName(TEXT("raudlag")), 0x47617574u);
			Kit.Body = FName(TEXT("tiund_hornman"));
			if (const FPeopleBody* B = FDragonPeopleLibrary::Get().Body(Kit.Body)) Kit.Height = B->HeightM;
			HandlerActor->BindRecord(910000, Kit);
		}
		Handler = FHuntPerson();
		Handler.Id = FName(TEXT("npc_gauti"));
		Handler.Role = EHuntRole::HornMan;
		Handler.Seed = 0x47617574u;
		Handler.Speed = 1.5f;
		Handler.Tier = 0;
	}
}

void UDragonHuntSubsystem::KennelPack(const FVector& AtM, bool bOff)
{
	if (bOff)
	{
		PackState = EPackState::Off;
		NumHounds = 0;
		for (ADragonHound* H : HoundActors) if (H) H->SetActorHiddenInGame(true);
		if (HandlerActor) HandlerActor->SetActorHiddenInGame(true);
		bPackStory = false;
		return;
	}
	EnsurePackActors();
	KennelM = AtM;
	PackState = EPackState::Kennel;
	bPackStaged = false;
	ThokaT = -1.f;
	NumHounds = 3;
	bPackCast = bPackRecall = false;
	bPartyIsFreeRoam = false;
	for (int32 i = 0; i < 3; ++i)
	{
		Hounds[i] = Sc::Mind();
		Hounds[i].Index = i;
		Hounds[i].Pos = DragonBridge::ToVec3(AtM + FVector(2.0 + 1.5 * i, -1.5 + 1.5 * i, 0.0));
	}
	Handler.PosM = AtM;
	Handler.PosM.Z = Terrain.HeightAt(AtM.X, AtM.Y);
	Handler.Act = EHuntAct::Guard;
	for (ADragonHound* H : HoundActors) if (H) H->SetActorHiddenInGame(!H->HasBody());
	if (HandlerActor) HandlerActor->SetActorHiddenInGame(false);
	UE_LOG(LogDragon, Log, TEXT("[Hunt] hounds at heel by Gauti at (%.0f, %.0f)"), AtM.X, AtM.Y);
}

void UDragonHuntSubsystem::StartPack(const FVector& OriginM, FName Why, int32 InNum, bool bStory)
{
	EnsurePackActors();
	const bool bFresh = PackState == EPackState::Off;
	NumHounds = FMath::Clamp(InNum, 1, 3);
	if (bFresh || PackState == EPackState::Home)
	{
		KennelM = OriginM;
		for (int32 i = 0; i < 3; ++i)
		{
			Hounds[i] = Sc::Mind();
			Hounds[i].Index = i;
			Hounds[i].Pos = DragonBridge::ToVec3(OriginM + FVector(2.0 + 1.5 * i, -1.5 + 1.5 * i, 0.0));
		}
		Handler.PosM = OriginM;
	}
	for (int32 i = 0; i < 3; ++i) { Hounds[i].Breaks = 0; if (Hounds[i].M == Sc::Mode::Recall) Hounds[i].M = Sc::Mode::Heel; }
	PackState = EPackState::Out;
	PackOriginM = OriginM;
	PackLeadM = Scent.Newest() ? DragonBridge::ToFVector(Scent.Newest()->Pos) : OriginM;
	bPackStaged = false;
	ThokaT = -1.f;
	bPackCast = true;
	bPackRecall = false;
	bPackStory = bStory;
	bPartyIsFreeRoam = false;
	PackBreaks = 0;
	SinceBayS = 1e9;
	for (int32 i = 0; i < HoundActors.Num(); ++i) if (HoundActors[i]) HoundActors[i]->SetActorHiddenInGame(i >= NumHounds || !HoundActors[i]->HasBody());
	if (HandlerActor) HandlerActor->SetActorHiddenInGame(false);
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) { WS->SetFlag(TEXT("hounds.out"), 1); WS->SetFlag(TEXT("hounds.lost"), 0); WS->SetFlag(TEXT("hounds.bayed"), 0); }
	UE_LOG(LogDragon, Display, TEXT("[Hunt] hounds out (%s) from (%.0f, %.0f): %d dog(s) %s%s%s, Gauti behind; the line has %d points (newest %.0f min old)"),
		*Why.ToString(), OriginM.X, OriginM.Y, NumHounds, HoundDisplay[0], NumHounds > 1 ? TEXT(", ") : TEXT(""), NumHounds > 1 ? (NumHounds > 2 ? TEXT("Él, Þoka") : TEXT("Él")) : TEXT(""),
		Scent.Num(), Scent.Newest() ? (GameHoursNow() - Scent.Newest()->T) * 60.0 : -1.0);
}

void UDragonHuntSubsystem::RecallPack(FName Why)
{
	if (PackState != EPackState::Out) return;
	PackState = EPackState::Home;
	bPackStaged = false;
	if (bPartyIsFreeRoam) FreeRoamLastPartyS = PlayS;   // the fair-play spacing runs from the moment a party is called in
	bPackCast = false;
	bPackRecall = true;
	Handler.HornT = 1.2f;   // the whistle (the horn pose for a moment)
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(TEXT("hounds.out"), 0);
	UE_LOG(LogDragon, Display, TEXT("[Hunt] hounds called in (%s): breaks=%d, Gauti whistles them off"), *Why.ToString(), PackBreaks);
}

void UDragonHuntSubsystem::GetHounds(TArray<FHoundView>& Out) const
{
	Out.Reset();
	if (PackState == EPackState::Off) return;
	for (int32 i = 0; i < NumHounds; ++i)
	{
		FHoundView V;
		V.PosM = DragonBridge::ToFVector(Hounds[i].Pos);
		V.YawRad = (float)Hounds[i].YawRad;
		V.Mode = (uint8)Hounds[i].M;
		V.Scent = (float)Hounds[i].ScentNow;
		V.Name = HoundNames[i];
		V.bBaying = Hounds[i].M == Sc::Mode::Bay;
		Out.Add(V);
	}
}

bool UDragonHuntSubsystem::GetHandler(FVector& OutM) const
{
	if (PackState == EPackState::Off || !HandlerActor) return false;
	OutM = Handler.PosM;
	return true;
}

void UDragonHuntSubsystem::StagePack(const TArray<FVector>& HoundsM, const TArray<uint8>& Modes, const FVector& HandlerM, float YawRad, float SpeedMS)
{
	EnsurePackActors();
	PackState = EPackState::Out;
	NumHounds = FMath::Clamp(HoundsM.Num(), 1, 3);
	PackStagedSpeed = SpeedMS;
	for (int32 i = 0; i < NumHounds; ++i)
	{
		Hounds[i] = Sc::Mind();
		Hounds[i].Index = i;
		FVector P = HoundsM[i];
		P.Z = Terrain.HeightAt(P.X, P.Y);
		Hounds[i].Pos = DragonBridge::ToVec3(P);
		Hounds[i].YawRad = YawRad + 0.25 * (i - 1);
		const uint8 M = Modes.IsValidIndex(i) ? Modes[i] : (uint8)Sc::Mode::Track;
		Hounds[i].M = (Sc::Mode)FMath::Min<uint8>(M, (uint8)Sc::Mode::Count - 1);
	}
	Handler.PosM = HandlerM;
	Handler.PosM.Z = Terrain.HeightAt(HandlerM.X, HandlerM.Y);
	Handler.YawRad = Handler.HeadYawRad = YawRad;
	Handler.Act = SpeedMS > 2.5f ? EHuntAct::Run : (SpeedMS > 0.2f ? EHuntAct::Walk : EHuntAct::Point);
	Handler.bMoving = SpeedMS > 0.2f;
	Handler.VelM = FVector(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0) * FMath::Min(SpeedMS, 3.6f);
	bPackStaged = true;
	for (int32 i = 0; i < HoundActors.Num(); ++i) if (HoundActors[i]) HoundActors[i]->SetActorHiddenInGame(i >= NumHounds || !HoundActors[i]->HasBody());
	if (HandlerActor) HandlerActor->SetActorHiddenInGame(false);
}

void UDragonHuntSubsystem::TickHandler(float Dt, const FVector& DragonM)
{
	// Gauti: on foot behind his lead dog (15-25 m back), never nearer the dragon than 28 m; when they bay he comes
	// up to ~35 m and points with that twice-broken finger; he whistles them in and walks home.
	FHuntPerson& G = Handler;
	FVector Want = G.PosM;
	float Speed = 0.f;
	bool bPoint = false;
	if (PackState == EPackState::Out && NumHounds > 0)
	{
		const FVector Lead = DragonBridge::ToFVector(Hounds[0].Pos);
		const bool bBay = Hounds[0].M == Sc::Mode::Bay || (NumHounds > 1 && Hounds[1].M == Sc::Mode::Bay);
		if (bBay)
		{
			const FVector Away = (G.PosM - DragonM).GetSafeNormal2D();
			Want = DragonM + (Away.IsNearlyZero() ? FVector(1.0, 0.0, 0.0) : Away) * 35.0;
			Speed = FVector::Dist2D(G.PosM, Want) > 3.0 ? 3.4f : 0.f;
			bPoint = true;
		}
		else if (Hounds[0].M == Sc::Mode::Cast && FVector::Dist2D(G.PosM, PackLeadM) > 8.0)
		{
			// nobody owns the line yet: he takes the dogs to where the man said he was (they cast round him as he goes)
			Want = PackLeadM;
			Speed = 2.4f;
		}
		else if (FVector::Dist2D(G.PosM, Lead) > 22.0)
		{
			Want = Lead;
			Speed = FVector::Dist2D(G.PosM, Lead) > 60.0 ? 3.6f : 1.7f;
		}
	}
	else if (PackState == EPackState::Home || PackState == EPackState::Kennel)
	{
		Want = KennelM;
		Speed = FVector::Dist2D(G.PosM, KennelM) > 2.0 ? 1.5f : 0.f;
	}
	// never closer to him than 28 m (the dog-man knows better)
	if (DragonM.X != 0.0 || DragonM.Y != 0.0)
	{
		const FVector Off = Want - DragonM;
		if (Off.Size2D() < 28.0) Want = DragonM + (Off.Size2D() > 0.1 ? Off.GetSafeNormal2D() : FVector(1.0, 0.0, 0.0)) * 28.0;
	}
	G.bMoving = false;
	G.VelM = FVector::ZeroVector;
	const FVector D(Want.X - G.PosM.X, Want.Y - G.PosM.Y, 0.0);
	const double Len = D.Size2D();
	if (Speed > 0.f && Len > 0.3)
	{
		const double Step = FMath::Min(Len, (double)Speed * Dt);
		const FVector Dir = D / Len;
		const FVector Next = G.PosM + Dir * Step;
		if (Terrain.DepthAt(Next.X, Next.Y) < 0.5)   // he walks round the burn, not through the lake
		{
			G.PosM = Next;
			G.YawRad = G.HeadYawRad = FMath::Atan2(Dir.Y, Dir.X);
			G.bMoving = true;
			G.VelM = Dir * Speed;
		}
	}
	G.PosM.Z = Terrain.HeightAt(G.PosM.X, G.PosM.Y);
	G.HornT = FMath::Max(0.f, G.HornT - Dt);
	G.Act = G.HornT > 0.f ? EHuntAct::HornBlow : (G.bMoving ? (Speed > 2.5f ? EHuntAct::Run : EHuntAct::Walk) : (bPoint ? EHuntAct::Point : EHuntAct::Guard));
	if (bPoint && !G.bMoving)
	{
		const FVector To = DragonM - G.PosM;
		G.YawRad = G.HeadYawRad = FMath::Atan2(To.Y, To.X);
	}
	G.Mind.St = PackState == EPackState::Out ? EHuntState::Alert : EHuntState::Calm;
}

void UDragonHuntSubsystem::TickPack(float Dt)
{
	if (PackState == EPackState::Off) return;
	ADragonPawn* Pawn = PawnRef.Get();
	const FVector DragonM = Pawn ? Pawn->GetPosM() : FVector::ZeroVector;
	SinceBayS += Dt;
	if (bPackStaged)
	{
		// held places (shots, the set piece): the baying ones still give tongue
		for (int32 i = 0; i < NumHounds; ++i)
			if (Hounds[i].M == Sc::Mode::Bay && i == 0 && !bFrozen)
			{
				BayNoiseT -= Dt;
				if (BayNoiseT <= 0.f) { BayNoiseT = 1.3f; DragonStorySfx::Bark(this, DragonBridge::ToFVector(Hounds[i].Pos) * DragonUnits::M); SinceBayS = 0.0; }
			}
		if (ThokaT > 0.f && !bFrozen)
		{
			ThokaT -= Dt;
			if (ThokaT <= 0.f)
			{
				// Gauti's whistle wins: she turns and trots back, and he calls the others in with her.
				UE_LOG(LogDragon, Display, TEXT("[Hunt] Þoka turns back to Gauti's whistle; the hounds go home"));
				if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(TEXT("hounds.thoka"), 1);
				bPackStaged = false;
				for (int32 i = 0; i < NumHounds; ++i) Hounds[i].M = Sc::Mode::Recall;
				RecallPack(FName(TEXT("gauti_whistles")));
			}
		}
	}
	if (!bPackStaged)
	{
		Sc::Senses S;
		S.Dragon = DragonBridge::ToVec3(DragonM);
		S.bDragonOnFeet = Pawn && Pawn->IsGrounded() && !Pawn->IsSwimming() && !Pawn->IsCaptive();
		float WindS = 5.f;
		S.WindTo = DragonBridge::ToVec3(GetWindToM(&WindS));
		S.WindSpeed = WindS;
		S.Now = GameHoursNow();
		S.Rain01 = GetRain01();
		S.Handler = DragonBridge::ToVec3(Handler.PosM);
		S.bCast = PackState == EPackState::Out && bPackCast;
		S.bRecall = PackState == EPackState::Home || PackState == EPackState::Kennel;
		S.bFear = SinceHuff < 0.35 && FVector::Dist2D(DragonM, DragonBridge::ToFVector(Hounds[0].Pos)) < 60.0;
		Sc::HoundParams HP;
		HP.SpeedMul = Wall.P.HoundSpeedMul;
		HP.ScentMul = Wall.P.ScentMul;
		int32 GaveUp = 0;
		for (int32 i = 0; i < NumHounds; ++i)
		{
			Sc::Mind& H = Hounds[i];
			const DragonCore::Vec3 Prev = H.Pos;
			Sc::StepOut O;
			Sc::Step(H, Scent, S, HP, Dt, O);
			// a dog goes round deep water rather than through it (the burn's ford is shallow; the lake is not)
			if (Terrain.DepthAt(H.Pos.X, H.Pos.Y) > 0.55) { H.Pos = Prev; H.Vel = DragonCore::Vec3(); }
			H.Pos.Z = Terrain.HeightAt(H.Pos.X, H.Pos.Y);
			if (O.bStartedBay)
			{
				UE_LOG(LogDragon, Display, TEXT("[Hunt] %s gives tongue: he is %.0f m off, on his feet"), HoundDisplay[i], FVector::Dist2D(DragonM, DragonBridge::ToFVector(H.Pos)));
				if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->AddFlag(TEXT("hounds.bayed"), 1);
				PartyContactS = PlayS;
			}
			if (O.bBaying)
			{
				SinceBayS = 0.0;
				// the bay marks him for every hood-man within 300 m (SYS_Hunters §2: Hound)
				BayNoiseT -= Dt;
				if (BayNoiseT <= 0.f && i == 0)
				{
					BayNoiseT = 1.6f;
					Noise(DragonM, 300.f, EHuntNoise::Horn, 0.05f);
					DragonStorySfx::Bark(this, DragonBridge::ToFVector(H.Pos) * DragonUnits::M);
					RecordSign(DragonCore::Hunt::Wall::Sign::Tracks, DragonM, true);
				}
			}
			if (O.bLostRun && PackState == EPackState::Out)
			{
				// count a broken line once per outing per spot (all three dogs lose it at the same water)
				static FVector LastLostM = FVector(1e9);
				const FVector At = DragonBridge::ToFVector(H.Pos);
				if (FVector::Dist2D(At, LastLostM) > 40.0)
				{
					LastLostM = At;
					++PackBreaks;
					const int32 LS = Scent.IndexOfSeq(H.LastSeq);
					const int32 NextI = LS >= 0 && LS + 1 < Scent.Num() ? LS + 1 : -1;
					const TCHAR* How = NextI >= 0 && Scent.At(NextI).bBreakBefore ? TEXT("water or flight") : TEXT("a cold line");
					UE_LOG(LogDragon, Display, TEXT("[Hunt] the hounds lose the line at (%.0f, %.0f): %s (breaks=%d)"), At.X, At.Y, How, PackBreaks);
					if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(TEXT("hounds.lost"), PackBreaks);
				}
			}
			if (O.bGaveUp) ++GaveUp;
			if (H.M == Sc::Mode::Recall || H.M == Sc::Mode::Heel) ++GaveUp;
		}
		if (PackState == EPackState::Out && GaveUp >= NumHounds * 2 && !bPackStory) RecallPack(FName(TEXT("gave_up")));
		TickHandler(Dt, DragonM);
		// home: a free-roam party goes when it is back with Gauti far from him; the story pack stays at the kennel
		if (PackState == EPackState::Home)
		{
			bool bAllIn = true;
			for (int32 i = 0; i < NumHounds; ++i) bAllIn &= Hounds[i].M == Sc::Mode::Heel;
			if (bAllIn && FVector::Dist2D(Handler.PosM, KennelM) < 6.0)
			{
				if (bPartyIsFreeRoam) { KennelPack(FVector::ZeroVector, true); UE_LOG(LogDragon, Log, TEXT("[Hunt] the free-roam party is home")); return; }
				PackState = EPackState::Kennel;
			}
		}
	}
	// bodies
	for (int32 i = 0; i < HoundActors.Num() && i < NumHounds; ++i)
	{
		ADragonHound* A = HoundActors[i];
		if (!A) continue;
		const Sc::Mind& H = Hounds[i];
		ADragonHound::FPose P;
		P.PosM = DragonBridge::ToFVector(H.Pos);
		P.YawRad = (float)H.YawRad;
		P.SpeedMS = bPackStaged ? ((Sc::Mode)H.M == Sc::Mode::Track || (Sc::Mode)H.M == Sc::Mode::Cast ? PackStagedSpeed : 0.f) : (float)H.Vel.Length2D();
		P.bSniff = H.M == Sc::Mode::Cast || H.M == Sc::Mode::Lost || (H.M == Sc::Mode::Track && P.SpeedMS < 8.5f);
		P.bBay = H.M == Sc::Mode::Bay;
		P.bAlert = H.M == Sc::Mode::Heel && PackState == EPackState::Out;
		P.bLook = P.bBay || P.bAlert;
		P.LookAtM = DragonM;
		A->ApplyPose(P, Dt);
	}
	if (HandlerActor)
	{
		Handler.Tier = Pawn && FVector::Dist2D(Pawn->GetPosM(), Handler.PosM) < 60.0 ? 0 : 1;
		HandlerActor->SetTier(Handler.Tier);
		HandlerActor->UpdateFromRecord(Handler, bFrozen ? 0.f : Dt, Clock, Pawn ? DragonM : Handler.PosM + FVector(10.0, 0.0, 0.0));
	}
}
