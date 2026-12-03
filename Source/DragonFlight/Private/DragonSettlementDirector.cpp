#include "DragonSettlementDirector.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHearths.h"
#include "DragonPawn.h"
#include "DragonPeopleLibrary.h"
#include "DragonPerson.h"
#include "DragonPlaces.h"
#include "DragonPlacesSubsystem.h"
#include "DragonSky.h"
#include "DragonStorySfx.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonApproachCore.h"
#include "Core/DragonPlacesCore.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DragonHoard.h"
#include "DragonFX.h"
#include "Engine/GameInstance.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "LandscapeProxy.h"
#include "Engine/OverlapResult.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Stats/Stats.h"

// IMPL_M5 §5.1. Every integrator here is an exact step (move by min(distance, speed * Dt)), so the offscreen
// game's 3 fps walks the same streets as 60 fps; nothing accumulates without a clamp.

namespace
{
	const FName VardvikId(TEXT("place_vardvik"));
	constexpr int32 PoolSize = 16;
	constexpr double DrawM = 300.0;         // villagers drawn within this of the camera
	constexpr double TierAM = 60.0;
	constexpr int32 VillagerCount = 26;
	constexpr int32 NumNightFishers = 3;
	constexpr float WalkMS = 1.3f, RunMS = 3.4f;
	constexpr double StareM = 160.0, FleeM = 220.0;
	constexpr float BarredAfterS = 120.f, AlarmBarredS = 180.f;
	const TCHAR* const IslanderBodies[3] = { TEXT("islander_woman"), TEXT("islander_oldman"), TEXT("islander_gaelwoman") };

	uint32 Hash(uint32 X)
	{
		X ^= X >> 16; X *= 0x7feb352du; X ^= X >> 15; X *= 0x846ca68bu; X ^= X >> 16;
		return X;
	}
	float Unit(uint32 Seed, uint32 Salt) { return (float)(Hash(Seed * 9781u + Salt * 6271u) & 0xFFFF) / 65535.f; }

	/** A story act name -> what the record does (DragonPersonSkeletal picks the clip). */
	EHuntAct ActFor(FName Act, bool& bOutSit, bool& bOutAlert)
	{
		bOutSit = false;
		bOutAlert = false;
		const FString A = Act.ToString();
		if (A == TEXT("tend") || A == TEXT("kneel")) return EHuntAct::Tend;
		if (A == TEXT("sit") || A == TEXT("row")) { bOutSit = true; return EHuntAct::Sit; }
		if (A == TEXT("work")) return EHuntAct::Work;
		if (A == TEXT("point")) return EHuntAct::Point;
		if (A == TEXT("stand")) { bOutAlert = true; return EHuntAct::Guard; }
		if (A == TEXT("walk")) return EHuntAct::Walk;
		// M8a: a fowler braced on his rope, a man lying on a ledge, cowering from the fire
		if (A == TEXT("brace")) return EHuntAct::Brace;
		if (A == TEXT("lying")) return EHuntAct::Lying;
		if (A == TEXT("cower")) return EHuntAct::Cower;
		return EHuntAct::Chat;   // idle, chat
	}

	UStaticMesh* LoadKit(const TCHAR* Name)
	{
		const FString N(Name);
		UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/World/Village/%s/%s/StaticMeshes/%s.%s"), *N, *N, *N, *N), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!M) M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/World/Village/%s/%s.%s"), *N, *N, *N), nullptr, LOAD_NoWarn | LOAD_Quiet);
		return M;
	}
}

UDragonSettlementDirector* UDragonSettlementDirector::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UDragonSettlementDirector>() : nullptr;
}

bool UDragonSettlementDirector::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UDragonSettlementDirector::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	bNoVillagers = FParse::Param(FCommandLine::Get(), TEXT("NoVillagers"));
}

void UDragonSettlementDirector::Deinitialize()
{
	Uncast(TEXT("*"));
	for (ADragonPerson* A : Pool) if (A) A->Destroy();
	Pool.Reset();
	if (Props) Props->Destroy();
	Props = nullptr;
	Super::Deinitialize();
}

TStatId UDragonSettlementDirector::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonSettlementDirector, STATGROUP_Tickables);
}

double UDragonSettlementDirector::GroundM(double X, double Y) const
{
	// The drawn ground: the landscape (its M3 terrain patches level the village's pads and Mór's cairn above or below
	// the raw heightmap), found by a trace that only takes the landscape (never a roof or a rock), else the heightmap.
	if (UWorld* W = GetWorld())
	{
		FCollisionObjectQueryParams O;
		O.AddObjectTypesToQuery(ECC_WorldStatic);
		FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonVillageGround), false);
		TArray<FHitResult> Hits;
		if (W->LineTraceMultiByObjectType(Hits, FVector(X, Y, 3000.0) * DragonUnits::M, FVector(X, Y, -300.0) * DragonUnits::M, O, Q))
			for (const FHitResult& H : Hits)
				if (H.GetActor() && H.GetActor()->IsA<ALandscapeProxy>()) return H.ImpactPoint.Z / DragonUnits::M;
	}
	const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	return (WS && WS->IsLoaded()) ? WS->HeightAt(X * DragonUnits::M, Y * DragonUnits::M) / DragonUnits::M : 0.0;
}

double UDragonSettlementDirector::SlopeDegAt(double X, double Y) const
{
	const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!WS || !WS->IsLoaded()) return 0.0;
	const double E = 1.5, Mc = DragonUnits::M;
	auto H = [&](double A, double B) { return WS->HeightAt(A * Mc, B * Mc) / Mc; };
	const double Gx = (H(X + E, Y) - H(X - E, Y)) / (2.0 * E), Gy = (H(X, Y + E) - H(X, Y - E)) / (2.0 * E);
	return FMath::RadiansToDegrees(FMath::Atan(FMath::Sqrt(Gx * Gx + Gy * Gy)));
}

