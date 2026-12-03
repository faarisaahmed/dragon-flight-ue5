#include "DragonHuntSubsystem.h"
#include "DragonHuntM6b.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFX.h"
#include "DragonFalcon.h"
#include "DragonHearths.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonLightSubsystem.h"
#include "DragonPawn.h"
#include "DragonSettlementDirector.h"
#include "DragonSky.h"
#include "DragonStoryDirector.h"
#include "DragonStorySfx.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonStickWallCore.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/LocalFogVolumeComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

// M6b (IMPL_M6 §11, §16): the sites. Ketill, the Kettle, at night (Data/Sites/ketill.json: the spiral road's 16 braziers
// coiling down from the north-north-east rim crag to the works, the tar-boilers' smoke over the rope-walks, the pit's
// fog, Bersi in his pen, the tribute gyrfalcons on their blocks, the stick-chart in Hettuskáli's porch, and camp_ketill:
// the watch on the road with torches, the wrights at the Great Mew) and the lure on Hagey (Data/Sites/hagey_lure.json:
// the seal pup on the strand inside the staked ring, the fleyg-frames in the dunes, the herring boats' crescent). Both
// files are written by Tools/WorldBake/hunt_sites.py from the bake. Also the story's M6b hunt commands.

namespace
{
	bool Sites_Load(const TCHAR* File, TSharedPtr<FJsonObject>& Out)
	{
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectDir() / TEXT("Data/Sites") / File))
			&& !FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("WorldData/Sites") / File))) return false;
		return FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Out) && Out.IsValid();
	}

	FVector Sites_V2(const TSharedPtr<FJsonObject>& O, const TCHAR* Key)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!O.IsValid() || !O->TryGetArrayField(Key, A) || A->Num() < 2) return FVector::ZeroVector;
		return FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), 0.0);
	}

	FVector Sites_XY(const TSharedPtr<FJsonObject>& O)
	{
		return O.IsValid() ? FVector(O->GetNumberField(TEXT("x")), O->GetNumberField(TEXT("y")), 0.0) : FVector::ZeroVector;
	}

	bool Sites_Camera(const UWorld* W, FVector& OutM)
	{
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return false;
		OutM = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
		return true;
	}

	UStaticMesh* Sites_Kit(const TCHAR* Name)
	{
		const FString N(Name);
		for (const TCHAR* Root : { TEXT("/Game/World/Hunt/"), TEXT("/Game/World/Village/") })
		{
			const FString Paths[] = { FString::Printf(TEXT("%s%s/%s.%s"), Root, *N, *N, *N), FString::Printf(TEXT("%s%s/StaticMeshes/%s.%s"), Root, *N, *N, *N),
				FString::Printf(TEXT("%s%s/%s/StaticMeshes/%s.%s"), Root, *N, *N, *N, *N) };
			for (const FString& P : Paths)
				if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet)) return M;
		}
		return nullptr;
	}

	bool Sites_Excluded()
	{
		// The golden and the hunt autoplay keep M2's world exactly (one camp): Ketill's crew stays out of them.
		return FParse::Param(FCommandLine::Get(), TEXT("HuntSelfTest")) || FParse::Param(FCommandLine::Get(), TEXT("HuntAutoplay"));
	}
}

FHuntM6b& UDragonHuntSubsystem::M6() const
{
	return *M6b;
}

// --- load (before the camps spawn) ------------------------------------------------------------------------------------

