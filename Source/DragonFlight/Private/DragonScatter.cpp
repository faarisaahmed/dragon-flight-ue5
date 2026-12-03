#include "DragonScatter.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "DragonFlight.h"
#include "DragonWorldSubsystem.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "EngineUtils.h"
#include "LandscapeProxy.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Engine/GameInstance.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Modules/ModuleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Scalability.h"
#include "Misc/ScopeExit.h"
#include "Materials/MaterialInterface.h"
#include "DragonLair.h"
#include "Dom/JsonObject.h"
#include "Core/DragonLairCore.h"

namespace
{
	constexpr double M = 100.0;

	float Smooth(float X, float A, float B)
	{
		const float T = FMath::Clamp((X - A) / (B - A), 0.f, 1.f);
		return T * T * (3.f - 2.f * T);
	}

	/** Smooth value noise in [0,1] on a grid of CellM metres: clumps, groves, boulder fields. */
	float Clump(double XM, double YM, double CellM, uint32 Seed)
	{
		const double U = XM / CellM, V = YM / CellM;
		const int64 X0 = (int64)FMath::FloorToDouble(U), Y0 = (int64)FMath::FloorToDouble(V);
		auto Hv = [Seed](int64 X, int64 Y)
		{
			uint32 h = (uint32)(X * 73856093) ^ (uint32)(Y * 19349663) ^ (Seed * 83492791u);
			h ^= h >> 13; h *= 0x5bd1e995u; h ^= h >> 15;
			return (h & 0xFFFF) / 65535.f;
		};
		float TX = (float)(U - X0), TY = (float)(V - Y0);
		TX = TX * TX * (3.f - 2.f * TX); TY = TY * TY * (3.f - 2.f * TY);
		return FMath::Lerp(FMath::Lerp(Hv(X0, Y0), Hv(X0 + 1, Y0), TX), FMath::Lerp(Hv(X0, Y0 + 1), Hv(X0 + 1, Y0 + 1), TX), TY);
	}

	/** (FIX_Terrain F10) Clump() on a lattice turned 31 degrees, its domain warped by a second lattice and an
	 *  octave at 0.43x mixed in: ragged stands lying at no angle, where plain value noise on an axis-aligned
	 *  grid drew squares, plus signs and bars that read from the air. Same range, ~the same cover. */
	float ClumpOrganic(double XM, double YM, double CellM, uint32 Seed)
	{
		const double C = 0.8577, S = 0.5141;
		const double XR = C * XM - S * YM, YR = S * XM + C * YM;
		const double WX = (Clump(XR, YR, CellM * 0.9, Seed + 101) - 0.5) * CellM * 0.8;
		const double WY = (Clump(XR + 517.0, YR - 233.0, CellM * 0.9, Seed + 202) - 0.5) * CellM * 0.8;
		const float N = Clump(XR + WX, YR + WY, CellM, Seed) * 0.7f + Clump(YR - WY, -XR + WX, CellM * 0.43, Seed + 7) * 0.3f;
		return FMath::Clamp((N - 0.5f) * 1.35f + 0.5f, 0.f, 1.f);
	}

	/** Small deterministic hash -> [0,1). Same tile, same trees, every visit. */
	struct FTileRand
	{
		uint32 S;
		explicit FTileRand(uint32 Seed) : S(Seed ? Seed : 0x9E3779B9u) {}
		float Next()
		{
			S ^= S << 13; S ^= S >> 17; S ^= S << 5;
			return (S & 0xFFFFFF) / 16777216.f;
		}
	};
}

ADragonScatter::ADragonScatter()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.f;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ADragonScatter::SetupDefaultLayers(const TMap<FName, TArray<TSoftObjectPtr<UStaticMesh>>>& ByGroup)
{
	ScatterLayers.Reset();
	auto Add = [&](FName Name, EDragonScatterKind Kind, FName Group, float PerHa, float Tile, float Radius, FVector2D Scale, float Sink, float Align, bool bShadow, bool bCollide, int32 Seed)
	{
		const TArray<TSoftObjectPtr<UStaticMesh>>* Found = ByGroup.Find(Group);
		if (!Found || Found->Num() == 0) return;
		// glTF scans carry their lower LODs as separate meshes: keep only full detail.
		TArray<TSoftObjectPtr<UStaticMesh>> Filtered;
		for (const TSoftObjectPtr<UStaticMesh>& S : *Found)
		{
			const FString N = S.GetAssetName();
			if (N.Contains(TEXT("_LOD")) && !N.Contains(TEXT("_LOD0"))) continue;
			Filtered.Add(S);
		}
		// Trees are full-grown trees only (mostly the dense fir: a spruce wood, not a pine
		// heath); the saplings are their own layer.
		if (Kind == EDragonScatterKind::Tree || Kind == EDragonScatterKind::Sapling)
		{
			TArray<TSoftObjectPtr<UStaticMesh>> Kept;
			for (const TSoftObjectPtr<UStaticMesh>& S : Filtered)
			{
				const FString N = S.GetAssetName().ToLower();
				const bool bSapling = N.Contains(TEXT("sapling"));
				if ((Kind == EDragonScatterKind::Sapling) != bSapling) continue;
				Kept.Add(S);
				if (Kind == EDragonScatterKind::Tree && N.Contains(TEXT("fir"))) { Kept.Add(S); Kept.Add(S); }   // 3 fir : 1 pine
			}
			if (Kept.Num()) Filtered = MoveTemp(Kept);
		}
		const TArray<TSoftObjectPtr<UStaticMesh>>* Meshes = &Filtered;
		if (Meshes->Num() == 0) return;
		FDragonScatterLayer L;
		L.Name = Name; L.Kind = Kind; L.Meshes = *Meshes; L.PerHectare = PerHa; L.TileM = Tile; L.RadiusM = Radius;
		L.ScaleRange = Scale; L.SinkM = Sink; L.AlignToSlope = Align; L.bCastShadow = bShadow; L.bCollide = bCollide; L.Seed = Seed;
		ScatterLayers.Add(L);
	};
	//   name        kind                          group          /ha    tile   radius  scale                 sink  align shadow collide seed
	Add("Trees",    EDragonScatterKind::Tree,     "trees",       420.f, 256.f, 3000.f, FVector2D(1.05f, 1.85f), 0.4f, 0.f, true,  false, 11);
	Add("Saplings", EDragonScatterKind::Sapling,  "trees",       40.f,  192.f, 2500.f, FVector2D(0.35f, 0.7f), 0.2f, 0.f, true,  false, 23);
	Add("DeadWood", EDragonScatterKind::DeadWood, "deadwood",    8.f,   192.f, 1500.f, FVector2D(0.8f, 1.4f), 0.2f, 0.8f, true, false, 37);
	// The Poly Haven cliff and rock scans are already life-size (cliff pieces 20-50 m), so
	// they are scattered near 1:1 and sparsely; the terrain is the landform, they are detail.
	Add("Rocks",    EDragonScatterKind::Rock,     "rocks",       90.f,  256.f, 5000.f, FVector2D(0.9f, 2.2f), 0.4f, 0.7f, true,  true,  41);
	// Stones in the grass at your feet (the same scans, small).
	Add("Stones",   EDragonScatterKind::Stone,    "rocks",       160.f, 64.f,  450.f,  FVector2D(0.12f, 0.4f), 0.1f, 0.8f, true,  false, 43);
	// (No cliff pieces any more: set into steep faces, the 20-50 m scans stuck out across coves
	// as floating ribbons and slabs. The landscape's triplanar rock carries the cliffs.)
	// Turf itself is the landscape grass system's job now; this adds the odd bigger shrub.
	Add("Ground",   EDragonScatterKind::Ground,   "ground",      500.f, 32.f, 350.f,  FVector2D(0.7f, 1.3f), 0.05f, 0.6f, false, false, 67);
	// Juniper, heather and bracken clumps big enough to read from flying height.
	Add("Shrubs",   EDragonScatterKind::Shrub,    "ground",      60.f,  128.f, 1400.f, FVector2D(1.3f, 2.6f), 0.1f, 0.5f, true,  false, 71);
	for (FDragonScatterLayer& L : ScatterLayers)
	{
		if (L.Kind == EDragonScatterKind::Shrub)
			L.Meshes.RemoveAll([](const TSoftObjectPtr<UStaticMesh>& S) { const FString N = S.GetAssetName(); return !(N.Contains(TEXT("shrub")) || N.Contains(TEXT("fern"))); });
		if (L.Kind == EDragonScatterKind::Stone)
			L.Meshes.RemoveAll([](const TSoftObjectPtr<UStaticMesh>& S) { return S.GetAssetName().Contains(TEXT("coast")); });
	}
}

