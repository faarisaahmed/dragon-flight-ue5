#pragma once

#include "CoreMinimal.h"
#include "UObject/GCObject.h"

class UAnimSequence;
class USkeletalMesh;
class USkeleton;
class UStaticMesh;
struct FReferenceSkeleton;

/**
 * THE SKELETAL PEOPLE'S DATA (IMPL_People2 §3). One table, Content/WorldData/People/people_runtime.json
 * (Tools/People/make_people_runtime.py; dev runs fall back to Data/People/), plus the assets the builder's
 * -PeopleOnly step imports (/Game/People/<body>/<body>, /Game/People/Anims/A_<clip>, one USkeleton).
 *
 * Tracks, sockets and rest heads in the json are in Blender armature space (metres, the figure facing
 * -Y). The axis map to the skeleton's component space is SOLVED from the imported skeleton's reference
 * pose and the Blender rest heads (SolveAxes) rather than assumed, and logged once; a mismatch is one
 * error line, not props in the wrong hand.
 *
 * Game thread loads it (Get().Load(), from UDragonHuntSubsystem::PreloadKitMeshes); after that it is
 * read-only, so the animation worker threads read clip data and sequence pointers without locks.
 */

/** A foot's planted spans and a clip's plants (seconds). */
struct DRAGONFLIGHT_API FPeopleSpan { float A = 0.f, B = 0.f; };

enum class EPeopleRoot : uint8 { None, Linear, Baked };

enum class EPeoplePropPlace : uint8 { Socket, Track };

/** A prop a clip is authored round (anims.json clips[*].props). */
struct DRAGONFLIGHT_API FPeopleClipProp
{
	FName Id;                       // fleyg_pole, hand_net, throw_net, horn, stick, creel, rope
	int32 Hand = 1;                 // 0 = left, 1 = right
	FName Place;                    // chest, socket, whirl, between, rope, planted, hang, horn, cane
	EPeoplePropPlace Mode = EPeoplePropPlace::Socket;
	bool bHasRel = false;
	FTransform RelToSocket;         // UE component units (cm), prop frame relative to the hand socket
	float GripOtherM = -1.f;        // the other hand's grip along the prop's +X (m); < 0 = one-handed
	TArray<float> IkWeight;         // per frame (or one value) for the other hand's grip IK
	TArray<FTransform> Track;       // per frame, root space, UE cm (converted at load)
	TArray<FVector> CordFrom;       // per frame, root space, UE cm (the whirl's cord start)
	TArray<FPeopleSpan> Attached;   // seconds the prop is in hand
	float ReleaseS = -1.f;
	float WeightAt(float T, float Fps) const;
	bool AttachedAt(float T) const;
};

struct DRAGONFLIGHT_API FPeopleClip
{
	FName Name;
	FString Asset;                  // A_walk
	bool bLoop = false;
	int32 Frames = 0;
	float Fps = 30.f;
	float Seconds = 0.f;
	float SpeedMps = 0.f;           // linear loops: the root's speed (reference body)
	EPeopleRoot Root = EPeopleRoot::None;
	FVector2D TravelM = FVector2D::ZeroVector;   // baked: the root's end offset (Blender axes)
	float YawDeg = 0.f;                          // baked: the root's end turn (+ = the figure's left)
	FTransform EndRootDeltaCS;      // baked: the root's end delta in component space (solved axes)
	TArray<FPeopleSpan> Contacts[2];// 0 = left, 1 = right
	TArray<float> CycleT;           // locomotion: alternating plant times from the first left (wrapping, may pass Seconds)
	TArray<float> StepSpeed;        // per cycle plant: measured ground speed (reference body)
	FName Actor;                    // capture actor (cmu_16, accad_Male2): blends only within one
	struct FEvent { FName Name; float T = 0.f; float YawDeg = 0.f; };
	TArray<FEvent> Events;          // WindUp, Release, Impact, PointHold
	TArray<FPeopleClipProp> Props;
	struct FAim { float T = 0.f; float YawDeg = 0.f; float PitchDeg = 0.f; };
	TArray<FAim> AimGrid;           // point_aim: the grid of aim poses (frames)
	float EventT(FName Event, float Default = -1.f) const;
	const FPeopleClipProp* PropFor(int32 Hand) const;
	bool IsCycle() const { return CycleT.Num() >= 2; }
};

/** A body (one of the nine: cast_built.json). */
struct DRAGONFLIGHT_API FPeopleBody
{
	FName Id;
	FString MeshPath;
	float HeightM = 1.78f;
	bool bFemale = false;
	FName Faction;
	float RootMotionScale = 1.f;
	TMap<FName, float> ClipSpeed;   // measured ground speed of a locomotion clip on this body
	TMap<FName, FName> RoleSet;     // idle / walk / alert -> clip
	struct FCarry { int32 Hand = 1; FName Prop; };
	TArray<FCarry> Props;
	TArray<FName> Materials;
};

