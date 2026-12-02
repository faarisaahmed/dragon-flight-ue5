#include "DragonSense.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonPawn.h"
#include "UI/DragonInput.h"
#include "Core/DragonScentCore.h"
#include "Components/PostProcessComponent.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "ProceduralMeshComponent.h"

// Sense mode (IMPL_M6 §4). See DragonSense.h.

namespace
{
	const TCHAR* SenseGlowPath = TEXT("/Game/World/Materials/M_FxGlow.M_FxGlow");
	constexpr float SenseMaxSpeed = 40.f;           // m/s: faster and the nose cannot keep up
	constexpr float SensePeopleR = 500.f, SenseHoundR = 700.f, SenseNearR = 60.f;
	constexpr float SenseLineR = 420.f;             // his own line drawn within this
	constexpr float SenseFanR = 120.f, SenseFanLen = 30.f;
	constexpr int32 SenseHistN = 24;

	FAutoConsoleCommandWithWorldAndArgs GSense(TEXT("Hunt.Sense"), TEXT("Hunt.Sense 0|1: force sense mode (shots, debugging)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			if (UDragonSenseSubsystem* S = UDragonSenseSubsystem::Get(World)) S->SetForced(Args.Num() == 0 || FCString::Atoi(*Args[0]) != 0);
		}));

	/** A strip along Pts (metres) as two crossed quads per segment (flat and upright), into the arrays. */
	void AddStrip(const TArray<FVector>& Pts, const TArray<float>& Alpha, float HalfW, float Lift, TArray<FVector>& V, TArray<int32>& Tri, TArray<FVector2D>& UV,
		TArray<FLinearColor>& Col, const FLinearColor& Tint)
	{
		for (int32 i = 0; i + 1 < Pts.Num(); ++i)
		{
			const FVector A = Pts[i] + FVector(0.0, 0.0, Lift), B = Pts[i + 1] + FVector(0.0, 0.0, Lift);
			FVector D = B - A;
			D.Z = 0.0;
			if (D.SizeSquared() < 1e-4) continue;
			D.Normalize();
			const FVector Side(-D.Y, D.X, 0.0);
			const float AA = Alpha.IsValidIndex(i) ? Alpha[i] : 1.f, AB = Alpha.IsValidIndex(i + 1) ? Alpha[i + 1] : AA;
			for (int32 Pass = 0; Pass < 2; ++Pass)
			{
				const FVector Off = Pass == 0 ? Side * HalfW : FVector(0.0, 0.0, HalfW);
				const int32 Base = V.Num();
				V.Add((A - Off) * DragonUnits::M); V.Add((A + Off) * DragonUnits::M);
				V.Add((B - Off) * DragonUnits::M); V.Add((B + Off) * DragonUnits::M);
				UV.Add(FVector2D(0.5, 0.0)); UV.Add(FVector2D(0.5, 1.0)); UV.Add(FVector2D(0.5, 0.0)); UV.Add(FVector2D(0.5, 1.0));
				Col.Add(Tint * AA); Col.Add(Tint * AA); Col.Add(Tint * AB); Col.Add(Tint * AB);
				Tri.Append({ Base, Base + 1, Base + 2, Base + 1, Base + 3, Base + 2 });
			}
		}
	}
}

UDragonSenseSubsystem* UDragonSenseSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* W = WorldContext ? WorldContext->GetWorld() : nullptr;
	return W ? W->GetSubsystem<UDragonSenseSubsystem>() : nullptr;
}

bool UDragonSenseSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	const UWorld* W = Cast<UWorld>(Outer);
	return W && (W->WorldType == EWorldType::Game || W->WorldType == EWorldType::PIE);
}

void UDragonSenseSubsystem::Deinitialize()
{
	if (Holder) Holder->Destroy();
	Holder = nullptr;
	Super::Deinitialize();
}

TStatId UDragonSenseSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonSenseSubsystem, STATGROUP_Tickables);
}

