#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonLightSubsystem.generated.h"

class UPointLightComponent;
class ADragonSky;

/** Gameplay light kinds (SYS_Hunters §3.4): radius by kind unless the registration says otherwise. */
enum class EDragonLightKind : uint8
{
	Brazier,    // 60 m
	Campfire,   // 20 m
	DoorTorch,  // 15 m
	HandTorch,  // 14 m (web carried torches)
	Lantern,    // 10 m
	Beacon,     // 400 m (H2)
	Forge,      // 95 m
	Count
};

/** Why a light changed (the hunt notices snuffs; the HUD shows the flame tick). */
enum class EDragonLightChange : uint8
{
	Lit,        // by a person, by a spark (fire is his betrayer), or at dusk
	Snuffed,    // his downwash (torches and lanterns at once, braziers after 1.2 s)
	Tipped,     // his tail sweep (braziers): out, coals spilled
	Rained,     // unsheltered torches go out over 60-180 s in rain > 0.6
	Removed
};

/** One gameplay light. Positions in metres. */
struct DRAGONFLIGHT_API FDragonGameLight
{
	EDragonLightKind Kind = EDragonLightKind::Brazier;
	FVector PosM = FVector::ZeroVector;    // the flame
	float RadiusM = 60.f;                  // light reaches (1 - d / r) * Intensity
	float Intensity = 1.f;
	bool bLit = true;
	bool bSheltered = false;               // rain never puts it out
	bool bSnuffable = true;                // downwash can snuff it (lanterns on chains: false, H2 doctrine)
	float SnuffHoldS = 1.2f;               // downwash needed (braziers 1.2, torches and lanterns 0)
	FColor Colour = FColor(255, 150, 70);
	FName Owner;                           // structure or person id (for logs)
	// runtime
	float SnuffAccum = 0.f;
	float RainLeft = -1.f;
	float FlameT = 0.f;
	int32 PoolSlot = INDEX_NONE;
	bool bAlive = false;
};

DECLARE_MULTICAST_DELEGATE_ThreeParams(FOnDragonLightChanged, int32 /*Id*/, const FDragonGameLight& /*Light*/, EDragonLightChange /*Why*/);

/**
 * The registry of GAMEPLAY lights (ROADMAP M2; SYS_Hunters §3.4): light is the stealth resource.
 *
 *   AmbientAt(p) = clamp(Daylight(sky) + max over lit lights of (1 - d / r) * Intensity, 0, 1)
 *
 * Daylight is DragonCore::Hunt::Perception::Daylight of the sky's state (the same number perception
 * uses), so "how lit is he" is one function for the HUD's exposure eye and every observer.
 *
 * Rendering: the 8 nearest lit lights within 300 m of the camera get a real UPointLightComponent from a
 * pool on a transient actor (flickering, warm); every lit light within 250 m of the camera emits flame
 * and ember sprites through ADragonFX's hunt channel (FDragonPuff::Channel = 1, its own 300-puff budget,
 * so plasma and spray stay crisp). Nothing is drawn beyond that (a brazier at 1 km is a few pixels:
 * the HISM glow cards are H2).
 *
 * Snuffing: ApplyDownwash (from UDragonHuntSubsystem::Downwash) accumulates per light inside 14 m:
 * torches and lanterns go out at once, braziers after SnuffHoldS; Tipped by a tail sweep (the brazier
 * structure calls TipOver). A spark within 6 m of an unlit brazier or campfire LIGHTS it (Ignite).
 * OnChanged fires for each; the hunt subsystem turns a snuff into a suspicious POI for anyone within 30 m.
 *
 * One per game/PIE world. Ticks with the game (paused: no flicker, no rain). Freeze() for AutoShot.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonLightSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonLightSubsystem* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** Default radius (m) and snuff hold (s) of a kind. */
	static float DefaultRadius(EDragonLightKind Kind);
	static float DefaultSnuffHold(EDragonLightKind Kind);

	/** Adds a light; returns its id (stable until Unregister). */
	int32 Register(const FDragonGameLight& Light);
	void Unregister(int32 Id);
	/** Hand torches move with their bearer. */
	void SetPos(int32 Id, const FVector& PosM);
	void SetLit(int32 Id, bool bLit, EDragonLightChange Why = EDragonLightChange::Lit);
	const FDragonGameLight* Find(int32 Id) const;
	void ForEachLight(TFunctionRef<void(int32 Id, const FDragonGameLight& L)> Fn) const;

	/** Daylight + the best light at a point (0..1). */
	float AmbientAt(const FVector& PosM) const;
	/** The best gameplay light alone (0..1), and which light gave it (INDEX_NONE when none reaches). */
	float LightOnlyAt(const FVector& PosM, int32* OutBestId = nullptr) const;
	/** Inside any lit light's radius (the exposure eye's flame tick, SYS_UI §6.4). */
	bool IsInLightRadius(const FVector& PosM) const;
	/** Daylight of the sky now (Perception::Daylight of FillEnvironment). */
	float GetDaylight() const { return Daylight; }
	/** The perception environment from ADragonSky (sun, cloud, rain, fog, storm); refreshed every tick. */
	const FHuntEnvironment& GetEnvironment() const { return Env; }

	/** Downwash over CentreM (radius 14 m), Strength 0..1, Dt seconds: snuffs as above. */
	void ApplyDownwash(const FVector& CentreM, float Strength01, float Dt);
	/** A spark burst at AtM: lights unlit braziers and campfires within 6 m. */
	void Ignite(const FVector& AtM, float RadiusM = 6.f);
	/** Tail sweep on a brazier: out, coals spill (a smoke puff); stays out until a person relights it. */
	void TipOver(int32 Id);

	FOnDragonLightChanged OnChanged;

	/** AutoShot: stop flicker and rain timers so a frame repeats. */
	void SetFrozen(bool bFreeze) { bFrozen = bFreeze; }
	int32 NumLit() const;

private:
	void FillEnvironment();
	void UpdatePool(const FVector& CamM);
	void EmitFlames(float Dt, const FVector& CamM);
	void TickRain(float Dt);
	void Change(int32 Id, bool bLit, EDragonLightChange Why);

	TArray<FDragonGameLight> Lights;
	TArray<int32> FreeIds;
	FHuntEnvironment Env;
	float Daylight = 1.f;
	bool bFrozen = false;
	float PoolT = 0.f;

	UPROPERTY(Transient) TObjectPtr<AActor> PoolActor;
	UPROPERTY(Transient) TArray<TObjectPtr<UPointLightComponent>> Pool;
	TArray<int32> PoolOwner;               // light id per pool slot (INDEX_NONE free)
	TWeakObjectPtr<ADragonSky> Sky;
};
