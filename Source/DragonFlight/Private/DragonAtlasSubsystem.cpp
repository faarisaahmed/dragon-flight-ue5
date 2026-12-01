#include "DragonAtlasSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonIds.h"
#include "DragonMarkers.h"
#include "DragonPawn.h"
#include "DragonPlacesSubsystem.h"
#include "DragonSceneDirector.h"
#include "DragonSky.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonAtlasCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonPlacesCore.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "RHITypes.h"
#include "Stats/Stats.h"
#include "TextureResource.h"
#include "UObject/Package.h"
#include "UObject/UObjectGlobals.h"
#include <cmath>
#include <string>
#include <vector>

// Mór's Chart behind the scenes (IMPL_M3 §3.2). The model is DragonCore::Atlas (unit-tested on the
// dev Mac); this file feeds it from the game (the pawn, the sky, the hunt, the world state), keeps the
// fog texture in step with it by dirty rectangles, and owns the "Atlas" save blob.

namespace
{
	namespace At = DragonCore::Atlas;

	constexpr float AtlasSlowStepS = 1.f;           // discovery, ink, heat sources, the marker check
	constexpr double DiscoverPlaceM = 150.0;        // a place is discovered within this (settlements: their radius)
	constexpr double CampScoutDayM = 400.0;         // a camp centre this close is scouted (daylight)...
	constexpr double CampScoutNightM = 150.0;       // ...or this close at night
	constexpr double HornHearM = 5000.0;            // a horn further off than this is not something he heard
	constexpr float TelemetryEveryS = 10.f;
	constexpr int32 HatchTile = 32;                 // Hatch.png: three 32 px tiles side by side
	constexpr double HeatRebuildInPlayS = 2.0;      // the heat composite's rebuild limit while unpaused
	const TCHAR* const ChartInkedFlag = TEXT("chart_inked");

	/** -AtlasReveal: the whole chart explored and sighted (debug, IMPL_M3 §1.3). */
	bool AtlasRevealSwitch()
	{
		static const bool bOn = FParse::Param(FCommandLine::Get(), TEXT("AtlasReveal"));
		return bOn;
	}

	bool AtlasTelemetry()
	{
		static const bool bOn = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));
		return bOn;
	}

	FString AtlasUiDir()
	{
		return FPaths::ProjectContentDir() / TEXT("UI");
	}

	/** PNG/JPEG bytes -> BGRA8 (the UI assets' decoder, kept local: it is private to DragonUIAssets.cpp). */
	bool AtlasDecode(const FString& Path, TArray64<uint8>& OutBGRA, int32& OutW, int32& OutH)
	{
		TArray<uint8> Bytes;
		if (!FPaths::FileExists(Path) || !FFileHelper::LoadFileToArray(Bytes, *Path) || Bytes.Num() < 8) return false;
		IImageWrapperModule& IW = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
		const EImageFormat Format = IW.DetectImageFormat(Bytes.GetData(), Bytes.Num());
		if (Format != EImageFormat::PNG && Format != EImageFormat::JPEG) return false;
		TSharedPtr<IImageWrapper> Wrapper = IW.CreateImageWrapper(Format);
		if (!Wrapper.IsValid() || !Wrapper->SetCompressed(Bytes.GetData(), Bytes.Num())) return false;
		if (!Wrapper->GetRaw(ERGBFormat::BGRA, 8, OutBGRA)) return false;
		OutW = (int32)Wrapper->GetWidth();
		OutH = (int32)Wrapper->GetHeight();
		return OutW > 0 && OutH > 0 && OutBGRA.Num() == (int64)OutW * OutH * 4;
	}

	/**
	 * The fog's RGB: Map_Blank_1024.png (the vellum alone, P5), resampled to the Explored grid if its
	 * size differs. Missing (a tree before P5's bake): a flat warm vellum, so the veil still reads.
	 */
	void AtlasLoadVellum(TArray<FColor>& Out)
	{
		const int32 N = At::ExploredRes;
		Out.SetNumUninitialized(N * N);
		TArray64<uint8> BGRA;
		int32 W = 0, H = 0;
		const FString Path = AtlasUiDir() / TEXT("Map_Blank_1024.png");
		if (AtlasDecode(Path, BGRA, W, H))
		{
			for (int32 J = 0; J < N; ++J)
			{
				const int32 SJ = FMath::Min(H - 1, (int32)(((int64)J * H) / N));
				for (int32 I = 0; I < N; ++I)
				{
					const int32 SI = FMath::Min(W - 1, (int32)(((int64)I * W) / N));
					const uint8* P = &BGRA[((int64)SJ * W + SI) * 4];
					Out[J * N + I] = FColor(P[2], P[1], P[0], 255);
				}
			}
			UE_LOG(LogDragon, Log, TEXT("[Atlas] vellum %s %dx%d"), *FPaths::GetCleanFilename(Path), W, H);
			return;
		}
		UE_LOG(LogDragon, Warning, TEXT("[Atlas] %s missing or unreadable: the fog uses a flat vellum"), *Path);
		const FColor Vellum(233, 220, 192, 255);
		for (FColor& C : Out) C = Vellum;
	}

	/**
	 * Hatch.png's alpha (96x32: single, cross, dense+stipple tiles, white on transparent; P5), loaded
	 * once. Missing: the same three patterns drawn here, so the heat never silently vanishes.
	 */
	const TArray<uint8>& AtlasHatch()
	{
		static TArray<uint8> Alpha;
		if (Alpha.Num() > 0) return Alpha;
		const int32 W = HatchTile * 3, H = HatchTile;
		Alpha.SetNumZeroed(W * H);
		TArray64<uint8> BGRA;
		int32 IW = 0, IH = 0;
		const FString Path = AtlasUiDir() / TEXT("Hatch.png");
		if (AtlasDecode(Path, BGRA, IW, IH) && IW >= W && IH >= H)
		{
			for (int32 Y = 0; Y < H; ++Y)
				for (int32 X = 0; X < W; ++X)
				{
					const uint8* P = &BGRA[((int64)Y * IW + X) * 4];
					// White on transparent: alpha carries the stroke; a grey stroke still counts by its luminance.
					const int32 Luma = (P[0] + P[1] * 2 + P[2]) / 4;
					Alpha[Y * W + X] = (uint8)((P[3] * Luma + 127) / 255);
				}
			return Alpha;
		}
		UE_LOG(LogDragon, Warning, TEXT("[Atlas] %s missing or not 96x32: drawing the hatch in code"), *Path);
		for (int32 Y = 0; Y < H; ++Y)
			for (int32 X = 0; X < HatchTile; ++X)
			{
				const bool bDiag = ((X + Y) % 8) < 2;
				const bool bAnti = ((X - Y + 64) % 8) < 2;
				const bool bDenseA = ((X + Y) % 5) < 2;
				const bool bDenseB = ((X - Y + 60) % 5) < 2;
				const bool bStipple = ((X * 73856093) ^ (Y * 19349663)) % 7 == 0;
				Alpha[Y * W + X] = bDiag ? 200 : 0;
				Alpha[Y * W + HatchTile + X] = (bDiag || bAnti) ? 210 : 0;
				Alpha[Y * W + 2 * HatchTile + X] = (bDenseA || bDenseB) ? 225 : (bStipple ? 150 : 0);
			}
		return Alpha;
	}

	/** A transient ExploredRes² BGRA8 texture holding Pixels (game thread; the caller keeps it in a UPROPERTY). */
	UTexture2D* AtlasMakeTexture(const TArray<FColor>& Pixels, const TCHAR* Name)
	{
		const int32 N = At::ExploredRes;
		UTexture2D* T = UTexture2D::CreateTransient(N, N, PF_B8G8R8A8, MakeUniqueObjectName(GetTransientPackage(), UTexture2D::StaticClass(), FName(Name)));
		if (!T) return nullptr;
		FTexturePlatformData* PD = T->GetPlatformData();
		if (!PD || PD->Mips.Num() == 0) return nullptr;
		{
			FTexture2DMipMap& Mip0 = PD->Mips[0];
			void* Dst = Mip0.BulkData.Lock(LOCK_READ_WRITE);
			FMemory::Memcpy(Dst, Pixels.GetData(), (SIZE_T)N * N * sizeof(FColor));
			Mip0.BulkData.Unlock();
		}
		T->SRGB = true;
		T->Filter = TF_Bilinear;
#if WITH_EDITORONLY_DATA
		T->MipGenSettings = TMGS_NoMipmaps;
#endif
		T->LODGroup = TEXTUREGROUP_UI;
		T->NeverStream = true;
		T->AddressX = TA_Clamp;
		T->AddressY = TA_Clamp;
		T->UpdateResource();
		return T;
	}

	/**
	 * Re-uploads rectangle R of a full ExploredRes-wide pixel array: a packed copy of just that
	 * rectangle goes to the render thread and is freed by the cleanup lambda there.
	 */
	void AtlasUploadRect(UTexture2D* Tex, const TArray<FColor>& Pixels, const At::Rect& R)
	{
		if (!Tex || R.IsEmpty() || !Tex->GetResource()) return;
		const int32 N = At::ExploredRes;
		const int32 W = R.Width(), H = R.Height();
		uint8* Buf = (uint8*)FMemory::Malloc((SIZE_T)W * H * 4);
		for (int32 J = 0; J < H; ++J)
			FMemory::Memcpy(Buf + (SIZE_T)J * W * 4, &Pixels[(R.Y0 + J) * N + R.X0], (SIZE_T)W * 4);
		FUpdateTextureRegion2D* Region = new FUpdateTextureRegion2D((uint32)R.X0, (uint32)R.Y0, 0, 0, (uint32)W, (uint32)H);
		Tex->UpdateTextureRegions(0, 1, Region, (uint32)W * 4, 4, Buf,
			[](uint8* Data, const FUpdateTextureRegion2D* Regions)
			{
				FMemory::Free(Data);
				delete Regions;
			});
	}

	void AtlasFillBrush(FSlateBrush& B, UTexture2D* Tex)
	{
		B = FSlateBrush();
		if (!Tex)
		{
			B.DrawAs = ESlateBrushDrawType::NoDrawType;
			B.ImageSize = FVector2D(1.0, 1.0);
			return;
		}
		B.DrawAs = ESlateBrushDrawType::Image;
		B.Tiling = ESlateBrushTileType::NoTile;
		B.SetResourceObject(Tex);
		B.ImageSize = FVector2D(Tex->GetSizeX(), Tex->GetSizeY());
		B.TintColor = FSlateColor(FLinearColor::White);
	}

	/** smoothstep(4°, -8°, sun elevation): 0 by day, 1 once the sun is 8° under (IMPL_M3 §3.2). */
	double AtlasNight01(const ADragonSky* Sky)
	{
		if (!Sky) return 0.0;
		const double T = FMath::Clamp((4.0 - (double)Sky->GetSunElevation()) / 12.0, 0.0, 1.0);
		return T * T * (3.0 - 2.0 * T);
	}

	ADragonPawn* AtlasFindPawn(UWorld* World)
	{
		return World ? Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(World, 0)) : nullptr;
	}

	bool AtlasIsTrackableKind(DragonCore::Places::Kind K)
	{
		using PK = DragonCore::Places::Kind;
		// Perches (~600) are M4's verbs, not chart places; lair candidates unlock after Ch VIII (C19).
		return K == PK::Viewpoint || K == PK::PictureStone || K == PK::Cairn || K == PK::Landmark || K == PK::StoryLair;
	}
}

