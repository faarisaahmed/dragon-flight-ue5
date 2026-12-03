#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonHuntProjectiles.h"
#include "Core/DragonHuntSafety.h"
#include "Core/DragonHuntState.h"
#include "Core/DragonJson.h"
#include "Core/DragonStickWallCore.h"
#include "Core/DragonScentCore.h"
#include "Core/DragonShipCore.h"
#include "DragonHuntSubsystem.generated.h"

class ADragonPawn;
class ADragonPerson;
class ADragonHuntStructure;
class ADragonCageCart;
class UDragonHuntEncounter;
class UDragonCaptivity;
class UStaticMesh;
class UDragonLightSubsystem;
class UDragonWorldSubsystem;
class ADragonScatter;
class ADragonHound;
struct FHuntM6b;
struct FHuntScenario;
struct FDragonForceEvent;
struct FDragonGameLight;
enum class EDragonLightChange : uint8;

DECLARE_MULTICAST_DELEGATE_TwoParams(FOnHuntCaptured, FName /*CampId*/, const FVector& /*AtM*/);
DECLARE_MULTICAST_DELEGATE_TwoParams(FOnHuntEscaped, FName /*CampId*/, FName /*Method: ford, night, struggle*/);

/**
 * Perception's view of the world (DragonPerception.h TerrainQuery + DragonHuntSafety.h WaterQuery) on the
 * game's own data: UDragonWorldSubsystem::HeightAt (bilinear CPU, cm -> m), ADragonScatter::ForestAt
 * (with the camp clearings applied), lakes and the sea for depth and background kind. NEVER the pawn's
 * SolidAtM (a 4.8 km multi-trace: SYS_Hunters §3.3 pitfall). Implemented in DragonHuntTerrain.cpp.
 */
/** A planned knock-back (UDragonHuntSubsystem::PlanShove -> CommitShove). */
struct FHuntShovePlan
{
	DragonCore::Vec3 Start;
	double WantYaw = 0.0;
	DragonCore::Hunt::Safety::ShoveResult Res;
	bool bSafe = true;          // IsSafeShove agreed (the S2 ensure)
};

/** AutoShots (people_*): a person the brain, the routine and the movement leave alone. */
enum class EHuntScript : uint8 { None, Hold, Walk };

class DRAGONFLIGHT_API FHuntTerrain final : public DragonCore::Hunt::Perception::TerrainQuery, public DragonCore::Hunt::Safety::WaterQuery
{
public:
	void Bind(UWorld* World);
	virtual double HeightAt(double X, double Y) const override;
	virtual double ForestAt(double X, double Y) const override;
	virtual DragonCore::Hunt::Perception::GroundKind GroundAt(double X, double Y) const override;
	virtual double DepthAt(double X, double Y) const override;
	/** A camp clearing: no trees inside InnerM, the mask's own cover back by OuterM (also told to ADragonScatter). */
	void AddClearing(const FVector& CentreM, float InnerM, float OuterM);
	float ClearingFactor(double X, double Y) const;   // 0 inside a clearing .. 1 outside
	/** A drag-road's ford (its water stands DepthM deep within RadiusM): the cart's own idea of it. */
	void ResetFords() { Fords.Reset(); }
	void AddFord(const FVector& AtM, float RadiusM, float DepthM);
	/** M6a (Data/Sites/lundr.json): a lane cut through the wood (no trees within HalfW) and bracken patches (low cover). */
	void AddLane(const TArray<FVector2D>& PtsM, float HalfW);
	void AddBracken(const FVector2D& CentreM, float RadiusM);
	void ResetLanes() { LaneSegs.Reset(); BrackenPatches.Reset(); }
	float LaneFactor(double X, double Y) const;     // 0 in a lane's cut .. 1 outside
	float BrackenCover(double X, double Y) const;   // 0..1

private:
	// Rivers (ADragonSea::BuildRivers draws them; the heightfield has no water there): their ribbons as
	// segments in a 64 m hash grid, so DepthAt sees the stream a knocked man would lie in.
	struct FRiverSeg { FVector2D A, B; double HalfW = 0.0, ZA = 0.0, ZB = 0.0; };
	TArray<FRiverSeg> RiverSegs;
	TMap<int64, TArray<int32>> RiverCells;
	bool bRiversBuilt = false;
	void BuildRivers();
	double RiverDepthAt(double X, double Y, double GroundM) const;
	struct FFord { FVector2D C; double R = 0.0, Depth = 0.0; };
	TArray<FFord> Fords;
	struct FLaneSeg { FVector2D A, B; float HalfW = 5.f; };
	TArray<FLaneSeg> LaneSegs;
	TArray<FVector3f> BrackenPatches;

	TWeakObjectPtr<UDragonWorldSubsystem> WS;
	TWeakObjectPtr<ADragonScatter> Forest;           // the scatter actor that answers ForestAt
	struct FClearing { FVector2D C; float In = 0.f, Out = 0.f; };
	TArray<FClearing> Clearings;

	// P3 private (DragonHuntTerrain.cpp). ADragonScatter::ForestAt re-reads the mask PNGs from disk on
	// every call, so perception samples its own copy of the same mask's forest channel.
	friend class UDragonHuntSubsystem;               // sets the sun-glitter lane once per frame (BuildSample)
	bool LoadForestMask();
	double MaskForest(double X, double Y) const;
	TArray<uint8> ForestMask;                        // R of Masks_<res>.png, MaskRes^2
	int32 MaskRes = 0;
	double WorldSizeM = 45000.0;
	bool bGlitter = false;                           // sun low and up: the sea toward it glitters
	double GlitterAzRad = 0.0;
	FVector2D GlitterFromM = FVector2D::ZeroVector;  // the dragon (the eye ray passes him)
};

