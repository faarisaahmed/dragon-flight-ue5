#include "DragonHearths.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFX.h"
#include "DragonLightSubsystem.h"
#include "DragonPlacesSubsystem.h"
#include "DragonSky.h"
#include "DragonVillage.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonJson.h"
#include "Core/DragonPlacesCore.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/PointLightComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include <initializer_list>

// Settlements look lived in (ROADMAP M3 "house state"; IMPL_M3 §6.8): peat smoke over the roofs by day, door
// lamps at dusk, the beacon fires. Everything is drawn through ADragonFX's hunt channel (world fires; the
// dragon's own channel stays crisp) and UDragonLightSubsystem (the gameplay lights the hunt's perception and
// the point-light pool already know), so this actor owns no meshes and only one light: the far beacon's.
// It reads the plots once from UDragonPlacesSubsystem and re-chooses what it draws every 2 s, nearest first,
// so the cost is flat however many settlements the bake adds.

namespace
{
	constexpr float HearthTickS = 0.25f;           // 4 Hz on game time
	constexpr float ReselectS = 2.f;               // chimneys and lamps re-chosen this often
	constexpr double SmokeRangeM = 1500.0;
	constexpr double LampRangeM = 1200.0;
	constexpr int32 MaxChimneys = 96;              // the most roofs ever chosen; the live budget below decides how many smoke
	// (fix round 2: 96 chimneys of the larger round-1 puffs could overrun the hunt channel at dusk, beside the lamps)
	// Smoke shares ADragonFX's hunt channel (MaxHuntPuffs, 300) with the lamp glows, the beacons and the hunt's
	// fires: a chimney keeps ~3.4 puffs alive (one every 2 s x0.85-1.15, life 6-7.5 s). By day the smoke stays
	// at the M2 Bench's 48 chimneys' worth of puffs (it also bounds the overdraw of the wider puffs); at dusk
	// it gives way to the lamps. Past SmokeAllNearM only every second roof smokes, so a village's far edge
	// still shows smoke without the near roofs losing theirs.
	constexpr float ChimneyPuffsAlive = 3.4f;
	constexpr int32 DaySmokePuffs = 165;
	constexpr int32 HuntChannelReserve = 60;       // beacons (Austrvarða's tower: ~30), the hunt's own fires
	constexpr double SmokeAllNearM = 600.0;
	constexpr int32 MaxLampLights = 6;             // real DoorTorch gameplay lights (the nearest)
	constexpr int32 MaxLampGlows = 64;             // glow sprites: 2 alive each, inside the hunt channel's 300
	constexpr float PuffEveryS = 2.f;
	constexpr float LampSunDeg = 4.f;
	constexpr float SmokeFromHours = 5.5f;
	constexpr float SmokeToHours = 23.f;
	constexpr float ColdSeasonShift = 0.3f;        // Act III's cold: the fires are kept in all night
	constexpr double FlameNearM = 250.0;           // UDragonLightSubsystem draws a lit light's flames inside this (FlameRangeM)
	constexpr double BeaconFarM = 6000.0;          // beyond it a beacon is a spark on the horizon the sky already hides
	constexpr double PoolNearM = 300.0;            // and gives it a pooled point light inside this (PoolRangeM)
	constexpr double BeaconLightFarM = 2500.0;
	constexpr float DoorLampUpM = 1.4f;
	constexpr float TelemetryEveryS = 10.f;

	const FName AustrvardaId(TEXT("place_austrvarda"));
	const FName AustrvardaFlag(TEXT("austrvarda_lit"));
	const FName BeaconLightName(TEXT("HearthBeaconLight"));

	/** Ridge (smoke) height and door depth per kit kind, metres before scale (IMPL_M3 §6.8), for kits without stats. */
	struct FHearthKind { const TCHAR* Kind; float RidgeM; float DoorM; };
	const FHearthKind HearthKinds[] = {
		{ TEXT("cottage"), 4.8f, 5.1f }, { TEXT("turf"), 3.6f, 6.4f }, { TEXT("longhouse"), 5.5f, 6.9f }, { TEXT("hallhouse"), 6.5f, 7.5f },
		{ TEXT("tall"), 7.5f, 4.6f }, { TEXT("stilt"), 9.5f, 5.7f }, { TEXT("shed"), 3.2f, 3.4f }, { TEXT("blackhouse"), 3.4f, 3.6f },
		{ TEXT("bothy"), 2.6f, 2.4f }, { TEXT("turfhouse"), 4.3f, 4.4f }, { TEXT("stickhall"), 7.0f, 7.0f }, { TEXT("naust"), 3.0f, 5.5f } };

	bool HearthKindDefaults(const FString& Kind, float& RidgeM, float& DoorM)
	{
		for (const FHearthKind& K : HearthKinds)
			if (Kind == K.Kind) { RidgeM = K.RidgeM; DoorM = K.DoorM; return true; }
		return false;
	}

	/** House-like kinds of the pre-M3 village, for a world whose plots carry no role yet. */
	bool HearthIsHouseKind(const FString& Kind)
	{
		return Kind == TEXT("cottage") || Kind == TEXT("turf") || Kind == TEXT("longhouse") || Kind == TEXT("hallhouse") || Kind == TEXT("tall") || Kind == TEXT("stilt") || Kind == TEXT("turfhouse") || Kind == TEXT("blackhouse");
	}