void UDragonHuntSubsystem::LoadM6bSites()
{
	if (!M6b.IsValid()) M6b = MakeShared<FHuntM6b>();
	FHuntM6b& S = M6();
	bM6bUnattended = FParse::Param(FCommandLine::Get(), TEXT("HuntSelfTest")) || FParse::Param(FCommandLine::Get(), TEXT("HuntAutoplay"))
		|| FParse::Param(FCommandLine::Get(), TEXT("Bench")) || FParse::Param(FCommandLine::Get(), TEXT("AutoShot"));
	TSharedPtr<FJsonObject> K;
	if (Sites_Load(TEXT("ketill.json"), K))
	{
		const FVector Pit = Sites_V2(K, TEXT("pit"));
		S.KetillC = FVector(Pit.X, Pit.Y, K->GetNumberField(TEXT("pitFloorH")));
		S.RimNneM = Sites_V2(K, TEXT("rimNne"));
		S.RimNneM.Z = K->GetNumberField(TEXT("rimNneH"));
		S.SpiralRoad.Reset();
		const TArray<TSharedPtr<FJsonValue>>* Road = nullptr;
		if (K->TryGetArrayField(TEXT("road"), Road))
			for (const TSharedPtr<FJsonValue>& V : *Road)
			{
				const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray();
				if (P.Num() >= 2) S.SpiralRoad.Add(FVector(P[0]->AsNumber(), P[1]->AsNumber(), 0.0));
			}
		const TSharedPtr<FJsonObject>* Marks = nullptr;
		if (K->TryGetObjectField(TEXT("marks"), Marks))
		{
			S.GreatMewM = Sites_V2(*Marks, TEXT("great_mew"));
			S.MewsM = Sites_V2(*Marks, TEXT("mews"));
			S.BearPenM = Sites_V2(*Marks, TEXT("bear_pen"));
		}
		const TSharedPtr<FJsonObject>* Fog = nullptr;
		if (K->TryGetObjectField(TEXT("fog"), Fog))
		{
			S.FogC = Sites_XY(*Fog);
			S.FogR = (float)(*Fog)->GetNumberField(TEXT("r"));
			S.FogTopM = (float)(*Fog)->GetNumberField(TEXT("top"));
		}
		S.Smoke.Reset();
		const TArray<TSharedPtr<FJsonValue>>* Tar = nullptr;
		if (K->TryGetArrayField(TEXT("tar"), Tar))
			for (const TSharedPtr<FJsonValue>& V : *Tar)
			{
				const TSharedPtr<FJsonObject> O = V->AsObject();
				FHuntSmokeVolume Sm;
				Sm.CentreM = Sites_XY(O);
				Sm.RadiusM = (float)O->GetNumberField(TEXT("smokeR"));
				Sm.TopM = (float)O->GetNumberField(TEXT("smokeTop"));
				S.Smoke.Add(Sm);
			}
		const FVector Hall = Sites_V2(K, TEXT("hall"));
		const float HallYaw = (float)K->GetNumberField(TEXT("hallYaw"));
		const TSharedPtr<FJsonObject>* Au = nullptr;
		K->TryGetObjectField(TEXT("authored"), Au);
		FVector ChartLocal(2.2, -3.5, 0.0);
		if (Au)
		{
			const TSharedPtr<FJsonObject>* Pen = nullptr;
			if ((*Au)->TryGetObjectField(TEXT("bearPen"), Pen))
			{
				S.BearPenM = Sites_XY(*Pen);
				S.BersiM = Sites_V2(*Pen, TEXT("bersi"));
				S.BersiYaw = (float)(*Pen)->GetNumberField(TEXT("bersiYaw"));
			}
			S.BlockFalconsM.Reset();
			const TArray<TSharedPtr<FJsonValue>>* Blocks = nullptr;
			if ((*Au)->TryGetArrayField(TEXT("blocks"), Blocks))
				for (const TSharedPtr<FJsonValue>& V : *Blocks) { const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray(); if (P.Num() >= 2) S.BlockFalconsM.Add(FVector(P[0]->AsNumber(), P[1]->AsNumber(), 0.0)); }
			S.YlvaM = Sites_V2(*Au, TEXT("ylva"));
			S.RagnfridrM = Sites_V2(*Au, TEXT("ragnfridr"));
			const TSharedPtr<FJsonObject>* Ch = nullptr;
			if ((*Au)->TryGetObjectField(TEXT("chart"), Ch)) ChartLocal = Sites_V2(*Ch, TEXT("local"));
		}
		// the hall's porch (the kit's +X is the porch side; the plot's UE yaw): the chart and its door
		const FRotator HallRot(0.f, HallYaw, 0.f);
		const FVector ChartM = Hall + HallRot.RotateVector(ChartLocal);
		S.HallDoorM = Hall + HallRot.RotateVector(FVector(ChartLocal.X + 4.5, ChartLocal.Y, 0.0));

		// camp_ketill: the night watch on the road and at the works (all watch posts: nobody here throws a net), the 16 braziers,
		// the tar-boilers, Bersi's pen, the stick-chart. Kept out of the golden and the hunt autoplay (one camp there).
		if (!Sites_Excluded() && S.SpiralRoad.Num() >= 2 && !Def.FindCamp(FName(TEXT("camp_ketill"))))
		{
			FHuntCampDef C;
			C.Id = FName(TEXT("camp_ketill"));
			C.Island = FName(TEXT("isle_ketill"));
			C.Lag = FName(TEXT("gralag"));
			C.CentreM = FVector(S.MewsM.X, S.MewsM.Y, 0.0);
			C.RadiusM = 140.f;
			C.ClearingInnerM = 0.f;
			C.ClearingOuterM = 0.f;
			C.NetsStock = 0;
			TArray<float> Cum;
			Cum.Add(0.f);
			for (int32 i = 1; i < S.SpiralRoad.Num(); ++i) Cum.Add(Cum.Last() + (float)FVector::Dist2D(S.SpiralRoad[i - 1], S.SpiralRoad[i]));
			auto OnRoad = [&](float Frac, FVector* OutDir) -> FVector
			{
				const float Want = FMath::Clamp(Frac, 0.f, 1.f) * Cum.Last();
				int32 j = 1;
				while (j < Cum.Num() - 1 && Cum[j] < Want) ++j;
				const float F = (Want - Cum[j - 1]) / FMath::Max(1e-3f, Cum[j] - Cum[j - 1]);
				if (OutDir) *OutDir = (S.SpiralRoad[j] - S.SpiralRoad[j - 1]).GetSafeNormal2D();
				return FMath::Lerp(S.SpiralRoad[j - 1], S.SpiralRoad[j], (double)F);
			};
			const TArray<TSharedPtr<FJsonValue>>* Crew = nullptr;
			if (Au && (*Au)->TryGetArrayField(TEXT("crew"), Crew))
				for (const TSharedPtr<FJsonValue>& V : *Crew)
				{
					const TSharedPtr<FJsonObject> O = V->AsObject();
					const FString On = O->GetStringField(TEXT("on"));
					FVector At = S.MewsM;
					float Yaw = 0.f;
					if (On == TEXT("road"))
					{
						FVector Dir;
						At = OnRoad((float)O->GetNumberField(TEXT("at")), &Dir);
						// a step to the road's pit side, looking down into the pit
						const FVector In = (S.KetillC - At).GetSafeNormal2D();
						At += In * 2.5;
						Yaw = FMath::Atan2((float)In.Y, (float)In.X);
					}
					else
					{
						FVector Base = S.MewsM;
						if (On == TEXT("mark")) { const FString Mk = O->GetStringField(TEXT("mark")); Base = Mk == TEXT("great_mew") ? S.GreatMewM : Mk == TEXT("bear_pen") ? S.BearPenM : S.MewsM; }
						else if (On == TEXT("tar") && S.Smoke.Num()) Base = S.Smoke[FMath::Clamp((int32)O->GetNumberField(TEXT("tar")), 0, S.Smoke.Num() - 1)].CentreM;
						At = Base + FVector(O->GetNumberField(TEXT("dx")), O->GetNumberField(TEXT("dy")), 0.0);
						Yaw = FMath::Atan2((float)(Base.Y - At.Y), (float)(Base.X - At.X));
					}
					FHuntSpot Spot;
					Spot.Id = FName(*(O->GetStringField(TEXT("id")) + TEXT("_post")));
					Spot.Kind = EHuntSpotKind::Post;
					Spot.PosM = FVector(At.X, At.Y, Terrain.HeightAt(At.X, At.Y));
					Spot.YawRad = Yaw;
					C.Spots.Add(Spot);
					FHuntPersonDef P;
					P.Id = FName(*O->GetStringField(TEXT("id")));
					const FString Role = O->GetStringField(TEXT("role"));
					P.Role = Role == TEXT("hornman") ? EHuntRole::HornMan : EHuntRole::Watch;   // nobody at Ketill throws: they watch and call
					P.Bed = Spot.Id;
					P.Post = Spot.Id;
					P.bTorchAtNight = O->GetBoolField(TEXT("torch"));
					P.Seed = GetTypeHash(P.Id) | 1u;
					C.People.Add(P);
				}
			auto AddStruct = [&C, this](const FString& Id, EHuntStructureKind Kind, const TCHAR* Mesh, const FVector& At, float YawDeg, float Rr)
			{
				FHuntStructureDef D;
				D.Id = FName(*Id);
				D.Kind = Kind;
				D.Mesh = FName(Mesh);
				D.PosM = FVector(At.X, At.Y, Terrain.HeightAt(At.X, At.Y));
				D.YawRad = FMath::DegreesToRadians(YawDeg);
				D.RadiusM = Rr;
				D.bLitAtStart = Kind == EHuntStructureKind::Brazier;
				C.Structures.Add(D);
			};
			const TArray<TSharedPtr<FJsonValue>>* Braz = nullptr;
			if (K->TryGetArrayField(TEXT("braziers"), Braz))
				for (const TSharedPtr<FJsonValue>& V : *Braz)
				{
					const TSharedPtr<FJsonObject> O = V->AsObject();
					AddStruct(O->GetStringField(TEXT("id")), EHuntStructureKind::Brazier, TEXT("brazier"), Sites_XY(O), 0.f, 0.8f);
				}
			for (int32 i = 0; i < S.Smoke.Num(); ++i)
				AddStruct(FString::Printf(TEXT("ketill_tarboiler_%d"), i + 1), EHuntStructureKind::Prop, TEXT("tarboiler_a"), S.Smoke[i].CentreM, 20.f + 70.f * i, 2.2f);
			if (Au)
			{
				const TSharedPtr<FJsonObject>* Pen = nullptr;
				if ((*Au)->TryGetObjectField(TEXT("bearPen"), Pen))
					AddStruct(TEXT("ketill_bearpen"), EHuntStructureKind::Prop, TEXT("bearpen_a"), S.BearPenM, (float)(*Pen)->GetNumberField(TEXT("yaw")), 7.f);
			}
			// "in the camp": far enough to hold every post (the road's watch stand up to ~500 m from the works)
			for (const FHuntSpot& Sp : C.Spots) C.RadiusM = FMath::Max(C.RadiusM, (float)FVector::Dist2D(Sp.PosM, C.CentreM) + 5.f);
			AddStruct(TEXT("ketill_stickchart"), EHuntStructureKind::Prop, TEXT("stickchart_a"), ChartM, HallYaw, 1.6f);
			// the chart stands on the hall's floor (the plot's pad), not the slope the bake has under the hall
			if (K->HasField(TEXT("hallFloorH"))) C.Structures.Last().PosM.Z = K->GetNumberField(TEXT("hallFloorH"));
			Def.Camps.Add(C);
			UE_LOG(LogDragon, Log, TEXT("[Hunt] ketill site: camp_ketill %d people, %d structures (16 braziers on a %.0f m road from the rim), fog r=%.0f top=%.0f"),
				C.People.Num(), C.Structures.Num(), Cum.Last(), S.FogR, S.FogTopM);
		}
	}
	TSharedPtr<FJsonObject> H;
	if (Sites_Load(TEXT("hagey_lure.json"), H))
	{
		S.BayM = Sites_V2(H, TEXT("bay"));
		S.PupM = Sites_V2(H, TEXT("pup"));
		S.PupYaw = (float)H->GetNumberField(TEXT("pupYaw"));
		S.RingStakeM = Sites_V2(H, TEXT("stake"));
		const TSharedPtr<FJsonObject>* Ring = nullptr;
		if (H->TryGetObjectField(TEXT("ring"), Ring))
		{
			S.Ring.Centre = DragonBridge::ToVec3(Sites_XY(*Ring));
			S.Ring.RadiusM = (*Ring)->GetNumberField(TEXT("r"));
		}
		S.SkerriesM = Sites_V2(H, TEXT("skerries"));
		S.CroftM = Sites_V2(H, TEXT("croft"));
		S.BoatCrescent.Reset();
		const TArray<TSharedPtr<FJsonValue>>* Boats = nullptr;
		if (H->TryGetArrayField(TEXT("boats"), Boats))
			for (const TSharedPtr<FJsonValue>& V : *Boats) { const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray(); if (P.Num() >= 2) S.BoatCrescent.Add(FVector(P[0]->AsNumber(), P[1]->AsNumber(), 0.0)); }
		S.Frames.Reset();
		const TArray<TSharedPtr<FJsonValue>>* Fr = nullptr;
		if (H->TryGetArrayField(TEXT("frames"), Fr))
			for (const TSharedPtr<FJsonValue>& V : *Fr)
			{
				const TSharedPtr<FJsonObject> O = V->AsObject();
				FHuntFrameRec F;
				F.Id = FName(*O->GetStringField(TEXT("id")));
				FVector P = Sites_XY(O);
				P.Z = Terrain.HeightAt(P.X, P.Y) + 2.6;   // the throwing arm's pivot on its frame
				F.F.Pos = DragonBridge::ToVec3(P);
				F.F.YawRad = FMath::DegreesToRadians(O->GetNumberField(TEXT("yaw")));
				F.F.bArmed = false;
				F.Site = FName(TEXT("hagey"));
				S.Frames.Add(F);
			}
		for (int32 i = 0; i + 1 < S.Frames.Num(); i += 2) { S.Frames[i].F.Partner = i + 1; S.Frames[i + 1].F.Partner = i; }
		S.DropNets.Reset();
		const TArray<TSharedPtr<FJsonValue>>* Dn = nullptr;
		if (H->TryGetArrayField(TEXT("dropNets"), Dn))
			for (const TSharedPtr<FJsonValue>& V : *Dn)
			{
				const TSharedPtr<FJsonObject> O = V->AsObject();
				FHuntDropNetRec Rr;
				Rr.Id = FName(*O->GetStringField(TEXT("id")));
				Rr.N.Centre = DragonBridge::ToVec3(Sites_XY(O));
				Rr.N.YawRad = FMath::DegreesToRadians(O->GetNumberField(TEXT("yaw")));
				Rr.N.bDropped = true;   // not hung until the story (or Hides and Straw... the doctrine) hangs them
				S.DropNets.Add(Rr);
			}
	}
}

