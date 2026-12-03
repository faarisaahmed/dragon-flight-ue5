#include "DragonHuntTrap.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntM6b.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSea.h"
#include "DragonSky.h"
#include "DragonStorySfx.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonStickWallCore.h"
#include "Core/DragonTrapCore.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ProceduralMeshComponent.h"
#include "UObject/ConstructorHelpers.h"

// M6b (IMPL_M6 §15-§16): the set gear. Drop-nets over his logged boil-sites (a plunge inside one brings it down over him),
// net-curtains across the gaps he flies (Curtains), the fleyg-frames in Hagey's dunes (their crank's telegraph, the throw
// at his lead at 60 m/s; in offset pairs once Bracketing has come), the lure-ring round the seal pup (he comes down inside
// it: the frames are cued), wet hides and straw decoys at the camps (Hides and Straw). Bind is live only where capture is
// (C10: Saga from Ch V's beat): before it a net falls and he slips it.

namespace
{
	namespace Tr = DragonCore::Hunt::Trap;
	namespace HW = DragonCore::Hunt::Wall;

	bool Trap_Camera(const UWorld* W, FVector& OutM)
	{
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return false;
		OutM = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
		return true;
	}

	UStaticMesh* Trap_Kit(const TCHAR* Name)
	{
		const FString N(Name);
		for (const FString& P : { FString::Printf(TEXT("/Game/World/Village/%s/%s/StaticMeshes/%s.%s"), *N, *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Village/%s/%s.%s"), *N, *N, *N) })
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet)) return M;
		return nullptr;
	}

	constexpr int32 SlotLine = 0, SlotDrop0 = 1, SlotCurtain0 = 6;
}

// =================================================================================================
// ADragonHuntNetSheets
// =================================================================================================

ADragonHuntNetSheets::ADragonHuntNetSheets()
{
	PrimaryActorTick.bCanEverTick = false;
	USceneComponent* Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> Mat(TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (Mat.Succeeded()) NetMaterial = Mat.Object;
	for (int32 k = 0; k < NumSlots; ++k)
	{
		UProceduralMeshComponent* PM = CreateDefaultSubobject<UProceduralMeshComponent>(*FString::Printf(TEXT("Sheet%d"), k));
		PM->SetupAttachment(Root);
		PM->SetUsingAbsoluteLocation(true);
		PM->SetUsingAbsoluteRotation(true);
		PM->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PM->SetCanEverAffectNavigation(false);
		PM->SetCastShadow(true);
		PM->SetVisibility(false);
		Meshes.Add(PM);
		LastKey[k] = FVector4(0, 0, 0, -1);
	}
}

namespace
{
	/** A cord from P to Q as a ribbon Wd wide facing N (both faces), sagging Sg (metres) at its middle, in Segs pieces. */
	void Sheet_Cord(TArray<FVector>& V, TArray<FVector>& Nm, TArray<FVector2D>& UV, TArray<int32>& Tri, const FVector& Origin,
		const FVector& P, const FVector& Q, const FVector& N, float Wd, float Sg, int32 Segs)
	{
		const FVector Along = (Q - P).GetSafeNormal();
		const FVector Side = FVector::CrossProduct(Along, N).GetSafeNormal() * (0.5f * Wd);
		const int32 Base = V.Num();
		for (int32 i = 0; i <= Segs; ++i)
		{
			const float T = (float)i / Segs;
			const FVector C = FMath::Lerp(P, Q, (double)T) - FVector(0.0, 0.0, Sg * 4.f * T * (1.f - T)) - Origin;
			V.Add(C - Side); V.Add(C + Side);
			Nm.Add(N); Nm.Add(N);
			UV.Add(FVector2D(T, 0.0)); UV.Add(FVector2D(T, 1.0));
		}
		for (int32 i = 0; i < Segs; ++i)
		{
			const int32 A = Base + i * 2;
			Tri.Append({ A, A + 2, A + 1, A + 1, A + 2, A + 3 });     // front
			Tri.Append({ A, A + 1, A + 2, A + 1, A + 3, A + 2 });     // back
		}
	}

	void Sheet_Paint(ADragonHuntNetSheets* Owner, UProceduralMeshComponent* PM, UMaterialInterface* Mat, float Glint)
	{
		UMaterialInstanceDynamic* MID = Cast<UMaterialInstanceDynamic>(PM->GetMaterial(0));
		if (!MID && Mat) { MID = UMaterialInstanceDynamic::Create(Mat, Owner); PM->SetMaterial(0, MID); }
		if (MID) MID->SetVectorParameterValue(TEXT("Color"), FMath::Lerp(FLinearColor(0.05f, 0.038f, 0.026f), FLinearColor(0.55f, 0.5f, 0.38f), FMath::Clamp(Glint, 0.f, 1.f) * 0.6f));
	}
}

void ADragonHuntNetSheets::DrawSheet(int32 Slot, const FVector& A, const FVector& B, const FVector& C, const FVector& D, float CellM, float Sag, float Glint, bool bShow)
{
	if (!Meshes.IsValidIndex(Slot) || !Meshes[Slot]) return;
	UProceduralMeshComponent* PM = Meshes[Slot];
	if (!bShow) { if (PM->IsVisible()) PM->SetVisibility(false); LastKey[Slot] = FVector4(0, 0, 0, -1); return; }
	const FVector Sum = A + B * 3.0 + C * 7.0 + D * 11.0;
	const FVector4 Key(Sum.X, Sum.Y, Sum.Z, FMath::RoundToFloat(Glint * 10.f));
	if (PM->IsVisible() && FVector::Dist(FVector(Key.X, Key.Y, Key.Z), FVector(LastKey[Slot].X, LastKey[Slot].Y, LastKey[Slot].Z)) < 0.01 && Key.W == LastKey[Slot].W) return;
	LastKey[Slot] = Key;
	TArray<FVector> V; TArray<FVector> Nm; TArray<FVector2D> UV; TArray<int32> Tri;
	const FVector Origin = (A + B + C + D) * 0.25;
	const FVector N = FVector::CrossProduct(B - A, D - A).GetSafeNormal();
	const int32 NU = FMath::Clamp(FMath::CeilToInt32((float)FVector::Dist(A, B) / FMath::Max(0.4f, CellM)), 2, 60);
	const int32 NV = FMath::Clamp(FMath::CeilToInt32((float)FVector::Dist(A, D) / FMath::Max(0.4f, CellM)), 2, 60);
	const float Depth = (float)FVector::Dist(A, D);
	auto At = [&](float U, float Vv) { return FMath::Lerp(FMath::Lerp(A, B, (double)U), FMath::Lerp(D, C, (double)U), (double)Vv); };
	// the meshes' cords run both ways; the head rope and foot rope heavier
	for (int32 j = 0; j <= NV; ++j)
	{
		const float Vv = (float)j / NV;
		Sheet_Cord(V, Nm, UV, Tri, Origin, At(0.f, Vv), At(1.f, Vv), N, (j == 0 || j == NV) ? 0.06f : 0.025f, Sag * Depth * 0.25f, 6);
	}
	for (int32 i = 0; i <= NU; ++i)
	{
		const float U = (float)i / NU;
		Sheet_Cord(V, Nm, UV, Tri, Origin, At(U, 0.f), At(U, 1.f), N, (i == 0 || i == NU) ? 0.05f : 0.025f, Sag * 0.15f, FMath::Max(2, NV / 2));
	}
	PM->SetWorldLocationAndRotation(Origin * DragonUnits::M, FRotator::ZeroRotator);
	for (FVector& P : V) P *= DragonUnits::M;
	static const TArray<FLinearColor> NoColours;
	static const TArray<FProcMeshTangent> NoTangents;
	PM->ClearAllMeshSections();
	PM->CreateMeshSection_LinearColor(0, V, Tri, Nm, UV, NoColours, NoTangents, false);
	Sheet_Paint(this, PM, NetMaterial, Glint);
	if (!PM->IsVisible()) PM->SetVisibility(true);
}

void ADragonHuntNetSheets::DrawLine(int32 Slot, const FVector& A, const FVector& B, bool bShow)
{
	if (!Meshes.IsValidIndex(Slot) || !Meshes[Slot]) return;
	UProceduralMeshComponent* PM = Meshes[Slot];
	if (!bShow) { if (PM->IsVisible()) PM->SetVisibility(false); return; }
	TArray<FVector> V; TArray<FVector> Nm; TArray<FVector2D> UV; TArray<int32> Tri;
	const FVector Origin = (A + B) * 0.5;
	const float L = (float)FVector::Dist(A, B);
	Sheet_Cord(V, Nm, UV, Tri, Origin, A, B, FVector::UpVector, 0.05f, FMath::Min(4.f, L * 0.05f), 12);
	Sheet_Cord(V, Nm, UV, Tri, Origin, A, B, FVector::RightVector, 0.05f, FMath::Min(4.f, L * 0.05f), 12);
	for (FVector& P : V) P *= DragonUnits::M;
	PM->SetWorldLocationAndRotation(Origin * DragonUnits::M, FRotator::ZeroRotator);
	static const TArray<FLinearColor> NoColours;
	static const TArray<FProcMeshTangent> NoTangents;
	PM->ClearAllMeshSections();
	PM->CreateMeshSection_LinearColor(0, V, Tri, Nm, UV, NoColours, NoTangents, false);
	Sheet_Paint(this, PM, NetMaterial, 0.f);
	if (!PM->IsVisible()) PM->SetVisibility(true);
}

// =================================================================================================
// The set gear (UDragonHuntSubsystem)
// =================================================================================================

void UDragonHuntSubsystem::SetDropNets(bool bOn)
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	S.bDropNetsOn = bOn;
	AActor* Holder = S.SiteHolder.Get();
	UStaticMesh* Spar = Trap_Kit(TEXT("dropspar_a"));
	for (FHuntDropNetRec& Rr : S.DropNets)
	{
		Rr.N.bDropped = !bOn;
		Rr.N.bBurnt = false;
		Rr.DropT = -1.f;
		const ADragonSea* Sea = ADragonSea::Get(this);
		Rr.N.Centre.Z = Sea ? Sea->SurfaceM(Rr.N.Centre.X, Rr.N.Centre.Y) : 0.0;
		// the two spars at opposite corners, leaning in over the net
		for (int32 k = 0; k < 2; ++k)
		{
			TWeakObjectPtr<AActor>& Slot = k == 0 ? Rr.SparA : Rr.SparB;
			if (AActor* Old = Slot.Get()) Old->Destroy();
			Slot.Reset();
			if (!bOn || !Holder || !Spar || !GetWorld()) continue;
			const double Ang = Rr.N.YawRad + (k == 0 ? 0.785 : 0.785 + UE_DOUBLE_PI);
			const FVector C = DragonBridge::ToFVector(Rr.N.Centre) + FVector(FMath::Cos(Ang), FMath::Sin(Ang), 0.0) * (Rr.N.SizeM * 0.72);
			FActorSpawnParameters SP;
			SP.ObjectFlags |= RF_Transient;
			AActor* A = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
			if (!A) continue;
			UStaticMeshComponent* M = NewObject<UStaticMeshComponent>(A, TEXT("Spar"));
			M->SetStaticMesh(Spar);
			M->SetMobility(EComponentMobility::Movable);
			M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			A->SetRootComponent(M);
			M->RegisterComponent();
			// the spar leans in over the net (its +X toward the centre)
			A->SetActorLocationAndRotation(C * DragonUnits::M, FRotator(0.f, FMath::RadiansToDegrees((float)Ang) + 180.f, 0.f));
			Slot = A;
		}
	}
	UE_LOG(LogDragon, Display, TEXT("[Hunt] drop-nets %s over %d logged boil-site(s)"), bOn ? TEXT("hung") : TEXT("taken in"), S.DropNets.Num());
}

void UDragonHuntSubsystem::ArmLure(bool bArm)
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	S.bLureArmed = bArm;
	S.bLureSprung = false;
	S.Ring.bSprung = false;
	S.Ring.bCut = false;
	S.LureT = 0.f;
	for (FHuntFrameRec& F : S.Frames)
	{
		F.F.bArmed = bArm;
		F.F.bCued = false;
		F.F.S = Tr::FrameState::Idle;
		if (ADragonHuntStructure* A = F.Actor.Get()) A->SetActorHiddenInGame(!bArm);
	}
	for (const TWeakObjectPtr<ADragonHuntStructure>& St : Structures)
		if (ADragonHuntStructure* A = St.Get()) if (A->GetDef().Id == FName(TEXT("hagey_lure_stake"))) A->SetActorHiddenInGame(!bArm);
	// the herring boats idling in a crescent off the bay, no nets out (a tell, from the air)
	if (bArm)
	{
		if (!S.Ships.ContainsByPredicate([](const FHuntShipRec& Rr) { return Rr.Role == FName(TEXT("moored")); }))
			for (const FVector& B : S.BoatCrescent)
			{
				const float Yaw = FMath::Atan2((float)(S.BayM.Y - B.Y), (float)(S.BayM.X - B.X)) + UE_HALF_PI;
				SpawnShip(DragonCore::Hunt::Ship::Kind::WordBoat, FName(TEXT("moored")), B, Yaw);
			}
	}
	else
		for (FHuntShipRec& Rr : S.Ships) if (Rr.Role == FName(TEXT("moored"))) Rr.bDone = true;
	UE_LOG(LogDragon, Display, TEXT("[Hunt] the lure on Hagey %s: the pup on the strand, %d frames in the dunes, the ring staked r=%.0f m, %d boats idling"),
		bArm ? TEXT("set") : TEXT("lifted"), S.Frames.Num(), (float)S.Ring.RadiusM, S.BoatCrescent.Num());
}