void ADragonScatter::BeginPlay()
{
	// -NoScatter=Cliffs+Rocks : leave layers out (to see what a layer is responsible for).
	{
		FString No;
		if (FParse::Value(FCommandLine::Get(), TEXT("NoScatter="), No))
		{
			TArray<FString> Names; No.ParseIntoArray(Names, TEXT("+"));
			ScatterLayers.RemoveAll([&](const FDragonScatterLayer& L) { return Names.Contains(L.Name.ToString()); });
		}
	}
	Super::BeginPlay();
	LoadMasks();
	if (const UGameInstance* GI = GetGameInstance())
	{
		if (const UDragonWorldSubsystem* WS = GI->GetSubsystem<UDragonWorldSubsystem>())
		{
			WorldSizeM = WS->GetTerrainSize() / M;
			WorldSub = WS;
		}
	}
	// Drift ice off the arctic islands: the cliff and boulder scans, recast in ice.
	IceMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Materials/M_Ice.M_Ice"));
	if (IceMaterial && !ScatterLayers.ContainsByPredicate([](const FDragonScatterLayer& L) { return L.Kind == EDragonScatterKind::Iceberg; }))
	{
		FDragonScatterLayer Ice;
		Ice.Name = TEXT("Icebergs"); Ice.Kind = EDragonScatterKind::Iceberg;
		for (const FDragonScatterLayer& L : ScatterLayers)
			if (L.Kind == EDragonScatterKind::Cliff || L.Kind == EDragonScatterKind::Rock)
				for (const TSoftObjectPtr<UStaticMesh>& Mh : L.Meshes)
					if (!Mh.GetAssetName().Contains(TEXT("coast_land"))) Ice.Meshes.Add(Mh);
		Ice.PerHectare = 0.05f; Ice.TileM = 1024.f; Ice.RadiusM = 14000.f;
		Ice.ScaleRange = FVector2D(0.5f, 2.2f); Ice.SinkM = 0.f; Ice.AlignToSlope = 0.f;
		Ice.bCastShadow = true; Ice.bCollide = true; Ice.Seed = 79;
		if (Ice.Meshes.Num()) ScatterLayers.Add(Ice);
	}
	// (FIX_WorldRealism) Crags: Poly Haven's angular rock-face scans set into the sheer feet of the sea cliffs, standing a
	// metre or two proud of the 5.5 m heightfield so a face's foot breaks into buttresses and fallen blocks (the stacks'
	// feet: BuildStackSkins). Placed piece by piece against the face (PlaceCrag), never where the
	// face ends sideways or the piece would overhang air: the old cliff layer (20-50 m coast scans set by the centre
	// height alone) stuck out across coves as floating slabs. Visual only: no collision, so the hunt's traces and the
	// flight model see exactly the ground they always did. -NoScatter=Crags leaves them out.
	if (!ScatterLayers.ContainsByPredicate([](const FDragonScatterLayer& L) { return L.Kind == EDragonScatterKind::Crag; })
		&& !FParse::Param(FCommandLine::Get(), TEXT("NoCrags")))
	{
		FString No; FParse::Value(FCommandLine::Get(), TEXT("NoScatter="), No);
		FDragonScatterLayer Cr;
		Cr.Name = TEXT("Crags"); Cr.Kind = EDragonScatterKind::Crag;
		for (const TCHAR* P : { TEXT("/Game/World/Models/cliffs/rock_face_01/rock_face_01_2k_ue/StaticMeshes/rock_face_01_2k_ue.rock_face_01_2k_ue"),
			TEXT("/Game/World/Models/cliffs/rock_face_02/rock_face_02_2k_ue/StaticMeshes/rock_face_02_2k_ue.rock_face_02_2k_ue") })
			Cr.Meshes.Add(TSoftObjectPtr<UStaticMesh>(FSoftObjectPath(P)));
		Cr.PerHectare = 110.f; Cr.TileM = 128.f; Cr.RadiusM = 2600.f;
		Cr.ScaleRange = FVector2D(0.8f, 1.35f); Cr.SinkM = 0.f; Cr.AlignToSlope = 0.f;
		Cr.bCastShadow = true; Cr.bCollide = false; Cr.Seed = 83;
		if (!No.Contains(TEXT("Crags"))) ScatterLayers.Add(Cr);
		// no crags in a lair's mouth or round its kit (the shelters carry their own scanned rock)
		for (const DragonCore::Lair::LairDef& D : DragonCore::Lair::All())
		{
			FVector O; float Yaw = 0.f;
			if (ADragonLair::ResolveSite(this, FName(ANSI_TO_TCHAR(D.Id)), O, Yaw)) CragClears.Add(FVector3f((float)O.X, (float)O.Y, 36.f));
		}
	}
	// (M6a) Bracken: Lundr's lanes and patches (ADragonScatter::AddLane / AddBracken, from Data/Sites/lundr.json via
	// the hunt). Dense ferns only where a lane's edge or a patch is; tiles that touch none are skipped whole.
	if (!ScatterLayers.ContainsByPredicate([](const FDragonScatterLayer& L) { return L.Kind == EDragonScatterKind::Bracken; }))
	{
		FDragonScatterLayer Br;
		Br.Name = TEXT("Bracken"); Br.Kind = EDragonScatterKind::Bracken;
		for (const FDragonScatterLayer& L : ScatterLayers)
			if (L.Kind == EDragonScatterKind::Shrub || L.Kind == EDragonScatterKind::Ground)
				for (const TSoftObjectPtr<UStaticMesh>& Mh : L.Meshes)
					if (Mh.GetAssetName().Contains(TEXT("fern"))) Br.Meshes.AddUnique(Mh);
		Br.PerHectare = 3200.f; Br.TileM = 32.f; Br.RadiusM = 420.f;
		Br.ScaleRange = FVector2D(2.2f, 3.4f);   // knee-high to a man: a dragon lying flat is half hidden; the lanes' trodden middles stay bare Br.SinkM = 0.05f; Br.AlignToSlope = 0.5f;
		Br.bCastShadow = true; Br.bCollide = false; Br.Seed = 97;
		if (Br.Meshes.Num()) ScatterLayers.Add(Br);
	}
	BuildStackSkins();
	LayerMeshes.SetNum(ScatterLayers.Num());
	ShoreMesh.SetNum(ScatterLayers.Num());
	for (int32 i = 0; i < ScatterLayers.Num(); ++i)
	{
		for (const TSoftObjectPtr<UStaticMesh>& S : ScatterLayers[i].Meshes)
		{
			if (UStaticMesh* Mesh = S.LoadSynchronous())
			{
				LayerMeshes[i].Add(Mesh);
				LoadedMeshes.AddUnique(Mesh);
				ShoreMesh[i].Add(Mesh->GetName().Contains(TEXT("coast")));
			}
		}
		// A layer that is all shore or all inland pieces uses them everywhere.
		const int32 NShore = ShoreMesh[i].FilterByPredicate([](bool b) { return b; }).Num();
		if (NShore == 0 || NShore == ShoreMesh[i].Num()) ShoreMesh[i].Reset();
	}
	BuildDressings();
}

void ADragonScatter::BuildStackSkins()
{
	// (FIX_WorldRealism) The sea stacks (World.json cliffs.stacks, Tools/WorldBake/cliffs.mjs) are cones in the 5.5 m
	// heightfield: smooth 60-degree sides from the water to a point. A real stack stands on a sheer, wave-cut foot. Each
	// gets a ring of scanned rock round its foot - pieces as tall as a third to a half of the stack, set into the cone so
	// their faces stand near-vertical from below the water - and the cone above reads as the weathered upper stack.
	// Visual only (no collision): the ground the flight model and the hunt see is unchanged.
	if (FParse::Param(FCommandLine::Get(), TEXT("NoCrags")) || !WorldSub) return;
	const TSharedPtr<FJsonObject> J = WorldSub->GetJson();
	const TSharedPtr<FJsonObject>* Cl = nullptr;
	const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
	if (!J || !J->TryGetObjectField(TEXT("cliffs"), Cl) || !(*Cl)->TryGetArrayField(TEXT("stacks"), List)) return;
	UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/World/Models/cliffs/mountainside/mountainside_2k_ue/StaticMeshes/mountainside_2k_ue.mountainside_2k_ue"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Mesh) return;
	const FBox B = Mesh->GetBoundingBox();
	const double H0 = B.GetSize().Z / M, Front0 = B.Max.Y / M, Back0 = -B.Min.Y / M, W0 = B.GetSize().X / M;
	(void)Back0;
	TArray<FTransform> Xf;
	int32 NStacks = 0;
	for (const TSharedPtr<FJsonValue>& V : *List)
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		if (!O) continue;
		const double CX = O->GetNumberField(TEXT("x")), CY = O->GetNumberField(TEXT("z"));
		const double Top = O->GetNumberField(TEXT("top")), R0 = O->GetNumberField(TEXT("r"));
		if (Top < 12.0) continue;
		bool bClear = true;
		for (const FVector3f& C : CragClears) if (FMath::Square(CX - C.X) + FMath::Square(CY - C.Y) < FMath::Square((double)C.Z + R0)) bClear = false;
		if (!bClear) continue;
		// the foot: pieces about 40% of the stack's height, from 3 m under the sea. (FIX_Pass2) Then two tiers more up the
		// cone, each set into it where its side passes the tier's mid-height and standing a little proud: the stack's
		// silhouette climbs as stepped near-vertical walls to its top instead of a 50-70 degree cone (still no collision).
		FTileRand Rng(HashCombine(::GetTypeHash((int32)CX), ::GetTypeHash((int32)CY)));
		int32 Placed = 0;
		static const bool bNoUpper = FParse::Param(FCommandLine::Get(), TEXT("NoStackTiers"));
		struct FTier { double Frac, Base; int32 MaxN; };
		const FTier Tiers[3] = { { 0.42, -3.0, 16 }, { 0.36, Top * 0.30, 12 }, { 0.30, Top * 0.58, 9 } };
		for (int32 t = 0; t < (bNoUpper ? 1 : 3); ++t)
		{
			const double Scale = FMath::Clamp(Top * Tiers[t].Frac / H0, t == 0 ? 0.9 : 0.5, 2.6);
			const double Ht = H0 * Scale, Front = Front0 * Scale, Wd = W0 * Scale;
			const double ZBot = Tiers[t].Base, ZMid = ZBot + Ht * 0.5;
			// the cone's radius at this tier's mid-height (along +X; refined per bearing below)
			double RTier = 0.0;
			for (double Rr = 1.0; Rr < R0 * 3.0 + 40.0; Rr += 0.75) if (GroundM(CX + Rr, CY) < ZMid) { RTier = Rr; break; }
			if (t > 0 && RTier < 3.0) continue;   // the cone is a point here: nothing to wall
			const int32 N = FMath::Clamp(FMath::RoundToInt(2.0 * PI * ((t == 0 ? R0 : RTier) + 4.0) / (Wd * 0.62)), t == 0 ? 5 : 4, Tiers[t].MaxN);
			for (int32 k = 0; k < N; ++k)
			{
				const double A = 2.0 * PI * (k + 0.3 * Rng.Next() + 0.5 * t) / N;
				const FVector2D D(FMath::Cos(A), FMath::Sin(A));
				// where the cone's side passes the piece's mid-height, along this bearing
				double RFace = -1.0;
				for (double Rr = 1.0; Rr < R0 * 3.0 + 40.0; Rr += 0.75)
					if (GroundM(CX + D.X * Rr, CY + D.Y * Rr) < ZMid) { RFace = Rr; break; }
				if (RFace < 0.0) continue;
				const double Proud = (t == 0 ? 0.8 : 0.4) + (t == 0 ? 1.4 : 0.9) * Rng.Next();
				const FVector2D Org = FVector2D(CX, CY) + D * (RFace + Proud - Front);
				const float Yaw = FMath::RadiansToDegrees((float)A) + (Rng.Next() - 0.5f) * 20.f;
				const float S = (float)(Scale * (0.85 + 0.3 * Rng.Next()));
				Xf.Emplace(FRotator(0.f, Yaw - 90.f, (Rng.Next() - 0.5f) * 6.f), FVector(Org.X * M, Org.Y * M, ZBot * M), FVector(S));
				++Placed;
			}
		}
		if (Placed) ++NStacks;
	}
	if (Xf.Num() == 0) return;
	UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this, TEXT("StackSkins"), RF_Transient);
	C->SetStaticMesh(Mesh);
	for (int32 k = 0; k < Mesh->GetStaticMaterials().Num(); ++k)
		if (UMaterialInterface* Base = Mesh->GetMaterial(k))
		{
			UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(Base, this);
			Mid->SetVectorParameterValue(TEXT("Tint"), FLinearColor(0.36f, 0.36f, 0.385f));
			C->SetMaterial(k, Mid);
		}
	C->SetMobility(EComponentMobility::Movable);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->bAffectDistanceFieldLighting = true;
	C->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Static;
	C->SetCullDistances(0, FMath::RoundToInt(9000.0 * M));
	C->SetupAttachment(RootComponent);
	C->RegisterComponent();
	C->AddInstances(Xf, false, true);
	Pool.Add(C);
	UE_LOG(LogDragon, Display, TEXT("[Scatter] sea stacks: %d pieces round the feet of %d stacks"), Xf.Num(), NStacks);
}