// --- spawn (after the camps) -------------------------------------------------------------------------------------------

void UDragonHuntSubsystem::SpawnM6bSites()
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	UWorld* W = GetWorld();
	if (!W) return;
	// the braziers of camp_ketill (the camp's structures spawned with the rest)
	S.KetillBraziers.Reset();
	const int32 KetIdx = Def.Camps.IndexOfByPredicate([](const FHuntCampDef& C) { return C.Id == FName(TEXT("camp_ketill")); });
	for (const TWeakObjectPtr<ADragonHuntStructure>& St : Structures)
		if (ADragonHuntStructure* A = St.Get())
			if (A->GetCamp() == KetIdx && A->GetKind() == EHuntStructureKind::Brazier) S.KetillBraziers.Add(A);
	if (AActor* Old = S.SiteHolder.Get()) Old->Destroy();
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	AActor* Holder = W->SpawnActor<AActor>(AActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
	if (!Holder) return;
	USceneComponent* Root = NewObject<USceneComponent>(Holder, TEXT("Root"));
	Holder->SetRootComponent(Root);
	Root->RegisterComponent();
	S.SiteHolder = Holder;
	auto MeshAt = [Holder](UStaticMesh* M, const FVector& AtM, float YawDeg, float Scale = 1.f) -> UStaticMeshComponent*
	{
		if (!M) return nullptr;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Holder, NAME_None, RF_Transient);
		C->SetStaticMesh(M);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetupAttachment(Holder->GetRootComponent());
		C->SetWorldLocationAndRotation(AtM * DragonUnits::M, FRotator(0.f, YawDeg, 0.f));
		C->SetWorldScale3D(FVector(Scale));
		C->SetCastShadow(true);
		C->RegisterComponent();
		return C;
	};
	if (KetIdx != INDEX_NONE)
	{
		// Bersi in his pen (the weave is TickSites'), the tribute gyrfalcons on their blocks at the mews
		if (UStaticMesh* Bear = Sites_Kit(TEXT("white_bear")))
		{
			const FVector At(S.BersiM.X, S.BersiM.Y, Terrain.HeightAt(S.BersiM.X, S.BersiM.Y));
			S.Bersi = MeshAt(Bear, At, S.BersiYaw);
		}
		UStaticMesh* Perched = Sites_Kit(TEXT("gyrfalcon_perched"));
		UStaticMesh* Block = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
		for (int32 i = 0; i < S.BlockFalconsM.Num(); ++i)
		{
			const FVector B = S.BlockFalconsM[i];
			const FVector G(B.X, B.Y, Terrain.HeightAt(B.X, B.Y));
			if (UStaticMeshComponent* Bl = MeshAt(Block, G + FVector(0.0, 0.0, 0.25), 0.f)) Bl->SetWorldScale3D(FVector(0.22, 0.22, 0.5));
			MeshAt(Perched, G + FVector(0.0, 0.0, 0.5), 200.f + 35.f * i);
		}
		// the pit's fog: a local fog volume over the floor, thick at night in the story's fog, off otherwise
		ULocalFogVolumeComponent* Fog = NewObject<ULocalFogVolumeComponent>(Holder, TEXT("PitFog"), RF_Transient);
		Fog->SetupAttachment(Holder->GetRootComponent());
		const double FloorZ = S.KetillC.Z;
		Fog->SetWorldLocation(FVector(S.FogC.X, S.FogC.Y, FloorZ + 0.5 * (S.FogTopM - FloorZ)) * DragonUnits::M);
		// the unit volume is a 1 m (100 uu) sphere scaled: radius FogR horizontally, the fog's depth vertically
		Fog->SetWorldScale3D(FVector(S.FogR, S.FogR, FMath::Max(40.f, S.FogTopM - (float)FloorZ)));
		Fog->SetRadialFogExtinction(0.f);
		Fog->SetHeightFogExtinction(0.f);
		Fog->SetHeightFogFalloff(450.f);
		Fog->SetFogAlbedo(FLinearColor(0.62f, 0.64f, 0.68f));
		Fog->RegisterComponent();
		Fog->SetVisibility(false);
		S.PitFog = Fog;
	}
	// a lamp in Hettuskáli's porch, by the chart (Ragnfríðr reads the wall late): the 10 m lantern of the light registry
	for (const TWeakObjectPtr<ADragonHuntStructure>& St : Structures)
		if (const ADragonHuntStructure* A = St.Get())
			if (A->GetDef().Id == FName(TEXT("ketill_stickchart")))
				if (UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this))
				{
					FDragonGameLight Lamp;
					Lamp.Kind = EDragonLightKind::Lantern;
					Lamp.PosM = A->GetDef().PosM + FRotator(0.f, FMath::RadiansToDegrees(A->GetDef().YawRad), 0.f).RotateVector(FVector(1.6, 0.9, 0.0)) + FVector(0.0, 0.0, 2.1);
					Lamp.RadiusM = 12.f;
					Lamp.Intensity = 1.f;
					Lamp.bLit = true;
					Lamp.bSheltered = true;
					Lamp.bSnuffable = false;
					Lamp.Owner = FName(TEXT("hettuskali_lamp"));
					L->Register(Lamp);
				}
	SpawnHagey();
	LoadBeacons();
	S.bSitesSpawned = true;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] M6b sites: ketill braziers=%d falcons on blocks=%d bersi=%s; hagey frames=%d ring r=%.0f; beacons=%d"),
		S.KetillBraziers.Num(), S.BlockFalconsM.Num(), S.Bersi.IsValid() ? TEXT("yes") : TEXT("no (kit)"), S.Frames.Num(), (float)S.Ring.RadiusM, S.Relay.Num());
}