bool UDragonSettlementDirector::FindStandSpot(const FVector& NearM, double SearchM, FVector& OutM, const TArray<FVector>* Avoid) const
{
	UWorld* W = GetWorld();
	if (!W) return false;
	auto Clear = [&](double X, double Y, double G)
	{
		if (G < 0.6 || SlopeDegAt(X, Y) > 22.0) return false;
		if (Avoid) for (const FVector& A : *Avoid) if (FVector::Dist2D(A, FVector(X, Y, 0.0)) < 1.3) return false;
		// nothing but the landscape within half a metre of a person's chest: not in a house, a wall or a rock
		TArray<FOverlapResult> Hits;
		FCollisionObjectQueryParams O;
		O.AddObjectTypesToQuery(ECC_WorldStatic);
		O.AddObjectTypesToQuery(ECC_WorldDynamic);
		FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonVillageStand), false);
		W->OverlapMultiByObjectType(Hits, FVector(X, Y, G + 1.0) * DragonUnits::M, FQuat::Identity, O, FCollisionShape::MakeSphere(0.5f * DragonUnits::M), Q);
		for (const FOverlapResult& R : Hits)
		{
			const AActor* A = R.GetActor();
			if (A && !A->IsA<ALandscapeProxy>() && !A->IsA<APawn>()) return false;
		}
		return true;
	};
	// the wanted spot, then rings outward (1.5 m apart, a spot every ~1.5 m round each), nearest first
	for (double R = 0.0; R <= SearchM + 0.01; R += 1.5)
	{
		const int32 N = R <= 0.0 ? 1 : FMath::Max(6, FMath::RoundToInt(2.0 * PI * R / 1.5));
		const double Off = Unit((uint32)(int32)(NearM.X * 13.0 + NearM.Y * 7.0), 3) * 2.0 * PI;
		for (int32 k = 0; k < N; ++k)
		{
			const double A = Off + 2.0 * PI * k / N;
			const double X = NearM.X + R * FMath::Cos(A), Y = NearM.Y + R * FMath::Sin(A);
			const double G = GroundM(X, Y);
			if (Clear(X, Y, G)) { OutM = FVector(X, Y, G); return true; }
		}
	}
	return false;
}

float UDragonSettlementDirector::HourNow() const
{
	const ADragonSky* S = ADragonSky::Get(GetWorld());
	return S ? S->Hours : 12.f;
}

// =================================================================================================
// Actors
// =================================================================================================

