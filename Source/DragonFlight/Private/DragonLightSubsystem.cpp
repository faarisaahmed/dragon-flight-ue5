#include "DragonLightSubsystem.h"
#include "DragonFlight.h"
#include "DragonSky.h"
#include "DragonFX.h"
#include "Core/DragonPerception.h"
#include "Components/PointLightComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"

// Gameplay lights (ROADMAP M2; SYS_Hunters §3.4). Light is the stealth resource: the same number the
// HUD's exposure eye shows is the one every observer's perception reads (AmbientAt), so "am I lit?" has
// one answer. Rendering is a thin skin over the registry: 8 pooled point lights near the camera and
// flame sprites on ADragonFX's hunt channel; a light the camera can't see costs nothing but its record.

namespace
{
	constexpr int32 PoolSize = 8;
	constexpr float PoolRangeM = 300.f;       // real point lights within this of the camera
	constexpr float FlameRangeM = 250.f;      // flame and ember sprites within this
	constexpr float ColumnRangeM = 1600.f;    // a campfire's smoke column is drawn within this (a camp reads from 1 km)
	constexpr float ColumnRate = 1.4f;        // column puffs per second
	constexpr float DownwashRangeM = 14.f;
	constexpr float RainSnuffAt = 0.6f;

	const FLinearColor FireOrange(1.f, 0.42f, 0.10f);
	const FLinearColor FireDeep(0.75f, 0.16f, 0.03f);
	const FLinearColor FireGold(1.f, 0.62f, 0.22f);

	/** Per kind: rendered candelas, rendered reach (cm), flame size (cm), flame sprites/s. */
	struct FKindLook { float Candelas; float ReachCm; float FlameCm; float FlameRate; float Embers; float Smoke; };
	FKindLook LookOf(EDragonLightKind K)
	{
		// A fire seen at night: auto exposure adapts to the moon's ~1.5 lux, so a few hundred to a few
		// thousand candelas reads as firelight without blowing the camp out. The render reach is much
		// shorter than the gameplay radius: the gameplay radius is "can a watchman see him by it".
		switch (K)
		{
		// Playtest round 2: the camp's night pools were wide and blew the man by the fire out to white:
		// braziers -40 % candelas and -25 % reach, the campfire -30 % and -20 %.
		case EDragonLightKind::Brazier:   return { 840.f, 1950.f, 55.f, 14.f, 3.f, 1.2f };
		case EDragonLightKind::Campfire:  return { 1260.f, 1760.f, 80.f, 18.f, 4.f, 1.8f };
		case EDragonLightKind::DoorTorch: return { 380.f, 1300.f, 28.f, 9.f, 1.5f, 0.6f };
		case EDragonLightKind::HandTorch: return { 320.f, 1200.f, 24.f, 9.f, 1.5f, 0.6f };
		case EDragonLightKind::Lantern:   return { 160.f, 900.f, 0.f, 0.f, 0.f, 0.f };   // glass: no open flame
		case EDragonLightKind::Beacon:    return { 9000.f, 7000.f, 200.f, 26.f, 8.f, 3.f };
		case EDragonLightKind::Forge:     return { 3000.f, 3500.f, 70.f, 14.f, 6.f, 1.5f };
		default:                          return { 800.f, 2000.f, 40.f, 10.f, 2.f, 1.f };
		}
	}

	bool IsTorch(EDragonLightKind K) { return K == EDragonLightKind::DoorTorch || K == EDragonLightKind::HandTorch; }
	bool CanIgnite(EDragonLightKind K) { return K == EDragonLightKind::Brazier || K == EDragonLightKind::Campfire || K == EDragonLightKind::Beacon || K == EDragonLightKind::Forge; }

	/** A cheap per-light hash so each flame flickers to its own rhythm, the same every run. */
	float Hash01(uint32 X)
	{
		X ^= X >> 16; X *= 0x7feb352du; X ^= X >> 15; X *= 0x846ca68bu; X ^= X >> 16;
		return (X & 0xFFFFFF) / 16777215.f;
	}

	/** Count of events with Rate per second that fall in (T0, T1]: deterministic emission without a
	 *  per-light accumulator (FlameT is the light's own clock). */
	int32 Emits(float T0, float T1, float Rate)
	{
		if (Rate <= 0.f || T1 <= T0) return 0;
		return FMath::Max(0, (int32)FMath::FloorToInt(T1 * Rate) - (int32)FMath::FloorToInt(T0 * Rate));
	}
}