/** How a HuntKit prop mesh becomes the anim's prop frame (people_runtime.json prop_meshes). */
struct DRAGONFLIGHT_API FPeoplePropMesh
{
	FName Id;
	FName Mesh;                     // /Game/World/Hunt/<Mesh> (FDragonPersonKits::LoadKitMesh); None = none / primitive
	bool bCylinder = false;         // no kit mesh: an engine cylinder LenM x RadiusM
	float LenM = 1.f, RadiusM = 0.016f;
	FTransform MeshToProp;          // UE units: the kit mesh's frame into the prop frame (turn, scale, offset)
};

struct DRAGONFLIGHT_API FPeopleGait
{
	FName Name;
	TArray<FName> Points;
	float UpMps = 0.f;              // switch to the next gait above this (reference walk); 0 = top gait
};

/** The knock-down sequence's segments (anims.json sequences.knocked_down). */
struct DRAGONFLIGHT_API FPeopleKnockSeg { FName Clip; float Lo = 0.f, Hi = 0.f; bool bHold = false; };

class DRAGONFLIGHT_API FDragonPeopleLibrary final : public FGCObject
{
public:
	static FDragonPeopleLibrary& Get();

	/** Loads the json and every asset (blocking: call at world start). False when anything essential is
	 *  missing; the people then stay on FDragonRigidBody. Idempotent. */
	bool Load();
	bool IsReady() const { return bReady; }

	// --- data ----------------------------------------------------------------------------------------
	const FPeopleClip* Clip(FName Name) const { const int32* I = ClipIndex.Find(Name); return I ? &Clips[*I] : nullptr; }
	int32 ClipIdx(FName Name) const { const int32* I = ClipIndex.Find(Name); return I ? *I : INDEX_NONE; }
	const FPeopleClip& ClipAt(int32 I) const { return Clips[I]; }
	int32 NumClips() const { return Clips.Num(); }
	UAnimSequence* Sequence(int32 I) const { return Sequences.IsValidIndex(I) ? Sequences[I] : nullptr; }
	const FPeopleBody* Body(FName Id) const { return Bodies.Find(Id); }
	USkeletalMesh* BodyMesh(FName Id) const;
	/** The body for a hunt role (FDragonPersonKit::Id: lagleader, netthrower ... crew), picked by seed. */
	FName BodyForRole(FName Role, uint32 Seed) const;
	const TArray<FName>* StateClips(FName State) const { return StateMap.Find(State); }
	const TArray<FPeopleGait>& Gaits(bool bFemale) const { return bFemale ? GaitsF : GaitsM; }
	const FPeoplePropMesh* PropMesh(FName Id) const { return PropMeshes.Find(Id); }
	const FPeopleClipProp* PropDefault(FName Id) const;
	const TArray<FPeopleKnockSeg>& KnockSegments() const { return KnockSegs; }
	TArrayView<const FName> Fidgets(bool bFemale) const { return bFemale ? FidgetsF : FidgetsM; }
	const TMap<FName, TArray<FName>>& Variants() const { return VariantMap; }
	float RateMin = 0.8f, RateMax = 1.25f, WarpMin = 0.45f, WarpMax = 1.2f, GaitDownK = 0.85f;

	// --- axes (Blender armature -> skeleton component space) ------------------------------------------
	USkeleton* GetSkeleton() const { return Skeleton; }
	/** UE component-space direction / position of a Blender armature vector (m -> cm for positions). */
	FVector AxisDir(const FVector& B) const;
	FVector AxisPos(const FVector& Bm) const { return AxisDir(Bm) * 100.0; }
	FQuat AxisRot(const FQuat& Bq) const;
	/** The character's forward, left and up in component space (Blender -Y, +X, +Z). */
	FVector FwdCS() const { return AxisDir(FVector(0, -1, 0)); }
	FVector LeftCS() const { return AxisDir(FVector(1, 0, 0)); }
	FVector UpCS() const { return AxisDir(FVector(0, 0, 1)); }
	/** The hand_<s>_prop socket relative to the hand bone (component units), from the reference pose. */
	const FTransform& SocketRel(int32 Hand) const { return SocketRelToHand[Hand & 1]; }
	FName HandBone(int32 Hand) const { return Hand == 0 ? FName(TEXT("hand_l")) : FName(TEXT("hand_r")); }

	virtual void AddReferencedObjects(FReferenceCollector& Collector) override;
	virtual FString GetReferencerName() const override { return TEXT("FDragonPeopleLibrary"); }