// --- lifetime ------------------------------------------------------------------------------------

UDragonAtlasSubsystem* UDragonAtlasSubsystem::Get(const UObject* WorldContext)
{
	if (!WorldContext) return nullptr;
	if (const UGameInstance* GI = Cast<UGameInstance>(WorldContext)) return GI->GetSubsystem<UDragonAtlasSubsystem>();
	if (const UGameInstanceSubsystem* S = Cast<UGameInstanceSubsystem>(WorldContext))
		return S->GetGameInstance() ? S->GetGameInstance()->GetSubsystem<UDragonAtlasSubsystem>() : nullptr;
	UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	const UGameInstance* GI = W ? W->GetGameInstance() : nullptr;
	return GI ? GI->GetSubsystem<UDragonAtlasSubsystem>() : nullptr;
}

FName UDragonAtlasSubsystem::TrackMarkerId()
{
	static const FName Id(TEXT("atlas_track"));
	return Id;
}

void UDragonAtlasSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	// The world (heights, islands) and the places must be loaded before the land mask and the refs.
	Collection.InitializeDependency(UDragonWorldSubsystem::StaticClass());
	Collection.InitializeDependency(UDragonPlacesSubsystem::StaticClass());

	AtlasFillBrush(FogBrush, nullptr);
	AtlasFillBrush(HeatBrush, nullptr);
	VeilAlpha.SetNumUninitialized(At::ExploredRes * At::ExploredRes);
	BuildLandMask();
	// A game starts in free flight (Open Skies): a session atlas, inked from the start. A saga's
	// ResetForNewSaga or a load's RestoreData replaces it.
	StartFresh(true);
	int32 LandTexels = 0;
	for (uint8_t M : LandMask) LandTexels += M != 0 ? 1 : 0;
	UE_LOG(LogDragon, Log, TEXT("[Atlas] ready: land texels=%d%s"), LandTexels, AtlasRevealSwitch() ? TEXT(" (-AtlasReveal: all revealed)") : TEXT(""));
}

void UDragonAtlasSubsystem::Deinitialize()
{
	OnDiscovered.Clear();
	FogTex = nullptr;
	HeatTex = nullptr;
	AtlasFillBrush(FogBrush, nullptr);
	AtlasFillBrush(HeatBrush, nullptr);
	Super::Deinitialize();
}

