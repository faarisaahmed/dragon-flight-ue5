#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "DragonHuntTypes.h"
#include "DragonRestraintInput.h"
#include "Core/DragonBindModel.h"
#include "DragonRestraintComponent.generated.h"

class ADragonPawn;

/** What the pawn hands the component each frame, BEFORE it moves (ADragonPawn::Tick, integrator edit). */
struct DRAGONFLIGHT_API FRestraintFrame
{
	bool bGrounded = false;
	bool bSwimming = false;
	bool bCaptive = false;
	float Turn = 0.f;               // -1..1, + left (raw input: wrench crossings)
	float Vertical = 0.f;           // -1..1, the flight's climb/sink input (analog on a pad: S5 reads any sink as his own)
	bool bRollStarted = false;      // Flight.RollDir became non-zero this frame
	bool bBurst = false;
	bool bInteractHeld = false;     // bite
	bool bFireHeld = false;
	bool bAimingDown = false;       // grounded spark-burn: fire held with the aim below -0.35 rad, or no target in reach
	bool bStillOnGround = false;    // grounded and WalkSpeed < 0.3
	FVector PosM = FVector::ZeroVector;
	float SpeedMS = 0.f;
	int32 Shots = 6;                // the burn needs 2 charges
};

/** The struggle widget's view (SYS_UI §6.6). */
struct DRAGONFLIGHT_API FRestraintStruggleView
{
	enum class EMode : uint8 { None, Snared, Pinned, LastStruggle };
	EMode Mode = EMode::None;
	float Ring01 = 0.f;             // Snared: Flight.Snared left / start; Pinned: Bind / 100; Last: elapsed / total
	int32 Knots = 3;
	int32 KnotsLeft = 3;
	int8 ExpectNext = 0;            // -1 left, +1 right: the side that unties the next knot
	float BeatPhase01 = 0.f;        // LastStruggle: the chant's beat
	float NextHeaveS = 0.f;
	int32 Successes = 0;
	bool bBiting = false;
	float Bite01 = 0.f;
	bool bCanBurn = false;          // Pinned: "Spark down to burn [LMB]"
};

/**
 * What holds him and what it costs him (ROADMAP M2; C5; SYS_Hunters §6, §7.1-7.2). On ADragonPawn
 * (created in its constructor: integrator edit). Wraps the Core: Bind::Model (restraints),
 * Bind::Condition (Weariness, Strain: Health is gone), Bind::CaptureClock, Bind::Struggle.
 *
 * Every frame (TickRestraint, before the pawn moves):
 *   - Model.Tick (wrench crossings, roll shedding, biting, decay when no hunter is within 60 m);
 *     the ground burn when bFireHeld && bAimingDown && grounded && any net && Shots >= 2 (costs 2 charges
 *     via the pawn: ConsumeBurnShots) — all nets within 4 m burn over 1.5 s;
 *   - shed restraints -> FDragonHuntProjectiles::Release (net falls or burns) + Encounter->NoteShed;
 *   - Condition.Tick;
 *   - FlightInput = Model.Gates() as FDragonRestraintInput (read by TickFlight); SPENT (Weariness >= 100)
 *     raises both wings to at least 0.6 (Lift 0.52: he can glide down but not climb; the capture
 *     threshold drops to Bind 60); hooded/hobbled captivity sets both to 1;
 *   - the capture clock (C11: needs UDragonHuntSubsystem::CountStandingWithin(25 m) >= 3, grounded,
 *     IsCaptureAllowed) -> UDragonHuntSubsystem::OnCaptureConditionsMet -> BeginStruggle;
 *   - the struggle (mode from FDragonUISettings::Struggle) -> OnStruggleEnded.
 *
 * AddHit is the only way in for a net: it adds a restraint, calls the pawn's Flight.Snare(KindDef.SnareS)
 * (through ADragonPawn::ApplyHuntHit), adds Weariness, and returns the restraint id (the net drapes).
 */