void UDragonHuntSubsystem::SpawnHagey()
{
	FHuntM6b& S = M6();
	AActor* Holder = S.SiteHolder.Get();
	if (!Holder || S.PupM.IsZero()) return;
	// the seal pup on the strand (unhurt: a lure), tethered to its stake
	if (UStaticMesh* Pup = Sites_Kit(TEXT("seal_pup")))
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Holder, TEXT("SealPup"), RF_Transient);
		C->SetStaticMesh(Pup);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetupAttachment(Holder->GetRootComponent());
		C->SetWorldLocationAndRotation(FVector(S.PupM.X, S.PupM.Y, FMath::Max(0.0, Terrain.HeightAt(S.PupM.X, S.PupM.Y))) * DragonUnits::M,
			FRotator(0.f, S.PupYaw + 180.f, 0.f));
		C->RegisterComponent();
		C->SetVisibility(false);
		S.Pup = C;
	}
	// the fleyg-frames in the dunes (the M3 torsion sling frame), facing the sea; the tether stake
	const int32 Camp0 = 0;
	for (FHuntFrameRec& F : S.Frames)
	{
		FHuntStructureDef D;
		D.Id = F.Id;
		D.Kind = EHuntStructureKind::Prop;
		D.Mesh = FName(TEXT("slingframe_a"));
		D.PosM = FVector(F.F.Pos.X, F.F.Pos.Y, Terrain.HeightAt(F.F.Pos.X, F.F.Pos.Y));
		D.YawRad = (float)F.F.YawRad;
		D.RadiusM = 3.f;
		const int32 Before = Structures.Num();
		SpawnStructure(Camp0, D);
		S.ExtraStructures += Structures.Num() - Before;
		if (Structures.Num() > Before) F.Actor = Structures.Last();
		if (ADragonHuntStructure* A = F.Actor.Get()) A->SetActorHiddenInGame(true);
	}
	{
		FHuntStructureDef D;
		D.Id = FName(TEXT("hagey_lure_stake"));
		D.Kind = EHuntStructureKind::Prop;
		D.Mesh = FName(TEXT("lurestake_a"));
		D.PosM = FVector(S.RingStakeM.X, S.RingStakeM.Y, Terrain.HeightAt(S.RingStakeM.X, S.RingStakeM.Y));
		D.YawRad = FMath::DegreesToRadians(S.PupYaw);
		D.RadiusM = 0.5f;
		const int32 Before = Structures.Num();
		SpawnStructure(Camp0, D);
		S.ExtraStructures += Structures.Num() - Before;
		if (Structures.Num()) if (ADragonHuntStructure* A = Structures.Last().Get()) A->SetActorHiddenInGame(true);
	}
}

