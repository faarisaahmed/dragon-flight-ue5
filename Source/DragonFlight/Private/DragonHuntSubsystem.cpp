#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonCaptivity.h"
#include "DragonFlightModel.h"
#include "DragonGameInstance.h"
#include "DragonHuntEncounter.h"
#include "DragonHuntM6b.h"
#include "DragonFalcon.h"
#include "DragonHuntShip.h"
#include "DragonHuntTrap.h"
#include "DragonHearths.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonLightSubsystem.h"
#include "DragonPawn.h"
#include "DragonPerson.h"
#include "DragonPeopleLibrary.h"
#include "DragonRegistry.h"
#include "DragonRestraintComponent.h"
#include "DragonScatter.h"
#include "DragonSky.h"
#include "DragonWebRigComponent.h"
#include "DragonWorldStateSubsystem.h"
#include "UI/DragonUISettings.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonHuntDirector.h"
#include "Core/DragonHuntState.h"
#include "Core/DragonPerception.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/StaticMesh.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Stats/Stats.h"
#include <string>

// UDragonHuntSubsystem: lifetime, the tick order, the dragon sample, tiers and the actor pool, the
// camp's daily upkeep, HUD queries, capture hand-offs, the save blob and telemetry (IMPL_M2 §1, §5.1,
// §8.7). Minds and the routine live in DragonHuntBrain.cpp, steering in DragonHuntMove.cpp, what the
// dragon does to people in DragonHuntForces.cpp (package P4).

namespace
{
	namespace HuntP = DragonCore::Hunt::Perception;
	namespace HuntB = DragonCore::Hunt::Brain;

	/** Hunt.Off flips this (DragonHuntConsole.cpp sets it through the console manager by name). */
	TAutoConsoleVariable<int32> CVarHuntDisabled(TEXT("Hunt.Disabled"),
		0, TEXT("1: the hunt does no work at all (the world is M1C's). Use the Hunt.Off command, which also hides the camp."), ECVF_Cheat);

	constexpr int32 HuntSub_PoolSize = 24;           // IMPL_M2 §5.1
	constexpr int32 HuntSub_SpawnsPerFrame = 2;
	constexpr float HuntSub_TierA = 200.f, HuntSub_TierB = 800.f, HuntSub_TierC = 2500.f;
	constexpr int32 HuntSub_CapA = 24, HuntSub_CapB = 48;
	constexpr float HuntSub_AlarmS = 14.f;           // web ALARM_TIME
	constexpr float HuntSub_ScoutM = 300.f;

	bool HuntSub_CmdFlag(const TCHAR* Name)
	{
		return FParse::Param(FCommandLine::Get(), Name);
	}

	/** SYS_Hunters §9.1 RoleWeight: the people whose actions matter most get actors first. */
	float HuntSub_RoleWeight(EHuntRole R)
	{
		switch (R)
		{
		case EHuntRole::LagLeader: return 1.3f;
		case EHuntRole::NetThrower: return 1.25f;
		case EHuntRole::ThrowNetter: return 1.2f;
		case EHuntRole::HornMan: return 1.1f;
		case EHuntRole::Watch: return 1.f;
		default: return 0.8f;
		}
	}

	const TCHAR* HuntSub_AttachName(ERestraintAttach A)
	{
		switch (A)
		{
		case ERestraintAttach::WingL: return TEXT("wingL");
		case ERestraintAttach::WingR: return TEXT("wingR");
		case ERestraintAttach::Body: return TEXT("body");
		case ERestraintAttach::Legs: return TEXT("legs");
		case ERestraintAttach::Head: return TEXT("head");
		default: return TEXT("?");
		}
	}

	FString HuntSub_Lower(const char* S) { return FString(ANSI_TO_TCHAR(S ? S : "")).ToLower(); }

	/** The player's view (m) and its forward; false when there is no player camera (unattended worlds). */
	bool HuntSub_Camera(const UWorld* W, FVector& OutM, FVector& OutFwd)
	{
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return false;
		OutM = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
		OutFwd = PC->PlayerCameraManager->GetCameraRotation().Vector();
		return true;
	}

	/** The difficulty as the Core names it (EDragonDifficulty has the same order). */
	DragonCore::Hunt::Difficulty HuntSub_Difficulty(EDragonDifficulty D)
	{
		return static_cast<DragonCore::Hunt::Difficulty>(FMath::Clamp((int32)D, 0, (int32)DragonCore::Hunt::Difficulty::Count - 1));
	}
}

// --- statics -------------------------------------------------------------------------------------

UDragonHuntSubsystem* UDragonHuntSubsystem::Get(const UObject* WorldContext)
{
	if (!WorldContext) return nullptr;
	UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDragonHuntSubsystem>() : nullptr;
}

bool UDragonHuntSubsystem::IsHuntDisabled()
{
	// -NoHunt is read once (the command line does not change); Hunt.Off flips the cvar at runtime.
	static const bool bNoHunt = HuntSub_CmdFlag(TEXT("NoHunt"));
	return bNoHunt || CVarHuntDisabled.GetValueOnGameThread() != 0;
}

void UDragonHuntSubsystem::AdvanceClock(const UObject* WorldContext, float Hours)
{
	ADragonSky* Sky = ADragonSky::Get(WorldContext);
	if (!Sky || Hours <= 0.f)
	{
		if (!Sky) UE_LOG(LogDragon, Warning, TEXT("[Hunt] AdvanceClock(%.1f h): no sky"), Hours);
		return;
	}
	// Setting the sky's hour directly would skip its own midnight check (ADragonSky::Tick compares
	// with the previous frame's hour), so the saga's day is rolled here, once per midnight passed.
	double H = (double)Sky->Hours + Hours;
	int32 Days = 0;
	while (H >= 24.0) { H -= 24.0; ++Days; }
	Sky->Hours = (float)H;
	UWorld* W = Sky->GetWorld();
	if (Days > 0 && W && W->IsGameWorld())
		if (UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(Sky))
			for (int32 d = 0; d < Days; ++d) WSS->OnDayRolledOver();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] clock +%.1f h -> %.2f (%d midnight(s))"), Hours, H, Days);
}

// --- lifetime ------------------------------------------------------------------------------------

bool UDragonHuntSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	// Game and PIE worlds only (the editor builder's and preview worlds have no camp).
	const UWorld* W = Cast<UWorld>(Outer);
	return W && (W->WorldType == EWorldType::Game || W->WorldType == EWorldType::PIE);
}

void UDragonHuntSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	// Lights first: the sample reads AmbientAt and the hunt listens for snuffs.
	Collection.InitializeDependency(UDragonLightSubsystem::StaticClass());

	R = DragonCore::Hunt::Rng(0x48756E74u);
	Spoor.SetNum(2048);
	SpoorHead = 0;
	LastSpoorM = FVector(0.0, 0.0, -1e9);   // off the ground until the first frame says otherwise (DragonHuntSpoor.cpp)
	Clock = 0.0;

	Encounter = NewObject<UDragonHuntEncounter>(this);
	Captivity = NewObject<UDragonCaptivity>(this);
	M6b = MakeShared<FHuntM6b>();   // M6b: Ketill, falcons, the relay, boats, set gear (DragonHuntM6b.h)
	Captivity->Init(this);

	// The Hunt blob's counters follow the story hooks (the captivity broadcasts the escape).
	OnCaptured.AddUObject(this, &UDragonHuntSubsystem::HandleCaptured);
	OnEscaped.AddUObject(this, &UDragonHuntSubsystem::HandleEscaped);

	FString TeleArg;
	bTelemetryOn = HuntSub_CmdFlag(TEXT("HuntTelemetry")) || FParse::Value(FCommandLine::Get(), TEXT("HuntTelemetry="), TeleArg);
	bTelemetryVerbose = TeleArg.Equals(TEXT("verbose"), ESearchCase::IgnoreCase);

	RefreshTuning();
	FDragonUISettings::OnChanged().AddWeakLambda(this, [this](EDragonSettingsGroup) { RefreshTuning(); });

	if (!IsHuntDisabled())
		if (UWorld* W = GetWorld())
			if (UDragonLightSubsystem* L = W->GetSubsystem<UDragonLightSubsystem>())
				LightHandle = L->OnChanged.AddUObject(this, &UDragonHuntSubsystem::OnLightChanged);
}

void UDragonHuntSubsystem::Deinitialize()
{
	FDragonUISettings::OnChanged().RemoveAll(this);
	if (UWorld* W = GetWorld())
		if (UDragonLightSubsystem* L = W->GetSubsystem<UDragonLightSubsystem>())
			L->OnChanged.Remove(LightHandle);
	LightHandle.Reset();
	OnCaptured.RemoveAll(this);
	OnEscaped.RemoveAll(this);
	UDragonCaptivity::StopEscapeSave();
	if (Encounter && Encounter->IsActive()) Encounter->End();
	Projectiles.Shutdown();
	People.Reset();
	Rt.Reset();
	ActorPool.Reset();
	FreeActors.Reset();
	Structures.Reset();
	Reactors.Reset();
	// The scatter's clearing list is static: a camp must not outlive its world (PIE restarts).
	ADragonScatter::ClearClearings();
	bSpawned = false;
	bLoaded = false;
	Super::Deinitialize();
}

void UDragonHuntSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	// A previous PIE world's camp clearing must not thin this world's forest.
	ADragonScatter::ClearClearings();
	if (IsHuntDisabled())
	{
		UE_LOG(LogDragon, Log, TEXT("[Hunt] off (-NoHunt): no camp, no people, no clearing"));
		return;
	}
	Terrain.Bind(&InWorld);
	if (!LoadData()) return;
	LoadM6bSites();   // M6b: camp_ketill joins Def from Data/Sites/ketill.json; Hagey's lure (IMPL_M6 §11, §16)
	// Before the first scatter tile builds (actors' BeginPlay comes after the subsystems'), so no tree
	// is ever planted in the camp (IMPL_M2 §10 S).
	for (const FHuntCampDef& C : Def.Camps)
	{
		if (C.ClearingOuterM <= 0.f) continue;   // M6b: Ketill's works stand in the open pit (no trees to clear)
		Terrain.AddClearing(C.CentreM, C.ClearingInnerM, C.ClearingOuterM);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] clearing %s at (%.0f, %.0f) r=%.0f..%.0f m"), *C.Id.ToString(), C.CentreM.X, C.CentreM.Y, C.ClearingInnerM, C.ClearingOuterM);
	}
	// M6a: Lundr's lanes and bracken (Data/Sites/lundr.json), told to the scatter before its first tile too.
	Terrain.ResetLanes();
	LoadSiteLanes();
	Projectiles.Init(&InWorld);
}

TStatId UDragonHuntSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonHuntSubsystem, STATGROUP_Tickables);
}

void UDragonHuntSubsystem::RefreshTuning()
{
	const FDragonUISettings& S = FDragonUISettings::Get();
	Tune = DragonCore::Hunt::TuningFor(HuntSub_Difficulty(S.Difficulty), S.HuntSight, S.HuntAim, S.HuntGrip, S.HuntPursuit);
	// Hunt.json's playtest dials on top of the difficulty (IMPL_M2 §3.5); the rest are read where used.
	Tune.ReachMul *= Def.Tune(TEXT("SightMul"), 1.f);
	Tune.Rate *= Def.Tune(TEXT("RateMul"), 1.f);
	Wall.P = DragonCore::Hunt::Wall::ParamsFor(HuntSub_Difficulty(S.Difficulty));
	if (bCampQuiet) { Tune.ReachMul *= 0.35; Tune.Rate *= 0.5; }   // M6a: Ch III's sleeping camp (the story's "quiet")
}

