#include "DragonFlock.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonForageSubsystem.h"
#include "DragonFX.h"
#include "DragonHoard.h"
#include "DragonPawn.h"
#include "DragonWake.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonForageCore.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "Misc/Parse.h"
#include "HAL/IConsoleManager.h"

// The flocks (DragonFlock.h; Docs/Design/IMPL_M4.md §11.1).

namespace
{
	namespace DFl = DragonCore::Flock;
	constexpr double M = 100.0;
	// Debug: draw every bird and fish this many times life size (finding them in a frame).
	TAutoConsoleVariable<float> CVarFlockScale(TEXT("DF.FlockScale"), 1.f, TEXT("Debug: draw the flocks' birds and fish this many times life size."));

	struct FFlockHeights final : public DragonCore::Lift::HeightQuery
	{
		const UDragonWorldSubsystem* W = nullptr;
		explicit FFlockHeights(const UDragonWorldSubsystem* InW) : W(InW) {}
		double HeightAt(double X, double Y) const override { return W ? W->HeightAt(X * M, Y * M) / M : -100.0; }
	};

	/** Species.json: Data/Wildlife (editor and -game runs: the source wins), else the packaged copy in Content/WorldData. */
	bool Flocks_ReadSpecies(DragonCore::Json& Out, FString& OutPath)
	{
		for (const FString& P : { FPaths::ProjectDir() / TEXT("Data/Wildlife/Species.json"), FPaths::ProjectContentDir() / TEXT("WorldData/Species.json") })
		{
			std::string Text, Err;
			if (!DragonBridge::ReadFileUtf8(FPaths::ConvertRelativePathToFull(P), Text)) continue;
			OutPath = P;
			if (DragonCore::Json::Parse(Text, Out, &Err)) return true;
			UE_LOG(LogDragon, Warning, TEXT("[Flock] %s: %s"), *P, *DragonBridge::ToF(Err));
			return false;
		}
		return false;
	}

	UStaticMesh* Flocks_Mesh(const TCHAR* Name) { return DragonHoard::LoadKitMesh(TEXT("/Game/World/Wildlife"), Name); }

	uint32 Flocks_Seed(const FString& Id) { return DragonCore::Forage::Hash(DragonBridge::ToStd(Id)) | 1u; }

	FTransform Flocks_Body(const DFl::Pose& P, double Scale)
	{
		return FTransform(FRotator(P.PitchDeg, P.YawDeg, P.RollDeg), FVector(P.P.X, P.P.Y, P.P.Z) * M, FVector(Scale * CVarFlockScale.GetValueOnGameThread()));
	}

	/** A wing at the shoulder: lifted by the stroke (roll), swept back by the fold (yaw). Left wing at UE -Y. */
	FTransform Flocks_Wing(const FTransform& Body, const DFl::Pose& P, const FVector& ShoulderM, bool bLeft)
	{
		const double Side = bLeft ? -1.0 : 1.0;
		const FVector At(ShoulderM.X * M, Side * ShoulderM.Y * M, ShoulderM.Z * M);
		const FRotator R(0.0, bLeft ? -P.SweepDeg : P.SweepDeg, bLeft ? P.WingDeg : -P.WingDeg);
		return FTransform(R, At) * Body;
	}
}

ADragonFlocks::ADragonFlocks()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostPhysics;   // after the pawn moved this frame
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

bool ADragonFlocks::IsDisabled() { return FParse::Param(FCommandLine::Get(), TEXT("NoFlocks")); }

ADragonFlocks* ADragonFlocks::Get(const UObject* WorldContext)
{
	UWorld* W = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!W) return nullptr;
	TActorIterator<ADragonFlocks> It(W);
	return It ? *It : nullptr;
}

