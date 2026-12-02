#include "DragonVillage.h"
#include "DragonFlight.h"
#include "DragonWorldSubsystem.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/GameInstance.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

ADragonVillage::ADragonVillage()
{
	PrimaryActorTick.bCanEverTick = false;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;
}

TMap<FString, TArray<UStaticMesh*>> ADragonVillage::LoadKit(TMap<FString, UStaticMesh*>* OutByName) const
{
	// Known names, loaded directly (the asset registry can be stale in an editor -game run, and
	// direct paths behave the same cooked): <KitPath>/<name>/<name>/StaticMeshes/<name>, as the
	// builder's Interchange import lays them out, with <KitPath>/<name>/<name> as a fallback.
	TMap<FString, TArray<UStaticMesh*>> Kit;
	static const TCHAR* Kinds[] = { TEXT("cottage"), TEXT("turf"), TEXT("longhouse"), TEXT("hallhouse"), TEXT("tall"), TEXT("shed"), TEXT("stilt"), TEXT("square"),
		// M3: the Norse kit (Tools/VillageKit/kit_norse.py)
		TEXT("cairn"), TEXT("blackhouse"), TEXT("bothy"), TEXT("ropewalk"), TEXT("netrack"), TEXT("mew"), TEXT("slingframe"), TEXT("stickhall"),
		TEXT("naust"), TEXT("austrvarda"), TEXT("garth"), TEXT("deedpost"),
		// M3 round 1: the turf longhouse (bow-sided, drystone and turf) that replaces the old log cabins
		TEXT("turfhouse"),
		// M3 round 2: the harbour's shore band (beached færings, the stone jetty)
		TEXT("faering"), TEXT("jetty") };
	static const TCHAR* Variants[] = { TEXT("a"), TEXT("b"), TEXT("c"), TEXT("d") };
	for (const TCHAR* K : Kinds)
		for (const TCHAR* V : Variants)
		{
			const FString N = FString::Printf(TEXT("%s_%s"), K, V);
			UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s/%s/%s/StaticMeshes/%s.%s"), *KitPath, *N, *N, *N, *N), nullptr, LOAD_NoWarn | LOAD_Quiet);
			if (!M) M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s/%s/%s.%s"), *KitPath, *N, *N, *N), nullptr, LOAD_NoWarn | LOAD_Quiet);
			if (M) { Kit.FindOrAdd(K).Add(M); if (OutByName) OutByName->Add(N, M); }
		}
	return Kit;
}