void ADragonScatter::BuildDressings()
{
	// (FIX_Pass2) Two places the bake left as bare heightfield, dressed with the scatter's own scans (visual only: no
	// collision, so the flight model, the hunt and the golden see the ground they always did; -NoDressings leaves them out):
	//  - Mór's knoll on Varðfell under the beacon cairn: a smooth 30-40 degree pyramid of 5.5 m texels, lit orange by the
	//    fire. Weathered outcrops break its faces (boulder and moss-rock scans sunk half into the slope), turf and heather
	//    clumps in the hollows between them, and a line of flat stones - Mór's path - up to the cairn from where she kneels.
	//  - Hagey's landing (Ch V's lure): the strand ends at the sea in a hard flat shelf, a step of the heightfield. Shore
	//    boulders and shingle stones along the step break its edge, and dune grass grows on the shelf's top behind them.
	if (FParse::Param(FCommandLine::Get(), TEXT("NoDressings")) || !WorldSub) return;
	TArray<UStaticMesh*> Rocks, Shore, Stones, Turf, Grass;
	for (int32 i = 0; i < ScatterLayers.Num() && i < LayerMeshes.Num(); ++i)
		for (UStaticMesh* Mh : LayerMeshes[i])
		{
			if (!Mh) continue;
			const FString Nm = Mh->GetName();
			switch (ScatterLayers[i].Kind)
			{
			case EDragonScatterKind::Rock: (Nm.Contains(TEXT("coast")) ? Shore : Rocks).AddUnique(Mh); break;
			case EDragonScatterKind::Stone: Stones.AddUnique(Mh); break;
			case EDragonScatterKind::Shrub: Turf.AddUnique(Mh); break;
			case EDragonScatterKind::Ground: (Nm.Contains(TEXT("grass")) ? Grass : Turf).AddUnique(Mh); break;
			default: break;
			}
		}
	if (Shore.Num() == 0) Shore = Rocks;
	if (Rocks.Num() == 0 || Stones.Num() == 0) return;
	TMap<UStaticMesh*, TArray<FTransform>> Xf;
	// a piece of Mesh about SizeM across at (X, Y), sunk Sink of its height into the ground, tilted with the slope by Align
	auto Put = [&](UStaticMesh* Mesh, double X, double Y, float SizeM, float Sink, float Align, float YawDeg)
	{
		if (!Mesh) return;
		const FBox B = Mesh->GetBoundingBox();
		const double Span = FMath::Max(1.0, FMath::Max(B.GetSize().X, B.GetSize().Y) / M);
		const float S = (float)(SizeM / Span);
		const double Ht = B.GetSize().Z / M * S;
		const FVector N = GroundNormal(X, Y);
		const FQuat Tilt = FQuat::FindBetweenNormals(FVector::UpVector, FMath::Lerp(FVector::UpVector, N, (double)Align).GetSafeNormal());
		const FQuat Q = Tilt * FQuat(FVector::UpVector, FMath::DegreesToRadians(YawDeg));
		const double Z = GroundM(X, Y) - B.Min.Z / M * S - Sink * Ht;
		Xf.FindOrAdd(Mesh).Emplace(Q, FVector(X * M, Y * M, Z * M), FVector(S));
	};
	int32 NKnoll = 0, NShelf = 0;
	// --- Mór's knoll (Places.json cairn_vardfell; she kneels ~17 m south-west of it) -----------------------------------
	{
		const FVector2D C(-34.4, -3446.9), Mor(-47.0, -3458.0);
		FTileRand R(0x4D6F72u);
		// outcrops on the faces, never on the cairn's own footing or across her path
		for (int32 k = 0; k < 400 && NKnoll < 34; ++k)
		{
			const double A = 2.0 * PI * R.Next(), Rr = 5.5 + 26.0 * FMath::Sqrt(R.Next());
			const double X = C.X + FMath::Cos(A) * Rr, Y = C.Y + FMath::Sin(A) * Rr;
			const FVector2D P(X, Y);
			const FVector2D Pa = Mor + (C - Mor).GetSafeNormal() * FMath::Clamp(FVector2D::DotProduct(P - Mor, (C - Mor).GetSafeNormal()), -30.0, (C - Mor).Size());
			if (FVector2D::Distance(P, Pa) < 2.2 || FVector2D::Distance(P, Mor) < 4.5) continue;
			const float Slope = 1.f - (float)GroundNormal(X, Y).Z;
			if (Slope < 0.06f) continue;   // the faces, not the summit's flat
			Put(Rocks[k % Rocks.Num()], X, Y, 1.4f + 3.0f * R.Next(), 0.4f + 0.15f * R.Next(), 0.55f, 360.f * R.Next());
			++NKnoll;
		}
		// her path: flat stones from below where she kneels up to the cairn's foot, a pace apart, a little off true
		const FVector2D Dir = (C - Mor).GetSafeNormal(), Side(-Dir.Y, Dir.X);
		for (double D = -22.0; D <= (C - Mor).Size() - 3.2; D += 1.25 + 0.4 * R.Next())
		{
			const FVector2D P = Mor + Dir * D + Side * ((R.Next() - 0.5) * 1.1);
			Put(Stones[(int32)(R.Next() * Stones.Num()) % Stones.Num()], P.X, P.Y, 0.55f + 0.35f * R.Next(), 0.55f, 0.9f, 360.f * R.Next());
			++NKnoll;
		}
		// turf and heather in the hollows round the outcrops (none on the path)
		const TArray<UStaticMesh*>& Clumps = Turf.Num() ? Turf : Grass;
		for (int32 k = 0; k < 280 && Clumps.Num(); ++k)
		{
			const double A = 2.0 * PI * R.Next(), Rr = 3.5 + 30.0 * FMath::Sqrt(R.Next());
			const double X = C.X + FMath::Cos(A) * Rr, Y = C.Y + FMath::Sin(A) * Rr;
			const FVector2D P(X, Y);
			const double Along = FVector2D::DotProduct(P - Mor, Dir);
			if (Along > -24.0 && Along < (C - Mor).Size() && FMath::Abs(FVector2D::DotProduct(P - Mor, Side)) < 0.9) continue;
			Put(Clumps[k % Clumps.Num()], X, Y, 1.1f + 1.6f * R.Next(), 0.1f, 0.8f, 360.f * R.Next());
			++NKnoll;
		}
		if (Grass.Num())
			for (int32 k = 0; k < 200; ++k)
			{
				const double A = 2.0 * PI * R.Next(), Rr = 3.5 + 32.0 * FMath::Sqrt(R.Next());
				Put(Grass[k % Grass.Num()], C.X + FMath::Cos(A) * Rr, C.Y + FMath::Sin(A) * Rr, 0.7f + 0.6f * R.Next(), 0.05f, 0.9f, 360.f * R.Next());
				++NKnoll;
			}
	}
	// --- Hagey's landing (Data/Sites/hagey_lure.json: the pup at (-2602, 11092), the ring round it) -------------------
	{
		const FVector2D Pup(-2601.6, 11092.2), Ring(-2597.3, 11113.7);
		FTileRand R(0x486167u);
		const double Step = 3.0;
		for (double X = Pup.X - 130.0; X <= Pup.X + 130.0; X += Step)
			for (double Y = Pup.Y - 130.0; Y <= Pup.Y + 130.0; Y += Step)
			{
				const FVector2D P(X + (R.Next() - 0.5) * Step, Y + (R.Next() - 0.5) * Step);
				if (FVector2D::Distance(P, Pup) < 9.0) continue;   // the pup and its stake stay as the lure has them
				// inside the lure's ring (where he may land or plunge) only shingle: boulders without collision would stand in his way
				const bool bInRing = FVector2D::Distance(P, Ring) < 40.0;
				const float H = GroundM(P.X, P.Y);
				if (H < 0.15f || H > 3.0f) continue;
				// the step: dry shelf here, water within 7 m
				float Low = H;
				for (int32 k = 0; k < 8; ++k) Low = FMath::Min(Low, GroundM(P.X + FMath::Cos(k * PI / 4.0) * 7.0, P.Y + FMath::Sin(k * PI / 4.0) * 7.0));
				if (Low < -0.2f && H - Low > 0.6f)
				{
					if (!bInRing && R.Next() < 0.55f) { Put(Shore[(int32)(R.Next() * Shore.Num()) % Shore.Num()], P.X, P.Y, 1.2f + 2.3f * R.Next(), 0.42f, 0.3f, 360.f * R.Next()); ++NShelf; }
					if (bInRing && R.Next() < 0.85f)
					{
						// a bank of shingle and small shore stones along the step (knee-high to him at most)
						UStaticMesh* Mh = R.Next() < 0.3f ? Shore[(int32)(R.Next() * Shore.Num()) % Shore.Num()] : Stones[(int32)(R.Next() * Stones.Num()) % Stones.Num()];
						Put(Mh, P.X, P.Y, 0.9f + 0.8f * R.Next(), 0.4f, 0.6f, 360.f * R.Next());
						++NShelf;
					}
					if (R.Next() < 0.7f) { Put(Stones[(int32)(R.Next() * Stones.Num()) % Stones.Num()], P.X + (R.Next() - 0.5) * 3.0, P.Y + (R.Next() - 0.5) * 3.0, 0.4f + 0.5f * R.Next(), 0.4f, 0.8f, 360.f * R.Next()); ++NShelf; }
				}
				// dune grass on the shelf's top a few metres in from its edge
				else if (Grass.Num() && Low > -0.2f && H > 0.7f && H < 2.6f && R.Next() < 0.16f)
				{
					float Near = H;
					for (int32 k = 0; k < 8; ++k) Near = FMath::Min(Near, GroundM(P.X + FMath::Cos(k * PI / 4.0) * 12.0, P.Y + FMath::Sin(k * PI / 4.0) * 12.0));
					if (Near < -0.2f) { Put(Grass[(int32)(R.Next() * Grass.Num()) % Grass.Num()], P.X, P.Y, 0.9f + 0.8f * R.Next(), 0.05f, 0.7f, 360.f * R.Next()); ++NShelf; }
				}
			}
	}
	int32 NComp = 0;
	for (TPair<UStaticMesh*, TArray<FTransform>>& Kv : Xf)
	{
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this, NAME_None, RF_Transient);
		C->SetStaticMesh(Kv.Key);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Static;
		const bool bSmall = Turf.Contains(Kv.Key) || Grass.Contains(Kv.Key) || Stones.Contains(Kv.Key);
		C->SetCastShadow(true);
		C->SetCullDistances(0, FMath::RoundToInt((bSmall ? 700.0 : 4000.0) * M));
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		C->AddInstances(Kv.Value, false, true);
		Pool.Add(C);
		++NComp;
	}
	UE_LOG(LogDragon, Display, TEXT("[Scatter] dressings: Mór's knoll %d pieces, Hagey's landing %d pieces (%d meshes)"), NKnoll, NShelf, NComp);
}