bool UDragonAtlasSubsystem::IsSagaMode() const
{
	const UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	return GI && GI->GetPlayMode() == EDragonPlayMode::Saga;
}

double UDragonAtlasSubsystem::NowS() const
{
	// The saga's playtime is saved with the trail and the track; free flight has only this session.
	if (IsSagaMode())
		if (const UDragonWorldStateSubsystem* WS = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldStateSubsystem>() : nullptr)
			return WS->GetPlaytimeSeconds();
	return SessionClockS;
}

void UDragonAtlasSubsystem::StartFresh(bool bFreeFlight)
{
	State = At::AtlasStateData();
	// Open Skies has no Mór: the session atlas is inked from the start (C30). A saga starts in charcoal.
	State.bInked = bFreeFlight;
	bSessionAtlas = bFreeFlight;
	PendingMirror.Reset();
	LastSkyHours = -1.0;
	HeatHoursAccum = 0.0;
	LastStage = 0;
	LastHornBusy = 0.f;
	if (AtlasRevealSwitch()) At::RevealAll(State);
	RebuildVeilAll();
	bHeatDirty = true;
	ApplyTrackMarker();
	Touch();
}

// --- ticking -------------------------------------------------------------------------------------

TStatId UDragonAtlasSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonAtlasSubsystem, STATGROUP_Tickables);
}

UWorld* UDragonAtlasSubsystem::GetTickableGameObjectWorld() const
{
	const UGameInstance* GI = GetGameInstance();
	return GI ? GI->GetWorld() : nullptr;
}

bool UDragonAtlasSubsystem::IsTickable() const
{
	// The class default object is a tickable too. Only a running game world with his dragon in it.
	if (IsTemplate()) return false;
	UWorld* W = GetTickableGameObjectWorld();
	if (!W || !W->IsGameWorld() || W->IsPaused()) return false;
	return AtlasFindPawn(W) != nullptr;
}

void UDragonAtlasSubsystem::Tick(float DeltaTime)
{
	if (DeltaTime <= 0.f) return;
	UWorld* World = GetTickableGameObjectWorld();
	SessionClockS += DeltaTime;

	// Whose atlas is this? A saga's comes from its save (RestoreData) or starts blank (ResetForNewSaga);
	// free flight keeps its own. If the mode changed without either (a saga begun by a path that does
	// not reset us, or back to Open Skies from a saga), start the right blank one rather than leak a
	// saga's chart into free flight or the session's into a saga.
	const bool bSaga = IsSagaMode();
	if (bSaga == bSessionAtlas)
	{
		UE_LOG(LogDragon, Log, TEXT("[Atlas] %s: a fresh %s chart"), bSaga ? TEXT("a saga began") : TEXT("free flight"), bSaga ? TEXT("charcoal") : TEXT("inked"));
		StartFresh(!bSaga);
	}

	ADragonPawn* Pawn = AtlasFindPawn(World);
	// Nothing is seen in a scene, in the cage, or while being taken: the view is not his.
	const bool bHeld = !Pawn || Pawn->IsCaptive() || Pawn->IsBeingTaken() || ADragonSceneDirector::IsScenePlaying(World);

	SlowClock += DeltaTime;
	if (SlowClock >= AtlasSlowStepS)
	{
		SlowClock = FMath::Fmod(SlowClock, AtlasSlowStepS);
		// Islands discovered a second ago go to the world state now: the HUD has had its frame to
		// call the arrival a first visit (it asks the world state, and runs after this tick).
		if (PendingMirror.Num() > 0)
		{
			if (bSaga)
				if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this))
					for (const FName& Id : PendingMirror) WS->AddDiscovery(Id);
			PendingMirror.Reset();
		}
		TickInk();
		if (!bHeld)
		{
			TickDiscovery(Pawn);
			TickHeat(Pawn, AtlasSlowStepS);
		}
		// The marker subsystem is per world: a map load or a marker clear loses ours. Put it back.
		const DragonCore::Atlas::TrackKind K = State.Tracked.Kind;
		if (K == At::TrackKind::Pin || K == At::TrackKind::Place)
			if (const UDragonMarkerSubsystem* M = UDragonMarkerSubsystem::Get(World))
				if (!M->Find(TrackMarkerId())) ApplyTrackMarker();
	}
	if (bHeld) return;

	StampClock += DeltaTime;
	if (StampClock >= (float)At::StampEveryS)
	{
		StampClock = FMath::Fmod(StampClock, (float)At::StampEveryS);
		StampAt(Pawn);
	}

	TrailClock += DeltaTime;
	if (TrailClock >= (float)At::TrailEveryS)
	{
		TrailClock = FMath::Fmod(TrailClock, (float)At::TrailEveryS);
		const FVector P = Pawn->GetPosM();
		if (State.Breadcrumbs.Offer(P.X, P.Y, NowS())) Touch();
	}

	if (AtlasTelemetry())
	{
		TelemetryClock += DeltaTime;
		if (TelemetryClock >= TelemetryEveryS)
		{
			TelemetryClock = 0.0;
			const At::HeatGrid& H = State.Heat;
			float HeatMax = 0.f;
			for (float C : H.CellsData()) HeatMax = FMath::Max(HeatMax, C);
			UE_LOG(LogDragon, Log, TEXT("[Atlas] stamp ms=%.3f dirty=%dx%d explored=%.1f%% heatMax=%.2f places=%d/%d trail=%d pins=%d inked=%d"),
				StampCount > 0 ? StampMsSum / StampCount : 0.0, DirtyMaxW, DirtyMaxH, GetChartedFraction() * 100.f, HeatMax,
				(int32)State.Places.Count(At::Seen::Discovered), (int32)State.Places.Count(At::Seen::Sighted),
				(int32)State.Breadcrumbs.Size(), (int32)State.Pins.All().size(), State.bInked ? 1 : 0);
			StampMsSum = 0.0;
			StampCount = 0;
			DirtyMaxW = DirtyMaxH = 0;
		}
	}
}