ADragonPerson* UDragonSettlementDirector::SpawnPerson(int32 Index, FName Body, uint32 Seed)
{
	UWorld* W = GetWorld();
	if (!W) return nullptr;
	FDragonPeopleLibrary::Get().Load();
	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	SP.ObjectFlags |= RF_Transient;
	ADragonPerson* A = W->SpawnActor<ADragonPerson>(ADragonPerson::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
	if (!A) return nullptr;
	FDragonPersonKit Kit = FDragonPersonKits::ForRole(EHuntRole::Crew, NAME_None, Seed);
	Kit.Body = Body;
	if (const FPeopleBody* B = FDragonPeopleLibrary::Get().Body(Body)) Kit.Height = B->HeightM;
	A->BindRecord(Index, Kit);
	return A;
}

void UDragonSettlementDirector::UpdateActor(ADragonPerson* A, const FHuntPerson& Rec, float Dt, const FVector& DragonM)
{
	if (!A) return;
	A->UpdateFromRecord(Rec, Dt, Clock, DragonM);
}

UStaticMeshComponent* UDragonSettlementDirector::MakeBoat()
{
	UWorld* W = GetWorld();
	if (!W) return nullptr;
	if (!Props)
	{
		FActorSpawnParameters SP;
		SP.ObjectFlags |= RF_Transient;
		Props = W->SpawnActor<AActor>(AActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
		if (!Props) return nullptr;
		USceneComponent* Root = NewObject<USceneComponent>(Props, TEXT("Root"));
		Props->SetRootComponent(Root);
		Root->RegisterComponent();
	}
	static UStaticMesh* Mesh = nullptr;
	if (!Mesh) Mesh = LoadKit(TEXT("faering_a"));
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Props, NAME_None, RF_Transient);
	if (Mesh) C->SetStaticMesh(Mesh);
	else C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")));
	if (!Mesh) C->SetRelativeScale3D(FVector(5.5, 1.4, 0.5));
	C->SetMobility(EComponentMobility::Movable);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetupAttachment(Props->GetRootComponent());
	C->RegisterComponent();
	return C;
}

// =================================================================================================
// The story cast
// =================================================================================================

void UDragonSettlementDirector::Cast(FName Id, const FVector& AtM, float YawDeg, FName Act, FName Body, const FVector* ToM, float SpeedMS)
{
	if (Id.IsNone()) return;
	FCastMember* M = CastMembers.FindByPredicate([Id](const FCastMember& C) { return C.Id == Id; });
	const FName WantBody = Body.IsNone() ? FName(TEXT("islander_gaelwoman")) : Body;
	if (M && M->Body != WantBody)
	{
		if (ADragonPerson* A = M->Actor.Get()) A->Destroy();
		M->Actor.Reset();
	}
	if (!M)
	{
		M = &CastMembers.AddDefaulted_GetRef();
		M->Id = Id;
	}
	M->Body = WantBody;
	const double Ground = GroundM(AtM.X, AtM.Y);
	M->bBoat = Ground < 0.3;    // open water: in a færing
	bool bSit = false, bAlert = false;
	const EHuntAct A = ActFor(Act, bSit, bAlert);
	M->RestAct = A;
	FHuntPerson& R = M->Rec;
	R = FHuntPerson();
	R.Id = Id;
	R.Role = EHuntRole::Crew;
	R.Seed = GetTypeHash(Id);
	R.Phase = Unit(R.Seed, 3) * 4.f;
	R.PosM = FVector(AtM.X, AtM.Y, M->bBoat ? 0.35 : FMath::Max(0.0, Ground));
	R.YawRad = R.HeadYawRad = FMath::DegreesToRadians(YawDeg);
	R.Speed = SpeedMS;
	R.Act = A;
	R.Sit = bSit ? 1.f : 0.f;
	R.bGroundSeat = true;
	R.Mind.St = bAlert ? EHuntState::Alert : EHuntState::Calm;
	R.Tier = 0;
	M->bTo = ToM != nullptr;
	M->ToM = ToM ? *ToM : AtM;
	M->SpeedMS = FMath::Max(0.2f, SpeedMS);
	if (!M->Actor.IsValid()) M->Actor = SpawnPerson(300000 + CastMembers.Num(), M->Body, R.Seed);
	if (M->bBoat && !M->Boat) M->Boat = MakeBoat();
	if (!M->bBoat && M->Boat) { M->Boat->DestroyComponent(); M->Boat = nullptr; }
	UE_LOG(LogDragon, Display, TEXT("[Cast] %s (%s) at (%.0f, %.0f, %.1f) %s%s%s"), *Id.ToString(), *M->Body.ToString(), R.PosM.X, R.PosM.Y, R.PosM.Z, *Act.ToString(),
		M->bBoat ? TEXT(" in a faering") : TEXT(""), ToM ? *FString::Printf(TEXT(", to (%.0f, %.0f) at %.1f m/s"), ToM->X, ToM->Y, M->SpeedMS) : TEXT(""));
}

void UDragonSettlementDirector::Uncast(FName Id)
{
	const bool bAll = Id == FName(TEXT("*"));
	for (int32 i = CastMembers.Num() - 1; i >= 0; --i)
	{
		FCastMember& M = CastMembers[i];
		if (!bAll && M.Id != Id) continue;
		if (ADragonPerson* A = M.Actor.Get()) A->Destroy();
		if (M.Boat) M.Boat->DestroyComponent();
		UE_LOG(LogDragon, Display, TEXT("[Cast] %s leaves"), *M.Id.ToString());
		CastMembers.RemoveAt(i);
	}
}

void UDragonSettlementDirector::SetCastHang(FName Id, bool bOn, double ZM)
{
	FCastMember* M = CastMembers.FindByPredicate([Id](const FCastMember& C) { return C.Id == Id; });
	if (!M) return;
	M->bHang = bOn && FMath::IsFinite(ZM);
	M->HangZ = M->bHang ? ZM : 0.0;
	if (M->bHang)
	{
		M->bTo = false;
		if (M->Boat) { M->Boat->DestroyComponent(); M->Boat = nullptr; }
		M->bBoat = false;
		M->Rec.PosM.Z = ZM;
	}
}

void UDragonSettlementDirector::SetCastPose(FName Id, const FVector& AtM, float YawDeg, EHuntAct Act)
{
	FCastMember* M = CastMembers.FindByPredicate([Id](const FCastMember& C) { return C.Id == Id; });
	if (!M || !FMath::IsFinite(AtM.X) || !FMath::IsFinite(AtM.Y)) return;
	M->bTo = false;
	M->Rec.PosM.X = AtM.X;
	M->Rec.PosM.Y = AtM.Y;
	if (M->bHang && FMath::IsFinite(AtM.Z)) M->HangZ = AtM.Z;
	M->Rec.YawRad = M->Rec.HeadYawRad = FMath::DegreesToRadians(YawDeg);
	if (Act != EHuntAct::Count)
	{
		M->Rec.Act = Act;
		M->RestAct = Act;
		M->Rec.Sit = 0.f;
		if (Act == EHuntAct::WindUp) M->Rec.WindUp = 0.01f;
		if (Act == EHuntAct::Throw) M->Rec.ThrowT = 0.01f;
	}
}

bool UDragonSettlementDirector::HasCast(FName Id) const
{
	return CastMembers.ContainsByPredicate([Id](const FCastMember& C) { return C.Id == Id; });
}

bool UDragonSettlementDirector::GetCastPos(FName Id, FVector& OutM) const
{
	const FCastMember* M = CastMembers.FindByPredicate([Id](const FCastMember& C) { return C.Id == Id; });
	if (!M) return false;
	OutM = M->Rec.PosM;
	return true;
}

void UDragonSettlementDirector::TickCast(float Dt, const FVector& CamM, const FVector& DragonM)
{
	for (FCastMember& M : CastMembers)
	{
		FHuntPerson& R = M.Rec;
		R.bMoving = false;
		R.VelM = FVector::ZeroVector;
		if (M.bTo)
		{
			const FVector D = FVector(M.ToM.X - R.PosM.X, M.ToM.Y - R.PosM.Y, 0.0);
			const double Len = D.Size2D();
			const double Step = FMath::Min(Len, (double)M.SpeedMS * Dt);
			if (Len > 0.05)
			{
				const FVector Dir = D / Len;
				R.PosM.X += Dir.X * Step;
				R.PosM.Y += Dir.Y * Step;
				R.YawRad = R.HeadYawRad = FMath::Atan2(Dir.Y, Dir.X);
				if (!M.bBoat)
				{
					R.bMoving = true;
					R.VelM = Dir * M.SpeedMS;
					R.Act = EHuntAct::Walk;
					R.Sit = 0.f;
				}
			}
			else
			{
				M.bTo = false;
				R.Act = M.RestAct;
			}
		}
		const double G = GroundM(R.PosM.X, R.PosM.Y);
		R.PosM.Z = M.bHang ? M.HangZ : M.bBoat ? 0.35 : FMath::Max(0.0, G);
		R.Tier = FVector::Dist2D(CamM, R.PosM) < TierAM ? 0 : 1;
		if (M.Boat)
		{
			M.Boat->SetWorldLocationAndRotation(FVector(R.PosM.X, R.PosM.Y, 0.0) * DragonUnits::M, FRotator(0.f, FMath::RadiansToDegrees(R.YawRad), 0.f));
		}
		UpdateActor(M.Actor.Get(), R, Dt, DragonM);
	}
}

// =================================================================================================
// The herring drive (IMPL_M5 §5.2)
// =================================================================================================

bool UDragonSettlementDirector::GetDriveShoal(FVector& OutM, bool& bOutDriven) const
{
	if (!bDriveOn) return false;
	OutM = FVector(Drive.PosM.X, Drive.PosM.Y, 0.0);
	bOutDriven = Drive.bDriven;
	return true;
}

void UDragonSettlementDirector::TickDrive(float Dt, const FVector& CamM, const FVector& DragonM)
{
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	const bool bWant = WS && WS->GetFlag(TEXT("herring.drive")) != 0;
	if (bWant && !bDriveOn)
	{
		// The shoal lies off Gylta, outside the harbour mouth; the cove is the drive's end (ch02.json gylta_off, cove).
		Drive = DragonCore::Drive::State();
		Drive.PosM = Drive.HomeM = DragonCore::Vec3(290.0, -1260.0, 0.0);
		Drive.GoalM = DragonCore::Vec3(0.0, -2050.0, 0.0);
		Drive.bDriven = WS->GetFlag(TEXT("herring.driven")) != 0;
		if (Drive.bDriven) Drive.PosM = Drive.GoalM;
		bDriveOn = true;
		UE_LOG(LogDragon, Display, TEXT("[Drive] the herring lie off Gylta at (290, -1260); the cove is at (0, -2050)%s"), Drive.bDriven ? TEXT(" (already driven)") : TEXT(""));
	}
	if (!bWant && bDriveOn)
	{
		bDriveOn = false;
		if (DriveFish) DriveFish->ClearInstances();
		return;
	}
	if (!bDriveOn) return;
	const ADragonPawn* P = Cast<ADragonPawn>(GetWorld() && GetWorld()->GetFirstPlayerController() ? GetWorld()->GetFirstPlayerController()->GetPawn() : nullptr);
	const double Agl = P ? (double)P->GetAGL() : 1e6;
	const UGameInstance* DGI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* DWS = DGI ? DGI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	auto Depth = [DWS](double X, double Y) { return (DWS && DWS->IsLoaded()) ? -DWS->HeightAt(X * DragonUnits::M, Y * DragonUnits::M) / DragonUnits::M : 10.0; };
	const bool bNow = DragonCore::Drive::Step(Drive, DriveParams, DragonBridge::ToVec3(DragonM), Agl, Dt, Depth);
	if (bNow && WS)
	{
		WS->SetFlag(TEXT("herring.driven"), 1);
		UE_LOG(LogDragon, Display, TEXT("[Drive] the shoal is in the cove at (%.0f, %.0f) after %.0f s of pushing"), Drive.PosM.X, Drive.PosM.Y, Drive.PushedS);
	}
	DriveLogS -= Dt;
	const double Push = DragonCore::Drive::PushFactor(Drive, DriveParams, DragonBridge::ToVec3(DragonM), Agl);
	if (DriveLogS <= 0.f && Push > 0.0)
	{
		DriveLogS = 3.f;
		UE_LOG(LogDragon, Display, TEXT("[Drive] push %.2f: the shoal at (%.0f, %.0f), %.0f m from the cove"), Push, Drive.PosM.X, Drive.PosM.Y, DragonCore::Dist2D(Drive.PosM, Drive.GoalM));
	}
	// The bait ball (drawn within 1.5 km of the camera): 120 herring milling 0.3-2.5 m under the surface.
	if (FVector::Dist2D(CamM, FVector(Drive.PosM.X, Drive.PosM.Y, 0.0)) > 1500.0) { if (DriveFish) DriveFish->ClearInstances(); return; }
	if (!DriveFish)
	{
		if (!Props) { if (UStaticMeshComponent* Tmp = MakeBoat()) Tmp->DestroyComponent(); }   // makes the holder actor
		UStaticMesh* Mesh = DragonHoard::LoadKitMesh(TEXT("/Game/World/Wildlife"), TEXT("herring_body"));
		if (!Props || !Mesh) return;
		DriveFish = NewObject<UInstancedStaticMeshComponent>(Props, TEXT("DriveFish"), RF_Transient);
		DriveFish->SetStaticMesh(Mesh);
		DriveFish->SetMobility(EComponentMobility::Movable);
		DriveFish->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		DriveFish->SetCastShadow(false);
		DriveFish->SetupAttachment(Props->GetRootComponent());
		DriveFish->RegisterComponent();
	}
	constexpr int32 NFish = 120;
	TArray<FTransform> Xf;
	Xf.Reserve(NFish);
	const double R = Drive.bDriven ? 26.0 : 14.0;   // in the cove they spread
	for (int32 i = 0; i < NFish; ++i)
	{
		const double A = Clock * (0.6 + 0.4 * Unit(i, 1)) * (i % 2 ? 1.0 : -1.0) + Unit(i, 2) * 2.0 * PI;
		const double Rr = R * FMath::Sqrt(Unit(i, 3));
		const double Z = -(0.3 + 2.2 * Unit(i, 4)) + 0.25 * FMath::Sin(Clock * 1.7 + i);
		const FVector Pm(Drive.PosM.X + Rr * FMath::Cos(A), Drive.PosM.Y + Rr * FMath::Sin(A), Z);
		const float Yaw = FMath::RadiansToDegrees((float)A) + (i % 2 ? 90.f : -90.f);
		Xf.Emplace(FRotator(0.f, Yaw, 30.f * FMath::Sin((float)Clock * 3.f + i)), Pm * DragonUnits::M, FVector(1.0));
	}
	if (DriveFish->GetInstanceCount() != NFish) { DriveFish->ClearInstances(); DriveFish->AddInstances(Xf, false, true); }
	else DriveFish->BatchUpdateInstancesTransforms(0, Xf, true, true);
	// The boil: now and then a fish breaks the surface in a spray (the signal the boats watch for).
	if (ADragonFX* FX = ADragonFX::Get(this); FX && FMath::FRand() < 1.5f * Dt)
	{
		const float A = FMath::FRand() * 2.f * PI;
		const FVector At = FVector(Drive.PosM.X + R * 0.7 * FMath::Cos(A), Drive.PosM.Y + R * 0.7 * FMath::Sin(A), 0.1) * DragonUnits::M;
		for (int32 k = 0; k < 4; ++k)
		{
			FDragonPuff Pf;
			Pf.Kind = EDragonPuff::Spray;
			const float B = FMath::FRand() * 2.f * PI;
			Pf.Pos = At;
			Pf.Vel = FVector(FMath::Cos(B) * 120.f, FMath::Sin(B) * 120.f, 220.f + 180.f * FMath::FRand());
			Pf.Drag = 0.9f; Pf.Gravity = 980.f; Pf.Life = 0.5f + 0.3f * FMath::FRand();
			Pf.Size0 = 6.f; Pf.Size1 = 30.f; Pf.Stretch = 0.01f;
			Pf.Colour0 = FLinearColor(0.95f, 0.97f, 1.f); Pf.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
			Pf.Intensity = 0.35f; Pf.FadeIn = 0.02f;
			FX->Spawn(Pf);
		}
	}
}

// =================================================================================================
// The village
// =================================================================================================

void UDragonSettlementDirector::EnsureVillage()
{
	if (bVillageTried) return;
	const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(this);
	if (!PS || !PS->IsLoaded()) return;
	const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!WS || !WS->IsLoaded()) return;
	bVillageTried = true;
	const DragonCore::Places::Settlement* S = PS->FindSettlement(VardvikId);
	if (!S || S->Nodes.empty())
	{
		UE_LOG(LogDragon, Display, TEXT("[Village] no Varðvík path graph in Settlements.json: no villagers"));
		return;
	}
	Settlement = VardvikId;
	for (const DragonCore::Places::PathNode& N : S->Nodes)
	{
		Nodes.Add(FVector(N.PosM.X, N.PosM.Y, N.PosM.Z));
		NodeTags.Add(FName(ANSI_TO_TCHAR(N.Tag.c_str())));
	}
	Links.SetNum(Nodes.Num());
	for (const auto& L : S->Links)
		if (Nodes.IsValidIndex(L.first) && Nodes.IsValidIndex(L.second)) { Links[L.first].Add(L.second); Links[L.second].Add(L.first); }
	// (FIX_WorldRealism) a quarter of Settlements.json's path nodes lie on 40-80 degree ground (the graph's straight
	// runs go up the faces between the shelves): the walkable graph leaves those links out
	{
		TArray<bool> Ok; Ok.SetNum(Nodes.Num());
		int32 NSteep = 0;
		for (int32 i = 0; i < Nodes.Num(); ++i) { Ok[i] = SlopeDegAt(Nodes[i].X, Nodes[i].Y) <= 34.0 || NodeTags[i] != FName(TEXT("path")); NSteep += Ok[i] ? 0 : 1; }
		WalkLinks.SetNum(Nodes.Num());
		for (int32 i = 0; i < Nodes.Num(); ++i)
			for (int32 N : Links[i]) if (Ok[i] && Ok[N]) WalkLinks[i].Add(N);
		WalkComp.Init(INDEX_NONE, Nodes.Num());
		int32 NComp = 0;
		for (int32 i = 0; i < Nodes.Num(); ++i)
		{
			if (WalkComp[i] != INDEX_NONE) continue;
			TArray<int32> Stack; Stack.Add(i); WalkComp[i] = NComp;
			while (Stack.Num()) { const int32 C = Stack.Pop(EAllowShrinking::No); for (int32 N : WalkLinks[C]) if (WalkComp[N] == INDEX_NONE) { WalkComp[N] = NComp; Stack.Add(N); } }
			++NComp;
		}
		UE_LOG(LogDragon, Display, TEXT("[Village] the walkable path graph: %d of %d path nodes too steep to walk (> 34 deg), %d pieces"), NSteep, Nodes.Num(), NComp);
	}
	for (int32 i = 0; i < Nodes.Num(); ++i)
	{
		const FString T = NodeTags[i].ToString();
		if (T == TEXT("door")) Doors.Add(i);
		else if (T == TEXT("rack") || T == TEXT("boat") || T == TEXT("square") || T == TEXT("byre") || T == TEXT("gate")) WorkNodes.Add(i);
	}
	if (const DragonCore::Places::Place* Hall = PS->FindPlace(TEXT("place_fjallskali"))) BellM = FVector(Hall->PosM.X, Hall->PosM.Y, Hall->PosM.Z);
	else BellM = FVector(S->CentreM.X, S->CentreM.Y, S->CentreM.Z);
	if (bNoVillagers || Doors.Num() == 0 || WorkNodes.Num() == 0)
	{
		UE_LOG(LogDragon, Display, TEXT("[Village] Varðvík: %d doors, %d work places; villagers %s"), Doors.Num(), WorkNodes.Num(), bNoVillagers ? TEXT("off (-NoVillagers)") : TEXT("none"));
		return;
	}
	for (int32 i = 0; i < VillagerCount; ++i)
	{
		FVillager V;
		const uint32 Seed = Hash(0xA11Eu + (uint32)i);
		V.Body = FName(IslanderBodies[Seed % 3]);
		V.HomeNode = Doors[(int32)(Hash(Seed + 7u) % (uint32)Doors.Num())];
		V.AtNode = V.HomeNode;
		V.OutH = 5.5f + 2.f * Unit(Seed, 1);
		V.InH = 20.5f + 2.f * Unit(Seed, 2);
		V.bNightFisher = i < NumNightFishers;
		FHuntPerson& R = V.Rec;
		R.Id = FName(*FString::Printf(TEXT("villager_%d"), i));
		R.Role = EHuntRole::Crew;
		R.Seed = Seed;
		R.Phase = Unit(Seed, 4) * 4.f;
		R.PosM = Nodes[V.HomeNode];
		R.Speed = WalkMS * (0.9f + 0.2f * Unit(Seed, 5));
		R.bInside = true;
		R.Act = EHuntAct::Chat;
		R.Mind.St = EHuntState::Calm;
		R.Tier = 3;
		Villagers.Add(V);
	}
	UE_LOG(LogDragon, Display, TEXT("[Village] Varðvík: %d villagers (%d night fishers), %d doors, %d work places, %d path nodes; skeletal bodies %s"),
		Villagers.Num(), NumNightFishers, Doors.Num(), WorkNodes.Num(), Nodes.Num(), FDragonPeopleLibrary::Get().Load() ? TEXT("ready") : TEXT("missing (rigid fallback)"));
}