	/**
	 * The kits' measurements (Data/Village/kit_stats.json, kit_norse_stats.json: each mesh's bounds; and
	 * kit_norse_sockets.json: smoke, door, ridgeH), read once. A packaged game without Data/ falls back to the
	 * table above. Socket and bound coordinates are the kit's (Blender) local metres, door along +X; the glTF
	 * import mirrors local Y, which only the lateral offset would care about (dropped: doors sit on the axis).
	 */
	struct FHearthKit
	{
		TMap<FString, FVector> MaxCorner;       // mesh -> bounds max (m)
		TMap<FString, float> SmokeZ;            // mesh -> smoke socket height (m)
		TMap<FString, float> DoorX;             // mesh -> door socket depth (m)
		TMap<FString, float> RidgeH;            // mesh -> socket ridgeH (m)
		TMap<FString, int32> Variants;          // kind -> meshes <kind>_a.._d present
		int32 Files = 0;
	};

	bool HearthReadVec3(const DragonCore::Json& J, FVector& Out)
	{
		if (!J.IsArray() || J.Size() != 3) return false;
		for (size_t i = 0; i < 3; ++i) if (!J.At(i).IsNumber()) return false;
		Out = FVector(J.At(0).AsNumber(), J.At(1).AsNumber(), J.At(2).AsNumber());
		return true;
	}

	const FHearthKit& HearthKitData()
	{
		static FHearthKit Kit;
		static bool bLoaded = false;
		if (bLoaded) return Kit;
		bLoaded = true;
		FString Dir = FPaths::ProjectDir() / TEXT("Data/Village");
		if (!FPaths::DirectoryExists(Dir)) Dir = FPaths::ProjectContentDir() / TEXT("WorldData/Village");   // a package
		for (const TCHAR* Name : { TEXT("kit_stats.json"), TEXT("kit_norse_stats.json") })
		{
			std::string Text;
			DragonCore::Json J;
			if (!DragonBridge::ReadFileUtf8(Dir / Name, Text) || !DragonCore::Json::Parse(Text, J) || !J.IsObject()) continue;
			++Kit.Files;
			for (size_t i = 0; i < J.Size(); ++i)
			{
				FVector Max;
				if (!HearthReadVec3(J.ValueAt(i).Get("max"), Max)) continue;
				const FString Mesh = DragonBridge::ToF(J.KeyAt(i));
				Kit.MaxCorner.Add(Mesh, Max);
				FString Kind, Variant;
				if (Mesh.Split(TEXT("_"), &Kind, &Variant, ESearchCase::CaseSensitive, ESearchDir::FromEnd) && Variant.Len() == 1 && Variant[0] >= TCHAR('a') && Variant[0] <= TCHAR('d'))
					Kit.Variants.FindOrAdd(Kind) += 1;
			}
		}
		std::string Text;
		DragonCore::Json J;
		if (DragonBridge::ReadFileUtf8(Dir / TEXT("kit_norse_sockets.json"), Text) && DragonCore::Json::Parse(Text, J) && J.IsObject())
		{
			++Kit.Files;
			for (size_t i = 0; i < J.Size(); ++i)
			{
				const DragonCore::Json& S = J.ValueAt(i);
				const FString Mesh = DragonBridge::ToF(J.KeyAt(i));
				FVector V;
				if (HearthReadVec3(S.Get("smoke"), V)) Kit.SmokeZ.Add(Mesh, (float)V.Z);
				if (HearthReadVec3(S.Get("door"), V)) Kit.DoorX.Add(Mesh, (float)V.X);
				if (S.Get("ridgeH").IsNumber()) Kit.RidgeH.Add(Mesh, (float)S.Get("ridgeH").AsNumber());
			}
		}
		return Kit;
	}

	/**
	 * The mesh a plot shows: its own "mesh", else the variant ADragonVillage picks ((index + 1) * 7919 % variants,
	 * the village counting plots from 1), assuming the imported kit is the one the stats describe.
	 */
	FString HearthMeshOf(const DragonCore::Places::Plot& P, const FHearthKit& Kit)
	{
		if (!P.Mesh.empty()) return DragonBridge::ToF(P.Mesh);
		const FString Kind = DragonBridge::ToF(P.Kind);
		const int32 N = FMath::Max(1, Kit.Variants.FindRef(Kind));
		const int32 V = (int32)(((int64)(P.Index + 1) * 7919) % N);
		return FString::Printf(TEXT("%s_%c"), *Kind, (TCHAR)(TEXT('a') + V));
	}

	bool HearthCamera(const UWorld* World, FVector& OutCm)
	{
		const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return false;
		OutCm = PC->PlayerCameraManager->GetCameraLocation();
		return true;
	}

	float HearthRand(uint32& Seed)
	{
		Seed = Seed * 1664525u + 1013904223u;
		return ((Seed >> 8) & 0xFFFF) / 65535.f;
	}

	uint32 HearthHash(uint32 X)
	{
		X ^= X >> 16; X *= 0x7feb352du; X ^= X >> 15; X *= 0x846ca68bu; X ^= X >> 16;
		return X;
	}

	/**
	 * Advances a puff PreAgeS seconds the way ADragonFX::Tick will (drag, buoyancy, smoke easing into the wind),
	 * so a prewarmed column stands where a real one would have risen to.
	 */
	void HearthPreAge(FDragonPuff& P, const FVector& WindCmS, float PreAgeS)
	{
		const float Step = 0.1f;
		for (float T = 0.f; T < PreAgeS && P.Age < P.Life; T += Step)
		{
			const float Dt = FMath::Min(Step, PreAgeS - T);
			P.Age += Dt;
			const float A = P.Age / P.Life;
			P.Vel *= FMath::Exp(-P.Drag * Dt);
			P.Vel.Z += (P.Buoyancy - P.Gravity) * Dt;
			if (P.Kind == EDragonPuff::Smoke) P.Vel += (WindCmS - P.Vel) * FMath::Min(1.f, 0.4f * Dt) * FMath::Clamp(A * 3.f, 0.f, 1.f);
			P.Pos += P.Vel * Dt;
		}
	}

