#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonHuntTypes.h"
#include "DragonPersonAnim.h"
#include "DragonPerson.generated.h"

class UStaticMesh;
class UStaticMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class USkeletalMeshComponent;

/** What a body is dressed in: one mesh per slot (STORY_BIBLE §6.3 gear; SYS_Hunters C3). */
enum class EPersonSlot : uint8
{
	Torso,      // walrus-hide jerkin over quilted wadmal (mail shirt: lag-leader)
	Head,       // the face/head form (hidden under the cap's mail curtain from most angles)
	Headgear,   // soot-blackened iron cap with a mail curtain, or the sealskin hood with the falcon-hood crest
	Mask,       // the felt smoke-mask with its horn spout (smoke-men; the silhouette at 200 m) - optional
	ArmL, ArmR, // rope-guard sleeves wound with cord
	LegL, LegR, // breeks and sealskin boots
	Back,       // sealskin drogue floats slung on the back (net crews)
	PropR,      // the right hand: fleyg-net on its forked pole, the folded throw-net, a torch
	PropL,      // the left hand: the cow-horn, a measuring cord, a lantern
	Tab,        // the lag's wool tab on the hood patch (Rauðlag red, Grálag grey)
	Role,       // the one dyed role element (C3): netters ochre, horn-men woad, Hands undyed fleece
	ForearmL, ForearmR,   // the rope-guard forearm and the leather mitt, on the elbow (playtest round 2: rigid
	                      // one-piece arms read as zombie arms; a hand to the head needs an elbow)
	Count
};

enum class EPersonJoint : uint8
{
	Root, Pelvis, Chest, Head, ShoulderL, ShoulderR, HipL, HipR, ElbowL, ElbowR, HandL, HandR,
	Count
};

/**
 * A body's dressing. Kits are code-defined by role (FDragonPersonKits::ForRole) in M2 and become data in
 * M7. Mesh paths are /Game/World/Hunt/<name>/<name> (the HuntKit glb imports, IMPL_M2 §9); when a mesh is
 * missing the rigid body uses an engine primitive (/Engine/BasicShapes/Cube, Cylinder, Sphere) scaled to
 * the same silhouette, so the people work before the Blender kit is imported.
 */
struct DRAGONFLIGHT_API FDragonPersonKit
{
	FName Id;
	FName Meshes[(int32)EPersonSlot::Count];    // NAME_None = slot empty
	FLinearColor RoleColour = FLinearColor(0.55f, 0.42f, 0.18f);   // ochre netters
	FLinearColor TabColour = FLinearColor(0.55f, 0.08f, 0.06f);    // Rauðlag red
	float Height = 1.78f;
	float Bulk = 1.f;
	/** IMPL_People2: the skeletal body (Data/People cast id); None = by role and seed (FDragonPeopleLibrary::BodyForRole). */
	FName Body;
	uint32 Seed = 0;
};

struct DRAGONFLIGHT_API FDragonPersonKits
{
	/** The M2 kit for a role, with the lag's tab colour (Hunt.json camp "lag"). */
	static FDragonPersonKit ForRole(EHuntRole Role, FName Lag, uint32 Seed);
	/** "raudlag" -> red, "gralag" -> grey ... */
	static FLinearColor LagColour(FName Lag);
	/** Loads /Game/World/Hunt/<Name>/<Name> (cached); null when not imported. */
	static UStaticMesh* LoadKitMesh(FName Name);
};

class ADragonPerson;

/**
 * THE KIT-SLOT INTERFACE (ROADMAP M2 -> M7): how a person's body is built and posed. M2 ships the rigid
 * silhouette body (FDragonRigidBody: a static mesh per slot on a joint scene component, posed from
 * FDragonPersonPose). M7 adds a skeletal body (MetaHuman or Fab mesh + GASP motion matching fed the record's
 * velocity, ROADMAP C24) behind the SAME interface; nothing else in the hunt changes.
 */
class DRAGONFLIGHT_API IDragonPersonBody
{
public:
	virtual ~IDragonPersonBody() = default;
	/** Creates its components on Owner (registered, attached to Owner's root). Called once per kit change. */
	virtual void Build(ADragonPerson& Owner, const FDragonPersonKit& Kit) = 0;
	virtual void ApplyPose(const FDragonPersonPose& Pose, const FPersonAnimInput& In) = 0;
	/** Tier A: shadows on, every slot; tier B: no shadows, no Tab/Mask/Role slots. */
	virtual void SetTier(int32 Tier) = 0;
	virtual void SetVisible(bool bVisible) = 0;
	/** A joint's world position (m): the hand for a thrown net's release, the head for the mark. */
	virtual bool GetJointM(EPersonJoint Joint, FVector& OutM) const = 0;
	/** Swap the hand prop (a thrown net leaves the hand; a torch lights). */
	virtual void SetProp(EPersonSlot Slot, FName Mesh) = 0;
};