UDragonLightSubsystem* UDragonLightSubsystem::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UDragonLightSubsystem>() : nullptr;
}

bool UDragonLightSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	// Game and PIE only: the builder and preview worlds have no gameplay lights.
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UDragonLightSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Lights.Reserve(64);
	FreeIds.Reserve(16);
	// The pool actor is made on the first Register, not here: a world with no gameplay lights
	// (-NoHunt, the AutoShot A/B) must not gain eight hidden point lights.
}

void UDragonLightSubsystem::Deinitialize()
{
	if (PoolActor) PoolActor->Destroy();
	PoolActor = nullptr;
	Pool.Reset();
	PoolOwner.Reset();
	Lights.Reset();
	FreeIds.Reset();
	OnChanged.Clear();
	Super::Deinitialize();
}

TStatId UDragonLightSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonLightSubsystem, STATGROUP_Tickables);
}

float UDragonLightSubsystem::DefaultRadius(EDragonLightKind Kind)
{
	switch (Kind)
	{
	case EDragonLightKind::Brazier:   return 60.f;
	case EDragonLightKind::Campfire:  return 20.f;
	case EDragonLightKind::DoorTorch: return 15.f;
	case EDragonLightKind::HandTorch: return 14.f;
	case EDragonLightKind::Lantern:   return 10.f;
	case EDragonLightKind::Beacon:    return 400.f;
	case EDragonLightKind::Forge:     return 95.f;
	default:                          return 20.f;
	}
}

float UDragonLightSubsystem::DefaultSnuffHold(EDragonLightKind Kind)
{
	// Torches and lanterns go out at once under his wings; a basket of coals takes a moment of it.
	switch (Kind)
	{
	case EDragonLightKind::Brazier:  return 1.2f;
	case EDragonLightKind::Campfire: return 1.2f;
	case EDragonLightKind::Forge:    return 2.5f;
	case EDragonLightKind::Beacon:   return 4.f;
	default:                         return 0.f;
	}
}

int32 UDragonLightSubsystem::Register(const FDragonGameLight& Light)
{
	int32 Id;
	if (FreeIds.Num()) Id = FreeIds.Pop(EAllowShrinking::No);
	else { Id = Lights.Num(); Lights.AddDefaulted(); }
	FDragonGameLight& L = Lights[Id];
	L = Light;
	if (L.RadiusM <= 0.f) L.RadiusM = DefaultRadius(L.Kind);
	L.SnuffAccum = 0.f;
	L.RainLeft = -1.f;
	L.FlameT = 10.f * Hash01((uint32)Id * 2654435761u + 17u);   // de-phase the flicker of neighbours
	L.PoolSlot = INDEX_NONE;
	L.bAlive = true;

	if (!PoolActor)
	{
		UWorld* World = GetWorld();
		if (World)
		{
			FActorSpawnParameters SP;
			SP.ObjectFlags |= RF_Transient;
			SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			AActor* A = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, SP);
			if (A)
			{
				USceneComponent* Root = NewObject<USceneComponent>(A, TEXT("Root"), RF_Transient);
				Root->SetMobility(EComponentMobility::Movable);
				A->SetRootComponent(Root);
				Root->RegisterComponent();
				Pool.Reserve(PoolSize);
				PoolOwner.Init(INDEX_NONE, PoolSize);
				for (int32 i = 0; i < PoolSize; ++i)
				{
					UPointLightComponent* P = NewObject<UPointLightComponent>(A, NAME_None, RF_Transient);
					P->SetMobility(EComponentMobility::Movable);
					P->SetIntensityUnits(ELightUnits::Candelas);
					// No shadows: eight shadowed point lights would cost more than the whole hunt budget
					// (SYS_Hunters §9.7); the flames' own sprites and the people's silhouettes read without.
					P->SetCastShadows(false);
					P->SetUseTemperature(false);
					P->SetAbsolute(true, true, true);
					P->SetupAttachment(Root);
					P->SetVisibility(false);
					P->RegisterComponent();
					Pool.Add(P);
				}
				PoolActor = A;
			}
		}
	}
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] light %d registered (%s, r=%.0f m, lit=%d)"), Id, *L.Owner.ToString(), L.RadiusM, L.bLit ? 1 : 0);
	return Id;
}