void UDragonAtlasSubsystem::StampAt(ADragonPawn* Pawn)
{
	if (!Pawn) return;
	const double T0 = FPlatformTime::Seconds();
	UWorld* World = GetTickableGameObjectWorld();
	const FVector P = Pawn->GetPosM();
	const UDragonWorldSubsystem* WorldSub = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	// Height above what is under him: the ground, or the sea's surface (0 m) over water; a sea floor
	// 200 m down must not hand him a 200 m-wider view.
	const double Ground = WorldSub ? FMath::Max(WorldSub->HeightAt(P.X * DragonUnits::M, P.Y * DragonUnits::M) / DragonUnits::M, 0.0) : 0.0;
	const double Agl = FMath::Max(P.Z - Ground, 0.0);

	double Fog = 0.0, Rain = 0.0, Night = 0.0;
	if (const ADragonSky* Sky = ADragonSky::Get(World))
	{
		Fog = Sky->Weather == EDragonWeather::Fog ? 1.0 : 0.0;
		Rain = Sky->GetWeatherState().Rain;
		Night = AtlasNight01(Sky);
	}
	const At::Rect Changed = At::StampView(State, P.X, P.Y, Agl, At::VisibilityFactor(Fog, Rain, Night));
	if (!Changed.IsEmpty())
	{
		const At::Rect V = At::ComposeVeil(State.Explored, State.Sighted, Changed, !State.bInked, VeilAlpha.GetData(), At::ExploredRes);
		UploadVeil(V);
		// The hatch is drawn only over what he knows, so new fog redraws it, if there is any heat at all.
		bool bHeat = State.Heat.HeldSources().size() > 0;
		for (int32 K = 0; !bHeat && K < (int32)State.Heat.CellsData().size(); ++K) bHeat = State.Heat.CellsData()[K] >= 0.15f;
		bHeatDirty |= bHeat;
		DirtyMaxW = FMath::Max(DirtyMaxW, V.Width());
		DirtyMaxH = FMath::Max(DirtyMaxH, V.Height());
	}
	StampMsSum += (FPlatformTime::Seconds() - T0) * 1000.0;
	++StampCount;
}

void UDragonAtlasSubsystem::TickInk()
{
	if (State.bInked) return;
	// Ch I's end sets chart_inked (M5's script; DF.Atlas.Ink 1 and the shots in M3). Observed in any
	// mode: free flight is inked from the start, so this only matters for a saga (or a forced charcoal).
	const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (WS && WS->GetFlag(FName(ChartInkedFlag)) != 0) InkNow();
}

void UDragonAtlasSubsystem::InkNow()
{
	const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	State.bInked = true;
	State.InkedDay = (IsSagaMode() && WS) ? (int64_t)WS->GetDay() : -1;
	State.bInkRevealPending = true;
	// Ink mode lifts the Sighted ghost too: the whole veil changes.
	RebuildVeilAll();
	bHeatDirty = true;
	Touch();
	UE_LOG(LogDragon, Log, TEXT("[Atlas] Mor's ink takes over (day %lld): the reveal plays at the next chart open"), (long long)State.InkedDay);
}

void UDragonAtlasSubsystem::EnsureRefs()
{
	const UGameInstance* GI = GetGameInstance();
	const UDragonWorldSubsystem* WorldSub = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const UDragonPlacesSubsystem* PlacesSub = GI ? GI->GetSubsystem<UDragonPlacesSubsystem>() : nullptr;
	const int32 NIslands = WorldSub ? WorldSub->GetIslands().Num() : 0;
	int32 NPlaces = 0;
	if (PlacesSub && PlacesSub->IsLoaded())
		NPlaces = (int32)(PlacesSub->GetIndex().GetPlaces().size() + PlacesSub->GetIndex().GetSettlements().size());
	if (NIslands == RefsIslandSource && NPlaces == RefsPlaceSource) return;
	RefsIslandSource = NIslands;
	RefsPlaceSource = NPlaces;

	IslandRefs.Reset();
	if (WorldSub)
	{
		for (const FDragonIsland& I : WorldSub->GetIslands())
		{
			// World.json names its islands by bake name until rename_stage.py runs, by id after (E1 maps
			// an id to itself); either way FromWorldIsland gives the id. Unmapped names are not on the chart.
			const FName Id = FDragonIds::FromWorldIsland(I.Name);
			if (Id.IsNone()) continue;
			FDragonChartPlace R;
			R.Id = Id;
			R.NameId = Id;
			R.Kind = 255;
			R.PosM = FVector2D(I.Centre.X, I.Centre.Y) / DragonUnits::M;
			R.RadiusM = (float)(I.Radius / DragonUnits::M);
			R.PeakM = (float)(I.Peak / DragonUnits::M);
			IslandRefs.Add(R);
		}
	}

	PlaceRefs.Reset();
	if (PlacesSub && PlacesSub->IsLoaded())
	{
		const DragonCore::Places::Index& Ix = PlacesSub->GetIndex();
		for (const DragonCore::Places::Place& P : Ix.GetPlaces())
		{
			if (!AtlasIsTrackableKind(P.K)) continue;
			FDragonChartPlace R;
			R.Id = DragonBridge::ToName(P.Id);
			R.NameId = DragonBridge::ToName(P.NameId);
			R.Kind = (uint8)P.K;
			R.PosM = FVector2D(P.PosM.X, P.PosM.Y);
			R.RadiusM = (float)P.RadiusM;
			R.PeakM = (float)P.PosM.Z;
			PlaceRefs.Add(R);
		}
		for (const DragonCore::Places::Settlement& S : Ix.GetSettlements())
		{
			FDragonChartPlace R;
			R.Id = DragonBridge::ToName(S.Id);
			R.NameId = R.Id;
			// Not a Places::Kind: bSettlement says what it is (the chart's three-roofs icon).
			R.Kind = (uint8)DragonCore::Places::Kind::Count;
			R.PosM = FVector2D(S.CentreM.X, S.CentreM.Y);
			R.RadiusM = (float)S.RadiusM;
			R.PeakM = (float)S.CentreM.Z;
			R.bSettlement = true;
			PlaceRefs.Add(R);
		}
	}
	ChartPlacesSerial = MAX_uint32;     // the chart's copy is rebuilt from the new refs
	UE_LOG(LogDragon, Log, TEXT("[Atlas] chart places: %d islands, %d places and settlements"), IslandRefs.Num(), PlaceRefs.Num());
}

void UDragonAtlasSubsystem::TickDiscovery(ADragonPawn* Pawn)
{
	if (!Pawn) return;
	EnsureRefs();
	UWorld* World = GetTickableGameObjectWorld();
	const FVector P = Pawn->GetPosM();
	const FVector2D P2(P.X, P.Y);
	const UDragonWorldSubsystem* WorldSub = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const double Ground = WorldSub ? FMath::Max(WorldSub->HeightAt(P.X * DragonUnits::M, P.Y * DragonUnits::M) / DragonUnits::M, 0.0) : 0.0;
	double Fog = 0.0, Rain = 0.0, Night = 0.0;
	if (const ADragonSky* Sky = ADragonSky::Get(World))
	{
		Fog = Sky->Weather == EDragonWeather::Fog ? 1.0 : 0.0;
		Rain = Sky->GetWeatherState().Rain;
		Night = AtlasNight01(Sky);
	}
	const double Rs = At::SightedRadiusM(FMath::Max(P.Z - Ground, 0.0)) * At::VisibilityFactor(Fog, Rain, Night);

	bool bChanged = false;
	for (const FDragonChartPlace& I : IslandRefs)
		if (FVector2D::Distance(P2, I.PosM) < Rs + I.RadiusM) bChanged |= State.Places.Sight(DragonBridge::ToStd(I.Id));

	// Arrival: over the island (IslandAt measures to its rough edge, negative over it), as the HUD's banner.
	double DistCm = 0.0;
	const FName Over = FDragonIds::IslandAt(World, P * DragonUnits::M, &DistCm);
	if (!Over.IsNone() && DistCm < 0.0) DiscoverInternal(Over, true);

	for (const FDragonChartPlace& R : PlaceRefs)
	{
		const double D = FVector2D::Distance(P2, R.PosM);
		const bool bArrived = R.bSettlement ? D <= R.RadiusM : D <= DiscoverPlaceM;
		if (bArrived)
		{
			if (State.Places.StateOf(DragonBridge::ToStd(R.Id)) != At::Seen::Discovered) DiscoverInternal(R.Id, false);
		}
		else if (D < Rs)
		{
			bChanged |= State.Places.Sight(DragonBridge::ToStd(R.Id));
		}
	}
	if (bChanged) Touch();
}

