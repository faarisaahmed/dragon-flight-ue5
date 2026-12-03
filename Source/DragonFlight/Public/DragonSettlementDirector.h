#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DragonHuntTypes.h"
#include "Core/DragonDriveCore.h"
#include "DragonSettlementDirector.generated.h"

class ADragonPerson;
class AActor;
class UStaticMeshComponent;

/**
 * Villages that live and react (ROADMAP M5 "DragonSettlementDirector.* and the villager pool: schedules as a function
 * of time, doors barring, the alarm bell, a dog barking. Varðvík only at full density; other settlements get smoke and
 * lamps" (ADragonHearths already does the smoke and lamps everywhere); IMPL_M5 §5.1). A world subsystem, ticked on
 * game time.
 *
 *   Villagers   Varðvík's people as records (FHuntPerson-shaped, no hunt brain): each has a home door and a day of
 *               walks between the village's work places (racks, boats, the squares, byres) on its path graph
 *               (Settlements.json "paths"), by the hour: out from 05:30-07:30 to 20:30-22:30, a few night fishers
 *               by the boats. Drawn by a pool of 16 ADragonPerson actors with the real skeletal islander bodies
 *               (IMPL_People2: islander_woman, islander_oldman, islander_gaelwoman), bound nearest the camera first
 *               within 300 m (tier A inside 60 m), the rest records only. Inside a house = not drawn.
 *   Reactions   from the M4b watcher (UDragonPlacesComponent::GetIslanderLevel, DragonCore::Approach::Islander):
 *               Alert: those within 160 m stop and stare, some point, a dog barks from a door near him; at night a few
 *               come out of their doors to look. Flee: those within 220 m run home and BAR the door (their door lamp
 *               goes dark: ADragonHearths::SetBarred), for 120 s after he is gone. Two bolts inside 90 s, or a flat-out
 *               pass low over the roofs, ring the ALARM BELL (DragonStorySfx::Bell at Fjallskáli): everyone in, doors
 *               barred 180 s.
 *   Regard      (C15, STORY_BIBLE §5.3) Fear for frightening them (a bolt -1.5, the bell -3, at most once a minute),
 *               Kin for being seen calm (on his feet, slow, watched without a bolt for 20 s: +1, once a day).
 *   Story cast  the story's people (actions and scene events "cast"/"uncast": Mór, Tóki, Sǫlvi, the hood-man, the
 *               rowers): a person at a point doing an act, walking or rowing to a second point, in a færing
 *               (Data/Village faering_a) wherever the point is open water. Not saved: a beat's enter list replays
 *               its casts on resume.
 *
 * -NoVillagers: no villagers (the story cast still works). Logs: "[Village] ...", "[Regard] ...", "[Cast] ...".
 */
UCLASS()
class DRAGONFLIGHT_API UDragonSettlementDirector : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonSettlementDirector* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	// --- the story cast ------------------------------------------------------------------------------
	/**
	 * A story person (re)placed: Id (npc_mor ...), at AtM (metres; Z found on the ground or the sea), facing YawDeg,
	 * doing Act (idle, walk, tend, sit, work, kneel, point, chat, row, stand), with the body Body (a people_runtime
	 * id; None: islander_gaelwoman). With ToM, walks (or rows) there at SpeedMS. A known Id moves instead of a new one.
	 */
	void Cast(FName Id, const FVector& AtM, float YawDeg, FName Act, FName Body, const FVector* ToM = nullptr, float SpeedMS = 1.3f);
	/** "*" removes every story person. */
	void Uncast(FName Id);
	/**
	 * M8a (IMPL_M8 §3): a story person off the ground - a fowler braced on his rope down Fuglabjarg's face, a man in the surf:
	 * his feet at ZM (metres) from now on; bOff false puts him back on the ground (or the sea).
	 */
	void SetCastHang(FName Id, bool bOn, double ZM = 0.0);
	/** M8a: quietly moves a story person (metres; Z is the hang's or the ground's) and sets what he does (an EHuntAct; Count keeps it). */
	void SetCastPose(FName Id, const FVector& AtM, float YawDeg, EHuntAct Act = EHuntAct::Count);
	int32 NumCast() const { return CastMembers.Num(); }
	bool HasCast(FName Id) const;
	/** Where a cast member stands now (metres), false when there is none. */
	bool GetCastPos(FName Id, FVector& OutM) const;

	// --- the village -----------------------------------------------------------------------------------
	int32 NumVillagers() const { return Villagers.Num(); }
	int32 NumOutside() const;
	int32 NumDrawn() const;
	int32 NumBarred() const;
	bool IsAlarmRinging() const { return AlarmS > 0.f; }
	/** Shots and tests: puts N villagers out at once round a point (metres), staring at him or about their work. */
	void StageVillagers(const FVector& NearM, float RadiusM, int32 Count, bool bStaring);
	/** Game-thread ms the last tick took (the bench's villageGT). */
	double GetLastTickMs() const { return LastTickMs; }
	/**
	 * The herring drive (Ch II's "three ways to eat"; DragonCore::Drive): while the world flag herring.drive is set, a
	 * shoal lies off Gylta (a bait ball of 120 herring under a boil, the flocks' own herring mesh) and shies from him
	 * when he is low and near; pushed into the cove it is driven (flag herring.driven 1, log "[Drive] ..."). Null pos
	 * when inactive.
	 */
	bool GetDriveShoal(FVector& OutM, bool& bOutDriven) const;