void UDragonHuntSubsystem::SpringLure(FName Why)
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	if (S.bLureSprung) return;
	S.bLureSprung = true;
	S.Ring.bSprung = true;
	for (FHuntFrameRec& F : S.Frames) { F.F.bArmed = true; F.F.bCued = true; if (ADragonHuntStructure* A = F.Actor.Get()) A->SetActorHiddenInGame(false); }
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(TEXT("lure.sprung")), 1);
	UE_LOG(LogDragon, Display, TEXT("[Hunt] the lure-ring springs (%s): %d frames wind in the dunes"), *Why.ToString(), S.Frames.Num());
}

void UDragonHuntSubsystem::UpdateDoctrineHardware()
{
	if (!M6b.IsValid() || !bSpawned) return;
	FHuntM6b& S = M6();
	const bool bAllow = !bWallUnattended;
	// Bracketing: the frames fire in offset pairs
	S.bBracketing = Wall.Arrived(HW::Doctrine::Bracketing);
	// Curtains: a net-curtain across the gap he uses most (the busiest flyway cell's centre, strung across it at sea)
	if (bAllow && Wall.Arrived(HW::Doctrine::Curtains) && !S.bCurtainsUp)
	{
		S.bCurtainsUp = true;
		int32 BestI = -1, BestJ = -1, Best = 0;
		for (int32 j = 0; j < HW::FlywayRes; ++j)
			for (int32 i = 0; i < HW::FlywayRes; ++i)
				if (Wall.Flyway(i, j) > Best) { Best = Wall.Flyway(i, j); BestI = i; BestJ = j; }
		if (BestI >= 0)
		{
			const FVector C(-HW::HalfExtentM + (BestI + 0.5) * HW::FlywayCellM, -HW::HalfExtentM + (BestJ + 0.5) * HW::FlywayCellM, 0.0);
			FHuntCurtainRec Rr;
			Rr.Id = FName(TEXT("curtain_flyway"));
			Rr.C.A = DragonBridge::ToVec3(C - FVector(0.0, 140.0, 0.0));
			Rr.C.B = DragonBridge::ToVec3(C + FVector(0.0, 140.0, 0.0));
			Rr.C.A.Z = FMath::Max(0.0, Terrain.HeightAt(Rr.C.A.X, Rr.C.A.Y));
			Rr.C.B.Z = FMath::Max(0.0, Terrain.HeightAt(Rr.C.B.X, Rr.C.B.Y));
			Rr.C.Z0 = 2.0; Rr.C.Z1 = 42.0;
			UStaticMesh* Post = Trap_Kit(TEXT("curtainpost_a"));
			for (int32 k = 0; k < 2 && Post && GetWorld(); ++k)
			{
				FActorSpawnParameters SP;
				SP.ObjectFlags |= RF_Transient;
				AActor* A = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
				if (!A) continue;
				UStaticMeshComponent* M = NewObject<UStaticMeshComponent>(A, TEXT("Post"));
				M->SetStaticMesh(Post);
				M->SetMobility(EComponentMobility::Movable);
				M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				A->SetRootComponent(M);
				M->RegisterComponent();
				const FVector P = DragonBridge::ToFVector(k == 0 ? Rr.C.A : Rr.C.B);
				A->SetActorLocationAndRotation(P * DragonUnits::M, FRotator(0.f, k == 0 ? 90.f : -90.f, 0.f));
				(k == 0 ? Rr.PostA : Rr.PostB) = A;
			}
			S.Curtains.Add(Rr);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] doctrine=curtains in the world: a net-curtain across the flyway at (%.0f, %.0f) (used %d times)"), C.X, C.Y, Best);
		}
	}
	// Hides and Straw: wet hides round each camp's edge (crews stand behind them), two straw decoys out on the moor
	if (bAllow && Wall.Arrived(HW::Doctrine::HidesAndStraw) && !S.bHidesUp)
	{
		S.bHidesUp = true;
		for (const FHuntCampDef& C : Def.Camps)
		{
			if (C.Id == FName(TEXT("camp_ketill"))) continue;
			for (int32 k = 0; k < 4; ++k)
			{
				const double A = k * UE_DOUBLE_PI * 0.5 + 0.4;
				const FVector P = C.CentreM + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * (C.RadiusM * 0.9);
				FHuntStructureDef D;
				D.Id = FName(*FString::Printf(TEXT("%s_hide_%d"), *C.Id.ToString(), k));
				D.Kind = EHuntStructureKind::Prop;
				D.Mesh = FName(TEXT("hide_a"));
				D.PosM = FVector(P.X, P.Y, Terrain.HeightAt(P.X, P.Y));
				D.YawRad = (float)A;
				D.RadiusM = 1.6f;
				SpawnStructure(0, D);
				++S.ExtraStructures;
				Tr::Hide H;
				H.Pos = DragonBridge::ToVec3(D.PosM + FVector(0.0, 0.0, 1.2));
				H.YawRad = A;
				S.Hides.Add(H);
			}
			for (int32 k = 0; k < 2; ++k)
			{
				const double A = 1.2 + k * 2.4;
				const FVector P = C.CentreM + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * 150.0;
				FHuntStructureDef D;
				D.Id = FName(*FString::Printf(TEXT("%s_decoy_%d"), *C.Id.ToString(), k));
				D.Kind = EHuntStructureKind::Prop;
				D.Mesh = FName(TEXT("decoy_a"));
				D.PosM = FVector(P.X, P.Y, Terrain.HeightAt(P.X, P.Y));
				D.YawRad = (float)(A + 1.6);
				D.RadiusM = 4.f;
				SpawnStructure(0, D);
				++S.ExtraStructures;
				S.DecoysM.Add(D.PosM);
			}
		}
		UE_LOG(LogDragon, Display, TEXT("[Hunt] doctrine=hides_and_straw in the world: %d wet hides, %d straw decoys"), S.Hides.Num(), S.DecoysM.Num());
	}
	// Lures and Silver: the lure-ring is set on Hagey in free roam (the silver for sightings is the wall's own)
	if (bAllow && Wall.Arrived(HW::Doctrine::LuresAndSilver) && !S.bLureRingsUp && Wall.GetStoryReach() >= 2)
	{
		S.bLureRingsUp = true;
		ArmLure(true);
	}
}

