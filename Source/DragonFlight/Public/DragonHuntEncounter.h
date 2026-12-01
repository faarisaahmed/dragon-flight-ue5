#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "DragonHuntTypes.h"
#include "DragonHuntEncounter.generated.h"

class UDragonHuntSubsystem;

/** One member's assignment, refreshed at each 0.5 s evaluation (DragonHuntBrain.cpp reads it). */
struct DRAGONFLIGHT_API FHuntDutyAssign
{
	int32 Person = INDEX_NONE;
	EHuntDuty Duty = EHuntDuty::None;
	FVector TargetM = FVector::ZeroVector;     // ring slot, approach point, hold point
	int32 Slot = INDEX_NONE;
};

/**
 * The encounter director (SYS_Hunters §5.2; ROADMAP M2). A UObject owned by UDragonHuntSubsystem
 * (M2: one, for the camp that saw him). Thin: the rules are DragonCore::Hunt::Director (unit-tested).
 *
 * LIFE: Begin on the first Alert (the watch or anyone) -> the horn-man sounds "Sighted" (if standing; else
 * the leader shouts) -> stages re-evaluated every 0.5 s -> ends after Fallback's "Away" horn and 14 s of
 * Regroup, or when captivity begins (the captivity takes the people over as haulers and escorts).
 *
 * STAGES -> DUTIES (M2's lag: leader, 2 net-throwers, 2 throw-netters, horn-man, watch, crew):
 *   Shadow   nobody throws; watch points (Watch); horn "Sighted"; the rest Hold at the camp edge facing him
 *   Pin      net-throwers to ring slots (Director::MakeRing r 60 m round him, ScoreSlots; 40-80 m) and throw
 *            when HandNetWindow and the scheduler allow (priority throw on a take-off attempt); horn "Converge"
 *   Close    throw-netters Approach to 14 m from behind/under cover, cast when ThrowNetWindow and his head is
 *            turned (> 70 deg off them) or he is busy (biting, struggling); empty-handed ones Rearm at the rack;
 *            net-throwers keep their ring; horn "Down"
 *   Bind     everyone not casting Holds at 20-40 m, spread to a 360-degree ring
 *   Secure   the last struggle runs (restraint component); members brace (Act Brace) within 25 m
 *   Fallback horn "Away"; everyone Regroups to the camp; the encounter ends
 *
 * THROWS: the scheduler (cap, stagger, no chain-lock, mercy) is checked once per frame for the whole lag;
 * the thrower is picked by (window ok) and (best vis): his 0.8 s wind-up is the tell (pose + whirr sound +
 * the HUD's alert eye with a line), then Projectiles.Launch with Director::LeadThrow at his own accuracy.
 * The scheduler counts a wind-up as "in the air" so a third net never starts.
 *
 * Telemetry: Describe() -> "stage=pin t=3.5 duties=R2 A2 H3 W1 thrown=4 hits=1 refused=stagger".
 */
UCLASS(Transient)
class DRAGONFLIGHT_API UDragonHuntEncounter : public UObject
{
	GENERATED_BODY()

public:
	void Begin(UDragonHuntSubsystem* InOwner, int32 InCamp, const FVector& FirstSeenM);
	void Tick(float Dt);
	void End();

	bool IsActive() const { return bActive; }
	int32 GetCamp() const { return Camp; }
	EHuntStage GetStage() const { return Stage; }
	float GetStageTime() const { return StageT; }
	const TArray<FHuntDutyAssign>& GetDuties() const { return Duties; }
	const FHuntDutyAssign* FindDuty(int32 Person) const;

	/** The pawn pressed take-off on the ground: the next allowed throw goes now (priority). */
	void NoteTakeOffAttempt();
	/** A restraint came off (wrench, roll, bite, burn): the mercy window starts. */
	void NoteShed();
	/** The dragon threw them off in the last struggle: 2 s mercy, Close again. */
	void NoteThrewOff();
	/** Captivity took over (the encounter ends without "Away"). */
	void NoteCaptured();
	/** No throws for Seconds (the escape's grace after the cart tips). */
	void HoldThrows(float Seconds) { HoldUntil = Now + Seconds; }

	/** A wind-up is in progress (counts against the cap). */
	int32 GetWindingUp() const { return WindingUp; }
	int32 GetThrown() const { return Thrown; }
	FString Describe() const;

private:
	void Evaluate(float Dt);
	void AssignDuties();
	void TickThrows(float Dt);
	bool PickThrower(EHuntGear Gear, int32& OutPerson) const;
	void Release(int32 Person, EHuntGear Gear);
	DragonCore::Hunt::Director::DragonView MakeDragonView() const;
	DragonCore::Hunt::Director::SquadView MakeSquadView() const;

	UPROPERTY(Transient) TObjectPtr<UDragonHuntSubsystem> Owner;
	bool bActive = false;
	int32 Camp = INDEX_NONE;
	EHuntStage Stage = EHuntStage::None;
	float StageT = 0.f;
	double PendingT = 0.0;
	float EvalT = 0.f;
	double Now = 0.0;
	double LastSeen = 0.0;
	bool bPriorityThrow = false;
	int32 WindingUp = 0;
	int32 Thrown = 0;
	int32 Hits = 0;
	DragonCore::Hunt::Director::Refusal LastRefusal = DragonCore::Hunt::Director::Refusal::None;
	DragonCore::Hunt::Director::ThrowScheduler Scheduler;
	TArray<FHuntDutyAssign> Duties;
	float EndT = -1.f;
	double LastThrowAt = 0.0;
	double HoldUntil = -1.0;                // HoldThrows               // the lag's last wind-up start (encounter time); the Bind stage's stall clock
	double FirstNetAt = -1.0;              // the first net's earliest wind-up (horns over + Tuning::FirstNetDelayS)
	int32 RearmPerson = INDEX_NONE;         // sent to glean a net when the Bind stage stalls (Director::BindRearmS)
	/** Seconds the Bind stage has gone without a throw (0 outside it). */
	double BindStallS() const;
};