void UDragonLightSubsystem::Unregister(int32 Id)
{
	if (!Lights.IsValidIndex(Id) || !Lights[Id].bAlive) return;
	FDragonGameLight& L = Lights[Id];
	if (L.PoolSlot != INDEX_NONE && Pool.IsValidIndex(L.PoolSlot))
	{
		if (UPointLightComponent* P = Pool[L.PoolSlot]) P->SetVisibility(false);
		PoolOwner[L.PoolSlot] = INDEX_NONE;
	}
	L.PoolSlot = INDEX_NONE;
	L.bAlive = false;
	const bool bWasLit = L.bLit;
	L.bLit = false;
	FreeIds.Add(Id);
	if (bWasLit) OnChanged.Broadcast(Id, L, EDragonLightChange::Removed);
}

void UDragonLightSubsystem::SetPos(int32 Id, const FVector& PosM)
{
	if (Lights.IsValidIndex(Id) && Lights[Id].bAlive) Lights[Id].PosM = PosM;
}

void UDragonLightSubsystem::SetLit(int32 Id, bool bLit, EDragonLightChange Why)
{
	if (!Lights.IsValidIndex(Id) || !Lights[Id].bAlive) return;
	if (Lights[Id].bLit == bLit) return;
	Change(Id, bLit, Why);
}

const FDragonGameLight* UDragonLightSubsystem::Find(int32 Id) const
{
	return Lights.IsValidIndex(Id) && Lights[Id].bAlive ? &Lights[Id] : nullptr;
}

void UDragonLightSubsystem::ForEachLight(TFunctionRef<void(int32 Id, const FDragonGameLight& L)> Fn) const
{
	for (int32 i = 0; i < Lights.Num(); ++i)
		if (Lights[i].bAlive) Fn(i, Lights[i]);
}

float UDragonLightSubsystem::AmbientAt(const FVector& PosM) const
{
	return FMath::Clamp(Daylight + LightOnlyAt(PosM), 0.f, 1.f);
}

float UDragonLightSubsystem::LightOnlyAt(const FVector& PosM, int32* OutBestId) const
{
	// The BEST light, not the sum (SYS_Hunters §3.4: "max over lights"): two braziers don't make
	// noon, and the number stays in 0..1 by construction.
	float Best = 0.f;
	int32 BestId = INDEX_NONE;
	for (int32 i = 0; i < Lights.Num(); ++i)
	{
		const FDragonGameLight& L = Lights[i];
		if (!L.bAlive || !L.bLit || L.RadiusM <= 0.f) continue;
		const float D2 = (float)FVector::DistSquared(PosM, L.PosM);
		if (D2 >= L.RadiusM * L.RadiusM) continue;
		const float V = (1.f - FMath::Sqrt(D2) / L.RadiusM) * L.Intensity;
		if (V > Best) { Best = V; BestId = i; }
	}
	if (OutBestId) *OutBestId = BestId;
	return FMath::Clamp(Best, 0.f, 1.f);
}

bool UDragonLightSubsystem::IsInLightRadius(const FVector& PosM) const
{
	for (const FDragonGameLight& L : Lights)
		if (L.bAlive && L.bLit && FVector::DistSquared(PosM, L.PosM) < L.RadiusM * L.RadiusM) return true;
	return false;
}

int32 UDragonLightSubsystem::NumLit() const
{
	int32 N = 0;
	for (const FDragonGameLight& L : Lights) if (L.bAlive && L.bLit) ++N;
	return N;
}

void UDragonLightSubsystem::Change(int32 Id, bool bLit, EDragonLightChange Why)
{
	FDragonGameLight& L = Lights[Id];
	L.bLit = bLit;
	L.SnuffAccum = 0.f;
	L.RainLeft = -1.f;
	if (!bLit && L.PoolSlot != INDEX_NONE && Pool.IsValidIndex(L.PoolSlot))
	{
		// Out now, not at the next pool pass: a snuffed torch that keeps glowing for 0.2 s reads as a bug.
		if (UPointLightComponent* P = Pool[L.PoolSlot]) P->SetVisibility(false);
		PoolOwner[L.PoolSlot] = INDEX_NONE;
		L.PoolSlot = INDEX_NONE;
	}
	static const TCHAR* WhyNames[] = { TEXT("lit"), TEXT("snuffed"), TEXT("tipped"), TEXT("rained"), TEXT("removed") };
	UE_LOG(LogDragon, Log, TEXT("[Hunt] light %d (%s) %s"), Id, *L.Owner.ToString(), WhyNames[FMath::Clamp((int32)Why, 0, 4)]);
	OnChanged.Broadcast(Id, L, Why);
}

