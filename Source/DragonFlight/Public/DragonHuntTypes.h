#pragma once

#include "CoreMinimal.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonPerception.h"
#include "Core/DragonHuntDirector.h"

/**
 * The hunt's UE-side types (ROADMAP M2; Docs/Design/IMPL_M2.md §2-3). Plain structs, no reflection:
 * the hunt keeps its records in arrays it owns (SYS_Hunters §9: records are authoritative, actors
 * are pooled visuals), Data/World/Hunt.json is parsed by hand (DragonHuntData.cpp), and nothing
 * here is a UPROPERTY.
 *
 * Units: METRES on UE axes (X east, Y south, Z up) like ADragonPawn::GetPosM(); yaws are UE yaw in
 * RADIANS unless the name ends in Deg. Multiply by DragonUnits::M for centimetres.
 *
 * The enums are the Core's own (DragonHuntCore.h), so the unit-tested rules and the game share one
 * list. Never `using namespace DragonCore` in a UE file; use these aliases.
 */

using EHuntRole = DragonCore::Hunt::Role;
using EHuntState = DragonCore::Hunt::State;
using EHuntAct = DragonCore::Hunt::Act;
using EHuntGear = DragonCore::Hunt::Gear;
using ERestraintKind = DragonCore::Hunt::RestraintKind;
using ERestraintAttach = DragonCore::Hunt::Attach;
using EHuntStage = DragonCore::Hunt::Stage;
using EHornCall = DragonCore::Hunt::HornCall;
using EHuntNoise = DragonCore::Hunt::NoiseKind;
using EHuntVerb = DragonCore::Hunt::Verb;
using FHuntTuning = DragonCore::Hunt::Tuning;
using FHuntMind = DragonCore::Hunt::Brain::Mind;
using FDragonStealthSample = DragonCore::Hunt::Perception::StealthSample;
using FHuntEnvironment = DragonCore::Hunt::Perception::Environment;

/** Smart spots (SYS_Hunters §5.1: authored in Hunt.json instead of UE SmartObjects). */
enum class EHuntSpotKind : uint8
{
	Seat,       // by a fire: eat, chat; owls sit up here at night
	Work,       // mending nets, splicing rope (Act from the spot)
	Pile,       // pick something up (stoop)
	Bed,        // the lean-to: sleep
	Post,       // a watch post (Guard), facing YawDeg
	Fire,       // a campfire (gameplay light 20 m)
	Gate,       // the camp's edge toward the drag-road
	Slot,       // a net-thrower's ready place on the camp's edge (Pin fallback when the ring is blocked)
	Way,        // a walking waypoint (routes go spot -> way -> way -> spot along Links, round the fire and the rack)
	Count
};

/** Hunt.json spot. */
struct DRAGONFLIGHT_API FHuntSpot
{
	FName Id;
	EHuntSpotKind Kind = EHuntSpotKind::Seat;
	FVector PosM = FVector::ZeroVector;    // Z: snapped to HeightAt at load (Hunt.json gives x, y only unless "z")
	float YawRad = 0.f;
	EHuntAct Act = EHuntAct::Work;         // Work spots: what is done there
	FName Structure;                       // optional: the structure this spot belongs to
	int32 Taken = INDEX_NONE;              // runtime: person using it
};

/** Hunt.json person (the net-lag's roster). */
struct DRAGONFLIGHT_API FHuntPersonDef
{
	FName Id;                              // "lundr_leader"
	EHuntRole Role = EHuntRole::Crew;
	FName Bed;                             // spot id
	FName Post;                            // spot id (Watch, HornMan) or none
	bool bOwl = false;                     // up late by the fire (web: 18 %)
	bool bTorchAtNight = false;            // carries a hand torch (14 m light) after dark
	FName Kit;                             // DragonPersonKit id; NAME_None = by role
	uint32 Seed = 0;                       // per-person variation (phase, pace, stance)
};