void UDragonHuntSubsystem::ClearDoctrineHardware()
{
	// A new saga forgets what the Tíund learned (Wall.Reset): what those doctrines put up in the world comes down with it.
	// (Pass 2: Lantern Season's baskets, a curtain, hides and decoys and the lure-ring outlived the wall that called for them.)
	int32 Removed = 0;
	for (const TWeakObjectPtr<ADragonHuntStructure>& L : LanternBaskets) if (ADragonHuntStructure* A = L.Get()) { A->Destroy(); ++Removed; }
	LanternBaskets.Reset();
	bLanternsUp = false;
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	for (FHuntCurtainRec& C : S.Curtains)
	{
		if (AActor* A = C.PostA.Get()) A->Destroy();
		if (AActor* B = C.PostB.Get()) B->Destroy();
		++Removed;
	}
	if (ADragonHuntNetSheets* Sheets = S.Sheets.Get())
		for (int32 k = SlotCurtain0; k < ADragonHuntNetSheets::NumSlots; ++k) Sheets->DrawSheet(k, FVector::ZeroVector, FVector::ZeroVector, FVector::ZeroVector, FVector::ZeroVector, 1.f, 0.f, 0.f, false);
	S.Curtains.Reset();
	for (int32 i = Structures.Num() - 1; i >= 0; --i)
	{
		ADragonHuntStructure* A = Structures[i].Get();
		if (!A) continue;
		const FString Id = A->GetDef().Id.ToString();
		if (Id.Contains(TEXT("_hide_")) || Id.Contains(TEXT("_decoy_")))
		{
			Structures.RemoveAt(i);
			A->Destroy();
			S.ExtraStructures = FMath::Max(0, S.ExtraStructures - 1);
			++Removed;
		}
	}
	S.Hides.Reset();
	S.DecoysM.Reset();
	if (S.bLureRingsUp && (S.bLureArmed || S.bLureSprung)) ArmLure(false);
	S.bCurtainsUp = S.bHidesUp = S.bBracketing = S.bLureRingsUp = false;
	if (Removed) UE_LOG(LogDragon, Display, TEXT("[Hunt] the doctrines' gear taken down (%d pieces): a new saga, the Tíund have learned nothing yet"), Removed);
}