void ADragonVillage::BeginPlay()
{
	Super::BeginPlay();
	const UDragonWorldSubsystem* W = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const TSharedPtr<FJsonObject> J = W ? W->GetJson() : nullptr;
	const TArray<TSharedPtr<FJsonValue>>* Plots = nullptr;
	if (!J || !J->TryGetArrayField(TEXT("village"), Plots)) { UE_LOG(LogDragon, Display, TEXT("Village: no plots")); return; }

	TMap<FString, UStaticMesh*> ByName;
	const TMap<FString, TArray<UStaticMesh*>> Kit = LoadKit(&ByName);
	if (Kit.Num() == 0) { UE_LOG(LogDragon, Display, TEXT("Village: no kit under %s"), *KitPath); return; }
	// Kinds the kit might not have yet fall back to the nearest thing it does.
	auto Resolve = [&](const FString& Kind) -> const TArray<UStaticMesh*>*
	{
		static const TMap<FString, TArray<FString>> Fallback = {
			{ TEXT("stilt"), { TEXT("cottage") } }, { TEXT("tall"), { TEXT("cottage") } }, { TEXT("turf"), { TEXT("cottage") } },
			{ TEXT("hallhouse"), { TEXT("longhouse") } }, { TEXT("longhouse"), { TEXT("hallhouse"), TEXT("cottage") } },
			{ TEXT("shed"), { TEXT("cottage") } }, { TEXT("cottage"), { TEXT("turf"), TEXT("longhouse") } },
			{ TEXT("blackhouse"), { TEXT("turf") } }, { TEXT("turfhouse"), { TEXT("blackhouse"), TEXT("turf") } }, { TEXT("bothy"), { TEXT("turf") } }, { TEXT("naust"), { TEXT("shed") } } };
		if (const TArray<UStaticMesh*>* M = Kit.Find(Kind)) return M;
		if (const TArray<FString>* F = Fallback.Find(Kind))
			for (const FString& K : *F) if (const TArray<UStaticMesh*>* M = Kit.Find(K)) return M;
		return nullptr;
	};

	TMap<UStaticMesh*, TArray<FTransform>> ByMesh;
	int32 Index = 0;
	for (const TSharedPtr<FJsonValue>& V : *Plots)
	{
		const TSharedPtr<FJsonObject> P = V->AsObject();
		if (!P) continue;
		const FString Kind = P->GetStringField(TEXT("kind")).ToLower();
		const TArray<UStaticMesh*>* Meshes = Resolve(Kind);
		++Index;
		// M3: a plot may name its mesh (Austrvarða, Fjallskáli's hall); else the kind's variant by index.
		FString MeshName;
		UStaticMesh* Named = P->TryGetStringField(TEXT("mesh"), MeshName) ? ByName.FindRef(MeshName) : nullptr;
		double Sink = SinkM; P->TryGetNumberField(TEXT("sink"), Sink);
		if (!Named && (!Meshes || Meshes->Num() == 0)) continue;
		// web (x, y-up, z) metres -> UE (X = x, Y = z, Z = y) centimetres; the axis swap mirrors,
		// so a web yaw (about +Y, counter-clockwise from above) is a negative UE yaw.
		const double X = P->GetNumberField(TEXT("x")) * 100.0, Y = P->GetNumberField(TEXT("z")) * 100.0;
		const double H = P->GetNumberField(TEXT("h"));
		const double YawDeg = -FMath::RadiansToDegrees(P->GetNumberField(TEXT("yaw"))) + YawOffsetDeg;
		double S = 1.0; P->TryGetNumberField(TEXT("s"), S);
		UStaticMesh* Mesh = Named ? Named : (*Meshes)[(Index * 7919) % Meshes->Num()];
		ByMesh.FindOrAdd(Mesh).Add(FTransform(FRotator(0.0, YawDeg, 0.0), FVector(X, Y, (H - Sink) * 100.0), FVector(S)));
	}

	for (TPair<UStaticMesh*, TArray<FTransform>>& It : ByMesh)
	{
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this, NAME_None);
		C->SetStaticMesh(It.Key);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		C->AddInstances(It.Value, false, true);
		Parts.Add(C);
		Placed += It.Value.Num();
	}
	// (M3 round 2) -VillageSlotColours: every material slot a flat colour by its index (M_VillageSurface's
	// UseBaseTex 0 + Tint), to see which slot is which on the kit; the slot names go to the log once.
	if (FParse::Param(FCommandLine::Get(), TEXT("VillageSlotColours")))
	{
		static const FLinearColor Palette[] = { FLinearColor(0.8f, 0.1f, 0.1f), FLinearColor(0.1f, 0.7f, 0.1f), FLinearColor(0.1f, 0.2f, 0.9f),
			FLinearColor(0.9f, 0.8f, 0.1f), FLinearColor(0.8f, 0.1f, 0.8f), FLinearColor(0.1f, 0.8f, 0.8f), FLinearColor(0.9f, 0.5f, 0.1f),
			FLinearColor(0.5f, 0.5f, 0.5f), FLinearColor(0.95f, 0.95f, 0.95f), FLinearColor(0.05f, 0.05f, 0.05f), FLinearColor(0.4f, 0.2f, 0.05f) };
		TSet<FString> Logged;
		for (UInstancedStaticMeshComponent* C : Parts)
		{
			UStaticMesh* SM = C ? C->GetStaticMesh() : nullptr;
			if (!SM) continue;
			for (int32 m = 0; m < C->GetNumMaterials(); ++m)
			{
				UMaterialInstanceDynamic* MID = C->CreateDynamicMaterialInstance(m);
				if (!MID) continue;
				MID->SetScalarParameterValue(TEXT("UseBaseTex"), 0.f);
				MID->SetVectorParameterValue(TEXT("Tint"), Palette[m % UE_ARRAY_COUNT(Palette)]);
				const FString Key = SM->GetName() + TEXT(":") + FString::FromInt(m);
				if (!Logged.Contains(Key))
				{
					Logged.Add(Key);
					const TArray<FStaticMaterial>& Mats = SM->GetStaticMaterials();
					UE_LOG(LogDragon, Display, TEXT("Village slot colours: %s slot %d %s -> colour %d (%s)"), *SM->GetName(), m,
						Mats.IsValidIndex(m) ? *Mats[m].MaterialSlotName.ToString() : TEXT("?"), m % (int32)UE_ARRAY_COUNT(Palette),
						C->GetMaterial(m) && C->GetMaterial(m)->GetMaterial() ? *C->GetMaterial(m)->GetMaterial()->GetName() : TEXT("-"));
				}
			}
		}
	}
	UE_LOG(LogDragon, Display, TEXT("Village: %d buildings from %d plots, %d kinds in the kit"), Placed, Plots->Num(), Kit.Num());
}