void UDragonLightSubsystem::FillEnvironment()
{
	ADragonSky* S = Sky.Get();
	if (!S)
	{
		S = ADragonSky::Get(this);
		Sky = S;
	}
	FHuntEnvironment E;
	if (S)
	{
		const FDragonWeatherState& W = S->GetWeatherState();
		E.SunElevDeg = S->GetSunElevation();
		// The sun light shines FROM the sun: its forward vector points away from it.
		if (S->Sun)
		{
			const FVector F = -S->Sun->GetForwardVector();
			E.SunAzRad = FMath::Atan2(F.Y, F.X);
		}
		// Cover runs 0.12 (Clear) .. 0.95 (Storm); perception's Overcast is 0 for a fair sky and 1 for
		// a lid of cloud, so Fair (0.38) reads 0.19, Overcast (0.82) 0.81, Rain 0.93, Storm 1.
		E.Overcast = FMath::Clamp((W.Cover - 0.25f) / 0.7f, 0.f, 1.f);
		E.Rain = FMath::Clamp(W.Rain, 0.f, 1.f);
		E.bFog = S->Weather == EDragonWeather::Fog;
		E.bStorm = S->Weather == EDragonWeather::Storm;
		E.bMoonUp = false;      // the sky exposes no moon direction yet (DragonPerception.h)
		E.bAurora = false;
		E.bLightning = S->Lightning && S->Lightning->IsVisible();
	}
	Env = E;
	Daylight = (float)DragonCore::Hunt::Perception::Daylight(Env);
}

void UDragonLightSubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	// Paused: FTickableGameObject doesn't tick us at all. Frozen (AutoShot): the sky may still be
	// read so a staged hour is right, but the flicker and the rain clocks stand still.
	FillEnvironment();
	if (Lights.Num() == FreeIds.Num()) return;     // nothing registered (or all removed)
	const float Dt = bFrozen ? 0.f : FMath::Min(DeltaTime, 0.1f);

	// Downwash bookkeeping: ApplyDownwash adds (Strength + 0.5) * Dt, this takes 0.5 * Dt back, so a
	// light under steady wash charges at Strength per second and one he has left drains on its own.
	for (FDragonGameLight& L : Lights)
	{
		if (!L.bAlive) continue;
		L.SnuffAccum = FMath::Max(0.f, L.SnuffAccum - 0.5f * Dt);
	}
	if (!bFrozen) TickRain(Dt);

	FVector CamM = FVector::ZeroVector;
	bool bCam = false;
	if (const UWorld* World = GetWorld())
		if (const APlayerController* PC = World->GetFirstPlayerController())
			if (PC->PlayerCameraManager) { CamM = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M; bCam = true; }
	if (!bCam) return;

	// The pool is re-chosen 5 times a second (lights don't move much), the flicker every frame.
	PoolT -= DeltaTime;
	if (PoolT <= 0.f) { PoolT = 0.2f; UpdatePool(CamM); }
	EmitFlames(Dt, CamM);
	for (FDragonGameLight& L : Lights) if (L.bAlive && L.bLit) L.FlameT += Dt;

	for (int32 s = 0; s < Pool.Num(); ++s)
	{
		const int32 Id = PoolOwner.IsValidIndex(s) ? PoolOwner[s] : INDEX_NONE;
		UPointLightComponent* P = Pool[s];
		if (!P || !Lights.IsValidIndex(Id)) continue;
		const FDragonGameLight& L = Lights[Id];
		const FKindLook K = LookOf(L.Kind);
		// Warm flicker: two slow beats and a fast jitter, each light on its own phase. Frozen: steady.
		const float T = L.FlameT;
		const float H = Hash01((uint32)Id + 991u);
		const float Flick = bFrozen ? 0.9f : 0.84f + 0.07f * FMath::Sin(T * (7.1f + 2.f * H)) + 0.05f * FMath::Sin(T * (13.7f + 3.f * H) + 1.3f) + 0.04f * FMath::Sin(T * 31.f + H * 6.f);
		P->SetIntensity(K.Candelas * L.Intensity * Flick);
		// The flame dances a little, so the shadows-that-aren't and the lit ground move with it.
		const FVector Wobble = bFrozen ? FVector::ZeroVector : FVector(FMath::Sin(T * 5.3f + H * 9.f), FMath::Sin(T * 4.1f + H * 3.f), 0.f) * 6.f;
		P->SetWorldLocation(L.PosM * DragonUnits::M + FVector(0.0, 0.0, L.Kind == EDragonLightKind::Campfire ? 120.0 : 25.0) + Wobble);
	}
}

