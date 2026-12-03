#include "DragonHuntShip.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntM6b.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntTrap.h"
#include "DragonPeopleLibrary.h"
#include "DragonPerson.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSea.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonShipCore.h"
#include "Core/DragonStickWallCore.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

// M6b (IMPL_M6 §14): the Tíund's boats. Bodies (ADragonHuntShip) on the sea; records (DragonCore::Hunt::Ship, Tests/Core/
// test_ships.cpp) steered by the hunt: the chase (net-knarrs and harpoon færings after him; the knarrs cannot follow into the
// skerries), the supply knarr that sails the doctrines' news from Kaupangr on the game clock (it departs when a threshold is
// crossed and makes harbour as the doctrine arrives), the harpoon's line-and-drogue (a barbless spade head tangled in his wing,
// a sealskin float dragging in the sea: it slows and tires him, it never wounds), and the herring boats idling off Hagey.

namespace
{
	namespace Sh = DragonCore::Hunt::Ship;

	UStaticMesh* Ship_Kit(const TCHAR* Name)
	{
		const FString N(Name);
		for (const FString& P : { FString::Printf(TEXT("/Game/World/Village/%s/%s/StaticMeshes/%s.%s"), *N, *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Village/%s/%s.%s"), *N, *N, *N), FString::Printf(TEXT("/Game/World/Village/%s/StaticMeshes/%s.%s"), *N, *N, *N) })
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet)) return M;
		return nullptr;
	}

	bool Ship_Camera(const UWorld* W, FVector& OutM)
	{
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return false;
		OutM = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
		return true;
	}

	float Ship_Approach(float Cur, float Want, float Rate, float Dt) { return Want + (Cur - Want) * FMath::Exp(-Rate * FMath::Max(0.f, Dt)); }
}

// =================================================================================================
// ADragonHuntShip
// =================================================================================================

ADragonHuntShip::ADragonHuntShip()
{
	PrimaryActorTick.bCanEverTick = false;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;
	Hull = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Hull"));
	Hull->SetupAttachment(Root);
	Hull->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Hull->SetMobility(EComponentMobility::Movable);
}

void ADragonHuntShip::EndPlay(const EEndPlayReason::Type Reason)
{
	for (ADragonPerson* P : CrewActors) if (P) P->Destroy();
	CrewActors.Reset();
	Super::EndPlay(Reason);
}

void ADragonHuntShip::Setup(uint8 InKind, FName Id, int32 Crew)
{
	Kind = InKind;
	ShipId = Id;
	const Sh::Kind K = (Sh::Kind)Kind;
	const TCHAR* MeshName = K == Sh::Kind::NetKnarr ? TEXT("knarr_a") : K == Sh::Kind::SupplyKnarr ? TEXT("knarr_b") : K == Sh::Kind::HarpoonFaering ? TEXT("sexaering_a") : TEXT("faering_a");
	UStaticMesh* M = Ship_Kit(MeshName);
	if (!M) { M = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")); UE_LOG(LogDragon, Warning, TEXT("[Ship] %s: no %s (Tools/VillageKit/kit_norse.py --only ...; builder -VillageOnly): a block stands in"), *Id.ToString(), MeshName); }
	Hull->SetStaticMesh(M);
	Seats.Reset();
	TholesLocal.Reset();
	switch (K)
	{
	case Sh::Kind::NetKnarr:
	case Sh::Kind::SupplyKnarr:
		LengthM = 16.5f; BeamM = 4.6f; DraftM = 0.95f;
		Seats.Add({ FVector(-6.6, 0.6, 1.45), 0.f, EHuntAct::Guard, false });         // the steersman at the steering oar
		Seats.Add({ FVector(4.6, -0.8, 1.45), 0.f, EHuntAct::Guard, false });         // the lookout forward
		Seats.Add({ FVector(-4.2, -0.9, 1.45), 90.f, EHuntAct::Work, false });
		Seats.Add({ FVector(5.6, 0.9, 1.45), -60.f, EHuntAct::Guard, false });
		break;
	case Sh::Kind::HarpoonFaering:
		LengthM = 8.6f; BeamM = 2.0f; DraftM = 0.35f;
		for (const float X : { -1.45f, 0.05f, 1.55f })
		{
			Seats.Add({ FVector(X - 0.65, 0.0, 0.5), 180.f, EHuntAct::Sit, true });   // a rower facing aft, both oars
			TholesLocal.Add(FVector(X, -0.97, 0.95));
			TholesLocal.Add(FVector(X, 0.97, 0.95));
		}
		Seats.Add({ FVector(3.3, 0.0, 0.55), 0.f, EHuntAct::Guard, false });         // the harpooner in the bow
		Seats.Add({ FVector(-3.6, 0.2, 0.55), 0.f, EHuntAct::Sit, true });           // the steersman
		break;
	default:
		LengthM = 6.2f; BeamM = 1.55f; DraftM = 0.25f;
		Seats.Add({ FVector(0.0, 0.0, 0.45), 180.f, EHuntAct::Sit, true });
		Seats.Add({ FVector(-2.0, 0.0, 0.45), 0.f, EHuntAct::Sit, true });
		break;
	}
	// the oars (the færing rows its six; the word-boat's are laid in its kit mesh)
	if (UStaticMesh* OarMesh = TholesLocal.Num() ? Ship_Kit(TEXT("oar_a")) : nullptr)
		for (int32 i = 0; i < TholesLocal.Num(); ++i)
		{
			UStaticMeshComponent* O = NewObject<UStaticMeshComponent>(this, NAME_None, RF_Transient);
			O->SetStaticMesh(OarMesh);
			O->SetMobility(EComponentMobility::Movable);
			O->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			O->SetupAttachment(Hull);
			O->RegisterComponent();
			Oars.Add(O);
		}
	// the crew: the people library's skeletal bodies (hood-men on the Tíund's boats; islanders in a word-boat)
	UWorld* W = GetWorld();
	FDragonPeopleLibrary::Get().Load();
	const int32 NCrew = FMath::Min(Crew, Seats.Num());
	for (int32 i = 0; i < NCrew; ++i)
	{
		FActorSpawnParameters SP;
		SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		SP.ObjectFlags |= RF_Transient;
		ADragonPerson* A = W ? W->SpawnActor<ADragonPerson>(ADragonPerson::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP) : nullptr;
		if (!A) continue;
		const uint32 Seed = GetTypeHash(Id) + 7919u * (uint32)i;
		const bool bIslander = K == Sh::Kind::WordBoat;
		FDragonPersonKit Kit = FDragonPersonKits::ForRole(bIslander ? EHuntRole::Crew : (i == 3 && K == Sh::Kind::HarpoonFaering ? EHuntRole::NetThrower : EHuntRole::Crew), NAME_None, Seed);
		if (bIslander) Kit.Body = (i % 2) ? FName(TEXT("islander_oldman")) : FName(TEXT("islander_woman"));
		if (const FPeopleBody* B = FDragonPeopleLibrary::Get().Body(Kit.Body)) Kit.Height = B->HeightM;
		A->BindRecord(500000 + (int32)(GetTypeHash(Id) % 1000) * 10 + i, Kit);
		CrewActors.Add(A);
		FHuntPerson Rr;
		Rr.Id = FName(*FString::Printf(TEXT("%s_crew%d"), *Id.ToString(), i));
		Rr.Role = EHuntRole::Crew;
		Rr.Seed = Seed;
		Rr.Phase = (float)(i * 1.7);
		Rr.Act = Seats[i].Act;
		Rr.Sit = Seats[i].bSit ? 1.f : 0.f;
		Rr.bGroundSeat = false;
		Rr.Tier = 0;
		CrewRecs.Add(Rr);
	}
}

FVector ADragonHuntShip::GetBowM() const
{
	return (GetActorLocation() + GetActorForwardVector() * (LengthM * 0.42f * DragonUnits::M)) / DragonUnits::M;
}

void ADragonHuntShip::ApplyPose(const FVector& PosM, float YawRad, float SpeedMS, float OarPhase, float TurnRate, bool bStrike, float Dt, const FVector& DragonM, double Clock)
{
	const ADragonSea* Sea = ADragonSea::Get(this);
	const FVector Fw(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0), Rt(-FMath::Sin(YawRad), FMath::Cos(YawRad), 0.0);
	auto SeaAt = [Sea](const FVector& P) { return Sea ? (double)Sea->SurfaceM(P.X, P.Y) : 0.0; };
	const double Hb = SeaAt(PosM + Fw * (LengthM * 0.4)), Hs = SeaAt(PosM - Fw * (LengthM * 0.4));
	const double Hl = SeaAt(PosM - Rt * (BeamM * 0.5)), Hr = SeaAt(PosM + Rt * (BeamM * 0.5));
	const double Hc = 0.25 * (Hb + Hs + Hl + Hr);
	const float WantPitch = FMath::RadiansToDegrees(FMath::Atan2((float)(Hb - Hs), LengthM * 0.8f));
	const float WantRoll = FMath::RadiansToDegrees(FMath::Atan2((float)(Hr - Hl), BeamM));
	// a hull is heavy: it follows the swell slowly (exact first-order), and heels out of a turn a few degrees
	PitchSm = Ship_Approach(PitchSm, FMath::Clamp(WantPitch, -8.f, 8.f), 2.5f, Dt);
	RollSm = Ship_Approach(RollSm, FMath::Clamp(WantRoll, -9.f, 9.f), 2.f, Dt);
	HeelSm = Ship_Approach(HeelSm, FMath::Clamp(-TurnRate * SpeedMS * 1.6f, -6.f, 6.f), 1.5f, Dt);
	const FVector At(PosM.X, PosM.Y, Hc - DraftM);
	SetActorLocationAndRotation(At * DragonUnits::M, FRotator(PitchSm, FMath::RadiansToDegrees(YawRad), RollSm + HeelSm));
	// the oars: a stroke round each thole (catch, drive, release, recovery): the blade dips in the drive, feathers out
	for (int32 i = 0; i < Oars.Num() && i < TholesLocal.Num(); ++i)
	{
		const float Ph = 2.f * UE_PI * OarPhase;
		const float Swing = 28.f * FMath::Sin(Ph);                     // fore and aft about the thole
		const float Dip = SpeedMS > 0.3f ? (FMath::Cos(Ph) > 0.f ? -10.f : 6.f) : 4.f;
		const float Side = TholesLocal[i].Y < 0 ? 1.f : -1.f;            // port oars point out to -Y, starboard mirrored
		Oars[i]->SetRelativeLocation(TholesLocal[i] * DragonUnits::M);
		Oars[i]->SetRelativeRotation(FRotator(0.f, Side > 0.f ? Swing : 180.f - Swing, Side * (Dip + 8.f)));
	}
	// the crew on their seats, rowing in time, the harpooner standing (and throwing when bStrike)
	const FTransform Xf = GetActorTransform();
	for (int32 i = 0; i < CrewActors.Num() && i < CrewRecs.Num(); ++i)
	{
		ADragonPerson* A = CrewActors[i];
		FHuntPerson& Rr = CrewRecs[i];
		if (!A) continue;
		const FVector Wp = Xf.TransformPosition(Seats[i].LocalM * DragonUnits::M) / DragonUnits::M;
		Rr.PosM = Wp;
		Rr.YawRad = YawRad + FMath::DegreesToRadians(Seats[i].YawDeg);
		Rr.HeadYawRad = Rr.YawRad;
		Rr.Act = (bStrike && Kind == (uint8)Sh::Kind::HarpoonFaering && i == 3) ? EHuntAct::Throw : Seats[i].Act;
		if (Seats[i].Act == EHuntAct::Guard && FVector::Dist(DragonM, Wp) < 400.0)
		{
			Rr.Act = EHuntAct::Point;
			Rr.HeadYawRad = FMath::Atan2((float)(DragonM.Y - Wp.Y), (float)(DragonM.X - Wp.X));
		}
		A->UpdateFromRecord(Rr, Dt, Clock, DragonM);
	}
}

// =================================================================================================
// The boats (UDragonHuntSubsystem)
// =================================================================================================

int32 UDragonHuntSubsystem::SpawnShip(DragonCore::Hunt::Ship::Kind K, FName Role, const FVector& AtM, float YawRad)
{
	FHuntM6b& S = M6();
	UWorld* W = GetWorld();
	if (!W) return INDEX_NONE;
	FHuntShipRec Rec;
	Rec.Id = FName(*FString::Printf(TEXT("%s_%d"), UTF8_TO_TCHAR(Sh::KindName(K)), ++S.ShipSerial));
	Rec.Role = Role;
	Rec.Boat.K = K;
	Rec.Boat.Pos = DragonCore::Vec3(AtM.X, AtM.Y, 0.0);
	Rec.Boat.Yaw = YawRad;
	Rec.HomeM = AtM;
	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	SP.ObjectFlags |= RF_Transient;
	if (ADragonHuntShip* A = W->SpawnActor<ADragonHuntShip>(ADragonHuntShip::StaticClass(), AtM * DragonUnits::M, FRotator::ZeroRotator, SP))
	{
		const int32 Crew = K == Sh::Kind::HarpoonFaering ? 5 : K == Sh::Kind::WordBoat ? 1 : 4;
		A->Setup((uint8)K, Rec.Id, Crew);
		Rec.Actor = A;
	}
	return S.Ships.Add(Rec);
}

int32 UDragonHuntSubsystem::CountShips(FName Role) const
{
	if (!M6b.IsValid()) return 0;
	int32 N = 0;
	for (const FHuntShipRec& Rr : M6().Ships) N += (Role.IsNone() || Rr.Role == Role) && !Rr.bDone ? 1 : 0;
	return N;
}

void UDragonHuntSubsystem::LaunchChase(const FVector& FromM, int32 NumKnarrs, int32 NumFaerings, FName Why)
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	// a deep-water start near FromM: rings out from it until the sea is 4 m deep
	auto DeepNear = [this](const FVector& P, double MinD) -> FVector
	{
		for (double Rr = 0.0; Rr < 3000.0; Rr += 60.0)
			for (int32 k = 0; k < 16; ++k)
			{
				const double A = k * UE_DOUBLE_PI / 8.0;
				const FVector Q(P.X + FMath::Cos(A) * Rr, P.Y + FMath::Sin(A) * Rr, 0.0);
				if (-Terrain.HeightAt(Q.X, Q.Y) >= MinD) return Q;
			}
		return P;
	};
	const ADragonPawn* Pawn = PawnRef.Get();
	const FVector To = Pawn ? Pawn->GetPosM() : FromM;
	const float Yaw = FMath::Atan2((float)(To.Y - FromM.Y), (float)(To.X - FromM.X));
	int32 N = 0;
	for (int32 i = 0; i < NumKnarrs + NumFaerings; ++i)
	{
		const bool bKnarr = i < NumKnarrs;
		const FVector Side(-FMath::Sin(Yaw), FMath::Cos(Yaw), 0.0);
		const FVector Start = DeepNear(FromM + Side * (double)(i - (NumKnarrs + NumFaerings) / 2) * 60.0, bKnarr ? 4.0 : 1.5);
		const int32 Idx = SpawnShip(bKnarr ? Sh::Kind::NetKnarr : Sh::Kind::HarpoonFaering, FName(TEXT("chase")), Start, Yaw);
		if (Idx != INDEX_NONE) { S.Ships[Idx].Boat.WantSpeed = bKnarr ? 7.0 : 6.0; ++N; }
	}
	S.bChaseOut = N > 0;
	S.ChaseStartS = PlayS;
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) { WS->SetFlag(FName(TEXT("boats.out")), 1); WS->SetFlag(FName(TEXT("boats.lost")), 0); }
	UE_LOG(LogDragon, Display, TEXT("[Ship] chase out (%s) from (%.0f, %.0f): %d net-knarr(s), %d harpoon faering(s)"), *Why.ToString(), FromM.X, FromM.Y, NumKnarrs, NumFaerings);
}