void UDragonSettlementDirector::Route(int32 From, int32 To, TArray<FVector>& Out) const
{
	Out.Reset();
	if (!Nodes.IsValidIndex(From) || !Nodes.IsValidIndex(To)) return;
	// (FIX_WorldRealism) on the walkable graph when it joins the two (no walking up the cliff faces), else on all of it
	const bool bWalk = WalkComp.IsValidIndex(From) && WalkComp.IsValidIndex(To) && WalkComp[From] == WalkComp[To];
	const TArray<TArray<int32>>& G = bWalk ? WalkLinks : Links;
	// Breadth-first on the path graph (a few hundred nodes; one search per walk).
	TArray<int32> Prev;
	Prev.Init(INDEX_NONE, Nodes.Num());
	TArray<int32> Queue;
	Queue.Add(From);
	Prev[From] = From;
	for (int32 Head = 0; Head < Queue.Num() && Prev[To] == INDEX_NONE; ++Head)
		for (int32 N : G[Queue[Head]])
			if (Prev[N] == INDEX_NONE) { Prev[N] = Queue[Head]; Queue.Add(N); }
	if (Prev[To] == INDEX_NONE) { Out.Add(Nodes[To]); return; }   // no route: straight there
	for (int32 C = To; C != From; C = Prev[C]) Out.Insert(Nodes[C], 0);
}