	/** One puff of peat smoke from a roof: thin, brown-grey going blue-grey, leaning into the wind as it slows. */
	void HearthSmoke(ADragonFX* FX, const FVector& TopCm, const FVector& WindCmS, uint32 Seed, float PreAgeS)
	{
		FDragonPuff P;
		P.Channel = 1;
		P.Kind = EDragonPuff::Smoke;
		P.Pos = TopCm + FVector((HearthRand(Seed) - 0.5f) * 40.f, (HearthRand(Seed) - 0.5f) * 40.f, 20.f);
		P.Vel = FVector((HearthRand(Seed) - 0.5f) * 15.f, (HearthRand(Seed) - 0.5f) * 15.f, 70.f + 30.f * HearthRand(Seed)) + WindCmS * 0.15f;
		P.Drag = 0.35f;
		P.Buoyancy = 10.f;
		P.Life = 6.f + 1.5f * HearthRand(Seed);
		P.Size0 = 110.f;
		// (M3 round 1: by day the puffs read as soft white orbs, lens dirt) thinner and wider, so a roof's
		// smoke is a haze leaning off the wind rather than a row of discs
		P.Size1 = 950.f + 350.f * HearthRand(Seed);
		P.GrowPow = 0.5f;
		P.Colour0 = FLinearColor(0.30f, 0.29f, 0.28f);
		P.Colour1 = FLinearColor(0.48f, 0.50f, 0.53f);
		P.Intensity = 0.15f;
		P.FadeIn = 0.12f;
		P.Spin = (HearthRand(Seed) - 0.5f) * 0.2f;
		if (PreAgeS > 0.f)
		{
			HearthPreAge(P, WindCmS, PreAgeS);
			if (P.Age >= P.Life) return;
		}
		FX->Spawn(P);
	}

	/** A door lamp's glow: 1.2 m by the door; far off it keeps ~2 px so the bay still reads as lived-in from the sea. */
	void HearthLampGlow(ADragonFX* FX, const FVector& AtCm, double DistCm, float Flicker)
	{
		FDragonPuff P;
		P.Channel = 1;
		P.Kind = EDragonPuff::Glow;
		P.Pos = AtCm;
		P.Life = 0.5f;
		const float Size = FMath::Max(120.f, (float)DistCm * 0.0022f);
		P.Size0 = Size;
		P.Size1 = Size * 0.92f;
		P.GrowPow = 1.f;
		P.Colour0 = FLinearColor(1.f, 0.56f, 0.22f) * (2.2f * Flicker);
		P.Colour1 = FLinearColor(1.f, 0.48f, 0.16f) * (1.8f * Flicker);
		P.FadeIn = 0.3f;
		FX->Spawn(P);
	}

	/** A beacon seen from afar (past the light subsystem's flame range): a few big flame sprites and its smoke. */
	void HearthFarFire(ADragonFX* FX, const FVector& FireCm, double DistCm, const FVector& WindCmS, uint32 Seed, int32 Flames, bool bSmoke, float PreAgeS,
		float Scale = 1.f)
	{
		const float W = FMath::Max(260.f, (float)DistCm * 0.004f) * Scale;
		for (int32 k = 0; k < Flames; ++k)
		{
			FDragonPuff P;
			P.Channel = 1;
			P.Kind = EDragonPuff::Glow;
			const float A = HearthRand(Seed) * 2.f * PI, R = W * 0.25f * FMath::Sqrt(HearthRand(Seed));
			P.Pos = FireCm + FVector(FMath::Cos(A) * R, FMath::Sin(A) * R, -W * 0.15f);
			P.Vel = FVector(0.f, 0.f, W * (0.8f + 0.6f * HearthRand(Seed))) + WindCmS * 0.3f;
			P.Drag = 1.5f;
			P.Buoyancy = W * 1.2f;
			P.Life = 0.6f + 0.3f * HearthRand(Seed);
			P.Size0 = W * (0.8f + 0.4f * HearthRand(Seed));
			P.Size1 = W * 0.3f;
			P.GrowPow = 0.8f;
			P.Colour0 = FMath::Lerp(FLinearColor(1.f, 0.62f, 0.22f), FLinearColor(1.f, 0.42f, 0.1f), HearthRand(Seed)) * (4.f + 1.5f * HearthRand(Seed));
			P.Colour1 = FLinearColor(0.75f, 0.16f, 0.03f) * 0.6f;
			P.FadeIn = 0.12f;
			P.Spin = HearthRand(Seed) - 0.5f;
			if (Scale > 1.5f)
			{
				// (M3 round 2: Austrvarða's fire read as a tiny sprite ball) a tower's basket throws tall tongues
				// of flame, 4-6 m, leaning with the wind, not round glows
				P.Axis = (FVector(0.f, 0.f, 1.f) + WindCmS * 0.0015f).GetSafeNormal();
				P.LengthCm = W * (1.0f + 0.5f * HearthRand(Seed));
				P.Size0 *= 0.55f;
				P.Size1 = P.Size0 * 0.5f;
				P.Pos += P.Axis * P.LengthCm * 0.4f;
			}
			FX->Spawn(P);
		}
		if (!bSmoke) return;
		FDragonPuff S;
		S.Channel = 1;
		S.Kind = EDragonPuff::Smoke;
		S.Pos = FireCm + FVector(0.f, 0.f, 250.f);
		S.Vel = FVector((HearthRand(Seed) - 0.5f) * 30.f, (HearthRand(Seed) - 0.5f) * 30.f, 180.f + 60.f * HearthRand(Seed)) + WindCmS * 0.4f;
		S.Drag = 0.12f;
		S.Buoyancy = 20.f;
		S.Life = 14.f + 4.f * HearthRand(Seed);
		S.Size0 = 300.f * FMath::Max(Scale, 1.f);
		S.Size1 = (1800.f + 600.f * HearthRand(Seed)) * FMath::Max(1.f, Scale * 0.8f);   // (round 2) a tower's plume is a column you see from the sea
		S.GrowPow = 0.7f;
		S.Colour0 = FLinearColor(0.20f, 0.19f, 0.18f);
		S.Colour1 = FLinearColor(0.42f, 0.42f, 0.44f);
		S.Intensity = 0.45f;
		S.FadeIn = 0.08f;
		S.Spin = (HearthRand(Seed) - 0.5f) * 0.15f;
		if (PreAgeS > 0.f)
		{
			HearthPreAge(S, WindCmS, PreAgeS);
			if (S.Age >= S.Life) return;
		}
		FX->Spawn(S);
	}