float ADragonScatter::ForestAt(double X, double Y)
{
	if (MaskRes == 0) LoadMasks();   // once: decoding the PNGs costs ~100 ms
	return SampleMask(X / 100.0, Y / 100.0).X * ClearingFactor(X / 100.0, Y / 100.0);
}

namespace
{
	/** The hunt's camp clearings (x, y, inner, outer; metres). Game-thread only, like tile building. */
	TArray<FVector4f> GClearings;
	TArray<bool> GClearingFelled;      // (FIX_Terrain F10) parallel to GClearings: a hunt camp's felled ring
	/** (M6a) Lundr's lanes (segment A, B; half width) and bracken patches (x, y, r), metres. */
	struct FScatterLane { FVector2D A, B; float HalfW; };
	TArray<FScatterLane> GLanes;
	/** (M6a) forced woods: centre x, y, radius, density (metres; 0..1). */
	TArray<FVector4f> GWoods;
	TArray<FVector3f> GWoodOpen;   // parallel: a disc kept open (x, y, r)
	TArray<FVector3f> GBracken;
	FBox2D GBrackenBox(ForceInit);
	/** (M3 round 2) Buildings' boulder-free rings on a 100 m hash: (x, y, r) metres. */
	TMap<FIntPoint, TArray<FVector3f>> GRockClears;
	constexpr double RockClearCell = 100.0;
}

void ADragonScatter::AddRockClear(const FVector2D& CentreM, float RadiusM)
{
	const int32 X0 = FMath::FloorToInt32((CentreM.X - RadiusM) / RockClearCell), X1 = FMath::FloorToInt32((CentreM.X + RadiusM) / RockClearCell);
	const int32 Y0 = FMath::FloorToInt32((CentreM.Y - RadiusM) / RockClearCell), Y1 = FMath::FloorToInt32((CentreM.Y + RadiusM) / RockClearCell);
	for (int32 i = X0; i <= X1; ++i)
		for (int32 j = Y0; j <= Y1; ++j)
			GRockClears.FindOrAdd(FIntPoint(i, j)).Add(FVector3f((float)CentreM.X, (float)CentreM.Y, RadiusM));
}

bool ADragonScatter::InRockClear(double XM, double YM)
{
	const TArray<FVector3f>* Cell = GRockClears.Find(FIntPoint(FMath::FloorToInt32(XM / RockClearCell), FMath::FloorToInt32(YM / RockClearCell)));
	if (!Cell) return false;
	for (const FVector3f& C : *Cell)
		if (FMath::Square(XM - C.X) + FMath::Square(YM - C.Y) < FMath::Square((double)C.Z)) return true;
	return false;
}

void ADragonScatter::AddClearing(const FVector2D& CentreM, float InnerM, float OuterM, bool bFelledRing)
{
	GClearings.Add(FVector4f((float)CentreM.X, (float)CentreM.Y, InnerM, FMath::Max(OuterM, InnerM + 1.f)));
	GClearingFelled.Add(bFelledRing);
}

void ADragonScatter::AddLane(const TArray<FVector2D>& PtsM, float HalfW)
{
	for (int32 i = 0; i + 1 < PtsM.Num(); ++i)
	{
		GLanes.Add({ PtsM[i], PtsM[i + 1], HalfW });
		GBrackenBox += PtsM[i] - FVector2D(HalfW * 2.f); GBrackenBox += PtsM[i] + FVector2D(HalfW * 2.f);
		GBrackenBox += PtsM[i + 1] - FVector2D(HalfW * 2.f); GBrackenBox += PtsM[i + 1] + FVector2D(HalfW * 2.f);
	}
}

void ADragonScatter::AddBracken(const FVector2D& CentreM, float RadiusM)
{
	GBracken.Add(FVector3f((float)CentreM.X, (float)CentreM.Y, RadiusM));
	GBrackenBox += CentreM - FVector2D(RadiusM); GBrackenBox += CentreM + FVector2D(RadiusM);
}

float ADragonScatter::LaneFactor(double XM, double YM)
{
	float F = 1.f;
	const FVector2D P(XM, YM);
	for (const FScatterLane& L : GLanes)
	{
		const FVector2D AB = L.B - L.A;
		const double T = FMath::Clamp(FVector2D::DotProduct(P - L.A, AB) / FMath::Max(AB.SizeSquared(), 1e-6), 0.0, 1.0);
		F = FMath::Min(F, Smooth((float)FVector2D::Distance(L.A + AB * T, P), L.HalfW, L.HalfW * 1.6f));
	}
	return F;
}

float ADragonScatter::BrackenFactor(double XM, double YM)
{
	if (!GBrackenBox.bIsValid || !GBrackenBox.IsInside(FVector2D(XM, YM))) return 0.f;
	float B = 0.f;
	const FVector2D P(XM, YM);
	for (const FVector3f& C : GBracken)
	{
		const float D = (float)FVector2D::Distance(FVector2D(C.X, C.Y), P);
		if (D < C.Z) B = FMath::Max(B, FMath::Clamp(1.3f * (1.f - D / C.Z), 0.f, 1.f));
	}
	for (const FScatterLane& L : GLanes)
	{
		const FVector2D AB = L.B - L.A;
		const double T = FMath::Clamp(FVector2D::DotProduct(P - L.A, AB) / FMath::Max(AB.SizeSquared(), 1e-6), 0.0, 1.0);
		const float D = (float)FVector2D::Distance(L.A + AB * T, P);
		// knee-high along both edges of the cut, the trodden middle bare
		B = FMath::Max(B, Smooth(D, L.HalfW * 0.5f, L.HalfW * 0.75f) * (1.f - Smooth(D, L.HalfW * 1.5f, L.HalfW * 2.0f)));
	}
	return B;
}

void ADragonScatter::AddForcedWood(const FVector2D& CentreM, float RadiusM, float Density, const FVector2D& KeepOpenM, float KeepOpenR)
{
	GWoods.Add(FVector4f((float)CentreM.X, (float)CentreM.Y, RadiusM, FMath::Clamp(Density, 0.f, 1.f)));
	GWoodOpen.Add(FVector3f((float)KeepOpenM.X, (float)KeepOpenM.Y, KeepOpenR));
}

float ADragonScatter::ForcedWoodFactor(double XM, double YM)
{
	float F = 0.f;
	for (int32 i = 0; i < GWoods.Num(); ++i)
	{
		const FVector4f& W = GWoods[i];
		const float D = (float)FMath::Sqrt(FMath::Square(XM - W.X) + FMath::Square(YM - W.Y));
		float K = W.W * (1.f - Smooth(D, W.Z * 0.8f, W.Z));
		// the camp's surroundings stay open moor (its 110 m clearing, and a ring more for the camp's sightlines)
		const FVector3f& O = GWoodOpen[i];
		if (O.Z > 0.f) K *= Smooth((float)FMath::Sqrt(FMath::Square(XM - O.X) + FMath::Square(YM - O.Y)), O.Z, O.Z * 1.25f);
		F = FMath::Max(F, K);
	}
	return F;
}

void ADragonScatter::ClearClearings()
{
	GWoods.Reset();
	GWoodOpen.Reset();
	GLanes.Reset();
	GBracken.Reset();
	GBrackenBox = FBox2D(ForceInit);
	GClearings.Reset();
	GClearingFelled.Reset();
	GRockClears.Reset();
}

float ADragonScatter::ClearingFactor(double XM, double YM)
{
	float F = 1.f;
	for (const FVector4f& C : GClearings)
	{
		const float D = (float)FMath::Sqrt(FMath::Square(XM - C.X) + FMath::Square(YM - C.Y));
		F = FMath::Min(F, Smooth(D, C.Z, C.W));
	}
	return F;
}

float ADragonScatter::UndergrowthFactor(double XM, double YM)
{
	float F = 1.f;
	for (int32 i = 0; i < GClearings.Num(); ++i)
	{
		const FVector4f& C = GClearings[i];
		const float D = (float)FMath::Sqrt(FMath::Square(XM - C.X) + FMath::Square(YM - C.Y));
		F = FMath::Min(F, GClearingFelled[i] ? Smooth(D, C.Z * 0.45f, C.Z * 0.65f) : Smooth(D, C.Z, C.W));
	}
	return F;
}

float ADragonScatter::CampCoreFactor(double XM, double YM)
{
	float F = 1.f;
	for (int32 i = 0; i < GClearings.Num(); ++i)
		if (GClearingFelled[i])
		{
			const FVector4f& C = GClearings[i];
			F = FMath::Min(F, Smooth((float)FMath::Sqrt(FMath::Square(XM - C.X) + FMath::Square(YM - C.Y)), C.Z * 0.45f, C.Z * 0.65f));
		}
	return F;
}

float ADragonScatter::FelledRingFactor(double XM, double YM)
{
	// per felled clearing: cleared of trees (1 - its own clearing ramp) AND out of its trodden core
	float F = 0.f;
	for (int32 i = 0; i < GClearings.Num(); ++i)
		if (GClearingFelled[i])
		{
			const FVector4f& C = GClearings[i];
			const float D = (float)FMath::Sqrt(FMath::Square(XM - C.X) + FMath::Square(YM - C.Y));
			F = FMath::Max(F, (1.f - Smooth(D, C.Z, C.W)) * Smooth(D, C.Z * 0.45f, C.Z * 0.65f));
		}
	return F;
}