void UDragonLightSubsystem::UpdatePool(const FVector& CamM)
{
	if (Pool.Num() == 0) return;
	// The 8 nearest lit lights within 300 m of the camera, by insertion into a fixed list (no allocation).
	int32 Best[PoolSize];
	float BestD2[PoolSize];
	int32 NBest = 0;
	const float Range2 = PoolRangeM * PoolRangeM;
	for (int32 i = 0; i < Lights.Num(); ++i)
	{
		const FDragonGameLight& L = Lights[i];
		if (!L.bAlive || !L.bLit) continue;
		const float D2 = (float)FVector::DistSquared(CamM, L.PosM);
		if (D2 > Range2) continue;
		if (NBest == PoolSize && D2 >= BestD2[NBest - 1]) continue;
		int32 k = NBest < PoolSize ? NBest++ : NBest - 1;
		while (k > 0 && BestD2[k - 1] > D2) { Best[k] = Best[k - 1]; BestD2[k] = BestD2[k - 1]; --k; }
		Best[k] = i; BestD2[k] = D2;
	}
	// Release slots whose light fell out of the set; keep the rest where they are (no pops).
	for (int32 s = 0; s < Pool.Num(); ++s)
	{
		const int32 Id = PoolOwner[s];
		if (Id == INDEX_NONE) continue;
		bool bKeep = false;
		for (int32 b = 0; b < NBest; ++b) if (Best[b] == Id) { bKeep = true; break; }
		if (!bKeep)
		{
			if (Pool[s]) Pool[s]->SetVisibility(false);
			if (Lights.IsValidIndex(Id)) Lights[Id].PoolSlot = INDEX_NONE;
			PoolOwner[s] = INDEX_NONE;
		}
	}
	for (int32 b = 0; b < NBest; ++b)
	{
		FDragonGameLight& L = Lights[Best[b]];
		if (L.PoolSlot != INDEX_NONE) continue;
		int32 Free = INDEX_NONE;
		for (int32 s = 0; s < Pool.Num(); ++s) if (PoolOwner[s] == INDEX_NONE) { Free = s; break; }
		if (Free == INDEX_NONE) break;
		UPointLightComponent* P = Pool[Free];
		if (!P) continue;
		const FKindLook K = LookOf(L.Kind);
		P->SetAttenuationRadius(K.ReachCm);
		P->SetSourceRadius(FMath::Max(10.f, K.FlameCm * 0.5f));
		P->SetLightColor(FLinearColor(L.Colour));
		// (FIX_WorldRealism) a campfire's light hangs in its flames, ~1.2 m up, not at the coals: 25 cm up, the
		// hearth's stones 0.8 m off took ~2000 lux under a night exposure and the ring burned out to a white blob
		P->SetWorldLocation(L.PosM * DragonUnits::M + FVector(0.0, 0.0, L.Kind == EDragonLightKind::Campfire ? 120.0 : 25.0));
		P->SetIntensity(K.Candelas * L.Intensity * 0.9f);
		P->SetVisibility(true);
		PoolOwner[Free] = Best[b];
		L.PoolSlot = Free;
	}
}