	bool HearthTelemetryOn()
	{
		static const bool bOn = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));
		return bOn;
	}
}

ADragonHearths::ADragonHearths()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = HearthTickS;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetActorEnableCollision(false);
}

float ADragonHearths::WarmthAt(const FVector& PosCm, float RadiusCm) const
{
	float Best = 0.f;
	if (RadiusCm <= 0.f) return 0.f;
	for (const FBeacon& B : Beacons)
	{
		if (!IsBeaconLit(B.PlaceId)) continue;
		if (FMath::Abs(PosCm.Z - B.FireCm.Z) > 4000.f) continue;
		const float D = (float)FVector::Dist2D(PosCm, B.FireCm);
		if (D < RadiusCm) Best = FMath::Max(Best, 1.f - D / RadiusCm);
	}
	return Best;
}

ADragonHearths* ADragonHearths::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!World) return nullptr;
	TActorIterator<ADragonHearths> It(World);
	return It ? *It : nullptr;
}

void ADragonHearths::BeginPlay()
{
	Super::BeginPlay();
	// The game mode does not spawn it under -NoHearths (the Bench's A/B); one spawned anyway stands down.
	if (FParse::Param(FCommandLine::Get(), TEXT("NoHearths")))
	{
		UE_LOG(LogDragon, Display, TEXT("[Hearths] -NoHearths: off"));
		SetActorTickEnabled(false);
		return;
	}
	// One owned light: the nearest lit beacon seen from beyond the pooled lights' 300 m, so a cairn fire on a
	// headland still throws light on its own stones from across the bay (the pool covers it up close).
	UPointLightComponent* L = NewObject<UPointLightComponent>(this, BeaconLightName);
	L->SetMobility(EComponentMobility::Movable);
	L->SetIntensityUnits(ELightUnits::Candelas);
	L->SetCastShadows(false);
	L->SetAttenuationRadius(7000.f);
	L->SetSourceRadius(100.f);
	L->SetLightColor(FLinearColor(1.f, 0.55f, 0.22f));
	L->SetIntensity(0.f);
	L->SetVisibility(false);
	L->SetupAttachment(RootComponent);
	L->RegisterComponent();
	GatherPlots();
}

void ADragonHearths::EndPlay(const EEndPlayReason::Type Reason)
{
	if (UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this))
	{
		for (FLamp& L : Lamps) if (L.LightId != INDEX_NONE) Lights->Unregister(L.LightId);
		for (FBeacon& B : Beacons) if (B.LightId != INDEX_NONE) Lights->Unregister(B.LightId);
	}
	Lamps.Reset();
	Beacons.Reset();
	Chimneys.Reset();
	Super::EndPlay(Reason);
}