/**
 * THE HUNT (ROADMAP M2; SYS_Hunters; Docs/Design/IMPL_M2.md). One per game/PIE world.
 *
 * Owns the records (FHuntPerson, authoritative), the camp data (Data/World/Hunt.json), the pooled
 * person actors (tiers A/B), the structures it spawns, the nets in flight (FDragonHuntProjectiles),
 * up to 3 encounters (M2: one camp, so one), the captivity, the per-frame stealth sample, noise, horn
 * calls, the safety counters, telemetry, the Hunt save blob and the console cheats.
 *
 * Files (no unity build; one concern per file):
 *   DragonHuntSubsystem.cpp   lifetime, Tick order, tiers + pool, sample, HUD queries, save, telemetry
 *   DragonHuntData.cpp        Hunt.json -> FHuntWorldDef (+ FHuntRoadDef::AtDistance, FHuntCampDef::FindSpot)
 *   DragonHuntTerrain.cpp     FHuntTerrain
 *   DragonHuntBrain.cpp       perception per person (tier rates, LOS cache), Brain::Step, shouts, routine
 *                             schedule (web plan(): meals, night, owls, watch), duties from the encounter
 *   DragonHuntMove.cpp        heightfield steering (8 headings, ledge/slope/water refusal, separation 1.2 m),
 *                             spot links, investigate walk (web walkToward), knock-back application
 *   DragonHuntSpoor.cpp       spoor ring-buffer stub (2,048 points; laid, never read in M2: H2 trackers)
 *   DragonHuntForces.cpp      (package P4) SparkStep, Blast, NearestPersonM, Noise, SoundHorn, DragonVerb,
 *                             Downwash, KnockDown, StaggerPerson, DispatchForce, OnLightChanged, SafetyFailed,
 *                             RegisterReactor/UnregisterReactor: what the dragon does to people and things
 *   DragonHuntConsole.cpp     Hunt.* cheats (non-Shipping)
 *
 * TICK ORDER (game time; nothing when paused or frozen), after the pawn (TG_PrePhysics) has ticked:
 *   1 sample      FDragonStealthSample from the pawn (+ light at his chest from UDragonLightSubsystem)
 *   2 tiers       4 Hz: significance score, A (< 200 m or engaged, cap 24) / B (< 800 m, cap 48) / C / D,
 *                 hysteresis +-15 %, at most 2 actor binds per frame from the pool
 *   3 minds       perception at the tier's rate (A 10 Hz, B 4 Hz, C 1 Hz; staggered by seed), LOS re-cast
 *                 A 0.25 s, B 0.5 s, C heightfield only 1 s; Brain::Step; shouts; horn
 *   4 encounter   created on the first Alert; ticked (stages every 0.5 s, duties, throws)
 *   5 movement    A 30 Hz, B 15 Hz, C 2 Hz (teleport-free: they keep walking off-screen)
 *   6 nets        FDragonHuntProjectiles::Tick -> hits -> UDragonRestraintComponent::AddHit
 *   7 capture     the restraint component's CaptureClock (it asks CountStandingWithin) -> the last struggle
 *                 -> UDragonCaptivity::BeginCapture
 *   8 captivity   UDragonCaptivity::Tick (cart, escape steps)
 *   9 visuals     ADragonPerson::UpdateFromRecord for bound actors; nets UpdateVisuals
 *  10 telemetry   [Hunt] 2 Hz line under -HuntTelemetry; GT ms measured around 1-9
 *
 * SWITCHES: -NoHunt (or Hunt.Off) = no camp, no people, no clearings, nothing ticks: the world is exactly
 * M1C's. -HuntTelemetry = the 2 Hz line. -HuntSelfTest / -HuntAutoplay: DragonHuntVerify.h. Under
 * -AutoShot the camp exists but stays CALM and frozen unless a hunt_* shot stages it (40-44 are 13 km
 * away and never see it).
 *
 * C10: capture is possible in free roam (Open Skies, free flight) always, and in Saga only once the
 * world-state flag "hunt_capture" is set (Ch V's beat sets it). Before that being Alert means a chase:
 * the encounter runs, nets fly, Bind binds, but CaptureClock never completes.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonHuntSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonHuntSubsystem* Get(const UObject* WorldContext);
	/** -NoHunt on the command line, or Hunt.Off. */
	static bool IsHuntDisabled();
	/** Moves the sky's clock on by Hours (captivity's 8 h, the collapse's 2 h), rolling the saga day through
	 *  UDragonWorldStateSubsystem::OnDayRolledOver when it passes midnight (SetHour alone would not). */
	static void AdvanceClock(const UObject* WorldContext, float Hours);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	/** Early-outs (no work at all) when IsHuntDisabled(), frozen, or the world is paused. */
	virtual TStatId GetStatId() const override;

	// --- set-up ---------------------------------------------------------------------------------
	/** ADragonGameMode::StartPlay: structures, people records (at their beds/posts by the hour), the pool. */
	void SpawnStaticSites();
	/** Data/World/Hunt.json (Content/WorldData/Hunt.json in a package). False when missing or invalid. */
	bool LoadData();
	const FHuntWorldDef& GetWorldDef() const { return Def; }
	FHuntTerrain& GetTerrain() { return Terrain; }
	const FHuntTerrain& GetTerrain() const { return Terrain; }
	const FHuntTuning& GetTuning() const { return Tune; }
	/** Re-reads the difficulty from FDragonUISettings (Gentle/Watchful/Relentless/Custom). */
	void RefreshTuning();

	// --- the dragon -----------------------------------------------------------------------------
	ADragonPawn* GetPawn() const;
	const FDragonStealthSample& GetSample() const { return Sample; }
	const FHuntDragonGeometry& GetGeometry() const { return Geometry; }
	/** Pawn -> hunt. */
	void NotifyDragonEvent(EHuntDragonEvent Event, const FVector& PosM);
	/** Pawn, every frame he hovers low (AGL < 18 m): Strength 0..1 (DragonPawn: Wash). */
	void Downwash(const FVector& CentreM, float Strength01, float Dt, bool bWet);
	/** Pawn: tail sweep (grounded, 1.4 s cooldown) and huff (20 s cooldown) (C32). */
	void DragonVerb(EHuntVerb Verb, const FVector& PosM, float YawRad);

	// --- the spark (ADragonPlasma) ------------------------------------------------------------------
	/**
	 * S1, the mercy fuse: before each of the bolt's sub-step traces. True when the step A -> B (cm) passes
	 * within 3.5 m of a person (or a knocked one): OutBurstCm is where to air-burst (DragonHuntSafety
	 * MercyFuse). Also splits nets in flight along the step (SparkSegment).
	 */
	/**
	 * true: the bolt ends this sub-step at OutBurstCm. *bOutFizzle (when given): a man is within 3 m of the
	 * sub-step's start, so nowhere is safe to burst: it gutters out with no blast (ADragonPlasma::Fizzle).
	 */
	bool SparkStep(const FVector& ACm, const FVector& BCm, FVector& OutBurstCm, bool* bOutFizzle = nullptr);
	/** After ADragonPlasma::Explode: noise 2,500 m, people knocked (10 m) / staggered (25 m) with safe shoves, reactors, lights. */
	void Blast(const FVector& AtCm, float RadiusM, bool bAirBurst, bool bWater);
	/** The mercy air-burst's 0.15 s flash at the burst height (cm): it went off in the AIR, over them. */
	static void AirBurstFlash(const UObject* WorldContext, const FVector& AtCm);
	/** Distance (m) from a point to the nearest person (the S1 ensure in Explode). */
	float NearestPersonM(const FVector& PosM) const;

	// --- noise and horns --------------------------------------------------------------------------
	/** SYS_Hunters §3.6: everyone within RadiusM (sleepers within half) notices a POI jittered by Jitter * d. */
	void Noise(const FVector& PosM, float RadiusM, EHuntNoise Kind, float Jitter = 0.08f);
	/**
	 * A person sounds a call (horn pose for its length; sfx; subtitle "Horn, NW, close: SIGHTED"). A call
	 * while he is still blowing (or within 0.4 s of the last) waits its turn in his queue (playtest round 2:
	 * "Converge" cut "Sighted" off 0.3 s in, the tones overlapped and the subtitle flipped).
	 */
	void SoundHorn(int32 Person, EHornCall Call);
	/** Seconds until every call blown or queued has ended (the first net waits for it). */
	float GetHornBusyS() const;

	// --- people -------------------------------------------------------------------------------------
	const TArray<FHuntPerson>& GetPeople() const { return People; }
	TArray<FHuntPerson>& GetPeopleMutable() { return People; }
	/** Standing (not down, not fleeing, not asleep) within RadiusM of PosM: the capture count (C11). */
	int32 CountStandingWithin(const FVector& PosM, float RadiusM) const;
	void QueryPeopleNear(const FVector& PosM, float RadiusM, TArray<int32>& Out, bool bStandingOnly) const;
	/** S2/S4: knock a person down (45-75 s) with a safe shove away from FromM; or stagger (1.5-3 s). */
	void KnockDown(int32 Person, const FVector& FromM, float ShoveM);
	/** Thrown off his feet by the last struggle's throw-off: a safe shove and 4.7-7.7 s down (not C9's 45-75 s). */
	void SprawlPerson(int32 Person, const FVector& FromM, float ShoveM);
	void StaggerPerson(int32 Person, const FVector& FromM, float ShoveM);
	ADragonPerson* GetActorFor(int32 Person) const;

	// --- encounter, nets, captivity -----------------------------------------------------------------
	UDragonHuntEncounter* GetEncounter() const { return Encounter; }
	EHuntStage GetStage() const;
	FDragonHuntProjectiles& GetProjectiles() { return Projectiles; }
	const FDragonHuntProjectiles& GetProjectiles() const { return Projectiles; }
	UDragonCaptivity* GetCaptivity() const { return Captivity; }
	bool IsCaptureAllowed() const;
	/** Any person Alert, or an encounter running (HUD "Hunted"; saves blocked). */
	bool IsRoused() const;
	/** C28: roused, bound (Bind > 0), struggling or taken. */
	bool IsSaveBlocked(FString* OutWhy = nullptr) const;
	/** Called by the restraint component when the capture clock completes (starts the last struggle). */
	void OnCaptureConditionsMet();
	/** Called by the restraint component when the last struggle ends. */
	void OnStruggleEnded(bool bThrewOff);

	// --- structures (reactors) ----------------------------------------------------------------------
	void RegisterReactor(UObject* Reactor);
	void UnregisterReactor(UObject* Reactor);
	const TArray<TWeakObjectPtr<ADragonHuntStructure>>& GetStructures() const { return Structures; }
	ADragonHuntStructure* FindStructure(FName Id) const;
	ADragonCageCart* GetCart(FName CampId) const;

	// --- HUD (FDragonHudHuntModel reads these once per frame) ---------------------------------------
	void GetAwarenessMarks(TArray<FHuntMarkInfo>& Out, float MaxM = 480.f, int32 MaxN = 24) const;
	void GetThreats(TArray<FHuntThreat>& Out) const;
	float GetExposure() const { return Exposure; }
	bool IsDragonInLight() const { return bDragonInLight; }
	float GetAlarmLeft() const { return AlarmLeft; }
	/** Within 600 m of any person (HUD context NearPeople). */
	bool IsNearPeople() const { return NearestPersonToDragonM < 600.f; }
	float GetNearestPersonToDragonM() const { return NearestPersonToDragonM; }
	bool HasEverBeenThrownAt() const { return bFirstThrowSeen; }

	// --- save (C28: blob "Hunt", DragonHuntState.h) -------------------------------------------------
	DragonCore::Json CaptureData() const;
	void RestoreData(const DragonCore::Json& Blob);
	/**
	 * Loads, new sagas and the title happen in place in the same world (no level travel), so whatever
	 * is live of the hunt belongs to the game being left: the captivity is cancelled, the encounter ended,
	 * the nets in flight dropped, the dragon's restraints, condition and struggle cleared, his cage and
	 * collapse let go, the escape's waiting autosave dropped. bCamp: the camp back to its routine for the
	 * hour (ResetCamp; a load does this itself once the saved hour is restored). bForgetSaga: the Hunt
	 * blob's counters and camp state too (a new saga).
	 */
	void ResetLive(bool bCamp, bool bForgetSaga);

	// --- M6a: the stick-wall, Island Heat, Reach (DragonStickWall.cpp; IMPL_M6 §2) ---------------------
	DragonCore::Hunt::Wall::StickWall& GetWall() { return Wall; }
	const DragonCore::Hunt::Wall::StickWall& GetWall() const { return Wall; }
	/** Absolute game hours: the saga day (or free flight's own midnights) * 24 + the sky's hour. */
	double GameHoursNow() const;
	/** The island under a point (FDragonIds::IslandAt), "isle_sea" over open water. */
	FName IslandOf(const FVector& PosM) const;
	/** Is anyone watching him now: a hood-man aware of him, the islanders of the settlement he is in, a hound near? */
	bool IsWitnessedNow(FString* OutWho = nullptr) const;
	/** A sign of him for the wall (witnessed now, or bForce: tracks read later, a hound's nose). */
	void RecordSign(DragonCore::Hunt::Wall::Sign Sign, const FVector& PosM, bool bForceWitness = false);
	void AddIslandHeat(const FVector& PosM, DragonCore::Hunt::Wall::HeatEvent Event);
	/** The story's tier (Ch III: 1). Free flight: -HuntReach=N, else 1 (0 in unattended runs). */
	void SetStoryReach(int32 Tier);
	int32 GetReachAt(FName Island) const;
	bool IsDoctrineArrived(DragonCore::Hunt::Wall::Doctrine D) const { return Wall.Arrived(D); }
	/** The wall's own debug: N witnessed night sightings at the camp now (Hunt.Wall.Night N; -HuntWallDemo). */
	void DebugNightSightings(int32 N);

	// --- M6a: scent and spoor (DragonHuntSpoor.cpp; IMPL_M6 §3) -----------------------------------------
	const DragonCore::Hunt::Scent::Trail& GetScent() const { return Scent; }
	/** Rain 0..1 for the trail's decay (the sky's weather). */
	float GetRain01() const;
	/** The wind for scent: where it blows TO (unit, metres) and its speed m/s (ADragonSky::GetWind). */
	FVector GetWindToM(float* OutSpeed = nullptr) const;
	/** The scent ground under a point: water (sea, lake, a river's ribbon), bracken (Lundr's patches), rock, snow, sand, moor, grass. */
	DragonCore::Hunt::Scent::Ground ScentGroundAt(const FVector& PosM) const;
	/** Lundr's bracken lanes and patches (Data/Sites/lundr.json): cover for a crouched dragon, no trees in a lane. */
	float BrackenAt(double X, double Y) const;

	// --- M6a: the hounds (DragonHound.cpp; IMPL_M6 §3) -------------------------------------------------
	enum class EPackState : uint8 { Off, Kennel, Out, Home };
	/** Gauti and his dogs set out from OriginM on his freshest line (story: "hounds"; free roam: a party). */
	void StartPack(const FVector& OriginM, FName Why, int32 NumHounds = 3, bool bStory = false);
	/** Gauti whistles them in; they walk home to the kennel spot (or vanish, a free-roam party). */
	void RecallPack(FName Why);
	/** The dogs at heel by Gauti at AtM (the camp's kennel), nobody hunting. bOff: no pack at all. */
	void KennelPack(const FVector& AtM, bool bOff = false);
	EPackState GetPackState() const { return PackState; }
	struct FHoundView { FVector PosM = FVector::ZeroVector; float YawRad = 0.f; uint8 Mode = 0; float Scent = 0.f; FName Name; bool bBaying = false; };
	void GetHounds(TArray<FHoundView>& Out) const;
	/** Where Gauti is (false when no pack). */
	bool GetHandler(FVector& OutM) const;
	/** Runs broken this outing (water, rock, flight): the story's "broke the trail" (flag hounds.lost too). */
	int32 GetPackBreaks() const { return PackBreaks; }
	/** Seconds since any hound last bayed (1e9 never this outing). */
	double GetSinceBayS() const { return SinceBayS; }
	/** Shots and the set piece: put the pack exactly (hound i at HoundsM[i] in Modes[i] (Scent::Mode), legs moving at
	 *  SpeedMS on the spot), Gauti at HandlerM facing YawRad; held (no minds) until the pack is started or recalled. */
	void StagePack(const TArray<FVector>& HoundsM, const TArray<uint8>& Modes, const FVector& HandlerM, float YawRad, float SpeedMS);

	// --- M6a: the story's hunt commands (DragonHuntStory.cpp; IMPL_M6 §5.1) ------------------------------
	/** {"hunt":cmd}: reach:N, quiet / wake (the camp sleeps sound), kennel, hounds, recall, thoka, off, gear:<id>. */
	void StoryCommand(const FString& Cmd);
	/** Lundr's site (Data/Sites/lundr.json): the kennel, the measuring camp's gear points. */
	FVector GetKennelM() const { return SiteKennelM; }
	struct FSiteProp { FName Id; FName Mesh; FVector PosM = FVector::ZeroVector; float YawDeg = 0.f; float RadiusM = 1.f; FName Gear; };
	const TArray<FSiteProp>& GetSiteProps() const { return SiteProps; }
	/** The shots: a doctrine arrived now (its world change too). */
	void DebugArriveDoctrine(DragonCore::Hunt::Wall::Doctrine D);
	/** The UI shots (ui_chart_ink_z1_tiund, ui_folk_tiund): the wall as after a while of Act I - Heat on Lundr, Varðey and
	 *  Hagey, Reach 1, Lantern Season arrived, Bracketing on its way, the Hands met, two tools read. */
	void DebugTiund();
	/** The shots: his line laid along these points (metres), the newest last, AgeMin minutes old at the start. */
	void DebugLayTrail(const TArray<FVector>& PtsM, float AgeMin);

	// --- M6a: free-roam hunts (DragonStickWall.cpp; IMPL_M6 §2.6) ------------------------------------
	/** The last free-roam decision's reason ("cooldown", "heat", "launch" ...), for the Folk page and telemetry. */
	const TCHAR* GetFreeRoamWhy() const { return *FreeRoamWhy; }

	// --- M6b: Ketill, the gyrfalcons, the beacon relay, the boats, the set gear, the word-boats (IMPL_M6 §11-§17) ---
	/** Sites (DragonHuntSites.cpp): Data/Sites/ketill.json (the works in the pit, the spiral road's 16 braziers, the fog, the
	 *  tar-boilers' smoke, Bersi, the tribute falcons on their blocks, the stick-chart) and hagey_lure.json (the lure-ring, the
	 *  seal pup, the fleyg-frames in the dunes, the boats' crescent). Ketill's crew is a camp of its own (camp_ketill). */
	bool IsKetillNight() const;
	/** Smoke density 0..1 at a point (the tar-boilers' plumes): falcons and the watch cannot see through it. */
	float SmokeAt(const FVector& PosM) const;
	/** Inside Ketill's pit fog (night, the story's fog): how far one sees there (1e9 outside). */
	float FogVisAt(const FVector& PosM) const;
	int32 GetKetillSnuffed() const;
	/** Structures M6b spawned beyond the camps' own (Hagey's frames and stake, the relay's cairns, doctrine hides and decoys). */
	int32 GetM6bStructureCount() const;
	/** Falcons (DragonFalcon.cpp): cast one off from FromM (the austringer's fist); bStory: Fǫnn in Ch IV. Returns its index. */
	int32 LaunchFalcon(FName Id, const FVector& FromM, bool bStory);
	void RecallFalcons();
	/** A falcon has him in sight and is waiting on over him now (every crew within 2 km knows where he is). */
	bool IsFalconMarking(FString* OutWho = nullptr) const;
	struct FFalconView { FVector PosM = FVector::ZeroVector; FVector VelM = FVector::ZeroVector; uint8 Mode = 0; bool bMarking = false; FName Id; };
	void GetFalcons(TArray<FFalconView>& Out) const;
	/** The beacon relay (DragonHuntBeacons.cpp): Hunt.json's posts; Ignite lights one (a sighting, the story). */
	bool IgniteBeacon(FName PostId, FName Why);
	int32 CountBeaconsLit() const;
	/** Boats (DragonHuntShip.cpp): the Tíund's chase (net-knarrs and harpoon færings) out from FromM after him. */
	void LaunchChase(const FVector& FromM, int32 NumKnarrs, int32 NumFaerings, FName Why);
	void CallBoatsHome(FName Why);
	int32 CountShips(FName Role = NAME_None) const;
	/** Set gear (DragonHuntTrap.cpp): the drop-nets over his logged boil-sites, the lure-ring's frames. */
	void SetDropNets(bool bOn);
	void ArmLure(bool bArm);
	void SpringLure(FName Why);
	/** Word-boats and false sign (DragonWordBoats.cpp): the number of false sticks on the wall. */
	int32 GetFalseSticks() const;
	/** Shots and the bench: put the M6b pieces in a known state (any story command, plus "tick_sites"). */
	void DebugM6b(const FString& What);
	/** The sites' named points (metres): pit, rim, great_mew, mews, bear_pen, hall, chart, ylva, ragnfridr, bay, pup, boil,
	 *  skerries, croft, frame0..2, road0 (its start) .. road1 (its end). False when unknown. */
	bool GetM6bPoint(FName What, FVector& OutM) const;
	const TArray<FVector>& GetKetillRoad() const;
	/** Shots: a boat placed and held (moored) at AtM facing YawRad; Kind as DragonCore::Hunt::Ship::Kind. */
	int32 DebugSpawnShip(uint8 Kind, const FVector& AtM, float YawRad);
	/** Shots: a falcon held at PosM flying at VelM (its wings beat; no mind). */
	void DebugPoseFalcon(FName Id, const FVector& PosM, const FVector& VelM, float Bank, float Dt);
	/** Shots: a relay post's state forced (0 cold .. 3 lit, 4 doused) and its fire shown. */
	void DebugBeacon(FName PostId, int32 State);
	/** Called by Blast (a spark burst): falcons flushed, pyres lit, frames jammed, hides take it. */
	void NotifyBlastM6b(const FVector& AtM, bool bAirBurst);

	// --- Pass 2: scripted scenarios that fly him into M6b's gear (DragonHuntScenario.cpp; FIX_Pass2 §1) ---------------
	/** harpoon, harpoon_roll, dropnet, curtain, bracketing, wordboat, hounds, falcon_patrol (also -HuntScenario=all|a+b). */
	static const TArray<FString>& GetScenarioNames();
	/** The M6b sites are up and he is in the world (not in unattended runs). */
	bool IsScenarioReady() const;
	bool StartScenario(const FString& Name);
	bool IsScenarioRunning() const;
	/** 0 running (or none), 1 passed, -1 failed; OutVerdict the last line. */
	int32 GetScenarioStatus(FString* OutVerdict = nullptr) const;

	// --- story hooks ----------------------------------------------------------------------------------
	FOnHuntCaptured OnCaptured;
	FOnHuntEscaped OnEscaped;

	// --- tests, shots, bench --------------------------------------------------------------------------
	/** Stop everything (minds, movement, nets, lights) so an AutoShot frame repeats; poses hold. */
	void SetFrozen(bool bFreeze);
	bool IsFrozen() const { return bFrozen; }
	/** Back to the camp's start: everyone calm at the hour's routine, nets restocked, no encounter, no captivity. */
	void ResetCamp();
	/** Bench HuntCamp leg: N extra crew records round the first camp, all Alert (the budget is measured with them). */
	void SpawnBenchCrowd(int32 N);
	/** Places a person exactly (shots): position, yaw, state, act, knocked time. */
	void StagePerson(int32 Person, const FVector& PosM, float YawRad, EHuntState State, EHuntAct Act, float KnockedForS = 0.f);
	/** people_* shots: hold a staged person as staged (Hold) or walk him straight along DirM at SpeedMS (Walk);
	 *  cleared by StagePerson and ResetCamp. */
	void StageScript(int32 Person, EHuntScript Mode, const FVector& DirM = FVector::ZeroVector, float SpeedMS = 0.f);
	double GetClock() const { return Clock; }
	/** Starts the encounter now at the camp, as if the watch had sounded "Sighted". */
	void ForceAlert(FName CampId);
	const FHuntTelemetry& GetTelemetry() const { return Telemetry; }
	/** Safety ensures that fired (must stay 0; logged on every fire and in the autoplay verdict). */
	int32 GetEnsureCount() const { return EnsureCount; }
	/** Every safety check routes through here: logs, ensureMsgf (Development), counts. */
	void SafetyFailed(const TCHAR* Rule, const FString& Detail);

