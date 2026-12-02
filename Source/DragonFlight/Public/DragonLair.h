#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonLair.generated.h"

class UStaticMeshComponent;
class ADragonPawn;

/**
 * One sleeping place (ROADMAP M4 "3 story lairs, each with a bracken cleft, a Hoard shelf, rest-to-time and a
 * rest-save"; STORY_BIBLE §3.6, Ch I beat 4; IMPL_M4 §11.2): Mávastakkr (the default), Snælda, Steðji, and the
 * Prologue's overhang on Kistan (a shelter, never claimed). DragonCore::Lair has the table and the rules.
 *
 *   Built        from its shelter variant in Data/World/LairKit.json (Tools/LairKit/build_lair_kit.py): the scanned rock
 *                pieces the builder already imported (/Game/World/Models), placed at the Places.json story_lair place
 *                (its ground height, its open side's yaw), plus plinth rocks under the floor's edge wherever the
 *                ground falls away more than 2.5 m, the bracken bed and the Hoard shelf's keepsakes.
 *   Rest         standing on the bed, still: "Hold R to sleep until dawn" (or dusk). He sleeps to the next of 05:30
 *                or 20:30 at least 4 h away (DragonCore::Lair::SleepHours): the sky's clock moves on
 *                (UDragonHuntSubsystem::AdvanceClock), the needs sleep it off (OnSlept), the first rest at a story lair
 *                claims it ("lair.home" in the World flags), and a Rest save is requested. He settles, wings out, for
 *                a few seconds (ADragonPawn::BeginSleep), then wakes at the new hour.
 *   The Hoard    the World blob's keepsakes on the shelf's eight sockets (DragonHoard), refreshed when it changes.
 *
 * Spawned by ADragonGameMode::StartPlay, one per DragonCore::Lair::All() entry (-NoLairs: none).
 * Logs: "[Lair] <id> (<variant>) built at ...", "[Lair] slept <h> h at <id>: ...", "[Lair] <id> is his now".
 */
UCLASS()
class DRAGONFLIGHT_API ADragonLair : public AActor
{
	GENERATED_BODY()

public:
	ADragonLair();
	virtual void Tick(float DeltaSeconds) override;

	static ADragonLair* Find(const UObject* WorldContext, FName LairId);
	static bool IsDisabled();
	/**
	 * Fits a shelter to the ground near NearM (metres): the nearest level spot within 140 m (a 10 m disc within 1.2 m,
	 * dry) with ground rising at least 10 m within 10..26 m of it (a natural back for the cleft), opening away from that
	 * rise. On the bake the story lairs' places sit on the rims of their stacks; the fitted spots are on the sheltered
	 * pads inside the rims, the walls of rock round them. False (Out unchanged) when nothing fits.
	 */
	static bool FitSite(const class UDragonWorldSubsystem* W, const FVector& NearM, FVector& OutOriginM, float& OutOpenYawDeg);
	/** Where the lair with this id stands (its place, fitted): the shots plan their cameras with it. */
	static bool ResolveSite(const UObject* WorldContext, FName LairId, FVector& OutOriginM, float& OutOpenYawDeg);

	void SetLairId(FName Id) { LairId = Id; }
	FName GetLairId() const { return LairId; }
	bool IsBuilt() const { return bBuilt; }
	/** The place (metres): the floor's top at the shelter's origin, and which way it opens (UE yaw). */
	FVector GetOriginM() const { return OriginM; }
	float GetOpenYawDeg() const { return OpenYawDeg; }
	/** The bed's middle (metres) and the way he lies on it (UE yaw). */
	FVector GetBedM() const { return BedM; }
	float GetBedYawDeg() const { return BedYawDeg; }
	FVector GetShelfM() const { return ShelfM; }
	/** Lie down here now (the rest's rules; the shots and the console). False when he is not on the bed. */
	bool Rest(bool bForce = false);
	/** The AutoShots: show these keepsakes instead of the World's (empty: the World's again). */
	void SetShotHoard(const TArray<FName>& Items);

private:
	bool Build();
	void RefreshHoard();
	ADragonPawn* GetPawn() const;

	FName LairId;
	bool bBuilt = false;
	float RetryS = 0.f, HoardPollS = 0.f, HoldT = 0.f;
	int32 HoardShown = -1;
	FVector OriginM = FVector::ZeroVector, BedM = FVector::ZeroVector, ShelfM = FVector::ZeroVector;
	float OpenYawDeg = 0.f, BedYawDeg = 0.f;
	TArray<FVector> SocketsM;
	TArray<FName> ShotHoard;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Pieces;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> HoardItems;
};