void UDragonAtlasSubsystem::DiscoverInternal(FName Id, bool bDeferMirror)
{
	if (Id.IsNone()) return;
	const UDragonWorldStateSubsystem* WSc = UDragonWorldStateSubsystem::Get(this);
	const bool bSaga = IsSagaMode();
	const int64 Day = (bSaga && WSc) ? WSc->GetDay() : -1;
	if (!State.Places.Discover(DragonBridge::ToStd(Id), Day)) return;

	// The world state's discoveries are saga state (story conditions, the HUD's first-visit banner).
	// Free flight leaves it alone, so an unattended run's HUD is exactly what it was before M3.
	if (bSaga)
	{
		if (bDeferMirror) PendingMirror.AddUnique(Id);
		else if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->AddDiscovery(Id);
	}

	// A viewpoint lifts the fog for 8 km around it (SYS_OpenWorld §8).
	EnsureRefs();
	for (const FDragonChartPlace& R : PlaceRefs)
		if (R.Id == Id && R.Kind == (uint8)DragonCore::Places::Kind::Viewpoint)
		{
			const At::Rect Changed = At::RevealViewpoint(State, R.PosM.X, R.PosM.Y);
			const At::Rect V = At::ComposeVeil(State.Explored, State.Sighted, Changed, !State.bInked, VeilAlpha.GetData(), At::ExploredRes);
			UploadVeil(V);
			bHeatDirty = true;
			break;
		}

	Touch();
	UE_LOG(LogDragon, Log, TEXT("[Atlas] discovered %s (day %lld)"), *Id.ToString(), (long long)Day);
	OnDiscovered.Broadcast(Id);
}

void UDragonAtlasSubsystem::TickHeat(ADragonPawn* Pawn, float Dt)
{
	UWorld* World = GetTickableGameObjectWorld();

	// Decay: once per game hour, from the sky's clock (wrapping at 24; a captivity's 8 h jump decays 8 h).
	if (const ADragonSky* Sky = ADragonSky::Get(World))
	{
		const double H = Sky->Hours;
		if (LastSkyHours >= 0.0)
		{
			double D = H - LastSkyHours;
			if (D < 0.0) D += 24.0;
			HeatHoursAccum += D;
		}
		LastSkyHours = H;
		if (HeatHoursAccum >= 1.0)
		{
			const double Whole = FMath::FloorToDouble(HeatHoursAccum);
			HeatHoursAccum -= Whole;
			bool bAny = false;
			for (float C : State.Heat.CellsData()) if (C > 0.f) { bAny = true; break; }
			if (bAny)
			{
				State.Heat.Decay(Whole);
				bHeatDirty = true;
				Touch();
			}
		}
	}

	if (!Pawn || UDragonHuntSubsystem::IsHuntDisabled()) return;
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt) return;
	const FVector P = Pawn->GetPosM();
	bool bChanged = false;

	// Hood-men he can see now (the HUD's own marks): +0.15 per man per minute, where the man stands.
	TArray<FHuntMarkInfo> Marks;
	Hunt->GetAwarenessMarks(Marks, 480.f, 24);
	const double PerTick = At::HeatAmount::HunterSeenPerMinute / 60.0 * Dt;
	for (const FHuntMarkInfo& M : Marks)
	{
		if (M.bDown || !M.bLos) continue;
		State.Heat.Add(M.HeadM.X, M.HeadM.Y, PerTick);
		bChanged = true;
	}

	// The camp roused against him: the encounter rising into Pin..Secure (Fallback and Herd are not a
	// new alarm), at the dragon.
	const uint8 Stage = (uint8)Hunt->GetStage();
	const uint8 StagePin = (uint8)EHuntStage::Pin, StageSecure = (uint8)EHuntStage::Secure;
	if (LastStage < StagePin && Stage >= StagePin && Stage <= StageSecure)
	{
		State.Heat.Add(P.X, P.Y, At::HeatAmount::Alert);
		bChanged = true;
	}
	LastStage = Stage;

	// A horn starting to blow: heard at the nearest camp (his estimate of where it came from).
	const float Horn = Hunt->GetHornBusyS();
	const FHuntWorldDef& Def = Hunt->GetWorldDef();
	if (LastHornBusy <= 0.f && Horn > 0.f)
	{
		const FHuntCampDef* Nearest = nullptr;
		double Best = HornHearM;
		for (const FHuntCampDef& C : Def.Camps)
		{
			const double D = FVector::Dist2D(P, C.CentreM);
			if (D < Best) { Best = D; Nearest = &C; }
		}
		if (Nearest)
		{
			State.Heat.Add(Nearest->CentreM.X, Nearest->CentreM.Y, At::HeatAmount::HornHeard);
			bChanged = true;
		}
	}
	LastHornBusy = Horn;

	// A camp close enough to see what it is: scouted, held at 1.0 while the camp stands (no decay).
	const bool bNight = AtlasNight01(ADragonSky::Get(World)) >= 0.5;
	const double ScoutM = bNight ? CampScoutNightM : CampScoutDayM;
	for (const FHuntCampDef& C : Def.Camps)
	{
		if (FVector::Dist2D(P, C.CentreM) >= ScoutM) continue;
		FString Key = C.Id.ToString();
		if (!Key.StartsWith(TEXT("camp_"))) Key = TEXT("camp_") + Key;
		const std::string K = DragonBridge::ToStd(Key);
		if (State.Heat.HeldSources().count(K) == 0)
		{
			State.Heat.Hold(K, C.CentreM.X, C.CentreM.Y);
			bChanged = true;
			UE_LOG(LogDragon, Log, TEXT("[Atlas] scouted %s"), *Key);
		}
	}

	if (bChanged)
	{
		bHeatDirty = true;
		Touch();
	}
}

// --- state -----------------------------------------------------------------------------------------

EDragonChartSheet UDragonAtlasSubsystem::SheetFor(EDragonChartStyle Style) const
{
	if (Style == EDragonChartStyle::Eagle) return EDragonChartSheet::Eagle;
	return State.bInked ? EDragonChartSheet::Ink : EDragonChartSheet::Charcoal;
}

float UDragonAtlasSubsystem::GetChartedFraction() const
{
	return (float)At::ChartedFraction(State.Explored, LandMask);
}