void UDragonLightSubsystem::EmitFlames(float Dt, const FVector& CamM)
{
	ADragonFX* FX = nullptr;
	const float Range2 = FlameRangeM * FlameRangeM;
	FVector Wind = FVector::ZeroVector;
	if (const ADragonSky* S = Sky.Get()) Wind = S->GetWind() * 0.25f;   // cm/s: flames lean, smoke drifts
	// Emission runs on the world's clock, not the flicker's: frozen (AutoShot) the fire keeps burning
	// at its steady rate so a night shot still has flames (the sprites are ADragonFX's and age on their own).
	const UWorld* World = GetWorld();
	if (!World) return;
	const float StepT = FMath::Min(World->GetDeltaSeconds(), 0.1f);
	const float Now = (float)FMath::Fmod(World->GetTimeSeconds(), 100000.0);
	for (int32 i = 0; i < Lights.Num(); ++i)
	{
		const FDragonGameLight& L = Lights[i];
		if (!L.bAlive || !L.bLit) continue;
		const float D2 = (float)FVector::DistSquared(CamM, L.PosM);
		// A camp's smoke column (playtest round 1: a camp you can see from a kilometre is a threat you can
		// read): big slow puffs that climb to ~40 m and lean with the wind, by day and night.
		if (L.Kind == EDragonLightKind::Campfire && D2 < ColumnRangeM * ColumnRangeM)
		{
			const float C1 = Now + 10.f * Hash01((uint32)i * 2654435761u + 7u);
			const int32 NCol = Emits(C1 - StepT, C1, ColumnRate);
			if (NCol > 0 && (FX || (FX = ADragonFX::Get(this)) != nullptr))
			{
				uint32 Seed = (uint32)i * 104729u + (uint32)FMath::FloorToInt(C1 * 31.f);
				auto R = [&Seed]() { Seed = Seed * 1664525u + 1013904223u; return ((Seed >> 8) & 0xFFFF) / 65535.f; };
				for (int32 k = 0; k < NCol; ++k)
				{
					FDragonPuff P;
					P.Channel = 1;
					P.Kind = EDragonPuff::Smoke;
					P.Pos = L.PosM * DragonUnits::M + FVector((R() - 0.5f) * 60.f, (R() - 0.5f) * 60.f, 150.f);
					P.Vel = FVector((R() - 0.5f) * 20.f, (R() - 0.5f) * 20.f, 160.f + 60.f * R()) + Wind * 0.5f;
					P.Drag = 0.12f; P.Buoyancy = 22.f;
					P.Life = 16.f + 6.f * R();
					P.Size0 = 220.f; P.Size1 = 1300.f + 500.f * R(); P.GrowPow = 0.7f;
					P.Colour0 = FLinearColor(0.20f, 0.19f, 0.18f); P.Colour1 = FLinearColor(0.42f, 0.42f, 0.44f);
					P.Intensity = 0.5f; P.FadeIn = 0.08f; P.Spin = (R() - 0.5f) * 0.15f;
					FX->Spawn(P);
				}
			}
		}
		if (D2 > Range2) continue;
		const FKindLook K = LookOf(L.Kind);
		if (K.FlameRate <= 0.f) continue;
		// Past 120 m a flame is a few pixels: half the sprites.
		const float Lod = D2 > 120.f * 120.f ? 0.5f : 1.f;
		const float T1 = Now + 10.f * Hash01((uint32)i * 2246822519u + 3u);
		const float T0 = T1 - StepT;
		// (FIX_WorldRealism) tongues, not a ball: more, smaller sprites stretched up their rise (the old round
		// sprites a flame's width across merged into one yellow blob in the camp shots)
		const int32 NFlame = Emits(T0, T1, K.FlameRate * 1.8f * Lod);
		const int32 NEmber = Emits(T0 + 0.37f, T1 + 0.37f, K.Embers * Lod);
		const int32 NSmoke = Emits(T0 + 0.71f, T1 + 0.71f, K.Smoke * Lod);
		if (NFlame + NEmber + NSmoke == 0) continue;
		if (!FX) { FX = ADragonFX::Get(this); if (!FX) return; }
		const FVector At = L.PosM * DragonUnits::M;
		uint32 Seed = (uint32)i * 7919u + (uint32)FMath::FloorToInt(T1 * 97.f);
		auto R = [&Seed]() { Seed = Seed * 1664525u + 1013904223u; return ((Seed >> 8) & 0xFFFF) / 65535.f; };
		const float W = K.FlameCm;
		for (int32 k = 0; k < NFlame; ++k)
		{
			FDragonPuff P;
			P.Channel = 1;
			P.Kind = EDragonPuff::Glow;
			const float A = R() * 2.f * PI, Rr = W * 0.35f * FMath::Sqrt(R());
			P.Pos = At + FVector(FMath::Cos(A) * Rr, FMath::Sin(A) * Rr, -W * 0.2f);
			P.Vel = FVector(0.f, 0.f, W * (1.6f + 1.2f * R())) + Wind * 0.4f;
			P.Drag = 1.5f; P.Buoyancy = W * 2.2f;
			P.Life = 0.35f + 0.3f * R();
			P.Size0 = W * (0.42f + 0.28f * R()); P.Size1 = W * 0.12f; P.GrowPow = 0.8f; P.Stretch = 0.22f;
			P.Colour0 = FMath::Lerp(FireGold, FireOrange, 0.35f + 0.65f * R()) * (2.6f + 1.4f * R()); P.Colour1 = FireDeep * 0.5f;
			P.FadeIn = 0.12f; P.Spin = R() - 0.5f;
			FX->Spawn(P);
		}
		for (int32 k = 0; k < NEmber; ++k)
		{
			FDragonPuff P;
			P.Channel = 1;
			P.Kind = EDragonPuff::Glow;
			P.Pos = At + FVector((R() - 0.5f) * W * 0.5f, (R() - 0.5f) * W * 0.5f, W * 0.2f);
			P.Vel = FVector((R() - 0.5f) * 60.f, (R() - 0.5f) * 60.f, 140.f + 180.f * R()) + Wind * 0.8f;
			P.Drag = 0.8f; P.Buoyancy = 40.f;
			P.Life = 1.f + 1.2f * R();
			P.Size0 = 5.f; P.Size1 = 3.f; P.Stretch = 0.004f;
			P.Colour0 = FireGold * 6.f; P.Colour1 = FireDeep * 1.5f;
			P.FadeIn = 0.02f;
			FX->Spawn(P);
		}
		for (int32 k = 0; k < NSmoke; ++k)
		{
			FDragonPuff P;
			P.Channel = 1;
			P.Kind = EDragonPuff::Smoke;
			P.Pos = At + FVector(0.f, 0.f, W * 0.9f);
			P.Vel = FVector((R() - 0.5f) * 30.f, (R() - 0.5f) * 30.f, 70.f + 50.f * R()) + Wind;
			P.Drag = 0.6f; P.Buoyancy = 35.f;
			P.Life = 3.f + 2.f * R();
			P.Size0 = W * 1.2f; P.Size1 = W * (4.f + 2.f * R());
			P.Colour0 = FLinearColor(0.16f, 0.15f, 0.14f); P.Colour1 = FLinearColor(0.3f, 0.3f, 0.31f);
			P.Intensity = 0.3f; P.FadeIn = 0.15f; P.Spin = (R() - 0.5f) * 0.4f;
			FX->Spawn(P);
		}
	}
}