bool ADragonScatter::LoadMasks()
{
	const FString Dir = UDragonWorldSubsystem::DataDir();
	TArray<FString> Found;
	IFileManager::Get().FindFiles(Found, *(Dir / TEXT("Masks_*.png")), true, false);
	if (Found.Num() == 0) { UE_LOG(LogDragon, Warning, TEXT("Scatter: no Masks_*.png in %s"), *Dir); return false; }
	const FString Res = Found[0].Mid(6, Found[0].Len() - 10); // Masks_<res>.png

	IImageWrapperModule& IW = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
	auto Load = [&](const FString& File, TArray<uint8>& Out, ERGBFormat Fmt, int32 Channels) -> int32
	{
		TArray<uint8> Bytes;
		if (!FFileHelper::LoadFileToArray(Bytes, *(Dir / File))) return 0;
		TSharedPtr<IImageWrapper> W = IW.CreateImageWrapper(EImageFormat::PNG);
		if (!W || !W->SetCompressed(Bytes.GetData(), Bytes.Num())) return 0;
		TArray<uint8> Raw;
		if (!W->GetRaw(ERGBFormat::RGBA, 8, Raw)) return 0;
		const int32 N = W->GetWidth();
		if (Channels == 4) Out = MoveTemp(Raw);
		else
		{
			Out.SetNumUninitialized(N * N * 3);
			for (int32 i = 0; i < N * N; ++i) { Out[i * 3] = Raw[i * 4]; Out[i * 3 + 1] = Raw[i * 4 + 1]; Out[i * 3 + 2] = Raw[i * 4 + 2]; }
		}
		return N;
	};
	MaskRes = Load(Found[0], Mask, ERGBFormat::RGBA, 4);
	const int32 R2 = Load(FString::Printf(TEXT("Masks2_%s.png"), *Res), Mask2, ERGBFormat::RGBA, 3);
	if (R2 != MaskRes) Mask2.Reset();
	const int32 R3 = Load(FString::Printf(TEXT("Masks3_%s.png"), *Res), Mask3, ERGBFormat::RGBA, 3);   // biomes (optional)
	if (R3 != MaskRes) Mask3.Reset();
	UE_LOG(LogDragon, Log, TEXT("Scatter: masks %d px"), MaskRes);
	return MaskRes > 0;
}

FVector4f ADragonScatter::SampleMask(double XM, double YM) const
{
	if (MaskRes == 0) return FVector4f(0.5f, 0.5f, 0.f, 0.f);
	const double U = (XM / WorldSizeM + 0.5) * MaskRes - 0.5;
	const double V = (YM / WorldSizeM + 0.5) * MaskRes - 0.5;
	const int32 X0 = FMath::Clamp((int32)FMath::FloorToDouble(U), 0, MaskRes - 2);
	const int32 Y0 = FMath::Clamp((int32)FMath::FloorToDouble(V), 0, MaskRes - 2);
	const float TX = FMath::Clamp((float)(U - X0), 0.f, 1.f), TY = FMath::Clamp((float)(V - Y0), 0.f, 1.f);
	FVector4f Out;
	for (int32 C = 0; C < 4; ++C)
	{
		auto P = [&](int32 X, int32 Y) { return Mask[(Y * MaskRes + X) * 4 + C] / 255.f; };
		Out[C] = FMath::Lerp(FMath::Lerp(P(X0, Y0), P(X0 + 1, Y0), TX), FMath::Lerp(P(X0, Y0 + 1), P(X0 + 1, Y0 + 1), TX), TY);
	}
	return Out;
}

FVector ADragonScatter::SampleMask2(double XM, double YM) const
{
	if (Mask2.Num() == 0) return FVector::ZeroVector;
	const int32 X = FMath::Clamp((int32)((XM / WorldSizeM + 0.5) * MaskRes), 0, MaskRes - 1);
	const int32 Y = FMath::Clamp((int32)((YM / WorldSizeM + 0.5) * MaskRes), 0, MaskRes - 1);
	const int32 I = (Y * MaskRes + X) * 3;
	return FVector(Mask2[I] / 255.f, Mask2[I + 1] / 255.f, Mask2[I + 2] / 255.f);
}

FVector ADragonScatter::SampleMask3(double XM, double YM) const
{
	if (Mask3.Num() == 0) return FVector::ZeroVector;
	const int32 X = FMath::Clamp((int32)((XM / WorldSizeM + 0.5) * MaskRes), 0, MaskRes - 1);
	const int32 Y = FMath::Clamp((int32)((YM / WorldSizeM + 0.5) * MaskRes), 0, MaskRes - 1);
	const int32 I = (Y * MaskRes + X) * 3;
	return FVector(Mask3[I] / 255.f, Mask3[I + 1] / 255.f, Mask3[I + 2] / 255.f);
}

float ADragonScatter::GroundM(double XM, double YM) const
{
	if (const UGameInstance* GI = GetGameInstance())
	{
		if (const UDragonWorldSubsystem* WS = GI->GetSubsystem<UDragonWorldSubsystem>())
		{
			return WS->HeightAt(XM * M, YM * M) / M;
		}
	}
	return 0.f;
}

FVector ADragonScatter::GroundNormal(double XM, double YM) const
{
	const double E = 3.0;
	const float L = GroundM(XM - E, YM), R = GroundM(XM + E, YM), D = GroundM(XM, YM - E), U = GroundM(XM, YM + E);
	return FVector(L - R, D - U, 2.0 * E).GetSafeNormal();
}

bool ADragonScatter::Accept(const FDragonScatterLayer& L, double XM, double YM, float H, float Rand, float& OutScale) const
{
	const FVector4f Mk = SampleMask(XM, YM);
	const FVector Bio = SampleMask3(XM, YM);                  // woodland, volcanic, moorland
	const float Volc = (float)Bio.Y, Moor = (float)Bio.Z;
	// Woodland isles grow conifer forest wherever the ground allows; lava and bog don't.
	float Forest = FMath::Max(Mk.X, (float)Bio.X * 0.8f) * (1.f - Volc) * (1.f - 0.95f * Moor);
	// (M6a) Lundr's forced wood: the mask's forest stands there even on the moor (the bake's moorland had erased it; the
	// hunt's perception always counted it), at the site's density, in the ordinary tree layer (a layer of its own cost the
	// hunt camp's bench 4 ms in HISM components alone).
	if (GWoods.Num() && (L.Kind == EDragonScatterKind::Tree || L.Kind == EDragonScatterKind::Sapling || L.Kind == EDragonScatterKind::DeadWood))
		Forest = FMath::Max(Forest, Mk.X * ForcedWoodFactor(XM, YM));
	const float Veg = Mk.Y, Ice = Mk.Z, Water = Mk.W;
	const FVector M2 = SampleMask2(XM, YM);
	const float Slope = M2.X, Pad = M2.Z;
	if (L.Kind == EDragonScatterKind::Iceberg)
	{
		// Afloat in open water a few hundred metres to a few km off the arctic coasts.
		if (!WorldSub || H > -14.f || H < -160.f) return false;
		const float Cold = WorldSub->ColdAt(XM * M, YM * M);
		OutScale = 1.f;
		return Rand < Smooth(Cold, 0.45f, 0.9f) * Smooth(-H, 14.f, 40.f);
	}
	if (Water > 0.5f || Ice > 0.4f) return false;
	// M2: the hunt's camp clearings keep trees and saplings out. With no clearings the factors are 1 and
	// Rand > 1 never happens: unchanged. (FIX_Terrain F10) a hunt clearing is felled ground, not a bald disc:
	// no trees in any of it (the hunt's sightlines), but shrubs and logs only out of the trodden core, and the
	// ground cover thins in the core. Settlement clearings keep the old behaviour (Undergrowth = Clearing there).
	if ((L.Kind == EDragonScatterKind::Tree || L.Kind == EDragonScatterKind::Sapling) && Rand > ClearingFactor(XM, YM) * (GLanes.Num() ? LaneFactor(XM, YM) : 1.f)) return false;
	if (L.Kind == EDragonScatterKind::DeadWood && GLanes.Num() && LaneFactor(XM, YM) < 0.5f) return false;
	if (L.Kind == EDragonScatterKind::Bracken)
	{
		if (H < 1.f || (WorldSub && WorldSub->IsInLake(XM * M, YM * M, H * M))) return false;
		OutScale = 1.f;
		return Rand < BrackenFactor(XM, YM);
	}
	if ((L.Kind == EDragonScatterKind::DeadWood || L.Kind == EDragonScatterKind::Shrub) && Rand > UndergrowthFactor(XM, YM)) return false;
	if ((L.Kind == EDragonScatterKind::Ground || L.Kind == EDragonScatterKind::Stone) && Rand > FMath::Lerp(0.35f, 1.f, CampCoreFactor(XM, YM))) return false;
	if (L.Kind == EDragonScatterKind::Rock && InRockClear(XM, YM)) return false;
	// Lakes (from the final terrain; the baked water mask predates some of them): no trees, rocks or shrubs standing in the water.
	if (WorldSub && WorldSub->IsInLake(XM * M, YM * M, H * M)) return false;
	// Climate: the snow line falls toward the north (UDragonWorldSubsystem::SnowLineAt); the tree
	// line sits well below it, and nothing grows on lying snow.
	const float SnowM = WorldSub ? (float)(WorldSub->SnowLineAt(XM * M, YM * M) / M) : 480.f;
	const float Cold = WorldSub ? WorldSub->ColdAt(XM * M, YM * M) : 0.f;
	const float TreeLine = FMath::Min(330.f, SnowM * 0.62f);
	const float Snowy = Smooth(H, SnowM - 30.f, SnowM + 40.f);
	OutScale = 1.f;
	float P = 0.f;
	float Field = 0.f;   // boulder-field strength (rocks)
	switch (L.Kind)
	{
	case EDragonScatterKind::Tree:
		if (H < 3.f) return false;
		P = FMath::Pow(Forest, 1.1f);
		{
			// Beyond the woodland isles: groves of pine in the sheltered hollows and gullies, and
			// lone trees on the lower slopes, as in the films' islands.
			const double E = 18.0;
			const float Lap = (GroundM(XM + E, YM) + GroundM(XM - E, YM) + GroundM(XM, YM + E) + GroundM(XM, YM - E) - 4.f * H) / (float)(E * E);
			const float Grove = Smooth(ClumpOrganic(XM, YM, 140.0, 5), 0.64f, 0.74f);   // tight stands with clear edges
			// (lone trees are rare: a tree on open turf is a landmark, not a sprinkle)
			P = FMath::Max(P, Veg * (1.f - Volc) * (1.f - 0.97f * Moor) * (0.004f + 0.75f * Grove * (0.35f + Smooth(Lap, 0.0f, 0.01f))));
		}
		P *= (1.f - Smooth(Slope, 0.46f, 0.88f)) * (1.f - Pad);
		// Salt wind keeps the woods off the shore; they thin out and shrink toward the tree line.
		P *= Smooth(H, 4.f, 16.f) * (1.f - Smooth(H, TreeLine * 0.75f, TreeLine)) * (1.f - Cold) * (1.f - Cold);
		OutScale = FMath::Lerp(0.6f, 1.f, Smooth(Forest, 0.1f, 0.6f)) * (1.f - 0.4f * Smooth(H, TreeLine * 0.5f, TreeLine));
		break;
	case EDragonScatterKind::Sapling:
		if (H < 4.f) return false;
		P = (Forest * (1.f - Forest) * 3.f + Veg * (1.f - Forest) * 0.02f) * (1.f - Smooth(Slope, 0.5f, 0.85f)) * (1.f - Pad) * (1.f - 0.8f * Moor);
		P *= (1.f - Smooth(H, TreeLine * 0.85f, TreeLine * 1.1f)) * (1.f - Cold);
		break;
	case EDragonScatterKind::DeadWood:
		if (H < 3.f) return false;
		P = Forest * 0.5f * (1.f - Smooth(Slope, 0.5f, 0.85f)) * (1.f - Smooth(H, TreeLine * 0.8f, TreeLine)) * (1.f - Cold);
		// (FIX_Terrain F10) the felled ring: stumps of what was cut and logs not yet hauled, where a wood would
		// stand - between the trodden core and the standing trees. Hunt clearings only (0 in settlement rings).
		P = FMath::Max(P, 0.6f * Forest * FelledRingFactor(XM, YM));
		break;
	case EDragonScatterKind::Rock:
		if (H < -1.f) return false;
		// Boulders where rock really lies: scree under steep ground, and the foreshore of rocky
		// coasts. Not scattered over the turf.
		P = Smooth(Slope, 0.35f, 0.7f) * 0.6f * (1.f - Smooth(Slope, 0.85f, 1.f) * 0.5f)
			+ (H < 5.f ? 0.5f * Smooth(Slope, 0.08f, 0.25f) : 0.f)
			+ (Veg < 0.25f && H > 2.f ? 0.1f * Smooth(Slope, 0.2f, 0.4f) : 0.f)
			+ Snowy * 0.05f;
		// Bedrock breaking through the turf on knolls and ridge crests (convex ground).
		if (H > 8.f && Slope < 0.75f)
		{
			const double E = 14.0;
			const float Lap = (GroundM(XM + E, YM) + GroundM(XM - E, YM) + GroundM(XM, YM + E) + GroundM(XM, YM - E) - 4.f * H) / (float)(E * E);
			P += 0.35f * Smooth(-Lap, 0.004f, 0.02f);
		}
		P += Volc * 0.3f * Smooth(H, 2.f, 10.f);                     // lava boulders on the young isles
		// Glacial erratics and frost-heaved boulders lie all over the turf, thick in some fields
		// and few in others.
		if (H > 3.f && Slope < 0.7f)
		{
			Field = Smooth(Clump(XM, YM, 90.0, 17), 0.45f, 0.85f);
			P += (0.06f + 0.4f * Field) * (1.f - Snowy * 0.5f);
		}
		P *= 1.f - Forest * 0.6f;
		// (M3 round 1: boulders stuck to cliff faces like litter) none on ground steeper than ~50 degrees;
		// the cliff pieces own the sheer faces
		P *= 1.f - Smooth(Slope, 0.56f, 0.66f);
		// boulder fields hold the big ones: erratics the size of a cottage among the small
		OutScale = (1.f + 0.4f * Smooth(Slope, 0.5f, 0.9f)) * (1.f + 1.6f * Field * FMath::Square(FMath::Frac(Rand * 7.31f)) + 0.6f * Field);
		break;
	case EDragonScatterKind::Cliff:
		if (H < -2.f) return false;
		// Rock faces only on the sheer ground: sea cliffs and crags.
		P = Smooth(Slope, 0.72f, 0.95f);
		OutScale = 1.f + 0.5f * Smooth(Slope, 0.75f, 0.98f);   // the sheerest faces get the biggest pieces
		break;
	case EDragonScatterKind::Crag:
		// (FIX_WorldRealism) only a sheer face can hold one (PlaceCrag checks the face itself); not in the ice. The
		// sea cliffs' foot only - the wave-cut base, where blocks stand proud and fall - not the fells' faces: set
		// all over a high face (behind Varðvík) the scans read as boulders glued to the hill.
		if (H < -2.f || H > 34.f || Snowy > 0.6f || InRockClear(XM, YM)) return false;
		for (const FVector3f& C : CragClears) if (FMath::Square(XM - C.X) + FMath::Square(YM - C.Y) < FMath::Square((double)C.Z)) return false;
		P = Smooth(Slope, 0.55f, 0.8f);
		break;
	case EDragonScatterKind::Stone:
		if (H < 1.f) return false;
		P = (0.12f + 0.6f * Smooth(ClumpOrganic(XM, YM, 40.0, 19), 0.4f, 0.85f) + 0.4f * Smooth(Slope, 0.25f, 0.6f)) * (1.f - Smooth(Slope, 0.8f, 0.95f)) * (1.f - Pad * 0.5f);
		break;
	case EDragonScatterKind::Shrub:
		if (H < 2.f) return false;
		// Clumped: dense in patches, open turf between. Heather on the moors, few in the cold.
		P = Veg * (0.08f + 0.6f * Smooth(ClumpOrganic(XM, YM, 60.0, 29), 0.45f, 0.82f)) * (1.f + 0.6f * Moor) * (1.f - Smooth(Slope, 0.55f, 0.8f))
			* (1.f - Pad) * (1.f - Snowy) * (1.f - 0.7f * Volc) * (1.f - 0.7f * Cold) * (1.f - 0.5f * Forest);
		break;
	case EDragonScatterKind::Ground:
		if (H < 1.5f) return false;
		P = Veg * (1.f - Forest * 0.4f) * (1.f - Smooth(Slope, 0.5f, 0.8f)) * (1.f - Pad * 0.7f) * (1.f - Snowy) * (1.f - 0.92f * Volc);
		break;
	default:   // Iceberg and Bracken decided above
		return false;
	}
	return Rand < P;
}