bool UDragonAtlasSubsystem::ConsumeInkReveal()
{
	if (!State.bInkRevealPending) return false;
	State.bInkRevealPending = false;
	return true;
}

void UDragonAtlasSubsystem::BuildLandMask()
{
	const UDragonWorldSubsystem* WorldSub = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	LandMask.clear();
	if (!WorldSub || !WorldSub->IsLoaded()) return;
	// Land = above the sea at each Explored texel's centre (IMPL_M3 §3.1), once: ~1M height lookups.
	const double T0 = FPlatformTime::Seconds();
	const int32 N = At::ExploredRes;
	LandMask.assign((size_t)N * N, 0);
	for (int32 J = 0; J < N; ++J)
	{
		const double Y = At::FromGrid(J + 0.5, N) * DragonUnits::M;
		for (int32 I = 0; I < N; ++I)
			if (WorldSub->HeightAt(At::FromGrid(I + 0.5, N) * DragonUnits::M, Y) > 0.0) LandMask[(size_t)J * N + I] = 1;
	}
	UE_LOG(LogDragon, Log, TEXT("[Atlas] land mask in %.1f ms"), (FPlatformTime::Seconds() - T0) * 1000.0);
}

// --- places ------------------------------------------------------------------------------------------

DragonCore::Atlas::Seen UDragonAtlasSubsystem::GetSeen(FName Id) const
{
	return State.Places.StateOf(DragonBridge::ToStd(Id));
}

const TArray<FDragonChartPlace>& UDragonAtlasSubsystem::GetChartPlaces() const
{
	if (ChartPlacesSerial != Serial) RebuildChartPlaces();
	return ChartPlaces;
}

void UDragonAtlasSubsystem::RebuildChartPlaces() const
{
	// The refs are built on the game thread by EnsureRefs (first discovery tick, or here via the
	// const_cast below when the chart opens before he has flown a second).
	const_cast<UDragonAtlasSubsystem*>(this)->EnsureRefs();
	ChartPlaces.Reset(IslandRefs.Num() + PlaceRefs.Num());
	for (const FDragonChartPlace& R : IslandRefs)
	{
		FDragonChartPlace C = R;
		C.SeenState = State.Places.StateOf(DragonBridge::ToStd(R.Id));
		ChartPlaces.Add(C);
	}
	for (const FDragonChartPlace& R : PlaceRefs)
	{
		FDragonChartPlace C = R;
		C.SeenState = State.Places.StateOf(DragonBridge::ToStd(R.Id));
		ChartPlaces.Add(C);
	}
	ChartPlacesSerial = Serial;
}

void UDragonAtlasSubsystem::Discover(FName Id)
{
	DiscoverInternal(Id, false);
}

void UDragonAtlasSubsystem::Sight(FName Id)
{
	if (!Id.IsNone() && State.Places.Sight(DragonBridge::ToStd(Id))) Touch();
}

// --- pins and tracking -----------------------------------------------------------------------------------

int32 UDragonAtlasSubsystem::AddPin(const FVector2D& PosM, DragonCore::Atlas::PinShape Shape, DragonCore::Atlas::PinInk Ink, const FString& Label)
{
	const int32 Id = State.Pins.Add(PosM.X, PosM.Y, Shape, Ink, DragonBridge::ToStd(Label));
	if (Id > 0) Touch();
	return Id;
}

bool UDragonAtlasSubsystem::RemovePin(int32 PinId)
{
	if (!State.Pins.Remove(PinId)) return false;
	if (State.Tracked.Kind == At::TrackKind::Pin && State.Tracked.Id == std::to_string(PinId)) ClearTrack();
	Touch();
	return true;
}

bool UDragonAtlasSubsystem::SetPinLabel(int32 PinId, const FString& Label)
{
	if (!State.Pins.SetLabel(PinId, DragonBridge::ToStd(Label))) return false;
	if (State.Tracked.Kind == At::TrackKind::Pin && State.Tracked.Id == std::to_string(PinId)) ApplyTrackMarker();
	Touch();
	return true;
}

void UDragonAtlasSubsystem::TrackPin(int32 PinId)
{
	const At::Pin* P = State.Pins.Find(PinId);
	if (!P)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Atlas] track: no pin %d"), PinId);
		return;
	}
	At::Track T;
	T.Kind = At::TrackKind::Pin;
	T.Id = std::to_string(PinId);
	T.X = P->X;
	T.Y = P->Y;
	T.SetAtS = NowS();
	State.Tracked = T;
	ApplyTrackMarker();
	Touch();
}

void UDragonAtlasSubsystem::TrackPlace(FName PlaceId)
{
	EnsureRefs();
	const FDragonChartPlace* Found = nullptr;
	for (const FDragonChartPlace& R : PlaceRefs) if (R.Id == PlaceId) { Found = &R; break; }
	if (!Found) for (const FDragonChartPlace& R : IslandRefs) if (R.Id == PlaceId) { Found = &R; break; }
	if (!Found)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Atlas] track: no place %s"), *PlaceId.ToString());
		return;
	}
	At::Track T;
	T.Kind = At::TrackKind::Place;
	T.Id = DragonBridge::ToStd(PlaceId);
	T.X = Found->PosM.X;
	T.Y = Found->PosM.Y;
	T.SetAtS = NowS();
	State.Tracked = T;
	ApplyTrackMarker();
	Touch();
}

void UDragonAtlasSubsystem::TrackStoryMarker(FName MarkerId)
{
	const UDragonMarkerSubsystem* M = UDragonMarkerSubsystem::Get(GetTickableGameObjectWorld());
	const FDragonMarker* Mk = M ? M->Find(MarkerId) : nullptr;
	if (!Mk)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Atlas] track: no marker %s"), *MarkerId.ToString());
		return;
	}
	At::Track T;
	T.Kind = At::TrackKind::Story;
	T.Id = DragonBridge::ToStd(MarkerId);
	T.X = Mk->PosM.X;
	T.Y = Mk->PosM.Y;
	T.SetAtS = NowS();          // the player chose it: the story's 2-minute hold applies
	State.Tracked = T;
	ApplyTrackMarker();
	Touch();
}

void UDragonAtlasSubsystem::ClearTrack()
{
	if (State.Tracked.Kind == At::TrackKind::None) return;
	State.Tracked = At::Track();
	ApplyTrackMarker();
	Touch();
}

void UDragonAtlasSubsystem::OnStoryObjectiveChanged(FName MarkerId, const FVector& PosM)
{
	if (!At::StoryMayRetake(State.Tracked, NowS())) return;
	At::Track T;
	T.Kind = At::TrackKind::Story;
	T.Id = DragonBridge::ToStd(MarkerId);
	T.X = PosM.X;
	T.Y = PosM.Y;
	T.SetAtS = -1.0;
	if (T == State.Tracked) return;
	State.Tracked = T;
	ApplyTrackMarker();
	Touch();
}