// --- set-up --------------------------------------------------------------------------------------

void UDragonHuntSubsystem::SpawnStaticSites()
{
	if (IsHuntDisabled() || !bLoaded) return;
	UWorld* W = GetWorld();
	if (!W) return;
	if (bSpawned) TearDownSites();
	// The scatter actors exist by now (StartPlay): bind them for the forest's owner.
	Terrain.Bind(W);
	// The drag-roads' fords are water to the safety rules (half the ford's depth, as the cart floats there,
	// over half its along-road reach).
	Terrain.ResetFords();
	for (const FHuntRoadDef& Road : Def.Roads)
		if (Road.PointsM.IsValidIndex(Road.FordIndex))
			Terrain.AddFord(Road.PointsM[Road.FordIndex], 0.5f * Road.FordRadiusM, 0.5f * Road.FordDepthM);

	// Spot links -> adjacency by index, once (routes are BFS over it, DragonHuntMove.cpp).
	Links.SetNum(Def.Camps.Num());
	for (int32 c = 0; c < Def.Camps.Num(); ++c)
	{
		FHuntCampDef& C = Def.Camps[c];
		Links[c].Reset();
		Links[c].SetNum(C.Spots.Num());
		auto IndexOf = [&C](FName Id) { for (int32 s = 0; s < C.Spots.Num(); ++s) if (C.Spots[s].Id == Id) return s; return (int32)INDEX_NONE; };
		for (const TPair<FName, FName>& L : C.Links)
		{
			const int32 A = IndexOf(L.Key), B = IndexOf(L.Value);
			if (A == INDEX_NONE || B == INDEX_NONE || A == B) continue;
			Links[c][A].AddUnique(B);
			Links[c][B].AddUnique(A);
		}
		for (FHuntSpot& S : C.Spots) S.Taken = INDEX_NONE;
		for (const FHuntStructureDef& S : C.Structures) SpawnStructure(c, S);
	}

	// The campfires (Fire spots): a 20 m gameplay light each; the light registry draws their flames.
	if (UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this))
		for (const FHuntCampDef& C : Def.Camps)
			for (const FHuntSpot& S : C.Spots)
			{
				if (S.Kind != EHuntSpotKind::Fire) continue;
				FDragonGameLight Fire;
				Fire.Kind = EDragonLightKind::Campfire;
				Fire.PosM = S.PosM + FVector(0.0, 0.0, 0.4);
				Fire.RadiusM = UDragonLightSubsystem::DefaultRadius(EDragonLightKind::Campfire);
				Fire.SnuffHoldS = UDragonLightSubsystem::DefaultSnuffHold(EDragonLightKind::Campfire);
				Fire.bLit = true;
				Fire.Owner = S.Id;
				FireLights.Add(L->Register(Fire));
			}

	People.Reset();
	Rt.Reset();
	for (int32 c = 0; c < Def.Camps.Num(); ++c)
		for (int32 p = 0; p < Def.Camps[c].People.Num(); ++p) AddPerson(c, p);
	SpawnSiteProps();   // M6a: Lundr's measuring camp (Data/Sites/lundr.json)
	SpawnM6bSites();    // M6b: Ketill's night, Hagey's lure, the relay's posts (DragonHuntSites.cpp)
	PreloadKitMeshes();
	bSpawned = true;
	PrevHours = HoursNow();
	StockDay = DayNow();
	for (int32 i = 0; i < People.Num(); ++i) PlaceForHour(i);
	RestoreData(SaveState.ToJson());   // re-applies a loaded blob's racks to the new structures
	CampT = 1.f;                        // braziers and torches set on the first tick

	// AutoShot: the camp is there but holds still unless a hunt_* shot stages it (IMPL_M2 §1.3).
	if (HuntSub_CmdFlag(TEXT("AutoShot"))) SetFrozen(true);

	for (int32 c = 0; c < Def.Camps.Num(); ++c)
	{
		const FHuntCampDef& C = Def.Camps[c];
		const FHuntRoadDef* Road = Def.FindRoad(C.Road);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] camp %s spawned people=%d structures=%d road=%.0f m ford=%.0f m"), *C.Id.ToString(), C.People.Num(), C.Structures.Num(),
			Road ? Road->LengthM : 0.f, Road ? Road->FordDistance() : 0.f);
	}
}

void UDragonHuntSubsystem::SpawnStructure(int32 CampIndex, const FHuntStructureDef& S)
{
	UWorld* W = GetWorld();
	if (!W) return;
	UClass* Cls = nullptr;
	switch (S.Kind)
	{
	case EHuntStructureKind::NetRack: Cls = ADragonNetRack::StaticClass(); break;
	case EHuntStructureKind::Brazier: Cls = ADragonBrazier::StaticClass(); break;
	case EHuntStructureKind::HornPost: Cls = ADragonHornPost::StaticClass(); break;
	case EHuntStructureKind::CageCart: Cls = ADragonCageCart::StaticClass(); break;
	default: Cls = ADragonHuntProp::StaticClass(); break;   // lean-tos and props
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	const FTransform Xf(FRotator(0.f, FMath::RadiansToDegrees(S.YawRad), 0.f), S.PosM * DragonUnits::M);
	ADragonHuntStructure* A = W->SpawnActor<ADragonHuntStructure>(Cls, Xf, Params);
	if (!A)
	{
		UE_LOG(LogDragon, Error, TEXT("[Hunt] could not spawn structure %s"), *S.Id.ToString());
		return;
	}
	A->InitFromDef(S, CampIndex);
	// AddUnique: its BeginPlay (inside SpawnActor) already registered it as a reactor (RegisterReactor adds
	// structures to this list); a plain Add listed every structure twice (two blasts, two ticks).
	Structures.AddUnique(A);
}

void UDragonHuntSubsystem::AddPerson(int32 CampIndex, int32 DefIndex)
{
	const FHuntPersonDef& D = Def.Camps[CampIndex].People[DefIndex];
	DragonCore::Hunt::Rng PR(D.Seed);
	FHuntPerson P;
	P.Id = D.Id;
	P.Role = D.Role;
	P.Camp = CampIndex;
	P.DefIndex = DefIndex;
	P.Seed = D.Seed;
	P.Phase = (float)PR.Range(0.0, 10.0);
	P.Speed = (float)PR.Range(1.25, 1.6);                   // IMPL_M2 §5.7
	P.HandNets = D.Role == EHuntRole::NetThrower ? 2 : 0;
	P.ThrowNets = (D.Role == EHuntRole::ThrowNetter || D.Role == EHuntRole::LagLeader) ? 1 : 0;
	P.PerceiveT = (float)PR.Range(0.0, 0.1);                // staggered by seed (§5.1)
	P.LosT = (float)PR.Range(0.0, 0.25);
	P.OwnLightT = (float)PR.Range(0.0, 1.0);
	P.BgLum = 0.7f;                                         // a sky until the first background march
	People.Add(P);
	FHuntPersonRt& T = Rt.AddDefaulted_GetRef();
	T.MoveAcc = (float)PR.Range(0.0, 0.5);
}

void UDragonHuntSubsystem::TearDownSites()
{
	if (Encounter && Encounter->IsActive()) Encounter->End();
	if (Captivity && Captivity->IsActive()) Captivity->Cancel();
	Projectiles.Reset();
	UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this);
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		if (P.TorchLight != INDEX_NONE && L) L->Unregister(P.TorchLight);
		P.TorchLight = INDEX_NONE;
		if (P.Actor != INDEX_NONE) UnbindActor(i);
	}
	for (const int32 Id : FireLights) if (L) L->Unregister(Id);
	FireLights.Reset();
	if (FlungTorch != INDEX_NONE && L) L->Unregister(FlungTorch);
	FlungTorch = INDEX_NONE;
	// Destroy runs EndPlay -> UnregisterReactor, which removes the actor from Structures: iterate a copy
	// (destroying inside a ranged-for over Structures skipped every other one and left half the camp).
	// M6b: the sites' own actors (the falcons, the boats, the net sheets, the site holder: Bersi, the pup, the fog)
	if (M6b.IsValid())
	{
		FHuntM6b& S6 = M6();
		for (FHuntFalconRec& F : S6.Falcons) if (ADragonFalcon* A = F.Actor.Get()) A->Destroy();
		for (FHuntShipRec& Sh : S6.Ships) if (ADragonHuntShip* A = Sh.Actor.Get()) A->Destroy();
		for (FHuntDropNetRec& Dn : S6.DropNets) { if (AActor* A = Dn.SparA.Get()) A->Destroy(); if (AActor* B = Dn.SparB.Get()) B->Destroy(); }
		for (FHuntCurtainRec& Cu : S6.Curtains) { if (AActor* A = Cu.PostA.Get()) A->Destroy(); if (AActor* B = Cu.PostB.Get()) B->Destroy(); }
		if (AActor* A = S6.SiteHolder.Get()) A->Destroy();
		if (AActor* A = S6.Sheets.Get()) A->Destroy();
		S6.Falcons.Reset();
		S6.Ships.Reset();
		S6.Curtains.Reset();
		S6.Hides.Reset();
		S6.bSitesSpawned = false;
		S6.ExtraStructures = 0;
	}
	const TArray<TWeakObjectPtr<ADragonHuntStructure>> Old = MoveTemp(Structures);
	Structures.Reset();
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Old)
		if (ADragonHuntStructure* A = S.Get()) A->Destroy();
	People.Reset();
	Rt.Reset();
	bSpawned = false;
}

void UDragonHuntSubsystem::PlaceForHour(int32 Person)
{
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	ReleaseSpot(P);
	const float Morale = DragonCore::Hunt::Morale::Base;
	P.Mind = FHuntMind();
	P.Mind.Morale = Morale;
	P.Duty = EHuntDuty::None;
	P.WindUp = 0.f;
	P.HornT = 0.f;
	P.ThrowT = 1.f;
	P.VelM = FVector::ZeroVector;
	P.bMoving = false;
	P.bInside = false;
	P.Path.Reset();
	P.HandNets = P.Role == EHuntRole::NetThrower ? 2 : 0;
	P.ThrowNets = (P.Role == EHuntRole::ThrowNetter || P.Role == EHuntRole::LagLeader) ? 1 : 0;
	T.NumSteps = 0;
	T.WakeIn = -1.f;
	T.ShoveT = -1.f;
	T.StuckT = 0.f;
	T.QuietT = 0.f;

	const FHuntCampDef* C = Def.Camps.IsValidIndex(P.Camp) ? &Def.Camps[P.Camp] : nullptr;
	const FHuntPersonDef* D = (C && C->People.IsValidIndex(P.DefIndex)) ? &C->People[P.DefIndex] : nullptr;
	if (!C || !D) return;
	const float H = HoursNow();
	const bool bNight = H >= 22.f || H < 5.5f;
	const bool bLate = H >= 22.f || H < 1.f;
	const FHuntSpot* Bed = C->FindSpot(D->Bed);
	if (bNight && P.Role != EHuntRole::Watch && !(D->bOwl && bLate) && Bed)
	{
		// Asleep in the lean-to (not drawn, does not see).
		P.bInside = true;
		P.PosM = Bed->PosM;
		P.YawRad = Bed->YawRad;
		P.Act = EHuntAct::Sleep;
	}
	else
	{
		// Already at the hour's routine: plan it and stand where the first step ends.
		PlanRoutine(P);
		if (T.NumSteps > 0)
		{
			const FHuntStep& S = T.Steps[0];
			P.PosM = S.ToM;
			P.YawRad = S.bYaw ? S.YawRad : P.YawRad;
			P.Act = S.Act;
			P.bGroundSeat = S.bGroundSeat;
			P.Sit = (S.Act == EHuntAct::Eat || S.Act == EHuntAct::Sit) ? 1.f : 0.f;
		}
		else if (Bed) P.PosM = Bed->PosM;
		else P.PosM = C->CentreM;
		P.StepT = 0.f;
		P.Path.Reset();
	}
	P.PosM.Z = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
	P.HeadYawRad = P.YawRad;
	T.WantYaw = P.YawRad;
}

