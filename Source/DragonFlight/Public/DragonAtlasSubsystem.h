#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "Styling/SlateBrush.h"
#include "Core/DragonAtlasCore.h"
#include "DragonAtlasSubsystem.generated.h"

class UTexture2D;
class ADragonPawn;

/** How the chart is drawn (ROADMAP C30, open question Q13: Ink by default, Eagle as a toggle). */
enum class EDragonChartStyle : uint8
{
	Ink,        // Mór's Chart: Map_Ink_4096 (ink on calfskin), or her charcoal hand before chart_inked
	Eagle       // the shaded relief (Map_4096), "as he sees it from high above"
};

/** Which sheet the chart shows right now (Ink style resolves to Charcoal before the flag chart_inked). */
enum class EDragonChartSheet : uint8
{
	Charcoal,   // Map_Blank_1024 + Map_Charcoal_2048 under Explored only; no labels, symbols or objective markers
	Ink,
	Eagle
};

/** A place drawn on the chart (copied out for the painter; positions in metres). */
struct DRAGONFLIGHT_API FDragonChartPlace
{
	FName Id;                   // Places.json / FDragonIds id
	FName NameId;               // what names it (Places.csv); None = the kind's generic label
	uint8 Kind = 0;             // DragonCore::Places::Kind, or 255 for an island
	FVector2D PosM = FVector2D::ZeroVector;
	float RadiusM = 0.f;        // islands: the World.json radius (label size)
	float PeakM = 0.f;
	DragonCore::Atlas::Seen SeenState = DragonCore::Atlas::Seen::None;
	bool bSettlement = false;   // a settlement's centre (three roofs icon)
};

DECLARE_MULTICAST_DELEGATE_OneParam(FOnAtlasDiscovered, FName /*Id*/);