void ADragonHearths::GatherPlots()
{
	const UDragonPlacesSubsystem* Places = UDragonPlacesSubsystem::Get(this);
	if (!Places || !Places->IsLoaded()) return;
	bGathered = true;
	Plots.Reset();
	const FHearthKit& Kit = HearthKitData();
	float YawOffset = 90.f, Sink = 0.35f;
	if (TActorIterator<ADragonVillage> It(GetWorld()); It)
	{
		YawOffset = It->YawOffsetDeg;
		Sink = It->SinkM;
	}
	for (const DragonCore::Places::Plot& P : Places->GetIndex().GetPlots())
	{
		const FString Kind = DragonBridge::ToF(P.Kind);
		const FString PlotRole = DragonBridge::ToF(P.Role);
		// Roles that keep a fire (IMPL_M3 §6.8); an untagged pre-M3 plot is a house when its kind is one.
		const bool bHearth = PlotRole.IsEmpty() ? HearthIsHouseKind(Kind) : (PlotRole == TEXT("house") || PlotRole == TEXT("hall") || PlotRole == TEXT("hut"));
		if (!bHearth) continue;
		float RidgeM = 4.f, DoorM = 3.f;
		HearthKindDefaults(Kind, RidgeM, DoorM);
		const FString Mesh = HearthMeshOf(P, Kit);
		if (const FVector* Max = Kit.MaxCorner.Find(Mesh)) { RidgeM = (float)Max->Z; DoorM = (float)Max->X; }
		if (const float* R = Kit.RidgeH.Find(Mesh)) RidgeM = *R;
		if (const float* S = Kit.SmokeZ.Find(Mesh)) RidgeM = *S;
		if (const float* D = Kit.DoorX.Find(Mesh)) DoorM = *D;
		FHearthPlot H;
		H.BaseCm = UDragonPlacesSubsystem::ToCm(P.PosM) - FVector(0.0, 0.0, Sink * 100.0);
		H.YawDeg = (float)P.YawDeg + YawOffset;
		H.RidgeM = RidgeM * (float)P.Scale;
		H.DoorM = DoorM * (float)P.Scale;
		H.bLamp = true;
		Plots.Add(H);
	}
	// Beacons: every place with a fire height (cairns, Austrvarða); "lit" ones start burning.
	Beacons.Reset();
	int32 NLit = 0;
	for (const DragonCore::Places::Place& Pl : Places->GetIndex().GetPlaces())
	{
		if (Pl.FireHeightM < 0.0) continue;
		FBeacon B;
		B.PlaceId = DragonBridge::ToName(Pl.Id);
		B.FireCm = UDragonPlacesSubsystem::ToCm(Pl.PosM) + FVector(0.0, 0.0, Pl.FireHeightM * 100.0);
		B.bLit = Pl.Has(DragonCore::Places::Flag::Lit);
		B.NextPuffS = 0.37f * (float)(Beacons.Num() % 5);
		NLit += B.bLit ? 1 : 0;
		Beacons.Add(B);
	}
	for (const FBeacon& E : ExtraBeacons) if (!Beacons.ContainsByPredicate([&E](const FBeacon& B) { return B.PlaceId == E.PlaceId; })) Beacons.Add(E);
	UE_LOG(LogDragon, Display, TEXT("[Hearths] %d hearth plots, %d beacons (%d lit at start), kit files %d%s"), Plots.Num(), Beacons.Num(), NLit,
		Kit.Files, Places->HasM3Data() ? TEXT("") : TEXT(" (a pre-M3 world: no beacons)"));
}

void ADragonHearths::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const double T0 = FPlatformTime::Seconds();
	Clock += DeltaSeconds;
	ReselectClock -= DeltaSeconds;
	if (!bGathered)
	{
		// The places subsystem loads in the game instance's Initialize; a world started first waits for it.
		if (ReselectClock <= 0.f) { GatherPlots(); ReselectClock = ReselectS; }
		return;
	}
	FVector Cam;
	if (!HearthCamera(GetWorld(), Cam)) return;
	const ADragonSky* Sky = ADragonSky::Get(this);
	UpdateChimneys(Cam, DeltaSeconds);
	UpdateLamps(Cam, Sky ? Sky->GetSunElevation() : 30.f);
	UpdateBeacons(DeltaSeconds);
	if (ReselectClock <= 0.f) ReselectClock = ReselectS;

	if (HearthTelemetryOn())
	{
		static double SumMs = 0.0;
		static int32 Ticks = 0;
		static float Since = 0.f;
		SumMs += (FPlatformTime::Seconds() - T0) * 1000.0;
		++Ticks;
		Since += DeltaSeconds;
		if (Since >= TelemetryEveryS)
		{
			int32 Lights = 0, Lit = 0;
			for (const FLamp& L : Lamps) Lights += L.LightId != INDEX_NONE ? 1 : 0;
			for (const FBeacon& B : Beacons) Lit += IsBeaconLit(B.PlaceId) ? 1 : 0;
			UE_LOG(LogDragon, Display, TEXT("[Hearths] chimneys=%d lamps=%d lights=%d beacons=%d lit=%d ms=%.3f"), Chimneys.Num(), Lamps.Num(), Lights, Beacons.Num(), Lit,
				Ticks > 0 ? SumMs / Ticks : 0.0);
			SumMs = 0.0;
			Ticks = 0;
			Since = 0.f;
		}
	}
}