void UDragonHuntSubsystem::TickTraps(float Dt)
{
	FHuntM6b& S = M6();
	ADragonPawn* Pawn = PawnRef.Get();
	if (!Pawn) return;
	UWorld* W = GetWorld();
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (!S.Sheets.IsValid() && W)
	{
		FActorSpawnParameters SP;
		SP.ObjectFlags |= RF_Transient;
		S.Sheets = W->SpawnActor<ADragonHuntNetSheets>(ADragonHuntNetSheets::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
	}
	ADragonHuntNetSheets* Sheets = S.Sheets.Get();
	const FVector D = Pawn->GetPosM();
	const FVector DV = Pawn->GetVelocityM();
	const FVector Prev = S.bHavePrev ? S.PrevDragonM : D;
	S.PrevDragonM = D;
	S.bHavePrev = true;
	UDragonRestraintComponent* Rc = Pawn->GetRestraint();
	const bool bLive = IsCaptureAllowed();
	FVector Cam;
	const bool bCam = Trap_Camera(W, Cam);
	const ADragonSky* Sky = ADragonSky::Get(this);
	const float SunEl = Sky ? Sky->GetSunElevation() : 30.f;
	// where the sun is (its light shines along its forward: the sun lies the other way)
	float SunYaw = 0.f;
	if (Sky && Sky->Sun) { const FVector ToSun = -Sky->Sun->GetForwardVector(); SunYaw = FMath::Atan2((float)ToSun.Y, (float)ToSun.X); }

	// --- the drop-nets ------------------------------------------------------------------------------------
	for (int32 k = 0; k < S.DropNets.Num(); ++k)
	{
		FHuntDropNetRec& Rr = S.DropNets[k];
		const DragonCore::Vec3 A = DragonBridge::ToVec3(Prev), B = DragonBridge::ToVec3(D);
		if (S.bDropNetsOn && !Rr.N.bDropped && Tr::CrossesDropNet(Rr.N, A, B))
		{
			Rr.N.bDropped = true;
			Rr.DropT = 0.f;
			Rr.DropAt = D;
			++S.DropNetsFell;
			RecordSign(HW::Sign::Eating, D, true);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] the drop-net %s comes down over him at (%.0f, %.0f)%s"), *Rr.Id.ToString(), D.X, D.Y,
				bLive ? TEXT("") : TEXT(" (he slips it: Bind is not live yet)"));
			if (WS) WS->AddFlag(FName(TEXT("dropnet.fell")), 1);
			if (bLive && Rc)
			{
				FHuntHit H;
				H.Kind = ERestraintKind::ThrowNet;
				H.Attach = ERestraintAttach::Body;
				H.AtM = D;
				Rc->AddHit(H);
			}
		}
		const bool bNear = bCam && FVector::Dist2D(Cam, DragonBridge::ToFVector(Rr.N.Centre)) < 1800.0;
		if (Sheets && k < SlotCurtain0 - SlotDrop0)
		{
			const FVector C = DragonBridge::ToFVector(Rr.N.Centre);
			const double Hs = Rr.N.SizeM * 0.5;
			const FVector Ex(FMath::Cos(Rr.N.YawRad), FMath::Sin(Rr.N.YawRad), 0.0), Ey(-Ex.Y, Ex.X, 0.0);
			double Z = C.Z + Rr.N.HangM;
			if (Rr.DropT >= 0.f) { Rr.DropT += Dt; Z = FMath::Lerp(Z, C.Z + 0.1, FMath::Clamp(Rr.DropT / 1.2, 0.0, 1.0)); }
			const bool bShow = bNear && S.bDropNetsOn && (!Rr.N.bDropped || (Rr.DropT >= 0.f && Rr.DropT < 40.f));
			const float Glint = (float)Tr::GlintAt(DragonBridge::ToVec3(C), DragonBridge::ToVec3(Cam), SunEl, SunYaw);
			auto Q = [&](double U, double V) { return C + Ex * U + Ey * V + FVector(0.0, 0.0, Z - C.Z); };
			Sheets->DrawSheet(SlotDrop0 + k, Q(-Hs, -Hs), Q(Hs, -Hs), Q(Hs, Hs), Q(-Hs, Hs), 1.1f, 0.12f, Glint, bShow);
		}
	}

	// --- the curtains --------------------------------------------------------------------------------------
	for (int32 k = 0; k < S.Curtains.Num(); ++k)
	{
		FHuntCurtainRec& Rr = S.Curtains[k];
		DragonCore::Vec3 At;
		if (Tr::CrossesCurtain(Rr.C, DragonBridge::ToVec3(Prev), DragonBridge::ToVec3(D), &At))
		{
			const double V = DV.Size();
			Rr.C.bTorn = true;
			++S.CurtainHits;
			const double Bind = Tr::CurtainBind(V);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] he flies into the net-curtain %s at %.0f m/s: %s"), *Rr.Id.ToString(), V,
				Bind <= 0.0 ? TEXT("it tears, harmless and loud") : bLive ? TEXT("it wraps both wings") : TEXT("it falls away (Bind is not live yet)"));
			Noise(D, 1500.f, EHuntNoise::Structure, 0.05f);
			if (Bind > 0.0 && bLive && Rc)
				for (ERestraintAttach Wg : { ERestraintAttach::WingL, ERestraintAttach::WingR })
				{
					FHuntHit H;
					H.Kind = ERestraintKind::HandNet;
					H.Attach = Wg;
					H.AtM = D;
					H.BindMul = (float)(Bind / 44.0);
					Rc->AddHit(H);
				}
		}
		if (Sheets && SlotCurtain0 + k < ADragonHuntNetSheets::NumSlots)
		{
			const FVector A = DragonBridge::ToFVector(Rr.C.A), B = DragonBridge::ToFVector(Rr.C.B);
			const double Base = 0.5 * (A.Z + B.Z);
			const bool bShow = bCam && FVector::Dist2D(Cam, (A + B) * 0.5) < 2500.0 && !Rr.C.bTorn && !Rr.C.bBurnt;
			Sheets->DrawSheet(SlotCurtain0 + k, FVector(A.X, A.Y, Base + Rr.C.Z1), FVector(B.X, B.Y, Base + Rr.C.Z1), FVector(B.X, B.Y, Base + Rr.C.Z0),
				FVector(A.X, A.Y, Base + Rr.C.Z0), 2.0f, 0.05f, 0.f, bShow);
		}
	}

	// --- the lure-ring and its frames --------------------------------------------------------------------------
	const double Agl = D.Z - FMath::Max(0.0, Terrain.HeightAt(D.X, D.Y));
	if (S.bLureArmed && !S.bLureSprung)
	{
		if (Tr::AtTether(S.Ring, DragonBridge::ToVec3(S.RingStakeM), DragonBridge::ToVec3(D), Agl) && Pawn->IsGrounded())
		{
			S.Ring.bCut = true;
			S.bLureArmed = false;
			UE_LOG(LogDragon, Display, TEXT("[Hunt] he bites through the pup's tether from the ring's edge: the pup humps off into the surf, unhurt"));
			if (WS) WS->SetFlag(FName(TEXT("lure.cut")), 1);
			if (UStaticMeshComponent* Pup = S.Pup.Get()) Pup->SetVisibility(false);
		}
		else if (Tr::InsideRing(S.Ring, DragonBridge::ToVec3(D), Agl) || (Pawn->IsSwimming() && FVector::Dist2D(D, DragonBridge::ToFVector(S.Ring.Centre)) < S.Ring.RadiusM))
			SpringLure(FName(TEXT("inside the ring")));
	}
	Tr::FrameSenses Fs;
	Fs.Dragon = DragonBridge::ToVec3(D);
	Fs.DragonVel = DragonBridge::ToVec3(DV);
	Fs.bBracketing = S.bBracketing;
	Fs.bCaptureLive = bLive;
	TArray<FVector> Launches;
	for (FHuntFrameRec& F : S.Frames)
	{
		if (!F.F.bArmed) continue;
		// a clear line from the arm to him over the dunes (the heightfield; 6 probes)
		const FVector A = DragonBridge::ToFVector(F.F.Pos);
		bool bLos = true;
		for (int32 k = 1; k < 6 && bLos; ++k)
		{
			const FVector P = FMath::Lerp(A, D, k / 6.0);
			bLos = Terrain.HeightAt(P.X, P.Y) < P.Z - 0.5;
		}
		Fs.bLos = bLos;
		const Tr::FrameState Before = F.F.S;
		std::vector<Tr::Shot> Shots;
		Tr::StepFrame(F.F, Fs, Tr::FrameParams(), Dt, Shots);
		if (Before != Tr::FrameState::Winding && F.F.S == Tr::FrameState::Winding)
		{
			DragonStorySfx::FrameCrank(this, A * DragonUnits::M);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] %s winds (the crank-ratchet clacks)"), *F.Id.ToString());
		}
		if (ADragonHuntStructure* St = F.Actor.Get())
			St->SetActorRotation(FRotator(0.f, FMath::RadiansToDegrees((float)F.F.YawRad), 0.f));
		for (const Tr::Shot& Sh : Shots)
		{
			// Bracketing: the partner's net is thrown by the PARTNER frame (its own arm, its own lead at the offset point), which
			// then reloads; only a partner that is down (jammed, reloading, disarmed) leaves both nets to this frame.
			// (Pass 2: one frame used to loose both nets of a pair from the same arm at the same instant.)
			FVector From = A;
			DragonCore::Vec3 ShotVel = Sh.Vel;
			double Tti = Sh.Tti;
			FName By = F.Id;
			if (Sh.bPartner && S.Frames.IsValidIndex(F.F.Partner))
			{
				FHuntFrameRec& Pf = S.Frames[F.F.Partner];
				const bool bReady = Pf.F.bArmed && (Pf.F.S == Tr::FrameState::Idle || Pf.F.S == Tr::FrameState::Winding);
				if (bReady)
				{
					From = DragonBridge::ToFVector(Pf.F.Pos);
					ShotVel = Tr::Lead(Pf.F.Pos, Sh.Target, Fs.DragonVel, Tr::FrameParams().NetSpeed, &Tti);
					Pf.F.S = Tr::FrameState::Loosed;
					Pf.F.T = 0.0;
					Pf.F.bCued = false;
					Pf.F.YawRad = FMath::Atan2((float)(Sh.Target.Y - Pf.F.Pos.Y), (float)(Sh.Target.X - Pf.F.Pos.X));
					if (ADragonHuntStructure* PSt = Pf.Actor.Get()) PSt->SetActorRotation(FRotator(0.f, FMath::RadiansToDegrees((float)Pf.F.YawRad), 0.f));
					By = Pf.Id;
				}
			}
			// the throw: up a little for the arc (60 m/s, g 9.81)
			const FVector Vel = DragonBridge::ToFVector(ShotVel) + FVector(0.0, 0.0, 9.81 * 0.5 * Tti);
			const int32 Id = Projectiles.Launch(EHuntGear::HandNet, From + FVector(0.0, 0.0, 1.0), Vel, (float)Tti, INDEX_NONE, true);
			if (Sh.bPartner) { ++S.PartnerShots; S.LastPartnerFromM = From; }
			else { ++S.FrameShots; S.LastShotFromM = From; }
			UE_LOG(LogDragon, Display, TEXT("[Hunt] %s throws a fleyg-net at %.0f m/s (tti %.2f s%s) net=%d"), *By.ToString(), Vel.Size(), Tti,
				Sh.bPartner ? (By == F.Id ? TEXT(", the bracketing pair's second net (its partner is down)") : TEXT(", the bracketing partner")) : TEXT(""), Id);
			if (WS) WS->AddFlag(FName(TEXT("frames.loosed")), 1);
			bFirstThrowSeen = true;
		}
	}
	// a net shed (rolled or waggled off): the story's "out of it"
	float& PrevBind = S.PrevBind;
	const float BindNow = Rc ? Rc->GetBind() : 0.f;
	if (PrevBind > 0.f && BindNow <= 0.f && WS) { WS->AddFlag(FName(TEXT("bind.shed")), 1); UE_LOG(LogDragon, Display, TEXT("[Hunt] he is out of the net (bind 0)")); }
	if (BindNow > 0.f && PrevBind <= 0.f && WS) WS->AddFlag(FName(TEXT("bind.taken")), 1);
	PrevBind = BindNow;

	// --- hides dry in sun and wind (game hours) --------------------------------------------------------------
	if (S.Hides.Num())
	{
		double& LastH = S.HidesDriedH;
		const double NowH = GameHoursNow();
		if (LastH >= 0.0 && NowH > LastH)
		{
			const float Sun = FMath::Clamp(SunEl / 30.f, 0.f, 1.f) * (Sky ? 1.f - Sky->GetWeatherState().SunDim : 1.f);
			const float Wind = Sky ? (float)Sky->GetWind().Size() / 100.f : 5.f;
			for (Tr::Hide& H : S.Hides) Tr::DryHide(H, Sun, Wind, NowH - LastH);
		}
		LastH = NowH;
	}
}