// --- the tick ------------------------------------------------------------------------------------

void UDragonHuntSubsystem::Tick(float DeltaTime)
{
	if (IsHuntDisabled() || !bLoaded || !bSpawned) return;
	UWorld* W = GetWorld();
	if (!W || W->IsPaused()) return;
	const float Dt = FMath::Clamp(DeltaTime, 0.f, 0.1f);
	SpawnBudget = HuntSub_SpawnsPerFrame;
	if (!PawnRef.IsValid()) PawnRef = GetPawn();

	const double T0 = FPlatformTime::Seconds();
	double Mark = T0;
	auto Lap = [&Mark, this](int32 Phase)
	{
		const double Now = FPlatformTime::Seconds();
		PhaseMs[Phase] += (Now - Mark) * 1000.0;
		Mark = Now;
	};

	if (bFrozen)
	{
		// A held AutoShot frame: nothing thinks or moves, but staged people still get their actors and
		// settle into their poses (the hunt clock is held, so breathing and swings repeat).
		TierT += Dt;
		if (TierT >= 0.25f) { TierT = 0.f; UpdateTiers(); }
		TickActors(Dt);
		TickPack(Dt);   // M6a: a staged pack holds its places (the legs still settle into their stride)
		return;
	}

	Clock += Dt;
	BuildSample(Dt);                                    // 1 sample
	Lap(0);
	TierT += Dt;                                        // 2 tiers (4 Hz) + pool
	if (TierT >= 0.25f) { TierT = 0.f; UpdateTiers(); }
	Lap(1);
	TickMinds(Dt);                                      // 3 minds (+ the horn calls waiting their turn)
	TickHornQueue();
	Lap(2);
	if (Encounter && Encounter->IsActive()) Encounter->Tick(Dt);   // 4 encounter
	Lap(3);
	TickMovement(Dt);                                   // 5 movement
	Lap(4);
	{                                                   // 6 nets -> hits -> the restraint component
		HitScratch.Reset();
		Projectiles.Tick(Dt, Geometry, Terrain, HitScratch);
		if (Projectiles.CountInFlightAtDragon() > 0) bFirstThrowSeen = true;
		ADragonPawn* Pawn = PawnRef.Get();
		UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
		for (const FHuntHit& Hit : HitScratch)
		{
			const int32 Id = Rc ? Rc->AddHit(Hit) : 0;
			if (Id <= 0) continue;
			Projectiles.Drape(Hit.NetId, Hit.Attach, Id);
			UE_LOG(LogDragon, Log, TEXT("[Hunt] hit %s %s bind=%.0f"), Hit.Kind == ERestraintKind::ThrowNet ? TEXT("thrownet") : TEXT("handnet"),
				HuntSub_AttachName(Hit.Attach), Rc->GetBind());
		}
	}
	Lap(5);
	// 7 capture: the restraint component runs the capture clock in the pawn's tick (it asks
	// CountStandingWithin and calls OnCaptureConditionsMet / OnStruggleEnded): nothing to do here.
	if (Captivity && Captivity->IsActive()) Captivity->Tick(Dt);   // 8 captivity
	Lap(6);
	TickActors(Dt);                                     // 9 visuals
	TickSpoor(Dt);
	TickPack(Dt);                                       // M6a: Gauti and the hounds
	TickWall(Dt);                                       // M6a: Heat, the stick-wall, doctrines, free-roam parties
	TickM6b(Dt);                                        // M6b: Ketill, falcons, the relay, boats, set gear, word-boats
	TickScenario(Dt);                                   // Pass 2: a scripted scenario driving him into the gear (tests, -HuntScenario)
	CampT += Dt;
	if (CampT >= 1.f) { CampT = 0.f; TickCamp(); }
	Lap(7);
	TickTelemetry(Dt, (FPlatformTime::Seconds() - T0) * 1000.0);   // 10 telemetry
}

void UDragonHuntSubsystem::BuildSample(float Dt)
{
	SinceSparkShot += Dt;
	SinceSplash += Dt;
	SinceHuff += Dt;
	AlarmLeft = FMath::Max(0.f, AlarmLeft - Dt);

	const UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this);
	const FHuntEnvironment Env = L ? L->GetEnvironment() : FHuntEnvironment();
	ADragonPawn* Pawn = PawnRef.Get();
	if (!Pawn)
	{
		Sample = FDragonStealthSample();
		Geometry.bValid = false;
		Exposure = 0.f;
		bDragonInLight = false;
		NearestPersonToDragonM = 1e9f;
		Terrain.bGlitter = false;
		return;
	}

	const FVector Feet = Pawn->GetPosM();
	const bool bSwim = Pawn->IsSwimming();
	const bool bGround = Pawn->IsGrounded() && !bSwim;
	HuntP::DragonState D;
	D.PosM = DragonBridge::ToVec3(Feet);
	D.VelM = DragonBridge::ToVec3(Pawn->GetVelocityM());
	D.bGrounded = bGround;
	D.bSwimming = bSwim;
	D.bCrouched = Pawn->IsCrouching();
	D.bHover = !Pawn->IsGrounded() && !bSwim && D.VelM.Length() < 12.0;
	D.SpeedRatio = Pawn->GetFlight().GetSpeedRatio();
	D.WalkSpeed = FMath::Abs(Pawn->GetWalkSpeed());
	if (Pawn->WebRig && Pawn->WebRig->IsBound())
	{
		D.WingAmp = Pawn->WebRig->GetWingAmp();
		D.Glide = Pawn->WebRig->GetGlide();
	}
	D.bBurst = !Pawn->IsGrounded() && Pawn->GetFlight().bBursting;
	D.bTurbo = !Pawn->IsGrounded() && Pawn->GetFlight().bTurbo;
	const double SinceShot = FMath::Min<double>(SinceSparkShot, Pawn->GetSinceSparkShot());
	D.SinceSparkShotS = SinceShot;
	D.SinceSplashS = SinceSplash;
	D.SinceHuffS = SinceHuff;
	const FVector Chest = Feet + FVector(0.0, 0.0, bSwim ? 0.6 : 1.45);
	D.LightOn = L ? L->AmbientAt(Chest) : HuntP::Daylight(Env);
	// The mouth glows while a shot is pending and for 2 s after it leaves (SYS_Hunters §3.3).
	D.PlasmaGlow = Pawn->IsShotPending() ? 1.0 : FMath::Clamp(1.0 - SinceShot / 2.0, 0.0, 1.0);
	D.Wet = Pawn->GetWet01();
	Sample = HuntP::MakeSample(D, Env);

	// The hit volume (C25): chest sphere and the two wing capsules from the pawn's wing frame.
	const bool bCaptive = Pawn->IsCaptive();
	Geometry.bValid = !bCaptive;
	Geometry.BodyM = Chest;
	// The trunk: chest back to the hip along his body axis (the actor's forward carries the pitch).
	Geometry.HipM = Chest - Pawn->GetActorForwardVector().GetSafeNormal() * (3.2 * Pawn->DragonScale);
	Geometry.BodyR = 1.4f * Pawn->DragonScale;
	Geometry.WingR = 1.5f * Pawn->DragonScale;
	for (int32 Side = 0; Side < 2; ++Side)
	{
		FVector Up;
		if (!Pawn->GetWingFrameM(Side, Geometry.WingRootM[Side], Geometry.WingTipM[Side], Up))
		{
			Geometry.WingRootM[Side] = Chest;
			Geometry.WingTipM[Side] = Chest;
		}
	}
	Geometry.VelM = Pawn->GetVelocityM();
	Geometry.bGrounded = Pawn->IsGrounded();
	Geometry.AglM = Pawn->GetAGL();

	Exposure = (float)HuntP::Exposure(Sample, Terrain.ForestAt(Feet.X, Feet.Y), Pawn->IsGrounded() ? 0.0 : (double)Pawn->GetAGL());
	bDragonInLight = L && L->IsInLightRadius(Chest);

	// The sun-glitter lane (FHuntTerrain::GroundAt): the sea toward a low sun, seen past him.
	Terrain.bGlitter = Env.SunElevDeg > 1.0 && Env.SunElevDeg < 30.0 && !Env.bFog && Env.Overcast < 0.6;
	Terrain.GlitterAzRad = Env.SunAzRad;
	Terrain.GlitterFromM = FVector2D(Feet.X, Feet.Y);

	float Nearest = 1e9f;
	for (const FHuntPerson& P : People)
		if (!P.bInside) Nearest = FMath::Min(Nearest, (float)FVector::Dist(P.PosM, Feet));
	NearestPersonToDragonM = Nearest;
}

// --- tiers and the pool --------------------------------------------------------------------------