void ADragonHearths::UpdateChimneys(const FVector& CamCm, float Dt)
{
	const ADragonSky* Sky = ADragonSky::Get(this);
	const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	const float Hours = Sky ? Sky->Hours : 12.f;
	const bool bCold = WS && WS->GetSeasonShift() > ColdSeasonShift;
	if (!bCold && (Hours < SmokeFromHours || Hours >= SmokeToHours))
	{
		Chimneys.Reset();   // the fires are banked for the night: no smoke
		return;
	}
	if (ReselectClock <= 0.f || Chimneys.Num() == 0)
	{
		// The nearest roofs within 1.5 km (every second one past 600 m), as many as the channel's budget
		// allows now; a chimney already puffing keeps its rhythm.
		const ADragonFX* FXc = ADragonFX::Get(this);
		const int32 Channel = FXc ? FXc->MaxHuntPuffs : 300;
		const int32 SmokePuffs = FMath::Min(DaySmokePuffs, Channel - HuntChannelReserve - 2 * Lamps.Num());
		const int32 Cap = FMath::Clamp(FMath::FloorToInt(SmokePuffs / ChimneyPuffsAlive), 8, MaxChimneys);
		const double R2 = SmokeRangeM * SmokeRangeM * 1e4;
		const double AllR2 = SmokeAllNearM * SmokeAllNearM * 1e4;
		TArray<TPair<double, int32>> Near;
		for (int32 i = 0; i < Plots.Num(); ++i)
		{
			const double D2 = FVector::DistSquared2D(CamCm, Plots[i].BaseCm);
			if (D2 <= R2 && (D2 <= AllR2 || (i & 1) == 0)) Near.Emplace(D2, i);
		}
		Near.Sort([](const TPair<double, int32>& A, const TPair<double, int32>& B) { return A.Key < B.Key; });
		TArray<FChimney> Next;
		for (int32 k = 0; k < Near.Num() && Next.Num() < Cap; ++k)
		{
			const FHearthPlot& P = Plots[Near[k].Value];
			FChimney C;
			C.TopCm = P.BaseCm + FVector(0.0, 0.0, P.RidgeM * 100.0);
			C.NextPuffS = PuffEveryS * (float)(HearthHash((uint32)Near[k].Value + 17u) & 0xFFFF) / 65535.f;
			for (const FChimney& Old : Chimneys) if (Old.TopCm.Equals(C.TopCm, 1.0)) { C.NextPuffS = Old.NextPuffS; break; }
			Next.Add(C);
		}
		Chimneys = MoveTemp(Next);
	}
	if (Chimneys.Num() == 0 || Dt <= 0.f) return;
	ADragonFX* FX = ADragonFX::Get(this);
	if (!FX) return;
	const FVector Wind = Sky ? Sky->GetWind() : FVector::ZeroVector;
	for (int32 i = 0; i < Chimneys.Num(); ++i)
	{
		FChimney& C = Chimneys[i];
		C.NextPuffS -= Dt;
		if (C.NextPuffS > 0.f) continue;
		const uint32 Seed = HearthHash((uint32)i * 7919u + (uint32)FMath::FloorToInt(Clock * 13.f));
		HearthSmoke(FX, C.TopCm, Wind, Seed, 0.f);
		C.NextPuffS += PuffEveryS * (0.85f + 0.3f * (float)(Seed & 0xFF) / 255.f);
		if (C.NextPuffS < 0.f) C.NextPuffS = PuffEveryS;   // a long frame: one puff, not a burst
	}
}

void ADragonHearths::SetBarred(const FVector& NearM, bool bBarred)
{
	const FVector Cm = NearM * DragonUnits::M;
	const int32 Found = BarredCm.IndexOfByPredicate([&Cm](const FVector& B) { return FVector::DistSquared2D(B, Cm) < 100.0 * 100.0; });
	if (bBarred && Found == INDEX_NONE) BarredCm.Add(Cm);
	else if (!bBarred && Found != INDEX_NONE) BarredCm.RemoveAtSwap(Found);
	else return;
	ReselectClock = 0.f;   // the lamps are chosen again at the next tick
}

void ADragonHearths::UpdateLamps(const FVector& CamCm, float SunElevationDeg)
{
	UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this);
	if (SunElevationDeg >= LampSunDeg)
	{
		// Daylight: the lamps are out and their gameplay lights gone (they would light him at noon otherwise).
		if (Lights) for (FLamp& L : Lamps) if (L.LightId != INDEX_NONE) Lights->Unregister(L.LightId);
		Lamps.Reset();
		return;
	}
	if (ReselectClock <= 0.f || Lamps.Num() == 0)
	{
		const double R2 = LampRangeM * LampRangeM * 1e4;
		TArray<TPair<double, int32>> Near;
		for (int32 i = 0; i < Plots.Num(); ++i)
		{
			if (!Plots[i].bLamp) continue;
			bool bBarred = false;
			for (const FVector& B : BarredCm) bBarred = bBarred || FVector::DistSquared2D(B, Plots[i].BaseCm) < 1500.0 * 1500.0;
			if (bBarred) continue;
			const double D2 = FVector::DistSquared2D(CamCm, Plots[i].BaseCm);
			if (D2 <= R2) Near.Emplace(D2, i);
		}
		Near.Sort([](const TPair<double, int32>& A, const TPair<double, int32>& B) { return A.Key < B.Key; });
		TArray<FLamp> Next;
		for (int32 k = 0; k < Near.Num() && Next.Num() < MaxLampGlows; ++k)
		{
			const FHearthPlot& P = Plots[Near[k].Value];
			// Beside the door: local +X after the kit offset, just past the wall, 1.4 m up.
			const FVector Fwd = FRotator(0.f, P.YawDeg, 0.f).Vector();
			FLamp L;
			L.AtCm = P.BaseCm + Fwd * ((P.DoorM + 0.3f) * 100.f) + FVector(0.0, 0.0, DoorLampUpM * 100.0);
			L.Phase = (float)(HearthHash((uint32)Near[k].Value + 101u) & 0xFFFF) / 65535.f * 2.f * PI;
			for (FLamp& Old : Lamps)
				if (Old.AtCm.Equals(L.AtCm, 1.0)) { L.LightId = Old.LightId; Old.LightId = INDEX_NONE; break; }
			// Only the nearest few are real gameplay lights (the hunt's perception and the point-light pool).
			if (Next.Num() >= MaxLampLights && L.LightId != INDEX_NONE && Lights) { Lights->Unregister(L.LightId); L.LightId = INDEX_NONE; }
			if (Next.Num() < MaxLampLights && L.LightId == INDEX_NONE && Lights)
			{
				FDragonGameLight G;
				G.Kind = EDragonLightKind::DoorTorch;
				G.PosM = L.AtCm / DragonUnits::M;
				G.RadiusM = UDragonLightSubsystem::DefaultRadius(EDragonLightKind::DoorTorch);
				G.SnuffHoldS = UDragonLightSubsystem::DefaultSnuffHold(EDragonLightKind::DoorTorch);
				G.bLit = true;
				G.bSheltered = true;      // under the eaves: rain does not put it out
				G.bSnuffable = true;      // his downwash does (and the next reselect, a villager's hand, relights it)
				G.Owner = TEXT("hearth_lamp");
				L.LightId = Lights->Register(G);
			}
			Next.Add(L);
		}
		if (Lights) for (FLamp& Old : Lamps) if (Old.LightId != INDEX_NONE) Lights->Unregister(Old.LightId);
		Lamps = MoveTemp(Next);
	}
	if (Lamps.Num() == 0) return;
	ADragonFX* FX = ADragonFX::Get(this);
	if (!FX) return;
	// A glow per lamp per tick (life 0.5 s at 4 Hz: two overlap, so the flame breathes rather than blinks).
	for (const FLamp& L : Lamps)
	{
		const float Flicker = 0.82f + 0.1f * FMath::Sin(Clock * 7.3f + L.Phase) + 0.08f * FMath::Sin(Clock * 17.1f + L.Phase * 2.3f);
		HearthLampGlow(FX, L.AtCm, FVector::Dist(CamCm, L.AtCm), Flicker);
	}
}

