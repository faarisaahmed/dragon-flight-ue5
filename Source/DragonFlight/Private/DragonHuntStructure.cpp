#include "DragonHuntStructure.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonLightSubsystem.h"
#include "DragonHuntSfx.h"
#include "DragonFX.h"
#include "DragonSky.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntSafety.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Engine/CollisionProfile.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"

// Hunt structures (SYS_Hunters §8.3-8.4; STORY_BIBLE §6.7 net-camps): the things in a camp that the
// dragon's spark, wings and tail act on. Each is an actor with one kit mesh (or a primitive stand-in
// until Tools/HuntKit is imported) that the subsystem spawns from Hunt.json and that registers itself
// as a blast reactor. Their state is small and local; anything the camp must remember across a save
// (the rack burnt today) lives in the Hunt blob, not here.
//
// SAFETY (IMPL_M2 §7 S3): nothing here falls on anyone. M2 has no collapse at all; burning is a fire
// IN the structure, and the mercy fuse (S1) means a spark never lands within 3 m of a person anyway.

namespace
{
	constexpr float BurnFlameRate = 22.f;     // sprites/s for a burning structure
	constexpr float NetRackBurnS = 20.f;
	constexpr float NetRackScatterS = 60.f;
	constexpr float HornPostBurnS = 15.f;
	constexpr float BrazierRelightS = 20.f;
	constexpr float BrazierRelightNearM = 30.f;
	constexpr float BrazierFlameZ = 1.55f;     // the basket's coals above the feet (kit: 1.5 m tripod)
	constexpr float CollapseClearM = 3.f;

	const FLinearColor FireOrange(1.f, 0.42f, 0.10f);
	const FLinearColor FireDeep(0.75f, 0.16f, 0.03f);
	const FLinearColor FireGold(1.f, 0.62f, 0.22f);

	/**
	 * /Game/World/Hunt/<N>/<N> as the builder imports the kit; Interchange may nest it under
	 * StaticMeshes (as ADragonVillage::LoadKit finds). Looked up once per name per process; a miss is
	 * remembered so a camp without the kit doesn't hit the loader on every spawn.
	 */
	UStaticMesh* LoadHuntKit(FName Name)
	{
		if (Name.IsNone()) return nullptr;
		static TMap<FName, TWeakObjectPtr<UStaticMesh>> Found;
		static TSet<FName> Missing;
		if (const TWeakObjectPtr<UStaticMesh>* W = Found.Find(Name)) if (UStaticMesh* M = W->Get()) return M;
		if (Missing.Contains(Name)) return nullptr;
		const FString N = Name.ToString();
		// M6b: Ketill's and Hagey's pieces come from the Norse village kit too (kit_tiund.py: the tar-boiler, Bersi's pen,
		// the stick-chart, the sling frame, the cairn posts), so the village's folder is searched after the hunt kit's.
		const FString Paths[] = {
			FString::Printf(TEXT("/Game/World/Hunt/%s/%s.%s"), *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Hunt/%s/StaticMeshes/%s.%s"), *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Hunt/%s/%s/StaticMeshes/%s.%s"), *N, *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Hunt/%s/%s/%s.%s"), *N, *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Village/%s/%s.%s"), *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Village/%s/StaticMeshes/%s.%s"), *N, *N, *N),
			FString::Printf(TEXT("/Game/World/Village/%s/%s/StaticMeshes/%s.%s"), *N, *N, *N, *N) };
		for (const FString& P : Paths)
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				Found.Add(Name, M);
				return M;
			}
		Missing.Add(Name);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] kit mesh '%s' not imported: primitive stand-in"), *N);
		return nullptr;
	}

	UStaticMesh* Basic(const TCHAR* Shape)
	{
		return LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Engine/BasicShapes/%s.%s"), Shape, Shape));
	}

	/** The stand-in's colour by kind: tarred wood, iron, turf, so the camp reads before the kit lands. */
	FLinearColor StandInTint(EHuntStructureKind K)
	{
		switch (K)
		{
		case EHuntStructureKind::NetRack:  return FLinearColor(0.09f, 0.07f, 0.05f);
		case EHuntStructureKind::Brazier:  return FLinearColor(0.05f, 0.05f, 0.055f);
		case EHuntStructureKind::HornPost: return FLinearColor(0.22f, 0.16f, 0.1f);
		case EHuntStructureKind::LeanTo:   return FLinearColor(0.16f, 0.17f, 0.09f);
		case EHuntStructureKind::CageCart: return FLinearColor(0.2f, 0.14f, 0.08f);
		default:                           return FLinearColor(0.25f, 0.2f, 0.14f);
		}
	}

	/** The people near a point, for the S3 clearance (no allocation after the first call). */
	// A tipped brazier's fall: the 1.5 m tripod and its basket lie along the sweep, the coals 1.3 m out.
	constexpr double BrazierFallHalfM = 1.0;    // half its length along the fall, from the stand
	constexpr double BrazierFallHalfW = 0.6;    // half its width across it

	bool AnyoneWithin(const UDragonHuntSubsystem* Hunt, const FVector& PosM, float RadiusM)
	{
		if (!Hunt) return false;
		const float R2 = RadiusM * RadiusM;
		for (const FHuntPerson& P : Hunt->GetPeople())
			if (!P.bInside && FVector::DistSquaredXY(P.PosM, PosM) < R2) return true;
		return false;
	}
}