// --- the night at Ketill ------------------------------------------------------------------------------------------------

bool UDragonHuntSubsystem::IsKetillNight() const { return M6b.IsValid() && M6().bKetillNight; }
int32 UDragonHuntSubsystem::GetKetillSnuffed() const { return M6b.IsValid() ? M6().KetillSnuffed : 0; }
int32 UDragonHuntSubsystem::GetM6bStructureCount() const { return M6b.IsValid() ? M6().ExtraStructures : 0; }

void UDragonHuntSubsystem::SetKetillNight(bool bOn)
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	S.bKetillNight = bOn;
	if (bOn)
	{
		// a new night: the count starts again (the morning keeps the night's count for the story to read)
		S.KetillSnuffed = 0;
		if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(TEXT("ketill.snuffed")), 0);
	}
	for (const TWeakObjectPtr<ADragonHuntStructure>& B : S.KetillBraziers)
		if (ADragonBrazier* Br = Cast<ADragonBrazier>(B.Get())) if (bOn && !Br->IsLit()) Br->Relight();
	UE_LOG(LogDragon, Display, TEXT("[Hunt] ketill night %s: %d braziers on the spiral road, the pit's fog %s"), bOn ? TEXT("on") : TEXT("off"),
		S.KetillBraziers.Num(), bOn ? TEXT("thick") : TEXT("thin"));
}

void UDragonHuntSubsystem::SnuffKetill(int32 N)
{
	// autoplay and shots: his downwash over the next N lit braziers on the road (the light subsystem's own snuff, so the
	// watch hears each go out exactly as in play)
	if (!M6b.IsValid()) return;
	UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this);
	if (!L) return;
	int32 Done = 0;
	for (const TWeakObjectPtr<ADragonHuntStructure>& B : M6().KetillBraziers)
	{
		ADragonBrazier* Br = Cast<ADragonBrazier>(B.Get());
		if (!Br || !Br->IsLit() || Done >= N) continue;
		L->SetLit(Br->GetLightId(), false, EDragonLightChange::Snuffed);
		++Done;
	}
}

float UDragonHuntSubsystem::SmokeAt(const FVector& P) const
{
	if (!M6b.IsValid()) return 0.f;
	float D = 0.f;
	for (const FHuntSmokeVolume& Sm : M6().Smoke)
	{
		const double Z0 = Terrain.HeightAt(Sm.CentreM.X, Sm.CentreM.Y);
		if (P.Z < Z0 - 2.0 || P.Z > Z0 + Sm.TopM) continue;
		// the plume widens with height and leans with the wind (kept simple: a cone round the boiler)
		const double H = FMath::Clamp((P.Z - Z0) / FMath::Max(1.f, Sm.TopM), 0.0, 1.0);
		const double Rr = Sm.RadiusM * (0.4 + 0.9 * H);
		const double Dist = FVector::Dist2D(P, Sm.CentreM);
		if (Dist < Rr) D = FMath::Max(D, (float)(Sm.Density * (1.0 - Dist / Rr) * 1.6));
	}
	return FMath::Clamp(D, 0.f, 1.f);
}