void ADragonHearths::UpdateBeacons(float Dt)
{
	if (Beacons.Num() == 0) return;
	UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this);
	FVector Cam;
	const bool bCam = HearthCamera(GetWorld(), Cam);
	const ADragonSky* Sky = ADragonSky::Get(this);
	const FVector Wind = Sky ? Sky->GetWind() : FVector::ZeroVector;
	ADragonFX* FX = nullptr;
	const FBeacon* FarLit = nullptr;
	double FarD = BeaconLightFarM * 100.0;
	for (int32 i = 0; i < Beacons.Num(); ++i)
	{
		FBeacon& B = Beacons[i];
		// Austrvarða has been cold for a hundred years: the world flag is the truth (saved, and set by the story).
		const bool bWant = B.PlaceId == AustrvardaId ? IsBeaconLit(B.PlaceId) : B.bLit;
		B.bLit = bWant;
		if (Lights)
		{
			if (bWant && B.LightId == INDEX_NONE)
			{
				FDragonGameLight G;
				G.Kind = EDragonLightKind::Beacon;
				G.PosM = B.FireCm / DragonUnits::M;
				G.RadiusM = UDragonLightSubsystem::DefaultRadius(EDragonLightKind::Beacon);
				G.SnuffHoldS = UDragonLightSubsystem::DefaultSnuffHold(EDragonLightKind::Beacon);
				G.bLit = true;
				G.bSheltered = true;      // a basket of fire: rain hisses on it
				G.bSnuffable = false;     // too big for his downwash
				G.Owner = B.PlaceId;
				B.LightId = Lights->Register(G);
			}
			else if (B.LightId != INDEX_NONE)
			{
				const FDragonGameLight* G = Lights->Find(B.LightId);
				if (G && G->bLit != bWant) Lights->SetLit(B.LightId, bWant, bWant ? EDragonLightChange::Lit : EDragonLightChange::Snuffed);
			}
		}
		if (!bWant || !bCam) continue;
		const double D = FVector::Dist(Cam, B.FireCm);
		// Inside the flame range the light subsystem draws this fire; past it, the hearths do, so a lit
		// beacon reads across the bay.
		if (D > FlameNearM * 100.0 && D < BeaconFarM * 100.0 && Dt > 0.f)
		{
			if (!FX) FX = ADragonFX::Get(this);
			if (FX)
			{
				B.NextPuffS -= Dt;
				const bool bSmoke = B.NextPuffS <= 0.f;
				if (bSmoke) B.NextPuffS += B.PlaceId == AustrvardaId ? 0.7f : 1.5f;
				// (round 1: Austrvarða's fire read as a candle) its 2.5 m iron basket throws 4-6 m flames, more of
				// them, and embers up into the smoke
				const bool bTower = B.PlaceId == AustrvardaId;
				const uint32 Seed = HearthHash((uint32)i * 131u + (uint32)FMath::FloorToInt(Clock * 31.f));
				HearthFarFire(FX, B.FireCm + (bTower ? FVector(0.0, 0.0, 150.0) : FVector::ZeroVector), D, Wind, Seed, bTower ? 8 : 2, bSmoke, 0.f,
					bTower ? 1.9f : 1.f);
				if (bTower)
				{
					uint32 S2 = Seed ^ 0x9E3779B9u;
					for (int32 e = 0; e < 3; ++e)
					{
						FDragonPuff E;
						E.Channel = 1;
						E.Kind = EDragonPuff::Glow;
						E.Pos = B.FireCm + FVector((HearthRand(S2) - 0.5f) * 200.f, (HearthRand(S2) - 0.5f) * 200.f, 300.f);
						E.Vel = FVector((HearthRand(S2) - 0.5f) * 250.f, (HearthRand(S2) - 0.5f) * 250.f, 500.f + 400.f * HearthRand(S2)) + Wind * 0.5f;
						E.Drag = 0.6f;
						E.Life = 1.6f + 1.2f * HearthRand(S2);
						E.Size0 = 18.f; E.Size1 = 6.f;
						E.Stretch = 0.02f;
						E.Colour0 = FLinearColor(1.f, 0.55f, 0.15f) * 8.f;
						E.Colour1 = FLinearColor(0.8f, 0.2f, 0.04f) * 2.f;
						E.FadeIn = 0.05f;
						FX->Spawn(E);
					}
				}
			}
		}
		if (D > PoolNearM * 100.0 && D < FarD) { FarD = D; FarLit = &B; }
	}
	UPointLightComponent* Far = nullptr;
	for (UActorComponent* C : GetComponents())
		if (C && C->GetFName() == BeaconLightName) { Far = Cast<UPointLightComponent>(C); break; }
	if (Far)
	{
		// (Integration, the Bench A/B: by day the far light costs a movable local light in Lumen at home_ground
		// for nothing anyone can see; it lights only once the lamps would, under LampSunDeg.)
		if (FarLit && Sky && Sky->GetSunElevation() >= LampSunDeg) FarLit = nullptr;
		if (FarLit)
		{
			const float Flick = 0.88f + 0.08f * FMath::Sin(Clock * 6.1f) + 0.04f * FMath::Sin(Clock * 15.3f);
			// (round 1: Austrvarða lit read evenly lit from foot to top) its light hangs at the basket with a
			// ~32 m reach and shadows, so the upper courses glow and the foot, 42 m down, stays in the dark
			const bool bTower = FarLit->PlaceId == AustrvardaId;
			Far->SetWorldLocation(FarLit->FireCm + FVector(0.0, 0.0, bTower ? 180.0 : 60.0));
			Far->SetAttenuationRadius(bTower ? 3200.f : 7000.f);
			Far->SetCastShadows(bTower);
			Far->SetIntensity((bTower ? 7000.f : 9000.f) * Flick);
			Far->SetVisibility(true);
		}
		else if (Far->IsVisible()) Far->SetVisibility(false);
	}
}