void ADragonFlocks::BeginPlay()
{
	Super::BeginPlay();
	bTelemetry = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));
	float DebugScale = 1.f;
	if (FParse::Value(FCommandLine::Get(), TEXT("FlockScale="), DebugScale)) CVarFlockScale->Set(DebugScale);
	DragonCore::Json J;
	FString Path;
	if (!Flocks_ReadSpecies(J, Path))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Flock] no Species.json (Data/Wildlife or Content/WorldData): no flocks"));
		SetActorTickEnabled(false);
		return;
	}
	std::string Err;
	if (!DFl::LoadSpecies(J, Species, &Err)) UE_LOG(LogDragon, Warning, TEXT("[Flock] %s: %s"), *Path, *DragonBridge::ToF(Err));
	Gannet = DFl::FindSpecies(Species, "gannet");
	Kittiwake = DFl::FindSpecies(Species, "kittiwake");
	Herring = DFl::FindSpecies(Species, "herring");
	const DragonCore::Json& G = J.Get("groups");
	SimRadiusM = G.Num("simRadiusM", SimRadiusM);
	ShowRadiusM = G.Num("showRadiusM", ShowRadiusM);
	for (const DragonCore::Json* S : { &J.Get("species") })
		for (size_t i = 0; i < S->Size(); ++i)
		{
			const DragonCore::Json& E = S->At(i);
			const DragonCore::Json& Sh = E.Get("shoulderM");
			if (Sh.Size() == 3)
			{
				const FVector V(Sh.At(0).AsNumber(), Sh.At(1).AsNumber(), Sh.At(2).AsNumber());
				if (E.Str("id") == "gannet") GannetShoulderM = V;
				else if (E.Str("id") == "kittiwake") KittiShoulderM = V;
			}
		}
	LoadMeshes();
}

UInstancedStaticMeshComponent* ADragonFlocks::MakeIsm(const TCHAR* Name, UStaticMesh* Mesh)
{
	if (!Mesh) return nullptr;
	UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this, Name, RF_Transient);
	C->SetStaticMesh(Mesh);
	C->SetMobility(EComponentMobility::Movable);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetCastShadow(false);
	C->SetCanEverAffectNavigation(false);
	C->SetupAttachment(RootComponent);
	C->RegisterComponent();
	return C;
}

void ADragonFlocks::LoadMeshes()
{
	GannetBody = MakeIsm(TEXT("GannetBody"), Flocks_Mesh(TEXT("gannet_body")));
	GannetWingL = MakeIsm(TEXT("GannetWingL"), Flocks_Mesh(TEXT("gannet_wing_l")));
	GannetWingR = MakeIsm(TEXT("GannetWingR"), Flocks_Mesh(TEXT("gannet_wing_r")));
	KittiBody = MakeIsm(TEXT("KittiBody"), Flocks_Mesh(TEXT("kittiwake_body")));
	KittiWingL = MakeIsm(TEXT("KittiWingL"), Flocks_Mesh(TEXT("kittiwake_wing_l")));
	KittiWingR = MakeIsm(TEXT("KittiWingR"), Flocks_Mesh(TEXT("kittiwake_wing_r")));
	HerringBody = MakeIsm(TEXT("HerringBody"), Flocks_Mesh(TEXT("herring_body")));
	if (!GannetBody || !KittiBody || !HerringBody)
		UE_LOG(LogDragon, Warning, TEXT("[Flock] the wildlife kit is not imported (Tools/mini.sh animal-assets, then builder X -AnimalKitOnly): gannet=%d kittiwake=%d herring=%d"),
			GannetBody ? 1 : 0, KittiBody ? 1 : 0, HerringBody ? 1 : 0);
}