/**
 * Mór's Chart, behind the scenes (ROADMAP M3; SYS_UI §8.2-8.6; STORY_BIBLE §5.4; IMPL_M3 §3).
 * A GameInstance subsystem (it outlives map loads and owns the "Atlas" save blob) that ticks on
 * GAME time (nothing while paused, in a scene or captive in the cart):
 *
 *  - every 0.25 s: StampView at the pawn (AGL from UDragonWorldSubsystem::HeightAt; visibility from
 *    ADragonSky: fog, rain, night), ComposeVeil over what changed, and a dirty-rectangle upload of
 *    the fog texture (UpdateTextureRegions, typically <= 96x96 texels);
 *  - every 2 s: the trail (Trail::Offer at playtime seconds);
 *  - 1 Hz: discovery (islands: Sighted when the island's centre is inside the Sighted radius,
 *    Discovered on arrival = FDragonIds::IslandAt distance < 0, mirrored into
 *    UDragonWorldStateSubsystem::AddDiscovery; places: Sighted within the Sighted radius,
 *    Discovered within 150 m, viewpoints also RevealViewpoint), the hunt heat sources (below), and
 *    the flag chart_inked (Ink takes over: bInked, InkedDay, bInkRevealPending);
 *  - each game hour: Heat.Decay.
 *
 * Heat sources, polled from UDragonHuntSubsystem (no hunt edit needed): hood-men the HUD marks
 * near him (GetAwarenessMarks) add HunterSeenPerMinute each; the encounter stage rising to Pin or
 * above adds Alert at the dragon; GetHornBusyS() rising from 0 adds HornHeard at the nearest camp;
 * a camp centre within 400 m in daylight (or 150 m at night) is scouted: Hold("camp_<id>").
 *
 * Saga vs free flight: the saga's atlas is the blob in the save (CaptureData/RestoreData, wired in
 * UDragonSaveSubsystem like the Hunt blob, IMPL_M3 §8 edit S). Free flight (no chapter) keeps a
 * session-only atlas that starts INKED (Open Skies has no Mór); ResetForNewSaga clears to charcoal.
 *
 * Textures (created on first use, game thread; transient; never cooked):
 *  - Fog: ExploredRes² BGRA8, RGB = Map_Blank_1024 (upscaled once), A = the veil (ComposeVeil).
 *  - Heat: ExploredRes² BGRA8 hatch composite, built on chart open when dirty (SYS_UI §8.3), drawn
 *    only over explored or sighted texels; MadderInk on Ink, Frost on Eagle (the painter tints).
 *
 * Debug (non-Shipping): DF.Atlas.Reveal [all|<metres>], DF.Atlas.Clear, DF.Atlas.Ink 0|1,
 * DF.Atlas.Heat <x> <y> <amount>, DF.Atlas.Dump; -AtlasReveal on the command line reveals all.
 * Telemetry (-DragonTelemetry): "[Atlas] stamp ms=… dirty=WxH explored=…% heatMax=…" every 10 s.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonAtlasSubsystem : public UGameInstanceSubsystem, public FTickableGameObject
{
	GENERATED_BODY()

public:
	static UDragonAtlasSubsystem* Get(const UObject* WorldContext);

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	// FTickableGameObject (game time; the subsystem's own clocks run on DeltaTime)
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual ETickableTickType GetTickableTickType() const override { return ETickableTickType::Conditional; }
	virtual bool IsTickable() const override;
	virtual bool IsTickableWhenPaused() const override { return false; }
	virtual UWorld* GetTickableGameObjectWorld() const override;

	// --- state ----------------------------------------------------------------------------------
	const DragonCore::Atlas::AtlasStateData& GetData() const { return State; }
	/** Ink is Mór's hand: false before the flag chart_inked in Saga mode (charcoal), true in free flight. */
	bool IsInked() const { return State.bInked; }
	/** The sheet for a style: Ink resolves to Charcoal until inked. */
	EDragonChartSheet SheetFor(EDragonChartStyle Style) const;
	/** Explored land, 0..1 (the Journey's "charted 38 %"). */
	float GetChartedFraction() const;
	/** The ink reveal plays once at the next chart open after the hand-over; the chart calls this when it starts it. */
	bool ConsumeInkReveal();

	// --- places ---------------------------------------------------------------------------------
	DragonCore::Atlas::Seen GetSeen(FName Id) const;
	/** Islands and places with their seen state, for the chart (rebuilt when Serial changes). */
	const TArray<FDragonChartPlace>& GetChartPlaces() const;
	/** Changes whenever anything the chart draws changes (places, pins, track, heat, ink). */
	uint32 GetSerial() const { return Serial; }
	FOnAtlasDiscovered OnDiscovered;
	/** Story actions and viewpoints: Discover an id now (also mirrors into the world state). */
	void Discover(FName Id);
	void Sight(FName Id);

	// --- pins and tracking ------------------------------------------------------------------------
	/** 0 when the 64 are used. PosM = metres (Z ignored). */
	int32 AddPin(const FVector2D& PosM, DragonCore::Atlas::PinShape Shape, DragonCore::Atlas::PinInk Ink, const FString& Label);
	bool RemovePin(int32 PinId);
	bool SetPinLabel(int32 PinId, const FString& Label);
	/** The player tracks a pin (Kind Pin), a place (Kind Place) or a story marker (Kind Story). Track(None) clears. */
	void TrackPin(int32 PinId);
	void TrackPlace(FName PlaceId);
	void TrackStoryMarker(FName MarkerId);
	void ClearTrack();
	/** Called by the story director when its objective changes: takes the track unless the player's hold applies. */
	void OnStoryObjectiveChanged(FName MarkerId, const FVector& PosM);
	/** Called by the story director when its objective has no target (a talk beat, the chapter's end): a track the story set lets go. */
	void OnStoryObjectiveLost();
	const DragonCore::Atlas::Track& GetTrack() const { return State.Tracked; }
	/**
	 * What the track reads as on the HUD ("Tracking: ...") and on its world marker: a pin's label, or a
	 * place named the way the chart names it (its NameId, else a known id, else its kind: "Viewpoint";
	 * an unscouted camp is only "A camp?"). Never the raw id. Resolved when the track changes.
	 */
	const FText& GetTrackLabel() const { return TrackLabel; }
	/** The clock the trail and the track are laid on (saga playtime, or this session's seconds in free flight). */
	double GetClockS() const { return NowS(); }
	/** Islands discovered by flight wait a tick before reaching the world state; a save takes them now. */
	void FlushPendingMirror();
	/** The tracked waypoint as an Ember marker: UDragonMarkerSubsystem id "atlas_track", kind Pin, source "atlas". */
	static FName TrackMarkerId();

	// --- heat -----------------------------------------------------------------------------------
	/** A sign he found (a trap, a net rack, a snare): + SignFound at PosM. */
	void ReportSign(const FVector& PosM);

	// --- rendering (game thread) -----------------------------------------------------------------
	/** The veil over the sheet (blank vellum, alpha = fog). Never null after first call (a 1x1 clear brush until loaded). */
	const FSlateBrush* GetFogBrush();
	/** The heat hatch overlay; rebuilt here when dirty (call on chart open, not every frame). */
	const FSlateBrush* GetHeatBrush();
	UTexture2D* GetFogTexture() const { return FogTex; }

	// --- save -------------------------------------------------------------------------------------
	DragonCore::Json CaptureData() const;
	/** A blob that fails to parse is logged and leaves a blank charcoal chart (never a crash). */
	void RestoreData(const DragonCore::Json& Blob);
	void ResetForNewSaga();

	// --- debug and shots ---------------------------------------------------------------------------
	void RevealAll();
	void ClearAll();
	void ForceInked(bool bInked);
	/** -UiFake chart shots (DragonAtlasFake.h): replace the whole state (fog re-composed and re-uploaded). */
	void SetDataForShot(const DragonCore::Atlas::AtlasStateData& Data);
	FString DescribeForReport() const;