UCLASS(ClassGroup = (Dragon), meta = (BlueprintSpawnableComponent))
class DRAGONFLIGHT_API UDragonRestraintComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UDragonRestraintComponent();

	void TickRestraint(float Dt, const FRestraintFrame& In);
	/** The flight model's view (default = nothing: free flight bit-identical). */
	const FDragonRestraintInput& GetFlightInput() const { return FlightInput; }

	// --- hits and shedding ------------------------------------------------------------------------
	/** Returns the restraint id (> 0), or 0 when refused (captive, struggling). */
	int32 AddHit(const FHuntHit& Hit);
	bool RemoveRestraint(int32 Id, bool bBurn);
	/** Is this restraint still on him (not shed, bitten, rolled or burnt off)? */
	bool HasRestraint(int32 Id) const { return Model.Find(Id) != nullptr; }
	/** The harpoon's line: its hold on the wing follows how hard the drogue drags (false when it is gone). */
	bool SetRestraintBindMul(int32 Id, float BindMul);
	void ClearAll();
	/** A load or a new saga (UDragonHuntSubsystem::ResetLive): nothing on him, no struggle, condition fresh. */
	void ResetAll();
	/** Captivity (C12): hood, wing-hobble, jesses. */
	void ApplyCaptiveRestraints();
	void SetHooded(bool bHood);
	bool IsHooded() const { return bHooded; }
	bool IsHobbled() const;
	/** True once per burn (the pawn takes 2 spark charges). */
	bool ConsumeBurnShots();

	// --- reads ------------------------------------------------------------------------------------------
	float GetBind() const;
	bool IsBound() const { return GetBind() > 0.f; }
	float GetWingBind(int32 Side) const;   // 0 left, 1 right (rig WingBindL/R)
	bool CanTakeOff(FText* OutWhy = nullptr) const;
	/** The pawn refused a take-off: the blocked prompt ("Can't take off: netted ...") shows 1.5 s. */
	void NoteTakeOffRefused() { RefusedT = 1.5f; }
	float GetWalkScale() const;
	void GetRestraintViews(TArray<FHuntRestraintView>& Out) const;
	const DragonCore::Hunt::Bind::Model& GetModel() const { return Model; }

	// --- condition (C5) ---------------------------------------------------------------------------------
	float GetWeariness() const { return (float)Cond.Weariness; }
	float GetStrain() const { return (float)Cond.Strain; }
	int32 GetStrainBand() const { return Cond.StrainBand(); }
	/**
	 * ADragonPawn::Impact keeps computing the old Health damage (100 pow(T, 1.5), x0.5 water, x1.25 belly)
	 * and hands it here instead of subtracting it from Health: Strain += 0.6 Damage. The scrape's
	 * (Speed - 45) * 0.02 per 0.3 s likewise (AddScrapeDamage). Weariness is untouched by impacts.
	 */
	void AddImpactDamage(float Damage);
	void AddScrapeDamage(float Damage);
	void OnSparkShot() { Cond.OnSparkShot(); }
	void AddWeariness(float V) { Cond.AddWeariness(V); }
	bool WantsCollapse() const;
	/** After ADragonPawn::Collapse: Weariness 40, Strain eased one band, restraints untouched. */
	void AfterCollapse();

	// --- capture and the last struggle --------------------------------------------------------------------
	bool IsStruggling() const { return Struggle.IsActive(); }
	/** The capture clock (C11) is counting: Bind full, grounded, three men close. No more nets are thrown at him. */
	bool IsCaptureClockRunning() const { return Capture.HeldS > 0.0; }
	void BeginStruggle();
	const FRestraintStruggleView& GetStruggleView() const { return StruggleView; }
	/** Snare-ring source: the pawn's Flight.Snared at the last hit (for Ring01). */
	void SetSnareState(float SnaredLeft, float SnaredStart) { SnareLeft = SnaredLeft; SnareStart = SnaredStart; }

	// --- save -------------------------------------------------------------------------------------------
	/** C28: true while Bind > 0, struggling, or hooded/hobbled. */
	bool BlocksSave() const;

	// --- tests / shots ----------------------------------------------------------------------------------
	/** Puts a restraint on directly (no projectile): Hunt.Net, hunt_net_drape, the autopilot. */
	int32 DebugAdd(ERestraintKind Kind, ERestraintAttach Attach);
	void DebugSetCondition(float Weariness, float Strain) { Cond.Weariness = Weariness; Cond.Strain = Strain; }

private:
	void BuildFlightInput();
	void BuildStruggleView(const FRestraintFrame& In);
	ADragonPawn* GetPawn() const;

	DragonCore::Hunt::Bind::Model Model;
	DragonCore::Hunt::Bind::Condition Cond;
	DragonCore::Hunt::Bind::CaptureClock Capture;
	DragonCore::Hunt::Bind::Struggle Struggle;
	FDragonRestraintInput FlightInput;
	FRestraintStruggleView StruggleView;
	bool bHooded = false;
	bool bBurnPending = false;
	float BurnT = 0.f;
	float SnareLeft = 0.f, SnareStart = 0.f;
	float LastTurn = 0.f;
	int32 LastCross = 0;
	float StrainingT = 0.f;
	float RefusedT = 0.f;
	/** Pushes this frame's restraint prompt to UDragonPromptBus (source "restraint", priority Struggle, blocked style for refusals). */
	void PushPrompts(const FRestraintFrame& In);
};