void ADragonHearths::SetBeaconLit(FName PlaceId, bool bLit)
{
	if (PlaceId == AustrvardaId)
		if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(AustrvardaFlag, bLit ? 1 : 0);
	bool bFound = false;
	for (FBeacon& B : Beacons)
		if (B.PlaceId == PlaceId) { B.bLit = bLit; bFound = true; }
	UE_LOG(LogDragon, Display, TEXT("[Hearths] beacon %s %s%s"), *PlaceId.ToString(), bLit ? TEXT("lit") : TEXT("out"), bFound ? TEXT("") : TEXT(" (not a beacon in Places.json)"));
	UpdateBeacons(0.f);
}

void ADragonHearths::AddBeacon(FName Id, const FVector& FireM)
{
	if (Id.IsNone()) return;
	FBeacon B;
	B.PlaceId = Id;
	B.FireCm = FireM * DragonUnits::M;
	B.bLit = false;
	B.NextPuffS = 0.37f * (float)(ExtraBeacons.Num() % 5);
	if (!ExtraBeacons.ContainsByPredicate([Id](const FBeacon& E) { return E.PlaceId == Id; })) ExtraBeacons.Add(B);
	if (bGathered && !Beacons.ContainsByPredicate([Id](const FBeacon& E) { return E.PlaceId == Id; })) Beacons.Add(B);
}

bool ADragonHearths::IsBeaconLit(FName PlaceId) const
{
	if (PlaceId == AustrvardaId)
	{
		const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
		return WS && WS->GetFlag(AustrvardaFlag) != 0;
	}
	for (const FBeacon& B : Beacons) if (B.PlaceId == PlaceId) return B.bLit;
	return false;
}

void ADragonHearths::Prewarm()
{
	if (!bGathered) GatherPlots();
	if (!bGathered) return;
	// The view target, not the camera manager: a shot has just moved the camera actor and the manager only
	// catches up at the end of the frame.
	FVector Cam;
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (const AActor* View = PC ? PC->GetViewTarget() : nullptr) Cam = View->GetActorLocation();
	else if (!HearthCamera(GetWorld(), Cam)) return;
	const ADragonSky* Sky = ADragonSky::Get(this);
	const FVector Wind = Sky ? Sky->GetWind() : FVector::ZeroVector;
	// Choose now (not at the next 2 s mark), then stand each column up as if it had been rising for a while.
	ReselectClock = 0.f;
	Chimneys.Reset();
	UpdateChimneys(Cam, 0.f);
	UpdateLamps(Cam, Sky ? Sky->GetSunElevation() : 30.f);
	UpdateBeacons(0.f);
	ReselectClock = ReselectS;
	ADragonFX* FX = ADragonFX::Get(this);
	if (!FX) return;
	for (int32 i = 0; i < Chimneys.Num(); ++i)
		for (int32 k = 0; k < 3; ++k)
			HearthSmoke(FX, Chimneys[i].TopCm, Wind, HearthHash((uint32)i * 977u + (uint32)k), 0.6f + 2.f * (float)k);
	int32 NLit = 0;
	for (int32 i = 0; i < Beacons.Num(); ++i)
	{
		const FBeacon& B = Beacons[i];
		if (!B.bLit) continue;
		++NLit;
		const double D = FVector::Dist(Cam, B.FireCm);
		if (D <= FlameNearM * 100.0 || D >= BeaconFarM * 100.0) continue;
		for (int32 k = 0; k < 6; ++k)
			HearthFarFire(FX, B.FireCm, D, Wind, HearthHash((uint32)i * 313u + (uint32)k), 2, true, 1.5f * (float)k);
	}
	UE_LOG(LogDragon, Display, TEXT("[Hearths] prewarm chimneys=%d lamps=%d beacons lit=%d"), Chimneys.Num(), Lamps.Num(), NLit);
}