void UDragonHuntSubsystem::UpdateTiers()
{
	const int32 N = People.Num();
	if (N == 0) return;
	// Distance from the camera or the dragon, whichever is nearer: the camera decides what is drawn,
	// the dragon what must think quickly (a fixed AutoShot camera can be far from him).
	FVector CamM = FVector::ZeroVector, CamFwd = FVector::ForwardVector;
	const bool bCam = HuntSub_Camera(GetWorld(), CamM, CamFwd);
	const ADragonPawn* Pawn = PawnRef.Get();
	const FVector DragonM = Pawn ? Pawn->GetPosM() : CamM;
	const bool bEncounter = Encounter && Encounter->IsActive();

	ScoreScratch.SetNum(N);
	SortScratch.SetNum(N);
	TArray<uint8, TInlineAllocator<128>> Want;
	Want.SetNum(N);
	for (int32 i = 0; i < N; ++i)
	{
		const FHuntPerson& P = People[i];
		const float Dc = bCam ? (float)FVector::Dist(P.PosM, CamM) : 1e9f;
		const float D = FMath::Min(Dc, Pawn ? (float)FVector::Dist(P.PosM, DragonM) : 1e9f);
		const bool bAlert = P.Mind.St == EHuntState::Alert;
		const bool bEngaged = (bEncounter && P.Duty != EHuntDuty::None) || bAlert || P.Mind.St == EHuntState::Duty;
		bool bOnScreen = false;
		if (bCam && Dc < HuntSub_TierC)
		{
			const FVector To = (P.PosM - CamM).GetSafeNormal();
			bOnScreen = FVector::DotProduct(To, CamFwd) > 0.5f;
		}
		ScoreScratch[i] = (bEngaged ? 1000.f : 0.f) + HuntSub_RoleWeight(P.Role) * 1e4f / FMath::Max(D * D, 100.f) * (bOnScreen ? 1.5f : 1.f) + (bAlert ? 200.f : 0.f);
		// Hysteresis +-15 %: keeping a tier needs 1.15x its edge, gaining one needs 0.85x.
		auto Edge = [&P](int32 Tier, float Base) { return Base * (P.Tier <= Tier ? 1.15f : 0.85f); };
		uint8 T = 3;
		if (bEngaged || D < Edge(0, HuntSub_TierA)) T = 0;
		else if (D < Edge(1, HuntSub_TierB)) T = 1;
		else if (D < Edge(2, HuntSub_TierC)) T = 2;
		Want[i] = T;
		SortScratch[i] = i;
	}
	SortScratch.Sort([this](int32 A, int32 B) { return ScoreScratch[A] > ScoreScratch[B]; });
	int32 NumA = 0, NumB = 0;
	for (int32 k = 0; k < N; ++k)
	{
		const int32 i = SortScratch[k];
		uint8 T = Want[i];
		if (T == 0 && NumA >= HuntSub_CapA) T = 1;
		if (T == 1 && NumB >= HuntSub_CapB) T = 2;
		if (T == 0) ++NumA;
		if (T == 1) ++NumB;
		People[i].Tier = T;
	}
}

void UDragonHuntSubsystem::SpawnPool()
{
	UWorld* W = GetWorld();
	if (!W) return;
	// The pool fills over the first frames (<= 2 a frame), so spawning never hitches.
	while (ActorPool.Num() < HuntSub_PoolSize && SpawnBudget > 0)
	{
		--SpawnBudget;
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		const FVector At = (Def.Camps.Num() > 0 ? Def.Camps[0].CentreM : FVector::ZeroVector) * DragonUnits::M;
		ADragonPerson* A = W->SpawnActor<ADragonPerson>(ADragonPerson::StaticClass(), At, FRotator::ZeroRotator, Params);
		if (!A) { UE_LOG(LogDragon, Error, TEXT("[Hunt] could not spawn a person actor")); return; }
		A->SetActorHiddenInGame(true);
		const int32 Slot = ActorPool.Add(A);
		FreeActors.Add(Slot);
	}
}

void UDragonHuntSubsystem::PreloadKitMeshes()
{
	// The pool binds up to two people a frame as he nears the camp; each bind dresses every slot through
	// FDragonPersonKits::LoadKitMesh, whose first use of a mesh is a blocking LoadObject. All of them are
	// loaded here, at world start, and held (the kit cache only keeps weak pointers).
	TSet<FName> Names;
	for (const FHuntPerson& P : People)
	{
		const FName Lag = Def.Camps.IsValidIndex(P.Camp) ? Def.Camps[P.Camp].Lag : NAME_None;
		const FDragonPersonKit K = FDragonPersonKits::ForRole(P.Role, Lag, P.Seed);
		for (const FName N : K.Meshes) if (!N.IsNone()) Names.Add(N);
	}
	Names.Add(FName(TEXT("prop_torch")));   // swapped into a hand after dark (ADragonPerson::SetProp)
	const double T0 = FPlatformTime::Seconds();
	int32 Found = 0;
	for (const FName N : Names)
		if (UStaticMesh* Mesh = FDragonPersonKits::LoadKitMesh(N)) { KitMeshes.AddUnique(Mesh); ++Found; }
	UE_LOG(LogDragon, Log, TEXT("[Hunt] kit meshes preloaded: %d of %d (%.0f ms)"), Found, Names.Num(), (FPlatformTime::Seconds() - T0) * 1000.0);
	// IMPL_People2: the skeletal people's table, bodies and clips (blocking, once; rigid bodies when absent)
	FDragonPeopleLibrary::Get().Load();
}

void UDragonHuntSubsystem::BindActor(int32 Person)
{
	if (!People.IsValidIndex(Person) || FreeActors.Num() == 0) return;
	FHuntPerson& P = People[Person];
	const int32 Slot = FreeActors.Pop();
	ADragonPerson* A = ActorPool.IsValidIndex(Slot) ? ActorPool[Slot].Get() : nullptr;
	if (!A) return;
	const FName Lag = Def.Camps.IsValidIndex(P.Camp) ? Def.Camps[P.Camp].Lag : NAME_None;
	A->SetActorHiddenInGame(false);
	A->BindRecord(Person, FDragonPersonKits::ForRole(P.Role, Lag, P.Seed));
	A->SetTier(P.Tier);
	Rt[Person].LastTier = P.Tier;
	P.Actor = Slot;
	A->UpdateFromRecord(P, 0.f, Clock, PawnRef.IsValid() ? DragonBridge::ToFVector(Sample.PosM) : P.PosM + FVector(10.0, 0.0, 0.0));
}

void UDragonHuntSubsystem::UnbindActor(int32 Person)
{
	if (!People.IsValidIndex(Person)) return;
	FHuntPerson& P = People[Person];
	if (P.Actor == INDEX_NONE) return;
	if (ActorPool.IsValidIndex(P.Actor))
		if (ADragonPerson* A = ActorPool[P.Actor].Get())
		{
			A->Unbind();
			A->SetActorHiddenInGame(true);
		}
	FreeActors.Add(P.Actor);
	P.Actor = INDEX_NONE;
}

ADragonPerson* UDragonHuntSubsystem::GetActorFor(int32 Person) const
{
	if (!People.IsValidIndex(Person)) return nullptr;
	const int32 Slot = People[Person].Actor;
	return ActorPool.IsValidIndex(Slot) ? ActorPool[Slot].Get() : nullptr;
}

void UDragonHuntSubsystem::TickActors(float Dt)
{
	SpawnPool();
	const FVector DragonM = PawnRef.IsValid() ? DragonBridge::ToFVector(Sample.PosM) : FVector::ZeroVector;
	// Drop the actors nobody near needs, then bind the most significant waiting records (the score
	// order from the last tier pass), at most two a frame.
	for (int32 i = 0; i < People.Num(); ++i)
	{
		const FHuntPerson& P = People[i];
		if (P.Actor != INDEX_NONE && (P.Tier > 1 || P.bInside)) UnbindActor(i);
	}
	const bool bOrder = SortScratch.Num() == People.Num();
	for (int32 k = 0; k < People.Num() && SpawnBudget > 0 && FreeActors.Num() > 0; ++k)
	{
		const int32 i = bOrder ? SortScratch[k] : k;
		const FHuntPerson& P = People[i];
		if (P.Actor == INDEX_NONE && P.Tier <= 1 && !P.bInside)
		{
			BindActor(i);
			--SpawnBudget;
		}
	}
	UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this);
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		ADragonPerson* A = GetActorFor(i);
		if (A)
		{
			if (Rt[i].LastTier != P.Tier) { A->SetTier(P.Tier); Rt[i].LastTier = P.Tier; }
			A->UpdateFromRecord(P, Dt, Clock, PawnRef.IsValid() ? DragonM : P.PosM + FVector(10.0, 0.0, 0.0));
		}
		// The carried torch follows its bearer's hand (a 14 m light).
		if (P.bTorch && P.TorchLight != INDEX_NONE && L)
		{
			FVector HandM;
			if (!A || !A->GetJointM(EPersonJoint::HandR, HandM)) HandM = P.ChestM() + FVector(0.0, 0.0, 0.4);
			L->SetPos(P.TorchLight, HandM);
		}
	}
	FVector CamM = DragonM, CamFwd = FVector::ForwardVector;
	HuntSub_Camera(GetWorld(), CamM, CamFwd);
	Projectiles.UpdateVisuals(CamM, Geometry);
}

// --- the camp's upkeep (1 Hz) --------------------------------------------------------------------