/** M2's rigid silhouette body. */
class DRAGONFLIGHT_API FDragonRigidBody final : public IDragonPersonBody
{
public:
	virtual void Build(ADragonPerson& Owner, const FDragonPersonKit& Kit) override;
	virtual void ApplyPose(const FDragonPersonPose& Pose, const FPersonAnimInput& In) override;
	virtual void SetTier(int32 Tier) override;
	virtual void SetVisible(bool bVisible) override;
	virtual bool GetJointM(EPersonJoint Joint, FVector& OutM) const override;
	virtual void SetProp(EPersonSlot Slot, FName Mesh) override;

private:
	/** Puts Mesh (or its primitive stand-in) on a slot: component, joint, base transform, material. */
	void PlaceSlot(int32 Slot, FName Mesh);
	/** A slot's combined visibility: filled, the hand prop out, the tier's slots. */
	void RefreshSlot(int32 Slot);

	TWeakObjectPtr<ADragonPerson> Owner;
	FDragonPersonKit Kit;
	/** Each part's built relative transform (cm); the pose multiplies it (breathing, an upright prop). */
	FTransform Base[(int32)EPersonSlot::Count];
	/** Hand props that keep their own up against the arm's swing (the fleyg pole 0.85, a torch 1). */
	float PropUpright[(int32)EPersonSlot::Count] = {};
	bool bFilled[(int32)EPersonSlot::Count] = {};
	bool bPropOut = true;
	int32 Tier = 0;
	/** The pose last written to the joints: a joint is only touched when its values changed. */
	FDragonPersonPose Applied;
	bool bApplied = false;
};

/**
 * A pooled visual person (SYS_Hunters §9.1 tiers A/B; ROADMAP C24: not ACharacter, no CMC, no navmesh).
 * The subsystem spawns a pool of 24 hidden at start (at most 2 binds per frame) and binds one to a record
 * when that record enters tier A or B; the actor then mirrors the record every frame (UpdateFromRecord).
 *
 * Its meshes have NO collision (C9: people never block the spark's trace; LOS for people is the
 * heightfield + forest, SYS_Hunters §3.3) and never simulate physics (no ragdoll: STORY_BIBLE §2.1).
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonPerson : public AActor
{
	GENERATED_BODY()

public:
	ADragonPerson();

	void BindRecord(int32 PersonIndex, const FDragonPersonKit& Kit);
	void Unbind();
	bool IsBound() const { return Person != INDEX_NONE; }
	int32 GetPersonIndex() const { return Person; }

	/** Mirror the record: transform (feet on the ground, yaw), pose, props (torch lit, net in hand), tier. */
	void UpdateFromRecord(const FHuntPerson& Rec, float Dt, double Time, const FVector& DragonM);
	void SetTier(int32 Tier);
	bool GetJointM(EPersonJoint Joint, FVector& OutM) const;
	const FDragonPersonPose& GetPose() const { return Pose; }

	UPROPERTY(VisibleAnywhere, Category = "Person") TObjectPtr<USceneComponent> RootScene;
	/** Joint pivots (EPersonJoint order); the rigid body's parts hang off them. */
	UPROPERTY(Transient) TArray<TObjectPtr<USceneComponent>> Joints;
	/** Slot meshes (EPersonSlot order; null = empty). */
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Parts;
	/** One dynamic material per tint (role colour, tab colour) shared by the parts that use it. */
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> Tints;
	/** IMPL_People2: the skeletal body's mesh and its hand props / cord (FDragonSkeletalBody makes them). */
	UPROPERTY(Transient) TObjectPtr<USkeletalMeshComponent> BodyMesh;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> BodyProps;

private:
	int32 Person = INDEX_NONE;
	FName KitId;
	int32 CurrentTier = -1;
	FDragonPersonAnimState Anim;
	FDragonPersonPose Pose;
	FPersonAnimInput LastInput;
	/** M2's rigid body (always there: the fallback) and the skeletal one (IMPL_People2), Body the one in use. */
	TUniquePtr<IDragonPersonBody> Rigid;
	TUniquePtr<IDragonPersonBody> Skeletal;
	FName SkeletalId;
	IDragonPersonBody* Body = nullptr;
	/** Shows one body's components and hides the other's. */
	void UseBody(bool bSkeletal);

	FDragonPersonKit Kit;           // the bound kit (PropL comes back from it when a torch goes out)
	float ActClockS = 0.f;          // seconds in the record's current Act (the Throw/Cast follow-through clock)
	float DisplayYaw = 0.f;         // the drawn facing (snaps when down or frozen, else follows the record)
	float PoseDtS = 0.f;            // tier B: time banked between its 15 Hz pose updates
	float LyingS = 0.f;             // S4: the breathing watch while knocked (ChestScale must vary)
	float BreathLo = 1.f, BreathHi = 1.f;
	bool bBreathFailed = false;
	bool bTorchShown = false;
	bool bShown = false;
	bool bFresh = true;             // the first update since a bind (or since he came out of the lean-to): settle and snap
	// Knocked flat by a spark, his cap or hood lies on the turf beside him until he is up (playtest round 1:
	// a man on his back with his cap still on read as laid out). The headgear part is detached meanwhile.
	bool bCapOff = false;
	int32 LastBeat = -1;            // the knock-down beat last groaned on
	FTransform CapRel;
	TWeakObjectPtr<USceneComponent> CapParent;
	void SetCapOff(bool bOff, const FHuntPerson* Rec);
};