void UDragonHuntSubsystem::CallBoatsHome(FName Why)
{
	if (!M6b.IsValid()) return;
	for (FHuntShipRec& Rr : M6().Ships)
		if (Rr.Role == FName(TEXT("chase")))
		{
			Rr.Role = FName(TEXT("home"));
			Rr.Boat.Route.clear();
			Rr.Boat.Next = 0;
			Rr.Boat.bArrived = false;
			Rr.ReplanS = 0.0;
		}
	M6().bChaseOut = false;
	UE_LOG(LogDragon, Display, TEXT("[Ship] the boats are called home (%s)"), *Why.ToString());
}

void UDragonHuntSubsystem::ScheduleSupplyKnarr(DragonCore::Hunt::Wall::Doctrine D, double ThresholdH, double ArriveH)
{
	if (!M6b.IsValid() || Def.Camps.Num() == 0) return;
	FHuntM6b& S = M6();
	// from Kaupangr's harbour to the sea off the camp where the Tíund will put the gear up (the first camp: Lundr's shore)
	auto DeepNear = [this](const FVector& P, double MinD) -> FVector
	{
		for (double Rr = 0.0; Rr < 4000.0; Rr += 40.0)
			for (int32 k = 0; k < 24; ++k)
			{
				const double A = k * UE_DOUBLE_PI / 12.0;
				const FVector Q(P.X + FMath::Cos(A) * Rr, P.Y + FMath::Sin(A) * Rr, 0.0);
				if (-Terrain.HeightAt(Q.X, Q.Y) >= MinD) return Q;
			}
		return P;
	};
	const FVector From = DeepNear(FVector(17672.0, -5343.0, 0.0), 4.0);
	const FVector To = DeepNear(Def.Camps[0].CentreM, 4.0);
	Sh::DepthFn Depth = [this](double X, double Y) { return -Terrain.HeightAt(X, Y); };
	std::vector<DragonCore::Vec3> Route;
	if (!Sh::PlanRoute(DragonBridge::ToVec3(From), DragonBridge::ToVec3(To), 3.0, Depth, Route, 120.0, 1500.0)) Route = { DragonBridge::ToVec3(To) };
	const int32 Idx = SpawnShip(Sh::Kind::SupplyKnarr, FName(TEXT("supply")), From, 0.f);
	if (Idx == INDEX_NONE) return;
	FHuntShipRec& Rr = S.Ships[Idx];
	Rr.Path.Reset();
	Rr.Path.Add(From);
	for (const DragonCore::Vec3& P : Route) Rr.Path.Add(DragonBridge::ToFVector(P));
	Rr.PathCum.Reset();
	Rr.PathCum.Add(0.0);
	for (int32 i = 1; i < Rr.Path.Num(); ++i) Rr.PathCum.Add(Rr.PathCum.Last() + FVector::Dist2D(Rr.Path[i - 1], Rr.Path[i]));
	Rr.DepartH = ThresholdH;
	Rr.ArriveH = ArriveH;
	Rr.Doctrine = FName(UTF8_TO_TCHAR(DragonCore::Hunt::Wall::DoctrineId(D)));
	Rr.ToCamp = Def.Camps[0].Id;
	UE_LOG(LogDragon, Display, TEXT("[Ship] supply knarr kaupangr_supply sails from Kaupangr for %s with %s's gear: %.1f km, %d legs, makes harbour in %.0f game hours"),
		*Rr.ToCamp.ToString(), *Rr.Doctrine.ToString(), Rr.PathCum.Last() / 1000.0, Rr.Path.Num() - 1, ArriveH - ThresholdH);
}