void UDragonHuntSubsystem::TickCamp()
{
	const float H = HoursNow();
	// Free flight has no saga day: count the hunt's own midnights (the sky's hour wrapping).
	if (PrevHours >= 0.f && H < PrevHours) ++HuntDay;
	PrevHours = H;
	const int64 Day = DayNow();
	const bool bCalmCamp = !(Encounter && Encounter->IsActive()) && !(Captivity && Captivity->IsActive());
	UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this);
	const FHuntEnvironment Env = L ? L->GetEnvironment() : FHuntEnvironment();
	const bool bDark = HuntP::IsDark(Env);

	// A calm, standing person within ReachM of a point (the one who tends it), or INDEX_NONE.
	auto Tender = [this](const FVector& AtM, float ReachM)
	{
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			if (P.Mind.St == EHuntState::Calm && P.IsStanding() && FVector::Dist2D(P.PosM, AtM) < ReachM) return i;
		}
		return (int32)INDEX_NONE;
	};

	// The braziers: lit at 19:30 and put out at 07:00 by whoever passes (IMPL_M2 §5.3); if nobody has
	// passed within 45 minutes, someone did it unseen. During an alert nobody tends them.
	const bool bWantLit = H >= 19.5f || H < 7.f;
	const float SinceEdge = FMath::Fmod((bWantLit ? H - 19.5f : H - 7.f) + 48.f, 24.f);
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
	{
		ADragonBrazier* B = Cast<ADragonBrazier>(S.Get());
		if (!B || !bCalmCamp || B->IsLit() == bWantLit) continue;
		// M6b: on the story's night at Ketill a brazier he snuffed stays dark (the watch is on the road, not tending)
		if (M6b.IsValid() && M6().bKetillNight && Def.Camps.IsValidIndex(B->GetCamp()) && Def.Camps[B->GetCamp()].Id == FName(TEXT("camp_ketill"))) continue;
		const bool bByHand = Tender(B->GetDef().PosM, B->IsTipped() ? 4.f : 8.f) != INDEX_NONE;
		if (bWantLit && (bByHand || (!B->IsTipped() && SinceEdge > 0.75f))) B->Relight();
		else if (!bWantLit && (bByHand || SinceEdge > 0.75f) && L && B->GetLightId() != INDEX_NONE)
			L->SetLit(B->GetLightId(), false, EDragonLightChange::Removed);   // put out for the day, not snuffed: nobody is suspicious of it
	}

	// The flung torch burns out (1 Hz upkeep: whole seconds are fine for a fire on the turf).
	if (FlungTorch != INDEX_NONE)
	{
		FlungTorchLeft -= 1.f;
		if (FlungTorchLeft <= 0.f || !L)
		{
			if (L) L->Unregister(FlungTorch);
			FlungTorch = INDEX_NONE;
		}
	}

	// A man down in a calm camp is not left lying alone (playtest round 1: knocked men read as bodies):
	// the nearest calm comrade walks over and kneels by him for 4-6 s, once per knock-down.
	if (bCalmCamp)
		for (int32 k = 0; k < People.Num(); ++k)
		{
			FHuntPerson& Down = People[k];
			if (Down.Mind.St != EHuntState::Knocked) { Rt[k].TendFor = INDEX_NONE; continue; }
			if (Rt[k].TendFor != INDEX_NONE) continue;
			int32 Best = INDEX_NONE;
			double BestD = 60.0 * 60.0;
			for (int32 i = 0; i < People.Num(); ++i)
			{
				const FHuntPerson& P = People[i];
				if (i == k || P.Camp != Down.Camp || P.bInside || P.Mind.St != EHuntState::Calm || !P.IsStanding()) continue;
				if (P.Duty != EHuntDuty::None || P.Role == EHuntRole::Watch || P.Role == EHuntRole::HornMan) continue;
				const double D2 = FVector::DistSquared2D(P.PosM, Down.PosM);
				if (D2 < BestD) { BestD = D2; Best = i; }
			}
			if (Best == INDEX_NONE) continue;
			FHuntPerson& P = People[Best];
			FHuntPersonRt& T = Rt[Best];
			FVector Off = P.PosM - Down.PosM;
			Off.Z = 0.0;
			Off = Off.GetSafeNormal2D();
			if (Off.IsNearlyZero()) Off = FVector(1.0, 0.0, 0.0);
			FHuntStep St;
			St.ToM = Down.PosM + Off * 0.9;
			St.ToM.Z = Terrain.HeightAt(St.ToM.X, St.ToM.Y);
			St.Act = EHuntAct::Stoop;
			St.DurS = 4.f + 2.f * FMath::Frac(P.Phase * 0.37f);
			St.bLook = true;
			St.LookM = Down.PosM;
			St.NearM = 0.6f;
			ReleaseSpot(P);
			for (int32 s = FMath::Min(T.NumSteps, 3); s > 0; --s) T.Steps[s] = T.Steps[s - 1];
			T.Steps[0] = St;
			T.NumSteps = FMath::Min(T.NumSteps + 1, 4);
			RouteTo(Best, St.ToM, INDEX_NONE);
			P.StepT = 0.f;
			Rt[k].TendFor = Best;
			UE_LOG(LogDragon, Log, TEXT("[Hunt] %s goes to %s, down"), *P.Id.ToString(), *Down.Id.ToString());
		}

	// The campfire smoulders day and night; blown out by his wings, the next calm passer-by rekindles it.
	if (L && bCalmCamp)
		for (const int32 Id : FireLights)
			if (const FDragonGameLight* F = L->Find(Id))
				if (!F->bLit && Tender(F->PosM, 6.f) != INDEX_NONE) L->SetLit(Id, true, EDragonLightChange::Lit);

	// The racks: a new stock each day (unless burnt today); a burning rack marks the day it burnt.
	const bool bNewDay = Day != StockDay && H >= 5.5f;
	if (bNewDay) StockDay = Day;
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
	{
		ADragonNetRack* Rack = Cast<ADragonNetRack>(S.Get());
		if (!Rack || !Def.Camps.IsValidIndex(Rack->GetCamp())) continue;
		DragonCore::Hunt::CampState& CS = SaveState.Camps[DragonBridge::ToStd(Def.Camps[Rack->GetCamp()].Id)];
		if (Rack->IsBurning() && CS.RackBurntDay != Day && PawnRef.IsValid())
		{
			AddIslandHeat(Rack->GetDef().PosM, DragonCore::Hunt::Wall::HeatEvent::GearDestroyed);   // M6a
			RecordSign(DragonCore::Hunt::Wall::Sign::NetBurnt, PawnRef->GetPosM());
		}
		if (Rack->IsBurning()) CS.RackBurntDay = Day;
		if (bNewDay && CS.RackBurntDay != Day) Rack->Restock(Def.Camps[Rack->GetCamp()].NetsStock);
	}

	// Scouted: he has been over the camp (a chart pin in M3).
	if (const ADragonPawn* Pawn = PawnRef.Get())
		for (const FHuntCampDef& C : Def.Camps)
			if (FVector::Dist2D(C.CentreM, Pawn->GetPosM()) < HuntSub_ScoutM)
				SaveState.Camps[DragonBridge::ToStd(C.Id)].bScouted = true;

	// Who is at which structure (S3: nothing collapses or tips onto the occupied). The cart's crew is
	// the captivity's to judge (ADragonCageCart::CanTip), so it is left alone here.
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
	{
		ADragonHuntStructure* A = S.Get();
		if (!A || A->GetKind() == EHuntStructureKind::CageCart) continue;
		A->Occupants.Reset();
		const FHuntStructureDef& SD = A->GetDef();
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			bool bIn = !P.bInside && FVector::Dist2D(P.PosM, SD.PosM) < SD.RadiusM + 0.8f;
			if (P.bInside && Def.Camps.IsValidIndex(P.Camp) && Def.Camps[P.Camp].People.IsValidIndex(P.DefIndex))
				if (const FHuntSpot* Bed = Def.Camps[P.Camp].FindSpot(Def.Camps[P.Camp].People[P.DefIndex].Bed)) bIn = Bed->Structure == SD.Id;
			if (bIn) A->Occupants.Add(i);
		}
	}

	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		// Hand torches after dark (web: the watch and patrols carry them); a snuffed one is relit only
		// once he is calm again.
		const FHuntPersonDef* D = (Def.Camps.IsValidIndex(P.Camp) && Def.Camps[P.Camp].People.IsValidIndex(P.DefIndex)) ? &Def.Camps[P.Camp].People[P.DefIndex] : nullptr;
		// M6a Lantern Season: torches on every patrol (everyone out of the lean-to after dark).
		const bool bLanternSeason = bLanternsUp && Wall.Arrived(DragonCore::Hunt::Wall::Doctrine::LanternSeason);
		const bool bWantTorch = L && D && (D->bTorchAtNight || bLanternSeason) && bDark && !P.bInside && !P.IsDown();
		if (bWantTorch && P.TorchLight == INDEX_NONE)
		{
			FDragonGameLight Torch;
			Torch.Kind = EDragonLightKind::HandTorch;
			Torch.PosM = P.ChestM() + FVector(0.0, 0.0, 0.4);
			Torch.RadiusM = UDragonLightSubsystem::DefaultRadius(EDragonLightKind::HandTorch);
			Torch.SnuffHoldS = UDragonLightSubsystem::DefaultSnuffHold(EDragonLightKind::HandTorch);
			Torch.bLit = false;
			Torch.Owner = P.Id;
			P.TorchLight = L->Register(Torch);
		}
		if (L && P.TorchLight != INDEX_NONE)
		{
			const FDragonGameLight* Lg = L->Find(P.TorchLight);
			const bool bLitNow = Lg && Lg->bLit;
			if (!bWantTorch)
			{
				if (bLitNow) L->SetLit(P.TorchLight, false, EDragonLightChange::Removed);   // daylight, or he turned in
				P.bTorch = false;
			}
			else if (bLitNow) P.bTorch = true;
			else if (P.Mind.St == EHuntState::Calm)
			{
				L->SetLit(P.TorchLight, true, EDragonLightChange::Lit);
				P.bTorch = true;
			}
			else P.bTorch = false;   // snuffed by his wings during an alert: it stays out until things are calm
		}

		// The watch's answer to a sound in the dark: he flings his torch toward it (it burns on the turf 25 s
		// and lights whatever is there; he lights another). Darkness stays a stealth lane, but a dragon
		// heard close is no longer invisible (playtest round 1).
		if (L && bDark && P.Role == EHuntRole::Watch && FlungTorch == INDEX_NONE && P.IsStanding() && !P.bInside
			&& (P.Mind.St == EHuntState::Suspicious || P.Mind.St == EHuntState::Investigate) && P.Mind.bHasPoi && !Rt[i].bSees)
		{
			const FVector Poi(P.Mind.Poi.X, P.Mind.Poi.Y, P.Mind.Poi.Z);
			FVector To = Poi - P.PosM;
			To.Z = 0.0;
			const double Dd = To.Size();
			if (Dd > 3.0 && Dd < 60.0)
			{
				const FVector At2 = P.PosM + To / Dd * FMath::Min(Dd, 25.0);
				FDragonGameLight Fl;
				Fl.Kind = EDragonLightKind::HandTorch;
				Fl.PosM = FVector(At2.X, At2.Y, Terrain.HeightAt(At2.X, At2.Y) + 0.15);
				Fl.RadiusM = UDragonLightSubsystem::DefaultRadius(EDragonLightKind::HandTorch);
				Fl.SnuffHoldS = UDragonLightSubsystem::DefaultSnuffHold(EDragonLightKind::HandTorch);
				Fl.Owner = FName(*(P.Id.ToString() + TEXT("_flung")));
				FlungTorch = L->Register(Fl);
				FlungTorchLeft = 25.f;
				UE_LOG(LogDragon, Log, TEXT("[Hunt] %s flings a torch toward the sound (%.0f m)"), *P.Id.ToString(), FMath::Min(Dd, 25.0));
			}
		}

		// S2, once a second for every knocked man: he lies on the ground, not over a drop, and dry (a man
		// on his back in knee-deep water has his face under it: MaxLieDepthM, not the standing MaxWadeM).
		if (P.Mind.St == EHuntState::Knocked && Rt[i].ShoveT < 0.f)   // (mid-slide the line was checked whole)
		{
			const double G = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
			if (FMath::Abs(P.PosM.Z - G) > 0.3 || Terrain.DepthAt(P.PosM.X, P.PosM.Y) > DragonCore::Hunt::Safety::MaxLieDepthM)
				SafetyFailed(TEXT("S2 knocked ground"), FString::Printf(TEXT("%s at %s: ground %.2f m, depth %.2f m"), *P.Id.ToString(), *P.PosM.ToString(), G, Terrain.DepthAt(P.PosM.X, P.PosM.Y)));
		}
	}
}

// --- the dragon ----------------------------------------------------------------------------------

ADragonPawn* UDragonHuntSubsystem::GetPawn() const
{
	if (ADragonPawn* P = PawnRef.Get()) return P;
	const UDragonRegistry* Reg = UDragonRegistry::Get(this);
	return Reg ? Reg->GetPawn() : nullptr;
}

void UDragonHuntSubsystem::NotifyDragonEvent(EHuntDragonEvent Event, const FVector& PosM)
{
	if (IsHuntDisabled() || !bSpawned) return;
	switch (Event)
	{
	case EHuntDragonEvent::TakeOffAttempt:
		// The next allowed throw goes at once (SYS_Hunters §5.2 priority throw).
		if (Encounter && Encounter->IsActive()) Encounter->NoteTakeOffAttempt();
		break;
	case EHuntDragonEvent::Splash:
		SinceSplash = 0.0;
		Noise(PosM, (float)HuntP::NoiseSplash, EHuntNoise::Splash);
		break;
	case EHuntDragonEvent::SparkFired:
		SinceSparkShot = 0.0;
		Noise(PosM, (float)HuntP::NoiseSparkShot, EHuntNoise::SparkShot);
		// M6a: heard (anyone within 1.5 km: a hood-man, or the islanders around him) is Heat; seen is a stick.
		if (NearestPersonToDragonM < (float)HuntP::NoiseSparkShot || IsWitnessedNow()) AddIslandHeat(PosM, DragonCore::Hunt::Wall::HeatEvent::SparkHeard);
		RecordSign(DragonCore::Hunt::Wall::Sign::Spark, PosM);
		break;
	case EHuntDragonEvent::Landed:
		RecordSign(DragonCore::Hunt::Wall::Sign::Landing, PosM);
		break;
	case EHuntDragonEvent::Collapsed:
		UE_LOG(LogDragon, Log, TEXT("[Hunt] he collapsed at %s"), *PosM.ToString());
		break;
	default:
		// Landed / TookOff: the spoor lays its pad points itself (DragonHuntSpoor.cpp).
		break;
	}
}