float UDragonHuntSubsystem::FogVisAt(const FVector& P) const
{
	if (!M6b.IsValid() || !M6().bKetillNight) return 1e9f;
	const FHuntM6b& S = M6();
	if (FVector::Dist2D(P, S.FogC) > S.FogR || P.Z > S.FogTopM) return 1e9f;
	return 70.f;   // thick sea fog in the pit (the falcon and the watch alike)
}

void UDragonHuntSubsystem::TickSites(float Dt)
{
	FHuntM6b& S = M6();
	UWorld* W = GetWorld();
	FVector Cam;
	const bool bCam = Sites_Camera(W, Cam);
	const bool bNearKetill = bCam && FVector::Dist2D(Cam, S.KetillC) < 6000.0;
	// the fog: thick on the story's night, a thin haze at other nights, nothing by day or far away
	if (ULocalFogVolumeComponent* Fog = S.PitFog.Get())
	{
		const ADragonSky* Sky = ADragonSky::Get(this);
		const bool bNight = Sky && Sky->IsNight();
		static const bool bNoFog = FParse::Param(FCommandLine::Get(), TEXT("KettleNoFog"));   // the bench's A/B
		const float Want = (!bNearKetill || bNoFog) ? 0.f : S.bKetillNight ? 1.2f : bNight ? 0.25f : 0.f;
		Fog->SetVisibility(Want > 0.f);
		if (Want > 0.f) Fog->SetHeightFogExtinction(Want * 0.02f);
	}
	// the tar-boilers' smoke: rising, leaning downwind, only drawn near
	S.SiteT += Dt;
	static const bool bNoSmoke = FParse::Param(FCommandLine::Get(), TEXT("KettleNoSmoke"));   // the bench's A/B
	if (bCam && !bNoSmoke)
		if (ADragonFX* FX = ADragonFX::Get(this))
			for (FHuntSmokeVolume& Sm : S.Smoke)
			{
				if (FVector::Dist2D(Cam, Sm.CentreM) > 2500.0) continue;
				Sm.PuffT -= Dt;
				if (Sm.PuffT > 0.f) continue;
				Sm.PuffT = 0.35f;
				const ADragonSky* Sky = ADragonSky::Get(this);
				const FVector Wind = Sky ? Sky->GetWind() : FVector::ZeroVector;
				FDragonPuff P;
				P.Kind = EDragonPuff::Smoke;
				P.Channel = 1;
				P.Pos = FVector(Sm.CentreM.X, Sm.CentreM.Y, Terrain.HeightAt(Sm.CentreM.X, Sm.CentreM.Y) + 1.4) * DragonUnits::M;
				P.Vel = FVector(0.0, 0.0, 120.0) + Wind * 0.25;
				P.Buoyancy = 25.f;
				P.Drag = 0.15f;
				P.Life = 22.f;
				P.Size0 = 300.f;
				P.Size1 = 2600.f;
				P.GrowPow = 0.6f;
				const bool bDark = Sky && Sky->IsNight();
				P.Colour0 = FLinearColor(0.08f, 0.075f, 0.07f) * (bDark ? 0.35f : 1.f);
				P.Colour1 = FLinearColor(0.22f, 0.21f, 0.2f) * (bDark ? 0.3f : 1.f);
				P.Intensity = bDark ? 0.55f : 0.85f;
				P.FadeIn = 0.08f;
				FX->Spawn(P);
			}
	// the road's braziers from afar: past the flames' 250 m a lit brazier is still a point of fire through the fog (out to 4 km)
	if (bCam && bNearKetill)
		if (ADragonFX* FX = ADragonFX::Get(this))
		{
			static float GlowT = 0.f;
			GlowT -= Dt;
			if (GlowT <= 0.f)
			{
				GlowT = 0.3f;
				for (const TWeakObjectPtr<ADragonHuntStructure>& Br : S.KetillBraziers)
				{
					const ADragonBrazier* B = Cast<ADragonBrazier>(Br.Get());
					if (!B || !B->IsLit()) continue;
					const FVector F = B->GetDef().PosM + FVector(0.0, 0.0, 1.6);
					const double D = FVector::Dist(Cam, F);
					if (D < 200.0 || D > 4000.0) continue;
					FDragonPuff G;
					G.Channel = 1;
					G.Kind = EDragonPuff::Glow;
					G.Pos = F * DragonUnits::M;
					G.Life = 0.7f;
					G.Size0 = G.Size1 = (float)FMath::Max(160.0, D * 0.22);
					G.Colour0 = FLinearColor(1.f, 0.48f, 0.12f) * 7.f;
					G.Colour1 = FLinearColor(0.9f, 0.3f, 0.05f) * 5.f;
					G.FadeIn = 0.2f;
					FX->Spawn(G);
				}
			}
		}
	// Bersi's weave: a captive bear's swing of the head and shoulders, side to side, never still
	if (UStaticMeshComponent* B = S.Bersi.Get())
	{
		if (bCam && FVector::Dist2D(Cam, S.BersiM) < 900.0)
		{
			S.BersiT += Dt;
			const float Sw = FMath::Sin(S.BersiT * 1.6f);
			B->SetWorldRotation(FRotator(0.f, S.BersiYaw + 9.f * Sw, 2.5f * FMath::Sin(S.BersiT * 3.2f)));
		}
	}
	// the pup: shown while the lure is set; it breathes, lifts its head and cries now and then
	if (UStaticMeshComponent* Pup = S.Pup.Get())
	{
		Pup->SetVisibility(S.bLureArmed || S.bLureSprung);
		if ((S.bLureArmed || S.bLureSprung) && bCam && FVector::Dist2D(Cam, S.PupM) < 600.0)
		{
			S.PupT += Dt;
			Pup->SetWorldRotation(FRotator(-2.5f + 2.5f * FMath::Sin(S.PupT * 0.9f), S.PupYaw + 180.f + 4.f * FMath::Sin(S.PupT * 0.37f), 0.f));
			S.PupCryT -= Dt;
			if (S.PupCryT <= 0.f)
			{
				S.PupCryT = 6.f + 3.f * FMath::Frac(S.PupT * 0.618f);
				DragonStorySfx::SealCry(this, FVector(S.PupM.X, S.PupM.Y, Terrain.HeightAt(S.PupM.X, S.PupM.Y) + 0.4) * DragonUnits::M);
			}
		}
	}
	// snuffed braziers on Ketill's road (the story's count)
	if (S.bKetillNight)
	{
		int32 Out = 0;
		for (const TWeakObjectPtr<ADragonHuntStructure>& Br : S.KetillBraziers)
			if (const ADragonBrazier* B = Cast<ADragonBrazier>(Br.Get())) Out += B->IsLit() ? 0 : 1;
		if (Out != S.KetillSnuffed)
		{
			if (Out > S.KetillSnuffed) UE_LOG(LogDragon, Display, TEXT("[Hunt] ketill: %d of %d braziers on the road dark"), Out, S.KetillBraziers.Num());
			S.KetillSnuffed = Out;
			if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(TEXT("ketill.snuffed")), Out);
		}
	}
}