// =====================================================================================================
// ADragonHuntStructure
// =====================================================================================================

ADragonHuntStructure::ADragonHuntStructure()
{
	// Most structures sit still: they tick only while something is happening (burning, tipped),
	// so nine of them in a calm camp cost nothing (SYS_Hunters §9.7).
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = false;
	PrimaryActorTick.TickGroup = TG_PrePhysics;

	USceneComponent* Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Root->SetMobility(EComponentMobility::Movable);
	RootComponent = Root;

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	Mesh->SetupAttachment(Root);
	Mesh->SetMobility(EComponentMobility::Movable);
	// BlockAll: he lands on and walks round it, and the spark's own trace finds it (C25: no new channel).
	Mesh->SetCollisionProfileName(UCollisionProfile::BlockAll_ProfileName);
	Mesh->SetGenerateOverlapEvents(false);
	Mesh->SetCanEverAffectNavigation(false);
}

void ADragonHuntStructure::BeginPlay()
{
	Super::BeginPlay();
	if (UDragonHuntSubsystem* Hunt = GetHunt()) Hunt->RegisterReactor(this);
}

void ADragonHuntStructure::EndPlay(const EEndPlayReason::Type Reason)
{
	if (UDragonHuntSubsystem* Hunt = GetHunt()) Hunt->UnregisterReactor(this);
	Super::EndPlay(Reason);
}

UDragonHuntSubsystem* ADragonHuntStructure::GetHunt() const
{
	return UDragonHuntSubsystem::Get(this);
}

void ADragonHuntStructure::InitFromDef(const FHuntStructureDef& InDef, int32 InCamp)
{
	Def = InDef;
	Camp = InCamp;
	SetActorLocationAndRotation(Def.PosM * DragonUnits::M, FRotator(0.0, FMath::RadiansToDegrees(Def.YawRad), 0.0));
}

void ADragonHuntStructure::LoadMesh(FName KitName, UStaticMesh* StandIn, const FVector& StandInScale)
{
	if (!Mesh) return;
	if (UStaticMesh* Kit = LoadHuntKit(KitName))
	{
		// The kit is modelled in metres with its origin at ground centre, front +X (§9): as is.
		Mesh->SetStaticMesh(Kit);
		Mesh->SetRelativeLocation(FVector::ZeroVector);
		Mesh->SetRelativeScale3D(FVector::OneVector);
		return;
	}
	if (!StandIn) return;
	// The engine's basic shapes are 1 m and centred: scale to size and lift onto the ground.
	Mesh->SetStaticMesh(StandIn);
	Mesh->SetRelativeScale3D(StandInScale);
	Mesh->SetRelativeLocation(FVector(0.0, 0.0, 50.0 * StandInScale.Z));
	if (UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial")))
		if (UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Base, this))
		{
			MID->SetVectorParameterValue(TEXT("Color"), StandInTint(Def.Kind));
			Mesh->SetMaterial(0, MID);
		}
}

void ADragonHuntStructure::OnDragonForce(const FDragonForceEvent& Event)
{
	// The base (lean-to, crates): a spark that lands ON it leaves a char mark, nothing more.
	if (Event.Kind != EDragonForce::Spark) return;
	if (FVector::DistXY(Event.AtM, Def.PosM) > Def.RadiusM + 1.f) return;
	if (ADragonFX* FX = ADragonFX::Get(this)) FX->Scorch(Event.AtM * DragonUnits::M, FVector::UpVector, FMath::Max(150.f, Def.RadiusM * 60.f));
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] %s scorched"), *Def.Id.ToString());
}