// --- people queries ------------------------------------------------------------------------------

int32 UDragonHuntSubsystem::CountStandingWithin(const FVector& PosM, float RadiusM) const
{
	int32 N = 0;
	const double R2 = (double)RadiusM * RadiusM;
	for (const FHuntPerson& P : People)
		if (P.IsStanding() && P.Mind.St != EHuntState::Fleeing && FVector::DistSquared(P.PosM, PosM) < R2) ++N;
	return N;
}

void UDragonHuntSubsystem::QueryPeopleNear(const FVector& PosM, float RadiusM, TArray<int32>& Out, bool bStandingOnly) const
{
	Out.Reset();
	const double R2 = (double)RadiusM * RadiusM;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		const FHuntPerson& P = People[i];
		if (P.bInside) continue;
		if (bStandingOnly && (!P.IsStanding() || P.Mind.St == EHuntState::Fleeing)) continue;
		if (FVector::DistSquared(P.PosM, PosM) < R2) Out.Add(i);
	}
}

// --- encounter, captivity ------------------------------------------------------------------------

EHuntStage UDragonHuntSubsystem::GetStage() const
{
	return (Encounter && Encounter->IsActive()) ? Encounter->GetStage() : EHuntStage::None;
}

bool UDragonHuntSubsystem::IsCaptureAllowed() const
{
	// C10: free roam always; in a saga only once Ch V's beat has set hunt_capture (before that, a chase).
	const UDragonGameInstance* GI = UDragonGameInstance::Get(this);
	if (!GI || GI->GetPlayMode() != EDragonPlayMode::Saga) return true;
	const UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(this);
	return WSS && WSS->GetFlag(FName(TEXT("hunt_capture"))) > 0;
}

bool UDragonHuntSubsystem::IsRoused() const
{
	return (Encounter && Encounter->IsActive()) || Telemetry.Alert > 0;
}

bool UDragonHuntSubsystem::IsSaveBlocked(FString* OutWhy) const
{
	auto Why = [OutWhy](const TCHAR* W) { if (OutWhy) *OutWhy = W; return true; };
	if (Captivity && Captivity->IsActive()) return Why(TEXT("taken"));
	const ADragonPawn* Pawn = GetPawn();
	const UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	if (Rc && Rc->IsStruggling()) return Why(TEXT("struggling"));
	if (Rc && Rc->IsBound()) return Why(TEXT("bound"));
	if (IsRoused()) return Why(TEXT("roused"));
	return false;
}

void UDragonHuntSubsystem::OnCaptureConditionsMet()
{
	// (Free is not taken: the escape chase can end in a new capture.)
	if (Captivity && Captivity->IsCaptive()) return;
	ADragonPawn* Pawn = GetPawn();
	UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] capture conditions held: the last struggle (bind=%.0f, standing=%d)"), Rc ? Rc->GetBind() : 0.f,
		Pawn ? CountStandingWithin(Pawn->GetPosM(), 25.f) : 0);
	// The encounter's own evaluation moves to Secure (its squad view sees the capture conditions);
	// the struggle itself is the restraint component's. Guarded: the component may start it too.
	if (Rc && !Rc->IsStruggling()) Rc->BeginStruggle();
}

void UDragonHuntSubsystem::OnStruggleEnded(bool bThrewOff)
{
	ADragonPawn* Pawn = GetPawn();
	const FVector AtM = Pawn ? Pawn->GetPosM() : FVector::ZeroVector;
	if (bThrewOff)
	{
		// He heaves them off: everyone within 25 m is thrown 4-6 m away (safe shoves) and sprawls for a few
		// seconds. Not C9's minute-long knock-down: that is the spark's, and a won struggle that took
		// half the lag out of the fight for a minute collapsed every encounter into Fallback.
		TArray<int32> Near;
		QueryPeopleNear(AtM, 25.f, Near, true);
		for (const int32 i : Near) SprawlPerson(i, AtM, (float)R.Range(4.0, 6.0));
		if (Encounter && Encounter->IsActive()) Encounter->NoteThrewOff();
		UE_LOG(LogDragon, Log, TEXT("[Hunt] threw them off: knocked=%d"), Near.Num());
		return;
	}
	int32 Camp = (Encounter && Encounter->IsActive()) ? Encounter->GetCamp() : INDEX_NONE;
	if (!Def.Camps.IsValidIndex(Camp))
	{
		// The nearest camp takes him (M2 has one).
		double Best = 1e18;
		for (int32 c = 0; c < Def.Camps.Num(); ++c)
		{
			const double D = FVector::DistSquared2D(Def.Camps[c].CentreM, AtM);
			if (D < Best) { Best = D; Camp = c; }
		}
	}
	if (!Def.Camps.IsValidIndex(Camp)) return;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] capture camp=%s at %s"), *Def.Camps[Camp].Id.ToString(), *AtM.ToString());
	if (Encounter && Encounter->IsActive()) Encounter->NoteCaptured();
	if (Captivity) Captivity->BeginCapture(Camp, AtM);
	OnCaptured.Broadcast(Def.Camps[Camp].Id, AtM);
}

ADragonHuntStructure* UDragonHuntSubsystem::FindStructure(FName Id) const
{
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
		if (ADragonHuntStructure* A = S.Get())
			if (A->GetDef().Id == Id) return A;
	return nullptr;
}

ADragonCageCart* UDragonHuntSubsystem::GetCart(FName CampId) const
{
	int32 Camp = INDEX_NONE;
	for (int32 c = 0; c < Def.Camps.Num(); ++c) if (Def.Camps[c].Id == CampId) Camp = c;
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
		if (ADragonCageCart* Cart = Cast<ADragonCageCart>(S.Get()))
			if (Camp == INDEX_NONE || Cart->GetCamp() == Camp) return Cart;
	return nullptr;
}

// --- HUD -----------------------------------------------------------------------------------------

void UDragonHuntSubsystem::GetAwarenessMarks(TArray<FHuntMarkInfo>& Out, float MaxM, int32 MaxN) const
{
	Out.Reset();
	if (!PawnRef.IsValid() || IsHuntDisabled()) return;
	const FVector D = DragonBridge::ToFVector(Sample.PosM);
	const double Max2 = (double)MaxM * MaxM;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		const FHuntPerson& P = People[i];
		if (P.bInside) continue;
		const double D2 = FVector::DistSquared(P.PosM, D);
		if (D2 > Max2) continue;
		FHuntMarkInfo M;
		M.Person = i;
		// The head (the mark goes 0.6 m above it): the actor's joint when drawn, else from the record.
		const ADragonPerson* A = GetActorFor(i);
		if (!A || !A->GetJointM(EPersonJoint::Head, M.HeadM))
			M.HeadM = P.IsDown() ? P.PosM + FVector(0.0, 0.0, 0.3) : P.EyeM() + FVector(0.0, 0.0, 0.1);
		M.State = P.Mind.St;
		M.Aware = (float)P.Mind.Aware;
		M.bDown = P.IsDown();
		M.bWindingUp = P.WindUp > 0.f;
		M.bLos = P.Trans > 0.f;
		M.DistanceM = (float)FMath::Sqrt(D2);
		Out.Add(M);
	}
	if (Out.Num() > MaxN)
	{
		Out.Sort([](const FHuntMarkInfo& A, const FHuntMarkInfo& B) { return A.DistanceM < B.DistanceM; });
		Out.SetNum(FMath::Max(0, MaxN));
	}
}

void UDragonHuntSubsystem::GetThreats(TArray<FHuntThreat>& Out) const
{
	Out.Reset();
	if (IsHuntDisabled()) return;
	Projectiles.GetThreats(Out);
	// The wind-ups too: the 0.8 s swing is the tell (HUD: the alert eye and a line, SYS_UI §6.2).
	const FVector D = DragonBridge::ToFVector(Sample.PosM);
	for (int32 i = 0; i < People.Num(); ++i)
	{
		const FHuntPerson& P = People[i];
		if (P.WindUp <= 0.f) continue;
		FHuntThreat T;
		T.Id = -2 - i;                      // not a projectile id: the person's index, negated
		const bool bHand = P.Role == EHuntRole::NetThrower;
		T.Gear = bHand ? EHuntGear::HandNet : EHuntGear::ThrowNet;
		T.bWindingUp = true;
		FVector Hand;
		const ADragonPerson* A = GetActorFor(i);
		if (!A || !A->GetJointM(EPersonJoint::HandR, Hand)) Hand = P.ChestM() + FVector(0.0, 0.0, 0.8);
		T.FromM = Hand;
		T.PosM = Hand;
		const float Swing = bHand ? FMath::Max(0.5f, Def.Tune(FName(TEXT("WindUpS")), 0.8f)) : FMath::Max(0.6f, Def.Tune(FName(TEXT("CastWindUpS")), (float)Tune.CastWindUpS));
		T.Tti = FMath::Max(0.f, Swing - P.WindUp) + (float)FVector::Dist(Hand, D) / (bHand ? FDragonHuntProjectiles::HandNetSpeed : FDragonHuntProjectiles::ThrowNetSpeed);
		Out.Add(T);
	}
}

// --- save ----------------------------------------------------------------------------------------

DragonCore::Json UDragonHuntSubsystem::CaptureData() const
{
	DragonCore::Hunt::HuntStateData D = SaveState;
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
		if (const ADragonNetRack* Rack = Cast<ADragonNetRack>(S.Get()))
			if (Def.Camps.IsValidIndex(Rack->GetCamp()))
				D.Camps[DragonBridge::ToStd(Def.Camps[Rack->GetCamp()].Id)].NetsStock = Rack->GetStock();
	D.Heat = Wall.HeatMap();
	DragonCore::Json J = D.ToJson();
	J.Set("wall", Wall.ToJson());   // M6a: the stick-wall (an optional member: {} and M5 saves read as a fresh wall)
	return J;
}