void UDragonAtlasSubsystem::ApplyTrackMarker()
{
	UDragonMarkerSubsystem* Markers = UDragonMarkerSubsystem::Get(GetTickableGameObjectWorld());
	if (!Markers) return;
	const At::Track& T = State.Tracked;
	// A story track is the story's own marker already (in the world and on the compass): no second one.
	if (T.Kind != At::TrackKind::Pin && T.Kind != At::TrackKind::Place)
	{
		if (Markers->Find(TrackMarkerId())) Markers->Remove(TrackMarkerId());
		return;
	}
	FDragonMarker M;
	M.Id = TrackMarkerId();
	M.Kind = EDragonMarkerKind::Pin;
	M.Source = FName(TEXT("atlas"));
	M.Icon = FName(TEXT("chart.track"));
	const UDragonWorldSubsystem* WorldSub = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const double Ground = WorldSub ? FMath::Max(WorldSub->HeightAt(T.X * DragonUnits::M, T.Y * DragonUnits::M) / DragonUnits::M, 0.0) : 0.0;
	M.PosM = FVector(T.X, T.Y, Ground + 2.0);
	if (T.Kind == At::TrackKind::Pin)
	{
		const At::Pin* P = State.Pins.Find(FCString::Atoi(*DragonBridge::ToF(T.Id)));
		M.Label = FText::FromString(P && !P->Label.empty() ? DragonBridge::ToF(P->Label) : FString());
	}
	else
	{
		const FName Id = DragonBridge::ToName(T.Id);
		M.Label = FDragonIds::IsKnown(Id) ? FDragonIds::Display(Id) : FText::FromName(Id);
	}
	Markers->Set(M);
}

// --- heat ------------------------------------------------------------------------------------------

void UDragonAtlasSubsystem::ReportSign(const FVector& PosM)
{
	State.Heat.Add(PosM.X, PosM.Y, At::HeatAmount::SignFound);
	bHeatDirty = true;
	Touch();
}

// --- rendering -----------------------------------------------------------------------------------------

void UDragonAtlasSubsystem::EnsureTextures()
{
	if (FogTex || !FApp::CanEverRender()) return;
	const double T0 = FPlatformTime::Seconds();
	AtlasLoadVellum(FogPixels);
	const int32 Count = At::ExploredRes * At::ExploredRes;
	for (int32 K = 0; K < Count; ++K) FogPixels[K].A = VeilAlpha[K];
	FogTex = AtlasMakeTexture(FogPixels, TEXT("AtlasFog"));
	AtlasFillBrush(FogBrush, FogTex);
	UE_LOG(LogDragon, Log, TEXT("[Atlas] fog texture %s in %.1f ms"), FogTex ? TEXT("made") : TEXT("FAILED"), (FPlatformTime::Seconds() - T0) * 1000.0);
}

void UDragonAtlasSubsystem::UploadVeil(const DragonCore::Atlas::Rect& R)
{
	if (!FogTex || R.IsEmpty() || FogPixels.Num() != At::ExploredRes * At::ExploredRes) return;
	const int32 N = At::ExploredRes;
	for (int32 J = R.Y0; J < R.Y1; ++J)
		for (int32 I = R.X0; I < R.X1; ++I) FogPixels[J * N + I].A = VeilAlpha[J * N + I];
	AtlasUploadRect(FogTex, FogPixels, R);
}

void UDragonAtlasSubsystem::RebuildVeilAll()
{
	const int32 N = At::ExploredRes;
	if (VeilAlpha.Num() != N * N) VeilAlpha.SetNumUninitialized(N * N);
	At::Rect All;
	All.X1 = N;
	All.Y1 = N;
	At::ComposeVeil(State.Explored, State.Sighted, All, !State.bInked, VeilAlpha.GetData(), N);
	UploadVeil(All);
}

const FSlateBrush* UDragonAtlasSubsystem::GetFogBrush()
{
	EnsureTextures();
	return &FogBrush;
}

const FSlateBrush* UDragonAtlasSubsystem::GetHeatBrush()
{
	EnsureTextures();
	if (!FApp::CanEverRender()) return &HeatBrush;
	// ~8 ms a build: on chart open (the hub pauses the game) whenever dirty; in play (a minimap asking
	// every frame) at most every HeatRebuildInPlayS, so flying past a camp never costs a frame a second.
	const UWorld* W = GetTickableGameObjectWorld();
	const bool bPaused = W && W->IsPaused();
	if (!HeatTex || (bHeatDirty && (bPaused || FPlatformTime::Seconds() - LastHeatBuildS >= HeatRebuildInPlayS))) BuildHeat();
	return &HeatBrush;
}

void UDragonAtlasSubsystem::BuildHeat()
{
	const double T0 = FPlatformTime::Seconds();
	const int32 N = At::ExploredRes;
	const int32 HR = At::HeatRes;
	TArray<FColor> Px;
	Px.Init(FColor(255, 255, 255, 0), N * N);

	const At::HeatGrid& Heat = State.Heat;
	bool bAny = Heat.HeldSources().size() > 0;
	for (float C : Heat.CellsData()) if (C >= 0.15f) { bAny = true; break; }

	if (bAny && VeilAlpha.Num() == N * N)
	{
		const TArray<uint8>& Hatch = AtlasHatch();
		const int32 HW = HatchTile * 3;
		// Bilinear 64 -> 1024 with the heat grid's own centre convention; per-column indices and weights once.
		TArray<int32> CI0, CI1;
		TArray<float> CT;
		CI0.SetNumUninitialized(N);
		CI1.SetNumUninitialized(N);
		CT.SetNumUninitialized(N);
		for (int32 I = 0; I < N; ++I)
		{
			const double G = FMath::Clamp((I + 0.5) * HR / N - 0.5, 0.0, HR - 1.0);
			CI0[I] = (int32)G;
			CI1[I] = FMath::Min(CI0[I] + 1, HR - 1);
			CT[I] = (float)(G - CI0[I]);
		}
		struct FHeldPx { double X, Y, Level; };
		TArray<FHeldPx> Held;
		for (const auto& It : Heat.HeldSources()) Held.Add({ It.second.X, It.second.Y, It.second.Level });
		const double CellM = At::WorldSizeM / HR;
		const double FarM2 = (1.5 * CellM) * (1.5 * CellM);
		const std::vector<float>& Cells = Heat.CellsData();
		for (int32 J = 0; J < N; ++J)
		{
			const double G = FMath::Clamp((J + 0.5) * HR / N - 0.5, 0.0, HR - 1.0);
			const int32 J0 = (int32)G, J1 = FMath::Min(J0 + 1, HR - 1);
			const float TY = (float)(G - J0);
			const float* R0 = &Cells[(size_t)J0 * HR];
			const float* R1 = &Cells[(size_t)J1 * HR];
			const double YM = At::FromGrid(J + 0.5, N);
			const int32 HY = J % HatchTile;
			for (int32 I = 0; I < N; ++I)
			{
				const int32 K = J * N + I;
				// Only over what he knows (explored or sighted): the unknown stays blank vellum.
				if (VeilAlpha[K] >= 200) continue;
				const float A = R0[CI0[I]] + (R0[CI1[I]] - R0[CI0[I]]) * CT[I];
				const float B = R1[CI0[I]] + (R1[CI1[I]] - R1[CI0[I]]) * CT[I];
				double H = A + (B - A) * TY;
				if (Held.Num() > 0)
				{
					const double XM = At::FromGrid(I + 0.5, N);
					for (const FHeldPx& S : Held)
					{
						const double D2 = (S.X - XM) * (S.X - XM) + (S.Y - YM) * (S.Y - YM);
						if (D2 >= FarM2) continue;
						const double D = FMath::Sqrt(D2) / CellM;
						H = FMath::Max(H, D <= 1.0 ? S.Level : S.Level * (1.5 - D) / 0.5);
					}
				}
				const int32 Level = At::HeatGrid::LevelOf(H);
				if (Level == 0) continue;
				Px[K].A = Hatch[HY * HW + (Level - 1) * HatchTile + (I % HatchTile)];
			}
		}
	}

	if (!HeatTex)
	{
		HeatTex = AtlasMakeTexture(Px, TEXT("AtlasHeat"));
		AtlasFillBrush(HeatBrush, HeatTex);
	}
	else
	{
		At::Rect All;
		All.X1 = N;
		All.Y1 = N;
		AtlasUploadRect(HeatTex, Px, All);
	}
	bHeatDirty = false;
	LastHeatBuildS = FPlatformTime::Seconds();
	if (AtlasTelemetry())
		UE_LOG(LogDragon, Log, TEXT("[Atlas] heat composite ms=%.2f held=%d"), (FPlatformTime::Seconds() - T0) * 1000.0, (int32)Heat.HeldSources().size());
}