// --- the per-frame M6b tick, blasts, the story's commands ---------------------------------------------------------------

void UDragonHuntSubsystem::TickM6b(float Dt)
{
	if (!M6b.IsValid() || !M6().bSitesSpawned) return;
	TickSites(Dt);
	TickFalcons(Dt);
	TickBeacons(Dt);
	TickShips(Dt);
	TickTraps(Dt);
	TickWordBoats(Dt);
	TickFootprints(Dt);
	M6().bBlastThisFrame = false;
}

void UDragonHuntSubsystem::NotifyBlastM6b(const FVector& AtM, bool bAirBurst)
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	S.LastBlastM = AtM;
	S.LastBlastS = PlayS;
	S.bBlastThisFrame = true;
	S.Relay.SparkAt(DragonBridge::ToVec3(AtM));
	for (FHuntFrameRec& F : S.Frames)
		if (DragonCore::Hunt::Trap::SparkFrame(F.F, DragonBridge::ToVec3(AtM), DragonCore::Hunt::Trap::FrameParams()))
			UE_LOG(LogDragon, Display, TEXT("[Hunt] the spark jams %s's skein"), *F.Id.ToString());
	for (DragonCore::Hunt::Trap::Hide& Hd : S.Hides)
		if (DragonCore::Hunt::Trap::HideTakesSpark(Hd, DragonBridge::ToVec3(AtM)))
			UE_LOG(LogDragon, Display, TEXT("[Hunt] a wet hide takes the spark at (%.0f, %.0f): it hisses, nothing burns"), AtM.X, AtM.Y);
	(void)bAirBurst;
}

bool UDragonHuntSubsystem::StoryCommandM6b(const FString& Cmd)
{
	if (!M6b.IsValid()) return false;
	FHuntM6b& S = M6();
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (Cmd == TEXT("ketill:night")) { SetKetillNight(true); return true; }
	if (Cmd == TEXT("ketill:day")) { SetKetillNight(false); return true; }
	if (Cmd.StartsWith(TEXT("snuff:"))) { SnuffKetill(FCString::Atoi(*Cmd.Mid(6))); return true; }
	if (Cmd == TEXT("falcon:fonn"))
	{
		// Ragnfríðr casts Fǫnn off her fist at Ylva's shout (where the story has put her: the cast; else the mews)
		FVector From = S.RagnfridrM.IsZero() ? S.MewsM : S.RagnfridrM;
		if (const UDragonSettlementDirector* SDir = UDragonSettlementDirector::Get(this)) { FVector C; if (SDir->GetCastPos(FName(TEXT("npc_ragnfridr")), C)) From = C; }
		LaunchFalcon(FName(TEXT("fonn")), FVector(From.X, From.Y, Terrain.HeightAt(From.X, From.Y) + 1.5), true);
		return true;
	}
	if (Cmd == TEXT("falcon:recall")) { RecallFalcons(); return true; }
	if (Cmd == TEXT("dropnets:on")) { SetDropNets(true); return true; }
	if (Cmd == TEXT("dropnets:off")) { SetDropNets(false); return true; }
	if (Cmd == TEXT("lure:arm")) { ArmLure(true); return true; }
	if (Cmd == TEXT("lure:off")) { ArmLure(false); return true; }
	if (Cmd == TEXT("lure:spring")) { SpringLure(FName(TEXT("story"))); return true; }
	if (Cmd == TEXT("relay:off"))
	{
		S.Relay.ColdAll();
		S.bRelayStory = false;
		return true;
	}
	if (Cmd.StartsWith(TEXT("relay:")))
	{
		S.bRelayStory = true;
		IgniteBeacon(FName(*(TEXT("beacon_") + Cmd.Mid(6))), FName(TEXT("story")));
		return true;
	}
	if (Cmd == TEXT("douse:next"))
	{
		// autoplay: the next post the fire would reach, doused as he would (the spray over it)
		for (int32 i = 0; i < S.Relay.Num(); ++i)
		{
			const auto St = S.Relay.GetState(i).S;
			if (St == DragonCore::Hunt::Beacon::State::Noticing || St == DragonCore::Hunt::Beacon::State::Catching)
			{
				S.Relay.Force(i, DragonCore::Hunt::Beacon::State::Doused);
				if (WS) WS->AddFlag(FName(TEXT("relay.doused")), 1);
				UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: %s doused (autoplay)"), UTF8_TO_TCHAR(S.Relay.GetPost(i).Id.c_str()));
				if (ADragonHearths* Hs = ADragonHearths::Get(this)) Hs->SetBeaconLit(FName(UTF8_TO_TCHAR(S.Relay.GetPost(i).Id.c_str())), false);
				return true;
			}
		}
		return true;
	}
	if (Cmd == TEXT("boats:chase"))
	{
		const ADragonPawn* Pawn = PawnRef.Get();
		const FVector From = S.BoatCrescent.Num() ? S.BoatCrescent[0] : (Pawn ? Pawn->GetPosM() : FVector::ZeroVector);
		LaunchChase(From, 2, 2, FName(TEXT("story")));
		return true;
	}
	if (Cmd == TEXT("boats:home")) { CallBoatsHome(FName(TEXT("story"))); return true; }
	return false;
}