int32 UDragonSettlementDirector::PickWorkNode(const FVillager& V) const
{
	// Mostly near home (within 400 m), now and then anywhere in the village.
	const FVector Home = Nodes[V.HomeNode];
	// (FIX_WorldRealism) a place he can walk to from his door without climbing a cliff, when there is one
	const int32 HomeComp = WalkComp.IsValidIndex(V.HomeNode) ? WalkComp[V.HomeNode] : INDEX_NONE;
	for (int32 Try = 0; Try < 16; ++Try)
	{
		const int32 N = WorkNodes[(int32)(Hash(V.Rec.Seed + (uint32)(Clock * 7.0) + (uint32)Try * 131u) % (uint32)WorkNodes.Num())];
		const bool bReach = HomeComp == INDEX_NONE || (WalkComp.IsValidIndex(N) && WalkComp[N] == HomeComp) || Try >= 12;
		if (bReach && (FVector::Dist2D(Nodes[N], Home) < 400.0 || Try >= 7)) return N;
	}
	return WorkNodes[0];
}

void UDragonSettlementDirector::StartWalk(FVillager& V, int32 ToNode, float SpeedMS)
{
	Route(V.AtNode, ToNode, V.Route);
	V.AtNode = ToNode;
	V.Rec.Speed = SpeedMS;
	V.Phase = EVillagerPhase::Walking;
}

