#pragma once

// M6b's private state for UDragonHuntSubsystem (IMPL_M6 §11-§17): the sites (Ketill, the Hagey lure), the gyrfalcons,
// the beacon relay, the boats, the set gear (frames, drop-nets, curtains, the lure-ring, hides, decoys) and the
// word-boats. One struct held by a TSharedPtr on the subsystem (no UPROPERTYs: every actor here is spawned into the
// level, which owns it; we keep weak pointers), shared by DragonHuntSites.cpp, DragonFalcon.cpp, DragonHuntBeacons.cpp,
// DragonHuntShip.cpp, DragonHuntTrap.cpp and DragonWordBoats.cpp.

#include "CoreMinimal.h"
#include "Core/DragonFalconCore.h"
#include "Core/DragonBeaconCore.h"
#include "Core/DragonShipCore.h"
#include "Core/DragonTrapCore.h"

class ADragonFalcon;
class ADragonHuntShip;
class ADragonHuntNetSheets;
class ADragonHuntStructure;
class AActor;
class UStaticMeshComponent;
class ULocalFogVolumeComponent;

/** A smoke plume (the tar-boilers): falcons cannot see through it, nor can the watch. */
struct FHuntSmokeVolume
{
	FVector CentreM = FVector::ZeroVector;   // its foot
	float RadiusM = 20.f;
	float TopM = 40.f;                        // above the foot
	float Density = 1.f;
	float PuffT = 0.f;
};

struct FHuntFalconRec
{
	FName Id;                                  // "fonn", "patrol_0", "block_3"
	FString Display;                           // "Fǫnn"
	DragonCore::Hunt::Falcon::Mind Mind;
	TWeakObjectPtr<ADragonFalcon> Actor;
	FVector HomeM = FVector::ZeroVector;
	bool bStory = false;
	bool bPatrol = false;
	bool bWasMarking = false;
	bool bLaunch = false;                      // cast off on the next step
	double BellNextS = 0.0;
	double MarkNoiseS = 0.0;
	double OutS = 0.0;                         // seconds since cast off
};

struct FHuntShipRec
{
	FName Id;
	FName Role;                                // chase | supply | word | patrol | moored
	DragonCore::Hunt::Ship::Boat Boat;
	TWeakObjectPtr<ADragonHuntShip> Actor;
	FVector HomeM = FVector::ZeroVector;
	// the supply knarr: a route sailed on the game clock (it departs at DepartH and makes harbour at ArriveH)
	TArray<FVector> Path;
	TArray<double> PathCum;
	double DepartH = 0.0, ArriveH = 0.0;
	FName Doctrine;
	FName ToCamp;
	// the harpoon færing
	double HarpoonCdS = 0.0;
	// a word-boat
	FName FromPlace;
	bool bFalseWord = false;
	FVector WordAt = FVector::ZeroVector;
	FName WordIsland;
	double ReplanS = 0.0;
	bool bDone = false;
};

struct FHuntFrameRec
{
	FName Id;
	DragonCore::Hunt::Trap::Frame F;
	TWeakObjectPtr<ADragonHuntStructure> Actor;
	FName Site;
	float CrankSfxT = 0.f;
};

struct FHuntDropNetRec
{
	FName Id;
	DragonCore::Hunt::Trap::DropNet N;
	TWeakObjectPtr<AActor> SparA, SparB;
	float DropT = -1.f;                        // falling: seconds since it dropped
	FVector DropAt = FVector::ZeroVector;
};

struct FHuntCurtainRec
{
	FName Id;
	DragonCore::Hunt::Trap::Curtain C;
	TWeakObjectPtr<AActor> PostA, PostB;
};

struct FHuntM6b
{
	// --- sites (Data/Sites/ketill.json, hagey_lure.json) -------------------------------------------------
	bool bSitesSpawned = false;
	FVector KetillC = FVector::ZeroVector;     // the pit's floor centre
	float KetillR = 600.f;
	TArray<FVector> SpiralRoad;
	TArray<TWeakObjectPtr<ADragonHuntStructure>> KetillBraziers;
	TArray<FHuntSmokeVolume> Smoke;
	TWeakObjectPtr<AActor> SiteHolder;         // the props the sites need (Bersi, the perched birds, the pup, fog)
	TWeakObjectPtr<ULocalFogVolumeComponent> PitFog;
	FVector FogC = FVector::ZeroVector;
	float FogR = 650.f, FogTopM = 180.f;
	bool bKetillNight = false;                 // the story's night (Ch IV): the braziers lit, the pit's fog thick
	int32 KetillSnuffed = 0;
	FVector GreatMewM = FVector::ZeroVector, MewsM = FVector::ZeroVector, BearPenM = FVector::ZeroVector, HallDoorM = FVector::ZeroVector;
	FVector RimNneM = FVector::ZeroVector, YlvaM = FVector::ZeroVector, RagnfridrM = FVector::ZeroVector;
	TWeakObjectPtr<UStaticMeshComponent> Bersi;
	FVector BersiM = FVector::ZeroVector;
	float BersiYaw = 0.f, BersiT = 0.f;
	TArray<FVector> BlockFalconsM;
	// Hagey
	DragonCore::Hunt::Trap::Ring Ring;
	FVector RingStakeM = FVector::ZeroVector;
	TWeakObjectPtr<UStaticMeshComponent> Pup;
	FVector PupM = FVector::ZeroVector;
	float PupYaw = 0.f, PupT = 0.f, PupCryT = 0.f;
	TArray<FHuntFrameRec> Frames;
	TArray<FVector> BoatCrescent;              // the herring boats idling in a crescent
	FVector BayM = FVector::ZeroVector;
	FVector SkerriesM = FVector::ZeroVector;
	FVector CroftM = FVector::ZeroVector;
	bool bLureArmed = false;
	bool bLureSprung = false;
	float LureT = 0.f;