void UDragonLightSubsystem::TickRain(float Dt)
{
	// SYS_Hunters §3.4: rain > 0.6 puts out unsheltered torches over 60-180 s (each its own time).
	const bool bWet = Env.Rain > RainSnuffAt;
	for (int32 i = 0; i < Lights.Num(); ++i)
	{
		FDragonGameLight& L = Lights[i];
		if (!L.bAlive || !L.bLit || L.bSheltered || !IsTorch(L.Kind)) continue;
		if (!bWet) { L.RainLeft = -1.f; continue; }
		if (L.RainLeft < 0.f) L.RainLeft = 60.f + 120.f * Hash01((uint32)i * 40503u + (uint32)FMath::FloorToInt(L.FlameT));
		L.RainLeft -= Dt;
		if (L.RainLeft <= 0.f) Change(i, false, EDragonLightChange::Rained);
	}
}

void UDragonLightSubsystem::ApplyDownwash(const FVector& CentreM, float Strength01, float Dt)
{
	if (Strength01 <= 0.f || Dt <= 0.f || bFrozen) return;
	const float R2 = DownwashRangeM * DownwashRangeM;
	for (int32 i = 0; i < Lights.Num(); ++i)
	{
		FDragonGameLight& L = Lights[i];
		if (!L.bAlive || !L.bLit || !L.bSnuffable) continue;
		// Horizontal reach: the wash spreads over the ground under him; a flame 3 m up still gets it.
		const float D2 = (float)FVector::DistSquaredXY(CentreM, L.PosM);
		if (D2 > R2 || FMath::Abs(L.PosM.Z - CentreM.Z) > 8.f) continue;
		// Harder at the centre of the wash than at its edge.
		const float S = Strength01 * (1.f - 0.5f * FMath::Sqrt(D2) / DownwashRangeM);
		if (L.SnuffHoldS <= 0.f)
		{
			// A torch in any real wash goes at once (the pawn only reports a wash above 0.02).
			if (S > 0.05f) Change(i, false, EDragonLightChange::Snuffed);
			continue;
		}
		// Coals take "1.2 s of it": a wash of 0.35 or more (hovering under ~7 m) counts full time,
		// a weaker one proportionally longer. + 0.5: Tick's drain, see there.
		L.SnuffAccum += (FMath::Min(1.f, S / 0.35f) + 0.5f) * Dt;
		if (L.SnuffAccum >= L.SnuffHoldS)
		{
			// The coals scatter as it goes: a gust of sparks and smoke.
			if (ADragonFX* FX = ADragonFX::Get(this))
			{
				const FVector At = L.PosM * DragonUnits::M;
				for (int32 k = 0; k < 6; ++k)
				{
					FDragonPuff P;
					P.Channel = 1;
					P.Kind = k < 4 ? EDragonPuff::Glow : EDragonPuff::Smoke;
					const float A = (k * 1.7f + i) * 1.3f;
					P.Pos = At;
					P.Vel = FVector(FMath::Cos(A), FMath::Sin(A), 0.3f) * (k < 4 ? 300.f : 120.f);
					P.Drag = 2.f; P.Gravity = k < 4 ? 200.f : 0.f; P.Buoyancy = k < 4 ? 0.f : 30.f;
					P.Life = k < 4 ? 0.8f : 2.5f;
					P.Size0 = k < 4 ? 6.f : 60.f; P.Size1 = k < 4 ? 3.f : 220.f; P.Stretch = k < 4 ? 0.004f : 0.f;
					P.Colour0 = k < 4 ? FireGold * 5.f : FLinearColor(0.2f, 0.19f, 0.18f); P.Colour1 = k < 4 ? FireDeep : FLinearColor(0.32f, 0.32f, 0.33f);
					P.Intensity = k < 4 ? 1.f : 0.35f;
					FX->Spawn(P);
				}
			}
			Change(i, false, EDragonLightChange::Snuffed);
		}
	}
}