// --- save ----------------------------------------------------------------------------------------------

DragonCore::Json UDragonAtlasSubsystem::CaptureData() const
{
	return State.ToJson();
}

void UDragonAtlasSubsystem::RestoreData(const DragonCore::Json& Blob)
{
	At::AtlasStateData D;
	std::string Err;
	if (!At::AtlasStateData::FromJson(Blob, D, &Err))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Atlas] the saved chart does not read (%s): a blank charcoal chart"), *DragonBridge::ToF(Err));
		D = At::AtlasStateData();
	}
	// FromJson drops a grid of another resolution silently (it is not an error); say so here.
	struct FGridKey { const char* Key; const TCHAR* Name; int32 Res; };
	const FGridKey Grids[] = { { "explored", TEXT("explored"), At::ExploredRes }, { "sighted", TEXT("sighted"), At::SightedRes } };
	for (const FGridKey& G : Grids)
	{
		const DragonCore::Json& Res = Blob.Get(G.Key).Get("res");
		if (Res.IsNumber() && Res.AsInt() != G.Res)
			UE_LOG(LogDragon, Warning, TEXT("[Atlas] the saved %s grid is res %lld, this build's %d: dropped (never rescaled)"), G.Name, (long long)Res.AsInt(), G.Res);
	}
	State = D;
	// The atlas follows the mode the save was loaded into (a free-flight dump stays a session atlas).
	bSessionAtlas = !IsSagaMode();
	PendingMirror.Reset();
	LastSkyHours = -1.0;
	HeatHoursAccum = 0.0;
	LastStage = 0;
	LastHornBusy = 0.f;
	// Older saves knew discoveries only in the World blob (islands): take them in.
	if (const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this))
		for (const std::string& Id : WS->GetData().Discovered) State.Places.Discover(Id, -1);
	if (AtlasRevealSwitch()) At::RevealAll(State);
	RebuildVeilAll();
	bHeatDirty = true;
	ApplyTrackMarker();
	Touch();
	UE_LOG(LogDragon, Log, TEXT("[Atlas] restored: inked=%d places=%d/%d trail=%d pins=%d track=%s"), State.bInked ? 1 : 0,
		(int32)State.Places.Count(At::Seen::Discovered), (int32)State.Places.Count(At::Seen::Sighted), (int32)State.Breadcrumbs.Size(),
		(int32)State.Pins.All().size(), ANSI_TO_TCHAR(At::TrackKindName(State.Tracked.Kind)));
}

void UDragonAtlasSubsystem::ResetForNewSaga()
{
	StartFresh(false);
	UE_LOG(LogDragon, Log, TEXT("[Atlas] new saga: a blank charcoal chart"));
}

// --- debug and shots ---------------------------------------------------------------------------------------

void UDragonAtlasSubsystem::RevealAll()
{
	At::RevealAll(State);
	RebuildVeilAll();
	bHeatDirty = true;
	Touch();
}

void UDragonAtlasSubsystem::ClearAll()
{
	// The fog, the places, the trail and the heat; his pins, the track and the ink stay.
	State.Explored.Reset(At::ExploredRes);
	State.Sighted.Reset(At::SightedRes);
	State.Places.Clear();
	State.Breadcrumbs.Clear();
	State.Heat.Clear();
	RebuildVeilAll();
	bHeatDirty = true;
	Touch();
}

void UDragonAtlasSubsystem::ForceInked(bool bInked)
{
	if (bInked)
	{
		if (!State.bInked) InkNow();
		return;
	}
	if (!State.bInked && !State.bInkRevealPending) return;
	State.bInked = false;
	State.InkedDay = -1;
	State.bInkRevealPending = false;
	RebuildVeilAll();
	bHeatDirty = true;
	Touch();
}

void UDragonAtlasSubsystem::SetDataForShot(const DragonCore::Atlas::AtlasStateData& Data)
{
	State = Data;
	RebuildVeilAll();
	bHeatDirty = true;
	ApplyTrackMarker();
	Touch();
}

FString UDragonAtlasSubsystem::DescribeForReport() const
{
	const At::Track& T = State.Tracked;
	float HeatMax = 0.f;
	for (float C : State.Heat.CellsData()) HeatMax = FMath::Max(HeatMax, C);
	return FString::Printf(TEXT("atlas %s%s, charted %.0f%%, explored texels %d, places %d discovered / %d sighted, trail %d, pins %d, track %s%s%s, heat max %.2f held %d"),
		State.bInked ? TEXT("inked") : TEXT("charcoal"), bSessionAtlas ? TEXT(" (session)") : TEXT(""),
		GetChartedFraction() * 100.f, (int32)State.Explored.CountAtLeast(128),
		(int32)State.Places.Count(At::Seen::Discovered), (int32)State.Places.Count(At::Seen::Sighted),
		(int32)State.Breadcrumbs.Size(), (int32)State.Pins.All().size(), ANSI_TO_TCHAR(At::TrackKindName(T.Kind)),
		T.Id.empty() ? TEXT("") : TEXT(":"), *DragonBridge::ToF(T.Id), HeatMax, (int32)State.Heat.HeldSources().size());
}