void UDragonHuntSubsystem::TickShips(float Dt)
{
	FHuntM6b& S = M6();
	if (S.Ships.Num() == 0 && !S.Tether.bOn) return;
	UWorld* W = GetWorld();
	ADragonPawn* Pawn = PawnRef.Get();
	const FVector D = Pawn ? Pawn->GetPosM() : FVector::ZeroVector;
	FVector Cam;
	const bool bCam = Ship_Camera(W, Cam);
	const double NowH = GameHoursNow();
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	Sh::DepthFn Depth = [this](double X, double Y) { return -Terrain.HeightAt(X, Y); };
	int32 Chasing = 0, Lost = 0, Knarrs = 0, KnarrsLost = 0;
	for (FHuntShipRec& Rr : S.Ships)
	{
		if (Rr.bDone) continue;
		const Sh::Params P = Sh::ParamsFor(Rr.Boat.K);
		Sh::StepOut O;
		bool bStrike = false;
		if (Rr.Role == FName(TEXT("supply")))
		{
			// on the game clock along its route (the doctrine's news cannot outrun the boat)
			const double Span = FMath::Max(1e-3, Rr.ArriveH - Rr.DepartH);
			const double F = FMath::Clamp((NowH - Rr.DepartH) / Span, 0.0, 1.0);
			const double Want = F * Rr.PathCum.Last();
			int32 j = 1;
			while (j < Rr.PathCum.Num() - 1 && Rr.PathCum[j] < Want) ++j;
			if (Rr.Path.Num() >= 2)
			{
				const double T = (Want - Rr.PathCum[j - 1]) / FMath::Max(1e-3, Rr.PathCum[j] - Rr.PathCum[j - 1]);
				const FVector Pp = FMath::Lerp(Rr.Path[j - 1], Rr.Path[j], FMath::Clamp(T, 0.0, 1.0));
				const FVector Dir = (Rr.Path[j] - Rr.Path[j - 1]).GetSafeNormal2D();
				Rr.Boat.Pos = DragonBridge::ToVec3(Pp);
				if (!Dir.IsNearlyZero()) Rr.Boat.Yaw = FMath::Atan2(Dir.Y, Dir.X);
				Rr.Boat.Speed = 5.0;
			}
			if (F >= 1.0)
			{
				Rr.bDone = true;
				UE_LOG(LogDragon, Display, TEXT("[Ship] supply knarr kaupangr_supply made harbour off %s (%s's gear ashore)"), *Rr.ToCamp.ToString(), *Rr.Doctrine.ToString());
			}
		}
		else if (Rr.Role == FName(TEXT("chase")) && Pawn)
		{
			++Chasing;
			Rr.ReplanS -= Dt;
			if (Rr.ReplanS <= 0.0)
			{
				Rr.ReplanS = 4.0;
				// where he is (or the sea under his line of flight), the harpoon færing for a point just short of him
				FVector Tgt = D + Pawn->GetVelocityM().GetSafeNormal2D() * 60.0;
				std::vector<DragonCore::Vec3> Route;
				if (Sh::PlanRoute(Rr.Boat.Pos, DragonBridge::ToVec3(Tgt), P.MinDepthM, Depth, Route, 60.0, 800.0))
				{
					Rr.Boat.Route = Route;
					Rr.Boat.Next = 0;
					Rr.Boat.bArrived = false;
				}
				else Rr.Boat.Route.clear();   // he is in the reefs or ashore: it holds off the edge
			}
			Sh::Step(Rr.Boat, P, Depth, Dt, O);
			if (O.bBlockedNow) UE_LOG(LogDragon, Display, TEXT("[Ship] %s can't follow him into the shallows"), *Rr.Id.ToString());
			const double Dd = FVector::Dist2D(DragonBridge::ToFVector(Rr.Boat.Pos), D);
			const bool bLostThis = Dd > 2500.0 || (Rr.Boat.bBlocked && Dd > 250.0) || Rr.Boat.Route.empty();
			if (bLostThis) ++Lost;
			if (Rr.Boat.K == Sh::Kind::NetKnarr) { ++Knarrs; KnarrsLost += (bLostThis || Dd > 800.0) ? 1 : 0; }
			// the harpoon: within 45 m, he low over the water (25 m), the harpooner throws (8 s between throws)
			Rr.HarpoonCdS -= Dt;
			if (Rr.Boat.K == Sh::Kind::HarpoonFaering && !S.Tether.bOn && Rr.HarpoonCdS <= 0.0 && Dd < 45.0 && D.Z < 25.0 && IsCaptureAllowed())
			{
				Rr.HarpoonCdS = 8.0;
				bStrike = true;
				if (UDragonRestraintComponent* Rc = Pawn->GetRestraint())
				{
					FHuntHit H;
					H.Kind = ERestraintKind::HandNet;
					H.Attach = FMath::FRand() < 0.5f ? ERestraintAttach::WingL : ERestraintAttach::WingR;
					H.BindMul = 0.6f;
					H.AtM = D;
					const int32 Rid = Rc->AddHit(H);
					if (Rid > 0)
					{
						Sh::Strike(S.Tether, DragonBridge::ToVec3(DragonBridge::ToFVector(Rr.Boat.Pos)));
						S.TetherRestraint = Rid;
						++S.HarpoonStrikes;
						S.LastTetherEnd.Reset();
						UE_LOG(LogDragon, Display, TEXT("[Ship] %s's harpoon: the spade head tangles in his %s webbing (it cannot cut); the drogue drags (%.0f m off, he is %.0f m up)"),
							*Rr.Id.ToString(), H.Attach == ERestraintAttach::WingL ? TEXT("left") : TEXT("right"), Dd, D.Z);
						if (WS) WS->AddFlag(FName(TEXT("harpoon.struck")), 1);
					}
				}
			}
		}
		else if (Rr.Role == FName(TEXT("home")))
		{
			if (Rr.Boat.Route.empty())
			{
				std::vector<DragonCore::Vec3> Route;
				if (Sh::PlanRoute(Rr.Boat.Pos, DragonBridge::ToVec3(Rr.HomeM), P.MinDepthM, Depth, Route, 80.0, 800.0)) Rr.Boat.Route = Route;
				else Rr.bDone = true;
			}
			Sh::Step(Rr.Boat, P, Depth, Dt, O);
			if (Rr.Boat.bArrived) Rr.bDone = true;
		}
		else if (Rr.Role == FName(TEXT("word")))
		{
			Sh::Step(Rr.Boat, P, Depth, Dt, O);
		}
		// (moored: rides at its place, the swell only)
		// the body: drawn within 4 km
		if (ADragonHuntShip* A = Rr.Actor.Get())
		{
			const FVector Bp = DragonBridge::ToFVector(Rr.Boat.Pos);
			const bool bNear = bCam && FVector::Dist2D(Cam, Bp) < 4000.0;
			A->SetActorHiddenInGame(!bNear);
			if (bNear) A->ApplyPose(Bp, (float)Rr.Boat.Yaw, (float)Rr.Boat.Speed, (float)Rr.Boat.OarPhase, (float)O.TurnRate, bStrike, Dt, D, PlayS);
		}
	}
	// the boats lost him (the skerries, fog, flat out): every chasing boat blocked or far for 8 s
	if (S.bChaseOut && Chasing > 0)
	{
		// every boat has lost him; or he is over the skerries (water under 3 m) and the knarrs cannot come: the oared boats turn back with them
		double& LostSince = S.ChaseLostSinceS;
		const double Under = -Terrain.HeightAt(D.X, D.Y);
		const bool bInReefs = Under > 0.0 && Under < 3.0;
		if (Lost == Chasing || (bInReefs && Knarrs > 0 && KnarrsLost == Knarrs)) { if (LostSince < 0.0) LostSince = PlayS; }
		else LostSince = -1.0;
		if (LostSince >= 0.0 && PlayS - LostSince > 8.0)
		{
			LostSince = -1.0;
			UE_LOG(LogDragon, Display, TEXT("[Ship] the boats have lost him (%d of %d blocked by the reefs or left behind)"), Lost, Chasing);
			if (WS) WS->AddFlag(FName(TEXT("boats.lost")), 1);
			AddIslandHeat(D, DragonCore::Hunt::Wall::HeatEvent::Escaped);
			CallBoatsHome(FName(TEXT("lost him")));
		}
	}
	// despawn the finished
	for (int32 i = S.Ships.Num() - 1; i >= 0; --i)
		if (S.Ships[i].bDone && (S.Ships[i].Role != FName(TEXT("supply")) || NowH > S.Ships[i].ArriveH + 2.0))
		{
			if (ADragonHuntShip* A = S.Ships[i].Actor.Get()) A->Destroy();
			S.Ships.RemoveAt(i);
		}
	// the harpoon's line and drogue
	if (S.Tether.bOn && Pawn)
	{
		const ADragonSea* Sea = ADragonSea::Get(this);
		const double SeaZ = Sea ? Sea->SurfaceM(S.Tether.Drogue.X, S.Tether.Drogue.Y) : 0.0;
		bool bBurnt = false;
		if (S.bBlastThisFrame)
		{
			const FVector A = DragonBridge::ToFVector(S.Tether.Drogue), B = D;
			bBurnt = FMath::PointDistToSegment(S.LastBlastM, A, B) < 4.0;
		}
		UDragonRestraintComponent* Rc = Pawn->GetRestraint();
		const Sh::TetherParams TP;
		Sh::TetherEnd End = Sh::TetherEnd::None;
		// the head is tangled in the net on his wing: when that net comes off (a roll, his teeth, a burn, the struggle, a load),
		// the head and its line go with it (Pass 2: the line used to drag on, tiring him, after the net was gone)
		if (!Rc || S.TetherRestraint <= 0 || !Rc->HasRestraint(S.TetherRestraint))
		{
			S.Tether = Sh::Tether();
			End = Sh::TetherEnd::Shed;
		}
		else End = Sh::StepTether(S.Tether, TP, DragonBridge::ToVec3(D), DragonBridge::ToVec3(Pawn->GetVelocityM()), SeaZ, Pawn->IsSwimming(), bBurnt, Dt);
		if (End != Sh::TetherEnd::None)
		{
			if (Rc && S.TetherRestraint > 0) Rc->RemoveRestraint(S.TetherRestraint, End == Sh::TetherEnd::Burnt);
			S.TetherRestraint = 0;
			S.LastTetherEnd = UTF8_TO_TCHAR(Sh::TetherEndName(End));
			UE_LOG(LogDragon, Display, TEXT("[Ship] the harpoon line: %s (he is %.0f m up at %.0f m/s)"), UTF8_TO_TCHAR(Sh::TetherEndName(End)), D.Z, Pawn->GetVelocityM().Size());
			if (WS) WS->AddFlag(FName(TEXT("harpoon.free")), 1);
		}
		else if (Rc)
		{
			// taut, the drogue drags: it tires him and its pull holds the wing harder (the bind follows the drag; never a flight
			// term, never a wound: at most 1.2 x a hand-net's hold, still under the 35 a roll sheds)
			if (S.Tether.bTaut) Rc->AddWeariness((float)(S.Tether.DragFrac * Dt * TP.WearPerS));
			Rc->SetRestraintBindMul(S.TetherRestraint, 0.6f + 0.6f * (float)S.Tether.DragFrac);
		}
		if (ADragonHuntNetSheets* Sheets = S.Sheets.Get())
			Sheets->DrawLine(0, S.Tether.bOn ? DragonBridge::ToFVector(S.Tether.Drogue) : FVector::ZeroVector, D, S.Tether.bOn);
	}
}