void UDragonLightSubsystem::Ignite(const FVector& AtM, float RadiusM)
{
	// Fire is his weapon and his betrayer (SYS_Hunters §3.4): a spark near a cold brazier lights it.
	const float R2 = RadiusM * RadiusM;
	for (int32 i = 0; i < Lights.Num(); ++i)
	{
		const FDragonGameLight& L = Lights[i];
		if (!L.bAlive || L.bLit || !CanIgnite(L.Kind)) continue;
		if (FVector::DistSquared(AtM, L.PosM) > R2) continue;
		Change(i, true, EDragonLightChange::Lit);
	}
}

void UDragonLightSubsystem::TipOver(int32 Id)
{
	if (!Lights.IsValidIndex(Id) || !Lights[Id].bAlive) return;
	FDragonGameLight& L = Lights[Id];
	// The coals spill: a puff of smoke and a spray of embers where the basket was.
	if (ADragonFX* FX = ADragonFX::Get(this))
	{
		const FVector At = L.PosM * DragonUnits::M;
		for (int32 k = 0; k < 10; ++k)
		{
			FDragonPuff P;
			P.Channel = 1;
			const bool bEmber = k < 6 && L.bLit;
			P.Kind = bEmber ? EDragonPuff::Glow : EDragonPuff::Smoke;
			const float A = k * 2.39996f;
			P.Pos = At + FVector(0.f, 0.f, bEmber ? 0.f : -60.f);
			P.Vel = bEmber ? FVector(FMath::Cos(A) * 250.f, FMath::Sin(A) * 250.f, 200.f) : FVector(FMath::Cos(A) * 60.f, FMath::Sin(A) * 60.f, 90.f);
			P.Drag = bEmber ? 1.2f : 0.8f; P.Gravity = bEmber ? 600.f : 0.f; P.Buoyancy = bEmber ? 0.f : 40.f;
			P.Life = bEmber ? 1.1f : 3.5f;
			P.Size0 = bEmber ? 7.f : 80.f; P.Size1 = bEmber ? 3.f : 320.f; P.Stretch = bEmber ? 0.004f : 0.f;
			P.Colour0 = bEmber ? FireGold * 6.f : FLinearColor(0.24f, 0.22f, 0.2f); P.Colour1 = bEmber ? FireDeep : FLinearColor(0.38f, 0.37f, 0.37f);
			P.Intensity = bEmber ? 1.f : 0.45f; P.FadeIn = bEmber ? 0.f : 0.08f;
			FX->Spawn(P);
		}
	}
	if (L.bLit) Change(Id, false, EDragonLightChange::Tipped);
	else
	{
		// Already cold: still news to the camp (a brazier knocked flat), so it is broadcast.
		L.SnuffAccum = 0.f;
		OnChanged.Broadcast(Id, L, EDragonLightChange::Tipped);
	}
}