float ADragonScatter::QualityScale() const
{
	static const float ByLevel[5] = { 0.25f, 0.45f, 0.65f, 0.85f, 1.f };
	const Scalability::FQualityLevels Q = Scalability::GetQualityLevels();
	return ByLevel[FMath::Clamp(Q.FoliageQuality, 0, 4)] * DistanceScale;
}

bool ADragonScatter::IsBanded(const FDragonScatterLayer& L)
{
	return L.Kind == EDragonScatterKind::Tree || L.Kind == EDragonScatterKind::Sapling;
}

void ADragonScatter::Reach(const FDragonScatterLayer& L, float AltBoost, float& OutNear, float& OutFar) const
{
	OutNear = L.RadiusM * QualityScale() * AltBoost;
	OutFar = OutNear;
	if (!IsBanded(L)) return;
	// The forest is seen from far off: past the full-density ring the trees go on, thinning by
	// half each time the distance doubles (and a little bigger, so a far hillside still reads as
	// wooded), out to a reach set by the graphics preset. Nanite keeps far trees cheap to draw;
	// what they cost is instances, which the thinning keeps in check.
	static const float FarByLevel[5] = { 2200.f, 3500.f, 6000.f, 9000.f, 16000.f };
	const int32 Q = FMath::Clamp(Scalability::GetQualityLevels().FoliageQuality, 0, 4);
	const float Far = FarByLevel[Q] * (L.Kind == EDragonScatterKind::Sapling ? 0.5f : 1.f) * DistanceScale * AltBoost;
	OutFar = FMath::Max(OutNear, Far);
}

int32 ADragonScatter::BandFor(const FDragonScatterLayer& L, double DistM, float Near) const
{
	if (!IsBanded(L) || DistM <= Near) return 0;
	return FMath::Clamp(FMath::CeilToInt(FMath::Log2(DistM / FMath::Max(Near, 1.f))), 1, 3);
}

bool ADragonScatter::TileMaybeLand(const FDragonScatterLayer& L, int32 TX, int32 TY) const
{
	// Most of the world is sea: a 5x5 look at the ground finds the empty tiles without testing
	// every candidate tree in them.
	for (int32 j = 0; j <= 4; ++j)
		for (int32 i = 0; i <= 4; ++i)
			if (GroundM((TX + i * 0.25) * L.TileM, (TY + j * 0.25) * L.TileM) > -2.f) return true;
	return false;
}

FVector ADragonScatter::ViewPointM() const
{
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		if (PC->PlayerCameraManager) return PC->PlayerCameraManager->GetCameraLocation() / M;
		if (const APawn* P = PC->GetPawn()) return P->GetActorLocation() / M;
	}
	return FVector::ZeroVector;
}

void ADragonScatter::TickHighGrass(float DeltaSeconds)
{
	// (FIX_Pass2) The landscape's grass (LGT_Meadow: 11 clumps a square metre, masked and wind-bent, out to 56 m at the
	// mini's preset) seen from a camera well above it is a texture on the ground, and the costliest thing in the frame:
	// at the kettle_night bench (45 m over Ketill's meadow) it was 25 ms of 55 for a picture identical without it. The
	// grass system's own cvar (grass.CullDistanceScale) flushes and rebuilds every component, so instead the components'
	// end-cull distances are pulled in by the camera's height over the ground, in bands with hysteresis (a band change
	// touches each grass component once; new ones as they appear): under 24 m, as built; then 48, 40 and above 36 m
	// 32 m. At 36 m up no ground is within 32 m. The near grass at the dragon's feet is never touched.
	static const bool bOff = FParse::Param(FCommandLine::Get(), TEXT("NoHighGrassCull"));
	if (bOff) return;
	HighGrassT -= DeltaSeconds;
	if (HighGrassT > 0.f) return;
	HighGrassT = 0.5f;
	const FVector Cam = ViewPointM();
	const float Agl = (float)Cam.Z - FMath::Max(0.f, GroundM(Cam.X, Cam.Y));
	static const float Up[3] = { 24.f, 30.f, 36.f };
	static const int32 EndCm[4] = { 0, 4800, 4000, 3200 };
	int32 Band = HighGrassBand;
	while (Band < 3 && Agl > Up[Band] + 1.5f) ++Band;
	while (Band > 0 && Agl < Up[Band - 1] - 1.5f) --Band;
	const bool bChanged = Band != HighGrassBand;
	HighGrassBand = Band;
	HighGrassSweepT -= 0.5f;
	if (!bChanged && (Band == 0 || HighGrassSweepT > 0.f)) return;   // in a high band, new components are caught every 2 s
	HighGrassSweepT = 2.f;
	int32 Touched = 0;
	for (TActorIterator<ALandscapeProxy> It(GetWorld()); It; ++It)
	{
		TInlineComponentArray<UHierarchicalInstancedStaticMeshComponent*> Comps(*It);
		for (UHierarchicalInstancedStaticMeshComponent* C : Comps)
		{
			if (!C || !C->IsRegistered()) continue;
			FIntPoint* Orig = HighGrassOrig.Find(C);
			if (!Orig) Orig = &HighGrassOrig.Add(C, FIntPoint(C->InstanceStartCullDistance, C->InstanceEndCullDistance));
			if (Orig->Y <= 0) continue;   // not distance-culled (no camera when it was built)
			const int32 WantEnd = Band == 0 ? Orig->Y : FMath::Min(Orig->Y, EndCm[Band]);
			const int32 WantStart = FMath::Min(Orig->X, (int32)(WantEnd * 0.7f));
			if (C->InstanceEndCullDistance == WantEnd && C->InstanceStartCullDistance == WantStart) continue;
			C->SetCullDistances(WantStart, WantEnd);
			++Touched;
		}
	}
	for (auto It = HighGrassOrig.CreateIterator(); It; ++It) if (!It.Key().IsValid()) It.RemoveCurrent();
	if (bChanged) UE_LOG(LogDragon, Log, TEXT("[Scatter] high grass band %d (camera %.0f m over the ground): %d grass components re-culled"), Band, Agl, Touched);
}