private:
	// DragonHuntSubsystem.cpp
	void BuildSample(float Dt);
	void UpdateTiers();
	void BindActor(int32 Person);
	void UnbindActor(int32 Person);
	void TickTelemetry(float Dt, double TickMs);
	// DragonHuntBrain.cpp
	void TickMinds(float Dt);
	void Perceive(FHuntPerson& P, float Dt);
	void PlanRoutine(FHuntPerson& P);
	void Shout(int32 From);
	void ApplyDuty(FHuntPerson& P, float Dt);
	// DragonHuntMove.cpp
	void TickMovement(float Dt);
	bool WalkToward(FHuntPerson& P, const FVector& TargetM, float Dt, float Speed);
	FVector Steer(const FHuntPerson& P, const FVector& Want) const;
	/**
	 * S2. A shove planned against the terrain, the water, every structure's footprint and every fire
	 * (GatherShoveObstacles). bLying (a knock-down, a sprawl): also somewhere dry and clear of fire to lie;
	 * returns false when there is nowhere, not even where he stands: the caller staggers him instead.
	 */
	bool PlanShove(int32 Person, const FVector& FromM, float ShoveM, bool bLying, FHuntShovePlan& Out) const;
	void CommitShove(int32 Person, const FHuntShovePlan& Plan);
	void ApplyShove(int32 Person, const FVector& FromM, float ShoveM);
	void GatherShoveObstacles(std::vector<DragonCore::Hunt::Safety::Obstacle>& Out) const;
	// DragonHuntSpoor.cpp
	void TickSpoor(float Dt);
	// DragonHuntForces.cpp
	void DispatchForce(const FDragonForceEvent& E);
	void OnLightChanged(int32 Id, const FDragonGameLight& L, EDragonLightChange Why);

	bool bLoaded = false;
	bool bSpawned = false;
	bool bFrozen = false;
	FHuntWorldDef Def;
	FHuntTerrain Terrain;
	FHuntTuning Tune;
	DragonCore::Hunt::Rng R;

	TArray<FHuntPerson> People;
	UPROPERTY(Transient) TArray<TObjectPtr<ADragonPerson>> ActorPool;
	/** Every kit mesh the camp's people wear, loaded when the sites spawn (a bind never sync-loads mid-flight). */
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMesh>> KitMeshes;
	void PreloadKitMeshes();
	TArray<int32> FreeActors;
	TArray<TWeakObjectPtr<ADragonHuntStructure>> Structures;
	TArray<TWeakObjectPtr<UObject>> Reactors;

	FDragonHuntProjectiles Projectiles;
	UPROPERTY(Transient) TObjectPtr<UDragonHuntEncounter> Encounter;
	UPROPERTY(Transient) TObjectPtr<UDragonCaptivity> Captivity;

	FDragonStealthSample Sample;
	FHuntDragonGeometry Geometry;
	float Exposure = 0.f;
	bool bDragonInLight = false;
	float NearestPersonToDragonM = 1e9f;
	float AlarmLeft = 0.f;
	bool bFirstThrowSeen = false;
	double SinceSparkShot = 99.0, SinceSplash = 99.0, SinceHuff = 99.0;
	float TierT = 0.f;
	double Clock = 0.0;                    // hunt seconds (game time while not frozen)

	// Spoor (H2): ring buffer, laid only.
	struct FSpoorPoint { FVector PosM; double Time = 0.0; uint8 Kind = 0; float Strength = 0.f; };
	TArray<FSpoorPoint> Spoor;
	int32 SpoorHead = 0;
	FVector LastSpoorM = FVector::ZeroVector;

	FHuntTelemetry Telemetry;
	float TelemetryT = 0.f;
	double GtAccum = 0.0;
	int32 GtFrames = 0;
	int32 EnsureCount = 0;
	FDelegateHandle LightHandle;
	TWeakObjectPtr<ADragonPawn> PawnRef;

	// --- P3 private implementation state (IMPL_M2 §1.2: a package may add private members) -----------
	/** One planned routine step (web plan(): { to, act, dur, yaw, look, face, carry, near }). */
	struct FHuntStep
	{
		FVector ToM = FVector::ZeroVector;
		int32 Spot = INDEX_NONE;            // camp spot it goes to (routed over the links), or none
		EHuntAct Act = EHuntAct::Walk;
		float DurS = 10.f;
		float YawRad = 0.f;
		bool bYaw = false;
		bool bLook = false;
		FVector LookM = FVector::ZeroVector;
		int32 Face = INDEX_NONE;            // a person to face (chat)
		bool bCarry = false;
		bool bGroundSeat = true;
		float NearM = 0.5f;
	};
	/** Per-person runtime the record does not carry (parallel to People). */
	struct FHuntPersonRt
	{
		FHuntStep Steps[4];
		int32 NumSteps = 0;
		uint8 PlanPart = 0;                 // the day part the steps were planned for (the bell re-plans)
		float WakeIn = -1.f;                // asleep, woken by a shout or the horn: seconds until he is out
		float PerceiveAcc = 0.f;            // time since the last perception tick
		float MoveAcc = 0.f;                // movement time owed at the tier's rate
		float WantYaw = 0.f;
		float StuckT = 0.f;
		float ShoveT = -1.f;                // a safe shove sliding (0.4 s)
		FVector ShoveFrom = FVector::ZeroVector;
		FVector ShoveTo = FVector::ZeroVector;
		FVector FleeTo = FVector::ZeroVector;
		float QuietT = 0.f;                 // seconds out of contact (morale recovers after 3 s)
		bool bMobile = true;
		bool bSees = false;
		uint8 LastTier = 255;
		// Looking round (playtest round 1: a camp blind to one side): a sentry steps his watch through four
		// headings; a man at work glances up and round now and then.
		float LookNextT = 0.f;              // hunt clock of the next heading step / glance
		float GlanceEndT = 0.f;             // a glance lasts until here
		float GlanceYaw = 0.f;              // the glance's head turn (rad, relative to the body)
		int32 WatchHeading = 0;             // 0..3: the sentry's quarter
		int32 TendFor = INDEX_NONE;         // a calm comrade kneeling by this knocked man
		double HornFreeAt = 0.0;            // hunt clock when he may sound his next call (end + 0.4 s)
		EHuntScript Script = EHuntScript::None;   // people_* shots (StageScript)
		FVector ScriptFromM = FVector::ZeroVector, ScriptDirM = FVector::ZeroVector;
		float ScriptSpeed = 0.f;
		double ScriptT0 = 0.0;
	};
	/** Calls waiting for the caller's last one to end (SoundHorn). */
	struct FHornQueued { int32 Person = INDEX_NONE; EHornCall Call = EHornCall::Sighted; };
	TArray<FHornQueued> HornQueue;
	void TickHornQueue();
	TArray<FHuntPersonRt> Rt;
	/** Spot-link adjacency per camp (indices into the camp's Spots). */
	TArray<TArray<TArray<int32>>> Links;
	DragonCore::Hunt::HuntStateData SaveState;
	TArray<int32> FireLights;               // the camps' campfires (Fire spots), UDragonLightSubsystem ids
	int32 FlungTorch = INDEX_NONE;          // the watch's torch thrown toward a sound in the dark (one at a time)
	float FlungTorchLeft = 0.f;
	TArray<FHuntHit> HitScratch;
	TArray<int32> SortScratch;
	TArray<float> ScoreScratch;
	int32 SpawnBudget = 0;                  // pool spawns + binds left this frame (<= 2)
	float CampT = 0.f;                      // 1 Hz camp upkeep
	float PrevHours = -1.f;
	int64 HuntDay = 0;                      // midnights seen (free flight has no saga day)
	int64 StockDay = -1;
	float GtWindowT = 0.f;
	double PhaseMs[9] = {};
	bool bTelemetryOn = false;
	bool bTelemetryVerbose = false;

	void TearDownSites();
	void SpawnStructure(int32 CampIndex, const FHuntStructureDef& S);
	void AddPerson(int32 CampIndex, int32 DefIndex);
	void PlaceForHour(int32 Person);
	void TickCamp();
	void TickActors(float Dt);
	void SpawnPool();
	void MovePerson(int32 Person, float Dt);
	void LiveRoutine(int32 Person, float Dt);
	void DoDuty(int32 Person, float Dt);
	bool WalkPath(FHuntPerson& P, float Dt, float Speed, float NearM);
	void RouteTo(int32 Person, const FVector& ToM, int32 ToSpot);
	int32 NearestSpot(int32 Camp, const FVector& PosM) const;
	void ReleaseSpot(FHuntPerson& P);
	void Wake(int32 Person);
	void FaceAndSit(int32 Person, float Dt);
	float HoursNow() const;
	int64 DayNow() const;
	void HandleCaptured(FName CampId, const FVector& AtM);
	void HandleEscaped(FName CampId, FName Method);

	// --- M6a private (DragonStickWall.cpp, DragonHound.cpp, DragonHuntSpoor.cpp) ---------------------
	DragonCore::Hunt::Wall::StickWall Wall;
	DragonCore::Hunt::Scent::Trail Scent;
	float WallT = 0.f;                      // 1 Hz wall upkeep
	bool bWallReachSet = false;             // the free-flight default was applied
	bool bWallUnattended = false;           // golden, autoplay, bench, shots: no free-roam parties, no doctrines in the world
	double PlayS = 0.0;                     // play clock for the wall's rate limits (never frozen-time)
	int32 PrevRollDir = 0;
	bool bWasPerched = false;
	float PerchHeldS = 0.f;
	int64 PrevFishCaught = -1, PrevSlept = -1;
	double LastLowPassS = -1e9;
	bool bPrevAlertAny = false;
	TArray<TWeakObjectPtr<ADragonHuntStructure>> LanternBaskets;
	bool bLanternsUp = false;
	double FreeRoamLastPartyS = -1e9;
	double FreeRoamLastEscapeS = -1e9;
	FString FreeRoamWhy;
	bool bPartyIsFreeRoam = false;
	double PartyStartS = 0.0, PartyContactS = 0.0;
	void TickWall(float Dt);
	void DrainWallEvents();
	void SenseWallSigns(float Dt);
	void TickFreeRoam();
	void UpdateLanternSeason();
	void LoadSiteLanes();
	struct FBrackenLane { TArray<FVector2D> Pts; float HalfW = 5.f; };
	struct FBrackenPatch { FVector2D C; float R = 8.f; };
	TArray<FBrackenLane> Lanes;
	TArray<FBrackenPatch> Patches;
	FVector SiteKennelM = FVector::ZeroVector;
	TArray<FSiteProp> SiteProps;
	bool bCampQuiet = false;
	float ThokaT = -1.f;
	FVector ThokaAtM = FVector::ZeroVector;
	float PackStagedSpeed = 0.f;
	void SpawnSiteProps();
	void TickGearRead();

	EPackState PackState = EPackState::Off;
	DragonCore::Hunt::Scent::Mind Hounds[3];
	int32 NumHounds = 0;
	UPROPERTY(Transient) TArray<TObjectPtr<ADragonHound>> HoundActors;
	UPROPERTY(Transient) TObjectPtr<ADragonPerson> HandlerActor;
	FHuntPerson Handler;                    // Gauti's record (not in People: no brain, no encounter duty)
	FVector KennelM = FVector::ZeroVector;
	FVector PackOriginM = FVector::ZeroVector;
	FVector PackLeadM = FVector::ZeroVector;    // where he was last known: Gauti walks the dogs there until they own the line
	bool bPackCast = false, bPackRecall = false, bPackStory = false;
	int32 PackBreaks = 0;
	double SinceBayS = 1e9;
	float BayNoiseT = 0.f;
	float PackT = 0.f;
	bool bPackStaged = false;
	void TickPack(float Dt);
	void EnsurePackActors();
	void TickHandler(float Dt, const FVector& DragonM);

	// --- M6b private (DragonHuntSites.cpp, DragonFalcon.cpp, DragonHuntBeacons.cpp, DragonHuntShip.cpp, DragonHuntTrap.cpp,
	// DragonWordBoats.cpp; the state is FHuntM6b in Private/DragonHuntM6b.h) --------------------------------------------
	TSharedPtr<FHuntM6b> M6b;
	FHuntM6b& M6() const;
	/** Reads ketill.json and hagey_lure.json into Def (camp_ketill) before the camps spawn. */
	void LoadM6bSites();
	/** After SpawnStaticSites: the sites' props, fog, smoke, birds, the relay's posts. */
	void SpawnM6bSites();
	void TickM6b(float Dt);
	void TickSites(float Dt);
	void TickFalcons(float Dt);
	void TickBeacons(float Dt);
	void TickShips(float Dt);
	void TickTraps(float Dt);
	void TickWordBoats(float Dt);
	void TickFootprints(float Dt);
	bool StoryCommandM6b(const FString& Cmd);
	void UpdateDoctrineHardware();
	/** A new saga: Lantern Season's baskets, the curtains, hides, decoys and lure-rings come down with the wall (Pass 2). */
	void ClearDoctrineHardware();
	void ScheduleSupplyKnarr(DragonCore::Hunt::Wall::Doctrine D, double ThresholdH, double ArriveH);
	void SetKetillNight(bool bOn);
	void SnuffKetill(int32 N);
	void LoadBeacons();
	int32 SpawnShip(DragonCore::Hunt::Ship::Kind K, FName Role, const FVector& AtM, float YawRad);
	void SpawnHagey();
	void SpawnKetillProps();
	bool bM6bUnattended = false;

	// --- Pass 2: scenarios (DragonHuntScenario.cpp) ------------------------------------------------------
	TSharedPtr<FHuntScenario> Scn;
	TArray<FString> ScnQueue;
	double ScnQueueStartS = 0.0;
	bool bScnQueueRead = false, bScnFromCmd = false, bScnSummaryDone = false;
	int32 ScnPassed = 0, ScnFailed = 0;
	FString ScnSummary;
	void TickScenario(float Dt);
};