bool ADragonHuntStructure::CanCollapse() const
{
	// S3: never while anyone is on or at it, never with a person within 3 m of its footprint.
	if (!DragonCore::Hunt::Safety::CanCollapse(Occupants.Num())) return false;
	return !AnyoneWithin(GetHunt(), Def.PosM, Def.RadiusM + CollapseClearM);
}

void ADragonHuntStructure::StartBurning(float Seconds)
{
	if (Seconds <= 0.f) return;
	const bool bWas = IsBurning();
	BurnLeft = FMath::Max(BurnLeft, Seconds);
	FlameT = 0.f;
	SetActorTickEnabled(true);
	if (!bWas) UE_LOG(LogDragon, Log, TEXT("[Hunt] %s burning %.0f s"), *Def.Id.ToString(), Seconds);
}

void ADragonHuntStructure::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!IsBurning()) return;
	const UDragonHuntSubsystem* Hunt = GetHunt();
	if (Hunt && Hunt->IsFrozen()) return;
	const float Dt = FMath::Min(DeltaSeconds, 0.1f);
	const float T0 = FlameT;
	FlameT += Dt;
	BurnLeft -= Dt;

	// Flames over the footprint, strongest in the first seconds, guttering at the end.
	const float Life01 = FMath::Clamp(BurnLeft / 4.f, 0.f, 1.f);
	const int32 N = FMath::Max(0, FMath::FloorToInt(FlameT * BurnFlameRate * Life01) - FMath::FloorToInt(T0 * BurnFlameRate * Life01));
	if (N > 0)
		if (ADragonFX* FX = ADragonFX::Get(this))
		{
			uint32 Seed = GetUniqueID() * 2654435761u + (uint32)(FlameT * 113.f);
			auto R = [&Seed]() { Seed = Seed * 1664525u + 1013904223u; return ((Seed >> 8) & 0xFFFF) / 65535.f; };
			FVector Lo, Ext;
			GetActorBounds(true, Lo, Ext);
			const FVector C = Def.PosM * DragonUnits::M;
			const float Rad = FMath::Max(60.f, Def.RadiusM * 70.f);
			const float H = FMath::Clamp((float)Ext.Z * 2.f, 80.f, 300.f);
			for (int32 k = 0; k < N; ++k)
			{
				FDragonPuff P;
				P.Channel = 1;
				const bool bSmoke = (k % 4) == 3;
				P.Kind = bSmoke ? EDragonPuff::Smoke : EDragonPuff::Glow;
				const float A = R() * 2.f * PI, Rr = Rad * FMath::Sqrt(R());
				P.Pos = C + FVector(FMath::Cos(A) * Rr, FMath::Sin(A) * Rr, H * (0.15f + 0.7f * R()));
				if (bSmoke)
				{
					P.Vel = FVector((R() - 0.5f) * 40.f, (R() - 0.5f) * 40.f, 120.f + 80.f * R());
					P.Drag = 0.6f; P.Buoyancy = 45.f;
					P.Life = 3.5f + 2.f * R();
					P.Size0 = 120.f; P.Size1 = 420.f + 200.f * R();
					P.Colour0 = FLinearColor(0.1f, 0.09f, 0.08f); P.Colour1 = FLinearColor(0.26f, 0.25f, 0.25f);
					P.Intensity = 0.5f; P.FadeIn = 0.1f; P.Spin = R() - 0.5f;
				}
				else
				{
					P.Vel = FVector(0.f, 0.f, 120.f + 160.f * R());
					P.Drag = 1.4f; P.Buoyancy = 160.f;
					P.Life = 0.6f + 0.5f * R();
					P.Size0 = 70.f + 50.f * R(); P.Size1 = 25.f; P.GrowPow = 0.8f;
					P.Colour0 = FMath::Lerp(FireGold, FireOrange, R()) * (4.f + 2.f * R()); P.Colour1 = FireDeep * 0.7f;
					P.FadeIn = 0.12f; P.Spin = R() - 0.5f;
				}
				FX->Spawn(P);
			}
		}

	if (BurnLeft <= 0.f)
	{
		BurnLeft = 0.f;
		if (ADragonFX* FX = ADragonFX::Get(this)) FX->Scorch(Def.PosM * DragonUnits::M, FVector::UpVector, FMath::Max(200.f, Def.RadiusM * 110.f));
		UE_LOG(LogDragon, Log, TEXT("[Hunt] %s burnt out"), *Def.Id.ToString());
		OnBurnt();
		// Subclasses that need the tick for their own reasons turn it back on in OnBurnt/Tick.
		if (GetKind() != EHuntStructureKind::Brazier && GetKind() != EHuntStructureKind::CageCart) SetActorTickEnabled(false);
	}
}