enum class EHuntStructureKind : uint8
{
	NetRack,    // drying net rack: the throw-netters' stock; sparked: burns 20 s, empty until the next day
	Brazier,    // fire-basket on a tripod: gameplay light 60 m; downwash snuffs (1.2 s), tail-sweep tips, spark lights
	HornPost,   // the horn-man's post: a cow-horn hung on a carved stake
	LeanTo,     // turf-and-hide lean-to: beds (static prop, blocks LOS by its footprint)
	CageCart,   // the cage on a two-wheeled drag-cart (captivity, C12)
	Prop,       // anything else static (crates, a chopping block)
	Count
};

/** Hunt.json structure. */
struct DRAGONFLIGHT_API FHuntStructureDef
{
	FName Id;
	EHuntStructureKind Kind = EHuntStructureKind::Prop;
	FVector PosM = FVector::ZeroVector;    // Z snapped at load
	float YawRad = 0.f;
	FName Mesh;                            // kit mesh name under /Game/World/Hunt/ ("net_rack"); fallback primitive when missing
	float RadiusM = 2.f;                   // footprint (steering obstacle, blast reactor reach)
	bool bLitAtStart = false;              // braziers
	bool bChained = false;                 // M6a Lantern Season: a fire-basket on a chain (downwash cannot snuff it)
};

/** The cart's drag-road (C12): a polyline the cart follows; one ford where it can be tipped. */
struct DRAGONFLIGHT_API FHuntRoadDef
{
	FName Id;
	TArray<FVector> PointsM;               // Z snapped at load
	int32 FordIndex = INDEX_NONE;          // the vertex in the ford
	float FordRadiusM = 12.f;              // "at the ford" within this of that vertex (along the road)
	float WakeBeforeFordM = 130.f;         // he wakes in the cart this far (along the road) before the ford
	float SpeedMS = 1.3f;                  // hauling pace
	float FordDepthM = 0.9f;               // water depth at the ford (for the tip splash and the wade rule)
	/** Runtime: cumulative length at each vertex. */
	TArray<float> CumM;
	float LengthM = 0.f;
	FVector AtDistance(float S, FVector* OutDir = nullptr) const;
	float FordDistance() const { return CumM.IsValidIndex(FordIndex) ? CumM[FordIndex] : 0.f; }
};

/** One camp (M2: Lundr's measuring/net camp). */
struct DRAGONFLIGHT_API FHuntCampDef
{
	FName Id;                              // "camp_lundr"
	FName Island;                          // Places.csv id ("isle_lundr")
	FName Lag;                             // the lag's tab colour id ("raudlag")
	FVector CentreM = FVector::ZeroVector;
	float RadiusM = 45.f;                  // "in the camp"
	float ClearingInnerM = 38.f;           // ADragonScatter clearing: no trees inside ...
	float ClearingOuterM = 52.f;           // ... thinning back to the mask by here
	FName Road;                            // the drag-road its cart uses
	int32 NetsStock = 6;                   // throw-nets on the rack at the start of a day
	TArray<FHuntSpot> Spots;
	TArray<FHuntPersonDef> People;
	TArray<FHuntStructureDef> Structures;
	/** Walk links between spots (undirected), so routines route round the fires and the rack. */
	TArray<TPair<FName, FName>> Links;
	const FHuntSpot* FindSpot(FName SpotId) const;
};

/** Everything Hunt.json holds. */
struct DRAGONFLIGHT_API FHuntWorldDef
{
	int32 Version = 0;
	TArray<FHuntCampDef> Camps;
	TArray<FHuntRoadDef> Roads;
	/** "tuning": overrides (numbers by name) for live play-testing; empty = the Core's constants. */
	TMap<FName, float> Tuning;
	const FHuntCampDef* FindCamp(FName Id) const;
	const FHuntRoadDef* FindRoad(FName Id) const;
	float Tune(FName Key, float Default) const { const float* V = Tuning.Find(Key); return V ? *V : Default; }
};