void ADragonScatter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	TickHighGrass(DeltaSeconds);
	if (ScatterLayers.Num() == 0 || LayerMeshes.Num() != ScatterLayers.Num()) return;

	const FVector View = ViewPointM();
	PlanTimer -= DeltaSeconds;
	if (PlanTimer <= 0.f || FVector::Dist2D(View, LastPlanM) > 64.0)
	{
		PlanTimer = 0.5f;
		LastPlanM = View;
		const float QS = QualityScale();
		// Altitude pushes the radius out a little: from 1 km up you see much further.
		const float AltBoost = 1.f + FMath::Clamp((float)View.Z / 2000.f, 0.f, 0.5f);
		CurAltBoost = AltBoost;
		(void)QS;

		// Drop far tiles.
		TArray<FTileKey> ToDrop;
		for (const TPair<FTileKey, FTile>& T : Tiles)
		{
			const FDragonScatterLayer& L = ScatterLayers[T.Key.Layer];
			float Near, Far; Reach(L, AltBoost, Near, Far);
			const FVector2D C((T.Key.X + 0.5) * L.TileM, (T.Key.Y + 0.5) * L.TileM);
			if (FVector2D::Distance(C, FVector2D(View)) > Far * 1.15f + L.TileM) ToDrop.Add(T.Key);
		}
		for (const FTileKey& K : ToDrop) DropTile(K);

		// Queue missing tiles, nearest first.
		Queue.Reset();
		for (int32 Li = 0; Li < ScatterLayers.Num(); ++Li)
		{
			const FDragonScatterLayer& L = ScatterLayers[Li];
			if (LayerMeshes[Li].Num() == 0) continue;
			float Near, R; Reach(L, AltBoost, Near, R);
			const int32 X0 = FMath::FloorToInt((View.X - R) / L.TileM), X1 = FMath::FloorToInt((View.X + R) / L.TileM);
			const int32 Y0 = FMath::FloorToInt((View.Y - R) / L.TileM), Y1 = FMath::FloorToInt((View.Y + R) / L.TileM);
			for (int32 Y = Y0; Y <= Y1; ++Y)
			{
				for (int32 X = X0; X <= X1; ++X)
				{
					const FVector2D C((X + 0.5) * L.TileM, (Y + 0.5) * L.TileM);
					if (FVector2D::Distance(C, FVector2D(View)) > R + L.TileM * 0.7f) continue;
					if (FMath::Abs(C.X) > WorldSizeM * 0.5 || FMath::Abs(C.Y) > WorldSizeM * 0.5) continue;
					const FTileKey K{ Li, X, Y };
					const FTile* Have = Tiles.Find(K);
					// missing, or built for a sparser band than it now needs (coming closer); a tile
					// left denser than needed as he flies away just stays until it is dropped
					if (!Have || Have->Band > BandFor(L, FVector2D::Distance(C, FVector2D(View)), Near)) Queue.Add(K);
				}
			}
		}
		Queue.Sort([&](const FTileKey& A, const FTileKey& B)
		{
			const FDragonScatterLayer& LA = ScatterLayers[A.Layer];
			const FDragonScatterLayer& LB = ScatterLayers[B.Layer];
			// nearest first, by each layer's own full-density radius: what is close fills in first
			const double DA = FVector2D::Distance(FVector2D((A.X + 0.5) * LA.TileM, (A.Y + 0.5) * LA.TileM), FVector2D(View)) / LA.RadiusM;
			const double DB = FVector2D::Distance(FVector2D((B.X + 0.5) * LB.TileM, (B.Y + 0.5) * LB.TileM), FVector2D(View)) / LB.RadiusM;
			return DA < DB;
		});
	}

	// Time-sliced generation.
	const double Start = FPlatformTime::Seconds();
	int32 Done = 0;
	// Each tile adds components the render thread must set up; a handful at once was a 20 ms
	// render-thread stall (visible stutter crossing into an island). Two a frame, unless a
	// loading screen or a photo has asked for a big budget.
	// On the Cinematic preset everything is loaded up front (it is for pictures: no bare
	// hillsides filling in), at the cost of a heavier first few seconds.
	const bool bAllAtOnce = Scalability::GetQualityLevels().FoliageQuality >= 4;
	const float Budget = bAllAtOnce ? FMath::Max(BudgetMs, 14.f) : BudgetMs;
	const int32 MaxTiles = Budget > 10.f ? 1000 : 2;
	int32 Built = 0;
	while (Done < Queue.Num() && Built < MaxTiles && (FPlatformTime::Seconds() - Start) * 1000.0 < Budget)
	{
		const FTileKey K = Queue[Done++];
		const FDragonScatterLayer& L = ScatterLayers[K.Layer];
		float Near, Far; Reach(L, CurAltBoost, Near, Far);
		const int32 Band = BandFor(L, FVector2D::Distance(FVector2D((K.X + 0.5) * L.TileM, (K.Y + 0.5) * L.TileM), FVector2D(View)), Near);
		const FTile* Have = Tiles.Find(K);
		if (Have && Have->Band <= Band) continue;
		// open sea: an empty tile, no work (and it doesn't count against the frame's tiles)
		if (!Have && L.Kind != EDragonScatterKind::Iceberg && !TileMaybeLand(L, K.X, K.Y)) { Tiles.Add(K).Band = 0; continue; }
		BuildTile(K.Layer, K.X, K.Y, Band);
		++Built;
	}
	if (Done > 0) Queue.RemoveAt(0, Done, EAllowShrinking::No);

	StatTimer -= DeltaSeconds;
	if (StatTimer <= 0.f)
	{
		StatTimer = 5.f;
		TArray<int32> Inst; Inst.SetNumZeroed(ScatterLayers.Num());
		TArray<int32> NT; NT.SetNumZeroed(ScatterLayers.Num());
		for (const TPair<FTileKey, FTile>& T : Tiles)
		{
			++NT[T.Key.Layer];
			for (const UInstancedStaticMeshComponent* C : T.Value.Components) if (C) Inst[T.Key.Layer] += C->GetInstanceCount();
		}
		FString Msg;
		for (int32 i = 0; i < ScatterLayers.Num(); ++i) Msg += FString::Printf(TEXT(" %s %d tiles/%d inst (%d meshes);"), *ScatterLayers[i].Name.ToString(), NT[i], Inst[i], LayerMeshes[i].Num());
		UE_LOG(LogDragon, Display, TEXT("Scatter: queue %d;%s"), Queue.Num(), *Msg);
	}
}

bool ADragonScatter::IsBusy() const
{
	return Queue.Num() > 0;
}

bool ADragonScatter::PlaceCrag(const FDragonScatterLayer& L, UStaticMesh* Mesh, double XM, double YM, float H, float S01, float Yaw01, FTransform& Out) const
{
	if (!Mesh) return false;
	// The face here (normal from the heightfield 3 m about): sheer ground only, ~55 degrees and up.
	const FVector N = GroundNormal(XM, YM);
	if (N.Z > 0.58) return false;
	const FVector2D Nh = FVector2D(N.X, N.Y).GetSafeNormal();
	if (Nh.IsNearlyZero()) return false;
	const FVector2D T(-Nh.Y, Nh.X);
	// The scans face local +Y (as the lairs' plinth rocks), stand on z = 0 and are a few metres deep.
	const FBox B = Mesh->GetBoundingBox();
	const double Scale = FMath::Lerp((double)L.ScaleRange.X, (double)L.ScaleRange.Y, (double)(S01 * S01)) * (B.GetSize().Z < 6.0 * M ? 2.4 : 1.0);
	const double W = B.GetSize().X / M * Scale, Ht = B.GetSize().Z / M * Scale;
	const double Front = B.Max.Y / M * Scale, Back = -B.Min.Y / M * Scale;
	if (Ht < 2.0 || Front + Back < 1.0) return false;
	// Centred on the sample height; its face stands 0.6-2.2 m proud of the ground here.
	const double Proud = 0.6 + 1.6 * FMath::Frac(S01 * 7.31 + Yaw01);
	const double ZBot = H - Ht * 0.5, ZTop = H + Ht * 0.5;
	const FVector2D O = FVector2D(XM, YM) - Nh * (Front - Proud);
	// The face goes on to either side (it does not end in a spur or over a cove)...
	for (const double Side : { -0.45, 0.45 })
	{
		const FVector2D Q = FVector2D(XM, YM) + T * (Side * W);
		const float Hq = GroundM(Q.X, Q.Y);
		if (FMath::Abs(Hq - H) > Ht * 0.55) return false;
		if (GroundNormal(Q.X, Q.Y).Z > 0.75) return false;
	}
	// ...the hill rises behind it, so its back and its top are buried, not standing free...
	const FVector2D Bk = O - Nh * Back;
	if (GroundM(Bk.X, Bk.Y) < ZTop - 1.5) return false;
	// ...a sea cliff: open water or the shore below it, out from the face...
	if (GroundM(XM + Nh.X * 30.0, YM + Nh.Y * 30.0) > 4.f) return false;
	// ...and its foot is buried or in the sea, not hanging over air.
	const FVector2D Fr = FVector2D(XM, YM) + Nh * (Proud + 0.5);
	const float HFr = GroundM(Fr.X, Fr.Y);
	if (ZBot > 0.3 && HFr < ZBot - 2.5) return false;
	// Turned to face out from the hill, leaning back a little with the face, a few degrees of wander.
	const float FaceYaw = FMath::RadiansToDegrees(FMath::Atan2(Nh.Y, Nh.X)) + (Yaw01 - 0.5f) * 24.f;
	const float Lean = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp((float)N.Z, -1.f, 1.f))) - 90.f;   // < 0: the face leans back
	const FQuat Q = FRotator(0.f, FaceYaw - 90.f, 0.f).Quaternion() * FRotator(0.f, 0.f, Lean * -0.35f).Quaternion();
	Out = FTransform(Q, FVector(O.X * M, O.Y * M, ZBot * M), FVector(Scale));
	return true;
}