// =====================================================================================================
// ADragonHuntProp
// =====================================================================================================

void ADragonHuntProp::InitFromDef(const FHuntStructureDef& InDef, int32 InCamp)
{
	Super::InitFromDef(InDef, InCamp);
	// Stand-in by kind: the lean-to is a low turf block, anything else a crate the size of its footprint.
	if (Def.Kind == EHuntStructureKind::LeanTo) LoadMesh(Def.Mesh.IsNone() ? FName(TEXT("leanto")) : Def.Mesh, Basic(TEXT("Cube")), FVector(4.5, 3.0, 2.2));
	else
	{
		const double S = FMath::Clamp(Def.RadiusM * 1.2, 0.5, 3.0);
		LoadMesh(Def.Mesh, Basic(TEXT("Cube")), FVector(S, S, FMath::Min(S, 1.2)));
	}
	if (Def.Mesh == FName(TEXT("hearth"))) DressHearth();
}

void ADragonHuntProp::DressHearth()
{
	// (FIX_WorldRealism) The kit's hearth ring is eleven smooth ellipsoids in a flat stone colour: from the camp
	// shots' 60 m they read as white domes. The kit's stones go sooty-dark, and scanned field stones (Poly Haven
	// stone_01, ~0.5 m) lie round the ring at the same radius, tipped and half sunk, so the ring reads as stones
	// pulled from the moor and blackened by the fire. Visual only (no collision): the hunt sees what it did.
	if (!Mesh || !Mesh->GetStaticMesh()) return;
	for (int32 k = 0; k < Mesh->GetNumMaterials(); ++k)
		if (UMaterialInterface* Mt = Mesh->GetMaterial(k); Mt && Mt->GetName().Contains(TEXT("Stone")))
			if (UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Mt, this))
			{
				MID->SetVectorParameterValue(TEXT("BaseColorFactor"), FLinearColor(0.22f, 0.205f, 0.19f, 1.f));
				MID->SetVectorParameterValue(TEXT("Tint"), FLinearColor(0.22f, 0.205f, 0.19f, 1.f));
				Mesh->SetMaterial(k, MID);
			}
	UStaticMesh* Stone = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/World/Models/rocks/stone_01/stone_01_2k_ue/StaticMeshes/stone_01_2k_ue.stone_01_2k_ue"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Stone) return;
	UMaterialInstanceDynamic* Soot = nullptr;
	uint32 Seed = 0x5EA27u;
	auto R = [&Seed]() { Seed = Seed * 1664525u + 1013904223u; return ((Seed >> 8) & 0xFFFF) / 65535.f; };
	constexpr int32 N = 12;
	for (int32 k = 0; k < N; ++k)
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, NAME_None, RF_Transient);
		C->SetStaticMesh(Stone);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		C->SetupAttachment(RootComponent);
		const float A = 2.f * PI * (k + 0.35f * R()) / N;
		const float Rad = 0.8f + 0.06f * R();
		const float Sc = 2.6f + 1.4f * R();
		C->SetRelativeTransform(FTransform(FRotator((R() - 0.5f) * 30.f, FMath::RadiansToDegrees(A) + 90.f + (R() - 0.5f) * 40.f, (R() - 0.5f) * 30.f),
			FVector(FMath::Cos(A) * Rad, FMath::Sin(A) * Rad, -0.04f - 0.05f * R()) * DragonUnits::M, FVector(Sc)));
		if (!Soot)
			if (UMaterialInterface* Base = Stone->GetMaterial(0))
			{
				Soot = UMaterialInstanceDynamic::Create(Base, this);
				Soot->SetVectorParameterValue(TEXT("Tint"), FLinearColor(0.3f, 0.28f, 0.26f));
			}
		if (Soot) C->SetMaterial(0, Soot);
		C->RegisterComponent();
	}
}

// =====================================================================================================
// ADragonNetRack
// =====================================================================================================