/** What the encounter wants a member to do now. */
enum class EHuntDuty : uint8
{
	None,       // routine (calm camp)
	Ring,       // net-thrower: hold the assigned ring slot, throw when the scheduler allows
	Approach,   // throw-netter: close to 14 m under cover, cast when his head is turned or he is busy
	Hold,       // keep 20-40 m off, facing him, re-arm (the 360-degree ring in Bind)
	Horn,       // horn-man at his post: sound the call
	Watch,      // stay on the post, point at him
	Rearm,      // fetch a throw-net from the rack
	Haul,       // captivity: on the cart's drag-rope
	Escort,     // captivity: walk beside the cage
	Guard,      // captivity: at the cart by night
	Count
};

/** A person (the authoritative record). Owned by UDragonHuntSubsystem in a TArray. */
struct DRAGONFLIGHT_API FHuntPerson
{
	// identity
	FName Id;
	EHuntRole Role = EHuntRole::Crew;
	int32 Camp = INDEX_NONE;
	int32 DefIndex = INDEX_NONE;           // into the camp's People
	uint32 Seed = 0;
	float Phase = 0.f;                     // personal animation phase (web man.phase)

	// body
	FVector PosM = FVector::ZeroVector;    // feet, on the ground
	FVector VelM = FVector::ZeroVector;
	float YawRad = 0.f;                    // facing (body)
	float HeadYawRad = 0.f;                // where he looks (perception's FacingYaw)
	float Speed = 1.4f;                    // walk pace m/s (1.25-1.6 by seed)
	bool bMoving = false;
	bool bInside = false;                  // asleep in the lean-to (not drawn, does not see)
	bool bTorch = false;                   // carrying a lit hand torch
	int32 TorchLight = INDEX_NONE;         // UDragonLightSubsystem id of the carried torch
	float Sit = 0.f;                       // 0..1 (pose)
	bool bGroundSeat = true;

	// mind
	FHuntMind Mind;
	EHuntAct Act = EHuntAct::Walk;
	EHuntDuty Duty = EHuntDuty::None;
	FVector DutyTargetM = FVector::ZeroVector;
	float Vis = 0.f;                       // last perception vis (also the thrower's own accuracy input)
	float LosT = 0.f;                      // seconds to the next LOS re-cast
	float Trans = 0.f;                     // cached LOS transmission
	float BgLum = 0.f;                     // cached background luminance
	bool bBgSky = true;
	float OwnLight = 1.f;                  // ambient at his eye, re-read about once a second
	float OwnLightT = 0.f;
	float PerceiveT = 0.f;                 // seconds to the next perception tick (tier rate)

	// gear
	int32 HandNets = 0;                    // NetThrower: 2 carried
	int32 ThrowNets = 0;                   // ThrowNetter: 1 carried (+ rack stock)
	float WindUp = 0.f;                    // seconds into the 0.8 s fleyg wind-up (0 = not winding)
	float ThrowT = 0.f;                    // seconds since release (pose follow-through)
	float HornT = 0.f;                     // seconds left blowing
	EHornCall HornCallNow = EHornCall::Sighted;

	// routine
	int32 SpotTaken = INDEX_NONE;          // spot index held in his camp
	float StepT = 0.f, StepDur = 0.f;
	TArray<FVector> Path;                  // remaining waypoints (m)
	bool bPlanned = false;

	// presentation
	uint8 Tier = 3;                        // 0 = A (actor, full), 1 = B (actor, lean), 2 = C (no actor), 3 = D (record only)
	int32 Actor = INDEX_NONE;              // index into the pool, or none
	float KnockedYawRad = 0.f;             // which way he fell
	float Breath = 0.f;                    // breathing phase while down (visible breathing, STORY_BIBLE §2.1)

	bool IsDown() const { return DragonCore::Hunt::Brain::IsDown(Mind); }
	bool IsStanding() const { return DragonCore::Hunt::Brain::IsStanding(Mind) && !bInside; }
	FVector EyeM() const { return PosM + FVector(0.0, 0.0, Sit > 0.5f ? 1.0 : 1.65); }
	FVector ChestM() const { return PosM + FVector(0.0, 0.0, IsDown() ? 0.3 : 1.25); }
};