private:
	void StampAt(ADragonPawn* Pawn);
	void TickDiscovery(ADragonPawn* Pawn);
	void TickHeat(ADragonPawn* Pawn, float Dt);
	void TickInk();
	void ApplyTrackMarker();
	FText ResolvePlaceLabel(FName Id);
	void SyncStoryTrack();
	void EnsureTextures();
	void UploadVeil(const DragonCore::Atlas::Rect& R);
	void RebuildVeilAll();
	void BuildLandMask();
	void RebuildChartPlaces() const;
	bool IsSagaMode() const;
	void Touch() { ++Serial; }

	DragonCore::Atlas::AtlasStateData State;
	std::vector<uint8_t> LandMask;          // ExploredRes², 1 where the heightmap is above the sea
	TArray<uint8> VeilAlpha;                // ExploredRes² (ComposeVeil output)
	TArray<FColor> FogPixels;               // ExploredRes² BGRA staging (RGB = blank vellum)
	UPROPERTY(Transient) TObjectPtr<UTexture2D> FogTex;
	UPROPERTY(Transient) TObjectPtr<UTexture2D> HeatTex;
	FSlateBrush FogBrush;
	FSlateBrush HeatBrush;
	bool bHeatDirty = true;
	mutable TArray<FDragonChartPlace> ChartPlaces;
	mutable uint32 ChartPlacesSerial = MAX_uint32;
	uint32 Serial = 1;
	float StampClock = 0.f;
	float TrailClock = 0.f;
	float SlowClock = 0.f;
	double HeatHoursAccum = 0.0;
	double LastSkyHours = -1.0;
	uint8 LastStage = 0;
	float LastHornBusy = 0.f;
	double TelemetryClock = 0.0;
	bool bSessionAtlas = true;              // free flight: not from a save

	// P6 implementation state (private; IMPL_M3 §3.2).
	void EnsureRefs();
	void DiscoverInternal(FName Id, bool bDeferMirror);
	void InkNow();
	void StartFresh(bool bFreeFlight);
	void BuildHeat();
	double NowS() const;
	TArray<FDragonChartPlace> IslandRefs;   // World.json islands as ids (Kind 255), metres
	TArray<FDragonChartPlace> PlaceRefs;    // discoverable places + settlement centres (not perches, not lair candidates)
	int32 RefsIslandSource = -1;            // source counts the refs were built from (rebuilt when they change)
	int32 RefsPlaceSource = -1;
	TArray<FName> PendingMirror;            // islands discovered by flight, mirrored into the world state a tick later
	FText TrackLabel;                       // GetTrackLabel (ApplyTrackMarker resolves it)
	double SessionClockS = 0.0;             // unpaused game seconds (free flight's clock for the trail and the track)
	double StampMsSum = 0.0;                // telemetry window
	int32 StampCount = 0;
	int32 DirtyMaxW = 0;
	int32 DirtyMaxH = 0;
	double LastHeatBuildS = -1.0e9;         // FPlatformTime of the last heat composite
};