void ADragonNetRack::InitFromDef(const FHuntStructureDef& InDef, int32 InCamp)
{
	Super::InitFromDef(InDef, InCamp);
	LoadMesh(Def.Mesh.IsNone() ? FName(TEXT("net_rack")) : Def.Mesh, Basic(TEXT("Cube")), FVector(5.0, 0.5, 2.4));
	Stock = 6;
	if (const UDragonHuntSubsystem* Hunt = GetHunt())
		if (Hunt->GetWorldDef().Camps.IsValidIndex(Camp)) Stock = Hunt->GetWorldDef().Camps[Camp].NetsStock;
	ScatteredLeft = 0.f;
}

bool ADragonNetRack::Take()
{
	// ScatteredLeft holds the WORLD TIME the scattered pile is gathered again (0 = not scattered):
	// the rack has no tick of its own, so the 60 s is a deadline rather than a countdown.
	const UWorld* World = GetWorld();
	if (ScatteredLeft > 0.f && World && World->GetTimeSeconds() < ScatteredLeft) return false;
	ScatteredLeft = 0.f;
	if (IsBurning() || Stock <= 0) return false;
	--Stock;
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] %s: a throw-net taken, %d left"), *Def.Id.ToString(), Stock);
	return true;
}

bool ADragonNetRack::TakeScattered()
{
	if (Take()) return true;
	if (IsBurning() || Stock <= 0) return false;
	--Stock;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] %s: a net gleaned from the scattered pile, %d left"), *Def.Id.ToString(), Stock);
	return true;
}

void ADragonNetRack::OnDragonForce(const FDragonForceEvent& Event)
{
	switch (Event.Kind)
	{
	case EDragonForce::Spark:
	{
		// "Burn the nets" (STORY_BIBLE §6.7): tarred nets go up at once; the stock is gone for the day.
		if (FVector::DistXY(Event.AtM, Def.PosM) > Def.RadiusM + Event.RadiusM * 0.5f + 1.f) break;
		if (IsBurning()) break;
		if (Stock <= 0) { Super::OnDragonForce(Event); break; }   // an empty rack only chars
		Stock = 0;
		StartBurning(NetRackBurnS);
		break;
	}
	case EDragonForce::Downwash:
	{
		if (IsBurning())
		{
			// A wet dragon's wings beat the fire down; a dry one's only fan it.
			if (Event.bWet) BurnLeft = FMath::Min(BurnLeft, 2.f);
			break;
		}
		const UWorld* World = GetWorld();
		if (!World || Event.Strength < 0.2f) break;
		const bool bAlready = ScatteredLeft > 0.f && World->GetTimeSeconds() < ScatteredLeft;
		ScatteredLeft = (float)World->GetTimeSeconds() + NetRackScatterS;
		if (!bAlready)
		{
			UE_LOG(LogDragon, Log, TEXT("[Hunt] %s: the laid nets blown about (60 s)"), *Def.Id.ToString());
			// Loose net and dust whipped off the pile.
			if (ADragonFX* FX = ADragonFX::Get(this))
				for (int32 k = 0; k < 8; ++k)
				{
					FDragonPuff P;
					P.Channel = 1;
					P.Kind = EDragonPuff::Smoke;
					const float A = k * 0.785f;
					P.Pos = Def.PosM * DragonUnits::M + FVector(FMath::Cos(A) * 150.f, FMath::Sin(A) * 150.f, 40.f);
					P.Vel = FVector(FMath::Cos(A), FMath::Sin(A), 0.2f) * 450.f;
					P.Drag = 1.8f; P.Buoyancy = 20.f;
					P.Life = 2.f;
					P.Size0 = 80.f; P.Size1 = 300.f;
					P.Colour0 = FLinearColor(0.42f, 0.38f, 0.3f); P.Colour1 = FLinearColor(0.5f, 0.47f, 0.4f);
					P.Intensity = 0.3f; P.FadeIn = 0.05f;
					FX->Spawn(P);
				}
		}
		break;
	}
	default:
		break;
	}
}

void ADragonNetRack::OnBurnt()
{
	// Empty until the subsystem restocks it on the next saga day (Hunt blob "rackBurntDay").
	Stock = 0;
}