void UDragonSenseSubsystem::Ensure()
{
	if (Holder) return;
	UWorld* W = GetWorld();
	if (!W) return;
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	Holder = W->SpawnActor<AActor>(AActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
	if (!Holder) return;
	USceneComponent* Root = NewObject<USceneComponent>(Holder, TEXT("Root"));
	Holder->SetRootComponent(Root);
	Root->RegisterComponent();
	Post = NewObject<UPostProcessComponent>(Holder, TEXT("SensePost"));
	Post->bUnbound = true;
	Post->BlendWeight = 0.f;
	Post->Priority = 5.f;
	FPostProcessSettings& S = Post->Settings;
	S.bOverride_ColorSaturation = true;
	S.ColorSaturation = FVector4(0.3, 0.3, 0.32, 1.0);
	S.bOverride_ColorGain = true;
	S.ColorGain = FVector4(0.92, 0.97, 1.06, 1.0);
	S.bOverride_VignetteIntensity = true;
	S.VignetteIntensity = 0.85f;
	S.bOverride_ColorContrast = true;
	S.ColorContrast = FVector4(1.08, 1.08, 1.08, 1.0);
	Post->SetupAttachment(Root);
	Post->RegisterComponent();
	Ribbons = NewObject<UProceduralMeshComponent>(Holder, TEXT("SenseRibbons"));
	Ribbons->SetupAttachment(Root);
	Ribbons->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Ribbons->SetCastShadow(false);
	Ribbons->bUseAsyncCooking = false;
	Ribbons->RegisterComponent();
	if (UMaterialInterface* Glow = LoadObject<UMaterialInterface>(nullptr, SenseGlowPath))
	{
		// 0 his line (ochre), 1 people (woad), 2 hounds (madder), 3 fans calm, 4 fans suspicious, 5 fans alert
		const FLinearColor Tints[6] = { FLinearColor(1.0f, 0.72f, 0.32f), FLinearColor(0.35f, 0.55f, 1.0f), FLinearColor(1.0f, 0.28f, 0.2f),
			FLinearColor(0.85f, 0.85f, 0.8f), FLinearColor(1.0f, 0.65f, 0.15f), FLinearColor(1.0f, 0.18f, 0.12f) };
		for (int32 i = 0; i < 6; ++i)
		{
			UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(Glow, Holder);
			M->SetVectorParameterValue(TEXT("Colour"), Tints[i] * 0.9f);
			M->SetScalarParameterValue(TEXT("Seed"), 0.37f * i);
			Mats.Add(M);
		}
	}
	else UE_LOG(LogDragon, Warning, TEXT("[Sense] no %s: sense mode draws no ribbons"), SenseGlowPath);
}

void UDragonSenseSubsystem::Tick(float DeltaTime)
{
	UWorld* W = GetWorld();
	if (!W || W->IsPaused()) return;
	const float Dt = FMath::Clamp(DeltaTime, 0.f, 0.25f);
	Clock += Dt;
	APlayerController* PC = W->GetFirstPlayerController();
	const ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	if (!Pawn) return;
	static const bool bCmd = FParse::Param(FCommandLine::Get(), TEXT("HuntSense"));
	const bool bHeld = FDragonActions::Get().Down(PC, EDragonAction::Sense);
	const bool bSlow = Pawn->IsGrounded() || Pawn->GetSpeedMS() < SenseMaxSpeed;
	bWanted = bForced || bCmd || (bHeld && bSlow && !Pawn->IsCaptive());
	const FVector DragonM = Pawn->GetPosM();
	SampleTrails(Dt, DragonM);
	const float Prev = Blend;
	Blend = FMath::Clamp(Blend + (bWanted ? Dt : -Dt) / 0.25f, 0.f, 1.f);
	if (Blend <= 0.f && Prev <= 0.f) return;
	Ensure();
	if (!Holder) return;
	if (Post) Post->BlendWeight = Blend;
	for (UMaterialInstanceDynamic* M : Mats) if (M) M->SetScalarParameterValue(TEXT("Fade"), 0.85f * Blend);
	RefreshT -= Dt;
	if (Blend > 0.f && RefreshT <= 0.f) { RefreshT = 0.2f; Rebuild(DragonM); }
	if (Ribbons) Ribbons->SetVisibility(Blend > 0.f);
	if (Blend <= 0.f && Prev > 0.f && Ribbons) Ribbons->ClearAllMeshSections();
	if (bWanted && Prev <= 0.f) UE_LOG(LogDragon, Log, TEXT("[Sense] on at (%.0f, %.0f)"), DragonM.X, DragonM.Y);
}

void UDragonSenseSubsystem::SampleTrails(float Dt, const FVector& DragonM)
{
	SampleT -= Dt;
	if (SampleT > 0.f) return;
	SampleT = 0.5f;
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	if (!Hunt) return;
	auto Push = [&](FName Id, const FVector& P, bool bHound)
	{
		if (FVector::Dist2D(P, DragonM) > 900.0) return;
		FTrailHist& H = Hist.FindOrAdd(Id);
		H.bHound = bHound;
		H.LastSeen = Clock;
		if (H.Pts.Num() == 0 || FVector::Dist2D(H.Pts.Last(), P) > 0.8) H.Pts.Add(P);
		if (H.Pts.Num() > SenseHistN) H.Pts.RemoveAt(0, H.Pts.Num() - SenseHistN, EAllowShrinking::No);
	};
	for (const FHuntPerson& P : Hunt->GetPeople()) if (!P.bInside) Push(P.Id, P.PosM, false);
	TArray<UDragonHuntSubsystem::FHoundView> Hs;
	Hunt->GetHounds(Hs);
	for (const UDragonHuntSubsystem::FHoundView& H : Hs) Push(H.Name, H.PosM, true);
	FVector G;
	if (Hunt->GetHandler(G)) Push(FName(TEXT("npc_gauti")), G, false);
	for (auto It = Hist.CreateIterator(); It; ++It) if (Clock - It.Value().LastSeen > 30.0) It.RemoveCurrent();
}

void UDragonSenseSubsystem::Rebuild(const FVector& DragonM)
{
	if (!Ribbons) return;
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	Ribbons->ClearAllMeshSections();
	NLine = NPeople = NHounds = NFans = 0;
	if (!Hunt || Mats.Num() < 6) return;
	TArray<FVector> V; TArray<int32> Tri; TArray<FVector2D> UV; TArray<FLinearColor> Col;
	auto Flush = [&](int32 Section, int32 Mat)
	{
		if (Tri.Num())
		{
			Ribbons->CreateMeshSection_LinearColor(Section, V, Tri, TArray<FVector>(), UV, Col, TArray<FProcMeshTangent>(), false);
			Ribbons->SetMaterial(Section, Mats[Mat]);
		}
		V.Reset(); Tri.Reset(); UV.Reset(); Col.Reset();
	};

	// 0: his own line (what the hounds have to follow), freshest brightest, a run broken where it broke
	{
		std::vector<DragonCore::Hunt::Scent::RibbonPoint> R;
		DragonCore::Hunt::Scent::Ribbon(Hunt->GetScent(), Hunt->GameHoursNow(), Hunt->GetRain01(), SenseLineR, DragonBridge::ToVec3(DragonM), R);
		TArray<FVector> Run; TArray<float> Al;
		auto EndRun = [&]() { if (Run.Num() >= 2) AddStrip(Run, Al, 0.8f, 0.6f, V, Tri, UV, Col, FLinearColor::White); Run.Reset(); Al.Reset(); };
		for (const auto& P : R)
		{
			if (P.bStart) EndRun();
			Run.Add(DragonBridge::ToFVector(P.Pos));
			Al.Add(P.Alpha);
			++NLine;
		}
		EndRun();
		Flush(0, 0);
	}
	// 1, 2: people and hounds upwind (the wind carries their scent to him), or near
	float WindS = 0.f;
	const FVector WindTo = Hunt->GetWindToM(&WindS);
	for (int32 Pass = 0; Pass < 2; ++Pass)
	{
		const bool bHounds = Pass == 1;
		for (const auto& KV : Hist)
		{
			const FTrailHist& H = KV.Value;
			if (H.bHound != bHounds || H.Pts.Num() < 2) continue;
			const FVector Now = H.Pts.Last();
			const bool bIn = DragonCore::Hunt::Scent::InScentCone(DragonBridge::ToVec3(DragonM), DragonBridge::ToVec3(Now), DragonBridge::ToVec3(WindTo), WindS,
				SenseNearR, bHounds ? SenseHoundR : SensePeopleR);
			if (!bIn) continue;
			TArray<float> Al;
			for (int32 i = 0; i < H.Pts.Num(); ++i) Al.Add(0.25f + 0.75f * (float)i / (H.Pts.Num() - 1));
			AddStrip(H.Pts, Al, bHounds ? 0.3f : 0.35f, bHounds ? 0.45f : 1.0f, V, Tri, UV, Col, FLinearColor::White);
			if (bHounds) ++NHounds; else ++NPeople;
		}
		Flush(1 + Pass, 1 + Pass);
	}
	// 3-5: vision fans of the hood-men near him, by how much they have him
	for (int32 Level = 0; Level < 3; ++Level)
	{
		for (const FHuntPerson& P : Hunt->GetPeople())
		{
			if (P.bInside || !P.IsStanding() || FVector::Dist2D(P.PosM, DragonM) > SenseFanR) continue;
			const int32 L = P.Mind.St == EHuntState::Alert ? 2 : (P.Mind.Aware >= 0.3 ? 1 : 0);
			if (L != Level) continue;
			const FVector Apex = P.PosM + FVector(0.0, 0.0, 0.25);
			const int32 Base = V.Num();
			V.Add(Apex * DragonUnits::M); UV.Add(FVector2D(0.5, 0.5)); Col.Add(FLinearColor::White);
			const int32 Seg = 8;
			const float Half = FMath::DegreesToRadians(P.Mind.St == EHuntState::Calm ? 49.f : 63.f);
			for (int32 s = 0; s <= Seg; ++s)
			{
				const float A = P.HeadYawRad - Half + 2.f * Half * s / Seg;
				const FVector Rim = Apex + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * SenseFanLen;
				V.Add(FVector(Rim.X, Rim.Y, Hunt->GetTerrain().HeightAt(Rim.X, Rim.Y) + 0.25) * DragonUnits::M);
				UV.Add(FVector2D(0.5 + 0.5 * FMath::Cos(A - P.HeadYawRad), 0.5 + 0.5 * FMath::Sin(A - P.HeadYawRad)));
				Col.Add(FLinearColor::White);
				if (s > 0) Tri.Append({ Base, Base + s, Base + s + 1 });
			}
			++NFans;
		}
		Flush(3 + Level, 3 + Level);
	}
}