bool UDragonSettlementDirector::StepRoute(FVillager& V, float Dt)
{
	FHuntPerson& R = V.Rec;
	double Left = (double)R.Speed * Dt;
	R.bMoving = false;
	R.VelM = FVector::ZeroVector;
	while (Left > 0.0 && V.Route.Num())
	{
		const FVector T = V.Route[0];
		const FVector D(T.X - R.PosM.X, T.Y - R.PosM.Y, 0.0);
		const double Len = D.Size2D();
		if (Len <= Left) { R.PosM.X = T.X; R.PosM.Y = T.Y; Left -= Len; V.Route.RemoveAt(0); continue; }
		const FVector Dir = D / Len;
		R.PosM.X += Dir.X * Left;
		R.PosM.Y += Dir.Y * Left;
		R.YawRad = R.HeadYawRad = FMath::Atan2(Dir.Y, Dir.X);
		R.VelM = Dir * R.Speed;
		R.bMoving = true;
		Left = 0.0;
	}
	R.PosM.Z = FMath::Max(0.0, GroundM(R.PosM.X, R.PosM.Y));
	return V.Route.Num() == 0;
}

void UDragonSettlementDirector::SetDoorBarred(FVillager& V, bool bBarred)
{
	if (ADragonHearths* H = ADragonHearths::Get(this))
		if (Nodes.IsValidIndex(V.HomeNode)) H->SetBarred(Nodes[V.HomeNode], bBarred);
}

void UDragonSettlementDirector::AddRegard(float Delta, const TCHAR* Why)
{
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (!WS || Settlement.IsNone()) return;
	WS->AddRegard(Settlement, Delta);
	static const TCHAR* Tiers[] = { TEXT("fear"), TEXT("wary"), TEXT("tolerant"), TEXT("kin") };
	UE_LOG(LogDragon, Display, TEXT("[Regard] %s %+.1f (%s) -> %.1f (%s)"), *Settlement.ToString(), Delta, Why, WS->GetRegard(Settlement),
		Tiers[FMath::Clamp((int32)WS->GetTier(Settlement), 0, 3)]);
}

void UDragonSettlementDirector::RingAlarm(const TCHAR* Why)
{
	if (AlarmCooldownS > 0.f) return;
	AlarmS = 20.f;
	AlarmCooldownS = 90.f;
	DragonStorySfx::Bell(this, BellM * DragonUnits::M + FVector(0.0, 0.0, 800.0));
	int32 N = 0;
	for (FVillager& V : Villagers)
	{
		if (V.Phase == EVillagerPhase::Inside) { V.BarredS = FMath::Max(V.BarredS, AlarmBarredS); SetDoorBarred(V, true); continue; }
		StartWalk(V, V.HomeNode, RunMS);
		V.Phase = EVillagerPhase::Fleeing;
		V.BarredS = AlarmBarredS;
		++N;
	}
	UE_LOG(LogDragon, Display, TEXT("[Village] the alarm bell rings at Fjallskáli (%s): %d run for their doors"), Why, N);
	AddRegard(-3.f, TEXT("the alarm bell"));
}

void UDragonSettlementDirector::StageVillagers(const FVector& NearM, float RadiusM, int32 Count, bool bStaring)
{
	EnsureVillage();
	int32 Done = 0;
	TArray<FVector> Staged;
	StagedHoldS = bStaring ? 40.f : 0.f;
	for (FVillager& V : Villagers)
	{
		if (Done >= Count) break;
		const double A = 2.0 * PI * Done / FMath::Max(1, Count);
		const double R = RadiusM * (0.55 + 0.45 * Unit(V.Rec.Seed, 9));
		FHuntPerson& P = V.Rec;
		P.PosM = FVector(NearM.X + R * FMath::Cos(A), NearM.Y + R * FMath::Sin(A), 0.0);
		// (FIX_WorldRealism) on ground a person can stand on (the ring round Naust-torg runs up 40-70 degree banks):
		// the nearest standable spot, else toward the centre
		FVector Spot;
		if (FindStandSpot(P.PosM, 14.0, Spot, &Staged) || FindStandSpot(FVector(NearM.X, NearM.Y, 0.0), RadiusM, Spot, &Staged)) P.PosM = Spot;
		else P.PosM.Z = FMath::Max(0.0, GroundM(P.PosM.X, P.PosM.Y));
		Staged.Add(P.PosM);
		P.bInside = false;
		P.bMoving = false;
		P.Act = bStaring ? (Done % 3 == 0 ? EHuntAct::Point : EHuntAct::Chat) : (Done % 2 ? EHuntAct::Work : EHuntAct::Chat);
		P.Mind.St = bStaring ? EHuntState::Alert : EHuntState::Calm;
		V.Route.Reset();
		V.Phase = bStaring ? EVillagerPhase::Watching : EVillagerPhase::Dwelling;
		V.PhaseS = 600.f;
		++Done;
	}
	UE_LOG(LogDragon, Display, TEXT("[Village] staged %d villagers round (%.0f, %.0f), %s"), Done, NearM.X, NearM.Y, bStaring ? TEXT("staring") : TEXT("at their work"));
}