	/** The json alone (no assets, no axis solve): automation tests and tools. Axes default to (x, -y, z). */
	bool LoadDataOnly(const FString& JsonPath);

private:
	bool ParseJson(const FString& Text);
	bool LoadAssets();
	/** Least squares Blender rest heads -> the skeleton's reference component space, snapped to an axis
	 *  permutation; logs the matrix and the residual. */
	bool SolveAxes(const FReferenceSkeleton& Ref);
	void ConvertTracks();
	/** A Blender 4x4 frame (rows, column-vector convention, metres) in component space: (A R A^T, A t). */
	FTransform BlenderXf(const FMatrix& M) const;

	bool bTried = false;
	bool bReady = false;
	TArray<FPeopleClip> Clips;
	TMap<FName, int32> ClipIndex;
	TMap<FName, FPeopleBody> Bodies;
	TMap<FName, TArray<FName>> Roles;
	TMap<FName, TArray<FName>> StateMap;
	TMap<FName, TArray<FName>> VariantMap;
	TArray<FPeopleGait> GaitsM, GaitsF;
	TMap<FName, FPeoplePropMesh> PropMeshes;
	TMap<FName, FName> PropDefaultClip;
	TArray<FPeopleKnockSeg> KnockSegs;
	TArray<FName> FidgetsM, FidgetsF;
	TMap<FName, FVector> RestHeadsM;            // Blender armature, metres
	struct FSocketDef { FName Bone; FMatrix RestArmature; };
	FSocketDef Sockets[2];
	FTransform SocketRelToHand[2];
	// raw Blender data kept until the axes are solved
	struct FRawProp { TArray<FVector> Pos; TArray<FQuat> Rot; TArray<FVector> Cord; FMatrix Rel; bool bRel = false; FString KitLong, KitSide; };
	TArray<TArray<FRawProp>> RawProps;          // [clip][prop]
	TMap<FName, FRawProp> RawPropMeshes;        // kit axes + offset per prop mesh
	double Axis[3][3] = { { 1, 0, 0 }, { 0, -1, 0 }, { 0, 0, 1 } };   // column-vector convention: ue = Axis * blender

	TArray<TObjectPtr<UAnimSequence>> Sequences;
	TMap<FName, TObjectPtr<USkeletalMesh>> Meshes;
	TObjectPtr<USkeleton> Skeleton = nullptr;
};

/**
 * The locomotion and sequencing rules: pure functions on the library's data, a line-for-line twin of
 * Tools/People/people_logic.py (run and measured on the real clips by Tools/People/ue_runtime_sim.py).
 * Units: m, s, m/s. A step phase S counts plants: even = left, odd = right.
 */
namespace DragonPeopleLogic
{
	DRAGONFLIGHT_API float PhaseToTime(const FPeopleClip& C, double S);
	DRAGONFLIGHT_API double TimeToPhase(const FPeopleClip& C, float T);
	DRAGONFLIGHT_API float Contact(const FPeopleClip& C, int32 Side, float T);
	/** The gait's clips for this body (role walk variants by capture actor). */
	DRAGONFLIGHT_API void GaitPoints(const FPeopleBody& B, int32 Gait, TArray<FName, TInlineAllocator<4>>& Out);
	DRAGONFLIGHT_API float ClipSpeed(const FPeopleBody& B, FName Clip);
	DRAGONFLIGHT_API int32 PickGait(const FPeopleBody& B, float V, int32 Gait);

	struct FLocoBlend
	{
		FName Clip[2];
		float Weight[2] = { 1.f, 0.f };
		int32 Num = 0;
		float Rate = 1.f;
		float Warp = 1.f;
		/** The clip that leads the sync group (the heaviest). */
		FName Leader() const { return Num > 1 && Weight[1] > Weight[0] ? Clip[1] : Clip[0]; }
	};
	/** Stride matching: weights, play rate, stride warp for speed V within a gait (or one fixed clip). */
	DRAGONFLIGHT_API FLocoBlend BlendForSpeed(const FPeopleBody& B, TConstArrayView<FName> Points, float V);
	/** UE sync-group rule: the leader plays at its own timing; the phase is read back from its plants. */
	DRAGONFLIGHT_API double AdvancePhase(const FLocoBlend& L, double S, float Dt);

	struct FKnockStep { FName Clip; float Start = 0.f, End = 0.f, ClipT0 = 0.f, Rate = 1.f; };
	/** The knock-down on the knock clock, ending exactly when the gameplay get-up ends. */
	DRAGONFLIGHT_API void KnockSchedule(float KnockTotalS, float GetUpS, uint32 Seed, bool bSprawl, TArray<FKnockStep, TInlineAllocator<8>>& Out);

	/** xorshift32 (people_logic._Rng). */
	struct FRng
	{
		uint32 S;
		explicit FRng(uint32 Seed) : S((Seed ^ 0x9E3779B9u) ? (Seed ^ 0x9E3779B9u) : 1u) {}
		float U() { S ^= S << 13; S ^= S >> 17; S ^= S << 5; return (float)(S & 0xFFFFFF) / (float)0x1000000; }
		float Range(float A, float B) { return A + (B - A) * U(); }
	};
}