bool ADragonFlocks::TryBuild()
{
	UGameInstance* GI = GetGameInstance();
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	UDragonForageSubsystem* Forage = UDragonForageSubsystem::Get(this);
	if (!W || !W->IsLoaded() || !Forage || Forage->NumShoals() == 0) return false;
	const double T0 = FPlatformTime::Seconds();
	DragonCore::Json J;
	FString Path;
	Flocks_ReadSpecies(J, Path);
	const DragonCore::Json& G = J.Get("groups");
	int32 NGannet = 0, NHerring = 0, NKitti = 0;

	// A raft and a school on every shoal.
	if (Gannet && Herring)
	{
		const DragonCore::Json& RJ = G.Get("raft");
		const DragonCore::Json& SJ = G.Get("school");
		for (int32 i = 0; i < Forage->NumShoals(); ++i)
		{
			FRaftGroup& R = Rafts.AddDefaulted_GetRef();
			R.Shoal = Forage->GetShoalId(i);
			R.ShoalIndex = i;
			const bool bBig = R.Shoal == FName(TEXT("shoal_sildargrunn"));
			const FVector C = Forage->GetShoalPosM(i);
			const double Rad = Forage->GetShoalRadiusM(i);
			const int32 NG = (int32)(bBig ? RJ.Int("countSildargrunn", 60) : RJ.Int("count", 24));
			const int32 NF = (int32)(bBig ? SJ.Int("countSildargrunn", 320) : SJ.Int("count", 180));
			R.Sim.Build(*Gannet, NG, DragonBridge::ToVec3(C), Rad, Flocks_Seed(R.Shoal.ToString()));
			R.Fish.Build(*Herring, NF, DragonBridge::ToVec3(C), Rad, Flocks_Seed(R.Shoal.ToString() + TEXT("_fish")));
			NGannet += NG;
			NHerring += NF;
		}
	}
	// Colonies on the sea cliffs of the named islands.
	if (Kittiwake)
	{
		const FFlockHeights H(W);
		const DragonCore::Json& CL = G.Get("colonies");
		for (size_t c = 0; c < CL.Size(); ++c)
		{
			const DragonCore::Json& E = CL.At(c);
			const FName Isle(*DragonBridge::ToF(E.Str("isle")));
			const FDragonIsland* Found = nullptr;
			for (const FDragonIsland& I : W->GetIslands()) if (I.Id == Isle) { Found = &I; break; }
			if (!Found) { UE_LOG(LogDragon, Warning, TEXT("[Flock] colony island %s not in World.json"), *Isle.ToString()); continue; }
			std::vector<DFl::CliffSite> Sites;
			DFl::FindSeaCliffs(H, Found->Centre.X / M, Found->Centre.Y / M, Found->Radius / M, (int)E.Int("sites", 1), 400.0, 30.0, Sites);
			if (Sites.empty()) { UE_LOG(LogDragon, Warning, TEXT("[Flock] no sea cliff on %s"), *Isle.ToString()); continue; }
			for (size_t s = 0; s < Sites.size(); ++s)
			{
				FColonyGroup& Cg = Colonies.AddDefaulted_GetRef();
				Cg.Id = FName(*FString::Printf(TEXT("colony_%s_%d"), *Isle.ToString().Replace(TEXT("isle_"), TEXT("")), (int32)s + 1));
				Cg.Isle = Isle;
				std::vector<DFl::Nest> Nests;
				const int32 Want = (int32)E.Int("count", Kittiwake->Count);
				DFl::NestsOnFace(H, Sites[s], Want, E.Num("halfWidthM", 60.0), Flocks_Seed(Cg.Id.ToString()), Nests);
				DFl::Species K = *Kittiwake;
				K.Count = Want;
				Cg.Sim.Build(K, Nests, Sites[s], Flocks_Seed(Cg.Id.ToString() + TEXT("_b")));
				NKitti += (int32)Cg.Sim.Agents().size();
				UE_LOG(LogDragon, Display, TEXT("[Flock] colony %s: %d kittiwakes on a %.0f m face at (%.0f, %.0f) looking %.0f deg"), *Cg.Id.ToString(),
					(int32)Cg.Sim.Agents().size(), Sites[s].DropM, Sites[s].TopM.X, Sites[s].TopM.Y, Sites[s].FaceYawDeg);
			}
		}
	}
	UE_LOG(LogDragon, Display, TEXT("[Flock] built %d rafts (%d gannets), %d schools (%d herring), %d colonies (%d kittiwakes) in %.0f ms"),
		Rafts.Num(), NGannet, Rafts.Num(), NHerring, Colonies.Num(), NKitti, (FPlatformTime::Seconds() - T0) * 1000.0);
	return true;
}

int32 ADragonFlocks::NearestColony(const FVector& PosM, double* OutDistM) const
{
	int32 Best = -1;
	double BestD = 1e18;
	for (int32 i = 0; i < Colonies.Num(); ++i)
	{
		double D = 0.0;
		Colonies[i].Sim.NearestNest(DragonBridge::ToVec3(PosM), &D);
		if (D < BestD) { BestD = D; Best = i; }
	}
	if (OutDistM) *OutDistM = BestD;
	return Best;
}