namespace
{
	/** Stands a tipped brazier back on its feet with its coals in the basket (lit or not is the caller's).
	 *  A file-static so DragonHuntStructure.h keeps the architect's declarations exactly. */
	void BrazierUpright(ADragonBrazier* B, const FHuntStructureDef& D, int32 LightId, bool& bTipped, float& TippedT)
	{
		const bool bWas = bTipped;
		bTipped = false;
		TippedT = 0.f;
		B->SetActorRotation(FRotator(0.0, FMath::RadiansToDegrees(D.YawRad), 0.0));
		if (UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(B)) Lights->SetPos(LightId, D.PosM + FVector(0.0, 0.0, BrazierFlameZ));
		if (bWas) UE_LOG(LogDragon, Log, TEXT("[Hunt] %s set up again"), *D.Id.ToString());
	}
}

// =====================================================================================================
// ADragonBrazier
// =====================================================================================================

void ADragonBrazier::InitFromDef(const FHuntStructureDef& InDef, int32 InCamp)
{
	Super::InitFromDef(InDef, InCamp);
	LoadMesh(Def.Mesh.IsNone() ? FName(TEXT("brazier")) : Def.Mesh, Basic(TEXT("Cylinder")), FVector(0.7, 0.7, 1.5));
	if (UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this))
	{
		if (LightId != INDEX_NONE) Lights->Unregister(LightId);
		FDragonGameLight L;
		L.Kind = EDragonLightKind::Brazier;
		L.PosM = Def.PosM + FVector(0.0, 0.0, BrazierFlameZ);
		L.RadiusM = UDragonLightSubsystem::DefaultRadius(EDragonLightKind::Brazier);
		L.SnuffHoldS = UDragonLightSubsystem::DefaultSnuffHold(EDragonLightKind::Brazier);
		L.bLit = Def.bLitAtStart;
		L.bSheltered = true;           // rain hisses on coals but doesn't put a basket of them out
		L.bSnuffable = !Def.bChained;  // M6a Lantern Season: a basket on a chain swings, the coals stay in
		L.Owner = Def.Id;
		LightId = Lights->Register(L);
	}
	bTipped = false;
	TippedT = 0.f;
}

void ADragonBrazier::EndPlay(const EEndPlayReason::Type Reason)
{
	if (LightId != INDEX_NONE)
		if (UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this)) Lights->Unregister(LightId);
	LightId = INDEX_NONE;
	Super::EndPlay(Reason);
}

bool ADragonBrazier::IsLit() const
{
	const UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this);
	const FDragonGameLight* L = Lights ? Lights->Find(LightId) : nullptr;
	return L && L->bLit;
}