/** A restraint hit delivered to the dragon (projectile -> restraint component). */
struct DRAGONFLIGHT_API FHuntHit
{
	ERestraintKind Kind = ERestraintKind::HandNet;
	ERestraintAttach Attach = ERestraintAttach::WingL;
	FVector AtM = FVector::ZeroVector;
	FVector FromDirM = FVector::ZeroVector;
	float BindMul = 1.f;
	int32 NetId = INDEX_NONE;              // the projectile that hit (its visuals drape)
	int32 Thrower = INDEX_NONE;
};

/**
 * The dragon's hit volume, geometric (C25): a chest-to-hip capsule + two wing capsules (SYS_Hunters §9.2).
 * (Playtest round 2: the body was a 3.6 m sphere round the chest, bigger than his whole trunk, so nets
 * never missed. The capsule is his trunk: radius 1.4 m from the chest back to the hip.)
 */
struct DRAGONFLIGHT_API FHuntDragonGeometry
{
	bool bValid = false;
	FVector BodyM = FVector::ZeroVector;   // chest (the capsule's front end; throws aim here)
	FVector HipM = FVector::ZeroVector;    // hip (the capsule's back end)
	float BodyR = 1.4f;
	FVector WingRootM[2];                  // 0 = left, 1 = right
	FVector WingTipM[2];
	float WingR = 1.5f;
	FVector VelM = FVector::ZeroVector;
	bool bGrounded = false;
	float AglM = 0.f;
};

/** One projectile aimed at him, for the HUD (incoming chevrons) and the scheduler cap. */
struct DRAGONFLIGHT_API FHuntThreat
{
	int32 Id = INDEX_NONE;
	EHuntGear Gear = EHuntGear::HandNet;
	FVector PosM = FVector::ZeroVector;
	FVector VelM = FVector::ZeroVector;
	float Tti = 99.f;                      // seconds to impact (predicted), <= 2.5 shows a chevron
	bool bWindingUp = false;               // not thrown yet: the thrower's 0.8 s swing (HUD: alert eye + line)
	FVector FromM = FVector::ZeroVector;
};

/** One awareness mark (SYS_UI §6.1), for people within 480 m. */
struct DRAGONFLIGHT_API FHuntMarkInfo
{
	int32 Person = INDEX_NONE;
	FVector HeadM = FVector::ZeroVector;   // mark at head + 0.6 m
	EHuntState State = EHuntState::Calm;
	float Aware = 0.f;
	bool bDown = false;
	bool bWindingUp = false;
	bool bLos = true;                      // has LOS to the dragon (marks behind terrain draw at 35 %)
	float DistanceM = 0.f;
};

/** A restraint as the HUD draws it (the little silhouette, SYS_Hunters §11). */
struct DRAGONFLIGHT_API FHuntRestraintView
{
	int32 Id = 0;
	ERestraintKind Kind = ERestraintKind::HandNet;
	ERestraintAttach Attach = ERestraintAttach::WingL;
	float Integrity = 1.f;
	float BiteProgress01 = 0.f;
};

/** The dragon's events the hunt listens for (pawn -> subsystem). */
enum class EHuntDragonEvent : uint8
{
	Landed,             // feet down (habit map later; noise if hard)
	TakeOffAttempt,     // pressed take-off on the ground (priority throws; refused when bound)
	TookOff,
	Splash,             // into water (noise 150 m)
	SparkFired,         // left the mouth (noise 1,500 m)
	Collapsed,          // C5 collapse (lies down)
	Count
};

/** -HuntTelemetry line fields (2 Hz). */
struct DRAGONFLIGHT_API FHuntTelemetry
{
	EHuntStage Stage = EHuntStage::None;
	float Bind = 0.f;
	float Weariness = 0.f;
	float Strain = 0.f;
	int32 Projectiles = 0;
	int32 TierA = 0, TierB = 0, TierC = 0;
	int32 Alert = 0, Down = 0;
	double GameThreadMs = 0.0;             // this frame's hunt cost (subsystem tick + projectiles + people)
	double GameThreadMsAvg = 0.0;          // over the last 2 s
	int32 Ensures = 0;                     // safety ensures fired since start (must stay 0)
};