	// --- set gear ------------------------------------------------------------------------------------------
	TArray<FHuntDropNetRec> DropNets;
	TArray<FHuntCurtainRec> Curtains;
	TArray<DragonCore::Hunt::Trap::Hide> Hides;
	TArray<TWeakObjectPtr<AActor>> HideActors, DecoyActors;
	TArray<FVector> DecoysM;
	bool bDropNetsOn = false;
	bool bCurtainsUp = false, bHidesUp = false, bBracketing = false, bLureRingsUp = false;
	TWeakObjectPtr<ADragonHuntNetSheets> Sheets;
	FVector PrevDragonM = FVector::ZeroVector;
	bool bHavePrev = false;
	float PrevBind = 0.f;                      // bind.taken / bind.shed edges
	double HidesDriedH = -1.0;                 // the hides' last drying (game hours)
	// what the frames and curtains did (telemetry and the scenarios)
	int32 FrameShots = 0, PartnerShots = 0, DropNetsFell = 0, CurtainHits = 0;
	FVector LastShotFromM = FVector::ZeroVector, LastPartnerFromM = FVector::ZeroVector;

	// --- falcons -------------------------------------------------------------------------------------------
	TArray<FHuntFalconRec> Falcons;
	double FalconLastLostS = -1e9;
	double NextPatrolS = -1.0;                 // Reach 2: the next falcon patrol may go up (play seconds; < 0: not yet set)
	int32 PatrolsLaunched = 0;

	// --- the beacon relay ----------------------------------------------------------------------------------
	DragonCore::Hunt::Beacon::Relay Relay;
	bool bRelayLoaded = false;
	bool bRelayStory = false;
	int32 RelayLitCount = 0;

	// --- boats ---------------------------------------------------------------------------------------------
	TArray<FHuntShipRec> Ships;
	DragonCore::Hunt::Ship::Tether Tether;
	int32 TetherRestraint = 0;
	TWeakObjectPtr<AActor> TetherLine;
	bool bChaseOut = false;
	double ChaseStartS = 0.0;
	double ChaseLostSinceS = -1.0;            // every chasing boat has lost him since (the 8 s before they turn for home)
	int32 ShipSerial = 0;
	int32 HarpoonStrikes = 0;
	FString LastTetherEnd;

	// --- word-boats and false sign --------------------------------------------------------------------------
	double NextWordH = -1.0;
	int32 WordBoatsSent = 0, FalseSticks = 0, TrueWords = 0;
	double PrevMarkKey = -1.0;                 // his newest drag-mark (decoy wing-marks)
	double NextTrackReadS = 0.0;               // Gauti reads a track at most every 20 s
	int32 TracksRead = 0, TrackSticks = 0;

	// --- footprints (his tracks on snow, sand, moor, grass: what a tracker reads) ----------------------------
	struct FPrint { FVector PosM = FVector::ZeroVector; float YawDeg = 0.f; double LaidH = 0.0; double LifeH = 1.0; bool bOn = false; };
	TArray<FPrint> Prints;                     // a ring of 24
	int32 PrintNext = 0;
	uint32 PrintSeq = 0;
	bool bPrintLeft = false;
	float PrintT = 0.f;
	TArray<TWeakObjectPtr<class UDecalComponent>> PrintDecals;   // 4 a print: the pad and three toes
	TArray<TWeakObjectPtr<class UMaterialInstanceDynamic>> PrintMIDs;

	// --- misc ----------------------------------------------------------------------------------------------
	FVector LastBlastM = FVector::ZeroVector;
	double LastBlastS = -1e9;
	bool bBlastThisFrame = false;
	float SiteT = 0.f;
	bool bBenchKettle = false;
	int32 ExtraStructures = 0;                 // structures M6b spawned outside the camps' defs (frames, the stake, the cairns, hides, decoys)
};