void ADragonFlocks::StartleColony(int32 I, const FVector& FromM)
{
	if (!Colonies.IsValidIndex(I)) return;
	FColonyGroup& C = Colonies[I];
	const int32 N = C.Sim.NearestNest(DragonBridge::ToVec3(FromM));
	C.Sim.Startle(N >= 0 ? C.Sim.GetNests()[(size_t)N].P : C.Sim.GetSite().TopM);
}

void ADragonFlocks::NotifyPlunge(const FVector& PosM)
{
	for (FRaftGroup& R : Rafts) R.Fish.Scare(DragonBridge::ToVec3(PosM));
}

void ADragonFlocks::Push(UInstancedStaticMeshComponent* C, TArray<FTransform>& Xf)
{
	if (!C) return;
	if (C->GetInstanceCount() != Xf.Num())
	{
		C->ClearInstances();
		if (Xf.Num()) C->AddInstances(Xf, false, true);
	}
	else if (Xf.Num()) C->BatchUpdateInstancesTransforms(0, Xf, true, true, true);
	C->SetVisibility(Xf.Num() > 0);
}

FString ADragonFlocks::DescribeInstances() const
{
	FString Out;
	for (const UInstancedStaticMeshComponent* C : { GannetBody.Get(), GannetWingL.Get(), KittiBody.Get(), HerringBody.Get() })
	{
		if (!C) { Out += TEXT(" [none]"); continue; }
		const FBoxSphereBounds B = C->Bounds;
		const FVector ME = C->GetStaticMesh() ? C->GetStaticMesh()->GetBounds().BoxExtent : FVector::ZeroVector;
		FTransform I0;
		if (C->GetInstanceCount() > 0) C->GetInstanceTransform(0, I0, true);
		Out += FString::Printf(TEXT(" [%s mesh+-(%.2f, %.2f, %.2f) m inst0 scale %.2f at (%.0f, %.0f, %.1f) n=%d vis=%d reg=%d mesh=%s mat0=%s bounds=(%.0f, %.0f, %.0f)+-(%.0f, %.0f, %.0f) m]"),
			*C->GetName(), ME.X / 100.0, ME.Y / 100.0, ME.Z / 100.0, I0.GetScale3D().X, I0.GetLocation().X / 100.0, I0.GetLocation().Y / 100.0, I0.GetLocation().Z / 100.0, C->GetInstanceCount(),
			C->IsVisible() ? 1 : 0, C->IsRegistered() ? 1 : 0, C->GetStaticMesh() ? *C->GetStaticMesh()->GetName() : TEXT("-"),
			C->GetMaterial(0) ? *C->GetMaterial(0)->GetName() : TEXT("-"), B.Origin.X / 100.0, B.Origin.Y / 100.0, B.Origin.Z / 100.0,
			B.BoxExtent.X / 100.0, B.BoxExtent.Y / 100.0, B.BoxExtent.Z / 100.0);
	}
	return Out;
}

void ADragonFlocks::Splash(const FVector& AtM, float Size)
{
	if (ADragonFX* FX = ADragonFX::Get(this))
		for (int32 i = 0; i < 5; ++i)
		{
			FDragonPuff P;
			P.Kind = EDragonPuff::Spray;
			const float A = FMath::FRand() * 2.f * PI;
			const FVector Out(FMath::Cos(A), FMath::Sin(A), 0.f);
			P.Pos = AtM * M + Out * 15.f * Size;
			P.Vel = (Out * (0.6f + FMath::FRand()) + FVector(0, 0, 2.5f + 2.f * FMath::FRand())) * M * Size;
			P.Drag = 0.9f; P.Gravity = 980.f;
			P.Life = 0.45f + 0.35f * FMath::FRand();
			P.Size0 = 10.f * Size; P.Size1 = (30.f + 25.f * FMath::FRand()) * Size; P.Stretch = 0.01f;
			P.Colour0 = FLinearColor(0.95f, 0.97f, 1.f); P.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
			P.Intensity = 0.4f; P.FadeIn = 0.02f;
			FX->Spawn(P);
		}
	if (ADragonWake* Wk = ADragonWake::Get(this)) Wk->Disturb(AtM * M, 90.f * Size, -0.08f, 0.6f);
}