void UDragonHuntSubsystem::RestoreData(const DragonCore::Json& Blob)
{
	DragonCore::Hunt::HuntStateData D;
	std::string Err;
	if (!DragonCore::Hunt::HuntStateData::FromJson(Blob, D, &Err))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] save blob not read (%s): the hunt starts fresh"), *DragonBridge::ToF(Err));
		return;
	}
	SaveState = D;
	// M6a: the stick-wall. An M5 save has none: a fresh wall, with M2's stored Heat carried over.
	if (const DragonCore::Json* WJ = Blob.Find("wall"))
	{
		DragonCore::Hunt::Wall::StickWall W;
		W.P = Wall.P;
		if (DragonCore::Hunt::Wall::StickWall::FromJson(*WJ, W, &Err)) { Wall = W; bWallReachSet = true; }
		else UE_LOG(LogDragon, Warning, TEXT("[Hunt] save: the stick-wall not read (%s): a fresh wall"), *DragonBridge::ToF(Err));
	}
	else
	{
		const DragonCore::Hunt::Wall::Params Keep = Wall.P;
		Wall.Reset();
		Wall.P = Keep;
		for (const auto& KV : D.Heat) Wall.SetHeat(KV.first, KV.second);
	}
	// The racks: burnt today stays empty; otherwise the stock it was saved with. Today's stock is now
	// settled: StockDay is today, or the 1 Hz camp tick would see a "new day" against the day the world
	// booted on (free flight's 0) and restock every rack in full a second after the load.
	const int64 Day = DayNow();
	StockDay = Day;
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
		if (ADragonNetRack* Rack = Cast<ADragonNetRack>(S.Get()))
			if (Def.Camps.IsValidIndex(Rack->GetCamp()))
			{
				const auto It = SaveState.Camps.find(DragonBridge::ToStd(Def.Camps[Rack->GetCamp()].Id));
				if (It == SaveState.Camps.end()) continue;
				if (It->second.RackBurntDay == Day) Rack->Restock(0);
				else if (It->second.NetsStock >= 0) Rack->Restock(It->second.NetsStock);
			}
}

void UDragonHuntSubsystem::ResetLive(bool bCamp, bool bForgetSaga)
{
	UDragonCaptivity::StopEscapeSave();
	// The captivity first: its Cancel lets him out of the cage (ADragonPawn::ReleaseCaptive) and clears the
	// straps; the caller then puts him where the game being entered has him.
	if (Captivity && Captivity->GetPhase() != ECaptivityPhase::None) Captivity->Cancel();
	if (Encounter && Encounter->IsActive()) Encounter->End();
	if (ADragonPawn* Pawn = GetPawn())
	{
		if (UDragonRestraintComponent* Rc = Pawn->GetRestraint()) Rc->ResetAll();
		Pawn->ResetHuntState();
	}
	Projectiles.Reset();
	AlarmLeft = 0.f;
	// M6b: what was live of the night or the lure goes with the game being left (the sites themselves stay)
	if (M6b.IsValid() && M6().bSitesSpawned)
	{
		FHuntM6b& S6 = M6();
		for (FHuntFalconRec& F : S6.Falcons) { DragonCore::Hunt::Falcon::Hood(F.Mind, F.HomeM.IsZero() ? F.Mind.Pos : DragonBridge::ToVec3(F.HomeM)); F.bWasMarking = false; }
		for (FHuntShipRec& Sh : S6.Ships) if (Sh.Role != FName(TEXT("supply"))) Sh.bDone = true;
		S6.Relay.ColdAll();
		if (ADragonHearths* Hs = ADragonHearths::Get(this))
			for (int32 i = 0; i < S6.Relay.Num(); ++i)
			{
				const std::string& Pid = S6.Relay.GetPost(i).Id;
				Hs->SetBeaconLit(Pid == "beacon_varpa" ? FName(TEXT("cairn_varpa")) : Pid == "beacon_hagey" ? FName(TEXT("cairn_hagey")) : FName(UTF8_TO_TCHAR(Pid.c_str())), false);
			}
		S6.Tether = DragonCore::Hunt::Ship::Tether();
		S6.TetherRestraint = 0;
		S6.ChaseLostSinceS = -1.0;
		S6.PrevBind = 0.f;
		if (ADragonHuntNetSheets* Sheets = S6.Sheets.Get()) Sheets->DrawLine(0, FVector::ZeroVector, FVector::ZeroVector, false);   // the harpoon's cord (Pass 2: it stayed drawn)
		S6.bRelayStory = false;
		S6.bChaseOut = false;
		if (S6.bLureArmed || S6.bLureSprung) ArmLure(false);
		if (S6.bDropNetsOn) SetDropNets(false);
		if (S6.bKetillNight) SetKetillNight(false);
	}
	if (bForgetSaga)
	{
		SaveState = DragonCore::Hunt::HuntStateData();
		const DragonCore::Hunt::Wall::Params Keep = Wall.P;
		Wall.Reset();
		Wall.P = Keep;
		Scent.Clear();
		KennelPack(FVector::ZeroVector, true);
		ClearDoctrineHardware();
		if (M6b.IsValid())
		{
			FHuntM6b& S6 = M6();
			S6.NextPatrolS = -1.0;
			S6.NextWordH = -1.0;
			S6.PrevMarkKey = -1.0;
			S6.NextTrackReadS = 0.0;
			S6.TracksRead = 0;
			S6.HidesDriedH = -1.0;
		}
		StockDay = DayNow();
	}
	if (bCamp) ResetCamp();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] live hunt reset (camp %d, forget saga %d)"), bCamp ? 1 : 0, bForgetSaga ? 1 : 0);
}

void UDragonHuntSubsystem::HandleCaptured(FName CampId, const FVector& AtM)
{
	++SaveState.Captures;
}

void UDragonHuntSubsystem::HandleEscaped(FName CampId, FName Method)
{
	++SaveState.Escapes;
	SaveState.LastEscapeCamp = DragonBridge::ToStd(CampId);
	SaveState.LastEscapeMethod = DragonBridge::ToStd(Method);
	SaveState.LastEscapeDay = DayNow();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] escaped method=%s camp=%s (escapes=%d)"), *Method.ToString(), *CampId.ToString(), SaveState.Escapes);
	// M6a: an escape is the hottest thing on the wall (+2 Heat), and the free-roam parties give him 15 minutes.
	if (const ADragonPawn* Pawn = PawnRef.Get())
	{
		AddIslandHeat(Pawn->GetPosM(), DragonCore::Hunt::Wall::HeatEvent::Escaped);
		RecordSign(DragonCore::Hunt::Wall::Sign::Escaped, Pawn->GetPosM(), true);
	}
	FreeRoamLastEscapeS = PlayS;
}

// --- tests, shots, bench -------------------------------------------------------------------------

void UDragonHuntSubsystem::SetFrozen(bool bFreeze)
{
	bFrozen = bFreeze;
	Projectiles.SetFrozen(bFreeze);
	if (UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this)) L->SetFrozen(bFreeze);
}

void UDragonHuntSubsystem::ResetCamp()
{
	if (!bSpawned) return;
	if (Encounter && Encounter->IsActive()) Encounter->End();
	if (Captivity && Captivity->IsActive()) Captivity->Cancel();
	Projectiles.Reset();
	AlarmLeft = 0.f;
	HornQueue.Reset();
	for (FHuntPersonRt& T : Rt) { T.HornFreeAt = 0.0; T.Script = EHuntScript::None; }

	// The bench crowd and any other extra records go (the camp's roster is Hunt.json's).
	int32 Keep = 0;
	for (const FHuntCampDef& C : Def.Camps) Keep += C.People.Num();
	UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this);
	for (int32 i = People.Num() - 1; i >= Keep; --i)
	{
		if (People[i].TorchLight != INDEX_NONE && L) L->Unregister(People[i].TorchLight);
		UnbindActor(i);
	}
	if (People.Num() > Keep) { People.SetNum(Keep); Rt.SetNum(Keep); SortScratch.Reset(); }

	// The cart back in camp, parked (after a captivity it stands on the road).
	// (Collected first: Destroy's EndPlay removes the cart from Structures itself, so removing it here by
	// index as well took out the next structure, or ran past the end when the cart was the last.)
	TArray<ADragonCageCart*, TInlineAllocator<4>> Moved;
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
		if (ADragonCageCart* Cart = Cast<ADragonCageCart>(S.Get()))
			if (Cart->GetPhase() != ECartPhase::Parked || FVector::Dist2D(Cart->GetActorLocation() / DragonUnits::M, Cart->GetDef().PosM) > 1.0)
				Moved.Add(Cart);   // (parked on the road counts: a captivity cancelled before the haul leaves it there)
	for (ADragonCageCart* Cart : Moved)
	{
		const FHuntStructureDef SD = Cart->GetDef();
		const int32 Camp = Cart->GetCamp();
		Structures.Remove(Cart);
		Cart->Destroy();
		SpawnStructure(Camp, SD);
	}
	for (FHuntCampDef& C : Def.Camps) for (FHuntSpot& S : C.Spots) S.Taken = INDEX_NONE;
	for (int32 i = 0; i < People.Num(); ++i) { People[i].SpotTaken = INDEX_NONE; PlaceForHour(i); }
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
		if (ADragonNetRack* Rack = Cast<ADragonNetRack>(S.Get()))
			if (Def.Camps.IsValidIndex(Rack->GetCamp())) Rack->Restock(Def.Camps[Rack->GetCamp()].NetsStock);
	CampT = 1.f;   // braziers and torches follow the hour on the next tick
	UE_LOG(LogDragon, Log, TEXT("[Hunt] camp reset (%.2f h)"), HoursNow());
}

void UDragonHuntSubsystem::SpawnBenchCrowd(int32 N)
{
	if (!bSpawned || Def.Camps.Num() == 0 || N <= 0) return;
	const FHuntCampDef& C = Def.Camps[0];
	const FVector DragonM = PawnRef.IsValid() ? PawnRef->GetPosM() : C.CentreM;
	for (int32 k = 0; k < N; ++k)
	{
		DragonCore::Hunt::Rng PR(1000u + (uint32)k);
		FHuntPerson P;
		P.Id = FName(*FString::Printf(TEXT("bench_%02d"), k));
		P.Role = EHuntRole::Crew;
		P.Camp = 0;
		P.Seed = 1000u + (uint32)k;
		P.Phase = (float)PR.Range(0.0, 10.0);
		P.Speed = (float)PR.Range(1.25, 1.6);
		const float A = 2.f * PI * k / N + (float)PR.Range(-0.1, 0.1);
		const float Rad = (float)PR.Range(25.0, 40.0);
		P.PosM = C.CentreM + FVector(FMath::Cos(A) * Rad, FMath::Sin(A) * Rad, 0.0);
		P.PosM.Z = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
		P.YawRad = FMath::Atan2(DragonM.Y - P.PosM.Y, DragonM.X - P.PosM.X);
		P.HeadYawRad = P.YawRad;
		P.Mind.St = EHuntState::Alert;
		P.Mind.Aware = 1.2;
		P.Mind.bHasPoi = true;
		P.Mind.Poi = DragonBridge::ToVec3(DragonM);
		P.Act = EHuntAct::Roused;
		P.PerceiveT = (float)PR.Range(0.0, 0.1);
		P.BgLum = 0.7f;
		People.Add(P);
		FHuntPersonRt& T = Rt.AddDefaulted_GetRef();
		T.WantYaw = P.YawRad;
		T.MoveAcc = (float)PR.Range(0.0, 0.5);
	}
	if (Encounter && !Encounter->IsActive()) Encounter->Begin(this, 0, DragonM);
	AlarmLeft = HuntSub_AlarmS;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] bench crowd +%d (people=%d)"), N, People.Num());
}