void ADragonScatter::BuildTile(int32 Li, int32 TX, int32 TY, int32 Band)
{
	const FDragonScatterLayer& L = ScatterLayers[Li];
	const TArray<UStaticMesh*>& Meshes = LayerMeshes[Li];
	// Rebuilt for a denser band: the new instances go in before the old ones go, so nothing blinks.
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> Old;
	if (FTile* Prev = Tiles.Find(FTileKey{ Li, TX, TY })) Old = MoveTemp(Prev->Components);
	FTile& Tile = Tiles.Add(FTileKey{ Li, TX, TY });
	Tile.Band = Band;
	ON_SCOPE_EXIT { for (UInstancedStaticMeshComponent* C : Old) if (C) C->DestroyComponent(); };
	if (Meshes.Num() == 0) return;
	// (M6a) the bracken layer only where Lundr's lanes and patches are
	if (L.Kind == EDragonScatterKind::Bracken && (!GBrackenBox.bIsValid
		|| !GBrackenBox.Intersect(FBox2D(FVector2D(TX * (double)L.TileM, TY * (double)L.TileM), FVector2D((TX + 1) * (double)L.TileM, (TY + 1) * (double)L.TileM))))) return;
	// A far band keeps one candidate in 2^Band (the same ones at every band, so coming closer
	// only adds trees), each a little larger to keep the canopy closed.
	const float Keep = 1.f / float(1 << Band);
	const float BandScale = 1.f + 0.12f * Band;

	TArray<TArray<FTransform>> PerMesh;
	PerMesh.SetNum(Meshes.Num());

	const float Hectares = (L.TileM * L.TileM) / 10000.f;
	const int32 Candidates = FMath::Max(1, FMath::RoundToInt(L.PerHectare * Hectares));
	FTileRand Rng(HashCombine(HashCombine(::GetTypeHash(TX * 73856093), ::GetTypeHash(TY * 19349663)), ::GetTypeHash(L.Seed)));
	const double OX = TX * (double)L.TileM, OY = TY * (double)L.TileM;

	// Jittered grid: even coverage without visible rows.
	const int32 Side = FMath::Max(1, FMath::CeilToInt(FMath::Sqrt((float)Candidates)));
	const double Cell = L.TileM / Side;
	for (int32 j = 0; j < Side; ++j)
	{
		for (int32 i = 0; i < Side; ++i)
		{
			const double X = OX + (i + Rng.Next()) * Cell;
			const double Y = OY + (j + Rng.Next()) * Cell;
			const float Pick = Rng.Next(), KeepR = Rng.Next(), S01 = Rng.Next(), Yaw = Rng.Next() * 360.f;
			if (Band > 0)
			{
				uint32 Hh = (uint32)(TX * 73856093) ^ (uint32)(TY * 19349663) ^ (uint32)((j * 131 + i) * 83492791u) ^ (uint32)L.Seed;
				Hh ^= Hh >> 13; Hh *= 0x5bd1e995u; Hh ^= Hh >> 15;
				if ((Hh & 0xFFFF) / 65535.f >= Keep) continue;
			}
			const float H = GroundM(X, Y);
			float ScaleMul = 1.f;
			if (!Accept(L, X, Y, H, KeepR, ScaleMul)) continue;
			ScaleMul *= BandScale;

			int32 MeshIdx = FMath::Min(Meshes.Num() - 1, (int32)(Pick * Meshes.Num()));
			if (L.Kind == EDragonScatterKind::Crag)
			{
				FTransform CragX;
				if (PlaceCrag(L, Meshes[MeshIdx], X, Y, H, S01, Yaw / 360.f, CragX)) PerMesh[MeshIdx].Add(CragX);
				continue;
			}
			// Wave-worn coast pieces belong on the shore; mossy boulders and crag faces inland.
			if (Li < ShoreMesh.Num() && ShoreMesh[Li].Num() == Meshes.Num())
			{
				const bool bShore = H < (L.Kind == EDragonScatterKind::Cliff ? 45.f : 6.f);
				TArray<int32, TInlineAllocator<16>> Ok;
				for (int32 m = 0; m < Meshes.Num(); ++m) if (ShoreMesh[Li][m] == bShore) Ok.Add(m);
				if (Ok.Num()) MeshIdx = Ok[FMath::Min(Ok.Num() - 1, (int32)(Pick * Ok.Num()))];
			}
			float Scale = FMath::Lerp(L.ScaleRange.X, L.ScaleRange.Y, S01 * S01) * ScaleMul;
			// The wave-worn coast scans are already life-size shelves of rock: scaled up they lay
			// across the coves as huge flat slabs.
			if (L.Kind == EDragonScatterKind::Rock && Li < ShoreMesh.Num() && ShoreMesh[Li].IsValidIndex(MeshIdx) && ShoreMesh[Li][MeshIdx])
				Scale = FMath::Min(Scale, 1.15f);
			FQuat Rot = FQuat(FVector::UpVector, FMath::DegreesToRadians(Yaw));
			if (L.AlignToSlope > 0.f)
			{
				const FVector N = GroundNormal(X, Y);
				const FVector Up = FMath::Lerp(FVector::UpVector, N, L.AlignToSlope).GetSafeNormal();
				Rot = FQuat::FindBetweenNormals(FVector::UpVector, Up) * Rot;
			}
			FVector Pos(X * M, Y * M, (H - L.SinkM * Scale) * M);
			if (L.Kind == EDragonScatterKind::Rock && H > 8.f && !(Li < ShoreMesh.Num() && ShoreMesh[Li].IsValidIndex(MeshIdx) && ShoreMesh[Li][MeshIdx]))
			{
				// Inland: set a third to a half of the stone into the ground, so it is bedrock
				// showing through, not something dropped on the grass.
				const FBoxSphereBounds B = Meshes[MeshIdx]->GetBounds();
				Pos.Z -= B.BoxExtent.Z * 2.0 * Scale * (0.15 + 0.2 * Rng.Next());
			}
			if (L.Kind == EDragonScatterKind::Iceberg)
			{
				// Most of a berg is under water: float it with ~30% of its height showing, tipped a little.
				const FBoxSphereBounds B = Meshes[MeshIdx]->GetBounds();
				const double Ht = B.BoxExtent.Z * 2.0 * Scale;
				Pos.Z = -(B.Origin.Z - B.BoxExtent.Z) * Scale - Ht * 0.7;
				Rot = FQuat(FVector(Rng.Next() - 0.5f, Rng.Next() - 0.5f, 0.f).GetSafeNormal(), FMath::DegreesToRadians(Rng.Next() * 25.f)) * Rot;
			}
			if (L.Kind == EDragonScatterKind::Cliff)
			{
				// Set the piece into the face: back along the horizontal normal by a third of its
				// width, so the hill swallows its back and only the weathered front stands proud.
				const FVector N = GroundNormal(X, Y);
				const FVector2D Out(N.X, N.Y);
				if (!Out.IsNearlyZero(0.05))
				{
					const FBoxSphereBounds B = Meshes[MeshIdx]->GetBounds();
					const double Half = FMath::Max(B.BoxExtent.X, B.BoxExtent.Y) * Scale;
					const FVector2D In = -Out.GetSafeNormal() * Half * 0.35;
					Pos.X += In.X; Pos.Y += In.Y;
				}
			}
			PerMesh[MeshIdx].Add(FTransform(Rot, Pos, FVector(Scale)));
		}
	}

	for (int32 m = 0; m < Meshes.Num(); ++m)
	{
		if (PerMesh[m].Num() == 0) continue;
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this, NAME_None, RF_Transient);
		C->SetStaticMesh(Meshes[m]);
		if (L.Kind == EDragonScatterKind::Iceberg && IceMaterial)
			for (int32 k = 0; k < Meshes[m]->GetStaticMaterials().Num(); ++k) C->SetMaterial(k, IceMaterial);
		// (M3 round 1: the boulders read near-white) the scans' stone darkened to a North Atlantic basalt
		// and gneiss albedo (~0.15-0.25; M_Surface's own weathering adds the lichen and moss)
		if (L.Kind == EDragonScatterKind::Rock || L.Kind == EDragonScatterKind::Stone || L.Kind == EDragonScatterKind::Crag)
			for (int32 k = 0; k < Meshes[m]->GetStaticMaterials().Num(); ++k)
				if (UMaterialInterface* Base = Meshes[m]->GetMaterial(k))
				{
					// (FIX_WorldRealism) crags are the cliff's own basalt: darker and greyer than the boulders
					const bool bCrag = L.Kind == EDragonScatterKind::Crag;
					TMap<UMaterialInterface*, TWeakObjectPtr<UMaterialInstanceDynamic>>& Mids = bCrag ? CragMids : RockMids;
					TWeakObjectPtr<UMaterialInstanceDynamic>& Slot = Mids.FindOrAdd(Base);
					if (!Slot.IsValid())
					{
						UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(Base, this);
						Mid->SetVectorParameterValue(TEXT("Tint"), bCrag ? FLinearColor(0.36f, 0.36f, 0.385f) : FLinearColor(0.55f, 0.55f, 0.58f));
						Slot = Mid;
					}
					C->SetMaterial(k, Slot.Get());
				}
		C->SetMobility(EComponentMobility::Movable); // created at runtime under a movable root
		C->SetCollisionEnabled(L.bCollide ? ECollisionEnabled::QueryOnly : ECollisionEnabled::NoCollision);
		// (the far thinned forest casts no shadow: at that range it can't be seen, and it is most of the trees)
		C->SetCastShadow(L.bCastShadow && Band <= 1);
		// Only rocks and cliffs go into Lumen's distance fields: 50k trees in the SDF atlas cost
		// more GPU than their bounce light is worth.
		C->bAffectDistanceFieldLighting = L.Kind == EDragonScatterKind::Rock || L.Kind == EDragonScatterKind::Cliff || L.Kind == EDragonScatterKind::Iceberg || L.Kind == EDragonScatterKind::Crag;
		{
			float Near, Far; Reach(L, 1.5f, Near, Far);
			C->SetCullDistances(0, FMath::RoundToInt(FMath::Max(L.RadiusM * 1.1f, Far * 1.1f) * M));
		}
		// Wind sway only near the camera. Swaying (WPO) geometry can't use the virtual shadow
		// map cache, so every swaying tree in view had its shadow redrawn every frame (~11 ms
		// on the mini for the forests). Past 120 m nobody sees the sway; the shadows cache.
		if (L.Kind == EDragonScatterKind::Tree || L.Kind == EDragonScatterKind::Sapling || L.Kind == EDragonScatterKind::Shrub)
			C->WorldPositionOffsetDisableDistance = FMath::RoundToInt(120.f * M);
		// Scatter never moves, and a swaying bough's shadow needn't sway: let the shadow cache keep
		// it. (Auto re-rendered every swaying tree's shadow each frame: on foot in a forest that
		// was most of the frame.)
		C->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Static;
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		C->AddInstances(PerMesh[m], false, true);
		Tile.Components.Add(C);
	}
}

void ADragonScatter::DropTile(const FTileKey& Key)
{
	if (FTile* T = Tiles.Find(Key))
	{
		for (UInstancedStaticMeshComponent* C : T->Components)
		{
			if (C) C->DestroyComponent();
		}
	}
	Tiles.Remove(Key);
}