void UDragonSettlementDirector::ReactToHim(float Dt, const FVector& DragonM)
{
	const ADragonPawn* P = Cast<ADragonPawn>(GetWorld() && GetWorld()->GetFirstPlayerController() ? GetWorld()->GetFirstPlayerController()->GetPawn() : nullptr);
	const UDragonPlacesComponent* Pl = P ? P->GetPlaces() : nullptr;
	const DragonCore::Places::Settlement* In = Pl ? Pl->GetProbe().Settlement : nullptr;
	const bool bHere = In && In->Id == "place_vardvik";
	const uint8 Level = bHere ? (uint8)Pl->GetIslanderLevel() : 0;
	const uint8 Alert = (uint8)DragonCore::Approach::Level::Alert, Flee = (uint8)DragonCore::Approach::Level::Flee;
	const float Hour = HourNow();
	const bool bNight = Hour >= 22.f || Hour < 5.f;

	if (Level != LastLevel)
	{
		if (Level >= Alert && LastLevel < Alert)
		{
			// Doors open: at night a few come out to look (STORY_BIBLE Ch II beat 1: "the village wakes").
			int32 Woken = 0;
			if (bNight)
				for (FVillager& V : Villagers)
				{
					if (Woken >= 5 || V.Phase != EVillagerPhase::Inside || V.BarredS > 0.f) continue;
					if (FVector::Dist2D(Nodes[V.HomeNode], DragonM) > 250.0) continue;
					V.Rec.bInside = false;
					V.Rec.PosM = Nodes[V.HomeNode];
					V.Phase = EVillagerPhase::Watching;
					V.PhaseS = 25.f + 15.f * Unit(V.Rec.Seed, 11);
					++Woken;
				}
			if (BarkCooldownS <= 0.f && Doors.Num())
			{
				int32 Best = Doors[0];
				double BestD = TNumericLimits<double>::Max();
				for (int32 D : Doors) { const double Dd = FVector::Dist2D(Nodes[D], DragonM); if (Dd < BestD) { BestD = Dd; Best = D; } }
				DragonStorySfx::Bark(this, Nodes[Best] * DragonUnits::M + FVector(0.0, 0.0, 60.0));
				BarkCooldownS = 18.f;
				UE_LOG(LogDragon, Display, TEXT("[Village] a dog barks by a door %.0f m from him; %d come out to look"), BestD, Woken);
			}
		}
		if (Level >= Flee && LastLevel < Flee)
		{
			int32 Ran = 0;
			for (FVillager& V : Villagers)
			{
				if (V.Phase == EVillagerPhase::Inside || V.Phase == EVillagerPhase::Fleeing) continue;
				if (FVector::Dist2D(V.Rec.PosM, DragonM) > FleeM) continue;
				if (StagedHoldS > 0.f && V.Phase == EVillagerPhase::Watching) continue;   // (FIX_WorldRealism) a staged crowd holds its ground
				StartWalk(V, V.HomeNode, RunMS);
				V.Phase = EVillagerPhase::Fleeing;
				V.BarredS = BarredAfterS;
				++Ran;
			}
			BoltTimes.Add(Clock);
			BoltTimes.RemoveAll([this](double T) { return Clock - T > 90.0; });
			UE_LOG(LogDragon, Display, TEXT("[Village] they bolt: %d run home and bar the door (%d bolts in 90 s)"), Ran, BoltTimes.Num());
			if (RegardCooldownS <= 0.f) { AddRegard(-1.5f, TEXT("they fled from him")); RegardCooldownS = 60.f; }
			if (BoltTimes.Num() >= 2) RingAlarm(TEXT("twice frightened"));
		}
		LastLevel = Level;
	}
	// A flat-out pass low over the roofs: the bell at once.
	if (bHere && P && !P->IsGrounded() && P->GetSpeedMS() > 150.f && P->GetAGL() < 80.f) RingAlarm(TEXT("a flat-out pass over the roofs"));

	// Being seen calm: on his feet, slow, watched (alert) without a bolt for 20 s: Kin, once a day.
	const bool bCalmSeen = bHere && P && P->IsGrounded() && FMath::Abs(P->GetSpeedMS()) < 2.5f && Level == Alert;
	CalmWatchedS = bCalmSeen ? CalmWatchedS + Dt : 0.f;
	const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	const int64 Day = WS ? WS->GetDay() : 0;
	if (CalmWatchedS >= 20.f && CalmRegardDay != Day)
	{
		CalmRegardDay = Day;
		AddRegard(1.f, TEXT("seen landing calmly"));
	}

	// Watchers face him and some point; the rest of the village goes on.
	for (FVillager& V : Villagers)
	{
		if (V.Phase == EVillagerPhase::Inside || V.Phase == EVillagerPhase::Fleeing) continue;
		const double D = FVector::Dist2D(V.Rec.PosM, DragonM);
		if (Level >= Alert && D < StareM && V.Phase != EVillagerPhase::Watching)
		{
			V.Phase = EVillagerPhase::Watching;
			V.PhaseS = 12.f + 10.f * Unit(V.Rec.Seed, 12);
			V.Route.Reset();
		}
		if (V.Phase == EVillagerPhase::Watching)
		{
			const FVector To = DragonM - V.Rec.PosM;
			V.Rec.YawRad = V.Rec.HeadYawRad = FMath::Atan2(To.Y, To.X);
			V.Rec.Mind.St = EHuntState::Alert;
			V.Rec.Act = (Unit(V.Rec.Seed, 13) < 0.35f && D < 120.0) ? EHuntAct::Point : EHuntAct::Guard;
		}
	}
}

void UDragonSettlementDirector::TickVillage(float Dt, const FVector& CamM, const FVector& DragonM)
{
	EnsureVillage();
	if (Villagers.Num() == 0) return;
	const float Hour = HourNow();
	StagedHoldS = FMath::Max(0.f, StagedHoldS - Dt);
	ReactToHim(Dt, DragonM);
	for (FVillager& V : Villagers)
	{
		FHuntPerson& R = V.Rec;
		if (V.BarredS > 0.f)
		{
			V.BarredS = FMath::Max(0.f, V.BarredS - Dt);
			if (V.BarredS <= 0.f && V.Phase == EVillagerPhase::Inside) SetDoorBarred(V, false);
		}
		const bool bOutHours = V.bNightFisher ? true : (Hour >= V.OutH && Hour < V.InH);
		switch (V.Phase)
		{
		case EVillagerPhase::Inside:
			R.bInside = true;
			R.bMoving = false;
			if (bOutHours && V.BarredS <= 0.f && AlarmS <= 0.f)
			{
				R.bInside = false;
				R.PosM = Nodes[V.HomeNode];
				V.AtNode = V.HomeNode;
				StartWalk(V, V.bNightFisher ? WorkNodes[(int32)(V.Rec.Seed % (uint32)WorkNodes.Num())] : PickWorkNode(V), R.Speed > 0.f ? FMath::Min(R.Speed, WalkMS * 1.1f) : WalkMS);
			}
			break;
		case EVillagerPhase::Walking:
		case EVillagerPhase::Fleeing:
			R.Act = V.Phase == EVillagerPhase::Fleeing ? EHuntAct::Run : EHuntAct::Walk;
			R.Mind.St = V.Phase == EVillagerPhase::Fleeing ? EHuntState::Fleeing : EHuntState::Calm;
			if (StepRoute(V, Dt))
			{
				if (V.AtNode == V.HomeNode && (V.Phase == EVillagerPhase::Fleeing || !bOutHours))
				{
					V.Phase = EVillagerPhase::Inside;
					R.bInside = true;
					if (V.BarredS > 0.f) SetDoorBarred(V, true);
				}
				else
				{
					V.Phase = EVillagerPhase::Dwelling;
					V.PhaseS = 50.f + 120.f * Unit(R.Seed, (uint32)(Clock * 3.0));
					const FString Tag = NodeTags.IsValidIndex(V.AtNode) ? NodeTags[V.AtNode].ToString() : FString();
					R.Act = Tag == TEXT("rack") ? EHuntAct::Work : Tag == TEXT("boat") ? (Unit(R.Seed, 21) < 0.5f ? EHuntAct::Tend : EHuntAct::Work)
						: Tag == TEXT("byre") ? EHuntAct::Tend : (Unit(R.Seed, 22) < 0.3f ? EHuntAct::Sit : EHuntAct::Chat);
					R.Sit = R.Act == EHuntAct::Sit ? 1.f : 0.f;
					R.Mind.St = EHuntState::Calm;
				}
			}
			break;
		case EVillagerPhase::Dwelling:
			V.PhaseS -= Dt;
			if (V.PhaseS <= 0.f || !bOutHours || AlarmS > 0.f)
			{
				R.Sit = 0.f;
				if (!bOutHours || AlarmS > 0.f) StartWalk(V, V.HomeNode, WalkMS);
				else StartWalk(V, PickWorkNode(V), WalkMS);
			}
			break;
		case EVillagerPhase::Watching:
			V.PhaseS -= Dt;
			R.bMoving = false;
			if (V.PhaseS <= 0.f)
			{
				R.Mind.St = EHuntState::Calm;
				R.Act = EHuntAct::Chat;
				StartWalk(V, bOutHours ? PickWorkNode(V) : V.HomeNode, WalkMS);
			}
			break;
		}
		R.Tier = R.bInside ? 3 : (FVector::Dist2D(CamM, R.PosM) < TierAM ? 0 : (FVector::Dist2D(CamM, R.PosM) < DrawM ? 1 : 2));
	}
	BindActors(CamM);
	for (FVillager& V : Villagers)
		if (Pool.IsValidIndex(V.Actor)) UpdateActor(Pool[V.Actor], V.Rec, Dt, DragonM);
}