void UDragonHuntSubsystem::StagePerson(int32 Person, const FVector& PosM, float YawRad, EHuntState State, EHuntAct Act, float KnockedForS)
{
	if (!People.IsValidIndex(Person)) return;
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	ReleaseSpot(P);
	T.NumSteps = 0;
	T.ShoveT = -1.f;
	T.WakeIn = -1.f;
	T.Script = EHuntScript::None;
	P.Path.Reset();
	P.bInside = false;
	P.bMoving = false;
	P.VelM = FVector::ZeroVector;
	P.PosM = FVector(PosM.X, PosM.Y, Terrain.HeightAt(PosM.X, PosM.Y));   // feet on the ground
	P.YawRad = YawRad;
	P.HeadYawRad = YawRad;
	T.WantYaw = YawRad;
	P.Duty = EHuntDuty::None;
	P.Act = Act;
	P.Sit = (Act == EHuntAct::Eat || Act == EHuntAct::Sit) ? 1.f : 0.f;
	P.Mind = FHuntMind();
	P.Mind.St = State;
	switch (State)
	{
	case EHuntState::Knocked:
		// S4 holds for a staged knock too: the total is a legal 60 s, the shot sees part of it.
		P.Mind.KnockTotal = 60.0;
		P.Mind.KnockLeft = KnockedForS > 0.f ? FMath::Min<double>(KnockedForS, 60.0) : 60.0;
		P.KnockedYawRad = YawRad;
		break;
	case EHuntState::GettingUp:
		P.Mind.GetUpLeft = KnockedForS > 0.f ? FMath::Min<double>(KnockedForS, DragonCore::Hunt::GetUpS) : DragonCore::Hunt::GetUpS;
		break;
	case EHuntState::Staggered:
		P.Mind.StaggerLeft = KnockedForS > 0.f ? KnockedForS : 2.0;
		break;
	case EHuntState::Alert:
		P.Mind.Aware = 1.2;
		break;
	case EHuntState::Suspicious:
	case EHuntState::Investigate:
	case EHuntState::Search:
		P.Mind.Aware = 0.5;
		break;
	default:
		break;
	}
	if (PawnRef.IsValid()) { P.Mind.bHasPoi = true; P.Mind.Poi = Sample.PosM; }
	// A staged frame needs its actor now, whatever the per-frame budget says.
	P.Tier = 0;
	if (P.Actor == INDEX_NONE) BindActor(Person);
	if (ADragonPerson* A = GetActorFor(Person))
	{
		A->SetTier(0);
		T.LastTier = 0;
		A->UpdateFromRecord(P, 0.f, Clock, PawnRef.IsValid() ? DragonBridge::ToFVector(Sample.PosM) : P.PosM + FVector(10.0, 0.0, 0.0));
	}
}

void UDragonHuntSubsystem::StageScript(int32 Person, EHuntScript Mode, const FVector& DirM, float SpeedMS)
{
	if (!People.IsValidIndex(Person)) return;
	FHuntPersonRt& T = Rt[Person];
	T.Script = Mode;
	T.ScriptFromM = People[Person].PosM;
	T.ScriptDirM = DirM.GetSafeNormal2D();
	T.ScriptSpeed = SpeedMS;
	T.ScriptT0 = Clock;
}

void UDragonHuntSubsystem::ForceAlert(FName CampId)
{
	int32 Camp = INDEX_NONE;
	for (int32 c = 0; c < Def.Camps.Num(); ++c) if (Def.Camps[c].Id == CampId || CampId.IsNone()) { Camp = c; break; }
	if (Camp == INDEX_NONE || !bSpawned) return;
	const FVector DragonM = PawnRef.IsValid() ? PawnRef->GetPosM() : Def.Camps[Camp].CentreM;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		if (P.Camp != Camp || P.IsDown() || P.Mind.St == EHuntState::Duty) continue;
		if (P.bInside) Wake(i);
		ReleaseSpot(P);
		Rt[i].NumSteps = 0;
		P.Path.Reset();
		P.Mind.St = EHuntState::Alert;
		P.Mind.Aware = FMath::Max(P.Mind.Aware, 1.2);
		P.Mind.StateT = 0.0;
		P.Mind.LostT = 0.0;
		P.Mind.bHasPoi = true;
		P.Mind.Poi = DragonBridge::ToVec3(DragonM);
		P.Act = EHuntAct::Roused;
	}
	AlarmLeft = HuntSub_AlarmS;
	if (Encounter && !Encounter->IsActive())
	{
		Encounter->Begin(this, Camp, DragonM);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] encounter begin camp=%s (forced)"), *Def.Camps[Camp].Id.ToString());
	}
}

// --- telemetry -----------------------------------------------------------------------------------

void UDragonHuntSubsystem::TickTelemetry(float Dt, double TickMs)
{
	FHuntTelemetry& T = Telemetry;
	T.Stage = GetStage();
	const ADragonPawn* Pawn = PawnRef.Get();
	const UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	T.Bind = Rc ? Rc->GetBind() : 0.f;
	T.Weariness = Rc ? Rc->GetWeariness() : 0.f;
	T.Strain = Rc ? Rc->GetStrain() : 0.f;
	T.Projectiles = Projectiles.CountLive();
	T.TierA = T.TierB = T.TierC = T.Alert = T.Down = 0;
	for (const FHuntPerson& P : People)
	{
		if (P.Tier == 0) ++T.TierA; else if (P.Tier == 1) ++T.TierB; else if (P.Tier == 2) ++T.TierC;
		if (P.Mind.St == EHuntState::Alert) ++T.Alert;
		if (P.IsDown()) ++T.Down;
	}
	T.GameThreadMs = TickMs;
	T.Ensures = EnsureCount;
	// The average over the last whole 2 s window (the first window reports its running average).
	GtAccum += TickMs;
	++GtFrames;
	GtWindowT += Dt;
	if (GtWindowT >= 2.f || T.GameThreadMsAvg <= 0.0)
	{
		T.GameThreadMsAvg = GtFrames > 0 ? GtAccum / GtFrames : 0.0;
		if (GtWindowT >= 2.f) { GtWindowT = 0.f; GtAccum = 0.0; GtFrames = 0; }
	}

	TelemetryT += Dt;
	if (TelemetryT < 0.5f) return;
	const float WindowS = TelemetryT;
	TelemetryT = 0.f;
	if (!bTelemetryOn)
	{
		for (double& Ms : PhaseMs) Ms = 0.0;
		return;
	}
	const FString Stage = HuntSub_Lower(DragonCore::Hunt::StageName(T.Stage));
	const float StageT = (Encounter && Encounter->IsActive()) ? Encounter->GetStageTime() : 0.f;
	// The most aware man (and what he has of him): below Alert the camp's eyes are otherwise silent.
	int32 MaxI = INDEX_NONE;
	for (int32 i = 0; i < People.Num(); ++i)
		if (!People[i].bInside && (MaxI == INDEX_NONE || People[i].Mind.Aware > People[MaxI].Mind.Aware)) MaxI = i;
	const FString MaxAware = People.IsValidIndex(MaxI)
		? FString::Printf(TEXT("%.2f@%s vis=%.2f trans=%.2f d=%.0f"), People[MaxI].Mind.Aware, *People[MaxI].Id.ToString(), People[MaxI].Vis, People[MaxI].Trans,
			Pawn ? FVector::Dist(People[MaxI].PosM, Pawn->GetPosM()) : 0.0)
		: FString(TEXT("-"));
	// M6a: Heat on his island, Reach, the doctrines arrived, the pack (state, hounds' modes), the free-roam planner.
	FString Wl;
	{
		const FName Isle = Pawn ? IslandOf(Pawn->GetPosM()) : NAME_None;
		int32 Arrived = 0;
		for (int32 d = 0; d < (int32)DragonCore::Hunt::Wall::Doctrine::Count; ++d) Arrived += Wall.Arrived((DragonCore::Hunt::Wall::Doctrine)d) ? 1 : 0;
		FString Modes;
		for (int32 h = 0; h < NumHounds; ++h) Modes += FString(h ? TEXT(",") : TEXT("")) + DragonBridge::ToF(DragonCore::Hunt::Scent::ModeName(Hounds[h].M));
		static const TCHAR* PackNames[] = { TEXT("off"), TEXT("kennel"), TEXT("out"), TEXT("home") };
		Wl = FString::Printf(TEXT(" heat=%s:%.2f reach=%d sticks=%d doctrines=%d pack=%s[%s] breaks=%d roam=%s"), *Isle.ToString(),
			Wall.GetHeat(DragonBridge::ToStd(Isle.ToString())), GetReachAt(Isle), Wall.Read().Sticks, Arrived, PackNames[(int32)PackState], *Modes, PackBreaks, *FreeRoamWhy);
		// M6b: falcons up/marking, beacons lit, boats out, false sticks
		if (M6b.IsValid())
		{
			const FHuntM6b& S6 = M6();
			int32 Up = 0, Marking = 0;
			for (const FHuntFalconRec& F : S6.Falcons) { Up += F.Mind.M != DragonCore::Hunt::Falcon::Mode::Block ? 1 : 0; Marking += F.bWasMarking ? 1 : 0; }
			Wl += FString::Printf(TEXT(" falcons=%d/%d beacons=%d ships=%d false=%d"), Marking, Up, S6.Relay.CountIn(DragonCore::Hunt::Beacon::State::Lit), S6.Ships.Num(), Wall.Read().Fouled);
		}
	}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] stage=%s st=%.1f bind=%.0f wear=%.0f strain=%.0f proj=%d wind=%d tierA=%d tierB=%d alert=%d down=%d gt=%.2f gtavg=%.2f ens=%d maxAware=%s nets=%d/%d%s"),
		*Stage, StageT, T.Bind, T.Weariness, T.Strain, T.Projectiles, Encounter ? Encounter->GetWindingUp() : 0, T.TierA, T.TierB, T.Alert, T.Down,
		T.GameThreadMs, T.GameThreadMsAvg, T.Ensures, *MaxAware, Projectiles.GetHitCount(), Projectiles.GetHitCount() + Projectiles.GetMissCount(), *Wl);
	if (bTelemetryVerbose)
	{
		// Per phase, ms per frame over the last half second (sample, tiers, minds, encounter, movement, nets, captivity, visuals).
		const double F = FMath::Max(1.0, WindowS / FMath::Max(1e-3, (double)Dt));
		UE_LOG(LogDragon, Log, TEXT("[Hunt] gt phases sample=%.3f tiers=%.3f minds=%.3f enc=%.3f move=%.3f nets=%.3f cap=%.3f vis=%.3f people=%d"),
			PhaseMs[0] / F, PhaseMs[1] / F, PhaseMs[2] / F, PhaseMs[3] / F, PhaseMs[4] / F, PhaseMs[5] / F, PhaseMs[6] / F, PhaseMs[7] / F, People.Num());
	}
	for (double& Ms : PhaseMs) Ms = 0.0;
}

// --- clock helpers -------------------------------------------------------------------------------

float UDragonHuntSubsystem::HoursNow() const
{
	const ADragonSky* Sky = ADragonSky::Get(this);
	return Sky ? Sky->Hours : 12.f;
}

int64 UDragonHuntSubsystem::DayNow() const
{
	const UDragonGameInstance* GI = UDragonGameInstance::Get(this);
	if (GI && GI->GetPlayMode() == EDragonPlayMode::Saga)
		if (const UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(this)) return WSS->GetDay();
	return HuntDay;
}