void ADragonBrazier::OnDragonForce(const FDragonForceEvent& Event)
{
	UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this);
	switch (Event.Kind)
	{
	case EDragonForce::TailSweep:
	{
		if (bTipped) break;
		// The dispatcher sends the arc as a circle centred behind him (AtM = him + Dir * RadiusM): only
		// what the tail actually swept goes over, within 75 degrees of the arc's centre line seen from him.
		const FVector Dir = FVector(Event.DirM.X, Event.DirM.Y, 0.0).GetSafeNormal();
		const FVector HimM = Event.AtM - Dir * Event.RadiusM;
		FVector To = Def.PosM - HimM; To.Z = 0.0;
		const double D = To.Size();
		if (D > 2.0 * Event.RadiusM + Def.RadiusM) break;
		if (D > 0.5 && !Dir.IsNearlyZero() && FVector::DotProduct(To / D, Dir) < FMath::Cos(FMath::DegreesToRadians(75.f))) break;
		// It would go over the way the tail was going: the tripod lies along the sweep and the basket's
		// coals land ~1.3 m out. S3: nothing heavy (or burning) comes down where people stand, so with
		// anyone within 3 m of that fall it only rocks on its legs and stays up (the tail's knock-down
		// has not slid anyone yet: they still count where they stood, which errs on the safe side).
		const FVector Away = !Dir.IsNearlyZero() ? Dir : (D > 0.01 ? To / D : FVector::ForwardVector);
		const double FallYaw = FMath::RadiansToDegrees(FMath::Atan2(Away.Y, Away.X));
		std::vector<DragonCore::Vec3> Near;
		if (const UDragonHuntSubsystem* Hunt = GetHunt())
			for (const FHuntPerson& P : Hunt->GetPeople())
				if (!P.bInside) Near.push_back(DragonCore::Vec3(P.PosM.X, P.PosM.Y, P.PosM.Z));
		const FVector FallC = Def.PosM + Away * BrazierFallHalfM;
		const double FallYawRad = FMath::Atan2(Away.Y, Away.X);
		if (!DragonCore::Hunt::Safety::CartTipClear(DragonCore::Vec3(FallC.X, FallC.Y, FallC.Z), BrazierFallHalfM, BrazierFallHalfW, FallYawRad, Near))
		{
			UE_LOG(LogDragon, Log, TEXT("[Hunt] %s rocks on its legs (someone within 3 m of where it would fall)"), *Def.Id.ToString());
			break;
		}
		bTipped = true;
		TippedT = 0.f;
		// Pitch -80 about the fall direction lays the tripod on its side (UE pitch raises +X; the actor
		// yaw is turned to the fall direction first so "forward" is where it falls).
		SetActorRotation(FRotator(-80.0, FallYaw, 0.0));
		if (Lights)
		{
			if (const FDragonGameLight* L = Lights->Find(LightId))
				if (L->bLit) DragonHuntSfx::Knockdown(this, L->PosM * DragonUnits::M);
			Lights->TipOver(LightId);
			// The coals now lie on the turf where the basket landed.
			Lights->SetPos(LightId, Def.PosM + Away * 1.3 + FVector(0.0, 0.0, 0.2));
		}
		UE_LOG(LogDragon, Log, TEXT("[Hunt] %s tipped by the tail"), *Def.Id.ToString());
		SetActorTickEnabled(true);
		break;
	}
	case EDragonForce::Spark:
	{
		// A spark within 6 m lights it (the light subsystem's Ignite does the same from Blast; doing
		// it here as well keeps a brazier honest whoever dispatches). Spilled coals relight too.
		if (!Lights) break;
		const FDragonGameLight* L = Lights->Find(LightId);
		if (L && !L->bLit && FVector::Dist(Event.AtM, L->PosM) <= 6.f + Def.RadiusM)
			Lights->SetLit(LightId, true, EDragonLightChange::Lit);
		break;
	}
	default:
		// Downwash snuffs it through UDragonLightSubsystem::ApplyDownwash (one accumulator, not two).
		break;
	}
}

void ADragonBrazier::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bTipped) { if (!IsBurning()) SetActorTickEnabled(false); return; }
	const UDragonHuntSubsystem* Hunt = GetHunt();
	if (Hunt && Hunt->IsFrozen()) return;
	TippedT += FMath::Min(DeltaSeconds, 0.1f);
	// Set up again by the next crew member who passes: after 20 s, once someone is about. (The
	// subsystem's routine may Relight it first, by hand; either way once.)
	if (TippedT >= BrazierRelightS && Hunt)
	{
		for (const FHuntPerson& P : Hunt->GetPeople())
			if (P.Camp == Camp && P.IsStanding() && FVector::DistSquaredXY(P.PosM, Def.PosM) < BrazierRelightNearM * BrazierRelightNearM)
			{
				// Braziers burn from 19:30 to 07:00 (IMPL_M2 §5.3): set up by day it stays cold.
				float Hours = 22.f;
				if (const ADragonSky* Sky = ADragonSky::Get(this)) Hours = Sky->Hours;
				if (Hours >= 19.5f || Hours < 7.f) Relight();
				else BrazierUpright(this, Def, LightId, bTipped, TippedT);
				break;
			}
	}
}

void ADragonBrazier::Relight()
{
	BrazierUpright(this, Def, LightId, bTipped, TippedT);
	if (UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this)) Lights->SetLit(LightId, true, EDragonLightChange::Lit);
}

// =====================================================================================================
// ADragonHornPost
// =====================================================================================================

void ADragonHornPost::InitFromDef(const FHuntStructureDef& InDef, int32 InCamp)
{
	Super::InitFromDef(InDef, InCamp);
	LoadMesh(Def.Mesh.IsNone() ? FName(TEXT("horn_post")) : Def.Mesh, Basic(TEXT("Cylinder")), FVector(0.3, 0.3, 2.4));
}

void ADragonHornPost::OnDragonForce(const FDragonForceEvent& Event)
{
	if (Event.Kind != EDragonForce::Spark) return;
	if (FVector::DistXY(Event.AtM, Def.PosM) > Def.RadiusM + 2.f) return;
	// The carved stake catches; the horn-man is never at it when it does (S1: the bolt would have
	// air-burst short of him), and a burning stake stands: nothing falls (S3).
	if (!IsBurning()) StartBurning(HornPostBurnS);
}