private:
	struct FCastMember
	{
		FName Id;
		FName Body;
		FHuntPerson Rec;
		FVector ToM = FVector::ZeroVector;
		bool bTo = false;
		float SpeedMS = 1.3f;
		EHuntAct RestAct = EHuntAct::Chat;
		bool bBoat = false;
		bool bHang = false;             // M8a: off the ground (SetCastHang)
		double HangZ = 0.0;
		TWeakObjectPtr<ADragonPerson> Actor;
		TObjectPtr<UStaticMeshComponent> Boat = nullptr;
	};

	enum class EVillagerPhase : uint8 { Inside, Walking, Dwelling, Watching, Fleeing };

	struct FVillager
	{
		FHuntPerson Rec;
		FName Body;
		int32 HomeNode = INDEX_NONE;
		int32 AtNode = INDEX_NONE;
		TArray<FVector> Route;          // metres, the rest of the walk
		EVillagerPhase Phase = EVillagerPhase::Inside;
		float PhaseS = 0.f;             // time left in the phase (dwelling, watching)
		float OutH = 6.f, InH = 21.f;   // the day's hours out of doors
		bool bNightFisher = false;
		float BarredS = 0.f;            // the door stays barred this long
		int32 Actor = INDEX_NONE;       // index into Pool
	};

	void EnsureVillage();
	void TickVillage(float Dt, const FVector& CamM, const FVector& DragonM);
	void TickCast(float Dt, const FVector& CamM, const FVector& DragonM);
	void BindActors(const FVector& CamM);
	void StartWalk(FVillager& V, int32 ToNode, float SpeedMS);
	bool StepRoute(FVillager& V, float Dt);
	int32 PickWorkNode(const FVillager& V) const;
	void Route(int32 From, int32 To, TArray<FVector>& Out) const;
	ADragonPerson* SpawnPerson(int32 Index, FName Body, uint32 Seed);
	void UpdateActor(ADragonPerson* A, const FHuntPerson& Rec, float Dt, const FVector& DragonM);
	void ReactToHim(float Dt, const FVector& DragonM);
	void RingAlarm(const TCHAR* Why);
	void AddRegard(float Delta, const TCHAR* Why);
	void SetDoorBarred(FVillager& V, bool bBarred);
	double GroundM(double X, double Y) const;
	/** (FIX_WorldRealism) The ground's slope in degrees at (X, Y) metres, over +-1.5 m of the heightmap. */
	double SlopeDegAt(double X, double Y) const;
	/** (FIX_WorldRealism) Somewhere a person can stand within SearchM of NearM: dry, under ~22 degrees, and clear of
	 *  houses, walls and rocks (a sphere at chest height touches nothing but the landscape). Out = the spot on the ground. */
	bool FindStandSpot(const FVector& NearM, double SearchM, FVector& OutM, const TArray<FVector>* Avoid = nullptr) const;
	float HourNow() const;
	UStaticMeshComponent* MakeBoat();
	void TickDrive(float Dt, const FVector& CamM, const FVector& DragonM);

	TArray<FCastMember> CastMembers;
	TArray<FVillager> Villagers;
	UPROPERTY(Transient) TArray<TObjectPtr<ADragonPerson>> Pool;
	UPROPERTY(Transient) TObjectPtr<AActor> Props;     // holds the boats
	TArray<FVector> Nodes;                              // Varðvík's path nodes (metres)
	TArray<FName> NodeTags;
	TArray<TArray<int32>> Links;
	/** (FIX_WorldRealism) The path graph without its links up the cliffs (an end steeper than ~34 degrees), and each
	 *  node's island in it: villagers walk and dwell on it wherever it joins their door to their work. */
	TArray<TArray<int32>> WalkLinks;
	TArray<int32> WalkComp;
	float StagedHoldS = 0.f;                            // a staged, staring crowd does not bolt for this long (shots)
	TArray<int32> WorkNodes, Doors;
	FName Settlement;                                   // place_vardvik
	FVector BellM = FVector::ZeroVector;
	bool bVillageTried = false;
	bool bNoVillagers = false;
	uint8 LastLevel = 0;
	float AlarmS = 0.f, AlarmCooldownS = 0.f, BarkCooldownS = 0.f, RegardCooldownS = 0.f, CalmWatchedS = 0.f;
	TArray<double> BoltTimes;
	DragonCore::Drive::State Drive;
	DragonCore::Drive::Params DriveParams;
	bool bDriveOn = false;
	float DriveLogS = 0.f;
	UPROPERTY(Transient) TObjectPtr<class UInstancedStaticMeshComponent> DriveFish;
	int64 CalmRegardDay = -1;
	double Clock = 0.0;
	double LastTickMs = 0.0;
	float LogS = 0.f;
};