void UDragonSettlementDirector::BindActors(const FVector& CamM)
{
	// The nearest drawn villagers get the pool's actors (at most 2 new binds a frame, like the hunt's pool).
	TArray<TPair<double, int32>> Want;
	for (int32 i = 0; i < Villagers.Num(); ++i)
		if (Villagers[i].Rec.Tier <= 1) Want.Emplace(FVector::DistSquared2D(CamM, Villagers[i].Rec.PosM), i);
	Want.Sort([](const TPair<double, int32>& A, const TPair<double, int32>& B) { return A.Key < B.Key; });
	TSet<int32> Keep;
	for (int32 k = 0; k < Want.Num() && k < PoolSize; ++k) Keep.Add(Want[k].Value);
	TArray<bool> Used;
	Used.Init(false, PoolSize);
	for (int32 i = 0; i < Villagers.Num(); ++i)
	{
		FVillager& V = Villagers[i];
		if (V.Actor == INDEX_NONE) continue;
		if (!Keep.Contains(i))
		{
			if (Pool.IsValidIndex(V.Actor) && Pool[V.Actor])
			{
				FHuntPerson Hidden = V.Rec;
				Hidden.bInside = true;
				Pool[V.Actor]->UpdateFromRecord(Hidden, 0.f, Clock, FVector::ZeroVector);
			}
			V.Actor = INDEX_NONE;
		}
		else Used[V.Actor] = true;
	}
	int32 Binds = 0;
	for (int32 k = 0; k < Want.Num() && k < PoolSize && Binds < 2; ++k)
	{
		FVillager& V = Villagers[Want[k].Value];
		if (V.Actor != INDEX_NONE) continue;
		int32 Free = Used.IndexOfByKey(false);
		if (Free == INDEX_NONE) break;
		while (Pool.Num() <= Free) Pool.Add(nullptr);
		// A pooled actor carries one body: re-made when the villager's body differs.
		TObjectPtr<ADragonPerson>& A = Pool[Free];
		if (A) A->Destroy();
		A = SpawnPerson(200000 + Want[k].Value, V.Body, V.Rec.Seed);
		V.Actor = Free;
		Used[Free] = true;
		++Binds;
	}
}

int32 UDragonSettlementDirector::NumOutside() const
{
	int32 N = 0;
	for (const FVillager& V : Villagers) N += V.Phase != EVillagerPhase::Inside ? 1 : 0;
	return N;
}

int32 UDragonSettlementDirector::NumDrawn() const
{
	int32 N = 0;
	for (const FVillager& V : Villagers) N += (V.Actor != INDEX_NONE && !V.Rec.bInside) ? 1 : 0;
	return N + CastMembers.Num();
}

int32 UDragonSettlementDirector::NumBarred() const
{
	int32 N = 0;
	for (const FVillager& V : Villagers) N += V.BarredS > 0.f ? 1 : 0;
	return N;
}

void UDragonSettlementDirector::Tick(float DeltaTime)
{
	const double T0 = FPlatformTime::Seconds();
	UWorld* W = GetWorld();
	if (!W) return;
	const float Dt = FMath::Clamp(DeltaTime, 0.f, 0.5f);
	Clock += Dt;
	AlarmS = FMath::Max(0.f, AlarmS - Dt);
	AlarmCooldownS = FMath::Max(0.f, AlarmCooldownS - Dt);
	BarkCooldownS = FMath::Max(0.f, BarkCooldownS - Dt);
	RegardCooldownS = FMath::Max(0.f, RegardCooldownS - Dt);

	FVector CamM = FVector::ZeroVector, DragonM = FVector::ZeroVector;
	if (APlayerController* PC = W->GetFirstPlayerController())
	{
		if (PC->PlayerCameraManager) CamM = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
		if (const ADragonPawn* P = Cast<ADragonPawn>(PC->GetPawn())) DragonM = P->GetPosM();
	}
	if (!bNoVillagers) TickVillage(Dt, CamM, DragonM);
	TickCast(Dt, CamM, DragonM);
	TickDrive(Dt, CamM, DragonM);
	LastTickMs = (FPlatformTime::Seconds() - T0) * 1000.0;
	LogS -= Dt;
	if (LogS <= 0.f && Villagers.Num() && FVector::Dist2D(CamM, Villagers[0].Rec.PosM) < 2000.0)
	{
		LogS = 10.f;
		UE_LOG(LogDragon, Log, TEXT("[Village] out %d, drawn %d, barred %d, cast %d, %.2f ms"), NumOutside(), NumDrawn(), NumBarred(), CastMembers.Num(), LastTickMs);
	}
}