void ADragonFlocks::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const double T0 = FPlatformTime::Seconds();
	if (!bBuilt)
	{
		RetryS -= DeltaSeconds;
		if (RetryS > 0.f) return;
		RetryS = 1.f;
		bBuilt = TryBuild();
		if (!bBuilt) return;
	}
	const float Dt = FMath::Min(DeltaSeconds, 0.4f);
	if (Dt <= 0.f) return;

	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	const FVector CamM = (PC && PC->PlayerCameraManager ? PC->PlayerCameraManager->GetCameraLocation() : (Pawn ? Pawn->GetPosM() * M : FVector::ZeroVector)) / M;
	const FVector HimM = Pawn ? Pawn->GetPosM() : FVector(1e7, 1e7, 0.0);
	UDragonForageSubsystem* Forage = UDragonForageSubsystem::Get(this);

	XfGB.Reset(); XfGL.Reset(); XfGR.Reset(); XfKB.Reset(); XfKL.Reset(); XfKR.Reset(); XfH.Reset();
	const bool bLog = bTelemetry && (TelemetryS -= Dt) <= 0.f;
	if (bLog) TelemetryS = 5.f;

	for (FRaftGroup& R : Rafts)
	{
		if (!Forage || R.ShoalIndex < 0) continue;
		const FVector C0 = Forage->GetShoalPosM(R.ShoalIndex);
		const double D = FVector::Dist2D(C0, CamM);
		R.bActive = bForceActive || D < SimRadiusM;
		R.bShown = bForceActive || D < ShowRadiusM;
		if (!R.bActive) continue;
		const float SeaZ = Pawn ? Pawn->SeaAtM((float)C0.X, (float)C0.Y) : 0.f;
		const FVector C(C0.X, C0.Y, SeaZ);
		DragonCore::Approach::Stimulus S = Pawn ? Pawn->MakeStimulus(C) : DragonCore::Approach::Stimulus();
		R.Sim.Tick(Dt, DragonBridge::ToVec3(C), S, DragonBridge::ToVec3(HimM));
		R.Fish.Tick(Dt, DragonBridge::ToVec3(C));
		const bool bScattered = R.Sim.IsScattered();
		if (bScattered && !R.bWasScattered)
			UE_LOG(LogDragon, Display, TEXT("[Flock] raft %s scattered by the dragon at %.0f m (loudness %.2f, speed %.0f m/s)"), *R.Shoal.ToString(),
				S.DistM, DragonCore::Approach::Loudness(S), S.SpeedMS);
		R.bWasScattered = bScattered;
		for (const DragonCore::Vec3& Sp : R.Sim.Splashes())
			if (FVector::Dist(DragonBridge::ToFVector(Sp), CamM) < 900.0) Splash(DragonBridge::ToFVector(Sp), 1.f);
		R.Sim.Splashes().clear();
		if (bLog)
			UE_LOG(LogDragon, Display, TEXT("[Flock] raft %s: wheel %d dive %d under %d sit %d takeoff %d scatter %d; dives %d"), *R.Shoal.ToString(),
				R.Sim.CountIn(DFl::Act::Wheel), R.Sim.CountIn(DFl::Act::Dive), R.Sim.CountIn(DFl::Act::Under), R.Sim.CountIn(DFl::Act::Sit),
				R.Sim.CountIn(DFl::Act::TakeOff), R.Sim.CountIn(DFl::Act::Scatter), R.Sim.GetDives());
		if (!R.bShown) continue;
		for (const DFl::Agent& A : R.Sim.Agents())
		{
			const DFl::Pose P = DFl::PoseOf(A, R.Sim.GetSpecies());
			if (!P.bVisible) continue;
			const double Sc = 0.92 + 0.16 * ((A.Seed >> 9) & 255) / 255.0;
			const FTransform B = Flocks_Body(P, Sc);
			XfGB.Add(B);
			XfGL.Add(Flocks_Wing(B, P, GannetShoulderM, true));
			XfGR.Add(Flocks_Wing(B, P, GannetShoulderM, false));
		}
		// The herring only near the camera: under 400 m they are a shimmer, further they are nothing.
		if (D < 400.0 || bForceActive)
			for (const DFl::Agent& A : R.Fish.Agents())
			{
				const DFl::Pose P = DFl::PoseOf(A, R.Fish.GetSpecies());
				XfH.Add(Flocks_Body(P, 0.85 + 0.3 * ((A.Seed >> 9) & 255) / 255.0));
			}
	}

	for (FColonyGroup& Cg : Colonies)
	{
		const double D = FVector::Dist2D(DragonBridge::ToFVector(Cg.Sim.GetSite().TopM), CamM);
		Cg.bActive = bForceActive || D < SimRadiusM;
		Cg.bShown = bForceActive || D < ShowRadiusM;
		if (!Cg.bActive) continue;
		double Dn = 0.0;
		Cg.Sim.NearestNest(DragonBridge::ToVec3(HimM), &Dn);
		DragonCore::Approach::Stimulus S = Pawn ? Pawn->MakeStimulus(DragonBridge::ToFVector(Cg.Sim.GetSite().TopM)) : DragonCore::Approach::Stimulus();
		S.DistM = Dn;
		Cg.Sim.Tick(Dt, S, DragonBridge::ToVec3(HimM));
		if (Cg.Sim.IsStartled() && !Cg.bWasStartled)
		{
			const DragonCore::Vec3 F = Cg.Sim.GetStartleFrom();
			UE_LOG(LogDragon, Display, TEXT("[Flock] colony %s startled: %d birds, the wave from (%.0f, %.0f, %.0f) at %.0f m/s; he was %.0f m off at %.0f m/s (loudness %.2f)"),
				*Cg.Id.ToString(), Cg.Sim.GetStartleCount(), F.X, F.Y, F.Z, Cg.Sim.GetSpecies().WaveMS, Dn, S.SpeedMS, DragonCore::Approach::Loudness(S));
		}
		Cg.bWasStartled = Cg.Sim.IsStartled();
		if (bLog)
			UE_LOG(LogDragon, Display, TEXT("[Flock] colony %s: roost %d launch %d wheel %d return %d (startled %d, %.1f s)"), *Cg.Id.ToString(),
				Cg.Sim.CountIn(DFl::Act::Roost), Cg.Sim.CountIn(DFl::Act::Launch), Cg.Sim.CountIn(DFl::Act::Wheel), Cg.Sim.CountIn(DFl::Act::Return),
				Cg.Sim.IsStartled() ? 1 : 0, Cg.Sim.GetStartleT());
		if (!Cg.bShown) continue;
		// M8a (IMPL_M8 §3.3): the colony LOD, for Fuglabjarg's 800 birds on its 3 km cliff. Past 900 m a kittiwake is under a
		// pixel across: the body alone (one instance, not three); past 1.8 km every second bird (the cloud reads the same).
		const bool bWings = D < ColonyWingsM;
		const int32 Every = D > ColonyHalfM ? 2 : 1;
		int32 Ai = 0;
		for (const DFl::Agent& A : Cg.Sim.Agents())
		{
			if ((Ai++ % Every) != 0) continue;
			const DFl::Pose P = DFl::PoseOf(A, Cg.Sim.GetSpecies());
			const double Sc = 0.92 + 0.16 * ((A.Seed >> 9) & 255) / 255.0;
			const FTransform B = Flocks_Body(P, Sc);
			XfKB.Add(B);
			if (!bWings) continue;
			XfKL.Add(Flocks_Wing(B, P, KittiShoulderM, true));
			XfKR.Add(Flocks_Wing(B, P, KittiShoulderM, false));
		}
	}

	Push(GannetBody, XfGB); Push(GannetWingL, XfGL); Push(GannetWingR, XfGR);
	Push(KittiBody, XfKB); Push(KittiWingL, XfKL); Push(KittiWingR, XfKR);
	Push(HerringBody, XfH);
	LastTickMs = (float)((FPlatformTime::Seconds() - T0) * 1000.0);
}