void UDragonHuntSubsystem::DebugM6b(const FString& What)
{
	if (!M6b.IsValid()) return;
	if (What == TEXT("unattended_off")) { bM6bUnattended = false; return; }
	if (What == TEXT("tick_sites")) { if (M6().bSitesSpawned) TickSites(1.f / 30.f); return; }
	StoryCommandM6b(What);
}

bool UDragonHuntSubsystem::GetM6bPoint(FName What, FVector& OutM) const
{
	if (!M6b.IsValid()) return false;
	const FHuntM6b& S = M6();
	const FString W = What.ToString();
	auto G = [this](const FVector& P) { return FVector(P.X, P.Y, Terrain.HeightAt(P.X, P.Y)); };
	if (W == TEXT("pit")) OutM = G(S.KetillC);
	else if (W == TEXT("rim")) OutM = G(S.RimNneM);
	else if (W == TEXT("great_mew")) OutM = G(S.GreatMewM);
	else if (W == TEXT("mews")) OutM = G(S.MewsM);
	else if (W == TEXT("bear_pen")) OutM = G(S.BearPenM);
	else if (W == TEXT("hall")) OutM = G(S.HallDoorM);
	else if (W == TEXT("ylva")) OutM = G(S.YlvaM);
	else if (W == TEXT("ragnfridr")) OutM = G(S.RagnfridrM);
	else if (W == TEXT("bay")) OutM = G(S.BayM);
	else if (W == TEXT("pup")) OutM = G(S.PupM);
	else if (W == TEXT("ring")) OutM = DragonBridge::ToFVector(S.Ring.Centre);
	else if (W == TEXT("skerries")) OutM = FVector(S.SkerriesM.X, S.SkerriesM.Y, 0.0);
	else if (W == TEXT("croft")) OutM = G(S.CroftM);
	else if (W.StartsWith(TEXT("frame")) && S.Frames.IsValidIndex(FCString::Atoi(*W.Mid(5)))) OutM = DragonBridge::ToFVector(S.Frames[FCString::Atoi(*W.Mid(5))].F.Pos);
	else if (W == TEXT("road0") && S.SpiralRoad.Num()) OutM = G(S.SpiralRoad[0]);
	else if (W == TEXT("road1") && S.SpiralRoad.Num()) OutM = G(S.SpiralRoad.Last());
	else if (W == TEXT("chart"))
	{
		for (const TWeakObjectPtr<ADragonHuntStructure>& St : Structures)
			if (const ADragonHuntStructure* A = St.Get()) if (A->GetDef().Id == FName(TEXT("ketill_stickchart"))) { OutM = A->GetDef().PosM; return true; }
		return false;
	}
	else return false;
	return true;
}

const TArray<FVector>& UDragonHuntSubsystem::GetKetillRoad() const
{
	static const TArray<FVector> None;
	return M6b.IsValid() ? M6().SpiralRoad : None;
}

int32 UDragonHuntSubsystem::DebugSpawnShip(uint8 Kind, const FVector& AtM, float YawRad)
{
	if (!M6b.IsValid()) return INDEX_NONE;
	return SpawnShip((DragonCore::Hunt::Ship::Kind)Kind, FName(TEXT("moored")), AtM, YawRad);
}

void UDragonHuntSubsystem::DebugPoseFalcon(FName Id, const FVector& PosM, const FVector& VelM, float Bank, float Dt)
{
	if (!M6b.IsValid()) return;
	FHuntM6b& S = M6();
	int32 I = S.Falcons.IndexOfByPredicate([Id](const FHuntFalconRec& F) { return F.Id == Id; });
	if (I == INDEX_NONE) I = LaunchFalcon(Id, PosM, false);
	if (!S.Falcons.IsValidIndex(I)) return;
	FHuntFalconRec& F = S.Falcons[I];
	F.Mind.Pos = DragonBridge::ToVec3(PosM);
	F.Mind.Vel = DragonBridge::ToVec3(VelM);
	F.Mind.M = DragonCore::Hunt::Falcon::Mode::Mark;
	if (ADragonFalcon* A = F.Actor.Get())
	{
		ADragonFalcon::FPose P;
		P.PosM = PosM;
		P.VelM = VelM;
		P.Bank = Bank;
		P.bFlap = VelM.Z > 0.5;
		A->ApplyPose(P, Dt);
	}
}

void UDragonHuntSubsystem::DebugBeacon(FName PostId, int32 State)
{
	if (!M6b.IsValid() || !M6().bRelayLoaded) return;
	FHuntM6b& S = M6();
	const int32 I = S.Relay.Find(DragonBridge::ToStd(PostId));
	if (I < 0) return;
	S.Relay.Force(I, (DragonCore::Hunt::Beacon::State)FMath::Clamp(State, 0, 4));
	const std::string& Pid = S.Relay.GetPost(I).Id;
	const FName Hid = Pid == "beacon_varpa" ? FName(TEXT("cairn_varpa")) : Pid == "beacon_hagey" ? FName(TEXT("cairn_hagey")) : PostId;
	if (ADragonHearths* Hs = ADragonHearths::Get(this)) Hs->SetBeaconLit(Hid, State == 2 || State == 3);
}
